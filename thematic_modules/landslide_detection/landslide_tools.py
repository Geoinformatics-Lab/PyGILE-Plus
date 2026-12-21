"""Shared code for the landslide detection module.

The notebooks explain each part as they use it; this file only keeps one copy of
the code so that notebooks 2 to 6 use exactly the same steps.
"""
import json
from pathlib import Path

import numpy as np
import geopandas as gpd
import rasterio
from rasterio import features
from rasterio.warp import reproject, Resampling

MODULE = Path(__file__).resolve().parent
DATA = MODULE / "data"
OUT = MODULE / "outputs"
CONFIG_FILE = OUT / "config.json"

CHANNELS = ["B02", "B03", "B04", "B08", "B11", "B12", "NDVI_2015", "NDVI_2014", "slope_deg"]


def load_config():
    """The settings written by notebook 1."""
    with open(CONFIG_FILE) as f:
        return json.load(f)


# ----------------------------------------------------------------- notebook 2
def build_stack(region):
    """Input channels and labels of one region on the 10 m Sentinel-2 grid.

    Returns (stack, label, valid, profile, inventory):
      stack      float32 (9, rows, cols): B02 B03 B04 B08 B11 B12 as reflectance, NDVI 2015,
                 NDVI 2014 (Landsat 8, before the earthquake, resampled from 30 m) and slope in
                 degrees (Copernicus DEM, computed at 30 m, resampled); NaN where unknown
      label      uint8 (rows, cols): 1 inside a mapped landslide, else 0
      valid      bool (rows, cols): True where all channels have a value
      profile    the Sentinel-2 file's rasterio profile (grid, CRS, transform)
      inventory  the region's landslide polygons (GeoDataFrame, EPSG:32645)
    """
    with rasterio.open(DATA / f"s2_2015_{region}.tif") as src:
        s2 = src.read().astype("float32")
        profile = src.profile
    grid = (profile["height"], profile["width"])
    nodata = (s2 == 0).any(axis=0)
    s2 = s2 * 0.0001
    s2[:, nodata] = np.nan

    def onto_grid(array, src_transform, src_crs):
        out = np.full((array.shape[0],) + grid, np.nan, dtype="float32")
        reproject(array, out, src_transform=src_transform, src_crs=src_crs, dst_transform=profile["transform"],
                  dst_crs=profile["crs"], resampling=Resampling.bilinear, src_nodata=np.nan, dst_nodata=np.nan)
        return out

    with rasterio.open(DATA / f"landsat_2014_{region}.tif") as src:
        ls = src.read().astype("float32")
        ls[ls == 0] = np.nan
        ls = ls * 0.0000275 - 0.2                       # Landsat Collection 2 Level-2 reflectance
        ls = onto_grid(ls, src.transform, src.crs)
    with rasterio.open(DATA / f"dem_{region}.tif") as src:
        dem = src.read(1).astype("float32")
        dy, dx = np.gradient(dem, src.res[1], src.res[0])
        slope = np.degrees(np.arctan(np.hypot(dx, dy))).astype("float32")
        slope = onto_grid(slope[None], src.transform, src.crs)[0]

    with np.errstate(divide="ignore", invalid="ignore"):
        ndvi_2015 = (s2[3] - s2[2]) / (s2[3] + s2[2])
        ndvi_2014 = (ls[3] - ls[2]) / (ls[3] + ls[2])
    # In deep shadow both reflectances are close to 0 (Landsat's can even be negative), and the
    # ratio explodes: keep NDVI in its real range of -1 to 1.
    ndvi_2015, ndvi_2014 = np.clip(ndvi_2015, -1, 1), np.clip(ndvi_2014, -1, 1)
    stack = np.concatenate([s2, ndvi_2015[None], ndvi_2014[None], slope[None]]).astype("float32")

    inventory = gpd.read_file(DATA / "landslides_gnyawali_2015.gpkg", layer="landslides")
    inventory = inventory[inventory["region"] == region].reset_index(drop=True)
    label = features.rasterize(((geom, 1) for geom in inventory.geometry), out_shape=grid,
                               transform=profile["transform"], dtype="uint8")
    valid = ~np.isnan(stack).any(axis=0)
    return stack, label, valid, profile, inventory


def block_grid(shape, block_cells):
    """Block number of every cell: square blocks of block_cells x block_cells cells."""
    rows, cols = shape
    return (np.arange(rows)[:, None] // block_cells) * 1000 + np.arange(cols)[None, :] // block_cells


def split_blocks(blocks, seed, shares=(0.6, 0.2)):
    """Assign blocks at random to train, val and test: {block number: part}."""
    ids = np.unique(blocks)
    np.random.default_rng(seed).shuffle(ids)
    n = len(ids)
    return {int(b): "train" if i < shares[0] * n else "val" if i < (shares[0] + shares[1]) * n else "test"
            for i, b in enumerate(ids)}


def scale(stack, mean, std):
    """Standardise each channel with the training mean and std; unknown cells become 0."""
    mean, std = np.asarray(mean, "float32"), np.asarray(std, "float32")
    return np.nan_to_num((stack - mean[:, None, None]) / std[:, None, None]).astype("float32")


def cut_tiles(scaled, target, blocks, part_of_block, part, n_tiles, tile, block_cells, seed):
    """Random tiles inside the blocks of one part; every second tile holds landslide cells.

    target holds 0, 1, or 255 for cells to ignore. Returns arrays (n, channels, tile, tile)
    and (n, tile, tile).
    """
    rng = np.random.default_rng(seed)
    rows, cols = target.shape
    ids = [b for b, p in part_of_block.items() if p == part]
    X, Y, tries = [], [], 0
    while len(X) < n_tiles and tries < n_tiles * 200:
        tries += 1
        b = ids[rng.integers(len(ids))]
        r0, c0 = (b // 1000) * block_cells, (b % 1000) * block_cells
        h, w = min(block_cells, rows - r0), min(block_cells, cols - c0)
        if h < tile or w < tile:
            continue
        r, c = r0 + rng.integers(0, h - tile + 1), c0 + rng.integers(0, w - tile + 1)
        y = target[r:r + tile, c:c + tile]
        if (y == 255).mean() > 0.5:
            continue
        if len(X) % 2 == 0 and (y == 1).mean() < 0.01:
            continue                                    # even positions: tiles with landslides
        X.append(scaled[:, r:r + tile, c:c + tile])
        Y.append(y)
    return np.stack(X), np.stack(Y)


# ----------------------------------------------------------------- notebooks 3 to 6
def pixel_scores(predicted, truth):
    """Precision, recall, F1 and IoU of the landslide class, from two boolean arrays."""
    tp = int((predicted & truth).sum())
    fp = int((predicted & ~truth).sum())
    fn = int((~predicted & truth).sum())
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    iou = tp / (tp + fp + fn) if tp + fp + fn else 0.0
    return {"precision": precision, "recall": recall, "F1": f1, "IoU": iou}


# ----------------------------------------------------------------- notebooks 4 to 6
def _torch_parts():
    """Import PyTorch only where it is needed, so notebooks 1 to 3 run without it."""
    import torch
    import torch.nn.functional as F
    from torch import nn
    import pytorch_lightning as pl
    return torch, F, nn, pl


def make_unet_classes():
    """Define the U-Net and its Lightning wrapper (notebook 4 explains both)."""
    torch, F, nn, pl = _torch_parts()

    def double_conv(n_in, n_out):
        return nn.Sequential(nn.Conv2d(n_in, n_out, 3, padding=1), nn.BatchNorm2d(n_out), nn.ReLU(inplace=True),
                             nn.Conv2d(n_out, n_out, 3, padding=1), nn.BatchNorm2d(n_out), nn.ReLU(inplace=True))

    class UNet(nn.Module):
        """A U-Net with three levels down and up, and one output: the landslide score of each cell."""

        def __init__(self, n_in=9, width=16):
            super().__init__()
            self.down1 = double_conv(n_in, width)
            self.down2 = double_conv(width, 2 * width)
            self.down3 = double_conv(2 * width, 4 * width)
            self.bottom = double_conv(4 * width, 8 * width)
            self.up3 = nn.ConvTranspose2d(8 * width, 4 * width, 2, stride=2)
            self.dec3 = double_conv(8 * width, 4 * width)
            self.up2 = nn.ConvTranspose2d(4 * width, 2 * width, 2, stride=2)
            self.dec2 = double_conv(4 * width, 2 * width)
            self.up1 = nn.ConvTranspose2d(2 * width, width, 2, stride=2)
            self.dec1 = double_conv(2 * width, width)
            self.out = nn.Conv2d(width, 1, 1)

        def forward(self, x):
            d1 = self.down1(x)
            d2 = self.down2(F.max_pool2d(d1, 2))
            d3 = self.down3(F.max_pool2d(d2, 2))
            b = self.bottom(F.max_pool2d(d3, 2))
            x = self.dec3(torch.cat([self.up3(b), d3], dim=1))
            x = self.dec2(torch.cat([self.up2(x), d2], dim=1))
            x = self.dec1(torch.cat([self.up1(x), d1], dim=1))
            return self.out(x)[:, 0]                    # (batch, rows, cols)

    def bce_dice_loss(logits, target):
        """Binary cross-entropy plus Dice loss, ignoring cells marked 255."""
        keep = target != 255
        t = (target == 1).float()[keep]
        z = logits[keep]
        bce = F.binary_cross_entropy_with_logits(z, t)
        p = torch.sigmoid(z)
        dice = 1 - (2 * (p * t).sum() + 1) / (p.sum() + t.sum() + 1)
        return bce + dice

    class LitUNet(pl.LightningModule):
        """The U-Net with its loss, optimiser and augmentation, for a Lightning Trainer."""

        def __init__(self, n_in=9, width=16, lr=0.003):
            super().__init__()
            self.save_hyperparameters()
            self.net = UNet(n_in, width)

        def forward(self, x):
            return self.net(x)

        def training_step(self, batch, batch_idx):
            x, y = batch
            k = int(torch.randint(4, (1,)))             # flips and rotations (Part E, E5)
            x, y = torch.rot90(x, k, dims=(2, 3)), torch.rot90(y, k, dims=(1, 2))
            if torch.rand(1) < 0.5:
                x, y = torch.flip(x, dims=(3,)), torch.flip(y, dims=(2,))
            loss = bce_dice_loss(self(x), y)
            self.log("train_loss", loss, on_step=False, on_epoch=True)
            return loss

        def validation_step(self, batch, batch_idx):
            x, y = batch
            logits = self(x)
            self.log("val_loss", bce_dice_loss(logits, y), on_epoch=True)
            keep = y != 255
            pred, truth = (logits > 0) & keep, (y == 1)
            inter, union = (pred & truth).sum(), ((pred | truth) & keep).sum()
            self.log("val_iou", (inter / union.clamp(min=1)).float(), on_epoch=True)

        def configure_optimizers(self):
            return torch.optim.Adam(self.parameters(), lr=self.hparams.lr)

    return UNet, LitUNet, bce_dice_loss


def predict_probability(model, scaled, multiple=8):
    """Landslide probability for every cell of a scaled stack, padded to a multiple of 8 and cut back."""
    torch, F, nn, pl = _torch_parts()
    rows, cols = scaled.shape[1:]
    pad_r, pad_c = (multiple - rows % multiple) % multiple, (multiple - cols % multiple) % multiple
    x = F.pad(torch.from_numpy(scaled), (0, pad_c, 0, pad_r))[None]
    model.eval()
    device = next(model.parameters()).device
    with torch.no_grad():
        logits = model(x.to(device))[0, :rows, :cols]
    return torch.sigmoid(logits).cpu().numpy()
