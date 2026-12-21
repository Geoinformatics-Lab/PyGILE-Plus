"""Shared code for the urban growth and heat module (Kathmandu Valley).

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

LANDSAT_CREDIT = "Landsat 5, 7, 8 and 9 Collection 2 Level-2, courtesy of the U.S. Geological Survey."
WC_CREDIT = "ESA WorldCover 2021 (CC BY 4.0)."
ESRI_CREDIT = "Esri / Impact Observatory land cover (CC BY 4.0)."
DEM_CREDIT = "Copernicus DEM GLO-30 (DLR, Airbus, ESA)."

PERIODS = ["1990", "2001", "2010", "2023"]
BANDS = ["blue", "green", "red", "nir08", "swir16", "swir22"]
FEATURES = BANDS + ["NDVI", "NDBI", "MNDWI", "NDVI texture"]
FLOOR = 1400            # m: the valley floor lies below this height

# Landmarks, UTM 45N (m)
PLACES = {"Kathmandu Durbar Square": (333113, 3065571), "Patan": (334801, 3062068),
          "Bhaktapur": (344961, 3061879), "Airport": (338200, 3064671)}
CENTRE = PLACES["Kathmandu Durbar Square"]

# Land cover classes: code -> (name, colour)
WORLDCOVER = {10: ("Tree cover", "#006400"), 20: ("Shrubland", "#ffbb22"), 30: ("Grassland", "#ffff4c"),
              40: ("Cropland", "#f096ff"), 50: ("Built-up", "#fa0000"), 60: ("Bare / sparse", "#b4b4b4"),
              80: ("Permanent water", "#0064c8"), 90: ("Herbaceous wetland", "#0096a0")}
ESRI = {1: ("Water", "#419bdf"), 2: ("Trees", "#397d49"), 4: ("Flooded vegetation", "#7a87c6"), 5: ("Crops", "#e49635"),
        7: ("Built area", "#c4281b"), 8: ("Bare ground", "#a59b8f"), 9: ("Snow / ice", "#a8ebff"), 11: ("Rangeland", "#e3e2c3")}
PERIOD_COLOURS = {"1990": "#4575b4", "2001": "#91bfdb", "2010": "#fc8d59", "2023": "#d73027"}


def read(path, band=None):
    """A GeoTIFF as float32 with NaN for no data; returns (array, profile)."""
    with rasterio.open(path) as src:
        a = src.read().astype("float32") if band is None else src.read(band).astype("float32")
        if src.nodata is not None:
            a[a == src.nodata] = np.nan
        return a, src.profile


def reflectance(period):
    """The Landsat composite of a period as reflectance (6 bands, value / 10000, NaN where 0)."""
    a, profile = read(DATA / f"landsat_{period}.tif")
    return a / 10000, profile


def nd(a, b):
    """Normalised difference (a - b) / (a + b)."""
    with np.errstate(divide="ignore", invalid="ignore"):
        return (a - b) / (a + b)


def features(img):
    """The 10 features of the classifier, from a 6-band reflectance image: (10, rows, columns)."""
    from scipy import ndimage
    blue, green, red, nir, swir1, swir2 = img
    ndvi = nd(nir, red)
    mean = ndimage.uniform_filter(ndvi, 5)                                 # NDVI texture: its spread
    spread = np.sqrt(np.maximum(ndimage.uniform_filter(ndvi ** 2, 5) - mean ** 2, 0))   # in a 5 x 5 window
    return np.stack([blue, green, red, nir, swir1, swir2, ndvi, nd(swir1, nir), nd(green, swir1), spread])


def label_groups(wc, esri):
    """Cells where WorldCover 2021 and Esri 2023 agree, in three groups: built, trees, fields."""
    return {"built": (wc == 50) & (esri == 7),
            "trees": (wc == 10) & (esri == 2),
            "fields": np.isin(wc, [30, 40]) & np.isin(esri, [5, 11])}


def training_cells(groups, n_built=4000, n_other=2000, seed=0):
    """Random cells of each group: returns (flat indices, labels 1 built / 0 not built)."""
    rng = np.random.default_rng(seed)
    pick = lambda mask, n: rng.choice(np.flatnonzero(mask.ravel()), n, replace=False)
    idx = np.concatenate([pick(groups["built"], n_built), pick(groups["trees"], n_other), pick(groups["fields"], n_other)])
    return idx, np.r_[np.ones(n_built), np.zeros(2 * n_other)].astype(int)


def built_model():
    """The random forest of notebook 2, trained on the 2023 composite."""
    from sklearn.ensemble import RandomForestClassifier
    img, _ = reflectance("2023")
    wc, _ = read(DATA / "worldcover_2021.tif", 1)
    esri = read(DATA / "lulc_2017_2023.tif")[0][1]
    idx, y = training_cells(label_groups(wc, esri))
    X = features(img).reshape(len(FEATURES), -1).T
    return RandomForestClassifier(n_estimators=200, min_samples_leaf=3, n_jobs=-1, random_state=0).fit(X[idx], y)


def predict(model, img):
    """Probability of built-up for every cell of an image."""
    f = features(img)
    return model.predict_proba(f.reshape(len(FEATURES), -1).T)[:, 1].reshape(f.shape[1:]).astype("float32")


def stable_cells(img, ref, share=0.05):
    """Cells whose place in the brightness order (rank) changed least between img and ref, in every band."""
    from scipy.stats import rankdata
    change = np.zeros(img.shape[1:], dtype="float32")
    for a, b in zip(img, ref):
        ra = rankdata(a.ravel()).reshape(a.shape) / a.size
        rb = rankdata(b.ravel()).reshape(b.shape) / b.size
        change = np.maximum(change, np.abs(ra - rb))
    return change < np.quantile(change, share)


def match_to(img, ref, stable):
    """Relative normalisation: per band, the straight line ref = gain * img + offset fitted on the stable cells."""
    out, lines = np.empty_like(img), []
    for k in range(img.shape[0]):
        gain, offset = np.polyfit(img[k][stable], ref[k][stable], 1)
        out[k] = gain * img[k] + offset
        lines.append((gain, offset))
    return out, lines


def save_probability(layers, profile):
    """Save the built-up probability of the four periods as outputs/built_probability.tif."""
    OUT.mkdir(exist_ok=True)
    out = dict(profile, count=len(layers), dtype="float32", nodata=None, compress="deflate", predictor=3)
    with rasterio.open(OUT / "built_probability.tif", "w", **out) as dst:
        dst.write(np.stack(layers).astype("float32"))
        dst.descriptions = tuple(PERIODS)


def built_probability():
    """Built-up probability of the four periods (4, rows, columns), as made in notebook 3.

    Read from outputs/built_probability.tif; if notebook 3 has not been run yet, made here the same way."""
    path = OUT / "built_probability.tif"
    if not path.exists():
        model = built_model()
        ref, profile = reflectance("2023")
        layers = []
        for period in PERIODS:
            img = reflectance(period)[0]
            if period != "2023":
                img = match_to(img, ref, stable_cells(img, ref))[0]
            layers.append(predict(model, img))
        save_probability(layers, profile)
    return read(path)


def first_built(probability, threshold=0.5):
    """The period in which each cell became built and stayed built (index into PERIODS); -1 if not built in 2023."""
    built = probability > threshold
    stays = np.logical_and.accumulate(built[::-1], axis=0)[::-1]          # built in this period and all later ones
    return np.where(stays[-1], np.argmax(stays, axis=0), -1)


def lst():
    """Land surface temperature (degrees C, NaN = cloud), the table of days, and the 90 m transform."""
    import pandas as pd
    import xarray as xr
    ds = xr.open_dataset(DATA / "lst_days.nc")
    t = ds["lst"].values.astype("float32")
    t[t == -32768] = np.nan
    days = pd.DataFrame({"date": pd.to_datetime(ds["date"].values), "period": ds["period"].values.astype(str),
                         "satellite": ds["platform"].values.astype(str)})
    x, y = ds.x.values, ds.y.values
    return t / 100, days, Affine(90, 0, x[0] - 45, 0, -90, y[0] + 45)


def to_90(a):
    """Average a 30 m grid of this module onto the 90 m grid of the temperatures (3 x 3 cells)."""
    a = np.asarray(a, dtype="float32")
    h, w = a.shape[-2] // 3, a.shape[-1] // 3
    return np.nanmean(a[..., :h * 3, :w * 3].reshape(*a.shape[:-2], h, 3, w, 3), axis=(-3, -1))


def extent_km(profile_or_transform, shape=None):
    """[left, right, bottom, top] in km, for imshow(extent=...)."""
    if not isinstance(profile_or_transform, Affine):
        t, (h, w) = profile_or_transform["transform"], (profile_or_transform["height"], profile_or_transform["width"])
    else:
        t, (h, w) = profile_or_transform, shape
    return [t.c / 1000, (t.c + w * t.a) / 1000, (t.f + h * t.e) / 1000, t.f / 1000]


def km_axes(ax, title=None):
    ax.set_xlabel("Easting (km, UTM 45N)")
    ax.set_ylabel("Northing (km)")
    if title:
        ax.set_title(title)


def mark_places(ax, names=("Kathmandu Durbar Square", "Patan", "Bhaktapur"), colour="k"):
    for name in names:
        x, y = PLACES[name]
        ax.plot(x / 1000, y / 1000, "o", ms=5, mfc="white", mec=colour)
        ax.annotate(name.replace(" Durbar Square", ""), (x / 1000, y / 1000), xytext=(4, 4), textcoords="offset points",
                    fontsize=9, color=colour)


def credit(fig, text):
    """A source line under the figure (the notebook saves figures with a tight box, so it stays in view)."""
    fig.text(0.01, -0.01, text, fontsize=8, color="0.35", va="top")


def stretch(rgb, top):
    """Scale reflectance bands for display: each band divided by its top value, clipped to 0..1, NaN white."""
    out = rgb / np.asarray(top)
    return np.where(np.isnan(out), 1.0, np.clip(out, 0, 1))


def show_classes(ax, arr, classes, extent):
    """Draw a land cover grid with the colours of classes (dict code -> (name, colour)); return legend handles."""
    import matplotlib.patches as mpatches
    from matplotlib.colors import ListedColormap
    present = [c for c in classes if np.any(arr == c)]
    lookup = np.full(int(max(classes)) + 1, np.nan)
    for i, c in enumerate(present):
        lookup[c] = i
    safe = np.where(np.isfinite(arr), arr, 0).astype(int).clip(0, len(lookup) - 1)
    ax.imshow(lookup[safe], cmap=ListedColormap([classes[c][1] for c in present]), vmin=-0.5, vmax=len(present) - 0.5,
              extent=extent, interpolation="nearest")
    return [mpatches.Patch(color=classes[c][1], label=classes[c][0]) for c in present]
