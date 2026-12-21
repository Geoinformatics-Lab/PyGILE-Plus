"""Download the data for the urban growth and heat module: the Kathmandu Valley.

Saved in this folder, on one grid in UTM 45N (EPSG:32645):

    landsat_<period>.tif       Landsat Collection 2 Level-2, median of the clearest days of
                               March to May (before the monsoon) in three years around
                               1990, 2001, 2010 and 2023, 30 m: blue green red nir08
                               swir16 swir22 (reflectance x 10000, uint16, 0 = no data)
    lst_days.nc                land surface temperature of each of those days, 90 m
                               (degrees C x 100, int16, -32768 = cloud or no data),
                               with the date and satellite of each day
    worldcover_2021.tif        ESA WorldCover 2021 classes, 30 m
    lulc_2017_2023.tif         Esri / Impact Observatory land cover of 2017 and 2023, 30 m
    dem.tif                    Copernicus DEM GLO-30, 30 m
    scenes_urban.csv           the Landsat days used

Periods and satellites: 1990 = 1989-1991, Landsat 5; 2001 = 2000-2002, Landsat 5 and 7
(before Landsat 7's scan line corrector failed in May 2003); 2010 = 2009-2011, Landsat 5;
2023 = 2022-2024, Landsat 8 and 9.

It uses Microsoft Planetary Computer, which needs no account. Run it once, inside the
PyGILE-Plus container, from this folder:

    python get_urban_data.py               everything
    python get_urban_data.py landsat       one part only: landsat or maps

or, in a notebook in this folder:  %run get_urban_data.py

Expect about 40 to 60 MB and 10 to 25 minutes.

Credits: Landsat 5, 7, 8 and 9 courtesy of the U.S. Geological Survey. ESA WorldCover
2021, CC BY 4.0. Esri / Impact Observatory 10 m Annual Land Use Land Cover, CC BY 4.0.
Copernicus DEM GLO-30 (c) DLR e.V. and Airbus, via ESA.
"""
import logging
import os
import sys
import time
import warnings
from pathlib import Path

warnings.filterwarnings("ignore", message="Mean of empty slice")       # 90 m cells that are all cloud
warnings.filterwarnings("ignore", message="All-NaN slice encountered")

os.environ.setdefault("GDAL_HTTP_MAX_RETRY", "5")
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
import rioxarray  # noqa: F401
import xarray as xr
from odc.geo.geobox import GeoBox
from odc.stac import load
from rasterio.warp import transform_bounds

try:
    HERE = Path(__file__).resolve().parent
    ARGS = sys.argv[1:]
except NameError:
    HERE = Path.cwd()
    ARGS = []

CRS = "EPSG:32645"
VALLEY = (85.17, 27.56, 85.54, 27.83)          # west, south, east, north: the Kathmandu Valley
PERIODS = {"1990": (1989, 1991, ["landsat-5"]), "2001": (2000, 2002, ["landsat-5", "landsat-7"]),
           "2010": (2009, 2011, ["landsat-5"]), "2023": (2022, 2024, ["landsat-8", "landsat-9"])}
MONTHS = (3, 4, 5)
LS_BAD_BITS = 1 | (1 << 1) | (1 << 3) | (1 << 4) | (1 << 5)   # fill, dilated cloud, cloud, cloud shadow, snow
PARTS = ["landsat", "maps"]
ONLY = ARGS
if ONLY and not set(ONLY) <= set(PARTS):
    sys.exit(f"Unknown part. Choose from: {', '.join(PARTS)}")
want = lambda part: not ONLY or part in ONLY

catalog = pystac_client.Client.open("https://planetarycomputer.microsoft.com/api/stac/v1",
                                    modifier=planetary_computer.sign_inplace)
logging.getLogger("odc").setLevel(logging.CRITICAL)

left, bottom, right, top = transform_bounds("EPSG:4326", CRS, *VALLEY)
snap = lambda v, f: f(v / 90) * 90                       # a multiple of 90 m, so 3 x 3 cells of 30 m make one of 90 m
G30 = GeoBox.from_bbox((snap(left, np.floor), snap(bottom, np.floor), snap(right, np.ceil), snap(top, np.ceil)),
                       CRS, resolution=30)
G120 = GeoBox.from_bbox(G30.extent.boundingbox, CRS, resolution=120)
print(f"grid: {G30.shape.y} rows x {G30.shape.x} columns of 30 m")


def save(array, name, nodata, band_names, credit):
    array = np.asarray(array)
    if array.ndim == 2:
        array = array[None]
    profile = {"driver": "GTiff", "height": array.shape[1], "width": array.shape[2], "count": array.shape[0],
               "dtype": array.dtype, "crs": CRS, "transform": G30.affine, "nodata": nodata, "compress": "deflate",
               "predictor": 3 if array.dtype.kind == "f" else 2, "tiled": True}
    with rasterio.open(HERE / name, "w", **profile) as dst:
        dst.write(array)
        dst.descriptions = tuple(band_names)
        dst.update_tags(credit=credit)
    print(f"    saved {name}: {array.shape[0]} band(s), {(HERE / name).stat().st_size / 1e6:.1f} MB")


def load_robust(items, label, **kwargs):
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
    return xr.concat(parts, dim="time").groupby("time").max() if parts else None


rows = []
if want("landsat"):
    lst_days, lst_info = [], []
    for period, (y0, y1, platforms) in PERIODS.items():
        print(f"\n=== {period}: {y0}-{y1}, March to May, {', '.join(platforms)}")
        items = []
        for year in range(y0, y1 + 1):
            items += list(catalog.search(collections=["landsat-c2-l2"], bbox=VALLEY, datetime=f"{year}-03-01/{year}-05-31",
                                         query={"platform": {"in": platforms}, "eo:cloud_cover": {"lt": 50}}).items())
        print(f"  {len(items)} candidate scenes")
        qa = load_robust(items, "cloud check", bands=["qa_pixel"], geobox=G120, groupby="solar_day", resampling="nearest")
        if qa is None:
            print("  no scene could be read: skipped. Please send me this output.")
            continue
        qa = qa["qa_pixel"]
        clear = (((qa & LS_BAD_BITS) == 0) & (qa > 0)).mean(dim=["y", "x"]).to_pandas().sort_values(ascending=False)
        clear.index = [f"{d:%Y-%m-%d}" for d in clear.index]
        days = [d for d, c in clear.items() if c >= 0.7][:6]
        print(f"  clearest days ({len(days)}): {', '.join(days)}")
        refl = []
        for day in days:
            day_items = [it for it in items if it.datetime.strftime("%Y-%m-%d") == day]
            platform = day_items[0].properties["platform"]
            thermal = "lwir11" if platform in ("landsat-8", "landsat-9") else "lwir"
            bands = ["blue", "green", "red", "nir08", "swir16", "swir22"]
            ds = load_robust(day_items, day, bands=bands + [thermal, "qa_pixel"], geobox=G30, groupby="solar_day",
                             resampling={"qa_pixel": "nearest", "*": "bilinear"})
            if ds is None:
                continue
            ds = ds.isel(time=0)
            qa_day = ds["qa_pixel"].values
            keep = ((qa_day & LS_BAD_BITS) == 0) & (qa_day > 0)
            refl.append(np.stack([np.where(keep, ds[b].values.astype("float32") * 0.0000275 - 0.2, np.nan) for b in bands]))
            st = ds[thermal].values.astype("float32")
            lst = np.where(keep & (st > 0), st * 0.00341802 + 149.0 - 273.15, np.nan)           # degrees C
            lst90 = np.nanmean(lst.reshape(lst.shape[0] // 3, 3, lst.shape[1] // 3, 3), axis=(1, 3))
            lst_days.append(np.where(np.isfinite(lst90), np.round(lst90 * 100), -32768).astype("int16"))
            lst_info.append({"date": day, "period": period, "platform": platform})
            print(f"    {day} {platform}: clear {keep.mean() * 100:.0f}%, median land surface temperature "
                  f"{np.nanmedian(lst):.1f} °C")
            for it in day_items:
                rows.append({"period": period, "date": day, "scene_id": it.id, "platform": platform,
                             "valley_clear_pct": round(float(clear[day]) * 100, 1)})
        if not refl:
            continue
        median = np.nanmedian(np.stack(refl), axis=0)
        out = np.where(np.isfinite(median), np.clip(np.round(median * 10000), 1, 10000), 0).astype("uint16")
        save(out, f"landsat_{period}.tif", 0, ["blue", "green", "red", "nir08", "swir16", "swir22"],
             f"Landsat courtesy of the U.S. Geological Survey; median of {', '.join(days)}")
    x90 = G30.affine.c + 45 + 90 * np.arange(G30.shape.x // 3)
    y90 = G30.affine.f - 45 - 90 * np.arange(G30.shape.y // 3)
    info = pd.DataFrame(lst_info)
    out = xr.Dataset({"lst": (("day", "y", "x"), np.stack(lst_days))},
                     coords={"day": np.arange(len(info)), "date": ("day", pd.to_datetime(info["date"]).values),
                             "period": ("day", info["period"].values), "platform": ("day", info["platform"].values),
                             "y": y90, "x": x90})
    out.attrs.update(crs=CRS, note="land surface temperature in degrees C x 100; -32768 = cloud or no data",
                     credit="Landsat Collection 2 Level-2 surface temperature, courtesy of the U.S. Geological Survey")
    out = out.rio.write_crs(CRS)
    out.to_netcdf(HERE / "lst_days.nc", encoding={"lst": {"zlib": True, "complevel": 5}})
    print(f"\n    saved lst_days.nc: {len(info)} days, {(HERE / 'lst_days.nc').stat().st_size / 1e6:.1f} MB")

if want("maps"):
    print("\n=== land cover and DEM")
    items = list(catalog.search(collections=["esa-worldcover"], bbox=VALLEY, datetime="2021-01-01/2021-12-31").items())
    wc = load_robust(items, "WorldCover", bands=["map"], geobox=G30, resampling="mode")["map"].max(dim="time")
    save(wc.values.astype("uint8"), "worldcover_2021.tif", 0, ["worldcover_class"], "ESA WorldCover 2021, CC BY 4.0")
    layers = []
    for year in (2017, 2023):
        items = list(catalog.search(collections=["io-lulc-annual-v02"], bbox=VALLEY, datetime=f"{year}-01-01/{year}-12-31").items())
        lc = load_robust(items, f"land cover {year}", bands=["data"], geobox=G30, resampling="mode")["data"].max(dim="time")
        layers.append(lc.values.astype("uint8"))
    save(np.stack(layers), "lulc_2017_2023.tif", 0, ["2017", "2023"],
         "Esri / Impact Observatory 10m Annual Land Use Land Cover v02, CC BY 4.0")
    items = list(catalog.search(collections=["cop-dem-glo-30"], bbox=VALLEY).items())
    dem = load_robust(items, "DEM", bands=["data"], geobox=G30, resampling="bilinear")["data"].max(dim="time")
    save(dem.values.astype("float32"), "dem.tif", -9999.0, ["elevation_m"], "Copernicus DEM GLO-30, DLR e.V. and Airbus, via ESA")

csv = HERE / ("scenes_urban.csv" if not ONLY else f"scenes_urban_{'_'.join(ONLY)}.csv")
pd.DataFrame(rows).to_csv(csv, index=False)
print("\nDone. Please send me all the files this script saved in this folder.")
