"""Download the data for the forest monitoring module.

Two parts:

1. box: a 26 x 25 km box around Hetauda, Makwanpur (Chure hills, the Rapti valley,
   the Mahabharat slopes), all on one grid in UTM 45N (EPSG:32645):

    s2_2021_postmonsoon.tif   Sentinel-2 L2A, median of the clearest days of 15 October to
                              31 December 2021, 20 m: B02 B03 B04 B05 B06 B07 B08 B11 B12
                              (reflectance x 10000, uint16, 0 = no data)
    s2_fire_before.tif        Sentinel-2, median of the clearest days of one month right after
    s2_fire_after.tif         the fires (from the 20th of the month in which MODIS mapped the
                              most burned area), in the fire year and on the same dates of the
                              year before, 20 m: B04 B08 B11 B12. The fire year is the year
                              2017-2024 in which MODIS mapped the most burned area in the box.
    landsat_early.tif         Landsat 5 TM, median of the clearest days of the earliest dry
    landsat_2024.tif          season (December to February, from 1988/89 on) with enough
                              clear views, and Landsat 8/9 for 2023/24, 30 m: red nir08
                              swir16 (reflectance x 10000, uint16, 0 = no data)
    lulc_2017_2023.tif        Esri / Impact Observatory 10 m land cover, 2017 to 2023, one
                              band per year, resampled to 20 m (most common class)
    worldcover_2021.tif       ESA WorldCover 2021 classes, 20 m
    dem.tif                   Copernicus DEM GLO-30, 20 m
    modis_ndvi_2001_2024.nc   MODIS Terra NDVI (MOD13Q1), every 16 days, 250 m, with the
                              pixel reliability flag
    burned_box_monthly.csv    MODIS burned area (MCD64A1) in the box, km2 per month, 2017-2024

2. nepal: the whole country,

    burned_nepal_2001_2024.nc MODIS burned area (MCD64A1), 500 m: for each year the month
                              of the first burn (1-12), 0 = not burned
    lulc_nepal_2017_2023.tif  Esri land cover of 2017 and 2023 at 250 m

plus scenes_forest.csv: which scenes were used.

Sentinel-2 note. From 25 January 2022 (processing baseline 04.00) Sentinel-2 L2A values
carry an offset of +1000. This script removes it, so all years match.

It uses Microsoft Planetary Computer, which needs no account. Run it once, inside the
PyGILE-Plus container, from this folder:

    python get_forest_data.py              everything
    python get_forest_data.py box          the box only (all its parts)
    python get_forest_data.py ndvi fire    some parts only: postmonsoon, fire, landsat,
                                           landcover, ndvi, nepal

or, in a notebook in this folder:  %run get_forest_data.py

Expect about 60 to 80 MB in total and 20 to 40 minutes. If the network cuts a read short,
the script tries again, and then reads one scene at a time, skipping scenes that cannot
be read.

Credits: "Contains modified Copernicus Sentinel data 2017-2024, processed by ESA."
Landsat courtesy of the U.S. Geological Survey. MODIS MOD13Q1 and MCD64A1 v061: NASA
LP DAAC. Esri / Impact Observatory 10 m Annual Land Use Land Cover, CC BY 4.0. ESA
WorldCover 2021, CC BY 4.0. Copernicus DEM GLO-30 (c) DLR e.V. and Airbus, via ESA.
"""
import logging
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("GDAL_HTTP_MAX_RETRY", "5")      # retry a read that the network cut short
os.environ.setdefault("GDAL_HTTP_RETRY_DELAY", "3")

missing = []
for module, package in [("pystac_client", "pystac-client"), ("planetary_computer", "planetary-computer"),
                        ("odc.stac", "odc-stac"), ("rioxarray", "rioxarray")]:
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
import rioxarray  # noqa: F401  (adds the .rio methods)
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
BOX = (84.92, 27.33, 85.18, 27.56)             # west, south, east, north (degrees): Hetauda, Makwanpur
NEPAL = (80.0, 26.3, 88.3, 30.5)
S2_BAD_SCL = [0, 1, 3, 8, 9, 10]               # no data, saturated, cloud shadow, cloud medium, high, cirrus
S2_GOOD_SCL = [2, 4, 5, 6, 7, 11]              # dark area, vegetation, bare, water, unclassified, snow: a clear view
LS_BAD_BITS = 1 | (1 << 1) | (1 << 3) | (1 << 4) | (1 << 5)   # fill, dilated cloud, cloud, cloud shadow, snow

catalog = pystac_client.Client.open("https://planetarycomputer.microsoft.com/api/stac/v1",
                                    modifier=planetary_computer.sign_inplace)
logging.getLogger("odc").setLevel(logging.CRITICAL)            # failed reads are reported briefly below
rows = []
PARTS = ["postmonsoon", "fire", "landsat", "landcover", "ndvi", "nepal"]   # "box" = all but nepal
ONLY = ARGS
if ONLY and not set(ONLY) <= set(PARTS) | {"box"}:
    sys.exit(f"Unknown part. Choose from: box, {', '.join(PARTS)}")


def want(part):
    return not ONLY or part in ONLY or ("box" in ONLY and part != "nepal")


def grid_for(bbox, res):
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
               "compress": "deflate", "predictor": 3 if array.dtype.kind == "f" else 2, "tiled": True}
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
    if baseline >= 4.0:
        return np.where(values > 0, np.clip(values.astype("int32") - 1000, 1, None), 0).astype("uint16")
    return values.astype("uint16")


def day_of(it):
    return it.datetime.strftime("%Y-%m-%d")


def s2_composite(dates, bands, gbox, name, max_days=8, min_clear=0.6):
    """Median of the clearest Sentinel-2 days in a date range, clouds masked, offset removed."""
    items = list(catalog.search(collections=["sentinel-2-l2a"], bbox=BOX, datetime=dates,
                                query={"eo:cloud_cover": {"lt": 60}}).items())
    print(f"  Sentinel-2 {dates}: {len(items)} candidate scenes")
    scl = load_robust(items, "cloud check", bands=["SCL"], geobox=grid_for(BOX, 60), groupby="solar_day",
                      resampling="nearest")["SCL"]
    # clear = a valid, cloud-free view; cells outside a scene's swath do not count as clear
    clear = scl.isin(S2_GOOD_SCL).mean(dim=["y", "x"]).to_pandas().sort_values(ascending=False)
    clear.index = [f"{d:%Y-%m-%d}" for d in clear.index]       # look days up by date, not by time of day
    days = [d for d, c in clear.items() if c >= min_clear][:max_days]
    print(f"    clearest days used ({len(days)}): {', '.join(days)}")
    if not days:
        sys.exit("No clear day found. Please send me this output.")
    stacks = []
    for day in days:
        day_items = [it for it in items if day_of(it) == day]
        ds = load_robust(day_items, day, bands=bands + ["SCL"], geobox=gbox, groupby="solar_day",
                         resampling={"SCL": "nearest", "*": "bilinear"})
        if ds is None:
            continue
        ds = ds.isel(time=0)
        keep = ~ds["SCL"].isin(S2_BAD_SCL).values
        has_data = (ds[bands[0]].values > 0)
        base = max(float(it.properties.get("s2:processing_baseline", "0") or 0) for it in day_items)
        classes = pd.Series(ds["SCL"].values.ravel()).value_counts(normalize=True).head(4).round(2).to_dict()
        print(f"      {day}: {len(day_items)} scene(s), baseline {base}, data in {has_data.mean() * 100:.0f}% of the box, "
              f"clear {(keep & has_data).mean() * 100:.0f}%; commonest SCL classes {classes}")
        if (keep & has_data).mean() < 0.3 and has_data.mean() > 0.9:
            keep = ~ds["SCL"].isin([8, 9, 10]).values             # clouds only (cloud shadow is often confused with
            print(f"        using clouds-only mask: clear {(keep & has_data).mean() * 100:.0f}%")   # terrain shadow in winter)
        stacks.append(np.stack([np.where(keep, harmonise(ds[b].values, base), 0) for b in bands]))
        for it in day_items:
            rows.append({"part": name, "kind": "sentinel-2", "date": day, "scene_id": it.id,
                         "box_clear_pct": round(float(clear[day]) * 100, 1)})
    stack = np.stack(stacks).astype("float32")              # (days, bands, rows, cols)
    stack[stack == 0] = np.nan
    median = np.nanmedian(stack, axis=0)
    print(f"    {np.isfinite(median[0]).mean() * 100:.1f}% of the box has a clear value")
    return np.nan_to_num(median, nan=0).round().astype("uint16")


def landsat_composite(dates, gbox, name, platforms, max_days=6, min_clear=0.5):
    items = list(catalog.search(collections=["landsat-c2-l2"], bbox=BOX, datetime=dates,
                                query={"platform": {"in": platforms}, "eo:cloud_cover": {"lt": 60}}).items())
    if not items:
        return None, []
    qa = load_robust(items, "cloud check", bands=["qa_pixel"], geobox=grid_for(BOX, 120), groupby="solar_day",
                     resampling="nearest")
    if qa is None:
        return None, []
    qa = qa["qa_pixel"]
    clear = (((qa & LS_BAD_BITS) == 0) & (qa > 0)).mean(dim=["y", "x"]).to_pandas().sort_values(ascending=False)
    clear.index = [f"{d:%Y-%m-%d}" for d in clear.index]       # look days up by date, not by time of day
    days = [d for d, c in clear.items() if c >= min_clear][:max_days]
    if len(days) < 2:
        return None, days
    stacks = []
    for day in days:
        day_items = [it for it in items if day_of(it) == day]
        ds = load_robust(day_items, day, bands=["red", "nir08", "swir16", "qa_pixel"], geobox=gbox,
                         groupby="solar_day", resampling={"qa_pixel": "nearest", "*": "bilinear"})
        if ds is None:
            continue
        ds = ds.isel(time=0)
        keep = ((ds["qa_pixel"].values & LS_BAD_BITS) == 0) & (ds["qa_pixel"].values > 0)
        refl = [np.where(keep, ds[b].values.astype("float32") * 0.0000275 - 0.2, np.nan) for b in ["red", "nir08", "swir16"]]
        stacks.append(np.stack(refl))
        for it in day_items:
            rows.append({"part": name, "kind": "landsat", "date": day, "scene_id": it.id,
                         "box_clear_pct": round(float(clear[day]) * 100, 1)})
    median = np.nanmedian(np.stack(stacks), axis=0)
    out = np.where(np.isfinite(median), np.clip(np.round(median * 10000), 1, 10000), 0).astype("uint16")
    return out, days


# =========================================================================== box
g20, g30 = grid_for(BOX, 20), grid_for(BOX, 30)
s2_credit = "Contains modified Copernicus Sentinel data, processed by ESA"
if any(want(p) for p in PARTS[:-1]):
    print(f"\n=== box {BOX}")
    print(f"  grid: {g20.shape.y} rows x {g20.shape.x} columns of 20 m")

if want("fire"):
    # MODIS burned area in the box, 2017-2024: which year burned most?
    items = list(catalog.search(collections=["modis-64A1-061"], bbox=BOX, datetime="2017-01-01/2024-12-31").items())
    ba = load_robust(items, "MODIS burned area", bands=["Burn_Date"], geobox=grid_for(BOX, 500), groupby="solar_day",
                     resampling="nearest")["Burn_Date"]
    monthly = ((ba > 0).sum(dim=["y", "x"]) * 0.25).to_pandas()      # km2 (500 m cells)
    monthly.index = monthly.index.to_period("M")
    monthly.rename("burned_km2").to_csv(HERE / "burned_box_monthly.csv")
    yearly = monthly.groupby(monthly.index.year).sum()
    print("  MODIS burned area in the box (km2 per year):", {int(y): round(v, 1) for y, v in yearly.items()})
    fire_year = int(yearly.idxmax()) if yearly.max() >= 1 else 2021
    of_year = monthly[monthly.index.year == fire_year]
    fire_month = int(of_year.idxmax().month) if of_year.max() > 0 else 3
    start = pd.Timestamp(fire_year, fire_month, 20)            # from the 20th of the month that burned most,
    window = (f"{start:%m-%d}", f"{start + pd.Timedelta(days=31):%m-%d}")   # for a month: right after the fires
    print(f"  fire year: {fire_year}; most burned in month {fire_month}; images from {window[0]} to {window[1]}")

    bands4 = ["B04", "B08", "B11", "B12"]
    for label, year in [("before", fire_year - 1), ("after", fire_year)]:      # same dates, the year before
        img = s2_composite(f"{year}-{window[0]}/{year}-{window[1]}", bands4, g20, f"fire_{label}_{year}")
        save(img, HERE / f"s2_fire_{label}.tif", 0, bands4, g20, f"{s2_credit}; {year}-{window[0]} to {year}-{window[1]}")


if want("postmonsoon"):
    # Sentinel-2: post-monsoon 2021 (for the forest map)
    bands9 = ["B02", "B03", "B04", "B05", "B06", "B07", "B08", "B11", "B12"]
    save(s2_composite("2021-10-15/2021-12-31", bands9, g20, "postmonsoon_2021"), HERE / "s2_2021_postmonsoon.tif", 0,
         bands9, g20, s2_credit)

if want("landsat"):
    # Landsat: the earliest usable dry season, and 2023/24
    for season_start in range(1988, 2001):
        img, days = landsat_composite(f"{season_start}-12-01/{season_start + 1}-02-28", g30, "landsat_early",
                                      ["landsat-5"])
        print(f"  Landsat 5, dry season {season_start}/{season_start + 1}: {len(days)} clear day(s)")
        if img is not None:
            save(img, HERE / "landsat_early.tif", 0, ["red", "nir08", "swir16"], g30,
                 f"Landsat 5 TM courtesy of the U.S. Geological Survey; days {', '.join(days)}")
            break
    img, days = landsat_composite("2023-12-01/2024-02-28", g30, "landsat_2024", ["landsat-8", "landsat-9"])
    print(f"  Landsat 8/9, dry season 2023/2024: {len(days)} clear day(s)")
    if img is not None:
        save(img, HERE / "landsat_2024.tif", 0, ["red", "nir08", "swir16"], g30,
             f"Landsat 8 and 9 courtesy of the U.S. Geological Survey; days {', '.join(days)}")
    else:
        print("    not enough clear days: skipped. Please send me this output.")

if want("landcover"):
    layers = []
    for year in range(2017, 2024):
        items = list(catalog.search(collections=["io-lulc-annual-v02"], bbox=BOX, datetime=f"{year}-01-01/{year}-12-31").items())
        lc = load_robust(items, f"land cover {year}", bands=["data"], geobox=g20, resampling="mode")["data"].max(dim="time")
        layers.append(lc.values.astype("uint8"))
    save(np.stack(layers), HERE / "lulc_2017_2023.tif", 0, [str(y) for y in range(2017, 2024)], g20,
         "Esri / Impact Observatory 10m Annual Land Use Land Cover v02, CC BY 4.0")
    items = list(catalog.search(collections=["esa-worldcover"], bbox=BOX, datetime="2021-01-01/2021-12-31").items())
    wc = load_robust(items, "WorldCover", bands=["map"], geobox=g20, resampling="mode")["map"].max(dim="time")
    save(wc.values.astype("uint8"), HERE / "worldcover_2021.tif", 0, ["worldcover_class"], g20, "ESA WorldCover 2021, CC BY 4.0")
    items = list(catalog.search(collections=["cop-dem-glo-30"], bbox=BOX).items())
    dem = load_robust(items, "DEM", bands=["data"], geobox=g20, resampling="bilinear")["data"].max(dim="time")
    save(dem.values.astype("float32"), HERE / "dem.tif", -9999.0, ["elevation_m"], g20,
         "Copernicus DEM GLO-30, DLR e.V. and Airbus, via ESA")

if want("ndvi"):
    g250 = grid_for(BOX, 250)
    ndvi_years, rel_years, times = [], [], []
    for year in range(2001, 2025):
        items = list(catalog.search(collections=["modis-13Q1-061"], bbox=BOX,
                                    datetime=f"{year}-01-01/{year}-12-31", query={"platform": {"eq": "terra"}}).items())
        if not items:                                   # if the platform is not recorded, take all
            items = list(catalog.search(collections=["modis-13Q1-061"], bbox=BOX, datetime=f"{year}-01-01/{year}-12-31").items())
        ds = load_robust(items, f"MODIS NDVI {year}", bands=["250m_16_days_NDVI", "250m_16_days_pixel_reliability"],
                         geobox=g250, groupby="solar_day", resampling="nearest", dtype="int16")
        # dtype int16: the reliability files mark no data with 255, which does not fit their int8 type
        if ds is None:
            continue
        ndvi_years.append(ds["250m_16_days_NDVI"].values.astype("int16"))
        rel = ds["250m_16_days_pixel_reliability"].values
        rel_years.append(np.where((rel >= 0) & (rel <= 3), rel, -1).astype("int8"))
        times.extend(pd.DatetimeIndex(ds.time.values))
        if year % 5 == 0:
            print(f"    MODIS NDVI loaded to {year}: {len(times)} composites")
    out = xr.Dataset({"ndvi": (("time", "y", "x"), np.concatenate(ndvi_years)),
                      "reliability": (("time", "y", "x"), np.concatenate(rel_years))},
                     coords={"time": times, "y": ds.y.values, "x": ds.x.values})
    out = out.sortby("time")
    out = out.isel(time=~out.get_index("time").duplicated())
    out.attrs.update(crs=CRS, ndvi_note="NDVI x 10000; -3000 = no data",
                     reliability_note="-1 no data, 0 good, 1 marginal, 2 snow or ice, 3 cloudy",
                     credit="MODIS MOD13Q1 v061, NASA LP DAAC")
    out = out.rio.write_crs(CRS)
    out.to_netcdf(HERE / "modis_ndvi_2001_2024.nc", encoding={v: {"zlib": True, "complevel": 5} for v in ["ndvi", "reliability"]})
    print(f"    saved modis_ndvi_2001_2024.nc: {out.sizes['time']} composites, "
          f"{(HERE / 'modis_ndvi_2001_2024.nc').stat().st_size / 1e6:.1f} MB")

# =========================================================================== nepal
if want("nepal"):
    print(f"\n=== nepal {NEPAL}")
    g500 = grid_for(NEPAL, 500)
    print(f"  grid: {g500.shape.y} rows x {g500.shape.x} columns of 500 m")
    first_burn = []
    for year in range(2001, 2025):
        items = list(catalog.search(collections=["modis-64A1-061"], bbox=NEPAL, datetime=f"{year}-01-01/{year}-12-31").items())
        ba = load_robust(items, f"MODIS burned area {year}", bands=["Burn_Date"], geobox=g500, groupby="solar_day",
                         resampling="nearest")["Burn_Date"]
        month = np.zeros((g500.shape.y, g500.shape.x), dtype="uint8")
        for t in range(ba.sizes["time"]):
            m = pd.Timestamp(ba.time.values[t]).month
            month = np.where((month == 0) & (ba.isel(time=t).values > 0), m, month)
        first_burn.append(month)
        print(f"    {year}: {(month > 0).sum() * 0.25:,.0f} km² burned in the box of Nepal")
    out = xr.Dataset({"first_burn_month": (("year", "y", "x"), np.stack(first_burn))},
                     coords={"year": list(range(2001, 2025)), "y": ba.y.values, "x": ba.x.values})
    out.attrs.update(crs=CRS, note="month of the first burn in each year (1-12); 0 = not burned",
                     credit="MODIS MCD64A1 v061 burned area, NASA LP DAAC")
    out = out.rio.write_crs(CRS)
    out.to_netcdf(HERE / "burned_nepal_2001_2024.nc", encoding={"first_burn_month": {"zlib": True, "complevel": 5}})
    print(f"    saved burned_nepal_2001_2024.nc: {(HERE / 'burned_nepal_2001_2024.nc').stat().st_size / 1e6:.1f} MB")

    g250 = grid_for(NEPAL, 250)
    layers = []
    for year in [2017, 2023]:
        items = list(catalog.search(collections=["io-lulc-annual-v02"], bbox=NEPAL, datetime=f"{year}-01-01/{year}-12-31").items())
        lc = load_robust(items, f"land cover {year}", bands=["data"], geobox=g250, resampling="mode")["data"].max(dim="time")
        layers.append(lc.values.astype("uint8"))
        print(f"    land cover {year}: {len(items)} tiles")
    save(np.stack(layers), HERE / "lulc_nepal_2017_2023.tif", 0, ["2017", "2023"], g250,
         "Esri / Impact Observatory 10m Annual Land Use Land Cover v02, CC BY 4.0")

csv_name = "scenes_forest.csv" if not ONLY else f"scenes_forest_{'_'.join(ONLY)}.csv"
pd.DataFrame(rows).to_csv(HERE / csv_name, index=False)
print("\nDone. Please send me all the files this script saved in this folder.")
