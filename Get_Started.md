# Get Started with PyGILE-Plus

[Back to the main README](README.md)

## Start the Course

1. **Install Docker Desktop** from [docker.com](https://docs.docker.com/get-started/get-docker/)

   Start Docker Desktop after installation. On Windows, accept WSL 2 when prompted. Keep enough free disk space for the image and your data (see [System requirements](README.md#system-requirements)). The image includes a complete geospatial and research computing environment.

2. **Get this repository**

   Clone the repository:

   ```bash
   git clone https://github.com/Geoinformatics-Lab/PyGILE-Plus.git
   ```

   Alternatively, use **Code → Download ZIP** on GitHub and extract the archive.

3. **Open a terminal in the `PyGILE-Plus` folder** and start the container. The first launch downloads the Docker image and may take some time depending on your internet connection.

   #### macOS and Linux

   ```bash
   docker run -it --name pygile-plus \
     -p 8888:8888 \
     -v "$(pwd)":/workspace/PyGILE-Plus \
     dockagile/pygile-plus
   ```

   #### Windows (PowerShell)

   ```powershell
   docker run -it --name pygile-plus `
     -p 8888:8888 `
     -v "${PWD}:/workspace/PyGILE-Plus" `
     dockagile/pygile-plus
   ```

   #### Multi-core CPU Execution (Optional)

   PyGILE-Plus can take advantage of multiple CPU cores for NumPy, SciPy, scikit-learn, GDAL, WhiteboxTools, and other libraries that support OpenMP and BLAS threading.

   To use all available CPU cores on your system (macOS and Linux):

   ```bash
   docker run -it --name pygile-plus \
     -e OMP_NUM_THREADS=$(nproc) \
     -e OPENBLAS_NUM_THREADS=$(nproc) \
     -e MKL_NUM_THREADS=$(nproc) \
     -e NUMEXPR_NUM_THREADS=$(nproc) \
     -e GDAL_NUM_THREADS=$(nproc) \
     -p 8888:8888 \
     -v "$(pwd)":/workspace/PyGILE-Plus \
     dockagile/pygile-plus
   ```

   The `nproc` command automatically detects the number of CPU cores available on the host system. If `nproc` is not found on macOS, replace `$(nproc)` with `$(sysctl -n hw.ncpu)`.

   To check the detected value, run this on your computer, not inside the container:

   ```bash
   nproc
   ```

   On Windows (PowerShell):

   ```powershell
   $n = $env:NUMBER_OF_PROCESSORS
   docker run -it --name pygile-plus `
     -e OMP_NUM_THREADS=$n `
     -e OPENBLAS_NUM_THREADS=$n `
     -e MKL_NUM_THREADS=$n `
     -e NUMEXPR_NUM_THREADS=$n `
     -e GDAL_NUM_THREADS=$n `
     -p 8888:8888 `
     -v "${PWD}:/workspace/PyGILE-Plus" `
     dockagile/pygile-plus
   ```

   You may also specify a fixed number of CPU threads manually:

   ```bash
   -e OMP_NUM_THREADS=8
   -e OPENBLAS_NUM_THREADS=8
   -e MKL_NUM_THREADS=8
   -e NUMEXPR_NUM_THREADS=8
   -e GDAL_NUM_THREADS=8
   ```

   The container cannot use more cores than Docker Desktop is allowed to use. To confirm the settings, run `env | grep NUM_THREADS` in a JupyterLab terminal: each value should match the number you set.

4. **Open JupyterLab**

   Open:

   ```
   http://localhost:8888
   ```

   Then navigate to:

   ```text
   PyGILE-Plus
     └── PyGILE_course
         └── A_Python
             └── A01_Python_as_your_calculator.ipynb
   ```

   Run the first notebook cell.

5. **Future sessions**

   Restart the existing container:

   ```bash
   docker start -ai pygile-plus
   ```

   Your notebooks remain stored inside your local `PyGILE-Plus` directory.

   If Docker reports that `pygile-plus` already exists, either restart it using the command above or remove it:

   ```bash
   docker rm pygile-plus
   ```

---

## Tool Locations

```python
conda_env_path = "/opt/conda/envs/pygile"
saga_cmd = "/opt/saga/bin/saga_cmd"
grass_command = "grass"
otb_bin = "/opt/otb/bin"
whitebox_tools = "/opt/conda/envs/pygile/bin/whitebox_tools"
build_manifest = "/opt/manifest/build_manifest.txt"
```

---

## HPC and Apptainer

Pull and run the Apptainer image:

```bash
apptainer pull docker://dockagile/pygile-plus
apptainer run --nv pygile-plus_latest.sif
```

If compute nodes have no internet access, run `apptainer pull` once on a login node, then reuse the `.sif` file in every job.

### Multi-core CPU Execution on HPC Systems (Optional)

For Slurm-managed HPC clusters:

```bash
N=${SLURM_CPUS_PER_TASK:-1}
apptainer run \
  --env OMP_NUM_THREADS=$N,OPENBLAS_NUM_THREADS=$N,MKL_NUM_THREADS=$N,NUMEXPR_NUM_THREADS=$N,GDAL_NUM_THREADS=$N \
  pygile-plus_latest.sif
```

Slurm sets `SLURM_CPUS_PER_TASK` only when the job requests cores, for example with `#SBATCH --cpus-per-task=8`. Without that request, the command above uses one thread.

Pass the values with `--env`. Variables exported on the host do not replace those set in the image, so `export OMP_NUM_THREADS=...` has no effect. Add `--nv` for GPU jobs.

---

## Thematic Modules

After completing the core curriculum, thematic modules apply the same tools and workflows to domain-specific applications.

### Landslide Susceptibility Mapping

Six notebooks guide users from a DEM and the landslides triggered by the 2015 Gorkha Earthquake to a landslide susceptibility map using WhiteboxTools, SAGA GIS, and GRASS GIS.

Prerequisite: Complete Parts A–C of the core curriculum.

See:

```text
thematic_modules/landslide_susceptibility/
```

---

## Installation and Deployment Options

### Pull from Docker Hub

```bash
docker pull dockagile/pygile-plus
```

### Build from Source

```bash
git clone https://github.com/Geoinformatics-Lab/PyGILE-Plus.git
cd PyGILE-Plus/docker
docker build -t pygile-plus .
```

The Dockerfile is self-contained and requires no additional files.

### Run (CPU)

Use the commands in step 3 of [Start the Course](#start-the-course).

### Run (GPU)

```bash
docker run -it --name pygile-plus \
  --gpus all \
  -p 8888:8888 \
  -v "$(pwd)":/workspace/PyGILE-Plus \
  dockagile/pygile-plus
```

This is the step 3 command with `--gpus all` added. On Windows, add `--gpus all` to the PowerShell command in step 3, on its own line ending with a backtick.

GPU execution requires:

- NVIDIA GPU
- Compatible NVIDIA driver
- NVIDIA Container Toolkit

Only the `PyGILE-Plus` folder is mounted. Files written elsewhere inside the container are lost when the container is removed.

For environment details and container management commands, see [docker/README.md](docker/README.md).

---

## Usage Inside the Container

Activate the conda environment:

```bash
conda activate pygile
```

### Basic Checks

```bash
python -c "import grass.script as g; print('GRASS OK')"
grass --version
grass --tmp-project XY --exec r.flowaccumulation --help
saga_cmd --version
whitebox_tools --version
otbcli_BandMath -help
```

---

## GPU Verification

```bash
python -c "import torch; print(torch.cuda.is_available())"
python -c "import tensorflow as tf; print(tf.config.list_physical_devices('GPU'))"
python -c "import cupy; print(cupy.cuda.runtime.getDeviceCount())"
```

If GPU devices are not detected, verify host driver compatibility and NVIDIA Container Toolkit installation.
