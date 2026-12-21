# Health Access: Travel Time to Care in Karnali

A thematic module of PyGILE-Plus: six notebooks on how long it takes the people of Karnali Province, Nepal, to reach a health facility. They combine a population grid, health facilities and paths from OpenStreetMap, and a travel cost surface built from the terrain (Tobler's hiking function), roads and barriers, and solve the least-cost travel time from every 100 m cell to the nearest facility and to a district hospital. They then check how complete the map is, choose sites for new health posts, and test the assumptions.

**Prerequisites:** the [PyGILE core curriculum](../../PyGILE_course/README.md), Parts A to D (vector data and rasters). Like the other thematic modules, these notebooks are a workflow, not step-by-step lessons, so they have no practice questions or automatic marks; each ends with things to try.

| Notebook | What it does |
| --- | --- |
| [1 · People and terrain](01_Karnali_people_and_terrain.ipynb) | The 10 districts, the terrain, where the 1.7 million people live (WorldPop 2024, checked against the 2021 census), at what heights, and the land cover |
| [2 · Facilities on the map](02_Health_facilities_on_the_map.ipynb) | Health facilities in OpenStreetMap: messy tags, the kind of facility read from its name (Latin and Devanagari), and completeness district by district against the official list |
| [3 · Distance as the crow flies](03_Distance_as_the_crow_flies.ipynb) | Straight-line distance with a distance transform, and an elevation profile that shows why it misleads in the mountains |
| [4 · A travel cost surface](04_A_travel_cost_surface.ipynb) | Walking speed from slope with Tobler's hiking function, paths and roads burned into the grid with vehicle speeds, snow, ice and rivers as barriers |
| [5 · Travel time to care](05_Travel_time_to_care.ipynb) | Least-cost travel time (`skimage.graph.MCP_Geometric`) to the nearest facility on foot and to a district hospital on foot and with vehicles, by district |
| [6 · Gaps and what if](06_Gaps_and_what_if.ipynb) | Who is more than 2 hours away, how missing map data distorts the results, a location-allocation model for ten new health posts, and the effect of each assumption |

**Results in brief** (as stored in the notebooks):

| | |
| --- | --- |
| People | WorldPop 2024 gives 1.73 million people in the 10 districts (census 2021: 1,694,889); 44% live above 1,500 m |
| Facilities | 1,154 facilities in the OpenStreetMap extract after cleaning, 520 of the public network in Karnali; as many as the official list (2017/18) or more in half of the districts, but only 5 of 30 in Rukum West and 10 of 48 in Salyan |
| Straight line | half of the people live within 2.0 km of a facility |
| On foot | half of the people walk less than 78 minutes to the nearest facility; 44% are within 1 hour, 61% within 2 hours; about 41 minutes of walking per straight-line kilometre |
| District hospital | median 8 hours on foot; with vehicles from the nearest road, median 1.3 hours and 73% within 2 hours, but only 10% in Dolpa |
| New health posts | ten well-placed posts bring about 41,000 people within an hour's walk; but the model sends most of them to the two under-mapped districts; outside those, ten posts in Dailekh, Jumla and Jajarkot bring about 30,000 people within an hour |
| Assumptions | walking 20% slower or faster: 39% to 48% within 1 hour; vehicles at half speed (monsoon): hospital within 2 hours falls from 73% to 43% |

**Running time.** Under 2 minutes per notebook (notebook 6, which tests ten new sites twice and six sets of assumptions, takes about 100 seconds on 2 CPU threads). Notebook 5 saves `outputs/travel_hours.tif`; `outputs/` is not stored in the repository.

**Data** (in `data/`, made with `data/get_health_data.py`; the script explains every step; all on one 100 m grid in UTM 44N, EPSG:32644, covering Karnali and its neighbours, 80.95–83.71 °E, 28.12–30.48 °N):

- **WorldPop** R2025A, 2024, constrained, 100 m, Nepal: WorldPop (www.worldpop.org), University of Southampton; https://data.worldpop.org/GIS/Population/Global_2015_2030/R2025A/; CC BY 4.0. Summed onto the module's grid.
- **OpenStreetMap**: health facilities (amenity = hospital, clinic, doctors, health_post, or any healthcare tag) and all highway lines, from the Geofabrik extract of Nepal of 20 December 2026 (https://download.geofabrik.de/asia/nepal.html); © OpenStreetMap contributors, Open Database License (ODbL). Road lines simplified to 10 m.
- **Copernicus DEM GLO-90**: © DLR e.V. 2010–2014 and © Airbus Defence and Space GmbH 2014–2018, provided under COPERNICUS by the European Union and ESA; from Microsoft Planetary Computer.
- **ESA WorldCover 2021** v200: Zanaga, D. et al. (2022), https://doi.org/10.5281/zenodo.7254221, CC BY 4.0; from Microsoft Planetary Computer.
- **Districts and district headquarters**: the PyGILE course data (geoJSON-Nepal, MIT licence, from OCHA and the Survey Department of Nepal). The headquarters layer predates 2015; Musikot (Rukum West) is added at 28.63 °N, 82.49 °E in place of the old Rukum headquarters.
- **Official facility counts** by district, 2074/75 (2017/18): Department of Health Services, as tabled by Public Health Update, "Number of Health Facilities in Karnali Province, Nepal" (publichealthupdate.com).

Cited in the notebooks: Tobler, W. (1993), *Three presentations on geographical analysis and modeling*, NCGIA Technical Report 93-1; Weiss, D.J. et al. (2020), Global maps of travel time to healthcare facilities, *Nature Medicine* 26, 1835–1838.

**Shared code:** `health_tools.py` holds the readers and helpers used by several notebooks (grids, districts, the cleaned facilities and their kinds, district hospitals, Tobler's function, road and barrier grids, the travel cost scenarios, least-cost travel time, shares within time limits, and the location-allocation of new sites).
