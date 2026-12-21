# Urban Growth and Heat: the Kathmandu Valley

A thematic module of PyGILE-Plus: six notebooks on how the Kathmandu Valley grew from 1990 to 2023 and how hot its surfaces are. They map built-up land with a random forest classifier, carry the 2023 model back to 1990 with relative radiometric normalisation, follow the city's growth ring by ring, and measure the surface urban heat island from 21 Landsat thermal images.

**Prerequisites:** the [PyGILE core curriculum](../../PyGILE_course/README.md), Parts A to D (rasters, satellite images, a first classifier in D4). Like the other thematic modules, these notebooks are a workflow, not step-by-step lessons, so they have no practice questions or automatic marks; each ends with things to try.

| Notebook | What it does |
| --- | --- |
| [1 · The Kathmandu Valley from space](01_Kathmandu_Valley_from_space.ipynb) | The bowl in the DEM, Landsat composites of 1990 and 2023, NDVI, NDBI and MNDWI, why built-up land and dry fields look alike before the monsoon, two land cover maps that disagree by a factor of three |
| [2 · Mapping built-up land](02_Mapping_built_up_land.ipynb) | A random forest for 2023 with labels where WorldCover and Esri agree, why fields must be a training group of their own, testing on random cells and on unseen 3 km blocks, a built-up probability map |
| [3 · Thirty years of urban growth](03_Thirty_years_of_urban_growth.ipynb) | The 2023 model on older images: why it fails at first, pseudo-invariant cells chosen by rank, relative normalisation, built-up maps of 1990, 2001, 2010 and 2023, the effect of the threshold, when each place became built, growth ring by ring |
| [4 · Land surface temperature](04_Land_surface_temperature.ipynb) | Landsat thermal: 21 clear mornings from March to May, what land surface temperature means, why each day is compared with its own valley floor (anomalies) |
| [5 · What makes a surface hot](05_What_makes_a_surface_hot.ipynb) | Temperature by land cover, built-up share, NDVI and elevation; a multiple regression; where it is hotter than the model expects |
| [6 · The heat island over three decades](06_Heat_island_over_three_decades.ipynb) | City minus countryside on each morning, 1990 to 2023; maps of then and now; how places warmed after they were built over; what the method can and cannot say |

**Results in brief** (as stored in the notebooks):

| | |
| --- | --- |
| Land cover maps | built-up land in the box: 159 km² in ESA WorldCover 2021, 466 km² in Esri 2023 |
| Random forest, 2023 | 97% accuracy on unseen 3 km blocks (on the easy cells two maps agree on); 286 km² built-up at a probability of 0.5; treating fields as their own training group removes about 40 km² of fields wrongly called built |
| Thirty years | the 2023 model on the raw 1990 image finds 442 km² (wrong); after relative normalisation, 121 km² (1990), 189 (2001), 218 (2010), 286 (2023) at a probability of 0.5; growth by 2.4 to 4.5 times depending on the threshold; counting a place as built only if it stays built: 72 km² by 1990, about 5 to 8 km² added each year |
| Ring by ring | at least half of the land built-up within about 3.5 km of Kathmandu Durbar Square in 1990, within about 8 km in 2023 |
| Surface temperature | on the valley floor, mornings of 2022–2024: built-up cells about 1 °C warmer than the median, trees 2.5 °C cooler, dry grassland as warm as the city; forest surfaces cool by about 0.75 °C per 100 m of height; NDVI is the strongest control (about 2 °C per standard deviation; R² = 0.54) |
| Heat island | city minus countryside: about 0.5 °C around 1990, about 2 °C since 2001; places built after 2001 changed from about 1.3 °C cooler to about 1.2 °C warmer than never-built land |

**Running time.** Under 1 minute per notebook (notebook 3, which classifies four images, takes about 40 seconds on 2 CPU threads). Notebook 3 saves `outputs/built_probability.tif`, which notebooks 4 and 6 read; if it is missing, they make it themselves the same way. `outputs/` is not stored in the repository.

**Data** (in `data/`, made with `data/get_urban_data.py` from Microsoft Planetary Computer, which needs no account; the script explains every step and can be rerun for another city):

- **Landsat Collection 2 Level-2**, path 141, row 41, 30 m: for each period, the median surface reflectance (blue, green, red, NIR, SWIR1, SWIR2) of the up to six clearest days of March to May (at least 70% of the valley clear) in three years: 1989–1991 (Landsat 5 TM, 6 days), 2000–2002 (Landsat 5 TM and Landsat 7 ETM+, before the scan line corrector failed, 6 days), 2009–2011 (Landsat 5 TM, 3 days), 2022–2024 (Landsat 8 and 9 OLI/TIRS, 6 days); and the surface temperature of each of those 21 days, averaged to 90 m, with clouds and cloud shadows masked (QA_PIXEL). The days are listed in `data/scenes_urban.csv`. Landsat courtesy of the U.S. Geological Survey.
- **ESA WorldCover 2021** v200: Zanaga, D. et al. (2022), https://doi.org/10.5281/zenodo.7254221, CC BY 4.0.
- **Esri / Impact Observatory 10 m Annual Land Use Land Cover** v02, 2017 and 2023: Karra, K. et al. (2021), Global land use / land cover with Sentinel-2 and deep learning, IGARSS 2021; CC BY 4.0.
- **Copernicus DEM GLO-30**. © DLR e.V. 2010–2014 and © Airbus Defence and Space GmbH 2014–2018, provided under COPERNICUS by the European Union and ESA; all rights reserved.

Cited in the notebooks: Ishtiaque, A., Shrestha, M. and Chhetri, N. (2017), Rapid urban growth in the Kathmandu Valley, Nepal: monitoring land use land cover dynamics of a Himalayan city with Landsat imageries, *Environments* 4(4), 72, https://doi.org/10.3390/environments4040072.

**Shared code:** `urban_tools.py` holds the readers and helpers used by several notebooks (reflectance, indices, the classifier's features and training groups, rank-based stable cells and relative normalisation, the built-up maps, the temperature loader, map extents and land cover colours).
