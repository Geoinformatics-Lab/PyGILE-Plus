"""A fair test of two foundation models for the GeoAI module, on a GPU.

Models
    SSL4EO-S12 ResNet18 (11 million parameters, 13 Sentinel-2 L1C bands, MoCo; Wang et al. 2022)
    Prithvi-EO-2.0-100M-TL (NASA / IBM, about 100 million parameters, 6 HLS bands, masked autoencoder)
    and, for comparison, the same networks with random weights, and simple band statistics.

Part "few": land cover of Kathmandu from few labels
    640 m patches of the Sentinel-2 image of 16 November 2023, labelled with ESA WorldCover
    (tree cover, cropland, built-up); embeddings from each model; a logistic regression trained
    with 3 to 100 labelled patches per class, tested on other 2 km blocks; 20 random draws each.

Part "landslides": landslide segmentation in Helambu (as in the landslide detection module)
    Sentinel-2 of 28 December 2015, polygons of Gnyawali and Adhikari (2017), the same 2 km blocks
    for training, validation and test; 128 x 128 tiles; each model trained with 10% and 100% of
    the training tiles and three random seeds; pixel F1 of the landslide class on the test blocks.

Run it inside the PyGILE-Plus container, from the folder of get_geoai_data.py:

    %run geoai_benchmark.py                  both parts (about 20 to 40 minutes on an RTX 3050)
    %run geoai_benchmark.py few              one part only
    %run geoai_benchmark.py landslides

Missing inputs are fetched first: the images with get_geoai_data.py (same folder), the weights
from Hugging Face, the landslide polygons from the landslide detection module of this repository
(or, if the script runs elsewhere, from GitHub).
Results are printed and saved as benchmark_few.csv and benchmark_landslides.csv.
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio

try:
    HERE = Path(__file__).resolve().parent
    ARGS = sys.argv[1:]
except NameError:
    HERE = Path.cwd()
    ARGS = []
SMOKE = os.environ.get("GEOAI_SMOKE") == "1"           # tiny settings, for testing the script itself
PARTS = [a for a in ARGS if a in ("few", "landslides")] or ["few", "landslides"]

import torch
import torch.nn as nn
import torch.nn.functional as F

DEVICE = "cuda" if torch.cuda.is_available() else "cpu"
torch.set_num_threads(os.cpu_count() or 2)
print(f"device: {DEVICE}" + (f" ({torch.cuda.get_device_name(0)})" if DEVICE == "cuda" else ""), flush=True)

WEIGHTS = HERE / "weights"
SSL4EO = {"all": ("resnet18_sentinel2_all_moco-59bfdff9.pth", "torchgeo/resnet18_sentinel2_all_moco")}
PRITHVI_REPO, PRITHVI_DIR = "ibm-nasa-geospatial/Prithvi-EO-2.0-100M-TL", WEIGHTS / "prithvi_100m_tl"
POLYGONS_URL = ("https://raw.githubusercontent.com/VuOn7/pygile-plus/main/thematic_modules/"
                "landslide_detection/data/landslides_gnyawali_2015.gpkg")
B10_FILL = 0.0048
PRITHVI_BANDS = [1, 2, 3, 8, 10, 11]                   # B02 B03 B04 B8A B11 B12 in our 12-band files


# ------------------------------------------------------------------------------------------- inputs
def ensure_inputs(parts):
    need = {"few": ["s2_kathmandu.tif", "worldcover_kathmandu.tif"], "landslides": ["s2_helambu_2015_all.tif"]}
    getter = {"s2_kathmandu.tif": "kathmandu", "worldcover_kathmandu.tif": "kathmandu", "s2_helambu_2015_all.tif": "helambu"}
    missing = sorted({getter[f] for p in parts for f in need[p] if not (HERE / f).exists()})
    if missing:
        print("fetching images:", missing, flush=True)
        subprocess.run([sys.executable, str(HERE / "get_geoai_data.py")] + missing, check=True)
    if not (WEIGHTS / SSL4EO["all"][0]).exists():
        subprocess.run([sys.executable, str(HERE / "get_geoai_data.py"), "weights"], check=True)
    if not (PRITHVI_DIR / "prithvi_mae.py").exists() and not SMOKE:
        subprocess.run([sys.executable, str(HERE / "get_geoai_data.py"), "prithvi"], check=True)
    local = HERE.parent.parent / "landslide_detection" / "data" / "landslides_gnyawali_2015.gpkg"
    if "landslides" in parts and not (HERE / "landslides_gnyawali_2015.gpkg").exists() and local.exists():
        (HERE / "landslides_gnyawali_2015.gpkg").write_bytes(local.read_bytes())   # inside the PyGILE-Plus repository
    if "landslides" in parts and not (HERE / "landslides_gnyawali_2015.gpkg").exists():
        import requests
        r = requests.get(POLYGONS_URL, timeout=120)
        r.raise_for_status()
        (HERE / "landslides_gnyawali_2015.gpkg").write_bytes(r.content)
        print("downloaded landslides_gnyawali_2015.gpkg from GitHub", flush=True)


def read_s2(name):
    with rasterio.open(HERE / name) as src:
        return src.read().astype("float32") / 10000, src.profile


# ------------------------------------------------------------------------------------------- models
def resnet18(pretrained):
    import timm
    m = timm.create_model("resnet18", in_chans=13, num_classes=0)
    if pretrained:
        m.load_state_dict(torch.load(WEIGHTS / SSL4EO["all"][0], map_location="cpu", weights_only=True))
    return m


def resnet_input(img):
    """13 bands, B10 filled in, reflectance (the SSL4EO scaling: value / 10000)."""
    return np.concatenate([img[:10], np.full((1,) + img.shape[1:], B10_FILL, "float32"), img[10:]])


def prithvi(pretrained, img_size=224):
    sys.path.insert(0, str(PRITHVI_DIR))
    from prithvi_mae import PrithviViT
    cfg = json.load(open(PRITHVI_DIR / "config.json"))["pretrained_cfg"]
    enc = PrithviViT(img_size=img_size, patch_size=cfg["patch_size"], num_frames=1, in_chans=cfg["in_chans"],
                     embed_dim=cfg["embed_dim"], depth=cfg["depth"], num_heads=cfg["num_heads"],
                     mlp_ratio=cfg["mlp_ratio"], coords_encoding=[], coords_scale_learn=False)
    if pretrained:
        pt = [p for p in PRITHVI_DIR.glob("*.pt")]
        if pt:
            state = torch.load(pt[0], map_location="cpu", weights_only=True)
            state = {k[len("encoder."):]: v for k, v in state.items() if k.startswith("encoder.") and "pos_embed" not in k}
            r = enc.load_state_dict(state, strict=False)
            bad = [k for k in r.missing_keys if "pos_embed" not in k]
            if bad:
                raise RuntimeError(f"Prithvi weights do not fit: missing {bad[:5]}")
        elif not SMOKE:
            raise FileNotFoundError("Prithvi weights (.pt) not found in " + str(PRITHVI_DIR))
    return enc, np.array(cfg["mean"], "float32"), np.array(cfg["std"], "float32")


def prithvi_input(img, mean, std):
    """6 HLS-like bands (B02 B03 B04 B8A B11 B12), standardised with Prithvi's mean and std (in reflectance x 10000)."""
    x = img[PRITHVI_BANDS] * 10000
    return ((x - mean[:, None, None]) / std[:, None, None]).astype("float32")


# ------------------------------------------------------------------------------------- part 1: few
def part_few():
    print("\n=== Part 1: land cover of Kathmandu from few labels", flush=True)
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import balanced_accuracy_score
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    img, _ = read_s2("s2_kathmandu.tif")
    with rasterio.open(HERE / "worldcover_kathmandu.tif") as src:
        wc = src.read(1)
    size, stride = 64, 32
    corners = np.array([(r, c) for r in range(0, img.shape[1] - size + 1, stride) for c in range(0, img.shape[2] - size + 1, stride)])
    if SMOKE:
        corners = corners[::15]
    labels, shares = [], []
    for r, c in corners:
        v, n = np.unique(wc[r:r + size, c:c + size], return_counts=True)
        labels.append(v[np.argmax(n)])
        shares.append(n.max() / n.sum())
    labels, shares = np.array(labels), np.array(shares)
    print(f"{len(corners)} patches of 640 m", flush=True)

    def embed(model, x, size_in, batch=64, tokens=False):
        model = model.to(DEVICE).eval()
        out = []
        with torch.no_grad(), torch.autocast(DEVICE, dtype=torch.float16, enabled=DEVICE == "cuda"):
            for i in range(0, len(corners), batch):
                t = torch.from_numpy(np.stack([x[:, r:r + size, c:c + size] for r, c in corners[i:i + batch]])).to(DEVICE)
                if size_in != size:
                    t = F.interpolate(t, size=size_in, mode="bilinear", align_corners=False)
                if tokens:
                    f = model.forward_features(t.unsqueeze(2))[-1][:, 1:].mean(dim=1)   # mean of the patch tokens
                else:
                    f = model(t)
                out.append(f.float().cpu().numpy())
        model.cpu()
        return np.concatenate(out)

    feats = {}
    cut = np.stack([img[:, r:r + size, c:c + size].reshape(12, -1) for r, c in corners])
    feats["band statistics (24 numbers)"] = np.concatenate([cut.mean(2), cut.std(2)], 1)
    t0 = time.time()
    xr = resnet_input(img)
    feats["ResNet18, random weights"] = embed(resnet18(False), xr, 224)
    feats["ResNet18, SSL4EO-S12"] = embed(resnet18(True), xr, 224)
    print(f"  ResNet18 embeddings: {time.time() - t0:.0f} s", flush=True)
    for pretrained, name in [(False, "Prithvi-100M, random weights"), (True, "Prithvi-100M")]:
        t0 = time.time()
        torch.manual_seed(0)
        enc, mean, std = prithvi(pretrained)
        xp = prithvi_input(img, mean, std)
        feats[name] = embed(enc, xp, 224, batch=32, tokens=True)
        if pretrained:
            feats["Prithvi-100M, 64 px (no resizing)"] = embed(enc, xp, 64, batch=64, tokens=True)
        print(f"  {name} embeddings: {time.time() - t0:.0f} s", flush=True)
        del enc

    blocks = (corners[:, 0] + size // 2) // 200 * 100 + (corners[:, 1] + size // 2) // 200
    ub = np.unique(blocks)
    test_blocks = set(np.random.default_rng(0).choice(ub, len(ub) // 2, replace=False))
    rows = []
    for setting, purity in [("pure patches (60%+ one class)", 0.6), ("all patches (most common class)", 0.0)]:
        ok = np.isin(labels, [10, 40, 50]) & (shares >= purity)
        test = ok & np.isin(blocks, list(test_blocks))
        pool = ok & ~np.isin(blocks, list(test_blocks))
        counts = {c: int((pool & (labels == c)).sum()) for c in [10, 40, 50]}
        print(f"  {setting}: test patches {test.sum()}, training pool {counts}", flush=True)
        for n in [3, 5, 10, 20, 50, 100]:
            if min(counts.values()) < n:
                continue
            for rep in range(20 if not SMOKE else 2):
                rng = np.random.default_rng(rep)
                tr = np.concatenate([rng.choice(np.flatnonzero(pool & (labels == c)), n, replace=False) for c in [10, 40, 50]])
                for name, X in feats.items():
                    clf = make_pipeline(StandardScaler(), LogisticRegression(C=1.0 if "statistics" in name else 0.1, max_iter=3000))
                    clf.fit(X[tr], labels[tr])
                    rows.append({"labels": setting, "per class": n, "features": name, "draw": rep,
                                 "balanced accuracy": balanced_accuracy_score(labels[test], clf.predict(X[test]))})
    df = pd.DataFrame(rows)
    df.to_csv(HERE / "benchmark_few.csv", index=False)
    for setting, part in df.groupby("labels", sort=False):
        print(f"\n  {setting}: balanced accuracy on the test blocks (mean of the draws)")
        table = part.groupby(["per class", "features"])["balanced accuracy"].mean().unstack().round(3)
        print(table[[c for c in feats if c in table.columns]].to_string())


# ------------------------------------------------------------------------------ part 2: landslides
class ResUNet(nn.Module):
    """A U-Net with a ResNet18 encoder."""
    def __init__(self, encoder, n_in=13):
        super().__init__()
        self.e = encoder
        block = lambda i, o: nn.Sequential(nn.Conv2d(i, o, 3, padding=1), nn.BatchNorm2d(o), nn.ReLU(inplace=True),
                                           nn.Conv2d(o, o, 3, padding=1), nn.BatchNorm2d(o), nn.ReLU(inplace=True))
        self.d4, self.d3, self.d2 = block(512 + 256, 256), block(256 + 128, 128), block(128 + 64, 64)
        self.d1, self.d0, self.out = block(64 + 64, 32), block(32 + n_in, 16), nn.Conv2d(16, 1, 1)

    def forward(self, x):
        e = self.e
        s0 = e.act1(e.bn1(e.conv1(x)))
        s1 = e.layer1(e.maxpool(s0))
        s2 = e.layer2(s1)
        s3 = e.layer3(s2)
        s4 = e.layer4(s3)
        up = lambda a, b: torch.cat([F.interpolate(a, size=b.shape[-2:], mode="bilinear", align_corners=False), b], 1)
        y = self.d0(up(self.d1(up(self.d2(up(self.d3(up(self.d4(up(s4, s3)), s2)), s1)), s0)), x))
        return self.out(y)[:, 0]


class ViTSeg(nn.Module):
    """Prithvi encoder with a light convolutional decoder: tokens of 4 depths (16 x coarser than the
    pixels) are merged, then upsampled 4 x 2 with a shallow convolutional stem on the input for detail."""
    def __init__(self, encoder, n_in=6, dim=768):
        super().__init__()
        self.e = encoder
        self.take = [2, 5, 8, 11]
        self.merge = nn.Sequential(nn.Conv2d(4 * dim, 256, 1), nn.BatchNorm2d(256), nn.ReLU(inplace=True))
        block = lambda i, o: nn.Sequential(nn.Conv2d(i, o, 3, padding=1), nn.BatchNorm2d(o), nn.ReLU(inplace=True))
        self.stem1, self.stem2 = block(n_in, 32), nn.Sequential(nn.MaxPool2d(2), block(32, 64), nn.MaxPool2d(2), block(64, 64))
        self.u1, self.u2, self.u3, self.u4 = block(256, 128), block(128 + 64, 64), block(64, 48), block(48 + 32, 32)
        self.out = nn.Conv2d(32, 1, 1)

    def forward(self, x):
        h, w = x.shape[-2:]
        feats = self.e.forward_features(x.unsqueeze(2))
        grid = lambda t: t[:, 1:].transpose(1, 2).reshape(t.shape[0], -1, h // 16, w // 16)
        y = self.merge(torch.cat([grid(feats[i]) for i in self.take], 1))       # 1/16
        s1 = self.stem1(x)                                                       # 1/1
        s4 = self.stem2(s1)                                                      # 1/4
        y = self.u1(F.interpolate(y, scale_factor=4, mode="bilinear", align_corners=False))   # 1/4
        y = self.u2(torch.cat([y, s4], 1))
        y = self.u3(F.interpolate(y, scale_factor=4, mode="bilinear", align_corners=False))   # 1/1
        y = self.u4(torch.cat([y, s1], 1))
        return self.out(y)[:, 0]


def loss_fn(logits, y):
    m = (y != 255).float()
    t = (y == 1).float()
    bce = (F.binary_cross_entropy_with_logits(logits, t, reduction="none") * m).sum() / m.sum()
    p = torch.sigmoid(logits) * m
    return bce + 1 - (2 * (p * t).sum() + 1) / (p.sum() + t.sum() + 1)


def scores(pred, truth):
    tp, fp, fn = int((pred & truth).sum()), int((pred & ~truth).sum()), int((~pred & truth).sum())
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    return {"precision": p, "recall": r, "F1": 2 * p * r / (p + r) if p + r else 0.0}


def part_landslides():
    print("\n=== Part 2: landslide segmentation in Helambu", flush=True)
    import geopandas as gpd
    from rasterio import features
    img, profile = read_s2("s2_helambu_2015_all.tif")
    shape = img.shape[1:]
    inv = gpd.read_file(HERE / "landslides_gnyawali_2015.gpkg", layer="landslides")
    inv = inv[inv["region"] == "helambu"].to_crs(profile["crs"])
    label = features.rasterize(((g, 1) for g in inv.geometry), out_shape=shape, transform=profile["transform"], dtype="uint8")
    valid = (img > 0).all(axis=0)
    target = np.where(valid, label, 255).astype("uint8")
    # the blocks and split of the landslide detection module (block_cells 200, split_seed 0, shares 0.6 / 0.2)
    blocks = (np.arange(shape[0])[:, None] // 200) * 1000 + np.arange(shape[1])[None, :] // 200
    ids = np.unique(blocks)
    np.random.default_rng(0).shuffle(ids)
    part = {int(b): "train" if i < 0.6 * len(ids) else "val" if i < 0.8 * len(ids) else "test" for i, b in enumerate(ids)}
    print(f"{len(inv)} landslide polygons; landslide cells {label.mean() * 100:.1f}%; blocks "
          f"{sum(v == 'train' for v in part.values())} train, {sum(v == 'val' for v in part.values())} val, "
          f"{sum(v == 'test' for v in part.values())} test", flush=True)

    tile = 128

    def cut(x, which, n, seed):
        rng = np.random.default_rng(seed)
        b_ids = [b for b, p in part.items() if p == which]
        X, Y, tries = [], [], 0
        while len(X) < n and tries < n * 400:
            tries += 1
            b = b_ids[rng.integers(len(b_ids))]
            r0, c0 = (b // 1000) * 200, (b % 1000) * 200
            h, w = min(200, shape[0] - r0), min(200, shape[1] - c0)
            if h < tile or w < tile:
                continue
            r, c = r0 + rng.integers(0, h - tile + 1), c0 + rng.integers(0, w - tile + 1)
            y = target[r:r + tile, c:c + tile]
            if (y == 255).mean() > 0.5 or (len(X) % 2 == 0 and (y == 1).mean() < 0.01):
                continue
            X.append(x[:, r:r + tile, c:c + tile])
            Y.append(y)
        return np.stack(X), np.stack(Y)

    def predict(model, x):
        """Landslide probability for the whole box: overlapping tiles, averaged."""
        model.eval()
        H, W = shape
        prob, count = np.zeros(shape, "float32"), np.zeros(shape, "float32")
        starts = lambda n: sorted(set(list(range(0, n - tile + 1, tile // 2)) + [n - tile]))
        cuts = [(r, c) for r in starts(H) for c in starts(W)]
        with torch.no_grad(), torch.autocast(DEVICE, dtype=torch.float16, enabled=DEVICE == "cuda"):
            for i in range(0, len(cuts), 32):
                batch = torch.from_numpy(np.stack([x[:, r:r + tile, c:c + tile] for r, c in cuts[i:i + 32]])).to(DEVICE)
                p = torch.sigmoid(model(batch).float()).cpu().numpy()
                for (r, c), q in zip(cuts[i:i + 32], p):
                    prob[r:r + tile, c:c + tile] += q
                    count[r:r + tile, c:c + tile] += 1
        return prob / count

    inputs = {"resnet": resnet_input(img)}
    _, p_mean, p_std = prithvi(False)
    inputs["prithvi"] = prithvi_input(img, p_mean, p_std)
    n_train, n_val = (600, 150) if not SMOKE else (24, 8)
    tiles = {k: (cut(x, "train", n_train, 0), cut(x, "val", n_val, 1)) for k, x in inputs.items()}
    in_val = np.isin(blocks, [b for b, p in part.items() if p == "val"]) & valid
    in_test = np.isin(blocks, [b for b, p in part.items() if p == "test"]) & valid
    truth = label.astype(bool)

    models = {
        "ResNet18 U-Net, from scratch": ("resnet", lambda: ResUNet(resnet18(False)), 1e-3, False),
        "ResNet18 U-Net, SSL4EO-S12, fine-tuned": ("resnet", lambda: ResUNet(resnet18(True)), 1e-4, False),
        "Prithvi-100M, frozen": ("prithvi", lambda: ViTSeg(prithvi(True, tile)[0]), 0.0, True),
        "Prithvi-100M, fine-tuned": ("prithvi", lambda: ViTSeg(prithvi(True, tile)[0]), 5e-5, False),
    }
    epochs = 20 if not SMOKE else 1

    def train_one(build, kind, enc_lr, frozen, frac, seed, batch_size):
        torch.manual_seed(seed)
        np.random.seed(seed)
        model = build().to(DEVICE)
        (Xtr, Ytr), (Xva, Yva) = tiles[kind]
        idx = np.random.default_rng(seed).permutation(len(Xtr))[:max(8, int(len(Xtr) * frac))]
        Xt, Yt = torch.from_numpy(Xtr[idx]), torch.from_numpy(Ytr[idx].astype("int64"))
        decoder = [p for n_, p in model.named_parameters() if not n_.startswith("e.")]
        groups = [{"params": decoder, "lr": 1e-3}]
        if frozen:
            for p in model.e.parameters():
                p.requires_grad = False
        else:
            groups.append({"params": list(model.e.parameters()), "lr": enc_lr})
        opt = torch.optim.AdamW(groups, weight_decay=1e-4)
        scaler = torch.amp.GradScaler(enabled=DEVICE == "cuda")
        best, best_state = 1e9, None
        for ep in range(epochs):
            model.train()
            if frozen:
                model.e.eval()
            perm = torch.randperm(len(Xt))
            for i in range(0, len(Xt), batch_size):
                b = perm[i:i + batch_size]
                xb, yb = Xt[b].to(DEVICE), Yt[b].to(DEVICE)
                if torch.rand(1) < 0.5:
                    xb, yb = xb.flip(-1), yb.flip(-1)
                if torch.rand(1) < 0.5:
                    xb, yb = xb.flip(-2), yb.flip(-2)
                opt.zero_grad()
                with torch.autocast(DEVICE, dtype=torch.float16, enabled=DEVICE == "cuda"):
                    loss = loss_fn(model(xb).float(), yb)
                scaler.scale(loss).backward()
                scaler.step(opt)
                scaler.update()
            model.eval()
            with torch.no_grad(), torch.autocast(DEVICE, dtype=torch.float16, enabled=DEVICE == "cuda"):
                vl = np.mean([float(loss_fn(model(torch.from_numpy(Xva[i:i + 16]).to(DEVICE)).float(),
                                            torch.from_numpy(Yva[i:i + 16].astype("int64")).to(DEVICE)))
                              for i in range(0, len(Xva), 16)])
            if vl < best:
                best, best_state = vl, {k: v.detach().clone() for k, v in model.state_dict().items()}
        del opt
        return model, best_state

    rows = []
    for frac in [0.1, 1.0]:
        for seed in [0, 1, 2] if not SMOKE else [0]:
            for name, (kind, build, enc_lr, frozen) in models.items():
                t0 = time.time()
                for batch_size in (16, 8, 4):
                    try:
                        model, best_state = train_one(build, kind, enc_lr, frozen, frac, seed, batch_size)
                        break
                    except torch.cuda.OutOfMemoryError:
                        print(f"    out of GPU memory with batches of {batch_size}; trying smaller batches", flush=True)
                        model = None
                        torch.cuda.empty_cache()
                else:
                    raise RuntimeError("Not enough GPU memory even with batches of 4. Please send me this output.")
                model.load_state_dict(best_state)
                prob = predict(model, inputs[kind])
                thresholds = np.arange(0.15, 0.9, 0.05)
                th = thresholds[int(np.argmax([scores((prob > t)[in_val], truth[in_val])["F1"] for t in thresholds]))]
                s = scores((prob > th)[in_test], truth[in_test])
                rows.append({"training tiles": f"{frac:.0%}", "seed": seed, "model": name, "threshold": round(float(th), 2),
                             **{k: round(v, 3) for k, v in s.items()}, "seconds": round(time.time() - t0)})
                print(f"  {frac:>4.0%} tiles, seed {seed}, {name}: test F1 {s['F1']:.3f} "
                      f"(precision {s['precision']:.2f}, recall {s['recall']:.2f}), {time.time() - t0:.0f} s", flush=True)
                del model
                if DEVICE == "cuda":
                    torch.cuda.empty_cache()
    df = pd.DataFrame(rows)
    df.to_csv(HERE / "benchmark_landslides.csv", index=False)
    print("\n  Test F1 of the landslide class: mean (and spread) over the seeds")
    summary = df.groupby(["training tiles", "model"], sort=False)["F1"].agg(["mean", "min", "max"]).round(3)
    print(summary.to_string())


ensure_inputs(PARTS)
t_all = time.time()
if "few" in PARTS:
    part_few()
if "landslides" in PARTS:
    part_landslides()
print(f"\nDone in {(time.time() - t_all) / 60:.0f} minutes. Please send me everything printed above, "
      "and the files benchmark_few.csv and benchmark_landslides.csv.")
