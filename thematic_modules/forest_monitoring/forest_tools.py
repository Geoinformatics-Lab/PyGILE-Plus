"""Shared code for the forest monitoring module.

The notebooks explain each step as they use it; this file keeps one copy of the
code so that all notebooks use exactly the same steps.
"""
from pathlib import Path

import numpy as np
import rasterio
from affine import Affine

MODULE = Path(__file__).resolve().parent
DATA = MODULE / "data"
OUT = MODULE / "outputs"
COURSE_DATA = MODULE.parent.parent / "PyGILE_course" / "data"

S2_CREDIT = "Contains modified Copernicus Sentinel data, processed by ESA."
LANDSAT_CREDIT = "Landsat 5, 8 and 9 courtesy of the U.S. Geological Survey."
MODIS_CREDIT = "MODIS MCD64A1 and MOD13Q1 v061, NASA LP DAAC."
WC_CREDIT = "ESA WorldCover 2021 (CC BY 4.0)."
ESRI_CREDIT = "Esri / Impact Observatory 10 m land cover (CC BY 4.0)."
DEM_CREDIT = "Copernicus DEM GLO-30 (DLR, Airbus, ESA)."
DISTRICT_CREDIT = "Districts: geoJSON-Nepal (Survey Department of Nepal, via OCHA)."

S2_BANDS = ["B02", "B03", "B04", "B05", "B06", "B07", "B08", "B11", "B12"]

# Land cover classes: code -> (name, colour)
WORLDCOVER = {10: ("Tree cover", "#006400"), 20: ("Shrubland", "#ffbb22"), 30: ("Grassland", "#ffff4c"),
              40: ("Cropland", "#f096ff"), 50: ("Built-up", "#fa0000"), 60: ("Bare / sparse", "#b4b4b4"),
              80: ("Permanent water", "#0064c8"), 90: ("Herbaceous wetland", "#0096a0")}
ESRI = {1: ("Water", "#419bdf"), 2: ("Trees", "#397d49"), 4: ("Flooded vegetation", "#7a87c6"), 5: ("Crops", "#e49635"),
        7: ("Built area", "#c4281b"), 8: ("Bare ground", "#a59b8f"), 9: ("Snow / ice", "#a8ebff"), 11: ("Rangeland", "#e3e2c3")}

# Burn severity from dNBR (Key and Benson, 2006, USGS FIREMON), lower bounds
SEVERITY = [("unburned or regrowth", -1.0, "#1a9850"), ("low", 0.10, "#fee08b"), ("moderate-low", 0.27, "#fdae61"),
            ("moderate-high", 0.44, "#f46d43"), ("high", 0.66, "#a50026")]


def read(path, band=None):
    """A GeoTIFF as float32 with NaN for no data; returns (array, profile)."""
    with rasterio.open(path) as src:
        a = src.read().astype("float32") if band is None else src.read(band).astype("float32")
        if src.nodata is not None:
            a[a == src.nodata] = np.nan
        return a, src.profile


def read_reflectance(name):
    """A Sentinel-2 or Landsat file of data/ as reflectance (value / 10000), NaN where 0."""
    a, profile = read(DATA / name)
    return a / 10000, profile


def nd(a, b):
    """Normalised difference (a - b) / (a + b)."""
    with np.errstate(divide="ignore", invalid="ignore"):
        return (a - b) / (a + b)


def extent_km(profile_or_transform, shape=None):
    """[left, right, bottom, top] in km, for imshow(extent=...)."""
    if not isinstance(profile_or_transform, Affine):     # a rasterio profile (dict-like) rather than a transform
        t, (h, w) = profile_or_transform["transform"], (profile_or_transform["height"], profile_or_transform["width"])
    else:
        t, (h, w) = profile_or_transform, shape
    return [t.c / 1000, (t.c + w * t.a) / 1000, (t.f + h * t.e) / 1000, t.f / 1000]


def km_axes(ax, title=None):
    ax.set_xlabel("Easting (km, UTM 45N)")
    ax.set_ylabel("Northing (km)")
    if title:
        ax.set_title(title)


def credit(fig, text):
    """A source line under the figure (the notebook saves figures with a tight box, so it stays in view)."""
    fig.text(0.01, -0.01, text, fontsize=8, color="0.35", va="top")


def stretch(rgb, top):
    """Scale reflectance bands for display: each band divided by its top value, clipped to 0..1, NaN white."""
    out = rgb / np.asarray(top)
    return np.where(np.isnan(out), 1.0, np.clip(out, 0, 1))


def transform_of(ds):
    """The affine transform of an xarray grid with x and y cell-centre coordinates."""
    x, y = ds.x.values, ds.y.values
    dx, dy = x[1] - x[0], y[1] - y[0]
    return Affine(dx, 0, x[0] - dx / 2, 0, dy, y[0] - dy / 2)


def districts():
    import geopandas as gpd
    return gpd.read_file(COURSE_DATA / "nepal_districts.geojson").to_crs("EPSG:32645").reset_index(drop=True)


def district_grid(districts_gdf, transform, shape):
    """A grid of district numbers (row number + 1); 0 outside Nepal."""
    from rasterio import features
    return features.rasterize(((g, i + 1) for i, g in enumerate(districts_gdf.geometry)), out_shape=shape,
                              transform=transform, fill=0, dtype="int16")


def onto_grid(array, src_transform, profile, resampling="nearest"):
    """Resample an array (same CRS, UTM 45N) onto the grid of profile."""
    from rasterio.warp import reproject, Resampling
    out = np.zeros((profile["height"], profile["width"]), dtype="float32")
    reproject(np.asarray(array, dtype="float32"), out, src_transform=src_transform, src_crs="EPSG:32645",
              dst_transform=profile["transform"], dst_crs="EPSG:32645", resampling=getattr(Resampling, resampling))
    return out


def modis_burned():
    """MODIS burned area of Nepal: (first burn month per year as an xarray DataArray (year, y, x), transform)."""
    import xarray as xr
    ds = xr.open_dataset(DATA / "burned_nepal_2001_2024.nc")
    return ds["first_burn_month"], transform_of(ds)


def modis_ndvi(first_year=2003, last_year=2023, keep=(0, 1)):
    """MODIS NDVI (float, NaN where the pixel reliability is not in keep: 0 good, 1 marginal)."""
    import pandas as pd
    import xarray as xr
    ds = xr.open_dataset(DATA / "modis_ndvi_2001_2024.nc")
    years = pd.DatetimeIndex(ds.time.values).year
    ds = ds.isel(time=(years >= first_year) & (years <= last_year))
    ndvi = (ds["ndvi"].astype("float32") / 10000).where(ds["reliability"].isin(list(keep)) & (ds["ndvi"] > -3000))
    return ndvi, transform_of(ds)


def show_classes(ax, arr, classes, extent):
    """Draw a land cover grid with the colours of classes (dict code -> (name, colour)); return legend handles."""
    import matplotlib.patches as mpatches
    from matplotlib.colors import ListedColormap
    present = [c for c in classes if np.any(arr == c)]
    lookup = np.full(int(max(classes)) + 1, np.nan)
    for i, c in enumerate(present):
        lookup[c] = i
    safe = np.where(np.isfinite(arr), arr, 0).astype(int).clip(0, len(lookup) - 1)
    idx = lookup[safe]
    ax.imshow(idx, cmap=ListedColormap([classes[c][1] for c in present]), vmin=-0.5, vmax=len(present) - 0.5,
              extent=extent, interpolation="nearest")
    return [mpatches.Patch(color=classes[c][1], label=classes[c][0]) for c in present]
