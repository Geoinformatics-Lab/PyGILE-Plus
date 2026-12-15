# PyGILE-Plus Docker

This folder holds the Dockerfile for the PyGILE-Plus image.

- To pull, build or run the image, including GPU, multi-core and HPC use, see [Get started](../Get_Started.md).
- For the included software, reproducibility and known limitations, see the [main README](../README.md).

This page adds only the details that the other two pages do not cover.

------------------------------------------------------------------------

## Environment details

GRASS-native raster and vector maps are readable through GDAL, OGR, and
GeoPandas via the bundled GDAL-GRASS driver.

### Terrain and hydrology

Alongside the four GIS engines, the environment provides independent
implementations of common terrain and flow-routing algorithms:

- RichDEM 2.3.0 (Priority-Flood, Planchon and Darboux, D8/D-infinity)
- pysheds 0.5 (flow accumulation, watershed delineation)
- Landlab 2.10.1 (landscape evolution)
- TopoToolbox 0.0.12 (quantitative geomorphology)
- xarray-spatial 0.5.3 (with CuPy 14.1.1 GPU backend)
- GRASS addons r.flowaccumulation and r.hydrobasin (parallel flow accumulation and
  watershed delineation by H. Cho), installed in `/opt/grass-addons`

### Data access and point clouds

- odc-stac 0.5.3, pystac-client, planetary-computer, earthaccess
- laspy 2.7.0, python-pdal 3.5.3

------------------------------------------------------------------------

## What `pygile-verify` checks

The command is given under [Reproducibility](../README.md#reproducibility). It
confirms GDAL 3.12 from the conda environment, GRASS raster and vector
drivers registered, SAGA tool libraries loadable, the GRASS addons r.flowaccumulation and
r.hydrobasin, WhiteboxTools and OTB availability, and that key package versions match the build.

------------------------------------------------------------------------

## Container management

```bash
docker stop pygile-plus
docker start pygile-plus
docker restart pygile-plus
docker logs pygile-plus
docker rm pygile-plus
```
