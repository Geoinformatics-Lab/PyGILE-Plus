# Thematic modules

A thematic module applies geospatial analysis to one field, from data to a finished result. Each module builds on the [PyGILE core curriculum](../PyGILE_course/README.md) (Python, vector data, rasters and satellite imagery) and runs in the same [computing environment](../docker/README.md) as the rest of PyGILE-Plus.

| Thematic module | Outcome | Prerequisites |
| --- | --- | --- |
| [Landslide Susceptibility Mapping](landslide_susceptibility/README.md) | A landslide susceptibility map of a real area, from a DEM and a landslide inventory | Core curriculum, Parts A to C |
| [Landslide Detection with Deep Learning](landslide_detection/README.md) | Landslide scars mapped with a U-Net from a Sentinel-2 image after the 2015 Gorkha earthquake, checked against an inventory and applied to a new district | Core curriculum, Parts A to E |
| [Water Resources: Floods and Lakes](water_resources/README.md) | A flood map of the Koshi in 2024 from Sentinel-1 radar, checked and counted by land cover and district; the water quality, area and floating plants of Phewa Lake, 2019 to 2024, from Sentinel-2 | Core curriculum, Parts A to D |
| [Forest Monitoring: Change, Fire and Machine Learning](forest_monitoring/README.md) | A forest map of the Hetauda area with a random forest classifier tested on spatial blocks; 35 years of forest change from Landsat; the fire seasons of Nepal 2001–2024 and the burn scars of 2024; 20 years of MODIS greenness | Core curriculum, Parts A to D |
| [Urban Growth and Heat: the Kathmandu Valley](urban_heat/README.md) | Built-up maps of the Kathmandu Valley for 1990, 2001, 2010 and 2023 from Landsat with a random forest and relative normalisation; the surface urban heat island from 21 Landsat thermal images, and what makes a surface hot | Core curriculum, Parts A to D |
| [Health Access: Travel Time to Care in Karnali](health_access/README.md) | Travel time on foot and by vehicle from every 100 m of Karnali Province to the nearest health facility and district hospital, from WorldPop, OpenStreetMap and a terrain-based travel cost surface; a check of the map's completeness and a model for siting new health posts | Core curriculum, Parts A to D |
| [GeoAI: Foundation Models for Earth Observation](geoai_foundation_models/README.md) | Two open foundation models (SSL4EO-S12 ResNet18 and NASA/IBM Prithvi-EO-2.0) on Nepal: embeddings, similarity search and change detection, and a fair test against simple baselines and U-Nets for land cover from few labels and for the landslides of the 2015 earthquake | Core curriculum, Parts A to E; ideally the landslide detection module |
| [A Geoprocessing Web Service with ZOO-Project](zoo_web_service/README.md) | A DEM-to-COG and a slope service, published with OGC API – Processes from a ZOO-Project container and called from Python | Core curriculum, Parts A to C; Docker |

Further thematic modules can be added here. Each module has its own folder and a README that states its outcome and prerequisites, uses real data with full citations, and runs in the PyGILE-Plus Docker image. If a module needs a package that the image lacks, add it to `docker/Dockerfile` with a pinned version.
