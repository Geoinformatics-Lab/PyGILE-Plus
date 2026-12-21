"""Shared code for the GeoAI foundation models module.

The notebooks explain each step as they use it; this file keeps one copy of the
code so that all notebooks use exactly the same steps.
"""
import hashlib
import os
from pathlib import Path

import numpy as np
import rasterio

MODULE = Path(__file__).resolve().parent
DATA = MODULE / "data"
OUT = MODULE / "outputs"
WEIGHTS_DIR = DATA / "weights"

S2_CREDIT = "Contains modified Copernicus Sentinel data, processed by ESA."
WC_CREDIT = "ESA WorldCover 2021 (CC BY 4.0)."
MODEL_CREDIT = "Model: SSL4EO-S12 ResNet18 MoCo (Wang et al. 2022, CC BY 4.0), timm weights by TorchGeo."

# The 12 bands of Sentinel-2 L2A in our files, and the 13 bands of L1C that the model was trained on
L2A_BANDS = ["B01", "B02", "B03", "B04", "B05", "B06", "B07", "B08", "B8A", "B09", "B11", "B12"]
MODEL_BANDS = ["B01", "B02", "B03", "B04", "B05", "B06", "B07", "B08", "B8A", "B09", "B10", "B11", "B12"]
B10_FILL = 0.0048     # B10 (cirrus, 1375 nm) is not in L2A: filled with its mean in the pretraining data (47.5 / 10000)

WEIGHTS = {"all": ("resnet18_sentinel2_all_moco-59bfdff9.pth", "torchgeo/resnet18_sentinel2_all_moco", 13),
           "rgb": ("resnet18_sentinel2_rgb_moco-e3a335e3.pth", "torchgeo/resnet18_sentinel2_rgb_moco", 3)}

WORLDCOVER = {10: ("Tree cover", "#006400"), 20: ("Shrubland", "#ffbb22"), 30: ("Grassland", "#ffff4c"),
              40: ("Cropland", "#f096ff"), 50: ("Built-up", "#fa0000"), 60: ("Bare / sparse", "#b4b4b4"),
              70: ("Snow and ice", "#f0f0f0"), 80: ("Permanent water", "#0064c8"), 90: ("Herbaceous wetland", "#0096a0")}


# ---------------------------------------------------------------------------------------------- data
def read_s2(name):
    """A Sentinel-2 file of data/ as reflectance (12 bands, value / 10000) and its profile."""
    with rasterio.open(DATA / f"{name}.tif") as src:
        return src.read().astype("float32") / 10000, src.profile


def read_band(path):
    with rasterio.open(path) as src:
        return src.read(1), src.profile


def model_input(img, kind="all"):
    """The bands a model expects: all 13 (B10 filled in) or red, green, blue (B04, B03, B02)."""
    if kind == "rgb":
        return img[[3, 2, 1]]
    b10 = np.full((1,) + img.shape[1:], B10_FILL, dtype="float32")
    return np.concatenate([img[:10], b10, img[10:]])


def rgb(img, top=0.25):
    """True colour (B04, B03, B02) for display, each band divided by top and clipped to 0..1."""
    return np.clip(np.dstack([img[3], img[2], img[1]]) / top, 0, 1)


def false_colour(img, top=(0.4, 0.45, 0.25)):
    """SWIR1, NIR, red (B11, B08, B04): vegetation green, bare ground pink, water dark blue."""
    return np.clip(np.dstack([img[10], img[7], img[3]]) / np.asarray(top), 0, 1)


# --------------------------------------------------------------------------------------------- model
def weights_file(kind="all"):
    """Path of the pretrained weights; downloaded from Hugging Face on first use (about 45 MB)."""
    name, repo, _ = WEIGHTS[kind]
    path = WEIGHTS_DIR / name
    if not path.exists():
        import requests
        WEIGHTS_DIR.mkdir(parents=True, exist_ok=True)
        url = f"https://huggingface.co/{repo}/resolve/main/{name}"
        print(f"downloading {name} from Hugging Face ...")
        with requests.get(url, stream=True, timeout=300) as r:
            r.raise_for_status()
            with open(str(path) + ".part", "wb") as f:
                for chunk in r.iter_content(1 << 20):
                    f.write(chunk)
        Path(str(path) + ".part").replace(path)
    expected = name.rsplit("-", 1)[1].split(".")[0]
    if not hashlib.sha256(path.read_bytes()).hexdigest().startswith(expected):
        raise ValueError(f"{path.name} does not match its checksum; delete it and run again")
    return path


def backbone(kind="all", seed=0):
    """A ResNet18 without its classification head: pretrained ('all' or 'rgb') or with random weights ('random')."""
    import timm
    import torch
    torch.set_num_threads(os.cpu_count() or 2)
    torch.manual_seed(seed)
    channels = 3 if kind == "rgb" else 13
    model = timm.create_model("resnet18", in_chans=channels, num_classes=0)
    if kind in WEIGHTS:
        state = torch.load(weights_file(kind), map_location="cpu", weights_only=True)
        model.load_state_dict(state)
    return model.eval()


def feature_map(model, x, stage=3):
    """The features after one of the four stages of a ResNet: (channels, rows / 2**(stage+1), cols / ...)."""
    import torch
    with torch.no_grad():
        t = torch.from_numpy(np.ascontiguousarray(x))[None]
        t = model.maxpool(model.act1(model.bn1(model.conv1(t))))
        for layer in [model.layer1, model.layer2, model.layer3, model.layer4][:stage]:
            t = layer(t)
    return t[0].numpy()


def patches(shape, size=64, stride=32):
    """Top-left corners (row, col) of square patches covering a grid."""
    rows = range(0, shape[0] - size + 1, stride)
    cols = range(0, shape[1] - size + 1, stride)
    return np.array([(r, c) for r in rows for c in cols])


def embed(model, x, corners, size=64, batch=128):
    """One embedding per patch: the model's 512 features, averaged over the patch (N, 512)."""
    import torch
    out = []
    with torch.no_grad():
        for i in range(0, len(corners), batch):
            cut = np.stack([x[:, r:r + size, c:c + size] for r, c in corners[i:i + batch]])
            out.append(model(torch.from_numpy(cut)).numpy())
    return np.concatenate(out)


def band_statistics(img, corners, size=64):
    """A simple alternative to embeddings: mean and standard deviation of each of the 12 bands in a patch (N, 24)."""
    cut = np.stack([img[:, r:r + size, c:c + size].reshape(img.shape[0], -1) for r, c in corners])
    return np.concatenate([cut.mean(axis=2), cut.std(axis=2)], axis=1)


def patch_labels(classes, corners, size=64, purity=0.6):
    """The most common class in each patch, and its share; -1 where no class reaches `purity`."""
    labels, shares = [], []
    for r, c in corners:
        values, counts = np.unique(classes[r:r + size, c:c + size], return_counts=True)
        k = np.argmax(counts)
        shares.append(counts[k] / counts.sum())
        labels.append(values[k] if shares[-1] >= purity else -1)
    return np.array(labels), np.array(shares)


def cosine(a, b):
    """Cosine similarity of the rows of a with the rows of b (or of a feature map with another, along axis 0)."""
    if a.ndim == 3:
        num = (a * b).sum(axis=0)
        return num / (np.linalg.norm(a, axis=0) * np.linalg.norm(b, axis=0) + 1e-9)
    a = a / (np.linalg.norm(a, axis=1, keepdims=True) + 1e-9)
    b = b / (np.linalg.norm(b, axis=1, keepdims=True) + 1e-9)
    return a @ b.T


# -------------------------------------------------------------------------------------------- figures
def extent_km(profile):
    t, h, w = profile["transform"], profile["height"], profile["width"]
    return [t.c / 1000, (t.c + w * t.a) / 1000, (t.f + h * t.e) / 1000, t.f / 1000]


def km_axes(ax, title=None):
    ax.set_xlabel("Easting (km, UTM 45N)")
    ax.set_ylabel("Northing (km)")
    if title:
        ax.set_title(title)


def credit(fig, text):
    """A source line under the figure (the notebook saves figures with a tight box, so it stays in view)."""
    fig.text(0.01, -0.01, text, fontsize=8, color="0.35", va="top")


def show_classes(ax, arr, extent, classes=WORLDCOVER):
    """Draw a class grid with the colours of classes; return legend handles."""
    import matplotlib.patches as mpatches
    from matplotlib.colors import ListedColormap
    present = [c for c in classes if np.any(arr == c)]
    lookup = np.full(256, np.nan)
    for i, c in enumerate(present):
        lookup[c] = i
    ax.imshow(lookup[np.clip(arr, 0, 255).astype(int)], cmap=ListedColormap([classes[c][1] for c in present]),
              vmin=-0.5, vmax=len(present) - 0.5, extent=extent, interpolation="nearest")
    return [mpatches.Patch(color=classes[c][1], label=classes[c][0]) for c in present]


# ------------------------------------------------------------------------------------------- Prithvi
PRITHVI_REPO = "ibm-nasa-geospatial/Prithvi-EO-2.0-100M-TL"
PRITHVI_DIR = WEIGHTS_DIR / "prithvi_100m_tl"
PRITHVI_BANDS = [1, 2, 3, 8, 10, 11]      # B02 B03 B04 B8A B11 B12 of our 12-band files: Prithvi's six HLS bands
PRITHVI_CREDIT = "Model: Prithvi-EO-2.0-100M-TL (NASA, IBM and Jülich Supercomputing Centre; Apache 2.0)."


def prithvi_files():
    """Prithvi's settings, code and weights (downloaded from Hugging Face on first use, about 455 MB)."""
    PRITHVI_DIR.mkdir(parents=True, exist_ok=True)
    weights = sorted(PRITHVI_DIR.glob("Prithvi_EO_V2_100M_TL.pt")) or sorted(PRITHVI_DIR.glob("*fp16.pt"))
    needed = [f for f in ("config.json", "prithvi_mae.py") if not (PRITHVI_DIR / f).exists()]
    if not weights:
        needed.append("Prithvi_EO_V2_100M_TL.pt")
    if needed:
        from huggingface_hub import hf_hub_download
        print(f"downloading {', '.join(needed)} of {PRITHVI_REPO} from Hugging Face ...")
        for f in needed:
            hf_hub_download(PRITHVI_REPO, f, local_dir=PRITHVI_DIR)
        weights = sorted(PRITHVI_DIR.glob("Prithvi_EO_V2_100M_TL.pt")) or weights
    return weights[0]


def prithvi(full=False, img_size=224, pretrained=True, seed=0):
    """Prithvi-EO-2.0-100M-TL for one date: the encoder (a vision transformer), or with full=True the whole
    masked autoencoder (encoder and decoder). Returns (model, mean, std) with the band means and standard
    deviations used to standardise its input (reflectance x 10000)."""
    import json
    import sys
    import torch
    torch.set_num_threads(os.cpu_count() or 2)
    path = prithvi_files()
    if str(PRITHVI_DIR) not in sys.path:
        sys.path.insert(0, str(PRITHVI_DIR))
    from prithvi_mae import PrithviMAE, PrithviViT
    cfg = json.load(open(PRITHVI_DIR / "config.json"))["pretrained_cfg"]
    torch.manual_seed(seed)
    if full:
        model = PrithviMAE(**dict(cfg, num_frames=1, img_size=img_size))
    else:
        model = PrithviViT(img_size=img_size, patch_size=cfg["patch_size"], num_frames=1, in_chans=cfg["in_chans"],
                           embed_dim=cfg["embed_dim"], depth=cfg["depth"], num_heads=cfg["num_heads"],
                           mlp_ratio=cfg["mlp_ratio"], coords_encoding=[], coords_scale_learn=False)
    if pretrained:
        state = torch.load(path, map_location="cpu", weights_only=True)
        state = {k: v.float() if v.is_floating_point() else v for k, v in state.items() if "pos_embed" not in k}
        if not full:
            state = {k[len("encoder."):]: v for k, v in state.items() if k.startswith("encoder.")}
        result = model.load_state_dict(state, strict=False)
        if [k for k in result.missing_keys if "pos_embed" not in k]:
            raise RuntimeError("Prithvi weights do not fit the model")
    return model.eval(), np.array(cfg["mean"], "float32"), np.array(cfg["std"], "float32")


def prithvi_input(img, mean, std):
    """Prithvi's six bands, standardised: (value x 10000 - mean) / std."""
    return ((img[PRITHVI_BANDS] * 10000 - mean[:, None, None]) / std[:, None, None]).astype("float32")


def prithvi_grid(encoder, x, tile=224, layer=-1, batch=4):
    """Prithvi's embedding of every 16 x 16 pixel cell (160 m) of a whole image: (768, rows // 16, cols // 16).

    The image is cut into tiles of 224 x 224 pixels (14 x 14 tokens) that start on multiples of 16; tiles at
    the right and bottom edges are shifted inwards and overlap their neighbours."""
    import torch
    h, w = x.shape[1:]
    starts = lambda n: sorted(set(list(range(0, n - tile + 1, tile)) + [(n - tile) // 16 * 16]))
    cuts = [(r, c) for r in starts(h) for c in starts(w)]
    k = tile // 16
    grid = np.zeros((encoder.embed_dim, h // 16, w // 16), dtype="float32")
    with torch.no_grad():
        for i in range(0, len(cuts), batch):
            part = cuts[i:i + batch]
            t = torch.from_numpy(np.stack([x[:, r:r + tile, c:c + tile] for r, c in part]))[:, :, None]
            f = encoder.forward_features(t)[layer][:, 1:].reshape(len(part), k, k, -1).numpy()
            for (r, c), ff in zip(part, f):
                grid[:, r // 16:r // 16 + k, c // 16:c // 16 + k] = ff.transpose(2, 0, 1)
    return grid


def prithvi_patch_embeddings(encoder, x, corners, size=64, batch=16):
    """One Prithvi embedding per patch: the patch resized to 224 x 224, the mean of its 196 tokens (N, 768)."""
    import torch
    import torch.nn.functional as F
    out = []
    with torch.no_grad():
        for i in range(0, len(corners), batch):
            t = torch.from_numpy(np.stack([x[:, r:r + size, c:c + size] for r, c in corners[i:i + batch]]))
            t = F.interpolate(t, size=224, mode="bilinear", align_corners=False)
            out.append(encoder.forward_features(t[:, :, None])[-1][:, 1:].mean(dim=1).numpy())
    return np.concatenate(out)


def resnet_patch_embeddings(model, x, corners, size=64, batch=32):
    """One ResNet18 embedding per patch, the patch resized to 224 x 224 (the size the model was trained on)."""
    import torch
    import torch.nn.functional as F
    out = []
    with torch.no_grad():
        for i in range(0, len(corners), batch):
            t = torch.from_numpy(np.stack([x[:, r:r + size, c:c + size] for r, c in corners[i:i + batch]]))
            out.append(model(F.interpolate(t, size=224, mode="bilinear", align_corners=False)).numpy())
    return np.concatenate(out)


# ----------------------------------------------------------------------------------- landslides (5)
LANDSLIDE_POLYGONS = MODULE.parent / "landslide_detection" / "data" / "landslides_gnyawali_2015.gpkg"
TAKE_LAYERS = [2, 5, 8, 11]               # Prithvi layers whose tokens the segmentation head uses


def helambu():
    """Helambu: image (12 bands), labels (1 = landslide), valid cells, the module's blocks and their parts."""
    import geopandas as gpd
    from rasterio import features
    img, profile = read_s2("s2_helambu_2015_all")
    shape = img.shape[1:]
    inv = gpd.read_file(LANDSLIDE_POLYGONS, layer="landslides")
    inv = inv[inv["region"] == "helambu"].to_crs(profile["crs"])
    label = features.rasterize(((g, 1) for g in inv.geometry), out_shape=shape, transform=profile["transform"],
                               dtype="uint8")
    valid = (img > 0).all(axis=0)
    # the blocks of the landslide detection module: 200 x 200 cells, split with seed 0 into 60 / 20 / 20 %
    blocks = (np.arange(shape[0])[:, None] // 200) * 1000 + np.arange(shape[1])[None, :] // 200
    ids = np.unique(blocks)
    np.random.default_rng(0).shuffle(ids)
    part = {int(b): "train" if i < 0.6 * len(ids) else "val" if i < 0.8 * len(ids) else "test" for i, b in enumerate(ids)}
    return img, profile, label, valid, blocks, part, inv


def cut_tiles(x, target, part, which, n, seed, tile=128):
    """Random tiles inside the blocks of one part; every second tile holds landslides (as in the benchmark)."""
    shape = target.shape
    rng = np.random.default_rng(seed)
    ids = [b for b, p in part.items() if p == which]
    X, Y, corners, tries = [], [], [], 0
    while len(X) < n and tries < n * 400:
        tries += 1
        b = ids[rng.integers(len(ids))]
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
        corners.append((r, c))
    return np.stack(X), np.stack(Y), corners


def token_features(encoder, tiles, batch=8):
    """Tokens of the layers in TAKE_LAYERS for each tile, as grids: (n, 4 x 768, tile/16, tile/16), float16."""
    import torch
    device = next(encoder.parameters()).device
    out = []
    with torch.no_grad():
        for i in range(0, len(tiles), batch):
            t = torch.from_numpy(tiles[i:i + batch]).to(device)
            n, _, h, w = t.shape
            feats = encoder.forward_features(t[:, :, None])
            grids = [feats[k][:, 1:].transpose(1, 2).reshape(n, -1, h // 16, w // 16) for k in TAKE_LAYERS]
            out.append(torch.cat(grids, 1).half().cpu().numpy())
    return np.concatenate(out)


def segmentation_head(n_in=6, dim=768):
    """A light decoder on Prithvi's tokens: the 4 layers are merged, upsampled 16 times in two steps, with a
    shallow convolutional stem on the 6 input bands for detail."""
    import torch
    import torch.nn as nn
    import torch.nn.functional as F

    class Head(nn.Module):
        def __init__(self):
            super().__init__()
            block = lambda i, o: nn.Sequential(nn.Conv2d(i, o, 3, padding=1), nn.BatchNorm2d(o), nn.ReLU(inplace=True))
            self.merge = nn.Sequential(nn.Conv2d(4 * dim, 256, 1), nn.BatchNorm2d(256), nn.ReLU(inplace=True))
            self.stem1 = block(n_in, 32)
            self.stem2 = nn.Sequential(nn.MaxPool2d(2), block(32, 64), nn.MaxPool2d(2), block(64, 64))
            self.u1, self.u2, self.u3, self.u4 = block(256, 128), block(128 + 64, 64), block(64, 48), block(48 + 32, 32)
            self.out = nn.Conv2d(32, 1, 1)

        def forward(self, tokens, x):
            y = self.merge(tokens.float())                                            # 1/16 of the pixels
            s1 = self.stem1(x)                                                        # full resolution
            s4 = self.stem2(s1)                                                       # 1/4
            y = self.u2(torch.cat([self.u1(F.interpolate(y, scale_factor=4, mode="bilinear")), s4], 1))
            y = self.u4(torch.cat([self.u3(F.interpolate(y, scale_factor=4, mode="bilinear")), s1], 1))
            return self.out(y)[:, 0]

    return Head()


def landslide_loss(logits, y):
    """Binary cross-entropy plus Dice loss; cells marked 255 are ignored."""
    import torch
    import torch.nn.functional as F
    m = (y != 255).float()
    t = (y == 1).float()
    bce = (F.binary_cross_entropy_with_logits(logits, t, reduction="none") * m).sum() / m.sum()
    p = torch.sigmoid(logits) * m
    return bce + 1 - (2 * (p * t).sum() + 1) / (p.sum() + t.sum() + 1)


def pixel_scores(predicted, truth):
    """Precision, recall and F1 of the landslide class, from two boolean arrays."""
    tp, fp, fn = int((predicted & truth).sum()), int((predicted & ~truth).sum()), int((~predicted & truth).sum())
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    return {"precision": p, "recall": r, "F1": 2 * p * r / (p + r) if p + r else 0.0}


def predict_landslides(encoder, head, x, tile=128, batch=8):
    """Landslide probability of a whole image: overlapping tiles (half a tile apart), averaged."""
    import torch
    shape = x.shape[1:]
    prob, count = np.zeros(shape, "float32"), np.zeros(shape, "float32")
    starts = lambda n: sorted(set(list(range(0, n - tile + 1, tile // 2)) + [n - tile]))
    cuts = [(r, c) for r in starts(shape[0]) for c in starts(shape[1])]
    head.eval()
    device = next(head.parameters()).device
    with torch.no_grad():
        for i in range(0, len(cuts), batch):
            part = cuts[i:i + batch]
            t = np.stack([x[:, r:r + tile, c:c + tile] for r, c in part])
            tokens = torch.from_numpy(token_features(encoder, t, batch)).to(device)
            p = torch.sigmoid(head(tokens, torch.from_numpy(t).to(device))).cpu().numpy()
            for (r, c), q in zip(part, p):
                prob[r:r + tile, c:c + tile] += q
                count[r:r + tile, c:c + tile] += 1
    return prob / count
