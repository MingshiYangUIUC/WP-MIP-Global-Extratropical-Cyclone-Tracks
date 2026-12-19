# WP-MIP Global Extratropical Cyclone Tracks

**Six-hourly cyclone tracks from WP-MIP forecasts and three reanalysis datasets**

## Overview

This dataset provides cyclone-center locations and central sea-level pressure (SLP) from the 2024 WP-MIP forecasts and three reanalysis datasets (ERA5, JRA3Q, and MERRA2), using a common reference-cyclone catalog for each dataset and hemisphere to link corresponding events across physical, AI, and hybrid forecast models.

The reference catalogs were generated for **December 2023–January 2025** (including a one-month buffer before and after 2024) using [Crawford's cyclone-tracking algorithm (v13.2)](https://github.com/alexcrawford0927/cyclonetracking/tree/v13.2), with minimum cyclone duration and propagation distance of **24 h** and **1,000 km**, respectively. Reference times and positions provide starting locations for targeted center searches in the forecast and reanalysis SLP fields. Both the reference catalogs and subsequent reanalysis/model tracking use **100-km EASE2 polar projection grids**. `NH_v0` is the original and default Northern Hemisphere grid, and `SH_v1` is a South Pole-centered grid symmetric to the North Pole-centered grid. Each reanalysis is retracked with the same center-detection and linking procedure applied to forecast data.

## Data products

The release provides **13 models with daily initialization** (`1day`) and **29 models on a common three-day initialization schedule** (`3day`). For the 13 daily models, the `3day` product uses forecast cycles subsampled to the common 72-hour schedule; the other 16 models contribute three-day-initialized forecasts. The schedule is anchored to **2024-01-01 00 UTC**. Full model coverage is listed in [DATA_DESCRIPTION.md](DATA_DESCRIPTION.md).

Each product includes tracking starts shifted **0, 6, 12, 18, or 24 hours** after the original reference cyclone genesis. These shifted starts accommodate differences in cyclone development timing and support comparisons across models. Two forecast-initialization options are provided:

- **`fixed`** — retain the latest eligible initialization preceding the original reference cyclone genesis as the tracking start is shifted.
- **`variable`** — select the latest eligible initialization preceding the shifted tracking start.

At shift 0 h, the initialization choices are equivalent. Reanalysis retracking is independent of this choice. All released tracks use **prediction mode 3**, which uses reference motion to guide the initial linking step after a shifted start, followed by motion estimated from the newly detected centers.

## Files

```text
wpmip-cyclone-tracks/
├── README.md
├── DATA_DESCRIPTION.md
├── CODE_DESCRIPTION.md
├── CITATION.cff
├── code/                              # Tracking and track-organization source
└── data/
    ├── _projection/                   # Projection grid files
    │   ├── EASE2_NH_v0_100km_Projection.nc
    │   └── EASE2_SH_v1_100km_Projection.nc
    ├── <dataset>_reference_<grid>/    # Original reference catalog
    │   ├── tracks.txt
    │   └── track_indices.txt
    └── <dataset>_<grid>/
        ├── 1day/
        └── 3day/
            └── mks_square-mfs_5-pm_3-gt_750/
                └── shift12h/
                    ├── <dataset>_retracked/
                    ├── fixed/<model>/
                    └── variable/<model>/
```

The projection files used in this release are provided in `data/_projection/`. The `NH_v0` grid is identical to the original 100-km EASE2 North Polar grid supplied by Crawford. The `SH_v1` grid was constructed using the same source terrain data and a symmetric South Polar EASE2 grid. These files can be used to reproject SLP fields for cyclone tracking in the corresponding hemisphere.

`<dataset>` is `ERA5`, `JRA3Q`, or `MERRA2`, and `<grid>` is `NH_v0` or `SH_v1`. Each dataset–grid combination has its own reference catalog and corresponding forecast and retracked reanalysis tracks. Track indices correspond to the associated reference catalog.

## Reference and citation

**Method:** Crawford, A. D., Schreiber, E. A. P., Sommer, N., Serreze, M. C., Stroeve, J. C., & Barber, D. G. (2021). *Sensitivity of Northern Hemisphere Cyclone Detection and Tracking Results to Fine Spatial and Temporal Resolution Using ERA5*. **Monthly Weather Review, 149**, 2581–2598. https://doi.org/10.1175/MWR-D-20-0417.1

**Dataset citation:** Yang, M., & Wang, Z. (2026). *WP-MIP Global Extratropical Cyclone Tracks* (Version 1.1.0) [Data set]. Zenodo. https://doi.org/10.5281/zenodo.25405125

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25405125.svg)](https://doi.org/10.5281/zenodo.25405125)

**Previous release (Version 1.0.0):** Yang, M., & Wang, Z. (2026). *WP-MIP Northern Hemisphere Extratropical Cyclone Tracks* (Version 1.0.0) [Data set]. Zenodo. https://doi.org/10.5281/zenodo.25076937

**Repository:** [https://github.com/MingshiYangUIUC/WP-MIP-Global-Extratropical-Cyclone-Tracks](https://github.com/MingshiYangUIUC/WP-MIP-Global-Extratropical-Cyclone-Tracks)

**Contact:** mingshi3@illinois.edu  
**Data and documentation license:** [Creative Commons Attribution 4.0 International (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/)  
**Source code license:** [GNU General Public License v3.0 (GPL-3.0)](https://www.gnu.org/licenses/gpl-3.0.html)
