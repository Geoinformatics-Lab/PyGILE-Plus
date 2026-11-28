# Get started with PyGILE-Plus

[Back to the main README](README.md)

## Start the course

1. **Install Docker Desktop** from [docker.com](https://docs.docker.com/get-started/get-docker/) and start it. On Windows, accept WSL 2 when it asks. Keep about 30 GB free: the image is large because it also holds the research tools.
2. **Get this repository**: `git clone https://github.com/Geoinformatics-Lab/PyGILE-Plus.git`, or click **Code → Download ZIP** above and unzip it.
3. **Open a terminal in the `PyGILE-Plus` folder** and start the image with that folder inside it. The first time, Docker downloads the image, which takes a while.

   macOS and Linux:

   ``` bash
   docker run -it --name pygile-plus -p 8888:8888 \
     -v "$(pwd)":/workspace/PyGILE-Plus \
     dockagile/pygile-plus
   ```

   Windows (PowerShell):

   ``` powershell
   docker run -it --name pygile-plus -p 8888:8888 -v "${PWD}:/workspace/PyGILE-Plus" dockagile/pygile-plus
   ```

4. **Open http://localhost:8888** in your browser, then `PyGILE-Plus` → `PyGILE_course` → `A_Python` → `A01_Python_as_your_calculator.ipynb`, and run the first cell.
5. **Next time**, start the same container again with `docker start -ai pygile-plus` and open http://localhost:8888. Your notebooks are saved in your `PyGILE-Plus` folder, and the same container keeps your tutor setup. (If Docker says the name `pygile-plus` is already in use, that container exists: start it with this command, or remove it with `docker rm pygile-plus` and run step 3 again.)

## Tool locations

``` python
conda_env_path = "/opt/conda/envs/pygile"
saga_cmd = "/opt/saga/bin/saga_cmd"
grass_command = "grass"
otb_bin = "/opt/otb/bin"
whitebox_tools = "/opt/conda/envs/pygile/bin/whitebox_tools"
build_manifest = "/opt/manifest/build_manifest.txt"
```
## HPC and Apptainer

``` bash
apptainer pull docker://dockagile/pygile-plus
apptainer run --nv pygile-plus_latest.sif
```

## Thematic modules

After the core curriculum, a thematic module applies the same tools to one field. See [`thematic_modules/`](thematic_modules/README.md).

- **[Landslide Susceptibility Mapping](thematic_modules/landslide_susceptibility/README.md)**: six notebooks from a DEM and the landslides of the 2015 Gorkha earthquake to a susceptibility map, with WhiteboxTools, SAGA and GRASS. Prerequisites: Parts A to C.

## What is included

### GIS platforms

-   SAGA GIS 9.3.2
-   GRASS GIS 8.4.2
-   WhiteboxTools 2.4.0
-   Orfeo ToolBox 9.1.1

### Python stack

-   Core geospatial libraries: GDAL 3.12.2, PROJ 9.7.1, GEOS 3.14.1,
    Shapely, Fiona, Rasterio, GeoPandas
-   Scientific computing: NumPy, SciPy, Pandas, Xarray
-   Terrain and hydrology: RichDEM, pysheds, Landlab, TopoToolbox,
    xarray-spatial
-   Machine learning: PyTorch, TensorFlow, scikit-learn, scikit-image
-   GPU computing: CuPy, CUDA-enabled PyTorch and TensorFlow
-   Visualization: Matplotlib, Plotly, Folium, Holoviews, Seaborn
-   Image processing: OpenCV, scikit-image
-   Web mapping: Leafmap, Geemap, ipyleaflet, localtileserver
-   Cloud and remote sensing tools: Earth Engine API, STAC tools,
    odc-stac, Planetary Computer
-   Point clouds: laspy, PDAL
-   Documentation tools: Sphinx, Jupyter Book
-   Jupyter Lab

### Core characteristics

-   Headless operation
-   Preconfigured environment
-   Version-pinned and reproducible: every package is fixed to an exact
    version, and a build manifest is written into the image
-   CLI and Python access to supported tools
-   Docker and Apptainer workflows
-   GPU-capable machine learning stack, subject to host driver
    compatibility

## Getting started

### Pull from Docker Hub

``` bash
docker pull dockagile/pygile-plus
```

### Build from source

``` bash
git clone https://github.com/Geoinformatics-Lab/PyGILE-Plus.git
cd PyGILE-Plus/docker
docker build -t pygile-plus .
```

The Dockerfile is self-contained; no additional files are required.

## Run

### CPU

``` bash
docker run -it --name pygile-plus \
  -p 8888:8888 \
  -v $(pwd)/data:/workspace/data \
  dockagile/pygile-plus
```

### GPU

``` bash
docker run -it --name pygile-plus \
  --gpus all \
  -p 8888:8888 \
  -v $(pwd)/data:/workspace/data \
  dockagile/pygile-plus
```

GPU use requires: - NVIDIA GPU - compatible NVIDIA driver - NVIDIA
Container Toolkit on the host

Jupyter Lab starts automatically at `http://localhost:8888`.

Only `/workspace/data` is mounted in the examples above. Files written
elsewhere in the container are lost when it is removed. Mount the whole
`/workspace` directory to persist notebooks and outputs as well.

For more detailed Docker usage, see `docker/README.md`.


## Usage inside container

``` bash
conda activate pygile
```

### Basic checks

```bash
python -c "import grass.script as g; print('GRASS OK')"
grass --version
saga_cmd --version
whitebox_tools --version
otbcli_BandMath -help
```

## GPU verification

``` bash
python -c "import torch; print(torch.cuda.is_available())"
python -c "import tensorflow as tf; print(tf.config.list_physical_devices('GPU'))"
python -c "import cupy; print(cupy.cuda.runtime.getDeviceCount())"
```

If GPU is not detected, verify host driver compatibility.
