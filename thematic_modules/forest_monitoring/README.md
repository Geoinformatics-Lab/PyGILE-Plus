# Forest Monitoring: Change, Fire and Machine Learning

A thematic module of PyGILE-Plus: six notebooks on the forests around Hetauda, Makwanpur, and the fire seasons of Nepal. They map forest with a random forest classifier and test it honestly, measure 35 years of forest change with Landsat, map the burn scars of the 2024 fire season with Sentinel-2, and follow 20 years of greenness with MODIS.

**Prerequisites:** the [PyGILE core curriculum](../../PyGILE_course/README.md), Parts A to D (rasters, satellite images, a first classifier in D4). Like the other thematic modules, these notebooks are a workflow, not step-by-step lessons, so they have no practice questions or automatic marks; each ends with things to try.

| Notebook | What it does |
| --- | --- |
| [1 · Forests from space](01_Forests_from_space.ipynb) | The box in Sentinel-2, NDVI, terrain zones, two land cover maps (ESA WorldCover and Esri) and where they disagree |
| [2 · Mapping forest with machine learning](02_Mapping_forest_with_machine_learning.ipynb) | A random forest classifier with labels where both maps agree, tested on random cells and on unseen 2 km blocks, what it learned, a forest map |
| [3 · Thirty-five years of forest change](03_Thirty_five_years_of_forest_change.ipynb) | Landsat 1988/89 and 2023/24 in the same season, why a fixed NDVI threshold misleads, gain and loss by terrain zone, what annual land cover maps can and cannot tell |
| [4 · Fire seasons of Nepal](04_Fire_seasons_of_Nepal.ipynb) | MODIS burned area 2001–2024: the worst years, the months, a map of how often each place burned, the districts |
| [5 · Burn scars with Sentinel-2](05_Burn_scars_with_Sentinel_2.ipynb) | The fires of March 2024 near Hetauda: NBR and dNBR on the same weeks of two years, severity classes, comparison with MODIS, burn scars as polygons |
| [6 · Twenty years of greenness](06_Twenty_years_of_greenness.ipynb) | MODIS NDVI 2003–2023: the seasons of forest and fields, a Theil–Sen and Mann–Kendall trend map, NDVI after bad fire years |

**Results in brief** (as stored in the notebooks):

| | |
| --- | --- |
| Land cover maps | WorldCover and Esri agree on forest for 86% of the box; WorldCover finds 76% forest, Esri 66% |
| Random forest | 88% accuracy on unseen 2 km blocks (89% on random cells, 81% without elevation and slope); our map: 67% forest |
| 35 years | forest-like cover 60% in 1988/89, 65% in 2023/24 (each image's own Otsu threshold); a fixed NDVI threshold would claim 49% to 78%; gains largest between 500 and 1,000 m |
| Esri annual maps | trees in Nepal 45% (2017) and 42% (2023): within the maps' error, not a measured loss |
| Fires in Nepal | on average about 1,700 km² burned a year (MODIS); worst 2016 (5,100 km²) and 2024 (4,600 km²); 86% in March and April; most in Bardiya, Banke, Dang and Parsa |
| 2024 near Hetauda | dNBR 0.13 inside the MODIS burned cells, 0.02 outside; mostly low severity; 476 scars of at least 1 ha (5 km²) |
| Greenness | the box's NDVI rose 0.023 per decade, 2003–2023 (Kendall p < 0.001); 61% of cells have a significant trend, 96% of them greening |

**Running time.** Under 1 minute per notebook (notebook 2, the classifier, takes about 50 seconds on 2 CPU threads). Notebooks 2 and 5 save `outputs/forest_map_2021.tif` and `outputs/burn_scars_2024.gpkg`; `outputs/` is not stored in the repository.

**Data** (in `data/`, made with `data/get_forest_data.py` from Microsoft Planetary Computer, which needs no account; the script explains every step and can be rerun for another place):

- **Sentinel-2 L2A**, 20 m, cloud-free medians: 8 clear days of November and December 2021 (9 bands); 4 days from 26 March to 20 April 2023 and 4 days from 30 March to 19 April 2024 (B04, B08, B11, B12), the weeks right after the month in which MODIS mapped the most burned area in the box; the +1000 offset of processing baseline 04.00 removed. Contains modified Copernicus Sentinel data 2021–2024, processed by ESA.
- **Landsat Collection 2 Level-2**, 30 m: Landsat 5 TM, 4 days from 15 December 1988 to 17 February 1989; Landsat 8 and 9, 6 days from 16 December 2023 to 26 February 2024 (red, NIR, SWIR1). Landsat courtesy of the U.S. Geological Survey.
- **MODIS**: MOD13Q1 v061 NDVI, 16-day, 250 m, 2001 to February 2024, with the pixel reliability flag; MCD64A1 v061 burned area, monthly, 500 m, 2001–2024, for the box and for Nepal. NASA LP DAAC; MODIS data have no restrictions on use.
- **ESA WorldCover 2021** v200: Zanaga, D. et al. (2022), https://doi.org/10.5281/zenodo.7254221, CC BY 4.0.
- **Esri / Impact Observatory 10 m Annual Land Use Land Cover** v02, 2017–2023, for the box at 20 m and for Nepal (2017, 2023) at 250 m: Karra, K. et al. (2021), Global land use / land cover with Sentinel-2 and deep learning, IGARSS 2021; CC BY 4.0.
- **Copernicus DEM GLO-30**. © DLR e.V. 2010–2014 and © Airbus Defence and Space GmbH 2014–2018, provided under COPERNICUS by the European Union and ESA; all rights reserved.
- District boundaries: `PyGILE_course/data/nepal_districts.geojson` (geoJSON-Nepal, MIT licence, from the Survey Department of Nepal via OCHA).

Methods cited in the notebooks: Key, C.H. and Benson, N.C. (2006), Landscape Assessment (LA): sampling and analysis methods, USDA Forest Service RMRS-GTR-164-CD (burn severity classes); Olofsson, P. et al. (2014), Good practices for estimating area and assessing accuracy of land change, *Remote Sensing of Environment* 148, 42–57; Roy, D.P. et al. (2016), Characterization of Landsat-7 to Landsat-8 reflective wavelength and normalized difference vegetation index continuity, *Remote Sensing of Environment* 185, 57–70.

**Shared code:** `forest_tools.py` holds the readers and helpers used by several notebooks (reflectance, indices, map extents, land cover colours, severity classes, district grids, the MODIS loaders).
