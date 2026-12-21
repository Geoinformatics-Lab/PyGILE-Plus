# PyGILE-Plus ZOO services: DEM to Cloud Optimized GeoTIFF, and slope.
#
# ZOO-Project runs these functions when a client calls the processes
# PyGILE.DemToCog and PyGILE.Slope. Each function receives three
# dictionaries (conf, inputs, outputs), fills outputs, and returns
# zoo.SERVICE_SUCCEEDED or zoo.SERVICE_FAILED.
#
# The code must run inside the ZOO container: Python 3.6 and GDAL 3.0 in
# zooproject/zoo-project:latest. GDAL 3.0 has no COG driver (it came in
# GDAL 3.1), so DemToCog builds the COG the classic way: a tiled GeoTIFF,
# internal overviews, then a copy that puts the overviews first.
import os

import zoo
from osgeo import gdal, osr

gdal.UseExceptions()
gdal.SetConfigOption("GDAL_PAM_ENABLED", "NO")   # no .aux.xml files beside the outputs

DATA_ROOT = "/data"                # the shared folder, as the ZOO container sees it
MAX_CELLS = 400 * 1000 * 1000      # refuse rasters larger than this (a size limit for a shared server)
COMPRESSIONS = ("DEFLATE", "LZW", "NONE")


def _fail(conf, message):
    """Report a clear error to the client."""
    conf["lenv"]["message"] = message
    return zoo.SERVICE_FAILED


def _check_input(conf, path):
    """Return an error message if path is not a readable raster inside DATA_ROOT, else None."""
    full = os.path.realpath(path)
    if not full.startswith(DATA_ROOT + "/"):
        return "The input must be a file inside " + DATA_ROOT + ", not " + path
    if not os.path.isfile(full):
        return "No such file: " + path
    try:
        ds = gdal.Open(full)
    except RuntimeError as err:
        return "GDAL cannot read " + path + ": " + str(err)
    cells = ds.RasterXSize * ds.RasterYSize
    if cells > MAX_CELLS:
        return "The raster has " + str(cells) + " cells; this service accepts at most " + str(MAX_CELLS)
    return None


def _output_path(path, suffix):
    """outputs/<name>_<suffix>.tif inside the shared folder."""
    out_dir = os.path.join(DATA_ROOT, "outputs")
    if not os.path.isdir(out_dir):
        os.makedirs(out_dir)
    name = os.path.splitext(os.path.basename(path))[0]
    return os.path.join(out_dir, name + "_" + suffix + ".tif")


def DemToCog(conf, inputs, outputs):
    """Turn a raster into a Cloud Optimized GeoTIFF."""
    path = inputs["dem"]["value"]
    problem = _check_input(conf, path)
    if problem:
        return _fail(conf, problem)

    compression = inputs["compression"]["value"].upper()
    if compression not in COMPRESSIONS:
        return _fail(conf, "compression must be one of " + ", ".join(COMPRESSIONS))
    try:
        levels = [int(v) for v in inputs["overviews"]["value"].split(",") if v.strip()]
    except ValueError:
        return _fail(conf, "overviews must be whole numbers separated by commas, such as 2,4,8,16")
    if not levels or min(levels) < 2:
        return _fail(conf, "overviews must be 2 or more, such as 2,4,8,16")

    src = gdal.Open(path)
    is_float = gdal.GetDataTypeName(src.GetRasterBand(1).DataType).startswith("Float")
    options = ["TILED=YES", "BLOCKXSIZE=512", "BLOCKYSIZE=512", "BIGTIFF=IF_SAFER"]
    if compression != "NONE":
        options += ["COMPRESS=" + compression, "PREDICTOR=" + ("3" if is_float else "2")]

    out_path = _output_path(path, "cog")
    tmp_path = out_path.replace(".tif", "_tmp.tif")
    try:
        conf["lenv"]["message"] = "Writing a tiled copy"
        zoo.update_status(conf, 10)
        tmp = gdal.Translate(tmp_path, src, format="GTiff", creationOptions=options)
        conf["lenv"]["message"] = "Building overviews " + inputs["overviews"]["value"]
        zoo.update_status(conf, 40)
        if compression != "NONE":
            gdal.SetConfigOption("COMPRESS_OVERVIEW", compression)
        tmp.BuildOverviews("AVERAGE", levels)
        tmp = None                                      # close the file, so the overviews are written
        conf["lenv"]["message"] = "Putting the overviews first"
        zoo.update_status(conf, 70)
        gdal.Translate(out_path, tmp_path, format="GTiff",
                       creationOptions=options + ["COPY_SRC_OVERVIEWS=YES"])
    except RuntimeError as err:
        return _fail(conf, "GDAL failed: " + str(err))
    finally:
        gdal.SetConfigOption("COMPRESS_OVERVIEW", None)
        if os.path.exists(tmp_path):
            os.remove(tmp_path)

    outputs["cog"]["value"] = out_path
    outputs["size_mb"]["value"] = str(round(os.path.getsize(out_path) / 1e6, 3))
    return zoo.SERVICE_SUCCEEDED


def Slope(conf, inputs, outputs):
    """Slope in degrees from a DEM, in a projected CRS (metres), as a tiled GeoTIFF.

    A DEM in latitude and longitude is first reprojected to the EPSG code given in the
    input "epsg" (default 32645, UTM zone 45N), because slope needs metres in all three axes.
    """
    path = inputs["dem"]["value"]
    problem = _check_input(conf, path)
    if problem:
        return _fail(conf, problem)
    try:
        epsg = int(inputs["epsg"]["value"])
    except ValueError:
        return _fail(conf, "epsg must be a whole number, such as 32645")

    src = gdal.Open(path)
    srs = osr.SpatialReference(wkt=src.GetProjection())
    out_path = _output_path(path, "slope")
    tmp_path = out_path.replace(".tif", "_utm_tmp.tif")
    try:
        if srs.IsGeographic():
            conf["lenv"]["message"] = "Reprojecting to EPSG:" + str(epsg)
            zoo.update_status(conf, 20)
            src = gdal.Warp(tmp_path, src, dstSRS="EPSG:" + str(epsg), resampleAlg="bilinear",
                            creationOptions=["TILED=YES"])
        conf["lenv"]["message"] = "Computing slope"
        zoo.update_status(conf, 60)
        result = gdal.DEMProcessing(out_path, src, "slope", computeEdges=True,
                                    creationOptions=["TILED=YES", "COMPRESS=DEFLATE", "PREDICTOR=3"])
        result = None                               # close the file, so it is complete on disk
        src = None
    except RuntimeError as err:
        return _fail(conf, "GDAL failed: " + str(err))
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)

    ds = gdal.Open(out_path)                        # keep the dataset open while its band is used
    stats = ds.GetRasterBand(1).ComputeStatistics(False)   # min, max, mean, standard deviation
    ds = None
    outputs["slope"]["value"] = out_path
    outputs["mean_slope_deg"]["value"] = str(round(stats[2], 2))
    return zoo.SERVICE_SUCCEEDED
