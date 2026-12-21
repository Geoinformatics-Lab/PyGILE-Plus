"""Shared code for the water resources module.

The notebooks explain each step as they use it; this file keeps one copy of the
code so that all notebooks use exactly the same steps.
"""
import shutil
import subprocess
from pathlib import Path

import numpy as np
import rasterio
from scipy import ndimage as ndi
from skimage.filters import threshold_otsu

MODULE = Path(__file__).resolve().parent
DATA = MODULE / "data"
OUT = MODULE / "outputs"
CELL_KM2 = 0.02 * 0.02                    # one 20 m cell in km²

FLOODS = {
    "koshi": {"before": "20240919", "after": "20241001", "s2": "20241008",
              "title": "Koshi, Sunsari and Saptari", "event": "record Koshi flow, 28 September 2024"},
    "rapti": {"before": "20170806", "after": "20170818", "s2": None,
              "title": "West Rapti, Banke", "event": "West Rapti flood, 12 to 14 August 2017"},
}
S1_CREDIT = "Contains modified Copernicus Sentinel data, processed by ESA."
S2_CREDIT = "Contains modified Copernicus Sentinel data, processed by ESA."
GSW_CREDIT = "Permanent water: JRC Global Surface Water (Pekel et al., 2016)."
DEM_CREDIT = "Copernicus DEM GLO-30 (DLR, Airbus, ESA)."
WC_CREDIT = "ESA WorldCover 2021 (CC BY 4.0)."

# WorldCover classes: code -> (name, colour)
WORLDCOVER = {10: ("Tree cover", "#006400"), 20: ("Shrubland", "#ffbb22"), 30: ("Grassland", "#ffff4c"),
              40: ("Cropland", "#f096ff"), 50: ("Built-up", "#fa0000"), 60: ("Bare / sparse", "#b4b4b4"),
              70: ("Snow and ice", "#f0f0f0"), 80: ("Permanent water", "#0064c8"),
              90: ("Herbaceous wetland", "#0096a0"), 95: ("Mangroves", "#00cf75"), 100: ("Moss and lichen", "#fae6a0")}


# ------------------------------------------------------------------ reading
def read(path, band=None):
    """A GeoTIFF as float32 with NaN for no data; returns (array, profile)."""
    with rasterio.open(path) as src:
        a = src.read().astype("float32") if band is None else src.read(band).astype("float32")
        if src.nodata is not None:
            a[a == src.nodata] = np.nan
        return a, src.profile


def read_s1(box, date):
    """Sentinel-1 VV and VH in dB (float32, NaN = no data) and the grid's profile."""
    a, profile = read(DATA / f"s1_{box}_{date}.tif")
    return a[0] / 100, a[1] / 100, profile


def extent_km(profile):
    """[left, right, bottom, top] in km, for imshow(extent=...)."""
    t, w, h = profile["transform"], profile["width"], profile["height"]
    return [t.c / 1000, (t.c + w * t.a) / 1000, (t.f + h * t.e) / 1000, t.f / 1000]


def km_axes(ax, title=None):
    ax.set_xlabel("Easting (km, UTM 45N)")
    ax.set_ylabel("Northing (km)")
    if title:
        ax.set_title(title)


def credit(fig, text):
    """A source line under the figure (the notebook saves figures with a tight box, so it stays in view)."""
    fig.text(0.01, -0.01, text, fontsize=8, color="0.35", va="top")


# ------------------------------------------------------------------ radar
def to_linear(db):
    return np.power(10.0, db / 10.0)


def to_db(linear):
    return 10.0 * np.log10(np.maximum(linear, 1e-6))


def lee_filter(db, size=5, looks=9.0):
    """Lee speckle filter in linear power, returned in dB.

    In each size x size window, a cell keeps more of its own value where the window
    varies more than speckle alone would make it vary (an edge or a feature), and
    takes more of the window mean where it does not (speckle on a uniform surface).
    looks is the equivalent number of looks of the image (speckle variance = mean**2 / looks);
    notebook 1 estimates it at about 9 for these images.
    """
    valid = np.isfinite(db)
    lin = np.where(valid, to_linear(db), 0.0)
    weight = np.maximum(ndi.uniform_filter(valid.astype("float32"), size), 1e-6)
    mean = ndi.uniform_filter(lin, size) / weight
    mean_sq = ndi.uniform_filter(lin * lin, size) / weight
    var = np.maximum(mean_sq - mean * mean, 0.0)
    k = np.clip((var - mean * mean / looks) / np.maximum(var * (1 + 1 / looks), 1e-20), 0, 1)
    out = to_db(mean + k * (lin - mean))
    out[~valid] = np.nan
    return out.astype("float32")


def equivalent_looks(db, size=7):
    """Median of mean**2 / variance (linear power) over the most uniform windows: an estimate of the looks."""
    lin = np.nan_to_num(to_linear(db))
    mean = ndi.uniform_filter(lin, size)
    var = np.maximum(ndi.uniform_filter(lin * lin, size) - mean ** 2, 1e-20)
    enl = (mean ** 2 / var)[size::size, size::size]
    enl = enl[np.isfinite(enl)]
    return float(np.median(enl[enl > np.percentile(enl, 75)]))   # the quietest quarter: uniform ground


def dark_tiles(db, seed=-18.0, tile=50, low=0.2, high=0.8):
    """Tiles (row, col of their top-left cell) in which between low and high of the cells are darker than seed."""
    found = []
    for r in range(0, db.shape[0] - tile + 1, tile):
        for c in range(0, db.shape[1] - tile + 1, tile):
            x = db[r:r + tile, c:c + tile]
            x = x[np.isfinite(x)]
            if x.size >= 0.9 * tile * tile and low <= np.mean(x < seed) <= high:
                found.append((r, c))
    return found


def water_threshold(db, seed=-18.0, tile=50):
    """Otsu's threshold, computed only on tiles that hold both water and land (see dark_tiles)."""
    tiles = dark_tiles(db, seed, tile)
    if not tiles:
        raise ValueError("No tile holds both water and land; try a higher seed or smaller tiles.")
    cells = np.concatenate([db[r:r + tile, c:c + tile].ravel() for r, c in tiles])
    return float(threshold_otsu(cells[np.isfinite(cells)])), tiles


def remove_small(mask, min_cells):
    """Drop connected patches (8 neighbours) smaller than min_cells."""
    labels, n = ndi.label(mask, structure=np.ones((3, 3)))
    if n == 0:
        return mask
    sizes = ndi.sum(mask, labels, np.arange(1, n + 1))
    return np.isin(labels, np.nonzero(sizes >= min_cells)[0] + 1)


def slope_deg(dem, cell=20.0):
    dy, dx = np.gradient(dem, cell)
    return np.degrees(np.arctan(np.hypot(dx, dy)))


def whitebox_exe():
    exe = shutil.which("whitebox_tools") or "/opt/conda/envs/pygile/bin/whitebox_tools"
    if not Path(exe).exists():
        raise FileNotFoundError("whitebox_tools not found; it is part of the PyGILE-Plus image.")
    return exe


def run_whitebox(tool, args, work, tries=5):
    """Run one WhiteboxTools tool in the folder work. WhiteboxTools 2.4 sometimes stops with
    "Error unwrapping 'output'" (a race between its threads when it hands back the result);
    running the tool again works, so this tries up to `tries` times."""
    for attempt in range(1, tries + 1):
        run = subprocess.run([whitebox_exe(), f"-r={tool}", f"--wd={work}", "-v=false", *args],
                             capture_output=True, text=True)
        if run.returncode == 0:
            return
        if "unwrapping" not in run.stderr or attempt == tries:
            raise RuntimeError(f"WhiteboxTools {tool} failed:\n{run.stderr[-1500:]}")


def height_above_drainage(box, stream_cells=5000):
    """HAND: height of each cell above the stream cell it drains to, in metres (WhiteboxTools).

    Steps: breach depressions (least-cost paths of up to 100 cells, the rest filled), D8 flow
    directions, flow accumulation, streams where more than stream_cells cells drain through
    (5000 cells of 20 m = 2 km²), elevation above stream. Results are kept in outputs/; a second
    call reads them.
    """
    work = OUT / f"hand_{box}"
    hand_path = work / f"hand_{stream_cells}.tif"
    if not hand_path.exists():
        work.mkdir(parents=True, exist_ok=True)
        dem, profile = read(DATA / f"dem_{box}.tif", 1)
        plain = dict(profile, compress=None, tiled=False, nodata=-9999.0)   # WhiteboxTools cannot read every compression
        for key in ["predictor", "blockxsize", "blockysize"]:
            plain.pop(key, None)
        with rasterio.open(work / "dem.tif", "w", **plain) as dst:
            dst.write(np.nan_to_num(dem, nan=-9999.0), 1)
        try:                                   # breach depressions over at most 100 cells, fill the rest
            run_whitebox("BreachDepressionsLeastCost", ["--dem=dem.tif", "-o=breached.tif", "--dist=100", "--fill"],
                         work, tries=25)
        except RuntimeError:                   # a close equivalent (97.7% the same HAND <= 15 m in the Koshi box)
            print("BreachDepressionsLeastCost kept failing; using BreachDepressions (100 cells) and FillDepressions")
            run_whitebox("BreachDepressions", ["--dem=dem.tif", "-o=breached_part.tif", "--max_length=100", "--fill_pits"], work)
            run_whitebox("FillDepressions", ["--dem=breached_part.tif", "-o=breached.tif", "--fix_flats"], work)
        steps = [["D8Pointer", "-i=breached.tif", "-o=d8.tif"],
                 ["D8FlowAccumulation", "-i=d8.tif", "--pntr", "-o=accumulation.tif", "--out_type=cells"],
                 ["ExtractStreams", "--flow_accum=accumulation.tif", "-o=streams.tif", f"--threshold={stream_cells}"],
                 ["ElevationAboveStream", "--dem=breached.tif", "--streams=streams.tif", f"-o={hand_path.name}"]]
        for tool, *args in steps:
            run_whitebox(tool, args, work)
    hand, _ = read(hand_path, 1)
    return hand


def flood_workflow(box, seed=-18.0, change_db=-3.0, permanent_pct=75, max_hand=15.0, max_slope=5.0,
                   min_cells=10, filter_size=5):
    """All steps of notebook 2 for one box. Returns a dict of arrays and numbers.

    water    VV (Lee-filtered) below a threshold from Otsu on tiles with water and land
    new      water after, not water before, darker by more than change_db, not permanent
             water (JRC occurrence >= permanent_pct), not high above drainage (HAND > max_hand m)
             nor steep (slope > max_slope degrees), in patches of at least min_cells cells
    """
    info = FLOODS[box]
    vv_b, _, profile = read_s1(box, info["before"])
    vv_a, _, _ = read_s1(box, info["after"])
    before, after = lee_filter(vv_b, filter_size), lee_filter(vv_a, filter_size)
    t_before, _ = water_threshold(before, seed)
    t_after, _ = water_threshold(after, seed)
    water_b, water_a = before < t_before, after < t_after
    gsw, _ = read(DATA / f"gsw_{box}.tif", 1)
    permanent = gsw >= permanent_pct                 # NaN (no data) compares as False
    dem, _ = read(DATA / f"dem_{box}.tif", 1)
    hand = height_above_drainage(box)
    slope = slope_deg(dem)
    too_high = (hand > max_hand) | (slope > max_slope)  # NaN compares as False: kept
    change = after - before
    candidate = water_a & ~water_b & (change < change_db) & ~permanent
    new = remove_small(candidate & ~too_high, min_cells)
    return {"profile": profile, "before": before, "after": after, "t_before": t_before, "t_after": t_after,
            "water_before": water_b, "water_after": water_a, "permanent": permanent, "hand": hand,
            "slope": slope, "change": change, "candidate": candidate, "too_high": too_high, "new": new,
            "new_km2": float(new.sum() * CELL_KM2)}


def save_classes(path, flood, profile):
    """One uint8 map: 0 dry, 1 permanent water, 2 water before and after, 3 new flood water, 255 no data."""
    classes = np.zeros(flood["new"].shape, dtype="uint8")
    classes[flood["water_before"] & flood["water_after"]] = 2
    classes[flood["permanent"]] = 1
    classes[flood["new"]] = 3
    classes[~np.isfinite(flood["after"])] = 255
    out = dict(profile, dtype="uint8", count=1, nodata=255, compress="deflate", predictor=2)
    with rasterio.open(path, "w", **out) as dst:
        dst.write(classes, 1)
        dst.update_tags(classes="0 dry, 1 permanent water, 2 water before and after, 3 new flood water")
    return classes


# ------------------------------------------------------------------ Phewa Lake
def read_phewa():
    """The monthly Sentinel-2 series of Phewa Lake as reflectance (float32, NaN = masked)."""
    import xarray as xr
    ds = xr.open_dataset(DATA / "s2_phewa_monthly.nc")
    bands = ["B02", "B03", "B04", "B05", "B08", "B11"]
    out = xr.Dataset({b: (ds[b].where(ds[b] > 0) / 10000).astype("float32") for b in bands})
    out = out.assign_coords(time=ds.time.values)
    return out


def normalised_difference(a, b):
    return (a - b) / (a + b)
