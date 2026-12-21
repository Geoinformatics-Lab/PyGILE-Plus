# Landslide Detection with Deep Learning

A thematic module of PyGILE-Plus: six notebooks that train a U-Net to map landslide scars from a Sentinel-2 image taken after the 2015 Gorkha earthquake, compare it with simpler methods and with a mapped inventory, and apply it to a district it has never seen.

**Prerequisites:** the [PyGILE core curriculum](../../PyGILE_course/README.md), Parts A to D, and Part E (deep learning), especially E4 (segmentation with a U-Net) and E5 (augmentation). Like the [landslide susceptibility module](../landslide_susceptibility/README.md), these notebooks are a research workflow, not step-by-step lessons, so they have no practice questions or automatic marks.

| Notebook | What it does |
| --- | --- |
| [1 · Data and configuration](01_Data_and_configuration.ipynb) | The two study areas, the images and the inventory; one settings file for the whole workflow |
| [2 · Labels and training patches](02_Labels_and_training_patches.ipynb) | Nine input channels on a 10 m grid, labels from the polygons, 2 km blocks for training, validation and testing, tiles |
| [3 · Baselines without deep learning](03_Baselines_without_deep_learning.ipynb) | NDVI thresholds and a random forest: the scores a U-Net must beat |
| [4 · Training the U-Net](04_Training_the_UNet.ipynb) | A U-Net with PyTorch Lightning, Dice loss and augmentation, on a GPU or a CPU |
| [5 · Evaluation against the inventory](05_Evaluation_against_the_inventory.ipynb) | Pixel and object scores, with a one-cell tolerance, and what the errors are |
| [6 · Mapping a new area](06_Mapping_a_new_area.ipynb) | The trained model on Rasuwa district; landslide polygons as a GeoPackage; an optional comparison with a susceptibility map |

**Study areas.** Helambu (upper Melamchi and Indrawati valleys, Sindhupalchok district) for training, validation and testing in separate 2 km blocks; the Trishuli valley around Dhunche (Rasuwa district) as a new area. Both boxes are about 12 × 13 km, in UTM 45N.

**Results in brief** (as stored in the notebooks; reruns differ slightly):

| | Helambu test blocks | Rasuwa (new area) |
| --- | --- | --- |
| Pixel F1 of the landslide class, U-Net | 0.47 (random forest 0.41, NDVI thresholds about 0.3) | 0.34 |
| Pixel F1 with a one-cell tolerance | 0.57 | 0.43 |
| Mapped landslides over 5,000 m² found | about 90% | about 90% |
| Mapped landslides under 1,000 m² found | 4% | 30% |

Precision is the weak point, mostly because the model marks ground that turned from green to bare after the earthquake but has no polygon in the inventory. Notebook 5 shows why part of that is the inventory, not the model.

**Running time.** About 3 minutes for notebook 4 on a CPU with 2 threads (30 epochs); seconds on a GPU. The other notebooks take under half a minute each. Run them in order: each saves what the next one needs in `outputs/`, which is not stored in the repository.

**Data** (in `data/`, made with `data/get_landslide_detection_data.py` from Microsoft Planetary Computer):

- Sentinel-2 L2A, 28 December 2015, the only clear day over these areas in late 2015: B02, B03, B04, B08, B11, B12 at 10 m. Contains modified Copernicus Sentinel data 2015, processed by ESA.
- Landsat 8 Collection 2 Level-2, before the earthquake (24 January 2015 for Helambu, 23 December 2014 for Rasuwa), 30 m. Landsat 8 courtesy of the U.S. Geological Survey.
- Copernicus DEM GLO-30. © DLR e.V. 2010–2014 and © Airbus Defence and Space GmbH 2014–2018, provided under COPERNICUS by the European Union and ESA; all rights reserved.
- Landslide polygons: Gnyawali, K.R., Adhikari, B.R.: Earthquake induced landslides triggered by 2015 Gorkha earthquake Mw 7.8, https://doi.org/10.5066/F7028Q2X, 2017, in the USGS Repository of Earthquake-triggered Ground Failure Inventories, https://doi.org/10.5066/F7H70DB4, clipped to the two areas (`landslides_gnyawali_2015.gpkg`). The full inventory is in the landslide susceptibility module.

**Shared code:** `landslide_tools.py` holds the steps used by several notebooks (building the stack, blocks, tiles, the U-Net, scores), so that all notebooks use exactly the same ones.
