# GeoAI: Foundation Models for Earth Observation

A thematic module of PyGILE-Plus: six notebooks that test two openly available foundation models on Nepal, honestly. They show what such models learned without labels, use their embeddings for maps, clustering, similarity search and change detection, and compare them with simple baselines and with networks trained from scratch, for land cover from few labels and for mapping the landslides of the 2015 Gorkha earthquake.

**Prerequisites:** the [PyGILE core curriculum](../../PyGILE_course/README.md), Parts A to E (Part E: deep learning with PyTorch), and ideally the [landslide detection module](../landslide_detection/README.md), whose data and test blocks notebook 5 reuses. Like the other thematic modules, these notebooks are a workflow, not step-by-step lessons, so they have no practice questions or automatic marks; each ends with things to try.

| Notebook | What it does |
| --- | --- |
| [1 · What is a foundation model?](01_What_is_a_foundation_model.ipynb) | The two models, how they were pretrained, what they expect as input, their first layers, and a masked image of Kathmandu rebuilt by Prithvi |
| [2 · Embeddings of the Kathmandu Valley](02_Embeddings_of_the_Kathmandu_Valley.ipynb) | Prithvi's embedding of every 160 m: a map of its main directions, k-means clusters against WorldCover, and "find places like this one" |
| [3 · Land cover from few labels](03_Land_cover_from_few_labels.ipynb) | Embeddings against band statistics and against the same networks with random weights, with 3 to 100 labels per class, on spatial test blocks |
| [4 · Change with embeddings: the Melamchi flood](04_Change_with_embeddings_Melamchi.ipynb) | Before and after the 2021 floods: embedding change against spectral change |
| [5 · Landslides: a foundation model against a U-Net](05_Fine_tuning_for_landslides.ipynb) | Four models, two amounts of labels, three seeds (GPU results), and frozen Prithvi with a light decoder trained on a CPU |
| [6 · Limits and responsible GeoAI](06_Limits_and_responsible_GeoAI.ipynb) | Seasons, sensors and processing levels, cost, what the models have seen, and a checklist |

**The models**

| | SSL4EO-S12 ResNet18 | Prithvi-EO-2.0-100M-TL |
| --- | --- | --- |
| Made by | Technical University of Munich (Wang et al., 2022); timm weights by TorchGeo | NASA, IBM and Jülich Supercomputing Centre (Szwarcman et al., 2024) |
| Size | 11 million parameters, 45 MB | 86 million in the encoder (113 million with the pretraining decoder), 455 MB |
| Pretraining | contrastive (MoCo) on Sentinel-2 Level-1C, 13 bands | masked autoencoder on Harmonized Landsat and Sentinel-2 at 30 m, 6 bands |
| Licence | CC BY 4.0 | Apache 2.0 |

Both are downloaded from Hugging Face on first use into `data/weights/` (not stored in the repository): `resnet18_sentinel2_all_moco-59bfdff9.pth` from `torchgeo/resnet18_sentinel2_all_moco` (checked against its checksum), and `Prithvi_EO_V2_100M_TL.pt`, `prithvi_mae.py` and `config.json` from `ibm-nasa-geospatial/Prithvi-EO-2.0-100M-TL`.

**Results in brief** (as stored in the notebooks; the GPU results come from `data/geoai_benchmark.py`, run on an NVIDIA RTX 3050 laptop GPU in 26 minutes, and are in `data/benchmark_few.csv` and `data/benchmark_landslides.csv`):

| | |
| --- | --- |
| Embeddings | without labels, the main directions of Prithvi's embeddings separate dense city, forest and fields; of 6 k-means clusters, one is 99% built-up and two are 97 to 100% tree cover |
| Similarity search | the 3% of cells most similar to the old city of Kathmandu are 93% built-up; to a forest cell, 99% tree cover; a runway cell has no unique look |
| Few labels (3 classes, pure patches) | with 50 to 100 labels per class, the pretrained models lead (balanced accuracy 0.99 against 0.98 for band statistics); with 3 to 10, networks with random weights do as well or better; Prithvi on patches not resized to 224 pixels is clearly worse |
| Melamchi change | embedding change and spectral change agree (correlation 0.90); of the 120 most-changed cells, 86 are found by both, the rest lie at the edges of the flood track |
| Landslides, all labels | pixel F1 on the test blocks, mean of 3 seeds: ResNet18 U-Net from scratch 0.43, SSL4EO-S12 fine-tuned 0.44, **Prithvi frozen 0.48, Prithvi fine-tuned 0.48** (worst Prithvi seed 0.47, best ResNet18 seed 0.46) |
| Landslides, 10% of labels | 0.33 to 0.38, no consistent winner: the seeds scatter as much as the models differ |
| Frozen Prithvi on a CPU | F1 0.48, about 7 minutes on 2 CPU threads |
| Seasons | for 89% of the cells of central Kathmandu, the most similar cell in May is the same place as in November |

**Running time** on 2 CPU threads, without a GPU: notebook 5 about 7 minutes, notebook 3 about 2.5 minutes on the first run (the embeddings are then saved in `outputs/`), the others under half a minute each, plus the download of the weights on first use (about 500 MB). On a GPU, notebook 5 takes about a minute. Notebook 2 saves `outputs/prithvi_grid_kathmandu.npy`; notebook 5 saves `outputs/landslide_probability_prithvi.tif`. `outputs/` is not stored in the repository.

**The GPU benchmark.** `data/geoai_benchmark.py` runs the full comparison of notebooks 3 and 5 (six feature sets with 20 draws; four segmentation models, two amounts of labels, three seeds). It fetches whatever is missing (images, weights, polygons) and needs a CUDA GPU with 4 GB or more for a reasonable running time (`%run geoai_benchmark.py` from the `data/` folder).

**Data** (in `data/`, made with `data/get_geoai_data.py` from Microsoft Planetary Computer; the script explains every step):

- **Sentinel-2 Level-2A**, all 12 bands resampled to 10 m (reflectance x 10000; the +1000 offset of processing baseline 04.00 and later removed), single cloud-free days: Kathmandu, 16 November 2023 (16 x 20 km) and 6 May 2024 (the central 8 x 8 km); Melamchi, 1 November 2020 and 11 November 2021; Helambu, 28 December 2015, on the grid of the landslide detection module. The scenes are listed in `data/scenes_geoai.csv`. Contains modified Copernicus Sentinel data 2015-2024, processed by ESA.
- **ESA WorldCover 2021** v200 for Kathmandu and Melamchi: Zanaga, D. et al. (2022), https://doi.org/10.5281/zenodo.7254221, CC BY 4.0.
- **Landslide polygons** (notebook 5): from the landslide detection module, Gnyawali, K.R. and Adhikari, B.R. (2017), Earthquake induced landslides triggered by 2015 Gorkha earthquake Mw 7.8, https://doi.org/10.5066/F7028Q2X.

**References**

- Wang, Y., Braham, N.A.A., Xiong, Z., Liu, C., Albrecht, C.M. and Zhu, X.X. (2022). SSL4EO-S12: A large-scale multi-modal, multi-temporal dataset for self-supervised learning in Earth observation. arXiv:2211.07044. Weights: https://github.com/zhu-xlab/SSL4EO-S12, CC BY 4.0.
- Szwarcman, D., Roy, S., Fraccaro, P. et al. (2024). Prithvi-EO-2.0: A versatile multi-temporal foundation model for Earth observation applications. arXiv:2412.02732. Model: https://huggingface.co/ibm-nasa-geospatial/Prithvi-EO-2.0-100M-TL, Apache 2.0.
- Stewart, A.J., Robinson, C., Corley, I.A., Ortiz, A., Lavista Ferres, J.M. and Banerjee, A. (2022). TorchGeo: deep learning with geospatial data. Proceedings of ACM SIGSPATIAL 2022.

**Software note.** The notebooks use PyTorch, timm and einops from the PyGILE-Plus image. timm needs a torchvision that matches PyTorch 2.6 (torchvision 0.21); the Dockerfile installs it. In an older container that shows `operator torchvision::nms does not exist`, run `pip install --no-deps torchvision==0.21.0 --index-url https://download.pytorch.org/whl/cu124` and restart the kernel.

**Shared code:** `geoai_tools.py` holds the readers, the model loaders (with the input preparation each model expects), patch and dense embeddings, the Helambu labels and blocks, the segmentation head and the scores used by several notebooks.
