"""Download the data and the model weights for the GeoAI foundation models module.

Five parts (all images on 10 m grids in UTM 45N, EPSG:32645):

    weights     two pretrained models from the SSL4EO-S12 project (Wang et al. 2022), converted
                for timm by the TorchGeo team, from Hugging Face (about 45 MB each), into weights/:
                  resnet18_sentinel2_all_moco-59bfdff9.pth   13 Sentinel-2 bands
                  resnet18_sentinel2_rgb_moco-e3a335e3.pth   red, green, blue only
                Each file is checked against the start of its SHA-256 checksum (in its name).

    kathmandu   s2_kathmandu.tif: the clearest single Sentinel-2 L2A day of November 2023 to
                January 2024 over a 16 x 20 km box from Kathmandu to the Shivapuri hills, all 12
                bands of L2A at 10 m (B01 B02 B03 B04 B05 B06 B07 B08 B8A B09 B11 B12; reflectance
                x 10000, uint16, 0 = no data), with scl_kathmandu.tif (the scene classification:
                clouds, shadows) and worldcover_kathmandu.tif (ESA WorldCover 2021, 10 m).

    season      s2_kathmandu_spring.tif: the clearest day of March to May 2024 over the middle
                8 x 8 km of the same box, same bands: the same place in another season.

    melamchi    s2_melamchi_2020.tif and s2_melamchi_2021.tif: the clearest days of November to
                February before and after the Melamchi flood of 15 June 2021, over a 10 x 13 km
                box from Melamchi Bazaar up the valley, same bands, with worldcover_melamchi.tif.

    helambu     s2_helambu_2015_all.tif: all 12 bands of the Sentinel-2 day used by the landslide
                detection module (28 December 2015), on exactly its Helambu grid, so that its
                landslide polygons can be used as labels.

plus scenes_geoai.csv: which scenes were used.

Sentinel-2 note. From 25 January 2022 (processing baseline 04.00) Sentinel-2 L2A values carry
an offset of +1000. This script removes it, so all dates match.

It uses Microsoft Planetary Computer and Hugging Face, which need no account. Run it once,
inside the PyGILE-Plus container, from this folder:

    python get_geoai_data.py                    everything
    python get_geoai_data.py weights helambu    some parts only
    python get_geoai_data.py prithvi            NASA/IBM Prithvi-EO-2.0-100M-TL: its code, settings and
                                                weights (about 400 MB) into weights/prithvi_100m_tl/, then a
                                                check that it loads in this container

or, in a notebook in this folder:  %run get_geoai_data.py

Expect about 150 MB of images, 90 MB of weights, and 10 to 30 minutes.

Credits: "Contains modified Copernicus Sentinel data 2015-2024, processed by ESA." ESA
WorldCover 2021, CC BY 4.0. SSL4EO-S12 weights: Wang, Y. et al. (2022), arXiv:2211.07044,
CC BY 4.0, https://github.com/zhu-xlab/SSL4EO-S12; timm versions by TorchGeo.
"""
import hashlib
import logging
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("GDAL_HTTP_MAX_RETRY", "5")      # retry a read that the network cut short
os.environ.setdefault("GDAL_HTTP_RETRY_DELAY", "3")

missing = []
for module, package in [("pystac_client", "pystac-client"), ("planetary_computer", "planetary-computer"),
                        ("odc.stac", "odc-stac"), ("requests", "requests")]:
    try:
        __import__(module)
    except ImportError:
        missing.append(package)
if missing:
    sys.exit("Missing libraries. Install them first, then run this script again:\n\n"
             f"    pip install {' '.join(missing)}\n")

import numpy as np
import pandas as pd
import planetary_computer
import pystac_client
import rasterio
import requests
import xarray as xr
from odc.geo.geobox import GeoBox
from odc.stac import load
from rasterio.warp import transform_bounds

try:
    HERE = Path(__file__).resolve().parent     # run as a script, or with %run in a notebook
    ARGS = sys.argv[1:]
except NameError:
    HERE = Path.cwd()                          # pasted into a notebook: the notebook's folder
    ARGS = []                                  # a notebook's own arguments are not ours

CRS = "EPSG:32645"
BANDS = ["B01", "B02", "B03", "B04", "B05", "B06", "B07", "B08", "B8A", "B09", "B11", "B12"]
KATHMANDU = (85.24, 27.62, 85.40, 27.80)       # west, south, east, north (degrees)
SPRING = (85.28, 27.67, 85.36, 27.74)          # the middle 8 x 8 km of it
MELAMCHI = (85.52, 27.81, 85.62, 27.93)        # Melamchi Bazaar to Talamarang and up the valley
HELAMBU = (354910, 3094060, 366880, 3107500)   # the landslide detection module's grid (UTM 45N, m)
S2_GOOD_SCL = [2, 4, 5, 6, 7, 11]              # dark area, vegetation, bare, water, unclassified, snow: a clear view
WEIGHTS = {"resnet18_sentinel2_all_moco-59bfdff9.pth": "torchgeo/resnet18_sentinel2_all_moco",
           "resnet18_sentinel2_rgb_moco-e3a335e3.pth": "torchgeo/resnet18_sentinel2_rgb_moco"}

PARTS = ["weights", "kathmandu", "season", "melamchi", "helambu", "prithvi"]
PRITHVI_REPO = "ibm-nasa-geospatial/Prithvi-EO-2.0-100M-TL"
ONLY = ARGS
if ONLY and not set(ONLY) <= set(PARTS):
    sys.exit(f"Unknown part. Choose from: {', '.join(PARTS)}")
want = lambda part: not ONLY or part in ONLY
rows = []
logging.getLogger("odc").setLevel(logging.CRITICAL)            # failed reads are reported briefly below


def grid_for(bbox, res=10):
    left, bottom, right, top = transform_bounds("EPSG:4326", CRS, *bbox)
    snap = lambda v, f: f(v / res) * res
    return GeoBox.from_bbox((snap(left, np.floor), snap(bottom, np.floor), snap(right, np.ceil), snap(top, np.ceil)),
                            CRS, resolution=res)


def save(array, path, nodata, band_names, gbox, credit):
    array = np.asarray(array)
    if array.ndim == 2:
        array = array[None]
    profile = {"driver": "GTiff", "height": array.shape[1], "width": array.shape[2], "count": array.shape[0],
               "dtype": array.dtype, "crs": CRS, "transform": gbox.affine, "nodata": nodata,
               "compress": "deflate", "predictor": 2, "tiled": True}
    with rasterio.open(path, "w", **profile) as dst:
        dst.write(array)
        dst.descriptions = tuple(band_names)
        dst.update_tags(credit=credit)
    print(f"    saved {path.name}: {array.shape[0]} band(s), {array.shape[1]} rows x {array.shape[2]} columns, "
          f"{path.stat().st_size / 1e6:.1f} MB")


def load_robust(items, label, **kwargs):
    """odc.stac.load(...).compute() with three tries; then one item at a time, skipping unreadable items."""
    for attempt in (1, 2, 3):
        try:
            return load([planetary_computer.sign(it) for it in items], chunks={}, **kwargs).compute()
        except Exception as e:
            print(f"    {label}: read failed (try {attempt} of 3, {type(e).__name__}); waiting 10 s")
            time.sleep(10)
    parts = []
    for it in items:
        try:
            parts.append(load([planetary_computer.sign(it)], chunks={}, **kwargs).compute())
        except Exception as e:
            print(f"    {label}: skipped {it.id} ({type(e).__name__})")
    if not parts:
        return None
    return xr.concat(parts, dim="time").groupby("time").max()


def harmonise(values, baseline):
    """Remove the +1000 offset of processing baseline 04.00 and later."""
    if baseline >= 4.0:
        return np.where(values > 0, np.clip(values.astype("int32") - 1000, 1, None), 0).astype("uint16")
    return values.astype("uint16")


def clearest_day(bbox, dates, name, gbox, max_cloud=30, day=None):
    """All 12 bands of the clearest single Sentinel-2 L2A day in a date range (or of a given day)."""
    if catalog is None:
        sys.exit("No connection to Planetary Computer.")
    box = tuple(gbox.extent.boundingbox)[:4]                 # left, bottom, right, top (m)
    search_bbox = transform_bounds(CRS, "EPSG:4326", *box)
    items = list(catalog.search(collections=["sentinel-2-l2a"], bbox=search_bbox, datetime=dates,
                                query={"eo:cloud_cover": {"lt": max_cloud}}).items())
    print(f"  Sentinel-2 {dates}: {len(items)} candidate scenes")
    if not items:
        sys.exit("No scene found. Please send me this output.")
    if day is None:
        check = GeoBox.from_bbox(box, CRS, resolution=60)
        scl = load_robust(items, "cloud check", bands=["SCL"], geobox=check, groupby="solar_day", resampling="nearest")["SCL"]
        clear = scl.isin(S2_GOOD_SCL).mean(dim=["y", "x"]).to_pandas().sort_values(ascending=False)
        clear.index = [f"{d:%Y-%m-%d}" for d in clear.index]       # look days up by date, not by time of day
        print("    clearest days:", ", ".join(f"{d} {c * 100:.0f}%" for d, c in clear.head(4).items()))
        order = list(clear.index)
    else:
        order, clear = [day], pd.Series({day: np.nan})
    for d in order:                                          # the clearest day that can be read in full
        day_items = [it for it in items if it.datetime.strftime("%Y-%m-%d") == d]
        ds = load_robust(day_items, d, bands=BANDS + ["SCL"], geobox=gbox, groupby="solar_day",
                         resampling={"SCL": "nearest", "*": "bilinear"})
        if ds is None:
            continue
        ds = ds.isel(time=0)
        base = max(float(it.properties.get("s2:processing_baseline", "0") or 0) for it in day_items)
        stack = np.stack([harmonise(ds[b].values, base) for b in BANDS])
        if (stack[1] > 0).mean() < 0.98:
            print(f"    {d}: data in only {(stack[1] > 0).mean() * 100:.0f}% of the box; trying the next day")
            continue
        scl = ds["SCL"].values.astype("uint8")
        print(f"    {name}: {d}, {len(day_items)} scene(s), baseline {base}, "
              f"clear {np.isin(scl, S2_GOOD_SCL).mean() * 100:.1f}% of the box")
        for it in day_items:
            rows.append({"part": name, "date": d, "scene_id": it.id, "baseline": base,
                         "clear_pct": round(float(np.isin(scl, S2_GOOD_SCL).mean()) * 100, 1)})
        return stack, scl, d
    sys.exit("No day could be read in full. Please send me this output.")


def worldcover(gbox, path):
    bbox = transform_bounds(CRS, "EPSG:4326", *tuple(gbox.extent.boundingbox)[:4])
    items = list(catalog.search(collections=["esa-worldcover"], bbox=bbox, datetime="2021-01-01/2021-12-31").items())
    ds = load_robust(items, "WorldCover", bands=["map"], geobox=gbox, resampling="nearest")
    save(ds["map"].max("time").values.astype("uint8"), path, 0, ["WorldCover 2021"], gbox, "ESA WorldCover 2021, CC BY 4.0")


catalog = None
if any(want(p) for p in PARTS[1:]):
    catalog = pystac_client.Client.open("https://planetarycomputer.microsoft.com/api/stac/v1",
                                        modifier=planetary_computer.sign_inplace)
S2_CREDIT = "Contains modified Copernicus Sentinel data, processed by ESA. Reflectance x 10000."

if want("weights"):
    print("\n=== Pretrained weights (Hugging Face)")
    folder = HERE / "weights"
    folder.mkdir(exist_ok=True)
    for name, repo in WEIGHTS.items():
        path = folder / name
        if not path.exists():
            url = f"https://huggingface.co/{repo}/resolve/main/{name}"
            for attempt in (1, 2, 3):
                try:
                    with requests.get(url, stream=True, timeout=300) as r:
                        r.raise_for_status()
                        with open(str(path) + ".part", "wb") as f:
                            for chunk in r.iter_content(1 << 20):
                                f.write(chunk)
                    Path(str(path) + ".part").replace(path)
                    break
                except Exception as e:
                    print(f"  {name}: download failed (try {attempt} of 3, {type(e).__name__}); waiting 20 s")
                    time.sleep(20)
            else:
                sys.exit("Could not download the weights. Please send me this output.")
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        expected = name.rsplit("-", 1)[1].split(".")[0]
        status = "checksum OK" if digest.startswith(expected) else f"CHECKSUM DIFFERS ({digest[:8]}, expected {expected})"
        print(f"  {name}: {path.stat().st_size / 1e6:.1f} MB, {status}")

if want("prithvi"):
    print("\n=== Prithvi-EO-2.0-100M-TL (NASA / IBM, Hugging Face)")
    import importlib
    import platform
    import torch
    print(f"  python {platform.python_version()}, torch {torch.__version__}, CPU threads {os.cpu_count()}, "
          f"GPU available: {torch.cuda.is_available()}" + (f" ({torch.cuda.get_device_name(0)})" if torch.cuda.is_available() else ""))
    for name in ["timm", "einops", "huggingface_hub", "yaml"]:
        try:
            mod = importlib.import_module(name)
            print(f"  {name}: {getattr(mod, '__version__', 'installed')}")
        except ImportError:
            print(f"  {name}: NOT INSTALLED")
    from huggingface_hub import hf_hub_download, list_repo_files
    folder = HERE / "weights" / "prithvi_100m_tl"
    folder.mkdir(parents=True, exist_ok=True)
    files = list_repo_files(PRITHVI_REPO)
    print("  files in the repository:", ", ".join(files))
    wanted = [f for f in files if f in ("config.json", "prithvi_mae.py") or f.endswith(".pt")]
    for f in wanted:
        for attempt in (1, 2, 3):
            try:
                path = Path(hf_hub_download(PRITHVI_REPO, f, local_dir=folder))
                break
            except Exception as e:
                print(f"  {f}: download failed (try {attempt} of 3, {type(e).__name__}); waiting 20 s")
                time.sleep(20)
        else:
            sys.exit("Could not download Prithvi. Please send me this output.")
        print(f"  {f}: {path.stat().st_size / 1e6:.1f} MB, sha256 {hashlib.sha256(path.read_bytes()).hexdigest()[:12]}")
    # Does it load here?
    try:
        import json
        import torch
        sys.path.insert(0, str(folder))
        from prithvi_mae import PrithviMAE
        cfg = json.load(open(folder / "config.json"))["pretrained_cfg"]
        print("  settings:", {k: cfg[k] for k in ("img_size", "patch_size", "embed_dim", "depth", "bands", "mean", "std")
                               if k in cfg})
        cfg = dict(cfg, num_frames=1)
        model = PrithviMAE(**cfg)
        weights = [f for f in wanted if f.endswith(".pt")][0]
        state = torch.load(folder / weights, map_location="cpu", weights_only=True)
        state = {k: v for k, v in state.items() if "pos_embed" not in k}     # recomputed for one date
        result = model.load_state_dict(state, strict=False)
        n = sum(p.numel() for p in model.parameters()) / 1e6
        print(f"  loaded: {n:.0f} million parameters; missing {len(result.missing_keys)} "
              f"(e.g. {result.missing_keys[:3]}), unexpected {len(result.unexpected_keys)} (e.g. {result.unexpected_keys[:3]})")
        model.eval()
        x = torch.zeros(1, len(cfg.get("bands", range(6))), 1, 224, 224)
        t0 = time.time()
        with torch.no_grad():
            feats = model.forward_features(x) if hasattr(model, "forward_features") else model.encoder.forward_features(x)
        shapes = [tuple(f.shape) for f in feats] if isinstance(feats, (list, tuple)) else tuple(feats.shape)
        print(f"  one 224 x 224 image through the encoder on the CPU: {time.time() - t0:.1f} s; output {str(shapes)[:120]}")
    except Exception as e:
        import traceback
        print("  LOADING FAILED:", type(e).__name__, e)
        traceback.print_exc()

if want("kathmandu"):
    print("\n=== Kathmandu, one clear winter day")
    g = grid_for(KATHMANDU)
    stack, scl, d = clearest_day(KATHMANDU, "2023-11-01/2024-01-31", "kathmandu", g)
    save(stack, HERE / "s2_kathmandu.tif", 0, BANDS, g, f"{S2_CREDIT} Sentinel-2 L2A {d}.")
    save(scl, HERE / "scl_kathmandu.tif", 0, ["SCL"], g, f"Sentinel-2 L2A scene classification {d}.")
    worldcover(g, HERE / "worldcover_kathmandu.tif")

if want("season"):
    print("\n=== Kathmandu centre, one clear spring day")
    g = grid_for(SPRING)
    stack, scl, d = clearest_day(SPRING, "2024-03-01/2024-05-31", "season", g)
    save(stack, HERE / "s2_kathmandu_spring.tif", 0, BANDS, g, f"{S2_CREDIT} Sentinel-2 L2A {d}.")

if want("melamchi"):
    print("\n=== Melamchi, before and after the flood of 15 June 2021")
    g = grid_for(MELAMCHI)
    for year, dates in [("2020", "2020-11-01/2021-02-28"), ("2021", "2021-11-01/2022-02-28")]:
        stack, scl, d = clearest_day(MELAMCHI, dates, f"melamchi {year}", g)
        save(stack, HERE / f"s2_melamchi_{year}.tif", 0, BANDS, g, f"{S2_CREDIT} Sentinel-2 L2A {d}.")
    worldcover(g, HERE / "worldcover_melamchi.tif")

if want("helambu"):
    print("\n=== Helambu, 28 December 2015, all bands")
    left, bottom, right, top = HELAMBU
    g = GeoBox.from_bbox((left, bottom, right, top), CRS, resolution=10)
    stack, scl, d = clearest_day(None, "2015-12-28", "helambu", g, max_cloud=100, day="2015-12-28")
    save(stack, HERE / "s2_helambu_2015_all.tif", 0, BANDS, g, f"{S2_CREDIT} Sentinel-2 L2A {d}.")

if rows:
    path = HERE / "scenes_geoai.csv"
    old = pd.read_csv(path) if path.exists() else pd.DataFrame()
    new = pd.DataFrame(rows)
    if len(old):
        old = old[~old["part"].isin(new["part"].unique())]
    pd.concat([old, new]).to_csv(path, index=False)
    print(f"\nsaved {path.name}")
print("\nDone. Please send me all the files this script saved in this folder (not the weights folder: "
      "send the two .pth files from weights/ separately).")
