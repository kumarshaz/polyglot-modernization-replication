#!/usr/bin/env python3
"""
Step M03b: Stratified Bounded Line-Level `git blame` SZZ Calibration (Scope A)
========================================================================================
Implements Track 1 (`p18`) handoff calibration across the 4 primary target languages
(`Java`, `C#`, `Go`, `Rust`) x 2 author origins (`Coding_Agent`, `Human_Engineer`):

  - Deterministically samples (by SHA-256 digest — zero PRNG under Rule 9) up to
    30 file-level SZZ-positive, non-reverted 30d-uncensored PRs per language x origin cell
    (target N <= 240 across 8 strata), requiring valid `merged_at` and `merge_commit_sha`.
  - Extracts added/modified/deleted source paths for `merge_commit_sha` and U=0 parent-1
    old-file hunks for post-merge 30d SZZ fixing commits using `--diff-merges=first-parent`
    (zero divergent parent-2 merge leakage) plus C-quoted path unquoting.
  - Clamps blame line intervals against parent file line counts (`show <fix_sha>^:<path>`)
    so truncated/deleted hunks never trigger exit-128 `git blame -L` errors.
  - Executes strictly bounded `--filter=blob:none`-safe porcelain blame:
        git -C <bare_dir> -c credential.helper= -c gc.auto=0 blame \
            --first-parent --since=<merged_dt - 14d> -p -L <q_lo>,<q_hi> \
            <fix_sha>^ -- <filepath>
    If `merge_commit_sha` sits on a side branch rolled into a blamed `--first-parent`
    merge commit (`git merge-base --is-ancestor`), refines that bounded `-L` window with
    `git blame --since=<merged_dt - 14d>` (never unbounded) so branch PRs in repos like
    `hmislk/hmis` are attributed accurately.

Outputs:
  - `paths.tables_dir / "polyglot_line_blame_calibration_ledger.csv"`
  - `paths.results_dir / "polyglot_line_blame_calibration_summary.json"`
"""

from __future__ import annotations

import argparse
import csv
import datetime
import hashlib
import inspect
import json
import math
import os
import re
import subprocess
import sys
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import numpy as np

_POLYGLOT_ROOT = Path(__file__).resolve().parents[1]
if str(_POLYGLOT_ROOT) in sys.path:
    sys.path.remove(str(_POLYGLOT_ROOT))
sys.path.insert(0, str(_POLYGLOT_ROOT))

from config.paths import PolyglotPathConfig, get_polyglot_paths, resolve_tier2_bare_dir
from src.utils.attrition_utils import make_attrition_record
from src.utils.stats_helpers import (
    compute_sha256,
    fisher_exact_2x2,
    fit_fixed_effects_logistic_regression,
    setup_verbose_logger,
    two_prop_z_test,
    wilson_ci,
    write_csv_strict,
)

TARGET_LANGUAGES: tuple[str, ...] = ("Java", "C#", "Go", "Rust")
COHORT_ORDER: tuple[str, ...] = ("Coding_Agent", "Human_Engineer")
NON_APPLICATION_DOCS_REPOS: frozenset[str] = frozenset(
    {
        "dotnet/dotnet-api-docs",
        "microsoft/generative-ai-for-beginners-dotnet",
    }
)
DEFAULT_SAMPLE_PER_CELL = 30
PROXIMITY_RADIUS = 5
LOOKBACK_SINCE_DAYS = 14
AUTHOR_DENSITY_DAYS = 30
MAX_FIX_SHAS_PER_PR = 3
MAX_HUNKS_PER_FIX = 16
_Z_975 = 1.959963984540054

TEST_PATH_RE = re.compile(
    r"(^|/)(tests?|__tests__|spec|specs)/|(_test\.|\.test\.|\.spec\.|Tests?\.java|Tests?\.cs)",
    re.I,
)
_HUNK_HEADER_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
_BLAME_LINE_RE = re.compile(r"^([0-9a-f]{40})\s+\d+\s+(\d+)(?:\s+\d+)?$")
_SHORT_TZ_RE = re.compile(r"([+-]\d{2})$")
_OCTAL_ESC_RE = re.compile(rb"\\([0-7]{3})")

BLAME_LEDGER_FIELDS: list[str] = [
    "repo_full_name",
    "repo_language",
    "language_regime",
    "pr_number",
    "pr_url",
    "author_origin",
    "merge_commit_sha",
    "matched_fix_sha",
    "merged_at",
    "blame_since_bound",
    "blame_resolution_mode",
    "szz_fix_shas_checked",
    "overlapping_src_files",
    "hunks_blamed",
    "strict_line_hit",
    "proximity_5_hit",
    "file_only_fp",
    "strict_matched_lines",
    "proximity_matched_lines",
    "audit_status",
    "elapsed_ms",
    "overlapping_file_max_loc",
    "overlapping_file_mean_loc",
    "file_authors_30d",
]


def _anonymous_git_env() -> dict[str, str]:
    """Enforce non-interactive, zero-credential, zero-auto-gc git execution."""
    return {
        **os.environ,
        "GIT_TERMINAL_PROMPT": "0",
        "GCM_INTERACTIVE": "never",
        "GIT_CONFIG_COUNT": "1",
        "GIT_CONFIG_KEY_0": "gc.auto",
        "GIT_CONFIG_VALUE_0": "0",
    }


def _parse_iso_utc(ts_str: str) -> datetime.datetime | None:
    s = (ts_str or "").strip()
    if not s:
        return None
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    elif _SHORT_TZ_RE.search(s):
        s = s + ":00"
    try:
        dt = datetime.datetime.fromisoformat(s)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.timezone.utc)
    return dt.astimezone(datetime.timezone.utc)


def _deterministic_sample_key(row: dict[str, str]) -> tuple[str, str, int]:
    token = f"{row.get('repo_lower', '')}:{row.get('pr_number', '')}:{row.get('merge_commit_sha', '')}"
    digest = hashlib.sha256(token.encode("utf-8")).hexdigest()
    return (digest, row.get("repo_lower", ""), int(float(row.get("pr_number", "0") or 0)))


def _select_repo_balanced_sample(
    eligible_rows: list[dict[str, str]],
    sample_cap: int,
    salt: str = "",
) -> list[dict[str, str]]:
    """
    Deterministic round-robin repo-balanced SHA-256 sampler preventing single-repo capture.
    Groups eligible PRs by `repo_lower`, sorts repos deterministically by SHA-256 digest
    and PRs within each repo by `_deterministic_sample_key`, then takes `k=1` per repo
    round-robin until `sample_cap` is reached.
    """
    if sample_cap <= 0 or not eligible_rows:
        return []

    by_repo: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in eligible_rows:
        rlow = (row.get("repo_lower") or row.get("repo_full_name") or "").strip().lower()
        by_repo[rlow].append(row)

    for rlow in by_repo:
        by_repo[rlow].sort(key=_deterministic_sample_key)

    ordered_repos = sorted(
        by_repo.keys(),
        key=lambda rlow: (
            hashlib.sha256(f"{salt}|{rlow}".encode("utf-8")).hexdigest(),
            rlow,
        ),
    )

    chosen: list[dict[str, str]] = []
    round_idx = 0
    while len(chosen) < sample_cap:
        added_in_round = False
        for rlow in ordered_repos:
            bucket = by_repo[rlow]
            if round_idx < len(bucket):
                chosen.append(bucket[round_idx])
                added_in_round = True
                if len(chosen) >= sample_cap:
                    break
        if not added_in_round:
            break
        round_idx += 1

    return chosen


def _unquote_git_path(raw_path: str) -> str:
    """Decode C-style git path quoting (octal UTF-8 escapes and backslash escapes)."""
    s = raw_path.strip()
    if len(s) >= 2 and s[0] == '"' and s[-1] == '"':
        inner = s[1:-1].encode("latin-1", errors="replace")
        inner = _OCTAL_ESC_RE.sub(lambda m: bytes([int(m.group(1), 8)]), inner)
        inner = (
            inner.replace(b"\\\\", b"\\")
            .replace(b'\\"', b'"')
            .replace(b"\\t", b"\t")
            .replace(b"\\n", b"\n")
        )
        s = inner.decode("utf-8", errors="replace")
    return s.replace("\\", "/")


def _parse_diff_header_path(raw_tail: str, prefix_char: str) -> str:
    """Parse `--- a/...` or `+++ b/...` line tails including C-quoted paths and `/dev/null`."""
    tail = raw_tail.strip()
    if tail == "/dev/null":
        return "/dev/null"
    unquoted = _unquote_git_path(tail)
    prefix = f"{prefix_char}/"
    if unquoted.startswith(prefix):
        return unquoted[2:]
    return unquoted


def _parse_u0_touched_src_files(diff_text: str) -> set[str]:
    """Extract non-test source paths modified, added, or deleted by `merge_commit_sha`."""
    files: set[str] = set()
    pending_old = ""
    for line in diff_text.splitlines():
        if line.startswith("--- "):
            p_old = _parse_diff_header_path(line[4:], "a")
            pending_old = "" if p_old == "/dev/null" else p_old
        elif line.startswith("+++ "):
            p_new = _parse_diff_header_path(line[4:], "b")
            chosen = pending_old if p_new == "/dev/null" else p_new
            if chosen and not TEST_PATH_RE.search(chosen):
                files.add(chosen)
            pending_old = ""
    return files


def _parse_u0_old_hunks(diff_text: str, candidate_files: set[str]) -> list[tuple[str, int, int, int, int]]:
    """
    Parse U=0 old-file line intervals per overlapping non-test source file in `<fix_sha>^`.
    Supports standard modifications, pure insertions (`old_count == 0`), and file deletions.
    Returns `(rel_path, strict_lo, strict_hi, prox_lo, prox_hi)`.
    """
    hunks: list[tuple[str, int, int, int, int]] = []
    pending_old = ""
    cur_file = ""
    for raw in diff_text.splitlines():
        if raw.startswith("--- "):
            p_old = _parse_diff_header_path(raw[4:], "a")
            pending_old = "" if p_old == "/dev/null" else p_old
            continue
        if raw.startswith("+++ "):
            p_new = _parse_diff_header_path(raw[4:], "b")
            cur_file = pending_old if p_new == "/dev/null" else p_new
            pending_old = ""
            continue
        if not cur_file or cur_file not in candidate_files:
            continue
        if not raw.startswith("@@ "):
            continue
        m = _HUNK_HEADER_RE.match(raw)
        if not m:
            continue
        old_start = int(m.group(1))
        old_count = int(m.group(2)) if m.group(2) is not None else 1
        if old_start <= 0 and old_count == 0:
            # Brand-new file created in the bugfix commit has no prior PR lines to blame.
            continue
        if old_count > 0:
            s_lo = max(1, old_start)
            s_hi = s_lo + old_count - 1
        else:
            # Pure insertion in bugfix commit: check immediate anchor lines around `old_start`.
            s_lo = max(1, old_start)
            s_hi = s_lo + 1
        p_lo = max(1, s_lo - PROXIMITY_RADIUS)
        p_hi = s_hi + PROXIMITY_RADIUS
        hunks.append((cur_file, s_lo, s_hi, p_lo, p_hi))
    return hunks


def _merge_overlapping_intervals(intervals: list[tuple[int, int]]) -> list[tuple[int, int]]:
    if not intervals:
        return []
    ordered = sorted(intervals)
    merged = [ordered[0]]
    for lo, hi in ordered[1:]:
        p_lo, p_hi = merged[-1]
        if lo <= p_hi + 1:
            merged[-1] = (p_lo, max(p_hi, hi))
        else:
            merged.append((lo, hi))
    return merged


def _run_git_text(bare_dir: Path, args: list[str], timeout_s: int, env: dict[str, str]) -> tuple[int, str, str]:
    try:
        proc = subprocess.run(
            ["git", "-C", str(bare_dir), "-c", "credential.helper=", "-c", "gc.auto=0", *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_s,
            check=False,
            env=env,
        )
        return proc.returncode, proc.stdout, proc.stderr
    except subprocess.TimeoutExpired:
        return -1, "", f"timeout_{timeout_s}s"
    except Exception as exc:
        return -1, "", str(exc)


def _get_parent_file_line_count(
    bare_dir: Path,
    fix_sha: str,
    rel_path: str,
    env: dict[str, str],
    cache: dict[tuple[str, str], int],
) -> int:
    """Return total lines in `<fix_sha>^:<rel_path>` (`0` if missing/binary) to avoid `-L` EOF errors."""
    key = (fix_sha, rel_path)
    if key in cache:
        return cache[key]
    try:
        proc = subprocess.run(
            ["git", "-C", str(bare_dir), "-c", "credential.helper=", "-c", "gc.auto=0", "show", f"{fix_sha}^:{rel_path}"],
            capture_output=True,
            timeout=20,
            check=False,
            env=env,
        )
        if proc.returncode != 0 or not proc.stdout:
            cache[key] = 0
            return 0
        # Count physical lines via b"\n" semantics matching git-blame line numbering.
        lines = proc.stdout.splitlines()
        cnt = len(lines)
        cache[key] = cnt
        return cnt
    except Exception:
        cache[key] = 0
        return 0


def _merge_contains_commit(
    bare_dir: Path,
    candidate_ancestor: str,
    blamed_sha: str,
    env: dict[str, str],
    ancestor_cache: dict[tuple[str, str], bool],
) -> bool:
    """Return True only if `blamed_sha` is a multi-parent merge commit containing `candidate_ancestor`."""
    key = (candidate_ancestor, blamed_sha)
    if key in ancestor_cache:
        return ancestor_cache[key]
    rc_p, out_p, _ = _run_git_text(bare_dir, ["rev-list", "--parents", "-n", "1", blamed_sha], 10, env)
    if rc_p != 0 or len(out_p.strip().split()) < 3:
        ancestor_cache[key] = False
        return False
    rc_a, _, _ = _run_git_text(bare_dir, ["merge-base", "--is-ancestor", candidate_ancestor, blamed_sha], 10, env)
    res = rc_a == 0
    ancestor_cache[key] = res
    return res


def _parse_blame_porcelain(
    bl_out: str,
    target_sha: str,
    strict_ranges: list[tuple[int, int]],
) -> tuple[int, int, set[str]]:
    """Extract strict/prox hits matching `target_sha` plus distinct non-matching blamed SHAs."""
    fix_strict = 0
    fix_prox = 0
    other_shas: set[str] = set()
    for b_line in bl_out.splitlines():
        m_bl = _BLAME_LINE_RE.match(b_line)
        if not m_bl:
            continue
        blamed_sha = m_bl.group(1).lower()
        line_no = int(m_bl.group(2))
        if blamed_sha == target_sha:
            fix_prox += 1
            if any(s_lo <= line_no <= s_hi for s_lo, s_hi in strict_ranges):
                fix_strict += 1
        else:
            other_shas.add(blamed_sha)
    return fix_strict, fix_prox, other_shas


def _audit_single_pr(
    row: dict[str, str],
    bare_dir: Path,
) -> dict[str, Any]:
    """Run bounded `--since` line-level blame audit on one sampled SZZ PR."""
    t0 = time.perf_counter()
    env = _anonymous_git_env()

    merge_sha = (row.get("merge_commit_sha") or "").strip().lower()
    merged_at = (row.get("merged_at") or "").strip()
    merged_dt = _parse_iso_utc(merged_at)
    if merged_dt is None or not merge_sha:
        return {
            "repo_full_name": row["repo_full_name"],
            "repo_language": row["repo_language"],
            "language_regime": row["language_regime"],
            "pr_number": int(float(row["pr_number"])),
            "pr_url": row["pr_url"],
            "author_origin": row["author_origin"],
            "merge_commit_sha": merge_sha,
            "matched_fix_sha": (row.get("first_szz_fix_sha") or "").strip(),
            "merged_at": merged_at,
            "blame_since_bound": "",
            "blame_resolution_mode": "invalid_input",
            "szz_fix_shas_checked": 0,
            "overlapping_src_files": 0,
            "hunks_blamed": 0,
            "strict_line_hit": 0,
            "proximity_5_hit": 0,
            "file_only_fp": 1,
            "strict_matched_lines": 0,
            "proximity_matched_lines": 0,
            "audit_status": "missing_timestamp_or_sha",
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
            "overlapping_file_max_loc": 0,
            "overlapping_file_mean_loc": 0.0,
            "file_authors_30d": 0,
        }

    since_bound = (merged_dt - datetime.timedelta(days=LOOKBACK_SINCE_DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")

    fix_candidates: list[str] = []
    first_sha = (row.get("first_szz_fix_sha") or "").strip().lower()
    if first_sha:
        fix_candidates.append(first_sha)
    for tok in re.split(r"[;,\s]+", (row.get("fixing_commit_shas") or "").strip()):
        cand = tok.strip().lower()
        if cand and cand not in fix_candidates:
            fix_candidates.append(cand)
        if len(fix_candidates) >= MAX_FIX_SHAS_PER_PR:
            break

    # Strictly `--diff-merges=first-parent` so merge PRs never leak parent-2 mainline divergence.
    rc_pr, pr_diff, _ = _run_git_text(
        bare_dir,
        ["-c", "diff.renames=false", "show", "--diff-merges=first-parent", "--no-renames", "-U0", "--format=", merge_sha],
        timeout_s=30,
        env=env,
    )
    pr_src_files = _parse_u0_touched_src_files(pr_diff) if rc_pr == 0 else set()

    strict_lines_hit = 0
    prox_lines_hit = 0
    hunks_blamed = 0
    overlap_files_seen: set[str] = set()
    overlap_file_locs: dict[str, int] = {}
    matched_fix_sha = first_sha or (fix_candidates[0] if fix_candidates else "")
    blame_errors = 0 if rc_pr == 0 else 1
    shas_checked = 0
    resolution_modes: set[str] = set()
    line_count_cache: dict[tuple[str, str], int] = {}
    ancestor_cache: dict[tuple[str, str], bool] = {}

    for fix_sha in fix_candidates:
        shas_checked += 1
        rc_fx, fx_diff, _ = _run_git_text(
            bare_dir,
            ["-c", "diff.renames=false", "show", "--diff-merges=first-parent", "--no-renames", "-U0", "--format=", fix_sha],
            timeout_s=30,
            env=env,
        )
        if rc_fx != 0:
            blame_errors += 1
            continue
        if not fx_diff or not pr_src_files:
            continue

        fx_src_files = _parse_u0_touched_src_files(fx_diff)
        shared_files = pr_src_files & fx_src_files
        if not shared_files:
            continue
        overlap_files_seen |= shared_files
        raw_hunks = _parse_u0_old_hunks(fx_diff, shared_files)[:MAX_HUNKS_PER_FIX]
        if not raw_hunks:
            continue

        strict_by_file: dict[str, list[tuple[int, int]]] = defaultdict(list)
        prox_by_file: dict[str, list[tuple[int, int]]] = defaultdict(list)
        for rel, s_lo, s_hi, p_lo, p_hi in raw_hunks:
            strict_by_file[rel].append((s_lo, s_hi))
            prox_by_file[rel].append((p_lo, p_hi))

        for rel_path, prox_list in prox_by_file.items():
            strict_ranges = strict_by_file[rel_path]
            max_lines = _get_parent_file_line_count(bare_dir, fix_sha, rel_path, env, line_count_cache)
            if max_lines > 0:
                overlap_file_locs[rel_path] = max(overlap_file_locs.get(rel_path, 0), max_lines)
            if max_lines <= 0:
                continue

            for raw_lo, raw_hi in _merge_overlapping_intervals(prox_list):
                q_lo = max(1, raw_lo)
                q_hi = min(raw_hi, max_lines)
                if q_lo > q_hi:
                    continue
                hunks_blamed += 1

                rc_bl, bl_out, _ = _run_git_text(
                    bare_dir,
                    [
                        "blame",
                        "--first-parent",
                        f"--since={since_bound}",
                        "-p",
                        f"-L{q_lo},{q_hi}",
                        f"{fix_sha}^",
                        "--",
                        rel_path,
                    ],
                    timeout_s=20,
                    env=env,
                )
                if rc_bl != 0:
                    blame_errors += 1
                    continue

                fix_strict, fix_prox, other_shas = _parse_blame_porcelain(bl_out, merge_sha, strict_ranges)
                if fix_prox > 0:
                    resolution_modes.add("first_parent_direct")
                else:
                    # If `--first-parent` blamed an integration merge commit whose ancestry contains `merge_sha`,
                    # re-query the identical bounded `--since` + `-L` window without `--first-parent`.
                    checked_anc = 0
                    contains_side = False
                    for other_sha in sorted(other_shas):
                        checked_anc += 1
                        if checked_anc > 5:
                            break
                        if _merge_contains_commit(bare_dir, merge_sha, other_sha, env, ancestor_cache):
                            contains_side = True
                            break
                    if contains_side:
                        rc_sb, sb_out, _ = _run_git_text(
                            bare_dir,
                            [
                                "blame",
                                f"--since={since_bound}",
                                "-p",
                                f"-L{q_lo},{q_hi}",
                                f"{fix_sha}^",
                                "--",
                                rel_path,
                            ],
                            timeout_s=20,
                            env=env,
                        )
                        if rc_sb == 0:
                            sb_strict, sb_prox, _ = _parse_blame_porcelain(sb_out, merge_sha, strict_ranges)
                            if sb_prox > 0:
                                fix_strict, fix_prox = sb_strict, sb_prox
                                resolution_modes.add("side_branch_bounded")

                if fix_prox > 0:
                    prox_lines_hit += fix_prox
                    matched_fix_sha = fix_sha
                if fix_strict > 0:
                    strict_lines_hit += fix_strict

        if strict_lines_hit > 0:
            break

    # Ensure LOC covers any overlapping source file not already in `overlap_file_locs`
    if overlap_files_seen and matched_fix_sha:
        for rel_path in sorted(overlap_files_seen):
            if rel_path not in overlap_file_locs:
                loc = _get_parent_file_line_count(bare_dir, matched_fix_sha, rel_path, env, line_count_cache)
                if loc > 0:
                    overlap_file_locs[rel_path] = loc

    if overlap_file_locs:
        loc_vals = list(overlap_file_locs.values())
        overlapping_file_max_loc = int(max(loc_vals))
        overlapping_file_mean_loc = round(sum(loc_vals) / len(loc_vals), 2)
    else:
        overlapping_file_max_loc = 0
        overlapping_file_mean_loc = 0.0

    file_authors_30d = 0
    if overlap_files_seen:
        author_since = (merged_dt - datetime.timedelta(days=AUTHOR_DENSITY_DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")
        author_until = (merged_dt - datetime.timedelta(seconds=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
        rc_au, out_au, _ = _run_git_text(
            bare_dir,
            [
                "log",
                "--format=%ae",
                f"--since={author_since}",
                f"--until={author_until}",
                "--",
                *sorted(overlap_files_seen),
            ],
            timeout_s=20,
            env=env,
        )
        if rc_au == 0:
            file_authors_30d = len(
                {ln.strip().lower() for ln in out_au.splitlines() if ln.strip()}
            )

    strict_hit = 1 if strict_lines_hit > 0 else 0
    prox_hit = 1 if (strict_hit == 1 or prox_lines_hit > 0) else 0
    file_only_fp = 0 if prox_hit == 1 else 1
    res_mode_str = ";".join(sorted(resolution_modes)) if resolution_modes else "file_only_no_line_match"

    if hunks_blamed > 0 and blame_errors == 0:
        status = "completed"
    elif hunks_blamed > 0:
        status = "completed_partial_blame_err"
    elif blame_errors > 0:
        status = "blame_error"
    else:
        status = "no_overlapping_src_hunk"

    return {
        "repo_full_name": row["repo_full_name"],
        "repo_language": row["repo_language"],
        "language_regime": row["language_regime"],
        "pr_number": int(float(row["pr_number"])),
        "pr_url": row["pr_url"],
        "author_origin": row["author_origin"],
        "merge_commit_sha": merge_sha,
        "matched_fix_sha": matched_fix_sha,
        "merged_at": merged_at,
        "blame_since_bound": since_bound,
        "blame_resolution_mode": res_mode_str,
        "szz_fix_shas_checked": shas_checked,
        "overlapping_src_files": len(overlap_files_seen),
        "hunks_blamed": hunks_blamed,
        "strict_line_hit": strict_hit,
        "proximity_5_hit": prox_hit,
        "file_only_fp": file_only_fp,
        "strict_matched_lines": strict_lines_hit,
        "proximity_matched_lines": prox_lines_hit,
        "audit_status": status,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        "overlapping_file_max_loc": overlapping_file_max_loc,
        "overlapping_file_mean_loc": overlapping_file_mean_loc,
        "file_authors_30d": file_authors_30d,
    }


def _norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def _safe_float(val: Any, default: float = 0.0) -> float:
    if val is None or val == "":
        return default
    try:
        out = float(val)
        return out if math.isfinite(out) else default
    except (TypeError, ValueError):
        return default


def _summarize_calibration_slice(slice_rows: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(slice_rows)
    if n == 0:
        return {
            "n_audited": 0,
            "n_repos": 0,
            "strict_hit_k": 0,
            "strict_hit_pct": 0.0,
            "strict_ci95_low_pct": 0.0,
            "strict_ci95_high_pct": 0.0,
            "proximity_5_hit_k": 0,
            "proximity_5_hit_pct": 0.0,
            "proximity_5_ci95_low_pct": 0.0,
            "proximity_5_ci95_high_pct": 0.0,
            "file_only_fp_k": 0,
            "file_only_fp_pct": 0.0,
            "file_only_fp_ci95_low_pct": 0.0,
            "file_only_fp_ci95_high_pct": 0.0,
            "mean_overlapping_file_mean_loc": 0.0,
            "mean_overlapping_file_max_loc": 0.0,
            "mean_file_authors_30d": 0.0,
        }
    strict_k = sum(int(r["strict_line_hit"]) for r in slice_rows)
    prox_k = sum(int(r["proximity_5_hit"]) for r in slice_rows)
    fp_k = sum(int(r["file_only_fp"]) for r in slice_rows)
    s_lo, s_hi = wilson_ci(strict_k, n)
    p_lo, p_hi = wilson_ci(prox_k, n)
    f_lo, f_hi = wilson_ci(fp_k, n)
    n_repos = len({str(r.get("repo_full_name", "")).strip().lower() for r in slice_rows if r.get("repo_full_name")})
    mean_loc_avg = round(
        sum(_safe_float(r.get("overlapping_file_mean_loc"), 0.0) for r in slice_rows) / n,
        2,
    )
    max_loc_avg = round(
        sum(_safe_float(r.get("overlapping_file_max_loc"), 0.0) for r in slice_rows) / n,
        2,
    )
    authors_avg = round(
        sum(_safe_float(r.get("file_authors_30d"), 0.0) for r in slice_rows) / n,
        2,
    )
    return {
        "n_audited": n,
        "n_repos": n_repos,
        "strict_hit_k": strict_k,
        "strict_hit_pct": round(100.0 * strict_k / n, 2),
        "strict_ci95_low_pct": round(100.0 * s_lo, 2),
        "strict_ci95_high_pct": round(100.0 * s_hi, 2),
        "proximity_5_hit_k": prox_k,
        "proximity_5_hit_pct": round(100.0 * prox_k / n, 2),
        "proximity_5_ci95_low_pct": round(100.0 * p_lo, 2),
        "proximity_5_ci95_high_pct": round(100.0 * p_hi, 2),
        "file_only_fp_k": fp_k,
        "file_only_fp_pct": round(100.0 * fp_k / n, 2),
        "file_only_fp_ci95_low_pct": round(100.0 * f_lo, 2),
        "file_only_fp_ci95_high_pct": round(100.0 * f_hi, 2),
        "mean_overlapping_file_mean_loc": mean_loc_avg,
        "mean_overlapping_file_max_loc": max_loc_avg,
        "mean_file_authors_30d": authors_avg,
    }


def _apply_repo_clustered_sandwich_se(
    fit: dict[str, Any],
    X_cov: np.ndarray,
    y: np.ndarray,
    cluster_ids: list[str],
    cov_ridge: float = 1e-6,
) -> dict[str, Any]:
    """
    Compute Liang-Zeger repository-clustered sandwich standard errors on a converged
    pooled MLE logistic regression when `fit_fixed_effects_logistic_regression` does not
    natively accept `cluster_ids`.
    """
    coefs = fit.get("coefficients") or []
    if not fit.get("converged") or not coefs:
        return fit

    n, p_cov = X_cov.shape
    X_design = np.column_stack([np.ones(n, dtype=np.float64), X_cov.astype(np.float64)])
    k = X_design.shape[1]
    if len(coefs) != k or n <= k:
        return fit

    pen_diag = np.zeros(k, dtype=np.float64)
    pen_diag[1 : 1 + p_cov] = cov_ridge
    pen = np.diag(pen_diag)

    beta = np.asarray([float(c["coef"]) for c in coefs], dtype=np.float64)
    # Polish Newton steps from rounded 5-dp coefs to machine precision
    for _ in range(10):
        eta = np.clip(X_design @ beta, -25.0, 25.0)
        mu = 1.0 / (1.0 + np.exp(-eta))
        w = np.clip(mu * (1.0 - mu), 1e-9, 0.25)
        grad = X_design.T @ (y - mu) - (pen @ beta)
        H = (X_design.T * w) @ X_design + pen
        try:
            step = np.linalg.solve(H, grad)
        except np.linalg.LinAlgError:
            step = np.linalg.lstsq(H + np.eye(k) * 1e-6, grad, rcond=None)[0]
        beta = beta + step
        if float(np.max(np.abs(step))) < 1e-10:
            break

    eta = np.clip(X_design @ beta, -25.0, 25.0)
    mu = 1.0 / (1.0 + np.exp(-eta))
    w = np.clip(mu * (1.0 - mu), 1e-9, 0.25)
    H = (X_design.T * w) @ X_design + pen
    bread = np.linalg.pinv(H)

    scores = X_design * (y[:, None] - mu[:, None])
    cluster_map: dict[str, list[int]] = defaultdict(list)
    for idx, cid in enumerate(cluster_ids):
        cluster_map[str(cid)].append(idx)

    g_cnt = len(cluster_map)
    meat = np.zeros((k, k), dtype=np.float64)
    for idxs in cluster_map.values():
        u_g = np.sum(scores[idxs], axis=0)
        meat += np.outer(u_g, u_g)

    dof_scale = (g_cnt / (g_cnt - 1.0)) * ((n - 1.0) / max(1.0, float(n - k))) if g_cnt > 1 else 1.0
    v_cl = dof_scale * (bread @ meat @ bread)
    se_cl = np.sqrt(np.maximum(1e-18, np.diag(v_cl)))

    updated_coefs: list[dict[str, Any]] = []
    for idx, c in enumerate(coefs):
        b = float(beta[idx])
        s = float(se_cl[idx])
        z = b / s if s > 0 else 0.0
        pv = 2.0 * (1.0 - _norm_cdf(abs(z)))
        or_val = math.exp(min(30.0, max(-30.0, b)))
        ci_lo = math.exp(min(30.0, max(-30.0, b - _Z_975 * s)))
        ci_hi = math.exp(min(30.0, max(-30.0, b + _Z_975 * s)))
        updated_coefs.append(
            {
                **c,
                "naive_se": c.get("se"),
                "naive_p_value": c.get("p_value"),
                "coef": round(b, 5),
                "se": round(s, 5),
                "z_stat": round(z, 3),
                "p_value": float(pv),
                "odds_ratio": round(or_val, 4),
                "or_ci95_low": round(ci_lo, 4),
                "or_ci95_high": round(ci_hi, 4),
            }
        )

    out = dict(fit)
    out["coefficients"] = updated_coefs
    out["n_clusters"] = g_cnt
    out["se_type"] = "repo_clustered_liang_zeger"
    return out


def _fit_parnas_confounder_logit(
    rows: list[dict[str, Any]],
    scope_label: str,
) -> dict[str, Any]:
    """
    Fit repo-clustered pooled logistic regression testing whether Managed_OO file-only
    co-churn noise persists after controlling for file length and concurrent 30d authors:
      `file_only_fp ~ is_managed_oo + is_coding_agent + log1p(file_loc) + log1p(file_authors_30d)`.
    Gracefully passes `cluster_ids` when supported by `stats_helpers` or applies local
    Liang-Zeger cluster-robust sandwich standard errors.
    """
    cov_names = [
        "is_managed_oo",
        "is_coding_agent",
        "log1p_file_loc",
        "log1p_file_authors_30d",
    ]
    if len(rows) < 20:
        return {
            "scope": scope_label,
            "outcome": "file_only_fp",
            "formula": "file_only_fp ~ is_managed_oo + is_coding_agent + log1p(file_loc) + log1p(file_authors_30d)",
            "n_obs": len(rows),
            "n_clusters": 0,
            "converged": False,
            "coefficients": [],
        }

    X_rows: list[list[float]] = []
    y_vals: list[float] = []
    cluster_ids: list[str] = []
    for r in rows:
        is_moo = 1.0 if (
            str(r.get("language_regime") or "").strip() == "Managed_OO"
            or str(r.get("repo_language") or "").strip() in ("Java", "C#")
        ) else 0.0
        is_ag = 1.0 if str(r.get("author_origin") or "").strip() == "Coding_Agent" else 0.0
        loc_val = _safe_float(r.get("overlapping_file_mean_loc"), 0.0)
        if loc_val <= 0.0:
            loc_val = _safe_float(r.get("overlapping_file_max_loc"), 0.0)
        au_val = _safe_float(r.get("file_authors_30d"), 0.0)
        X_rows.append([is_moo, is_ag, math.log1p(max(0.0, loc_val)), math.log1p(max(0.0, au_val))])
        y_vals.append(float(int(r["file_only_fp"])))
        cluster_ids.append(str(r["repo_full_name"]).strip().lower())

    X_mat = np.asarray(X_rows, dtype=np.float64)
    y_vec = np.asarray(y_vals, dtype=np.float64)

    sig = inspect.signature(fit_fixed_effects_logistic_regression)
    if "cluster_ids" in sig.parameters:
        fit = fit_fixed_effects_logistic_regression(
            X_mat,
            y_vec,
            cov_names,
            repo_ids=None,
            cluster_ids=cluster_ids,
        )
        fit = dict(fit)
        fit.setdefault("n_clusters", len(set(cluster_ids)))
        fit.setdefault("se_type", "stats_helpers_cluster_ids")
    else:
        fit = fit_fixed_effects_logistic_regression(
            X_mat,
            y_vec,
            cov_names,
            repo_ids=None,
        )
        fit = _apply_repo_clustered_sandwich_se(fit, X_mat, y_vec, cluster_ids)

    fit["scope"] = scope_label
    fit["outcome"] = "file_only_fp"
    fit["formula"] = "file_only_fp ~ is_managed_oo + is_coding_agent + log1p(file_loc) + log1p(file_authors_30d)"
    return fit


def run_m03b(
    paths: PolyglotPathConfig | None = None,
    sample_per_cell: int = DEFAULT_SAMPLE_PER_CELL,
    workers: int = 8,
) -> dict[str, Any]:
    """Execute repo-balanced stratified bounded line-level `git blame` SZZ calibration."""
    resolved = paths if paths is not None else get_polyglot_paths()
    resolved.ensure_dirs()

    log, ts_log = setup_verbose_logger(
        "m03b_polyglot_line_blame_calibration",
        resolved.logs_dir,
        cumulative_filename="polyglot_execution.log",
    )
    t_start = time.time()
    log.info(
        "M03b Bounded Line-Level git blame Calibration started (sample_per_cell=%d, workers=%d, ts_log=%s)",
        sample_per_cell,
        workers,
        ts_log,
    )

    ledger_path = resolved.tables_dir / "polyglot_szz_pr_ledger.csv"
    if not ledger_path.exists():
        raise FileNotFoundError(f"Missing required M02 ledger: {ledger_path}")
    ledger_sha = compute_sha256(ledger_path)
    ledger_bytes = ledger_path.stat().st_size

    eligible_by_cell: dict[tuple[str, str], list[dict[str, str]]] = defaultdict(list)
    total_rows = 0
    szz_pos_non_revert = 0
    clean_excluded = 0
    reverts_excluded = 0
    skipped_unparseable = 0

    with ledger_path.open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            total_rows += 1
            if row.get("uncensored_30d") != "1" or row.get("szz_bugfix_30d") != "1":
                continue
            if row.get("reverted_30d") == "1":
                reverts_excluded += 1
                continue
            lang = (row.get("repo_language") or "").strip()
            origin = (row.get("author_origin") or "").strip()
            if lang not in TARGET_LANGUAGES or origin not in COHORT_ORDER:
                continue
            if not (row.get("first_szz_fix_sha") or "").strip():
                continue
            if not (row.get("merge_commit_sha") or "").strip() or _parse_iso_utc(row.get("merged_at") or "") is None:
                skipped_unparseable += 1
                continue

            repo_low = (row.get("repo_lower") or row.get("repo_full_name") or "").strip().lower()
            src_cnt = int(float(row.get("src_files_count") or 0))
            agent_low = (row.get("agent_name") or "").strip().lower()
            is_bot_hum = origin == "Human_Engineer" and (
                "[bot]" in agent_low
                or "maestro" in agent_low
                or agent_low == "dotnet-bot"
                or agent_low.endswith("-bot")
                or str(row.get("is_bot_baseline") or "0").strip() == "1"
            )
            is_doc_repo = repo_low in NON_APPLICATION_DOCS_REPOS or str(row.get("is_non_prod_repo") or "0").strip() == "1"
            if src_cnt <= 0 or is_bot_hum or is_doc_repo:
                clean_excluded += 1
                continue

            szz_pos_non_revert += 1
            eligible_by_cell[(lang, origin)].append(row)

    log.info(
        "Ingested SZZ ledger %s (rows=%d, bytes=%d, sha256=%s) | clean_eligible=%d (clean_hygiene_excluded=%d, reverts_excluded=%d, unparseable=%d)",
        ledger_path,
        total_rows,
        ledger_bytes,
        ledger_sha,
        szz_pos_non_revert,
        clean_excluded,
        reverts_excluded,
        skipped_unparseable,
    )

    tasks: list[tuple[dict[str, str], Path]] = []
    sampling_counts: dict[str, dict[str, Any]] = {}
    for lang in TARGET_LANGUAGES:
        for origin in COHORT_ORDER:
            pool = eligible_by_cell[(lang, origin)]
            chosen = _select_repo_balanced_sample(pool, sample_per_cell, salt=f"{lang}::{origin}")
            eligible_repos = len({(r.get("repo_lower") or r["repo_full_name"]).strip().lower() for r in pool})
            repo_dist: dict[str, int] = defaultdict(int)
            for r in chosen:
                repo_dist[r["repo_full_name"]] += 1
                bdir = resolve_tier2_bare_dir(r["repo_full_name"], resolved)
                if bdir is not None:
                    tasks.append((r, bdir))
            key = f"{lang}::{origin}"
            sampling_counts[key] = {
                "eligible": len(pool),
                "eligible_repos": eligible_repos,
                "sampled": len(chosen),
                "sampled_repos": len(repo_dist),
                "repo_distribution": dict(sorted(repo_dist.items())),
            }

    log.info(
        "Scheduled %d repo-balanced bounded line-level blame audits across 8 language x origin strata.",
        len(tasks),
    )

    results: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=max(1, workers)) as executor:
        fut_map = {executor.submit(_audit_single_pr, r, bdir): r for r, bdir in tasks}
        for idx, fut in enumerate(as_completed(fut_map), 1):
            results.append(fut.result())
            if idx % 40 == 0 or idx == len(tasks):
                strict_so_far = sum(int(x["strict_line_hit"]) for x in results)
                prox_so_far = sum(int(x["proximity_5_hit"]) for x in results)
                log.info(
                    "  M03b progress: %d/%d PRs audited | strict_hit=%d (%.2f%%) | prox_5_hit=%d (%.2f%%)",
                    idx,
                    len(tasks),
                    strict_so_far,
                    100.0 * strict_so_far / max(1, len(results)),
                    prox_so_far,
                    100.0 * prox_so_far / max(1, len(results)),
                )

    results.sort(key=lambda r: (r["repo_language"], r["author_origin"], r["repo_full_name"].lower(), int(r["pr_number"])))

    out_csv = resolved.tables_dir / "polyglot_line_blame_calibration_ledger.csv"
    write_csv_strict(out_csv, BLAME_LEDGER_FIELDS, results)
    out_csv_sha = compute_sha256(out_csv)
    out_csv_bytes = out_csv.stat().st_size

    by_lang: dict[str, Any] = {}
    for lang in TARGET_LANGUAGES:
        lang_rows = [r for r in results if r["repo_language"] == lang]
        by_lang[lang] = _summarize_calibration_slice(lang_rows)

    by_origin: dict[str, Any] = {}
    for origin in COHORT_ORDER:
        orig_rows = [r for r in results if r["author_origin"] == origin]
        by_origin[origin] = _summarize_calibration_slice(orig_rows)

    by_cell: dict[str, Any] = {}
    agent_vs_human_by_lang: dict[str, Any] = {}
    for lang in TARGET_LANGUAGES:
        for origin in COHORT_ORDER:
            cell_rows = [r for r in results if r["repo_language"] == lang and r["author_origin"] == origin]
            by_cell[f"{lang}::{origin}"] = _summarize_calibration_slice(cell_rows)
        hu = by_cell[f"{lang}::Human_Engineer"]
        ag = by_cell[f"{lang}::Coding_Agent"]
        z_prox = two_prop_z_test(hu["proximity_5_hit_k"], hu["n_audited"], ag["proximity_5_hit_k"], ag["n_audited"])
        z_strict = two_prop_z_test(hu["strict_hit_k"], hu["n_audited"], ag["strict_hit_k"], ag["n_audited"])
        agent_vs_human_by_lang[lang] = {
            "human_proximity_5_pct": hu["proximity_5_hit_pct"],
            "agent_proximity_5_pct": ag["proximity_5_hit_pct"],
            "prox_diff_pp": z_prox["diff_pp"],
            "prox_z_p_value": z_prox["p_value"],
            "human_strict_pct": hu["strict_hit_pct"],
            "agent_strict_pct": ag["strict_hit_pct"],
            "strict_diff_pp": z_strict["diff_pp"],
            "strict_z_p_value": z_strict["p_value"],
        }

    # Separate hmislk_hmis_only vs java_excl_hmislk_agent comparison
    java_agent_balanced = [
        r for r in results if r["repo_language"] == "Java" and r["author_origin"] == "Coding_Agent"
    ]
    java_excl_hmislk_rows = [
        r for r in java_agent_balanced if r["repo_full_name"].strip().lower() != "hmislk/hmis"
    ]
    audited_hmis_by_pr = {
        str(r["pr_number"]): r
        for r in java_agent_balanced
        if r["repo_full_name"].strip().lower() == "hmislk/hmis"
    }
    hmis_pool = sorted(
        [
            r
            for r in eligible_by_cell[("Java", "Coding_Agent")]
            if (r.get("repo_lower") or r["repo_full_name"]).strip().lower() == "hmislk/hmis"
        ],
        key=_deterministic_sample_key,
    )[:sample_per_cell]
    hmis_only_rows: list[dict[str, Any]] = []
    hmis_todo: list[tuple[dict[str, str], Path]] = []
    for r in hmis_pool:
        pnum_str = str(int(float(r["pr_number"])))
        if pnum_str in audited_hmis_by_pr:
            hmis_only_rows.append(audited_hmis_by_pr[pnum_str])
        else:
            bdir = resolve_tier2_bare_dir(r["repo_full_name"], resolved)
            if bdir is not None:
                hmis_todo.append((r, bdir))

    if hmis_todo:
        with ThreadPoolExecutor(max_workers=max(1, workers)) as executor:
            for res in executor.map(lambda item: _audit_single_pr(item[0], item[1]), hmis_todo):
                hmis_only_rows.append(res)

    hmis_only_sum = _summarize_calibration_slice(hmis_only_rows)
    java_excl_sum = _summarize_calibration_slice(java_excl_hmislk_rows)
    z_hmis_prox = two_prop_z_test(
        java_excl_sum["proximity_5_hit_k"],
        java_excl_sum["n_audited"],
        hmis_only_sum["proximity_5_hit_k"],
        hmis_only_sum["n_audited"],
    )
    f_hmis_prox = fisher_exact_2x2(
        java_excl_sum["proximity_5_hit_k"],
        java_excl_sum["n_audited"],
        hmis_only_sum["proximity_5_hit_k"],
        hmis_only_sum["n_audited"],
    )
    z_hmis_strict = two_prop_z_test(
        java_excl_sum["strict_hit_k"],
        java_excl_sum["n_audited"],
        hmis_only_sum["strict_hit_k"],
        hmis_only_sum["n_audited"],
    )
    f_hmis_strict = fisher_exact_2x2(
        java_excl_sum["strict_hit_k"],
        java_excl_sum["n_audited"],
        hmis_only_sum["strict_hit_k"],
        hmis_only_sum["n_audited"],
    )

    hmislk_comparison = {
        "hmislk_hmis_only": hmis_only_sum,
        "java_excl_hmislk_agent": java_excl_sum,
        "java_agent_balanced_all": by_cell["Java::Coding_Agent"],
        "java_human_engineer": by_cell["Java::Human_Engineer"],
        "prox5_diff_hmis_vs_excl_pp": z_hmis_prox["diff_pp"],
        "prox5_z_p_value": z_hmis_prox["p_value"],
        "prox5_fisher_p_value": float(f_hmis_prox),
        "strict_diff_hmis_vs_excl_pp": z_hmis_strict["diff_pp"],
        "strict_z_p_value": z_hmis_strict["p_value"],
        "strict_fisher_p_value": float(f_hmis_strict),
    }

    # Parnas confounder models: repo-clustered logistic regression controlling for file LOC & 30d authors
    completed_hunk_rows = [
        r for r in results if str(r["audit_status"]).startswith("completed") and int(r["hunks_blamed"]) > 0
    ]
    parnas_models = {
        "pooled_repo_clustered_completed": _fit_parnas_confounder_logit(
            completed_hunk_rows, "completed_with_hunks"
        ),
        "pooled_repo_clustered_all": _fit_parnas_confounder_logit(
            results, "all_audited"
        ),
    }

    audit_status_counts: dict[str, int] = defaultdict(int)
    resolution_mode_counts: dict[str, int] = defaultdict(int)
    for r in results:
        audit_status_counts[str(r["audit_status"])] += 1
        resolution_mode_counts[str(r["blame_resolution_mode"])] += 1

    overall = _summarize_calibration_slice(results)
    elapsed_s = round(time.time() - t_start, 2)

    summary = {
        "execution_timestamp_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "ts_log_path": str(ts_log),
        "elapsed_sec": elapsed_s,
        "methodology": (
            "Round-robin repo-balanced deterministic SHA-256 sample across Java/C#/Go/Rust x "
            "Coding_Agent/Human_Engineer evaluated with bounded `git blame --first-parent "
            "--since=<merged_dt - 14d> -p -L <q_lo>,<q_hi> <fix_sha>^ -- <overlapping_src_file>`, "
            "plus parent-file LOC (`git show <fix_sha>^:<file>`) and 30d concurrent author density "
            "(`git log --format=%ae --since=<merged_dt - 30d> --until=<merged_dt)`)."
        ),
        "input_ledger": {
            "path": str(ledger_path),
            "bytes": ledger_bytes,
            "sha256": ledger_sha,
            "total_rows": total_rows,
            "clean_non_prod_or_bot_excluded": clean_excluded,
            "eligible_non_revert_szz_pos_target": szz_pos_non_revert,
            "reverts_excluded": reverts_excluded,
            "skipped_unparseable": skipped_unparseable,
        },
        "sampling_counts_by_cell": sampling_counts,
        "attrition_conservation": {
            "raw_to_clean_eligible_blame": make_attrition_record(
                "m03b_clean_hygiene_to_blame_pool",
                int(szz_pos_non_revert + clean_excluded),
                int(szz_pos_non_revert),
                "Non-revert target-language SZZ+ PRs after removing src_files_count==0, [bot] baselines, and non-prod doc repos.",
            ),
            "eligible_non_revert_to_blame_sample": make_attrition_record(
                "m03b_stratified_line_blame_sample",
                int(szz_pos_non_revert),
                len(results),
                "Clean eligible non-revert target-language SZZ+ PRs repo-balanced into 8-cell bounded git blame audit.",
            ),
        },
        "audit_status_counts": dict(sorted(audit_status_counts.items())),
        "resolution_mode_counts": dict(sorted(resolution_mode_counts.items())),
        "overall": overall,
        "by_language": by_lang,
        "by_author_origin": by_origin,
        "by_language_and_origin": by_cell,
        "agent_vs_human_by_language": agent_vs_human_by_lang,
        "hmislk_hmis_vs_java_excl_hmislk_agent": hmislk_comparison,
        "parnas_confounder_models": parnas_models,
        "outputs": {
            "polyglot_line_blame_calibration_ledger_csv": str(out_csv),
            "polyglot_line_blame_calibration_ledger_bytes": out_csv_bytes,
            "polyglot_line_blame_calibration_ledger_sha256": out_csv_sha,
            "rows": len(results),
        },
    }

    out_json = resolved.results_dir / "polyglot_line_blame_calibration_summary.json"
    with out_json.open("w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, allow_nan=False)
    out_json_sha = compute_sha256(out_json)
    out_json_bytes = out_json.stat().st_size

    log.info(
        "M03b complete in %.2fs | overall N=%d (repos=%d) | strict=%.2f%% | prox_+-5=%.2f%% | file_only_FP=%.2f%% | "
        "hmislk_only prox5=%.2f%% (n=%d) vs java_excl_hmislk_agent prox5=%.2f%% (n=%d, p=%.4g) | "
        "csv=%s (rows=%d, bytes=%d, sha256=%s) | json=%s (bytes=%d, sha256=%s)",
        elapsed_s,
        overall["n_audited"],
        overall["n_repos"],
        overall["strict_hit_pct"],
        overall["proximity_5_hit_pct"],
        overall["file_only_fp_pct"],
        hmis_only_sum["proximity_5_hit_pct"],
        hmis_only_sum["n_audited"],
        java_excl_sum["proximity_5_hit_pct"],
        java_excl_sum["n_audited"],
        z_hmis_prox["p_value"],
        out_csv,
        len(results),
        out_csv_bytes,
        out_csv_sha,
        out_json,
        out_json_bytes,
        out_json_sha,
    )
    log.info(
        "Parnas confounder repo-clustered logit (completed, n=%s, clusters=%s): %s",
        parnas_models["pooled_repo_clustered_completed"].get("n_obs"),
        parnas_models["pooled_repo_clustered_completed"].get("n_clusters"),
        json.dumps(parnas_models["pooled_repo_clustered_completed"].get("coefficients", [])),
    )
    for sample_idx, sample in enumerate(results[:3], 1):
        log.info(
            "  Blame Sample #%d: %s#%s | origin=%s | lang=%s | strict=%s | prox5=%s | max_loc=%s | mean_loc=%.1f | authors_30d=%s | mode=%s | status=%s | fix=%s",
            sample_idx,
            sample["repo_full_name"],
            sample["pr_number"],
            sample["author_origin"],
            sample["repo_language"],
            sample["strict_line_hit"],
            sample["proximity_5_hit"],
            sample["overlapping_file_max_loc"],
            sample["overlapping_file_mean_loc"],
            sample["file_authors_30d"],
            sample["blame_resolution_mode"],
            sample["audit_status"],
            str(sample["matched_fix_sha"])[:10],
        )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(
        description="M03b: Stratified Bounded Line-Level git blame SZZ Calibration",
    )
    parser.add_argument(
        "--sample-per-cell",
        type=int,
        default=DEFAULT_SAMPLE_PER_CELL,
        help="Deterministic sample size per (language, author_origin) stratum (default: 30).",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=8,
        help="Parallel worker threads for local bounded git blame queries (default: 8).",
    )
    args = parser.parse_args()
    run_m03b(sample_per_cell=max(5, args.sample_per_cell), workers=max(1, args.workers))


if __name__ == "__main__":
    main()
