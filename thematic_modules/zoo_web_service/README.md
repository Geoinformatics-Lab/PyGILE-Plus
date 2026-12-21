# A Geoprocessing Web Service with ZOO-Project

A thematic module of PyGILE-Plus: five notebooks that turn a geoprocessing step into a standard **OGC API – Processes** web service with [ZOO-Project](https://zoo-project.github.io/docs/), run it in its own Docker container next to PyGILE-Plus, and call it from Python.

The service converts a DEM into a **Cloud Optimized GeoTIFF** (COG); a second service computes slope, and the two are chained.

**Prerequisites:** the [PyGILE core curriculum](../../PyGILE_course/README.md), Parts A to C, and Docker Desktop with the PyGILE-Plus container running ([Get_Started](../../Get_Started.md)). Like the other thematic modules, these notebooks are a research workflow, not step-by-step lessons, so they have no practice questions or automatic marks.

| Notebook | What it does |
| --- | --- |
| [1 · What a processing service is](01_What_a_processing_service_is.ipynb) | Processes, inputs, outputs and jobs; WPS and OGC API – Processes; synchronous and asynchronous; how the two containers share a folder |
| [2 · Running ZOO next to PyGILE-Plus](02_Running_ZOO_next_to_PyGILE_Plus.ipynb) | One `docker run`, the shared folder, the first requests from Python, and what is inside the ZOO image |
| [3 · Writing the DEM-to-COG service](03_Writing_the_DEM_to_COG_service.ipynb) | A `.zcfg` description and a Python function; installing a service by copying two files |
| [4 · Calling the service](04_Calling_the_service.ipynb) | A request, the result checked with `rio cogeo validate`, overviews, ZOO's error messages |
| [5 · A second service and good practice](05_A_second_service_and_good_practice.ipynb) | A slope service, a chain of three requests, input checks, logs, and what a shared server needs |

**Setup** (after `docker pull zooproject/zoo-project:latest`), in Windows PowerShell from the `PyGILE-Plus` folder:

```
docker run -d --name zoo-pygile -p 8090:80 -v "${PWD}\thematic_modules\zoo_web_service\shared\services:/usr/lib/cgi-bin/PyGILE" -v "${PWD}\thematic_modules\zoo_web_service\shared\data:/data" zooproject/zoo-project:latest
docker exec zoo-pygile chmod 777 /data
```

On macOS and Linux, use `$(pwd)/thematic_modules/zoo_web_service/shared/...` in place of `${PWD}\...`. The `shared/` folder is created by notebook 2 and is not stored in the repository. Notebook 2 explains each part, and what to change on Linux or a shared server.

**Tested** on 16 December 2026 with `zooproject/zoo-project:latest` (digest `sha256:a7278f5eb57ad2414a7414061c1af803eb8282c1fa888cb568fa7e5a57b5bc44`), on Docker Desktop for Windows. That image contains GDAL 3.0.4 and Python 3.6.9, so the services avoid newer Python features and build the COG without GDAL's COG driver (added in GDAL 3.1). In that image the full process list (`GET /processes`) is not valid JSON, because of a built-in demo process; asynchronous jobs need RabbitMQ and PostgreSQL, which this single-container setup does not start. Both points are explained in notebooks 2 and 4.

**Files:**

- `services/pygile_services.py`, `services/DemToCog.zcfg`, `services/Slope.zcfg`: the two services, copied into the shared folder by notebooks 3 and 5,
- `zoo_client.py`: the server address, the shared-folder paths, and small functions to describe and run processes.

**Data:** the course DEM, `PyGILE_course/data/dem_kathmandu_melamchi.tif` (Copernicus DEM GLO-30 © DLR e.V. 2010–2014 and © Airbus Defence and Space GmbH 2014–2018, provided under COPERNICUS by the European Union and ESA; all rights reserved).

ZOO-Project is open-source software of the Open Source Geospatial Foundation (MIT/X11 licence).
