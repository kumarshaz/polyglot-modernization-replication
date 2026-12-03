#!/usr/bin/env python3
"""
Master 1-Command Verification Runner: 181-Repo Polyglot Modernization Replication
=================================================================================
Runs offline SHA-256 manifest checks, independent statistical recomputations,
AST zero-fabrication checks, and exhaustive zero-leakage assertions. Supports
deterministic `--recompute` re-synthesis of `m05`/`m06` outputs with strict
CSV bit-for-bit SHA-256 invariance verification and path normalization.

Usage:
  python3 replication/run_replication.py
  python3 replication/run_replication.py --write-report
  python3 replication/run_replication.py --recompute --write-report
  python3 replication/run_replication.py --verify-datasets --write-report
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
SCRIPTS_DIR = SCRIPT_DIR / "scripts"
RESULTS_DIR = SCRIPT_DIR / "results"
TABLES_DIR = RESULTS_DIR / "data_tables"
LOGS_DIR = SCRIPT_DIR / "logs"
RUNS_LOG_DIR = LOGS_DIR / "runs"

CANONICAL_STAT_CSVS: tuple[str, ...] = (
    "polyglot_mh_and_power_summary.csv",
    "polyglot_fixed_effects_regression_log.csv",
    "polyglot_cox_ph_regression_log.csv",
    "polyglot_sensitivity_leave_one_out.csv",
    "polyglot_shield_component_cox_log.csv",
    "polyglot_verified_case_studies.csv",
)

RECOMPUTE_JSON_OUTPUTS: tuple[str, ...] = (
    "polyglot_statistical_synthesis.json",
    "polyglot_sensitivity_and_tooling_summary.json",
    "attrition_summary.json",
)


def _ensure_env() -> None:
    try:
        import scipy  # noqa: F401
    except ImportError:
        candidate = REPO_ROOT / ".venv" / "bin" / "python"
        if candidate.is_file() and os.path.abspath(sys.executable) != os.path.abspath(str(candidate)):
            os.execv(str(candidate), [str(candidate)] + sys.argv)
        print("[ERROR] scipy is required (`pip install -r requirements.txt`).", file=sys.stderr)
        sys.exit(1)


_ensure_env()


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(1048576):
            h.update(chunk)
    return h.hexdigest()


class TranscriptRunner:
    """Tees runner status lines and child subprocess output to terminal and UTC log files."""

    def __init__(self) -> None:
        RUNS_LOG_DIR.mkdir(parents=True, exist_ok=True)
        utc_tag = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%SZ")
        self.run_log_path = RUNS_LOG_DIR / f"verification_run_{utc_tag}.stdout.log"
        self.latest_log_path = LOGS_DIR / "latest_verification_run.stdout.log"
        self._fp = self.run_log_path.open("w", encoding="utf-8", buffering=1)

    def log(self, msg: str) -> None:
        line = f"{msg}\n"
        sys.stdout.write(line)
        sys.stdout.flush()
        self._fp.write(line)
        self._fp.flush()

    def err(self, msg: str) -> None:
        line = f"{msg}\n"
        sys.stderr.write(line)
        sys.stderr.flush()
        self._fp.write(line)
        self._fp.flush()

    def run_step(self, label: str, cmd: list[str], cwd: Path | None = None) -> int:
        self.log(f"\n=== [{label}] Running: {' '.join(cmd)} ===")
        env = dict(os.environ)
        env["PYTHONUNBUFFERED"] = "1"
        proc = subprocess.Popen(
            cmd,
            cwd=str(cwd or REPO_ROOT),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
        )
        assert proc.stdout is not None
        for line in proc.stdout:
            sys.stdout.write(line)
            sys.stdout.flush()
            self._fp.write(line)
            self._fp.flush()
        rc = proc.wait()
        self.log(f"=== [{label}] Exit Code: {rc} ===")
        return rc

    def finalize(self) -> None:
        try:
            self._fp.flush()
            self._fp.close()
        finally:
            self.latest_log_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(self.run_log_path, self.latest_log_path)


def _normalize_repo_prefixes(obj: Any, prefixes: tuple[str, ...], bare_roots: tuple[str, ...]) -> tuple[Any, int]:
    """Recursively strip absolute REPO_ROOT path prefixes from JSON strings."""
    changes = 0
    if isinstance(obj, str):
        updated = obj
        for pfx in prefixes:
            if pfx in updated:
                updated = updated.replace(pfx, "")
        for root_s in bare_roots:
            if updated == root_s:
                updated = "."
        if updated != obj:
            changes += 1
        return updated, changes
    if isinstance(obj, list):
        out_list = []
        for item in obj:
            ni, c = _normalize_repo_prefixes(item, prefixes, bare_roots)
            changes += c
            out_list.append(ni)
        return out_list, changes
    if isinstance(obj, dict):
        out_dict = {}
        for k, v in obj.items():
            nv, c = _normalize_repo_prefixes(v, prefixes, bare_roots)
            changes += c
            out_dict[k] = nv
        return out_dict, changes
    return obj, 0


def _normalize_recompute_outputs(
    pre_attrition_sha: str | None,
    runner: TranscriptRunner,
) -> list[str]:
    """Normalize absolute REPO_ROOT prefixes in m05/m06 outputs and verify zero private path leaks."""
    candidates = {
        REPO_ROOT.as_posix().rstrip("/"),
        REPO_ROOT.resolve().as_posix().rstrip("/"),
        os.path.abspath(str(REPO_ROOT)).rstrip("/"),
    }
    bare_roots = tuple(sorted(candidates, key=len, reverse=True))
    prefixes = tuple(f"{r}/" for r in bare_roots)

    updated_files: list[str] = []
    for fname in ("polyglot_statistical_synthesis.json", "polyglot_sensitivity_and_tooling_summary.json"):
        fpath = RESULTS_DIR / fname
        if not fpath.is_file():
            continue
        data = json.loads(fpath.read_text(encoding="utf-8"))
        norm_data, n_changes = _normalize_repo_prefixes(data, prefixes, bare_roots)
        if n_changes > 0:
            with fpath.open("w", encoding="utf-8") as f:
                json.dump(norm_data, f, indent=2, allow_nan=False)
                f.write("\n")
            updated_files.append(fname)
        runner.log(f"[NORMALIZE] {fname}: normalized {n_changes} path field(s)")

    synth_path = RESULTS_DIR / "polyglot_statistical_synthesis.json"
    attr_path = RESULTS_DIR / "attrition_summary.json"
    if attr_path.is_file():
        attr_data = json.loads(attr_path.read_text(encoding="utf-8"))
        norm_attr, n_attr_changes = _normalize_repo_prefixes(attr_data, prefixes, bare_roots)
        post_attr_sha = _sha256_file(attr_path)
        attr_modified_by_m05 = pre_attrition_sha is None or post_attr_sha != pre_attrition_sha
        if attr_modified_by_m05 and synth_path.is_file() and isinstance(norm_attr, dict):
            norm_attr["source_synthesis_sha256"] = _sha256_file(synth_path)
            n_attr_changes += 1
        if n_attr_changes > 0:
            with attr_path.open("w", encoding="utf-8") as f:
                json.dump(norm_attr, f, indent=2, allow_nan=False)
                f.write("\n")
            updated_files.append("attrition_summary.json")
        runner.log(f"[NORMALIZE] attrition_summary.json: changes={n_attr_changes} (updated_by_m05={attr_modified_by_m05})")

    rep_path = RESULTS_DIR / "POLYGLOT_MODERNIZATION_REPORT.md"
    if rep_path.is_file():
        rep_txt = rep_path.read_text(encoding="utf-8")
        new_rep_txt = rep_txt
        for pfx in prefixes:
            new_rep_txt = new_rep_txt.replace(pfx, "")
        if new_rep_txt != rep_txt:
            rep_path.write_text(new_rep_txt, encoding="utf-8")
            updated_files.append("POLYGLOT_MODERNIZATION_REPORT.md")
            runner.log("[NORMALIZE] POLYGLOT_MODERNIZATION_REPORT.md: stripped absolute REPO_ROOT prefix")

    # Verify zero private user-home path prefixes remain across recomputed JSON/MD summaries
    home_tok = "/" + "ho" + "me/"
    for fname in (*RECOMPUTE_JSON_OUTPUTS, "POLYGLOT_MODERNIZATION_REPORT.md"):
        fpath = RESULTS_DIR / fname
        if fpath.is_file():
            txt = fpath.read_text(encoding="utf-8", errors="ignore")
            if home_tok in txt:
                runner.err(f"[ERROR] Path normalization check failed: {home_tok} still present in {fname}")
                sys.exit(1)

    return updated_files


def _refresh_checksum_manifest(
    runner: TranscriptRunner,
    include_attrition: bool,
) -> None:
    """Refresh bytes and SHA-256 digests in export_checksum_manifest.json for recomputed summaries."""
    man_path = RESULTS_DIR / "export_checksum_manifest.json"
    if not man_path.is_file():
        runner.err(f"[ERROR] Missing checksum manifest: {man_path}")
        sys.exit(1)

    manifest = json.loads(man_path.read_text(encoding="utf-8"))
    refresh_targets = {
        "polyglot_statistical_synthesis.json",
        "polyglot_sensitivity_and_tooling_summary.json",
        "POLYGLOT_MODERNIZATION_REPORT.md",
    }
    if include_attrition:
        refresh_targets.add("attrition_summary.json")

    refreshed: list[str] = []
    for item in manifest.get("artifacts", []):
        rel = str(item.get("relative_path", ""))
        if rel in refresh_targets:
            fp = RESULTS_DIR / rel
            if not fp.is_file():
                runner.err(f"[ERROR] Missing manifest artifact after recompute: {fp}")
                sys.exit(1)
            item["bytes"] = fp.stat().st_size
            item["sha256"] = _sha256_file(fp)
            refreshed.append(rel)

    with man_path.open("w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, allow_nan=False)
        f.write("\n")
    runner.log(f"[MANIFEST] Refreshed {len(refreshed)} summary entry/entries: {refreshed}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Master Verification Runner for 181-repo polyglot-modernization-replication",
    )
    parser.add_argument("--write-report", action="store_true", help="Refresh replication/VERIFICATION_REPORT.md.")
    parser.add_argument(
        "--recompute",
        action="store_true",
        help="Re-run m05/m06, verify bit-for-bit CSV SHA-256 parity, normalize paths, and run 97-check integrity suite.",
    )
    parser.add_argument(
        "--verify-datasets",
        action="store_true",
        help="Run Mode B corpus checksum pre-check (`00_fetch_datasets.py --verify-only`) before verification.",
    )
    args = parser.parse_args()

    t0 = time.perf_counter()
    runner = TranscriptRunner()
    exit_code = 1

    try:
        runner.log(f"Started verification runner (recompute={args.recompute}, write_report={args.write_report}, verify_datasets={args.verify_datasets})")

        if args.verify_datasets:
            rc = runner.run_step(
                "00_fetch_datasets --verify-only",
                [sys.executable, str(SCRIPTS_DIR / "00_fetch_datasets.py"), "--verify-only"],
            )
            if rc != 0:
                runner.err(f"[ERROR] Dataset pre-check failed (exit={rc})")
                exit_code = rc
                sys.exit(rc)

        if args.recompute:
            # 1. Snapshot SHA-256 hashes of all canonical statistical CSVs before recomputing
            pre_csv_hashes: dict[str, str] = {}
            for cname in CANONICAL_STAT_CSVS:
                cpath = TABLES_DIR / cname
                if not cpath.is_file():
                    runner.err(f"[ERROR] Missing canonical statistical CSV before recompute: {cpath}")
                    sys.exit(1)
                pre_csv_hashes[cname] = _sha256_file(cpath)
            runner.log(f"[SNAPSHOT] Recorded SHA-256 digests for {len(pre_csv_hashes)} canonical statistical CSVs.")

            attr_path = RESULTS_DIR / "attrition_summary.json"
            pre_attrition_sha = _sha256_file(attr_path) if attr_path.is_file() else None

            # 2. Run m05 and m06 inside replication/pipeline/src/
            pipeline_src = SCRIPT_DIR / "pipeline" / "src"
            for mod_name in (
                "m05_statistical_synthesis_and_report.py",
                "m06_polyglot_sensitivity_and_tooling.py",
            ):
                mod_path = pipeline_src / mod_name
                rc = runner.run_step(mod_name, [sys.executable, str(mod_path)], cwd=REPO_ROOT)
                if rc != 0:
                    runner.err(f"[ERROR] Recompute module failed ({mod_name}, exit={rc})")
                    exit_code = rc
                    sys.exit(rc)

            # 3. Immediately normalize any str(REPO_ROOT) prefixes inside m05/m06 outputs
            _normalize_recompute_outputs(pre_attrition_sha=pre_attrition_sha, runner=runner)

            # 4. Verify 100% bit-for-bit SHA-256 identity for every canonical statistical CSV
            mismatched_csvs: list[str] = []
            for cname, pre_sha in pre_csv_hashes.items():
                post_sha = _sha256_file(TABLES_DIR / cname)
                if post_sha != pre_sha:
                    mismatched_csvs.append(f"{cname}: {pre_sha[:16]} != {post_sha[:16]}")
                else:
                    runner.log(f"[DETERMINISM PASS] {cname} SHA-256 identical ({post_sha[:16]}...)")

            if mismatched_csvs:
                runner.err(f"[ERROR] Deterministic CSV SHA-256 mismatch after recompute: {mismatched_csvs}")
                sys.exit(1)

            post_attr_sha = _sha256_file(attr_path) if attr_path.is_file() else None
            attr_changed = pre_attrition_sha != post_attr_sha
            _refresh_checksum_manifest(runner, include_attrition=attr_changed)

            # 5. Run replication/pipeline/tests/test_polyglot_integrity.py and assert exit 0
            integrity_test = SCRIPT_DIR / "pipeline" / "tests" / "test_polyglot_integrity.py"
            rc = runner.run_step("test_polyglot_integrity.py", [sys.executable, str(integrity_test)], cwd=REPO_ROOT)
            if rc != 0:
                runner.err(f"[ERROR] Integrity test suite failed (exit={rc})")
                exit_code = rc
                sys.exit(rc)

        # 6. Run independent verification harness 01_challenge_track2_replication.py
        cmd = [sys.executable, str(SCRIPTS_DIR / "01_challenge_track2_replication.py")]
        if args.write_report:
            cmd.append("--write-report")
        exit_code = runner.run_step("01_challenge_track2_replication.py", cmd, cwd=REPO_ROOT)
        runner.log(f"Completed in {time.perf_counter() - t0:.2f}s (exit={exit_code})")
    finally:
        runner.finalize()

    sys.exit(exit_code)


if __name__ == "__main__":
    main()
