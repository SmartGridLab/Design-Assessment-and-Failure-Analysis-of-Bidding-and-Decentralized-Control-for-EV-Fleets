# Design, Assessment, and Failure Analysis of Bidding and Decentralized Control for EV Fleets Under Different Market Rules

Official code and reproducible evaluation records for the IEEE *Transactions on Smart Grid* submission:

> **K. Hayashi, S. Xue, and D. Kodaira**, *"Design, Assessment, and Failure Analysis of Bidding and Decentralized Control for EV Fleets Under Different Market Rules"*, submitted to IEEE Transactions on Smart Grid, 2026.

## Overview

Electric vehicle (EV) virtual power plants (VPPs) are often evaluated using average tracking error or PJM-style average performance scores. However, balancing markets impose structurally different eligibility rules:
- **Japan's Secondary 2 (S2) rule (adapted)**: 30-min block pass/fail assessment ($\pm 10\%$ band around target power) with possible suspension after 3 non-conformities per month (99.79% required pass rate across 960 blocks).
- **PJM RegD benchmark**: 5-min settlement score from 10-s responses (Manual 12 Rev. 57) with 40% minimum 100-h rolling average.
- **Denmark's P90 rule (adapted)**: capacity availability $\ge$ bid volume at $\ge 90\%$ of 5-min measurement points.

This repository provides:
1. **Day-Ahead Scenario-Based Robust Bidder** (`market/physical_lp_bidding/`, `training/blockwise_bid.py`): two-stage adjustable robust linear program solved via Benders decomposition with column generation, max-flow circulation pre-checks, and greedy low-connection + maximum-session EV scenario selection.
2. **Decentralized MARL Controller** (`training/Agent/`, `environment/EVEnv.py`): CTDE actor-critic per charging station (no inter-station EV state exchange) with a FACMAC-style mean-centered global critic mixer, TD3 critics, directional zeroing action-bound gradients, and `tanh_linear` tracking reward, alongside a centralized rule-based benchmark (`environment/central_residual_allocator.py`).
3. **Evaluation & Failure Decomposition Suite** (`tools/`, `scripts/verify_paper_tables.py`): ex-post perfect-information LP feasibility certification, near-limit vs. central-zone violation breakdown, PJM 2-s within-step layer, and P90 capacity-availability evaluation.
4. **Compact Raw Evaluation Outputs (`results/`)**: per-case JSONL/JSON evaluation outputs allowing direct verification of Table III and Figs. 3–7 in seconds without re-running 10-hour RL trainings.

---

## Repository Structure

| Path | Paper Section | Description |
|---|---|---|
| `Config.py`, `EnvConfig.py` | Sec. III–IV, Table II | MARL hyperparameters, fleet settings, reward scales, and market-rule configurations |
| `environment/` | Sec. III-B, IV | EV fleet simulator (`EVEnv.py`), physical single-step bounds (`physical_capability.py`), centralized rule-based benchmark (`central_residual_allocator.py`), calendars & observation normalization |
| `market/physical_lp_bidding/` | Sec. III-A, Eq. (2)–(11) | Two-stage robust LP bidder (Benders cuts, column generation, circulation feasibility check, joint tracking-band validation) |
| `market/` | Sec. II, IV | Dispatch-signal loaders (AEMO, ERCOT, PJM), sustained 30-min capability, PJM performance scoring |
| `training/Agent/` | Sec. III-B, Eq. (12)–(16) | Decentralized actors, FACMAC-style global critic mixer (`critic.py`), TD3-MADDPG with directional zeroing gradients (`maddpg.py`), plus comparison learners (MADDPG, MAAC, MAPPO, per-EV) |
| `training/` | Sec. III–IV | Day-ahead bid bank (`bid_bank.py`, `blockwise_bid.py`), training loop (`train.py`, `lower_bid_training.py`), exact checkpoint resume, and precision evaluation |
| `tools/` & `tools/tests/` | All | Signal-library builders, bid-bank builders, unseen-bid LP feasibility evaluator, and 302 unit/regression tests |
| `data/` | Sec. IV | EV session & arrival-SoC preprocessing scripts and signal-library metadata (raw third-party datasets are not redistributed; see `data/README.md`) |
| `results/` | Sec. V–VI, Table III, Figs. 3–7 | Compact per-case JSONL/JSON evaluation outputs from the 5-day unseen test set (and June 2024 P90 test set) |
| `scripts/verify_paper_tables.py` | Sec. V, Table III | Standalone script to recompute and verify the paper's headline numbers directly from `results/` |

---

## Quick Start

### 1. Install Dependencies
```bash
python -m venv .venv
source .venv/bin/activate   # On Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Verify Paper Numbers Directly From `results/` (~2 seconds)
```bash
python scripts/verify_paper_tables.py
```
This recomputes Table III (S2 block pass rates, EV-weighted target SoC satisfaction rates, mean error rates $m$, PJM mean & 100-h rolling minimum scores, P90 sequences $\ge 90\%$), stepwise control comparisons (including the 34-case disjoint subset for AEMO global-only MARL), bidder sensitivity deltas, and central vs. near-limit violation statistics directly from the raw JSONL/JSON records in `results/`.

### 3. Run the Unit & Regression Test Suite
```bash
pytest -q
```
Covers LP bidding feasibility, Benders/circulation equivalence, EV physical bounds, tracking-band semantics, MARL actor bound gradients, mixer sensitivities, PJM scoring, and exact checkpoint resumption.

### 4. Reproducing Full Bids and MARL Training (Optional)
1. Download the public third-party EV and dispatch-signal datasets following [`data/README.md`](data/README.md).
2. Build EV session tables and dispatch-signal libraries:
   ```bash
   python data/input_EVinfo/build_station_sessions.py
   python tools/build_ercot_plan_deviation_library.py
   python tools/build_pjm_regd_library.py --mode real
   python tools/build_pjm_regd_library.py --mode phase_shift
   ```
3. Build day-ahead bid banks and pre-train decentralized MARL actors (6 stations, `tanh_linear` global reward):
   ```bash
   EVMA_NUM_STATIONS=6 python tools/build_training_bid_bank.py
   EVMA_NUM_STATIONS=6 EVMA_GLOBAL_BALANCE_REWARD_SHAPE=tanh_linear python pre_train.py --episodes 2000
   ```
4. Evaluate unseen bid feasibility via the perfect-information LP:
   ```bash
   EVMA_NUM_STATIONS=6 python tools/evaluate_unseen_bid_feasibility.py --output-dir out_feas --bank AEMO=<bank_dir>
   ```

---

## Notes on Reproducibility & Scope

- **Third-party datasets**: Raw historical EV charging records and market dispatch files are not redistributed in this repository to respect third-party terms and repository size limits. Exact download links, date ranges, and library metadata are documented in [`data/README.md`](data/README.md).
- **Metric aggregation**: All target SoC satisfaction rates in Table III (including PJM) are computed as EV-weighted ratios over departing EVs (`sum(departed_ok) / sum(departed_total)`), matching Section II of the paper.
- **Additional diagnostic records**: `results/additional_analysis/` also includes `transition_band_newdays.json` (sensitivity to EPRX transition-band widening) and `bess_replay_*.json` (point-of-common-coupling battery sizing replay on the 5 validation days).

## License

This repository is released under the Apache License 2.0 (see [`LICENSE`](LICENSE)).
