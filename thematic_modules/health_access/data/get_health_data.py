"""Download the data for the health access module: Karnali Province.

Saved in this folder, on one 100 m grid in UTM 44N (EPSG:32644; Karnali lies in UTM
zone 44, so this module does not use the course's zone 45):

    dem_karnali.tif            Copernicus DEM GLO-90, metres (int16; -32768 = no data)
    worldcover_karnali.tif     ESA WorldCover 2021 classes, most common class per 100 m cell
    population_karnali.tif     WorldPop people per 100 m cell (float32), the newest release
                               that can be read: R2025A constrained 2024, else R2024A
                               unconstrained 2024, else the 2020 UN-adjusted map
    osm_karnali.gpkg           OpenStreetMap: layer "health_facilities" (points: hospitals,
                               clinics, doctors, health posts) and layer "roads" (lines:
                               every highway=* way, from motorways to footpaths)
    sources_health.csv         what was downloaded, from where, and when

It uses Microsoft Planetary Computer (no account), WorldPop (no account) and the
Geofabrik download of OpenStreetMap for Nepal (no account; about 400 MB, kept in this
folder as nepal-latest.osm.pbf so that a rerun does not download it again). Run it once, inside the PyGILE-Plus
container, from this folder:

    python get_health_data.py              everything
    python get_health_data.py osm          one part only: grid, population or osm

or, in a notebook in this folder:  %run get_health_data.py

Expect about 30 to 60 MB of results and 15 to 30 minutes (most of it reading the
OpenStreetMap file, three times, once per layer).

Credits: Copernicus DEM GLO-90 (c) DLR e.V. and Airbus, via ESA. ESA WorldCover 2021,
CC BY 4.0. WorldPop (www.worldpop.org), CC BY 4.0. Map data (c) OpenStreetMap
contributors, ODbL 1.0.
"""
import os
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

os.environ.setdefault("GDAL_HTTP_MAX_RETRY", "5")
os.environ.setdefault("GDAL_HTTP_RETRY_DELAY", "3")

missing = []
for module, package in [("pystac_client", "pystac-client"), ("planetary_computer", "planetary-computer"),
                        ("odc.stac", "odc-stac"), ("pyogrio", "pyogrio"), ("requests", "requests")]:
    try:
        __import__(module)
    except ImportError:
        missing.append(package)
if missing:
    sys.exit("Missing libraries. Install them first, then run this script again:\n\n"
             f"    pip install {' '.join(missing)}\n")

import geopandas as gpd
import numpy as np
import pandas as pd
import planetary_computer
import pystac_client
import rasterio
import requests
from odc.geo.geobox import GeoBox
from odc.stac import load
from rasterio.warp import Resampling, reproject, transform_bounds

try:
    HERE = Path(__file__).resolve().parent
    ARGS = sys.argv[1:]
except NameError:
    HERE = Path.cwd()
    ARGS = []

CRS = "EPSG:32644"
KARNALI = (80.95, 28.12, 83.71, 30.48)          # west, south, east, north: Karnali Province and a small margin
PARTS = ["grid", "population", "osm"]
ONLY = ARGS
if ONLY and not set(ONLY) <= set(PARTS):
    sys.exit(f"Unknown part. Choose from: {', '.join(PARTS)}")
want = lambda part: not ONLY or part in ONLY
sources = []

left, bottom, right, top = transform_bounds("EPSG:4326", CRS, *KARNALI)
snap = lambda v, f: f(v / 100) * 100
GRID = GeoBox.from_bbox((snap(left, np.floor), snap(bottom, np.floor), snap(right, np.ceil), snap(top, np.ceil)),
                        CRS, resolution=100)
print(f"grid: {GRID.shape.y} rows x {GRID.shape.x} columns of 100 m, {CRS}")


def save(array, name, nodata, description, credit):
    array = np.asarray(array)
    profile = {"driver": "GTiff", "height": array.shape[0], "width": array.shape[1], "count": 1, "dtype": array.dtype,
               "crs": CRS, "transform": GRID.affine, "nodata": nodata, "compress": "deflate",
               "predictor": 3 if array.dtype.kind == "f" else 2, "tiled": True}
    with rasterio.open(HERE / name, "w", **profile) as dst:
        dst.write(array, 1)
        dst.descriptions = (description,)
        dst.update_tags(credit=credit)
    print(f"    saved {name}: {(HERE / name).stat().st_size / 1e6:.1f} MB")


if want("grid"):
    print("\n=== DEM and land cover (Planetary Computer)")
    catalog = pystac_client.Client.open("https://planetarycomputer.microsoft.com/api/stac/v1",
                                        modifier=planetary_computer.sign_inplace)
    for attempt in (1, 2, 3):
        try:
            items = list(catalog.search(collections=["cop-dem-glo-90"], bbox=KARNALI).items())
            dem = load(items, bands=["data"], geobox=GRID, resampling="bilinear", chunks={})["data"].max(dim="time").compute()
            items = list(catalog.search(collections=["esa-worldcover"], bbox=KARNALI, datetime="2021-01-01/2021-12-31").items())
            wc = load(items, bands=["map"], geobox=GRID, resampling="mode", chunks={})["map"].max(dim="time").compute()
            break
        except Exception as e:
            print(f"    read failed (try {attempt} of 3, {type(e).__name__}); waiting 20 s")
            time.sleep(20)
    else:
        sys.exit("Could not read the DEM or land cover. Please send me this output.")
    dem = dem.values
    save(np.where(np.isfinite(dem), np.round(dem), -32768).astype("int16"), "dem_karnali.tif", -32768, "elevation_m",
         "Copernicus DEM GLO-90, DLR e.V. and Airbus, via ESA")
    save(wc.values.astype("uint8"), "worldcover_karnali.tif", 0, "worldcover_class", "ESA WorldCover 2021, CC BY 4.0")
    sources += [{"layer": "dem_karnali.tif", "source": "Planetary Computer cop-dem-glo-90"},
                {"layer": "worldcover_karnali.tif", "source": "Planetary Computer esa-worldcover 2021"}]

if want("population"):
    print("\n=== population (WorldPop)")
    candidates = [
        ("WorldPop R2025A, 2024, constrained", "https://data.worldpop.org/GIS/Population/Global_2015_2030/R2025A/2024/NPL/v1/100m/constrained/npl_pop_2024_CN_100m_R2025A_v1.tif"),
        ("WorldPop R2024A, 2024, unconstrained", "https://data.worldpop.org/GIS/Population/Global_2015_2030/R2024A/2024/NPL/v1/100m/unconstrained/npl_pop_2024_UC_100m_R2024A_v1.tif"),
        ("WorldPop 2020, UN-adjusted, unconstrained", "https://data.worldpop.org/GIS/Population/Global_2000_2020/2020/NPL/npl_ppp_2020_UNadj.tif"),
    ]
    done = False
    for label, url in candidates:
        print(f"  trying {label} ...")
        try:
            head = requests.head(url, timeout=60, allow_redirects=True)
            if head.status_code != 200:
                print(f"    not available (HTTP {head.status_code})")
                continue
            with tempfile.TemporaryDirectory() as tmp:          # download the whole Nepal file, then cut out Karnali
                path = Path(tmp) / "nepal.tif"
                with requests.get(url, stream=True, timeout=600) as r:
                    r.raise_for_status()
                    with open(path, "wb") as f:
                        for chunk in r.iter_content(chunk_size=1 << 22):
                            f.write(chunk)
                print(f"    downloaded {path.stat().st_size / 1e6:.0f} MB")
                with rasterio.open(path) as src:
                    data = src.read(1).astype("float32")
                    if src.nodata is not None:
                        data[data == src.nodata] = 0
                    data[~np.isfinite(data) | (data < 0)] = 0
                    out = np.zeros((GRID.shape.y, GRID.shape.x), "float32")
                    reproject(data, out, src_transform=src.transform, src_crs=src.crs, dst_transform=GRID.affine,
                              dst_crs=CRS, resampling=Resampling.sum)    # people are counted, not averaged
            print(f"    people in the grid: {out.sum():,.0f}")
            save(out, "population_karnali.tif", -1.0, "people_per_cell", f"{label}, www.worldpop.org, CC BY 4.0")
            sources.append({"layer": "population_karnali.tif", "source": f"{label}: {url}"})
            done = True
            break
        except Exception as e:
            print(f"    failed: {type(e).__name__}: {str(e)[:200]}")
    if not done:
        print("  No WorldPop file could be read. Please send me this output.")

if want("osm"):
    print("\n=== OpenStreetMap (Geofabrik extract of Nepal)")
    # One file with all of OpenStreetMap for Nepal, updated daily by Geofabrik. It is kept in this folder,
    # so a rerun does not download it again; you do not need to send it.
    pbf = HERE / "nepal-latest.osm.pbf"
    url = "https://download.geofabrik.de/asia/nepal/nepal-latest.osm.pbf"
    if not pbf.exists() or pbf.stat().st_size < 50e6:
        for attempt in (1, 2, 3):
            try:
                t = time.time()
                with requests.get(url, stream=True, timeout=600) as r:
                    r.raise_for_status()
                    with open(str(pbf) + ".part", "wb") as f:
                        for chunk in r.iter_content(chunk_size=1 << 22):
                            f.write(chunk)
                Path(str(pbf) + ".part").replace(pbf)
                print(f"  downloaded {pbf.name}: {pbf.stat().st_size / 1e6:.0f} MB in {time.time() - t:.0f} s")
                break
            except Exception as e:
                print(f"  download failed (try {attempt} of 3, {type(e).__name__}); waiting 30 s")
                time.sleep(30)
        else:
            sys.exit("Could not download the OpenStreetMap file. Please send me this output.")
    else:
        print(f"  using {pbf.name} downloaded earlier ({pbf.stat().st_size / 1e6:.0f} MB)")

    import re
    import pyogrio

    def tag(other_tags, key):
        """One tag's value from GDAL's other_tags text ("key"=>"value","key2"=>"value2")."""
        m = re.search(r'"%s"=>"([^"]*)"' % re.escape(key), other_tags or "")
        return m.group(1) if m else None

    health = ["hospital", "clinic", "doctors", "health_post"]
    t = time.time()                      # each layer read goes through the whole file: a few minutes each
    points = pyogrio.read_dataframe(str(pbf), layer="points", bbox=KARNALI, where=" OR ".join(
        [f"other_tags LIKE '%\"amenity\"=>\"{v}\"%'" for v in health] + ["other_tags LIKE '%\"healthcare\"=>%'"]))
    print(f"  health facilities mapped as points: {len(points)} ({time.time() - t:.0f} s)")
    t = time.time()
    areas = pyogrio.read_dataframe(str(pbf), layer="multipolygons", bbox=KARNALI, where=
        "amenity IN ('hospital','clinic','doctors','health_post') OR other_tags LIKE '%\"healthcare\"=>%'")
    print(f"  health facilities mapped as areas (buildings or compounds): {len(areas)} ({time.time() - t:.0f} s)")
    t = time.time()
    lines = pyogrio.read_dataframe(str(pbf), layer="lines", bbox=KARNALI, where="highway IS NOT NULL")
    print(f"  roads and paths: {len(lines)} lines ({time.time() - t:.0f} s)")

    rows_ = []
    for kind, gdf, id_col in [("node", points, "osm_id"), ("area", areas, "osm_way_id")]:
        for _, r in gdf.iterrows():
            other = r.get("other_tags")
            amenity = r.get("amenity") if "amenity" in gdf.columns and r.get("amenity") else tag(other, "amenity")
            rows_.append({"osm_type": kind, "osm_id": str(r.get(id_col) or r.get("osm_id") or ""), "name": r.get("name"),
                          "name_en": tag(other, "name:en"), "amenity": amenity, "healthcare": tag(other, "healthcare"),
                          "operator_type": tag(other, "operator:type"), "beds": tag(other, "beds"),
                          "geometry": r.geometry.representative_point()})
    facilities = gpd.GeoDataFrame(rows_, geometry="geometry", crs="EPSG:4326").to_crs(CRS)
    roads = gpd.GeoDataFrame({"osm_id": lines["osm_id"].astype(str), "highway": lines["highway"], "name": lines["name"],
                              "surface": [tag(o, "surface") for o in lines["other_tags"]],
                              "tracktype": [tag(o, "tracktype") for o in lines["other_tags"]]},
                             geometry=lines.geometry, crs="EPSG:4326").to_crs(CRS)
    # The notebooks burn the lines into 100 m cells: 10 m of detail is plenty, and the file is three times smaller
    roads["geometry"] = roads.geometry.simplify(10)
    path = HERE / "osm_karnali.gpkg"
    facilities.to_file(path, layer="health_facilities", driver="GPKG")
    roads.to_file(path, layer="roads", driver="GPKG")
    print(f"    saved osm_karnali.gpkg: {path.stat().st_size / 1e6:.1f} MB ({len(facilities)} facilities, {len(roads)} lines)")
    print("    facilities by amenity:", facilities["amenity"].fillna("-").value_counts().to_dict())
    print("    facilities by healthcare:", facilities["healthcare"].fillna("-").value_counts().head(8).to_dict())
    print("    roads by type:", roads["highway"].value_counts().head(12).to_dict())
    import datetime as _dt
    sources.append({"layer": "osm_karnali.gpkg", "source": f"OpenStreetMap, Geofabrik extract {url}, file dated "
                    f"{_dt.datetime.fromtimestamp(pbf.stat().st_mtime, _dt.timezone.utc):%Y-%m-%d}"})

stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
for s in sources:
    s["downloaded"] = stamp
csv = HERE / ("sources_health.csv" if not ONLY else f"sources_health_{'_'.join(ONLY)}.csv")
pd.DataFrame(sources).to_csv(csv, index=False)
print("\nDone. Please send me the files this script saved in this folder, except nepal-latest.osm.pbf.")
