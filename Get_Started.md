# Get started with PyGILE-Plus

[Back to the main README](README.md)

## Start the course

1. **Install Docker Desktop** from [docker.com](https://docs.docker.com/get-started/get-docker/) and start it. On Windows, accept WSL 2 when it asks. Keep about 30 GB free: the image is large because it also holds the research tools.
2. **Get this repository**: `git clone https://github.com/Geoinformatics-Lab/PyGILE-Plus.git`, or click **Code → Download ZIP** above and unzip it.
3. **Open a terminal in the `PyGILE-Plus` folder** and start the image with that folder inside it. The first time, Docker downloads the image, which takes a while.

   #### macOS and Linux:

   ``` bash
   docker run -it --name pygile-plus -p 8888:8888 \
     -v "$(pwd)":/workspace/PyGILE-Plus \
     dockagile/pygile-plus
   ```

   #### Windows (PowerShell):

   ``` powershell
   docker run -it --name pygile-plus -p 8888:8888 -v "${PWD}:/workspace/PyGILE-Plus" dockagile/pygile-plus
   ```
   #### Multi-core CPU Execution (Optional)
PyGILE-Plus can take advantage of multiple CPU cores for NumPy, SciPy, scikit-learn, GDAL, WhiteboxTools, and other libraries that support OpenMP and BLAS threading.<br> 
   To use all available CPU cores on your system:

    ``` bash
    docker run -it OMP_NUM_THREADS=$(nproc) \ OPENBLAS_NUM_THREADS=$(nproc) MKL_NUM_THREADS=$ \ (nproc) -p 8888:8888 -v "$(pwd)":/workspace/ \ PyGILE-Plus dockagile/pygile-plus
    ```
The command nproc returns the number of processing cores available to the container.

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
### HPC and Apptainer Multi-core CPU (Optional)
#### For Slurm-managed HPC systems:

``` bash
export OMP_NUM_THREADS=$SLURM_CPUS_PER_TASK
export OPENBLAS_NUM_THREADS=$SLURM_CPUS_PER_TASK
export MKL_NUM_THREADS=$SLURM_CPUS_PER_TASK

apptainer run pygile-plus_latest.sif
``` 
This automatically matches the thread count to the CPU allocation requested from the scheduler.

## Thematic modules

After the core curriculum, a thematic module applies the same tools to one field. See [`thematic_modules/`](thematic_modules/README.md).

- **[Landslide Susceptibility Mapping](thematic_modules/landslide_susceptibility/README.md)**: six notebooks from a DEM and the landslides of the 2015 Gorkha earthquake to a susceptibility map, with WhiteboxTools, SAGA and GRASS. Prerequisites: Parts A to C.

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
