# Water Resources: Floods and Lakes

A thematic module of PyGILE-Plus: six notebooks that map floods in the Terai with Sentinel-1 radar, check the map and count what was flooded, and follow the water quality, open water area and floating plants of Phewa Lake, Pokhara, from Sentinel-2.

**Prerequisites:** the [PyGILE core curriculum](../../PyGILE_course/README.md), Parts A to D (especially C on rasters and D on satellite images). Like the other thematic modules, these notebooks are a workflow, not step-by-step lessons, so they have no practice questions or automatic marks; each ends with things to try.

| Notebook | What it does |
| --- | --- |
| [1 · Radar images of a flood](01_Radar_images_of_a_flood.ipynb) | What a radar image shows, decibels, speckle and the Lee filter, water and land in VV and VH, before and after the Koshi flood of 2024 |
| [2 · Mapping the flood water](02_Mapping_the_flood_water.ipynb) | Otsu's threshold on tiles with water and land, change detection, permanent water (JRC), height above drainage (WhiteboxTools): a flood map |
| [3 · Checking the map and its impact](03_Checking_the_map_and_its_impact.ipynb) | Agreement with a Sentinel-2 image, how the area depends on the settings, flooded land by land cover and by district, polygons for a GIS |
| [4 · Timing matters: Rapti 2017](04_Timing_matters_Rapti_2017.ipynb) | The same steps on the West Rapti flood of August 2017, with an image four days after the peak; how often Sentinel-1 can look |
| [5 · Phewa Lake water quality](05_Phewa_Lake_water_quality.ipynb) | 57 clear days, 2019 to 2024; a haze test; red reflectance, NDTI and NDCI through the seasons; where the sediment is |
| [6 · Phewa Lake area and floating plants](06_Phewa_Lake_area_and_floating_plants.ipynb) | Four decades of water from JRC, open water and floating plants from Sentinel-2 |

**Results in brief** (as stored in the notebooks):

| | |
| --- | --- |
| Koshi, 1 October 2024 | about 40 km² of new water (30 to 45 km² over reasonable settings), almost all inside the Koshi embankments and along tributaries; half of it in the braided river bed, about 10 km² on cropland; Sunsari 16 km², Saptari 12 km², the strip of Bihar in the box 11 km² |
| Radar against optical | about 55% of the water agrees with a Sentinel-2 image a week later; the rest is receding water and fast, rough channels |
| West Rapti, 18 August 2017 | about 8 km² of new water left four days after the peak: the image came too late |
| Phewa Lake | turbidity highest in August and September, clear in winter; 13 of 57 days rejected for haze, mostly in spring; spring open water steady at 3.6 to 3.8 km²; floating plants up from about 0.1 km² (2019 to 2021) to 0.25 km² (2022 to 2024) |

The water quality indices are relative: without measurements in the lake on the same days they show more or less sediment and algae, not concentrations. Notebook 5 explains what field data would add.

**Running time.** Under 15 seconds per notebook. Run notebooks 1 to 4 in order (notebook 2 saves `outputs/flood_koshi.tif` for notebook 3); 5 and 6 stand alone. `outputs/` is not stored in the repository.

**Data** (in `data/`, made with `data/get_water_data.py` from Microsoft Planetary Computer, which needs no account; the script explains every step and can be rerun for another place or date):

- **Sentinel-1 GRD**, orbit 12 ascending, 19 September and 1 October 2024 (Koshi), and orbit 56 ascending, 6 and 18 August 2017 (West Rapti): VV and VH, calibrated to σ⁰ with each scene's calibration table (no thermal noise removal), placed on a 20 m grid in UTM 45N with the scenes' ground control points, stored as dB × 100. Contains modified Copernicus Sentinel data 2017–2024, processed by ESA.
- **Sentinel-2 L2A**: 8 October 2024 over Koshi (45% of the box cloudy), and the clearest day of each month over Phewa Lake, 2019 to 2024, at 20 m, with clouds and shadows masked and the +1000 offset of processing baseline 04.00 removed; five months of late 2024 could not be read from the archive. Contains modified Copernicus Sentinel data, processed by ESA.
- **Copernicus DEM GLO-30**. © DLR e.V. 2010–2014 and © Airbus Defence and Space GmbH 2014–2018, provided under COPERNICUS by the European Union and ESA; all rights reserved.
- **JRC Global Surface Water**, occurrence 1984–2021: Pekel, J.-F., Cottam, A., Gorelick, N. and Belward, A.S. (2016), High-resolution mapping of global surface water and its long-term changes, *Nature* 540, 418–422. © EC JRC / Google.
- **ESA WorldCover 2021** v200: Zanaga, D. et al. (2022), ESA WorldCover 10 m 2021 v200, https://doi.org/10.5281/zenodo.7254221, CC BY 4.0.
- District boundaries: `PyGILE_course/data/nepal_districts.geojson` (geoJSON-Nepal, MIT licence, from the Survey Department of Nepal via OCHA).

**Shared code:** `water_tools.py` holds the steps used by several notebooks (reading, the Lee filter, the water threshold, height above drainage, the whole flood workflow), so that all notebooks use exactly the same ones.
