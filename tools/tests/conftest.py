"""Shared pytest hooks for optional external-dataset tests.

The public repository does not redistribute third-party raw EV session CSVs
(see data/README.md). Tests that require locally downloaded EV session tables
are skipped cleanly when those external files are absent, and run normally once
the data are placed under data/input_EVinfo/.
"""

from __future__ import annotations

from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[2]
_EV_DATA_MARKER = ROOT / "data" / "input_EVinfo" / "plugin_soc_inl_ev_project.csv"
_STATION_SESSIONS_MARKER = ROOT / "data" / "input_EVinfo" / "station_sessions" / "ACN_CALTECH_GARAGE1.csv"

_EV_DATA_REQUIRED_MODULES = {
    "test_ev_bank_parallel.py",
    "test_ev_candidate_cache.py",
    "test_ev_scenario_cache.py",
    "test_evspec_soc_units.py",
    "test_observation_feature_flags.py",
    "test_station_sessions.py",
    "test_residual_bess.py",
    "test_train_env_bess.py",
}

_EV_DATA_REQUIRED_TESTS = {
    "test_a_fixed_rating_is_rebuilt_for_present_evs_only",
}


def pytest_collection_modifyitems(config, items):
    if _EV_DATA_MARKER.is_file() and _STATION_SESSIONS_MARKER.is_file():
        return
    skip_marker = pytest.mark.skip(
        reason="External EV session datasets not downloaded; see data/README.md"
    )
    for item in items:
        fname = Path(str(item.fspath)).name
        if fname in _EV_DATA_REQUIRED_MODULES or item.name in _EV_DATA_REQUIRED_TESTS:
            item.add_marker(skip_marker)
