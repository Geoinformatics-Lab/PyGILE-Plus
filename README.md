<table>
  <tr>
    <td width="270">
      <img src="https://raw.githubusercontent.com/Geoinformatics-Lab/PyGILE-Plus/main/image/pygile_plus.png" width="250">
    </td>
    <td>
      <h3>Python GeoInformatics Lab Environment-Plus</h3>
      <p>
        A step-by-step course in Python and GIS for absolute beginners, and a headless Docker environment combining SAGA GIS, GRASS GIS, WhiteboxTools, and OTB with a comprehensive Python geospatial stack for spatial analysis, remote sensing, and machine learning — with GPU acceleration support.
      </p>
    </td>
  </tr>
</table>

https://github.com/user-attachments/assets/e7759b71-6145-4d54-b300-119e70dd026d

## [Watch full installation tutorial video](https://www.youtube.com/watch?v=hnf8vN7IZdc)

## Core characteristics

-   Headless operation
-   Preconfigured environment
-   Version-pinned and reproducible: every package is fixed to an exact
    version, and a build manifest is written into the image
-   CLI and Python access to supported tools
-   Docker and Apptainer workflows
-   GPU-capable machine learning stack, subject to host driver
    compatibility


## System requirements

-   Docker
-   Recommended memory: 8 GB minimum, more for large workloads
-   Recommended storage: about 31 GB for the image (an 8.5 GB download), plus space for your data
-   Network access for initial pull or build
-   For GPU use: NVIDIA GPU and compatible host setup
-   For HPC: Apptainer or Singularity with `--nv` support when GPU
    passthrough is needed

## How PyGILE-Plus is organized

PyGILE-Plus consists of three parts that build on each other:

| | Contents | Location |
| --- | --- | --- |
| **1. Computing environment** | One Docker image with a comprehensive Python geospatial stack. | [`docker`](docker/README.md) |
| **2. What is included** | <b> A) GIS/RS platforms</b> <ul> <li>SAGA GIS 9.3.2 <li>GRASS GIS 8.4.2, with the parallel addons r.flowaccumulation and r.hydrobasin <li> WhiteboxTools 2.4.0 <li> Orfeo ToolBox 9.1.1</ul>  <b>B) Python Geospatial Stack </b><ul><li>Core geospatial libraries: GDAL 3.12.2, PROJ 9.7.1, GEOS 3.14.1, Shapely, Fiona, Rasterio, GeoPandas <li>Scientific computing: NumPy, SciPy, Pandas, Xarray <li>Terrain and hydrology: RichDEM, pysheds, Landlab, TopoToolbox, xarray-spatial <li>Machine learning: PyTorch, TensorFlow, scikit-learn, scikit-image <li>GPU computing: CuPy, CUDA-enabled PyTorch and TensorFlow <li>Visualization: Matplotlib, Plotly, Folium, Holoviews, Seaborn <li>Image processing: OpenCV, scikit-image <li>Web mapping: Leafmap, Geemap, ipyleaflet, localtileserver <li>Cloud and remote sensing tools: Earth Engine API, STAC tools, odc-stac, Planetary Computer <li>Point clouds: laspy, PDAL <li>Documentation tools: Sphinx, Jupyter Book <li>Jupyter Lab </ul>  |  |
| **3. Core curriculum** | The PyGILE course: Python and GIS from zero, in 45 lessons | [`PyGILE_course`](PyGILE_course/README.md) |
| **4. Thematic modules** | Geospatial analysis applied to one field, built on the core curriculum | [`thematic_modules`](thematic_modules/README.md) |

All three run in the same Docker image, so the environment a learner sets up for the first lesson serves every thematic module. **New in version 2.0:** the core curriculum, and the first thematic module, Landslide Susceptibility Mapping. Since then: Part E of the course (deep learning with satellite imagery) and seven more thematic modules: Landslide Detection with Deep Learning, A Geoprocessing Web Service with ZOO-Project, Water Resources: Floods and Lakes, Forest Monitoring: Change, Fire and Machine Learning, Urban Growth and Heat: the Kathmandu Valley, Health Access: Travel Time to Care in Karnali, and GeoAI: Foundation Models for Earth Observation.

## Core curriculum: the PyGILE course

A step-by-step course for absolute beginners, in [`PyGILE_course`](PyGILE_course/README.md). Every step has theory, a worked example on real data from Nepal, and practice questions with worked solutions; the lessons are linked in order like a book.

- **Part A · Python (12 lessons)**: from Python as a calculator to tables, plots and good habits
- **Part B · Vector GIS (12 lessons)**: the map of Nepal, from coordinates to interactive web maps
- **Part C · Rasters (9 lessons)**: the terrain of the Kathmandu Valley and Melamchi, from a DEM to interpolation and spatial statistics
- **Part D · Satellite imagery (6 lessons)**: the 2021 Melamchi flood in Sentinel-2 images, from bands to data cubes
- **Part E · Deep learning (6 lessons)**: neural networks in PyTorch on the same images, from a single neuron to a U-Net that maps land cover and the flood, on an ordinary CPU

Together: 45 lessons and 1,196 practice questions. The data are real: rainfall from Nepal's Department of Hydrology and Meteorology, landslides from NASA and the USGS, boundaries from the Survey Department, Sentinel-2 and the Copernicus DEM.

- Every answer is **marked automatically** as you run it, offline and with no account, and an optional **AI tutor** gives a personal hint and answers follow-up questions. See [the tutor guide](PyGILE_course/AI_TUTOR.md).
- The last lesson of each of Parts A to D ends with a project on **your own data**, and [a guide](PyGILE_course/YOUR_OWN_DATA.md) shows how to run those parts on your own data.

### Read more details and get started

See [Get started](Get_Started.md) for how to install Docker, start the image, open the first lesson, and run PyGILE-Plus on CPU or GPU.

## Applications

-   Remote sensing analysis and classification
-   Raster and vector processing
-   Terrain and hydrological analysis across multiple engines
-   Spatial statistics and geostatistics
-   Machine learning on geospatial data
-   Educational and research workflows
-   Web mapping and interactive visualization
-   Cloud-based geospatial analysis
-   HPC workflows through Apptainer

## Reproducibility

Every package is pinned to an exact version, and source tarballs are
checksum-verified during the build. A manifest recording engine
versions, compiler, checksums, library linkage, and the full resolved
package list is written into the image:

``` bash
docker run --rm dockagile/pygile-plus \
  cat /opt/manifest/build_manifest.txt
```

Also in `/opt/manifest/`: `conda_explicit.txt` (exact conda package URLs
and build hashes) and `pip_freeze.txt`.

The environment can be verified at any time:

``` bash
docker run --rm dockagile/pygile-plus pygile-verify
```

Deterministic numerics are enabled by default (`OMP_NUM_THREADS=1` and
equivalents) so floating-point results are reproducible across runs.
Override at run time if throughput matters more than bit-identical
output (see [Multi-core CPU Execution](Get_Started.md#multi-core-cpu-execution-optional)).

For citation, record the image digest:

``` bash
docker inspect --format='{{index .RepoDigests 0}}' \
  dockagile/pygile-plus
```

## Known limitations

| Limitation | What to do | Technical details |
| --- | --- | --- |
| OTB can't be used as a Python library in this environment. | Use the OTB command-line tools instead. They work fully, and you can also run them from Python. | The OTB Python bindings (`otbApplication`) target Python 3.8, and this environment uses Python 3.11. Example: `subprocess.run(["otbcli_BandMath", "-il", "in.tif", "-out", "out.tif", "-exp", "im1b1*2"], check=True)` |
| SAGA always reports an error code when it finishes, even when it worked. | Ignore the error code, and check that the output file was created. | `saga_cmd` exits with code 134 on teardown, which Python's `subprocess` reports as -6. Run it with `check=False`, then confirm that the output file exists and is not empty. |
| SAGA uses an older GDAL than the Python tools. | Nothing to do. Results are identical. | SAGA links the system GDAL 3.0.4, and the Python stack uses GDAL 3.12.2. Raster read and write are bit-identical between the two. |
| PyTorch is installed twice. | Nothing to do. The GPU version is the one used. | PyTorch is present as both a conda build and a CUDA wheel. The wheel takes precedence in `site-packages`. |
| The image is large (see [System requirements](#system-requirements)). | If you don't need SAGA, GRASS, OTB, WhiteboxTools or the GPU libraries, use the lighter [PyGILE](https://github.com/Geoinformatics-Lab/PyGILE) image instead. | Base image: `docker pull dockagile/pygile` (linux/amd64). |
| There is no desktop GIS such as QGIS inside the container. | View results in JupyterLab with leafmap, or open the files in QGIS on your computer. | The image is headless. Files saved in the mounted `PyGILE-Plus` folder (step 3 of [Get started](Get_Started.md)) appear in the same folder on your computer. |
| Rasters added with leafmap don't appear on the map. | Add one setting line at the top of the notebook, before importing leafmap. | localtileserver serves tiles on a separate port inside the container. Route them through jupyter-server-proxy with `os.environ["LOCALTILESERVER_CLIENT_PREFIX"] = "proxy/{port}"`, set before `import leafmap`. |

## Support & Community

- **Issues**: Report bugs and suggest features via GitHub Issues: [PyGILE-Issues](https://github.com/Geoinformatics-Lab/PyGILE-Plus/issues)
- **Discussions**: Join community conversations on PyGILE mailing list: [PyGILE-Discuss](https://lists.geoinfo-lab.org/postorius/lists/pygile.geoinfo-lab.org/)

## License information

PyGILE-Plus, including the PyGILE course, is released under the GNU GPL-2.0 (see [License](LICENSE)).
The course's concept diagrams come from the pyGIS project and keep its GPL-3.0 licence, and the course data keep the terms of their sources: see [`PyGILE_course/images/README.md`](PyGILE_course/images/README.md) and [`PyGILE_course/data/README.md`](PyGILE_course/data/README.md).

All included software remains under its respective upstream license.
Refer to the original project documentation for specific license terms.

## Reference and citation

If you use PyGILE-Plus or the PyGILE course, please cite:

Awasthi, B., Ninsawat, S., Raghavan, V., & Nemoto, T. (2026). PyGILE-Plus: Python GeoInformatics Lab Environment-Plus. Zenodo. https://doi.org/10.5281/zenodo.18512473

[![DOI](https://img.shields.io/badge/DOI-10.5281%2Fzenodo.18512473-blue)](https://doi.org/10.5281/zenodo.18512473)

### Version history

| Version | Released | DOI |
| --- | --- | --- |
| 2.0.0 | November 2026 | [10.5281/zenodo.24433621](https://doi.org/10.5281/zenodo.24433621) |
| 1.1.1 | May 2026 | [10.5281/zenodo.20084413](https://doi.org/10.5281/zenodo.20084413) |
| 1.1.0 | February 2026 | [10.5281/zenodo.18512474](https://doi.org/10.5281/zenodo.18512474) |
| 1.0.0 | July 2025 | [10.5281/zenodo.16146572](https://doi.org/10.5281/zenodo.16146572) |
