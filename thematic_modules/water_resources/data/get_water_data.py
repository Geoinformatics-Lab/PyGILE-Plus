"""Download the data for the water resources module.

Two parts:

1. Floods seen by radar (Sentinel-1), for two boxes in the Terai:

    koshi    Sunsari and Saptari around the Koshi barrage: before (19 Sep 2024) and
             after (1 Oct 2024) the record Koshi flow of 28 September 2024
    rapti    Banke around Nepalgunj: before (6 Aug 2017) and after (18 Aug 2017)
             the West Rapti flood of 12 to 14 August 2017, the "new area" of the module

   For each box, on one 20 m grid in UTM 45N (EPSG:32645):

    s1_<box>_<yyyymmdd>.tif     Sentinel-1 GRD, two bands VV and VH, calibrated to
                                sigma nought, in dB x 100 (int16; -32768 = no data)
    dem_<box>.tif               Copernicus DEM GLO-30, metres (float32)
    gsw_<box>.tif               JRC Global Surface Water occurrence 1984-2021,
                                % of months with water (uint8; 255 = no data)
    worldcover_<box>.tif        ESA WorldCover 2021 classes (uint8)
    s2_<box>_<yyyymmdd>.tif     Sentinel-2 L2A B03 B04 B08 B11 of the clearest day
                                just after the flood, if any day is clear enough

2. Water quality of Phewa Lake, Pokhara, from Sentinel-2:

    s2_phewa_monthly.nc         the clearest day of each month, 2019 to 2024, 20 m:
                                B02 B03 B04 B05 B08 B11 (reflectance x 10000, uint16,
                                0 = cloud, shadow or no data)
    gsw_phewa.tif               JRC water occurrence on the same grid (the lake)

plus scenes_water.csv: which scenes were used.

Radar notes. The GRD images are not map-projected: each one carries ground control
points (GCPs). This script reads only the part of each image that covers a box,
turns digital numbers into sigma nought with the calibration table of the scene
(no thermal noise removal), and places the cells on the map grid with the GCPs.
In the flat Terai this is accurate to a cell or two; in the hills it would not be,
because the terrain is not corrected.

Sentinel-2 note. From 25 January 2022 (processing baseline 04.00) Sentinel-2 L2A
values carry an offset of +1000. This script removes it, so all years match.

It uses Microsoft Planetary Computer, which needs no account. Run it once, inside
the PyGILE-Plus container, from this folder:

    python get_water_data.py              everything
    python get_water_data.py koshi        one part only: koshi, rapti or phewa

Expect about 70 to 90 MB in total, and 10 to 25 minutes. If the network cuts a read short,
the script tries again; a rerun of phewa reuses the cloud check saved in phewa_days.csv.

Credits: "Contains modified Copernicus Sentinel data 2017-2024, processed by ESA."
Copernicus DEM GLO-30 (c) DLR e.V. 2010-2014 and (c) Airbus Defence and Space GmbH
2014-2018, provided under COPERNICUS by the European Union and ESA. JRC Global Surface
Water: Pekel et al. (2016), Nature 540, 418-422, (c) EC JRC / Google. ESA WorldCover
2021 (c) ESA WorldCover project, CC BY 4.0.
"""
import logging
import os
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

os.environ.setdefault("GDAL_HTTP_MAX_RETRY", "5")      # retry a read that the network cut short
os.environ.setdefault("GDAL_HTTP_RETRY_DELAY", "3")

missing = []
for module, package in [("pystac_client", "pystac-client"), ("planetary_computer", "planetary-computer"),
                        ("odc.stac", "odc-stac"), ("rioxarray", "rioxarray"), ("requests", "requests")]:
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
import rioxarray  # noqa: F401  (adds the .rio methods)
import xarray as xr
from odc.geo.geobox import GeoBox
from odc.stac import load
from rasterio.control import GroundControlPoint
from rasterio.enums import Resampling
from rasterio.transform import from_gcps
from rasterio.warp import reproject, transform, transform_bounds
from rasterio.windows import Window

try:
    HERE = Path(__file__).resolve().parent     # run as a script, or with %run in a notebook
    ARGS = sys.argv[1:]
except NameError:
    HERE = Path.cwd()                          # pasted into a notebook: the notebook's folder
    ARGS = []                                  # a notebook's own arguments are not ours

CRS = "EPSG:32645"
FLOODS = {
    # box (west, south, east, north in degrees), relative orbit, before, after, days to look for Sentinel-2
    "koshi": ((86.70, 26.40, 87.10, 26.72), 12, "2024-09-19", "2024-10-01", "2024-09-29/2024-10-10"),
    "rapti": ((81.55, 27.95, 81.95, 28.20), 56, "2017-08-06", "2017-08-18", "2017-08-15/2017-08-30"),
}
PHEWA = (83.895, 28.193, 83.978, 28.232)
PHEWA_DATES = "2019-01-01/2024-12-31"
S2_BAD_SCL = [0, 1, 3, 8, 9, 10]         # no data, saturated, cloud shadow, cloud medium, cloud high, cirrus
NODATA_DB = -32768

catalog = pystac_client.Client.open("https://planetarycomputer.microsoft.com/api/stac/v1",
                                    modifier=planetary_computer.sign_inplace)
rows = []
ONLY = ARGS
if ONLY and not set(ONLY) <= set(FLOODS) | {"phewa"}:
    sys.exit(f"Unknown part. Choose from: {', '.join(list(FLOODS) + ['phewa'])}")


def grid_for(bbox, res=20):
    """A UTM 45N grid of res-metre cells that covers a box given in degrees."""
    left, bottom, right, top = transform_bounds("EPSG:4326", CRS, *bbox)
    snap = lambda v, f: f(v / res) * res
    return GeoBox.from_bbox((snap(left, np.floor), snap(bottom, np.floor), snap(right, np.ceil), snap(top, np.ceil)),
                            CRS, resolution=res)


def save(array, path, nodata, band_names, gbox, credit):
    """Write a (bands, rows, cols) or (rows, cols) array on the grid gbox as a compressed GeoTIFF."""
    array = np.asarray(array)
    if array.ndim == 2:
        array = array[None]
    profile = {"driver": "GTiff", "height": array.shape[1], "width": array.shape[2], "count": array.shape[0],
               "dtype": array.dtype, "crs": CRS, "transform": gbox.affine, "nodata": nodata,
               "compress": "deflate", "predictor": 3 if array.dtype.kind == "f" else 2, "tiled": True}
    with rasterio.open(path, "w", **profile) as dst:
        dst.write(array)
        dst.descriptions = tuple(band_names)
        dst.update_tags(credit=credit)
    print(f"    saved {path.name}: {array.shape[1]} rows x {array.shape[2]} columns, {path.stat().st_size / 1e6:.1f} MB")


_xml_cache = {}


def sigma_nought_table(item, pol, rows_idx, cols_idx):
    """The calibration value A for each cell of a window: sigma nought = DN**2 / A**2."""
    key = (item.id, pol)
    if key not in _xml_cache:
        r = requests.get(item.assets[f"schema-calibration-{pol}"].href, timeout=180)
        r.raise_for_status()
        _xml_cache[key] = ET.fromstring(r.content)
    vectors = _xml_cache[key].findall(".//calibrationVector")
    lines = np.array([int(v.find("line").text) for v in vectors], dtype=float)
    pixels = np.array(vectors[0].find("pixel").text.split(), dtype=float)
    table = np.array([np.interp(pixels, np.array(v.find("pixel").text.split(), dtype=float),
                                np.array(v.find("sigmaNought").text.split(), dtype=float)) for v in vectors])
    along_lines = np.array([np.interp(rows_idx, lines, table[:, j]) for j in range(table.shape[1])]).T
    return np.array([np.interp(cols_idx, pixels, row) for row in along_lines], dtype="float32")


def s1_on_grid(item, pol, gbox, margin=600):
    """Read the part of one GRD image that covers gbox, calibrate it and place it on the grid (linear sigma0)."""
    left, bottom, right, top = gbox.extent.boundingbox
    lons, lats = transform(CRS, "EPSG:4326", [left, right, right, left], [top, top, bottom, bottom])
    with rasterio.open(item.assets[pol].href) as src:
        gcps, gcp_crs = src.gcps
        to_pixel = ~from_gcps(gcps)                    # rough lon/lat -> col/row for the whole image
        cols, rows_ = zip(*[to_pixel * (x, y) for x, y in zip(lons, lats)])
        c0, c1 = max(int(min(cols)) - margin, 0), min(int(max(cols)) + margin, src.width)
        r0, r1 = max(int(min(rows_)) - margin, 0), min(int(max(rows_)) + margin, src.height)
        if c1 - c0 < 10 or r1 - r0 < 10:
            return None
        dn = src.read(1, window=Window(c0, r0, c1 - c0, r1 - r0)).astype("float32")
    a = sigma_nought_table(item, pol, np.arange(r0, r1), np.arange(c0, c1))
    sigma0 = np.where(dn > 0, dn ** 2 / a ** 2, np.nan).astype("float32")
    near = [GroundControlPoint(row=g.row - r0, col=g.col - c0, x=g.x, y=g.y, z=g.z) for g in gcps
            if r0 - 3000 <= g.row <= r1 + 3000 and c0 - 3000 <= g.col <= c1 + 3000]
    if len(near) < 10:                                 # too few nearby: use them all
        near = [GroundControlPoint(row=g.row - r0, col=g.col - c0, x=g.x, y=g.y, z=g.z) for g in gcps]
    out = np.full((gbox.shape.y, gbox.shape.x), np.nan, dtype="float32")
    reproject(sigma0, out, gcps=near, src_crs=gcp_crs, src_nodata=np.nan,
              dst_transform=gbox.affine, dst_crs=CRS, dst_nodata=np.nan, resampling=Resampling.average)
    return out


def s1_day(bbox, orbit, day, gbox, name):
    """All GRD images of one day and orbit over the box, joined, as dB x 100 (int16) with bands VV, VH."""
    items = [it for it in catalog.search(collections=["sentinel-1-grd"], bbox=bbox, datetime=day).items()
             if it.properties.get("sat:relative_orbit") == orbit]
    print(f"  Sentinel-1 {day}, orbit {orbit}: {len(items)} image(s)")
    if not items:
        sys.exit("No Sentinel-1 image found. Please send me this output.")
    bands = []
    for pol in ["vv", "vh"]:
        joined = np.full((gbox.shape.y, gbox.shape.x), np.nan, dtype="float32")
        for it in items:
            part = s1_on_grid(it, pol, gbox)
            if part is not None:
                joined = np.where(np.isnan(joined), part, joined)
        db = 10 * np.log10(np.clip(joined, 1e-5, None))
        print(f"    {pol.upper()}: {np.isfinite(joined).mean() * 100:.1f}% of the box covered, "
              f"median {np.nanmedian(db):.1f} dB, 2-98%: {np.nanpercentile(db, 2):.1f} to {np.nanpercentile(db, 98):.1f} dB")
        bands.append(np.where(np.isfinite(joined), np.round(np.clip(db, -50, 30) * 100), NODATA_DB).astype("int16"))
    for it in items:
        rows.append({"part": name, "kind": "sentinel-1 used", "date": day, "scene_id": it.id, "orbit": orbit,
                     "orbit_state": it.properties.get("sat:orbit_state")})
    return np.stack(bands)


def harmonise(values, baseline):
    """Remove the +1000 offset of processing baseline 04.00 and later (values > 0 only)."""
    if baseline >= 4.0:
        return np.where(values > 0, np.clip(values.astype("int32") - 1000, 1, None), 0).astype("uint16")
    return values.astype("uint16")


def baseline_of(items):
    return max(float(it.properties.get("s2:processing_baseline", "0") or 0) for it in items)


def static_layers(bbox, gbox, name):
    """DEM, JRC water occurrence and WorldCover on the box's grid."""
    items = list(catalog.search(collections=["cop-dem-glo-30"], bbox=bbox).items())
    dem = load(items, bands=["data"], geobox=gbox, resampling="bilinear", chunks={})["data"].max(dim="time").compute()
    save(dem.values.astype("float32"), HERE / f"dem_{name}.tif", -9999.0, ["elevation_m"], gbox,
         "Copernicus DEM GLO-30, DLR e.V. and Airbus, via ESA")
    items = list(catalog.search(collections=["jrc-gsw"], bbox=bbox).items())
    occ = load(items, bands=["occurrence"], geobox=gbox, resampling="nearest", chunks={})["occurrence"].max(dim="time").compute()
    save(occ.values.astype("uint8"), HERE / f"gsw_{name}.tif", 255, ["water_occurrence_pct"], gbox,
         "JRC Global Surface Water, Pekel et al. (2016), EC JRC / Google")
    if name == "phewa":
        return occ.values
    items = list(catalog.search(collections=["esa-worldcover"], bbox=bbox, datetime="2021-01-01/2021-12-31").items())
    wc = load(items, bands=["map"], geobox=gbox, resampling="mode", chunks={})["map"].max(dim="time").compute()
    save(wc.values.astype("uint8"), HERE / f"worldcover_{name}.tif", 0, ["worldcover_class"], gbox,
         "ESA WorldCover project 2021, CC BY 4.0")


def s2_after(bbox, dates, gbox, name):
    """Sentinel-2 B03 B04 B08 B11 of the clearest day in a date range, if at least half the box is clear."""
    items = list(catalog.search(collections=["sentinel-2-l2a"], bbox=bbox, datetime=dates,
                                query={"eo:cloud_cover": {"lt": 80}}).items())
    print(f"  Sentinel-2 {dates}: {len(items)} candidate scenes")
    if not items:
        return
    scl = load(items, bands=["SCL"], geobox=gbox, groupby="solar_day", resampling="nearest", chunks={})["SCL"].compute()
    bad = scl.isin(S2_BAD_SCL).mean(dim=["y", "x"]).to_pandas()
    for day, share in bad.sort_values().items():
        print(f"    {day:%Y-%m-%d}: {share * 100:5.1f}% of the box cloudy or empty")
    day, share = bad.idxmin(), float(bad.min())
    if share > 0.5:
        print("    no day is clear enough: skipped (the module works without it)")
        return
    day_items = [planetary_computer.sign(it) for it in items if it.datetime.strftime("%Y-%m-%d") == f"{day:%Y-%m-%d}"]
    ds = load(day_items, bands=["B03", "B04", "B08", "B11", "SCL"], geobox=gbox, groupby="solar_day",
              resampling={"SCL": "nearest", "*": "bilinear"}, chunks={}).isel(time=0).compute()
    keep = ~ds["SCL"].isin(S2_BAD_SCL).values
    stack = np.stack([np.where(keep, harmonise(ds[b].values, baseline_of(day_items)), 0) for b in ["B03", "B04", "B08", "B11"]])
    save(stack.astype("uint16"), HERE / f"s2_{name}_{day:%Y%m%d}.tif", 0, ["B03", "B04", "B08", "B11"], gbox,
         "Contains modified Copernicus Sentinel data, processed by ESA")
    for it in day_items:
        rows.append({"part": name, "kind": "sentinel-2 used", "date": f"{day:%Y-%m-%d}", "scene_id": it.id,
                     "box_not_clear_pct": round(share * 100, 1)})


for name, (bbox, orbit, before, after, s2_dates) in FLOODS.items():
    if ONLY and name not in ONLY:
        continue
    print(f"\n=== {name} {bbox}")
    gbox = grid_for(bbox)
    print(f"  grid: {gbox.shape.y} rows x {gbox.shape.x} columns of 20 m")
    for day in [before, after]:
        save(s1_day(bbox, orbit, day, gbox, name), HERE / f"s1_{name}_{day.replace('-', '')}.tif", NODATA_DB,
             ["VV_dB_x100", "VH_dB_x100"], gbox, "Contains modified Copernicus Sentinel data, processed by ESA")
    static_layers(bbox, gbox, name)
    s2_after(bbox, s2_dates, gbox, name)

if not ONLY or "phewa" in ONLY:
    print(f"\n=== phewa {PHEWA}")
    gbox = grid_for(PHEWA)
    print(f"  grid: {gbox.shape.y} rows x {gbox.shape.x} columns of 20 m")
    occ = static_layers(PHEWA, gbox, "phewa")
    lake = xr.DataArray((occ >= 50) & (occ <= 100), dims=("y", "x"))     # 255 = no data
    print(f"  lake cells (water in at least half of all months, 1984-2021): {int(lake.sum())}")
    items = list(catalog.search(collections=["sentinel-2-l2a"], bbox=PHEWA, datetime=PHEWA_DATES,
                                query={"eo:cloud_cover": {"lt": 70}}).items())
    print(f"  Sentinel-2: {len(items)} candidate scenes")
    days_csv = HERE / "phewa_days.csv"
    if days_csv.exists():                        # the cloud check of an earlier run
        chosen = pd.read_csv(days_csv, index_col=0, parse_dates=True)
        print(f"  using the days chosen in an earlier run ({days_csv.name}): {len(chosen)} months")
    else:
        print("  checking clouds over the lake on each day ...")
        scl = load(items, bands=["SCL"], geobox=gbox, groupby="solar_day", resampling="nearest", chunks={})["SCL"].compute()
        bad = scl.isin(S2_BAD_SCL).where(lake).mean(dim=["y", "x"]).to_pandas()
        table = pd.DataFrame({"bad": bad})
        table["month"] = table.index.to_period("M")
        best = table.loc[table.groupby("month")["bad"].idxmin()]
        chosen = best[best["bad"] <= 0.2]
        chosen.to_csv(days_csv)
        print(f"  {len(table)} days checked; {len(chosen)} of {len(best)} months have a day with at most 20% of the lake hidden")
    bands = ["B02", "B03", "B04", "B05", "B08", "B11"]
    logging.getLogger("odc").setLevel(logging.CRITICAL)     # we report failed reads ourselves, briefly
    stacks, times, baselines = {b: [] for b in bands}, [], []
    for n, day in enumerate(f"{d:%Y-%m-%d}" for d in chosen.index):
        for attempt in (1, 2, 3):
            try:
                day_items = [planetary_computer.sign(it) for it in items if it.datetime.strftime("%Y-%m-%d") == day]
                ds = load(day_items, bands=bands + ["SCL"], geobox=gbox, groupby="solar_day",
                          resampling={"SCL": "nearest", "*": "bilinear"}, chunks={}).isel(time=0).compute()
                break
            except Exception as e:
                print(f"    {day}: read failed (try {attempt} of 3, {type(e).__name__}); waiting 10 s")
                time.sleep(10)
        else:
            print(f"    {day}: skipped after 3 tries")
            continue
        keep = ~ds["SCL"].isin(S2_BAD_SCL).values
        base = baseline_of(day_items)
        for b in bands:
            stacks[b].append(np.where(keep, harmonise(ds[b].values, base), 0).astype("uint16"))
        times.append(pd.Timestamp(day))
        baselines.append(base)
        if (n + 1) % 10 == 0:
            print(f"    {n + 1} of {len(chosen)} days loaded")
    out = xr.Dataset(coords={"time": times, "y": ds.y.values, "x": ds.x.values})
    for b in bands:
        out[b] = (("time", "y", "x"), np.stack(stacks[b]))
    out["processing_baseline"] = ("time", np.array(baselines, dtype="float32"))
    out.attrs.update(crs=CRS, scale_factor_note="reflectance = value / 10000; 0 = cloud, shadow or no data",
                     credit="Contains modified Copernicus Sentinel data 2019-2024, processed by ESA",
                     offset_note="the +1000 offset of processing baseline 04.00 and later has been removed")
    out = out.rio.write_crs(CRS)
    path = HERE / "s2_phewa_monthly.nc"
    out.to_netcdf(path, encoding={b: {"zlib": True, "complevel": 5} for b in bands})
    print(f"    saved {path.name}: {out.sizes['time']} days, {path.stat().st_size / 1e6:.1f} MB")
    loaded = {f"{t:%Y-%m-%d}" for t in times}
    for day, share in chosen["bad"].items():
        if f"{day:%Y-%m-%d}" in loaded:
            rows.append({"part": "phewa", "kind": "sentinel-2 monthly", "date": f"{day:%Y-%m-%d}",
                         "lake_not_clear_pct": round(float(share) * 100, 1)})

csv_name = "scenes_water.csv" if not ONLY else f"scenes_water_{'_'.join(ONLY)}.csv"
pd.DataFrame(rows).to_csv(HERE / csv_name, index=False)
print("\nDone. Please send me all the files this script saved in this folder (s1_, dem_, gsw_, worldcover_, s2_, scenes_).")
