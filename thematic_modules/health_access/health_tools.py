"""Shared code for the health access module (Karnali Province).

The notebooks explain each step as they use it; this file keeps one copy of the
code so that all notebooks use exactly the same steps.
"""
from pathlib import Path

import numpy as np
import rasterio

MODULE = Path(__file__).resolve().parent
DATA = MODULE / "data"
OUT = MODULE / "outputs"
COURSE_DATA = MODULE.parent.parent / "PyGILE_course" / "data"
CRS = "EPSG:32644"                       # UTM zone 44N: Karnali lies in it

POP_CREDIT = "Population: WorldPop R2025A, 2024, constrained, 100 m (CC BY 4.0)."
OSM_CREDIT = "Health facilities and roads: © OpenStreetMap contributors (ODbL), Geofabrik extract of 20 December 2026."
DEM_CREDIT = "Copernicus DEM GLO-90 (DLR, Airbus, ESA)."
WC_CREDIT = "ESA WorldCover 2021 (CC BY 4.0)."
BOUNDARY_CREDIT = "Districts: geoJSON-Nepal (MIT), from OCHA / Survey Department of Nepal."

# Official counts of public health facilities in 2074/75 (2017/18), Department of Health Services,
# as tabled by Public Health Update (publichealthupdate.com, "Number of Health Facilities in Karnali Province").
OFFICIAL_2017 = {"Dolpa": 24, "Mugu": 32, "Humla": 28, "Jumla": 43, "Kalikot": 30, "Dailekh": 81,
                 "Jajarkot": 35, "Rukum West": 30, "Salyan": 48, "Surkhet": 113}   # public and non-public

# Assumed travel speeds of motor vehicles on OpenStreetMap road classes (km/h). Most roads of Karnali
# are narrow, steep and partly unpaved, so these are slow; notebook 6 tests other values.
VEHICLE_KMH = {"trunk": 40, "primary": 35, "secondary": 30, "tertiary": 25, "unclassified": 20,
               "residential": 15, "service": 15, "road": 15, "living_street": 10, "track": 10}
FOOT_ONLY = ["path", "footway", "steps", "pedestrian", "bridleway"]
OFF_PATH = 0.6                           # walking off paths: Tobler's factor (3/5 of the speed on a path)

# Facility kinds, from the facility's name (Latin or Devanagari script), checked in this order
KINDS = [("hospital", ["hospital", "अस्पताल"]),
         ("primary health centre", ["primary health", " phc ", " phcc ", "प्राथमिक स्वास्थ्य"]),
         ("health post", ["health post", "healthpost", "health-post", " hp ", " shp ", "ilaka", "chauki", "chowki",
                          "चौकी", "चौकि", "चाैकि", "चैकि", "चैकी", "helth post"]),
         ("basic health centre", ["basic health", "aadharbhut", "adharbhut", "adhar bhut", "aadarbut", "आधारभूत", "आधारभुत", "आधारतभू"]),
         ("urban health centre", ["urban health", "sahari swasthya", "शहरी स्वास्थ्य"]),
         ("community health unit", ["community health", "सामुदायिक", "health unit"]),
         ("birthing centre", ["birthing", "delivery cent", "प्रसूति", "बर्थिङ"]),
         ("clinic or medical shop", ["clinic", "किलिनिक", "क्लिनिक", "medical", "pharma", "फार्मा", "dental"])]
KIND_COLOURS = {"hospital": "#d62728", "primary health centre": "#ff7f0e", "health post": "#1f77b4",
                "basic health centre": "#17becf", "urban health centre": "#9467bd", "community health unit": "#2ca02c",
                "birthing centre": "#e377c2", "clinic or medical shop": "#bcbd22",
                "other or unnamed": "#7f7f7f"}


def grid():
    """The 100 m grid of the module: (shape, transform)."""
    with rasterio.open(DATA / "dem_karnali.tif") as src:
        return src.shape, src.transform


def dem():
    with rasterio.open(DATA / "dem_karnali.tif") as src:
        a = src.read(1).astype("float32")
        a[a == src.nodata] = np.nan
        return a


def population():
    """People per 100 m cell (WorldPop 2024); 0 where nobody lives or outside Nepal."""
    with rasterio.open(DATA / "population_karnali.tif") as src:
        a = src.read(1).astype("float32")
    return np.where(a > 0, a, 0)


def worldcover():
    with rasterio.open(DATA / "worldcover_karnali.tif") as src:
        return src.read(1)


def districts():
    """The 10 districts of Karnali Province (NP06), in UTM 44N."""
    import geopandas as gpd
    d = gpd.read_file(COURSE_DATA / "nepal_districts.geojson")
    return d[d["province_code"] == "NP06"].to_crs(CRS).sort_values("district").reset_index(drop=True)


def district_grid(d=None):
    """Grid of district numbers (1 to 10 in the order of districts(); 0 outside Karnali) and the names."""
    from rasterio import features
    d = districts() if d is None else d
    shape, transform = grid()
    z = features.rasterize(zip(d.geometry, range(1, len(d) + 1)), out_shape=shape, transform=transform, dtype="uint8")
    return z, list(d["district"])


def district_hospitals():
    """District headquarters inside the grid, each with a district hospital.

    The course layer has the 75 districts before 2015; its point "Jumlikhalanga" is the old Rukum headquarters,
    so it is replaced by Musikot, headquarters of Rukum West since 2017 (28.63 N, 82.49 E, Wikipedia)."""
    import geopandas as gpd
    import pandas as pd
    from shapely.geometry import Point, box
    hq = gpd.read_file(COURSE_DATA / "district_headquarters.geojson")
    hq = hq[hq["name"] != "Jumlikhalanga"]
    musikot = gpd.GeoDataFrame({"name": ["Musikot"]}, geometry=[Point(82.49, 28.63)], crs="EPSG:4326")
    hq = gpd.GeoDataFrame(pd.concat([hq.to_crs("EPSG:4326"), musikot], ignore_index=True), crs="EPSG:4326")
    shape, t = grid()
    inside = box(t.c, t.f + shape[0] * t.e, t.c + shape[1] * t.a, t.f)
    hq = hq.to_crs(CRS)
    return hq[hq.within(inside)].sort_values("name").reset_index(drop=True)


def kind_of(name, name_en, amenity, healthcare):
    """The kind of a facility, read from its name; tags only as a fallback."""
    text = " " + " ".join(str(v).lower() for v in (name, name_en) if isinstance(v, str)).replace(",", " ") + " "
    for kind, words in KINDS:
        if any(w in text for w in words):
            return kind
    if healthcare == "birthing_centre":
        return "birthing centre"
    return "other or unnamed"


def facilities():
    """OpenStreetMap health facilities, as cleaned in notebook 2: no pharmacies and dentists, no double entries."""
    import geopandas as gpd
    f = gpd.read_file(DATA / "osm_karnali.gpkg", layer="health_facilities")
    drop = f["amenity"].isin(["pharmacy", "dentist"]) | f["healthcare"].isin(["pharmacy", "dentist", "blood_donation"])
    f = f[~drop].copy()
    f["kind"] = [kind_of(*r) for r in f[["name", "name_en", "amenity", "healthcare"]].itertuples(index=False)]
    # A facility drawn both as a point and as a building: keep the point
    areas, nodes = f[f["osm_type"] == "area"], f[f["osm_type"] == "node"]
    if len(areas) and len(nodes):
        near = gpd.sjoin_nearest(areas, nodes[["geometry"]], max_distance=100, how="left", distance_col="d")
        twice = near.index[near["d"].notna()].unique()
        f = f.drop(index=twice)
    return f.reset_index(drop=True)


def cells(points):
    """(row, column) of the grid cells under points, leaving out points outside the grid."""
    shape, t = grid()
    rows, cols = rasterio.transform.rowcol(t, points.geometry.x.values, points.geometry.y.values)
    rows, cols = np.asarray(rows), np.asarray(cols)
    ok = (rows >= 0) & (rows < shape[0]) & (cols >= 0) & (cols < shape[1])
    return list(zip(rows[ok], cols[ok]))


def walking_kmh(slope):
    """Tobler's hiking function on a path, averaged over walking up and down a slope (slope = rise / run)."""
    tobler = lambda s: 6 * np.exp(-3.5 * np.abs(s + 0.05))
    return (tobler(slope) + tobler(-slope)) / 2


def slope():
    """Slope as rise / run, from the DEM (100 m cells)."""
    z = dem()
    gy, gx = np.gradient(np.where(np.isnan(z), np.nanmean(z), z), 100)
    return np.hypot(gx, gy)


def road_grids(roads=None, vehicle_kmh=VEHICLE_KMH):
    """Two grids from the OpenStreetMap lines: cells with any path or road, and the vehicle speed (0 = none)."""
    import geopandas as gpd
    from rasterio import features
    shape, t = grid()
    if roads is None:
        roads = gpd.read_file(DATA / "osm_karnali.gpkg", layer="roads")
    walkable = roads[roads["highway"].isin(FOOT_ONLY + list(vehicle_kmh))]
    on_path = features.rasterize(((g, 1) for g in walkable.geometry), out_shape=shape, transform=t,
                                 all_touched=True, dtype="uint8").astype(bool)
    vehicle = np.zeros(shape, dtype="float32")
    for cls, kmh in sorted(vehicle_kmh.items(), key=lambda kv: kv[1]):          # faster classes drawn last
        sel = roads[roads["highway"] == cls]
        if len(sel):
            hit = features.rasterize(((g, 1) for g in sel.geometry), out_shape=shape, transform=t,
                                     all_touched=True, dtype="uint8").astype(bool)
            vehicle[hit] = kmh
    return on_path, vehicle


def barriers(on_path):
    """Cells nobody crosses: snow and ice, and water (rivers, lakes), except where a path or road crosses them."""
    wc = worldcover()
    return np.isin(wc, [70, 80]) & ~on_path


def minutes_per_cell(kmh, blocked):
    """Time to cross one 100 m cell, in minutes; infinite where blocked."""
    return np.where(blocked, np.inf, 0.1 / np.maximum(kmh, 0.01) * 60).astype("float64")


def travel_hours(minutes, starts):
    """Least travel time (hours) from every cell to the nearest start cell, over the grid of minutes per cell."""
    from skimage.graph import MCP_Geometric
    cost, _ = MCP_Geometric(minutes).find_costs(starts)
    return (cost / 60).astype("float32")


def scenario(name, slope_=None, on_path=None, vehicle=None, walk_factor=1.0, off_path=OFF_PATH, vehicle_factor=1.0):
    """Minutes per cell for 'walking' or 'walking and vehicles'.

    walk_factor and vehicle_factor scale the speeds; off_path is the share of the path speed off paths."""
    s = slope() if slope_ is None else slope_
    if on_path is None:
        on_path, vehicle = road_grids()
    walk = walking_kmh(s) * walk_factor * np.where(on_path, 1.0, off_path)
    kmh = walk if name == "walking" else np.maximum(walk, vehicle * vehicle_factor)
    return minutes_per_cell(kmh, barriers(on_path))


def share_within(hours, people, zones, names, limits=(0.5, 1, 2, 4)):
    """Share of people (%) within each travel time limit, by district and for the province."""
    import pandas as pd
    rows = {}
    for i, name in enumerate(names, start=1):
        m = zones == i
        rows[name] = {f"within {h:g} h": people[m & (hours <= h)].sum() / people[m].sum() * 100 for h in limits}
    m = zones > 0
    rows["Karnali Province"] = {f"within {h:g} h": people[m & (hours <= h)].sum() / people[m].sum() * 100 for h in limits}
    return pd.DataFrame(rows).T


def median_hours(hours, people, mask):
    """The travel time that half of the people (in mask) are within."""
    t, p = hours[mask & (people > 0)], people[mask & (people > 0)]
    order = np.argsort(t)
    c = np.cumsum(p[order])
    return float(t[order][np.searchsorted(c, c[-1] / 2)])


def save(array, name, nodata=None):
    """Save a grid of the module as outputs/<name>.tif."""
    shape, t = grid()
    OUT.mkdir(exist_ok=True)
    a = np.asarray(array)
    profile = {"driver": "GTiff", "height": shape[0], "width": shape[1], "count": 1 if a.ndim == 2 else a.shape[0],
               "dtype": str(a.dtype), "crs": CRS, "transform": t, "nodata": nodata, "compress": "deflate"}
    with rasterio.open(OUT / f"{name}.tif", "w", **profile) as dst:
        dst.write(a if a.ndim == 3 else a[None])


def extent_km():
    shape, t = grid()
    return [t.c / 1000, (t.c + shape[1] * t.a) / 1000, (t.f + shape[0] * t.e) / 1000, t.f / 1000]


def km_axes(ax, title=None):
    ax.set_xlabel("Easting (km, UTM 44N)")
    ax.set_ylabel("Northing (km)")
    if title:
        ax.set_title(title)


def hillshade(z=None, azimuth=315, altitude=45):
    """Shaded relief (0..1) of the DEM, for backgrounds."""
    z = dem() if z is None else z
    z = np.where(np.isnan(z), np.nanmean(z), z)
    gy, gx = np.gradient(z, 100)
    slope_ = np.arctan(np.hypot(gx, gy))
    aspect = np.arctan2(-gx, gy)
    az, alt = np.radians(360 - azimuth + 90), np.radians(altitude)
    return np.clip(np.sin(alt) * np.cos(slope_) + np.cos(alt) * np.sin(slope_) * np.cos(az - aspect), 0, 1)


def credit(fig, text):
    """A source line under the figure (the notebook saves figures with a tight box, so it stays in view)."""
    fig.text(0.01, -0.01, text, fontsize=8, color="0.35", va="top")


def best_new_sites(minutes, hours, people, n=10, limit=1.0, allowed=None, candidates=150, half=70):
    """Choose n new facility sites, one at a time, each the site that brings the most people within `limit` hours.

    Each candidate is tested on a window of (2 * half + 1) cells around it: one hour's walk never reaches
    further than about 6 km, so the window (14 km) holds everything a new site can change.
    Returns the updated travel time and a table of the chosen sites."""
    import pandas as pd
    from scipy import ndimage
    from skimage.graph import MCP_Geometric
    hours = hours.copy()
    allowed = np.ones(hours.shape, bool) if allowed is None else allowed
    chosen = []
    for k in range(n):
        far = np.where((hours > limit) & allowed, people, 0)
        smooth = ndimage.uniform_filter(far, 21)
        peaks = (smooth == ndimage.maximum_filter(smooth, 21)) & (smooth > 0) & np.isfinite(minutes) & allowed
        rows, cols = np.nonzero(peaks)
        top = np.argsort(smooth[rows, cols])[::-1][:candidates]
        best = (0, None, None)
        for r, c in zip(rows[top], cols[top]):
            r0, c0 = max(r - half, 0), max(c - half, 0)
            window = minutes[r0:r + half + 1, c0:c + half + 1]
            t = MCP_Geometric(window).find_costs([(r - r0, c - c0)])[0] / 60
            old = hours[r0:r + half + 1, c0:c + half + 1]
            gain = people[r0:r + half + 1, c0:c + half + 1][(t <= limit) & (old > limit)].sum()
            if gain > best[0]:
                best = (gain, (r, c), (r0, c0, t))
        if best[1] is None:
            break
        gain, (r, c), (r0, c0, t) = best
        block = hours[r0:r0 + t.shape[0], c0:c0 + t.shape[1]]
        np.minimum(block, t.astype("float32"), out=block)
        chosen.append({"site": k + 1, "row": r, "col": c, "people brought within the limit": gain})
    return hours, pd.DataFrame(chosen)
