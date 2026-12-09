"""Build two AGC-benchmark dispatch-signal libraries from PJM RegD traces.

Raw input is PJM's public RTO Regulation Signal Data
(data/input.demand_fromPJM/"MM YYYY.xlsx", 2-s sampling, Dynamic sheet = RegD).
Because RegD is already normalized to [-1, 1] (positive = upward), the fixed
scale is 1 and exact 5-min point samples are extracted without averaging or
clipping.

  python tools/build_pjm_regd_library.py --mode real
      Historical signals (pjm_regd): exact 2-s samples at 00:00, 00:05, ...,
      23:55. Excludes DST-change days and days with any missing 5-min sample.
      Each calendar month is split chronologically into 60%/20%/20%
      train/validation/test partitions; validation and test days are reserved
      strictly for validation and final evaluation.

  python tools/build_pjm_regd_library.py --mode phase_shift
      Synthetic signals (pjm_regd_phase_shift): constructed strictly from
      pjm_regd training days by shifting the 5-min sampling phase by
      0, 10, ..., 290 s (30 waveforms per day, 288 points each). Used for
      bidding and training only, with the source train days re-split
      chronologically 60%/20%/20% per month so bidding and training draws stay
      disjoint.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import date, datetime, timedelta
import json
from pathlib import Path
import sys

import numpy as np
import openpyxl
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from market.command_waveforms import month_balanced_partitions, waveform_to_activation_proxy  # noqa: E402

SAMPLES_PER_DAY = 43200      # 2 s x 43200 = 24 h
SAMPLES_PER_STEP = 150       # 5 min = 2 s x 150
OFFSET_STEP_SAMPLES = 5      # 10 s phase-shift step (2 s x 5)
DST_CHANGE_DAYS = {date(2024, 3, 10), date(2024, 11, 3)}
SOURCE = 'https://www.pjm.com/-/media/DotCom/markets-ops/ancillary/rto-regulation-signal-data.ashx'
DEFAULT_OUTPUT = {
    'real': ROOT / 'data/pjm/command_libraries/regd_calendar_day',
    'phase_shift': ROOT / 'data/pjm/command_libraries/regd_phase_shift_train_calendar_day',
}


def number(value) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return float('nan')


def read_month(path: Path) -> dict[date, np.ndarray]:
    """Read the Dynamic sheet and return 43,200 2-s samples per day (NaN if missing)."""
    month, year = path.stem.split()
    first = date(int(year), int(month), 1)
    workbook = openpyxl.load_workbook(path, read_only=True)
    rows = workbook['Dynamic'].iter_rows(values_only=True)
    header = next(rows)
    days = sum(1 for cell in header[1:] if cell is not None)
    if not isinstance(header[1], str):
        assert pd.Timestamp(header[1]).date() == first, (path, header[1])
    values = []
    for row in rows:
        if len(values) == SAMPLES_PER_DAY:
            break
        values.append([number(v) for v in row[1:1 + days]])
    signal = np.asarray(values, dtype=float)
    assert signal.shape == (SAMPLES_PER_DAY, days), (path, signal.shape)
    return {first + timedelta(days=d): signal[:, d] for d in range(days)}


def real_days(signals: dict[date, np.ndarray]) -> tuple[list[date], dict, Counter]:
    """Return valid historical days (complete 5-min points, excluding DST change days) and partitions."""
    reasons = Counter()
    kept = []
    for day in sorted(signals):
        if day in DST_CHANGE_DAYS:
            reasons['dst_change_day'] += 1
        elif not np.isfinite(signals[day][::SAMPLES_PER_STEP]).all():
            reasons['missing_five_minute_point'] += 1
        else:
            kept.append(day)
    return kept, month_balanced_partitions(kept), reasons


def write_day(out: Path, *, day: date, points: np.ndarray, source_type: str, name: str, resource: str,
              partition: str, segment: str) -> int:
    times = [datetime(day.year, day.month, day.day) + timedelta(minutes=5 * k) for k in range(288)]
    waveform = pd.DataFrame({
        'market': 'PJM', 'resource_kind': 'REGD', 'resource_name': resource,
        'source_date': day.isoformat(), 'step': np.arange(288),
        'source_time_local': [t.isoformat() for t in times],
        'target_mw': points, 'direction_sign': 1,
    })
    activation = waveform_to_activation_proxy(
        waveform, reference_mode='zero', source_type=source_type,
        scenario_partition=partition, segment_id=segment, scale_mw=1.0,
    )
    activation['source_bmu'] = resource
    activation.to_csv(out / name, index=False, float_format='%.12g')
    return int(np.sum(np.abs(activation['signed_activation_up_positive_raw']) > 1.0))


def date_ranges(days, partitions) -> dict:
    ranges: dict[str, dict[str, list[str]]] = {}
    for d in days:
        month = ranges.setdefault(d.strftime('%Y-%m'), {})
        span = month.setdefault(partitions[d], [d.isoformat(), d.isoformat()])
        span[1] = d.isoformat()
    return ranges


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--mode', choices=('real', 'phase_shift'), required=True)
    parser.add_argument('--source-dir', type=Path, default=ROOT / 'data/input.demand_fromPJM')
    parser.add_argument('--output-dir', type=Path, default=None)
    args = parser.parse_args()
    out = args.output_dir or DEFAULT_OUTPUT[args.mode]
    if out.exists() and any(out.iterdir()):
        raise FileExistsError(f'Refusing to overwrite non-empty output: {out}')

    signals: dict[date, np.ndarray] = {}
    for path in sorted(args.source_dir.glob('* ????.xlsx')):
        signals.update(read_month(path))
        print(f'[read] {path.name}', flush=True)
    kept, partitions, reasons = real_days(signals)
    out.mkdir(parents=True, exist_ok=True)
    counts = Counter()
    beyond = 0
    skipped_offsets = 0

    if args.mode == 'real':
        source_type = 'pjm_regd'
        for day in kept:
            beyond += write_day(out, day=day, points=signals[day][::SAMPLES_PER_STEP], source_type=source_type,
                                name=f'pjm_regd_{day.isoformat()}.csv', resource='PJM_RegD',
                                partition=partitions[day], segment=f'{source_type}:{day.isoformat()}')
            counts[partitions[day]] += 1
        days_used, parts_used = kept, partitions
        extra = {
            'sampling': 'value of the 2-second signal at each five-minute point of the local calendar day; DST change days excluded',
            'use': 'validation and test days only for interim tests and the final evaluation; train days feed pjm_regd_phase_shift',
        }
    else:
        source_type = 'pjm_regd_phase_shift'
        train_days = [d for d in kept if partitions[d] == 'train']
        parts_used = month_balanced_partitions(train_days)
        days_used = train_days
        offsets = list(range(0, SAMPLES_PER_STEP, OFFSET_STEP_SAMPLES))
        for day in train_days:
            for offset in offsets:
                points = signals[day][offset::SAMPLES_PER_STEP][:288]
                if points.size != 288 or not np.isfinite(points).all():
                    skipped_offsets += 1
                    continue
                seconds = 2 * offset
                beyond += write_day(out, day=day, points=points, source_type=source_type,
                                    name=f'pjm_regd_ps{seconds:03d}s_{day.isoformat()}.csv',
                                    resource=f'PJM_RegD_offset{seconds:03d}s', partition=parts_used[day],
                                    segment=f'{source_type}:{day.isoformat()}:{seconds:03d}')
                counts[parts_used[day]] += 1
        extra = {
            'sampling': 'value of the 2-second signal at 00:00+s, 00:05+s, ... for offsets s = 0, 10, ..., 290 seconds',
            'source_days': 'train days of pjm_regd only; validation and test days of pjm_regd are never read',
            'partition_note': 'source train days re-split by calendar month into consecutive 60/20/20 blocks: '
                              'train = bid design commands, validation and test = commands the lower controller draws',
            'offset_seconds': [2 * o for o in offsets],
            'skipped_series_with_missing_points': skipped_offsets,
        }
    metadata = {
        'build_complete': True,
        'bank_ready': all(counts[p] >= 128 for p in ('train', 'validation', 'test')),
        'regime': source_type,
        'source_kind': 'PJM RTO regulation signal RegD (Dynamic), normalized to each resource regulation capability',
        'source': SOURCE,
        'plan': 'none; the signal is the deviation from the resource regulation midpoint',
        'reference': 'zero',
        'normalization': 'fixed width 1 (the signal is already in units of the resource regulation capability)',
        'clipping': False,
        'interpolation_or_fill': 'none; series with a missing five-minute point are excluded',
        'partition_policy': 'whole local calendar dates; within each calendar month consecutive 60/20/20 blocks',
        'partition_date_ranges': date_ranges(days_used, parts_used),
        'files': dict(counts),
        'excluded_days': dict(reasons),
        'steps_beyond_width': beyond,
        **extra,
    }
    (out / 'metadata.json').write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'mode': args.mode, 'files': dict(counts), 'excluded_days': dict(reasons),
                      'skipped': skipped_offsets, 'steps_beyond_width': beyond}), flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
