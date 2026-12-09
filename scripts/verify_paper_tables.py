"""Verify headline numbers in the IEEE TSG paper directly from results/.

Usage:
    python scripts/verify_paper_tables.py
"""

from __future__ import annotations

import json
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results"


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def s2_stats(path: Path) -> dict:
    rows = load_jsonl(path)
    assessed = sum(r["blocks_assessed"] for r in rows)
    failed = sum(r["blocks_failed"] for r in rows)
    pass_pct = (assessed - failed) / assessed * 100.0
    ev_w_soc = sum(r["soc_hit_pct"] * r["departed_evs"] for r in rows) / sum(r["departed_evs"] for r in rows)
    m_vals = [r["mean_error_to_award_pct"] for r in rows if "mean_error_to_award_pct" in r]
    m_pct = statistics.mean(m_vals) if m_vals else None
    return {
        "n_cases": len(rows),
        "pass_pct": pass_pct,
        "failed_blocks": failed,
        "assessed_blocks": assessed,
        "soc_ev_weighted_pct": ev_w_soc,
        "m_pct": m_pct,
    }


def pjm_stats(path: Path) -> dict:
    rows = load_jsonl(path)
    ev_w_soc = sum(r["soc_hit_pct"] * r["departed_evs"] for r in rows) / sum(r["departed_evs"] for r in rows)
    score_key = next((k for k in ("pjm_score_pct", "score_pct", "mean_score_pct", "rev57_mean_pct") if k in rows[0]), None)
    score_mean = statistics.mean(r[score_key] for r in rows) if score_key else None
    return {
        "n_cases": len(rows),
        "soc_ev_weighted_pct": ev_w_soc,
        "score_mean_pct": score_mean,
    }


def main() -> None:
    print("=== 1. Table III — S2 Test 5 Days (40 cases, 1,920 blocks) ===")
    s2_map = [
        ("Bid-volume-first", "AEMO",  RES / "main_s2_test5days/b0_6_aemo/result_aemo_marl_4cmd_2ev.jsonl"),
        ("Bid-volume-first", "ERCOT", RES / "main_s2_test5days/b0_6_ercot/result_ercot_marl_4cmd_2ev.jsonl"),
        ("Proposed",         "AEMO",  RES / "main_s2_test5days/main6_aemo/result_aemo_marl_4cmd_2ev.jsonl"),
        ("Proposed",         "ERCOT", RES / "main_s2_test5days/main6_ercot/result_ercot_marl_4cmd_2ev.jsonl"),
        ("Rule-based",       "AEMO",  RES / "main_s2_test5days/rule6_aemo/result_aemo_rule_4cmd_2ev.jsonl"),
        ("Rule-based",       "ERCOT", RES / "main_s2_test5days/rule6_ercot/result_ercot_rule_4cmd_2ev.jsonl"),
    ]
    for comb, sig, p in s2_map:
        st = s2_stats(p)
        m_str = f"{st['m_pct']:.2f}%" if st["m_pct"] is not None else "n/a"
        print(
            f"  {comb:18s} {sig:5s} | S2 pass: {st['pass_pct']:6.2f}% "
            f"({st['failed_blocks']:3d}/{st['assessed_blocks']}) | "
            f"SoC (EV-w): {st['soc_ev_weighted_pct']:5.1f}% | m: {m_str}"
        )

    print("\n=== 2. Table III — PJM RegD EV-Weighted Target SoC Satisfaction (40 cases) ===")
    for label, fname in [
        ("Bid-volume-first", "b0pjm6_marl_reach.jsonl"),
        ("Proposed",         "pjmrule6_marl_reach.jsonl"),
        ("Rule-based",       "pjmrule6_rule_reach.jsonl"),
    ]:
        st = pjm_stats(RES / "pjm_test5days" / fname)
        print(f"  {label:18s} RegD  | SoC (EV-w): {st['soc_ev_weighted_pct']:5.1f}% (n={st['n_cases']})")

    print("\n=== 3. Fig. 6(b) — Stepwise Control Comparison (Fixed Proposed Bid) ===")
    for label, rel in [
        ("Global-only AEMO ", "stepwise_control/abg6_aemo_maincmd/result_aemo_marl_4cmd_2ev.jsonl"),
        ("Global-only ERCOT", "stepwise_control/abg6_ercot/result_ercot_marl_4cmd_2ev.jsonl"),
        ("FORCE AEMO       ", "stepwise_control/main6force_aemo/result_aemo_marl_force_4cmd_2ev.jsonl"),
        ("FORCE ERCOT      ", "stepwise_control/main6force_ercot/result_ercot_marl_force_4cmd_2ev.jsonl"),
    ]:
        st = s2_stats(RES / rel)
        print(
            f"  {label} | S2 pass: {st['pass_pct']:6.2f}% "
            f"({st['failed_blocks']:3d}/{st['assessed_blocks']}) | "
            f"SoC (EV-w): {st['soc_ev_weighted_pct']:5.1f}%"
        )

    print("\n=== 4. Bidder Sensitivity — Rule-Based Pass Rate Shifts Across 14 Settings ===")
    base = {
        "aemo": s2_stats(RES / "main_s2_test5days/rule6_aemo/result_aemo_rule_4cmd_2ev.jsonl")["pass_pct"],
        "ercot": s2_stats(RES / "main_s2_test5days/rule6_ercot/result_ercot_rule_4cmd_2ev.jsonl")["pass_pct"],
    }
    deltas = []
    for market in ("aemo", "ercot"):
        for jf in sorted((RES / "bidder_sensitivity/rule_based").glob(f"abl6_{market}_*_rule/*.jsonl")):
            deltas.append(s2_stats(jf)["pass_pct"] - base[market])
    print(f"  Rule-based pass rate delta range ({len(deltas)} settings): {min(deltas):+.3f} to {max(deltas):+.3f} pp")

    cv_path = RES / "additional_analysis/center_violation.json"
    if cv_path.exists():
        cv = json.loads(cv_path.read_text(encoding="utf-8"))
        print("\n=== 5. Fig. 7 — Central-Zone Violation Summary (Feasible Cases) ===")
        for m in ("aemo", "ercot"):
            if m in cv:
                d = cv[m]
                c = d["center"]
                q50 = d["violation_ratio_quantiles_25_50_75_90"][1]
                w2 = d["pct_within_2x_band"]
                narrow = d["violation_rate_by_band_tertile"]["narrow"]
                over_chg = 100.0 - float(d["pct_under_output_positive_error"])
                print(
                    f"  {m.upper():5s} | central violations: {c['miss']}/{c['n']} ({c['pct']:.2f}%), "
                    f"median: {q50:.2f}x, <=2x: {w2:.1f}%, narrowest third: {narrow['miss']}/{c['miss']}, "
                    f"above-target charging: {over_chg:.1f}%"
                )


if __name__ == "__main__":
    main()
