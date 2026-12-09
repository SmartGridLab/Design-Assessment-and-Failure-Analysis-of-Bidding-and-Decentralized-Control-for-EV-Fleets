# Data Sources and Preprocessing Guide

Raw third-party EV charging datasets and electricity market dispatch files are **not** redistributed in this repository due to file size and third-party licensing terms. All datasets used in the paper are publicly available from their original providers below.

## 1. EV Charging Session Datasets

| Dataset | Sites & Period Used | Primary Source |
|---|---|---|
| **ACN-Data (Workplace)** | Caltech (Apr.–Aug. 2018), JPL (Sep. 2018–Jan. 2019) | Z. J. Lee et al., *ACM e-Energy '19* (`doi:10.1145/3307772.3328313`), https://ev.caltech.edu/dataset |
| **Norwegian Residential EV Dataset** | Two residential locations (`OSL_S`, `TRO_R`; Feb. 2018–Feb. 2020) | Å. L. Sørensen et al., *Data in Brief*, vol. 57, 2024 (`doi:10.1016/j.dib.2024.110883`), Zenodo (`doi:10.5281/zenodo.12730566`) |
| **INL EV Project (Arrival SoC)** | Nissan Leaf summary report (Oct.–Dec. 2012, INL/MIS-11-21904) | Idaho National Laboratory EV Project (empirical home/away arrival SoC distributions implemented in `data/input_EVinfo/Arrivesoc.py`) |

After placing raw EV CSVs under `data/input_EVinfo/`, run:
```bash
python data/input_EVinfo/build_station_sessions.py
```
The resulting metadata schema is recorded in `data/input_EVinfo/station_sessions/metadata.json`.

## 2. Dispatch Signal Datasets

| Market | Period & Construction | Primary Source |
|---|---|---|
| **AEMO (Australia)** | Aug. 2025–Jul. 2026; 5-min battery dispatch deviations (`TOTALCLEARED - PREDISPATCH`) normalized by rated power | AEMO NEMWEB Historical Archive: https://nemweb.com.au |
| **ERCOT (Texas)** | Dec. 2025–Jul. 2026; 5-min ESR `SCED Base Point` minus 1-h `COP` schedule (`NP3-965-ER` & `NP1-301`) | https://www.ercot.com/mp/data-products/data-product-details?id=NP3-965-ER and `id=NP1-301` |
| **PJM RegD (USA)** | Mar. 2024–Feb. 2025; 2-s `Dynamic` (RegD) workbooks (`MM YYYY.xlsx`) | https://www.pjm.com/-/media/DotCom/markets-ops/ancillary/rto-regulation-signal-data.ashx |

Each calendar month is split chronologically into **60% / 20% / 20%** (`train` for bidding, last `40%` as training pool, final `20%` for unseen evaluation). Exact file counts and partition metadata are preserved in `data/*/command_libraries/*/metadata.json`.

Preprocessing scripts:
```bash
python tools/build_ercot_plan_deviation_library.py
python tools/build_pjm_regd_library.py --mode real
python tools/build_pjm_regd_library.py --mode phase_shift
```
