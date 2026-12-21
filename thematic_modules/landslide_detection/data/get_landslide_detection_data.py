"""Download the images for the landslide detection module.

The Gorkha earthquake of 25 April 2015 triggered thousands of landslides in
Sindhupalchok. This script saves, for two boxes in Sindhupalchok:

    helambu     upper Melamchi and Indrawati valleys: training, validation and test
    rasuwa      Trishuli valley around Dhunche, Rasuwa, about 35 km west: the "new
                area" of notebook 6. (The only clear Sentinel-2 day of late 2015,
                28 December, ends at about 85.87 E: the Bhote Koshi valley is outside it.)

and for each box:

    s2_2015_<box>.tif        Sentinel-2 L2A after the earthquake (clearest day,
                             October to December 2015): B02 B03 B04 B08 B11 B12,
                             10 m cells (B11, B12 resampled from 20 m), uint16,
                             reflectance = value x 0.0001, 0 = no data
    landsat_2014_<box>.tif   Landsat 8 Collection 2 Level-2 before the earthquake
                             (clearest day, October 2014 to March 2015): blue
                             green red nir08 swir16 swir22, 30 m cells, uint16,
                             reflectance = value x 0.0000275 - 0.2, 0 = no data
    dem_<box>.tif            Copernicus DEM GLO-30, 30 m cells, float32, metres

plus scenes_landslide_detection.csv: which scenes were used, and how clear each
candidate day was inside the box.

It uses Microsoft Planetary Computer, which needs no account. Run it once, inside
the PyGILE-Plus container, from this folder:

    python get_landslide_detection_data.py

To redo one box only:  python get_landslide_detection_data.py rasuwa

Expect about 30 to 40 MB in total, and 5 to 15 minutes.

Credits: "Contains modified Copernicus Sentinel data 2015, processed by ESA."
Landsat 8 courtesy of the U.S. Geological Survey. Copernicus DEM GLO-30
© DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018, provided
under COPERNICUS by the European Union and ESA; all rights reserved.
"""
import sys
from pathlib import Path

missing = []
for module, package in [("pystac_client", "pystac-client"),
                        ("planetary_computer", "planetary-computer"),
                        ("odc.stac", "odc-stac"),
                        ("rioxarray", "rioxarray")]:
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
import rioxarray  # noqa: F401  (adds the .rio methods)
from odc.stac import load

try:
    HERE = Path(__file__).resolve().parent     # run as a script
except NameError:
    HERE = Path.cwd()                          # pasted into a notebook: the notebook's folder

BOXES = {"helambu": (85.525, 27.965, 85.645, 28.085),       # west, south, east, north (degrees)
         "rasuwa": (85.175, 28.015, 85.295, 28.135)}
CRS = "EPSG:32645"                                          # UTM 45N, as in the PyGILE course

S2_DATES = "2015-10-01/2015-12-31"       # after the earthquake and the 2015 monsoon, before deep snow
S2_BANDS = ["B02", "B03", "B04", "B08", "B11", "B12"]
S2_BAD_SCL = [0, 1, 3, 8, 9, 10, 11]     # no data, saturated, cloud shadow, cloud, cirrus, snow

LS_DATES = "2014-10-01/2015-03-31"       # before the earthquake of 25 April 2015
LS_BANDS = ["blue", "green", "red", "nir08", "swir16", "swir22"]
LS_BAD_BITS = 1 | (1 << 1) | (1 << 3) | (1 << 4) | (1 << 5)    # fill, dilated cloud, cloud, cloud shadow, snow

catalog = pystac_client.Client.open("https://planetarycomputer.microsoft.com/api/stac/v1",
                                    modifier=planetary_computer.sign_inplace)
rows = []
ONLY = sys.argv[1:]                      # box names given on the command line, if any
if ONLY and not set(ONLY) <= set(BOXES):
    sys.exit(f"Unknown box. Choose from: {', '.join(BOXES)}")


def clearest_day(items, mask_band, is_bad, bbox, label):
    """Load one quality band coarsely for every day; return the day with the least bad ground."""
    q = load(items, bands=[mask_band], bbox=bbox, crs=CRS, resolution=100, groupby="solar_day", chunks={})
    q = q[mask_band].compute()
    bad = is_bad(q).mean(dim=["x", "y"]).to_pandas()
    for day, share in bad.sort_values().items():
        rows.append({"box": label, "kind": "candidate", "date": f"{day:%Y-%m-%d}",
                     "box_not_clear_pct": round(float(share) * 100, 1)})
    print(f"    {len(bad)} days; the clearest five (% of the box not clear):")
    for day, share in bad.sort_values().head(5).items():
        print(f"      {day:%Y-%m-%d}  {share * 100:5.1f}%")
    return bad.idxmin(), float(bad.min())


def save(img, path, nodata):
    img = img.rio.write_crs(CRS).rio.write_nodata(nodata)
    img.rio.to_raster(path, compress="deflate", predictor=3 if img.dtype.kind == "f" else 2, tiled=True)
    print(f"    saved {path.name}: {img.shape[-2]} rows x {img.shape[-1]} columns, {path.stat().st_size / 1e6:.1f} MB")


for name, bbox in BOXES.items():
    if ONLY and name not in ONLY:
        continue
    print(f"\n=== {name} {bbox}")

    # Sentinel-2 after the earthquake
    items = list(catalog.search(collections=["sentinel-2-l2a"], bbox=bbox, datetime=S2_DATES,
                                query={"eo:cloud_cover": {"lt": 50}}).items())
    print(f"  Sentinel-2: {len(items)} candidate scenes")
    if not items:
        sys.exit("No Sentinel-2 scenes found. Please send me this output.")
    day, bad = clearest_day(items, "SCL", lambda q: q.isin(S2_BAD_SCL), bbox, name + " s2")
    day_items = [it for it in items if it.datetime.strftime("%Y-%m-%d") == f"{day:%Y-%m-%d}"]
    ds = load(day_items, bands=S2_BANDS, bbox=bbox, crs=CRS, resolution=10, groupby="solar_day",
              resampling="bilinear", chunks={})
    img = ds.to_array("band").isel(time=0).compute()
    img = img.where(img > 0, 0).astype("uint16")
    covered = float((img > 0).all(dim="band").mean())
    print(f"    {covered * 100:.1f}% of the box has all bands")
    if covered < 0.9:
        print("    WARNING: much of the box is empty. Please send me this output.")
    img.attrs.update(long_name=tuple(S2_BANDS), scale_factor=0.0001,
                     credit="Contains modified Copernicus Sentinel data 2015, processed by ESA")
    save(img, HERE / f"s2_2015_{name}.tif", 0)
    for it in day_items:
        rows.append({"box": name, "kind": "sentinel-2 used", "date": f"{day:%Y-%m-%d}", "scene_id": it.id,
                     "tile_cloud_cover_pct": it.properties.get("eo:cloud_cover"),
                     "box_not_clear_pct": round(bad * 100, 1)})

    # Landsat 8 before the earthquake
    items = list(catalog.search(collections=["landsat-c2-l2"], bbox=bbox, datetime=LS_DATES,
                                query={"platform": {"in": ["landsat-8"]}, "eo:cloud_cover": {"lt": 50}}).items())
    print(f"  Landsat 8: {len(items)} candidate scenes")
    if items:
        day, bad = clearest_day(items, "qa_pixel", lambda q: (q == 0) | ((q & LS_BAD_BITS) > 0), bbox, name + " landsat")
        day_items = [it for it in items if it.datetime.strftime("%Y-%m-%d") == f"{day:%Y-%m-%d}"]
        ds = load(day_items, bands=LS_BANDS, bbox=bbox, crs=CRS, resolution=30, groupby="solar_day",
                  resampling="nearest", chunks={})
        img = ds.to_array("band").isel(time=0).compute().astype("uint16")
        covered = float((img > 0).all(dim="band").mean())
        print(f"    {covered * 100:.1f}% of the box has all bands")
        if covered < 0.9:
            print("    WARNING: much of the box is empty. Please send me this output.")
        img.attrs.update(long_name=tuple(LS_BANDS), scale_factor=0.0000275, add_offset=-0.2,
                         credit="Landsat 8 courtesy of the U.S. Geological Survey")
        save(img, HERE / f"landsat_2014_{name}.tif", 0)
        for it in day_items:
            rows.append({"box": name, "kind": "landsat used", "date": f"{day:%Y-%m-%d}", "scene_id": it.id,
                         "tile_cloud_cover_pct": it.properties.get("eo:cloud_cover"),
                         "box_not_clear_pct": round(bad * 100, 1)})

    # Copernicus DEM
    items = list(catalog.search(collections=["cop-dem-glo-30"], bbox=bbox).items())
    ds = load(items, bands=["data"], bbox=bbox, crs=CRS, resolution=30, resampling="bilinear", chunks={})
    dem = ds["data"].max(dim="time").compute().astype("float32")    # tiles do not overlap: max joins them
    dem.attrs.update(long_name=("elevation_m",), credit="Copernicus DEM GLO-30, DLR e.V. and Airbus, via ESA")
    save(dem, HERE / f"dem_{name}.tif", -9999.0)

csv_name = "scenes_landslide_detection.csv" if not ONLY else f"scenes_landslide_detection_{'_'.join(ONLY)}.csv"
pd.DataFrame(rows).to_csv(HERE / csv_name, index=False)
print("\nDone. Please send me the files that start with s2_2015, landsat_2014, dem_ and scenes_.")
