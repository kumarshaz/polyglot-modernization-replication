#!/usr/bin/env python3
"""
Master Pipeline Orchestrator: polyglot-modernization (Scope A)
=======================================================================
Executes the Track-2 polyglot modernization and compiler-shields empirical
pipeline with strict path isolation and Rule 6 timestamped logging:

  --stage clone            : src/m00_clone_polyglot_tier2.py
  --stage shields          : src/m01_extract_compiler_and_arch_shields.py
  --stage szz              : src/m02_paired_polyglot_szz_engine.py
  --stage mechanisms       : src/m03_bugfix_diff_mechanism_miner.py
  --stage blame-calibration: src/m03b_polyglot_line_blame_calibration.py
  --stage test-forcepush   : src/m04_test_adaptedness_and_forcepush.py
  --stage synthesize       : src/m05_statistical_synthesis_and_report.py
  --stage sensitivity      : src/m06_polyglot_sensitivity_and_tooling.py
  --stage verify           : tests/test_polyglot_integrity.py
  --stage all              : clone -> shields -> szz -> mechanisms -> blame-calibration -> test-forcepush -> synthesize -> sensitivity -> verify (default)

Usage:
  python src/run_polyglot_pipeline.py --stage all
  python src/run_polyglot_pipeline.py --stage all --skip-clone --no-clean
  python src/run_polyglot_pipeline.py --stage clone --fetch-existing
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

_POLYGLOT_ROOT = Path(__file__).resolve().parents[1]
if str(_POLYGLOT_ROOT) in sys.path:
    sys.path.remove(str(_POLYGLOT_ROOT))
sys.path.insert(0, str(_POLYGLOT_ROOT))

from config.paths import PolyglotPathConfig, get_polyglot_paths
from src.utils.stats_helpers import compute_sha256, setup_verbose_logger

STAGE_ORDER = (
    "clone",
    "shields",
    "szz",
    "mechanisms",
    "blame-calibration",
    "test-forcepush",
    "synthesize",
    "sensitivity",
    "verify",
)


def build_stage_steps(
    paths: PolyglotPathConfig,
    skip_clone: bool = False,
    fetch_existing: bool = False,
) -> dict[str, list[tuple[str, Path, list[str]]]]:
    """Build ordered pipeline stages and script paths with CLI pass-through arguments."""
    s_dir = paths.polyglot_root / "src"
    t_dir = paths.polyglot_root / "tests"

    clone_args: list[str] = []
    if skip_clone:
        clone_args.append("--skip-clone")
    if fetch_existing:
        clone_args.append("--fetch-existing")

    return {
        "clone": [
            (
                "m00: Clone Polyglot Tier-2 Bare Repos",
                s_dir / "m00_clone_polyglot_tier2.py",
                clone_args,
            ),
        ],
        "shields": [
            (
                "m01: Extract Compiler & Arch Shields",
                s_dir / "m01_extract_compiler_and_arch_shields.py",
                [],
            ),
        ],
        "szz": [
            (
                "m02: Paired Polyglot SZZ Engine",
                s_dir / "m02_paired_polyglot_szz_engine.py",
                [],
            ),
        ],
        "mechanisms": [
            (
                "m03: Bugfix Diff Mechanism Miner",
                s_dir / "m03_bugfix_diff_mechanism_miner.py",
                [],
            ),
        ],
        "blame-calibration": [
            (
                "m03b: Bounded Line-Level git blame Calibration",
                s_dir / "m03b_polyglot_line_blame_calibration.py",
                [],
            ),
        ],
        "test-forcepush": [
            (
                "m04: Test Adaptedness & Force-Push",
                s_dir / "m04_test_adaptedness_and_forcepush.py",
                [],
            ),
        ],
        "synthesize": [
            (
                "m05: Statistical Synthesis & Report",
                s_dir / "m05_statistical_synthesis_and_report.py",
                [],
            ),
        ],
        "sensitivity": [
            (
                "m06: Sensitivity & Tooling Stratification",
                s_dir / "m06_polyglot_sensitivity_and_tooling.py",
                [],
            ),
        ],
        "verify": [
            (
                "Verify: Polyglot Integrity Suite",
                t_dir / "test_polyglot_integrity.py",
                [],
            ),
        ],
    }


def clean_results(paths: PolyglotPathConfig, log: Any) -> None:
    """Remove prior generated JSON, Markdown, and CSV artifacts before a full run."""
    cleaned = 0
    for pattern in ("*.json", "*.md"):
        for artifact in paths.results_dir.glob(pattern):
            try:
                artifact.unlink()
                cleaned += 1
            except OSError as exc:
                log.warning("Failed to remove prior artifact %s: %s", artifact, exc)
    for table_file in paths.tables_dir.glob("*.csv"):
        try:
            table_file.unlink()
            cleaned += 1
        except OSError as exc:
            log.warning("Failed to remove prior table %s: %s", table_file, exc)
    log.info(
        "Pre-run clean slate purged %d prior artifacts in %s and %s",
        cleaned,
        paths.results_dir,
        paths.tables_dir,
    )


def print_timing_table(records: list[dict[str, Any]], log: Any) -> None:
    """Log a formatted execution summary table covering all attempted steps."""
    header = f"{'Stage':<15} | {'Step':<44} | {'Status':<6} | {'Time (s)':>8} | {'Exit':>4}"
    sep = "-" * len(header)
    lines = [
        "",
        "=" * len(header),
        "POLYGLOT MODERNIZATION PIPELINE SUMMARY",
        "=" * len(header),
        header,
        sep,
    ]
    for rec in records:
        lines.append(
            f"{rec['stage']:<15} | {rec['title'][:44]:<44} | "
            f"{rec['status']:<6} | {rec['elapsed_s']:>8.2f} | {rec['returncode']:>4}"
        )
    lines.extend([sep, "=" * len(header), ""])
    for line in lines:
        log.info("%s", line)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Track 2 Polyglot Modernization & Compiler Shields Pipeline Orchestrator",
    )
    parser.add_argument(
        "--stage",
        choices=["all", *STAGE_ORDER],
        default="all",
        help="Pipeline stage to execute (default: all).",
    )
    parser.add_argument(
        "--skip-clone",
        action="store_true",
        help="Pass --skip-clone to m00_clone_polyglot_tier2.py when running clone or all.",
    )
    parser.add_argument(
        "--fetch-existing",
        action="store_true",
        help="Pass --fetch-existing to m00_clone_polyglot_tier2.py when running clone or all.",
    )
    parser.add_argument(
        "--no-clean",
        action="store_true",
        help="Skip pre-run cleanup of results/*.json, results/*.md, and results/data_tables/*.csv when --stage all.",
    )
    args = parser.parse_args()

    paths = get_polyglot_paths()
    paths.ensure_dirs()
    log, ts_log = setup_verbose_logger(
        "run_polyglot_pipeline",
        paths.logs_dir,
        cumulative_filename="polyglot_execution.log",
    )
    log.info(
        "Polyglot Orchestrator started (stage=%s, skip_clone=%s, fetch_existing=%s, no_clean=%s)",
        args.stage,
        args.skip_clone,
        args.fetch_existing,
        args.no_clean,
    )
    log.info(
        "Resolved paths: polyglot_root=%s, scratch_dir=%s, tier2_clones_dir=%s, results_dir=%s, log=%s",
        paths.polyglot_root,
        paths.scratch_dir,
        paths.tier2_clones_dir,
        paths.results_dir,
        ts_log,
    )
    if paths.manifest_path.exists():
        log.info(
            "Manifest provenance: path=%s, sha256=%s",
            paths.manifest_path,
            compute_sha256(paths.manifest_path),
        )
    else:
        log.warning("Manifest file not yet present at %s", paths.manifest_path)

    if args.stage == "all" and not args.no_clean:
        clean_results(paths, log)

    stage_map = build_stage_steps(
        paths,
        skip_clone=args.skip_clone,
        fetch_existing=args.fetch_existing,
    )
    stages_to_run = list(STAGE_ORDER) if args.stage == "all" else [args.stage]

    env = dict(os.environ)
    existing_pp = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = (
        f"{paths.polyglot_root}{os.pathsep}{existing_pp}"
        if existing_pp
        else str(paths.polyglot_root)
    )

    records: list[dict[str, Any]] = []
    t_total_start = time.perf_counter()

    for stage_name in stages_to_run:
        for title, script_path, script_args in stage_map[stage_name]:
            if not script_path.exists():
                log.error(
                    "Missing required pipeline script for stage '%s': %s",
                    stage_name,
                    script_path,
                )
                records.append(
                    {
                        "stage": stage_name,
                        "title": title,
                        "status": "FAIL",
                        "elapsed_s": 0.0,
                        "returncode": 127,
                    }
                )
                print_timing_table(records, log)
                sys.exit(127)

            cmd = [sys.executable, str(script_path), *script_args]
            log.info(">>> [%s] RUNNING: %s (%s)", stage_name, title, " ".join(cmd))
            t0 = time.perf_counter()
            proc = subprocess.run(cmd, cwd=str(paths.polyglot_root), env=env)
            elapsed = time.perf_counter() - t0
            status = "PASS" if proc.returncode == 0 else "FAIL"
            records.append(
                {
                    "stage": stage_name,
                    "title": title,
                    "status": status,
                    "elapsed_s": elapsed,
                    "returncode": proc.returncode,
                }
            )
            if proc.returncode != 0:
                log.error(
                    "[FAIL] %s failed with exit code %d in %.2fs",
                    title,
                    proc.returncode,
                    elapsed,
                )
                print_timing_table(records, log)
                sys.exit(proc.returncode)
            log.info("[PASS] %s completed in %.2fs", title, elapsed)

    total_elapsed = time.perf_counter() - t_total_start
    print_timing_table(records, log)
    log.info(
        "Pipeline stage '%s' complete: %d/%d steps passed in %.2fs",
        args.stage,
        len(records),
        len(records),
        total_elapsed,
    )


if __name__ == "__main__":
    main()
