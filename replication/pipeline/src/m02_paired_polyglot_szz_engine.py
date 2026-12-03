#!/usr/bin/env python3
"""
Step M02: Paired Polyglot Bare-Git SZZ Defect Attribution & Churn Engine (Scope A)
==========================================================================================
Executes purely local, zero-API-key bare-git commit-graph and tree-object queries across
the balanced Tier-2 polyglot repository roster (`tier2_polyglot_repo_roster.csv`) joined
with deterministic compiler/fitness-function shield metadata (`polyglot_compiler_shields_ledger.csv`).

Key Methodological Controls:
  1. Multi-corpus PR ingestion (`AIDev`, `AgenticPRs`, `AgenticFlict`, `CodAGE`, `SWE-PolyBench`)
     restricted strictly to `repo_lower` in the Tier-2 roster.
  2. Strict deduplication by `(repo_lower, pr_number)` with deterministic `Coding_Agent`
     precedence so no PR ever appears in both treatment and control arms.
  3. Revert-safe PR-number extraction (`extract_subject_pr_nums`, including gitmoji-prefixed
     subjects like `:art: #3655 ...`) and `--diff-merges=first-parent --no-renames` HEAD
     history extraction without global `--numstat` or parent-2 merge duplication.
  4. Batched local `git log --no-walk -m --first-parent --numstat` churn extraction for
     matched PRs not already present in the `AgenticPRs` / `AgenticFlict` churn cache.
  5. Strict censoring monotonicity (`uncensored_14d >= 30d >= 60d >= 90d`), pre-PR hotspot
     controls (`-30.0 <= pre_delta_days < 0.0`), and strict post-merge SZZ windows
     (`0.0 < delta_days <= 90.0`).

Outputs:
  - `paths.tables_dir / "polyglot_szz_pr_ledger.csv"`
  - `paths.results_dir / "polyglot_szz_summary.json"`
"""

from __future__ import annotations

import argparse
import bisect
import csv
import datetime
import hashlib
import json
import logging
import os
import re
import subprocess
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

_POLYGLOT_ROOT = Path(__file__).resolve().parents[1]
if str(_POLYGLOT_ROOT) in sys.path:
    sys.path.remove(str(_POLYGLOT_ROOT))
sys.path.insert(0, str(_POLYGLOT_ROOT))

import duckdb

from config.guardrail_signatures import (
    LANGUAGE_TO_REGIME,
    PR_SOURCE_EXT_BY_LANG,
    classify_pr_source_language,
)
from config.paths import PolyglotPathConfig, get_polyglot_paths, resolve_tier2_bare_dir
from src.m01_extract_compiler_and_arch_shields import (
    load_shield_timeline,
    resolve_shields_at_timestamp,
)
from src.utils.attrition_utils import make_attrition_record
from src.utils.stats_helpers import compute_sha256, setup_verbose_logger, write_csv_strict

PR_NUM_IN_SUBJECT_RE = re.compile(r"(?:\(#(\d+)\)|Merge pull request #(\d+))", re.I)
GITMOJI_PREFIX_PR_RE = re.compile(r"^:[a-z0-9_+-]+:\s*#(\d+)(?!\d)", re.I)
REVERT_PR_RE = re.compile(r"revert.*?(?:#(\d+)|([0-9a-f]{7,40}))", re.I)
BUGFIX_SUBJECT_RE = re.compile(
    r"\b(fix|fixes|fixed|bug|bugfix|regression|hotfix|crash|panic|race|deadlock|leak|cve|vuln)\b",
    re.I,
)
NON_BUG_EXCLUSION_RE = re.compile(
    r"\b(typo|docs|readme|comment|format|formatting|lint|style|chore|bump|deps|changelog)\b",
    re.I,
)
TEST_PATH_RE = re.compile(
    r"(^|/)(tests?|__tests__|spec|specs)/|(_test\.|\.test\.|\.spec\.|Tests?\.java|Tests?\.cs)",
    re.I,
)
IAC_BOUNDARY_RE = re.compile(
    r"(^\.github/workflows/|Dockerfile|docker-compose|k8s/|helm/|terraform|\.tf$|serverless\.yml|AGENTS\.md|CLAUDE\.md)",
    re.I,
)
_SHORT_TZ_RE = re.compile(r"([+-]\d{2})$")

_NON_PROD_DOCS_REPOS: frozenset[str] = frozenset(
    {
        "dotnet/dotnet-api-docs",
        "microsoft/generative-ai-for-beginners-dotnet",
    }
)

_AGENT_BOT_SUBSTRINGS: tuple[str, ...] = (
    "[bot]",
    "-bot",
    "_bot",
    "dotnet-bot",
    "copilot",
    "codex",
    "devin",
    "claude",
    "cursor",
    "swe-agent",
    "dependabot",
    "renovate",
    "maestro",
    "github-actions",
    "snyk",
    "mergify",
    "kodiak",
    "allcontributors",
    "codecov",
    "pre-commit-ci",
    "stirlingbot",
    "pixeebot",
    "renovatebot",
    "greenkeeper",
    "coderabbit",
    "imgbot",
    "deepsource",
)
_AUTHOR_BOT_WORD_RE = re.compile(
    r"(?:\bbot\b|\bbors\b|teamcity|automation|ci-bot|release-bot)",
    re.I,
)
_SUBJECT_AGENT_BOT_RE = re.compile(
    r"(?<![a-z0-9])("
    r"copilot|codex|devin|claude|cursor|swe-agent|dependabot|renovate|"
    r"maestro|dotnet-bot|github-actions|snyk|mergify|bors|kodiak|"
    r"allcontributors|codecov|pre-commit-ci|coderabbit|greenkeeper|deepsource"
    r")(?![a-z0-9])|\[bot\]|-bot\b|_bot\b",
    re.I,
)
_BODY_TRAILER_AGENT_RE = re.compile(
    r"(?:co-authored-by|authored-by|generated\s+(?:with|by))\s*:?[^\n]*"
    r"(?:copilot|codex|devin|claude|cursor|swe-agent|dependabot|renovate|"
    r"maestro|dotnet-bot|github-actions|snyk|mergify|bors|kodiak|"
    r"allcontributors|codecov|pre-commit-ci|coderabbit|\[bot\]|-bot\b|\bbot\b|noreply@anthropic\.com)",
    re.I,
)

_BASE_LEDGER_FIELDS = [
    "repo_full_name",
    "repo_lower",
    "repo_language",
    "language_regime",
    "pr_number",
    "pr_url",
    "author_origin",
    "agent_name",
    "agent_family",
    "is_bot_baseline",
    "is_non_prod_repo",
    "source_corpus",
    "task_type",
    "merge_commit_sha",
    "merged_at",
    "merged_quarter",
    "diff_churn",
    "churn_source",
    "files_changed",
    "src_files_count",
    "test_files_count",
    "cross_package_touch_count",
    "pre_pr_90d_distinct_authors",
    "repo_age_days",
    "iac_boundary_touched",
    "pr_dominant_language",
    "pr_touches_target_lang",
    "pre_pr_14d_hotspot_fixes",
    "pre_pr_30d_hotspot_fixes",
    "pre_pr_30d_hotspot_commits",
    "uncensored_14d",
    "uncensored_30d",
    "uncensored_60d",
    "uncensored_90d",
    "reverted_14d",
    "reverted_30d",
    "reverted_60d",
    "reverted_90d",
    "szz_bugfix_14d",
    "szz_bugfix_30d",
    "szz_bugfix_60d",
    "szz_bugfix_90d",
    "file_survival_14d_pct",
    "file_survival_30d_pct",
    "file_survival_30d_all_commits_pct",
    "days_to_first_revert",
    "days_to_first_szz_fix",
    "first_szz_fix_sha",
    "fixing_commit_shas",
    "pit_guardrail_tier",
    "pit_has_arch_fitness_function",
    "pit_has_strict_compiler_warnings",
    "pit_has_nullable_enable",
    "pit_has_static_analyzer",
    "pit_has_strict_shield",
    "pit_resolution_source",
    "shield_changed_post_pr",
]


def _anonymous_git_env() -> dict[str, str]:
    return {
        **os.environ,
        "GIT_TERMINAL_PROMPT": "0",
        "GCM_INTERACTIVE": "never",
    }


def parse_iso_ts(ts_str: str | None) -> datetime.datetime | None:
    """Parse an ISO-8601 timestamp string (including short offsets like `-04`) into UTC."""
    if not ts_str:
        return None
    raw = str(ts_str).strip()
    if not raw or raw.lower() in ("none", "null", "nat"):
        return None
    try:
        clean = raw.replace("Z", "+00:00")
        clean = _SHORT_TZ_RE.sub(r"\1:00", clean)
        dt = datetime.datetime.fromisoformat(clean)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=datetime.timezone.utc)
        return dt.astimezone(datetime.timezone.utc)
    except Exception:
        return None


def _log_input_artifact(
    log: Any,
    label: str,
    path: Path,
    row_count: int | None = None,
) -> dict[str, Any]:
    """Compute SHA-256 and emit a Rule 6 provenance log entry for an input file."""
    if not path.exists():
        log.warning("[INPUT] %-32s | MISSING: %s", label, path)
        return {"path": str(path), "exists": False, "sha256": None, "bytes": 0, "rows": 0}
    digest = compute_sha256(path)
    size_bytes = path.stat().st_size
    log.info(
        "[INPUT] %-32s | path=%s | bytes=%d | sha256=%s | rows=%s",
        label,
        path,
        size_bytes,
        digest,
        row_count if row_count is not None else "n/a",
    )
    return {
        "path": str(path),
        "exists": True,
        "sha256": digest,
        "bytes": size_bytes,
        "rows": row_count,
    }


def _load_roster_and_shields(
    paths: PolyglotPathConfig,
    log: Any,
) -> tuple[dict[str, dict[str, str]], dict[str, dict[str, str]], list[str], dict[str, Any]]:
    """Load `tier2_polyglot_repo_roster.csv` and `polyglot_compiler_shields_ledger.csv`."""
    roster_csv = paths.tables_dir / "tier2_polyglot_repo_roster.csv"
    shields_csv = paths.tables_dir / "polyglot_compiler_shields_ledger.csv"

    if not roster_csv.exists():
        raise FileNotFoundError(
            f"Required Tier-2 roster not found: {roster_csv}. Run m00_clone_polyglot_tier2.py first."
        )

    roster_by_lower: dict[str, dict[str, str]] = {}
    with roster_csv.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            full_name = (row.get("repo_full_name") or row.get("repo") or "").strip()
            if not full_name:
                continue
            r_low = (row.get("repo_lower") or full_name).strip().lower()
            lang = (
                row.get("repo_language")
                or row.get("language")
                or row.get("primary_language")
                or "Other"
            ).strip()
            regime = (row.get("language_regime") or LANGUAGE_TO_REGIME.get(lang, "Other")).strip()
            roster_by_lower[r_low] = {
                "repo_full_name": full_name,
                "repo_lower": r_low,
                "repo_language": lang,
                "language_regime": regime,
            }

    artifacts: dict[str, Any] = {}
    artifacts["tier2_polyglot_repo_roster"] = _log_input_artifact(
        log, "tier2_polyglot_repo_roster", roster_csv, len(roster_by_lower)
    )

    shields_by_lower: dict[str, dict[str, str]] = {}
    shield_fields: list[str] = []
    skip_cols = {
        "repo_full_name",
        "repo_lower",
        "repo_language",
        "language",
        "primary_language",
        "language_regime",
        "bare_dir",
    }
    if shields_csv.exists():
        with shields_csv.open("r", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            shield_fields = [c for c in (reader.fieldnames or []) if c not in skip_cols]
            for row in reader:
                full_name = (row.get("repo_full_name") or row.get("repo") or "").strip()
                r_low = (row.get("repo_lower") or full_name).strip().lower()
                if not r_low:
                    continue
                shields_by_lower[r_low] = {k: (row.get(k) or "") for k in shield_fields}
                if r_low in roster_by_lower and roster_by_lower[r_low]["repo_language"] in ("", "Other"):
                    s_lang = (row.get("repo_language") or row.get("language") or "").strip()
                    if s_lang:
                        roster_by_lower[r_low]["repo_language"] = s_lang
                        roster_by_lower[r_low]["language_regime"] = LANGUAGE_TO_REGIME.get(s_lang, "Other")
        artifacts["polyglot_compiler_shields_ledger"] = _log_input_artifact(
            log, "polyglot_compiler_shields_ledger", shields_csv, len(shields_by_lower)
        )
    else:
        artifacts["polyglot_compiler_shields_ledger"] = _log_input_artifact(
            log, "polyglot_compiler_shields_ledger", shields_csv, 0
        )
        log.warning("Guardrail shields ledger not found at %s; proceeding without shield columns.", shields_csv)

    return roster_by_lower, shields_by_lower, shield_fields, artifacts


def _merge_pr_records(
    candidates_by_key: dict[tuple[str, int], list[dict[str, Any]]],
    roster_by_lower: dict[str, dict[str, str]],
) -> tuple[dict[str, list[dict[str, Any]]], dict[str, int]]:
    """
    Deduplicate PRs strictly by `(repo_lower, pr_number)`.
    If ANY Coding_Agent corpus contains `(repo_lower, pr_number)`, assign
    `author_origin = 'Coding_Agent'` (never duplicating a PR across arms).
    """
    agent_priority = {
        "AIDev": 0,
        "AgenticFlict": 1,
        "CodAGE": 2,
        "AgenticPRs_Agent": 3,
    }
    ts_priority = {
        "AIDev": 0,
        "AIDev_HumanBaseline": 1,
        "CodAGE": 2,
        "AgenticFlict": 3,
        "SWE_PolyBench": 4,
    }
    task_priority = {
        "AIDev": 0,
        "AIDev_HumanBaseline": 1,
        "AgenticPRs_Agent": 2,
        "AgenticPRs_Human": 3,
        "SWE_PolyBench": 4,
    }

    prs_by_repo_lower: dict[str, list[dict[str, Any]]] = defaultdict(list)
    stats = {
        "unique_prs_dedup": 0,
        "coding_agent_prs": 0,
        "human_engineer_prs": 0,
        "cross_arm_conflicts_resolved_to_agent": 0,
        "multi_corpus_overlaps": 0,
    }

    for (r_low, pnum), recs in sorted(candidates_by_key.items()):
        stats["unique_prs_dedup"] += 1
        corpora = sorted({r["corpus"] for r in recs})
        if len(corpora) > 1:
            stats["multi_corpus_overlaps"] += 1

        agent_recs = [r for r in recs if r["author_origin"] == "Coding_Agent"]
        human_recs = [r for r in recs if r["author_origin"] == "Human_Engineer"]

        if agent_recs:
            author_origin = "Coding_Agent"
            stats["coding_agent_prs"] += 1
            if human_recs:
                stats["cross_arm_conflicts_resolved_to_agent"] += 1
            agent_recs_sorted = sorted(agent_recs, key=lambda r: agent_priority.get(r["corpus"], 99))
            agent_name = next(
                (
                    r["agent_name"]
                    for r in agent_recs_sorted
                    if r.get("agent_name") and r["agent_name"] not in ("unknown", "AgenticPRs_Agent")
                ),
                agent_recs_sorted[0].get("agent_name") or "Coding_Agent",
            )
        else:
            author_origin = "Human_Engineer"
            stats["human_engineer_prs"] += 1
            human_recs_sorted = sorted(human_recs, key=lambda r: (0 if r["corpus"] == "AIDev_HumanBaseline" else 1))
            agent_name = next(
                (r["agent_name"] for r in human_recs_sorted if r.get("agent_name") and r["agent_name"] != "human"),
                "human",
            )

        recs_ts = sorted(recs, key=lambda r: ts_priority.get(r["corpus"], 99))
        merged_at = next((r["merged_at"] for r in recs_ts if parse_iso_ts(r.get("merged_at")) is not None), "")

        recs_task = sorted(recs, key=lambda r: task_priority.get(r["corpus"], 99))
        task_type = next(
            (r["task_type"] for r in recs_task if r.get("task_type") and r["task_type"] != "unknown"),
            "unknown",
        )

        pr_shas: list[str] = []
        seen_shas: set[str] = set()
        for r in recs:
            for sha in r.get("pr_shas") or ():
                if sha and sha not in seen_shas:
                    seen_shas.add(sha)
                    pr_shas.append(sha)

        repo_meta = roster_by_lower[r_low]
        prs_by_repo_lower[r_low].append(
            {
                "repo_full_name": repo_meta["repo_full_name"],
                "repo_lower": r_low,
                "pr_number": int(pnum),
                "author_origin": author_origin,
                "agent_name": agent_name,
                "source_corpus": ";".join(corpora),
                "merged_at": merged_at,
                "task_type": task_type,
                "pr_shas": pr_shas,
            }
        )

    return prs_by_repo_lower, stats


def load_roster_merged_prs_and_churn(
    paths: PolyglotPathConfig,
    roster_by_lower: dict[str, dict[str, str]],
    log: Any,
) -> tuple[
    dict[str, list[dict[str, Any]]],
    dict[tuple[str, int], tuple[int, str]],
    dict[str, Any],
    dict[str, int],
]:
    """
    Load merged Coding_Agent and Human_Engineer PRs plus zero-network churn lookup
    from all on-disk corpora, filtered strictly to `roster_by_lower`.
    """
    con = duckdb.connect()
    con.execute("CREATE TEMP TABLE roster_repos (repo_lower VARCHAR)")
    con.executemany(
        "INSERT INTO roster_repos VALUES (?)",
        [(r_low,) for r_low in sorted(roster_by_lower.keys())],
    )

    artifacts: dict[str, Any] = {}
    raw_counts: dict[str, int] = {}
    candidates_by_key: dict[tuple[str, int], list[dict[str, Any]]] = defaultdict(list)
    churn_cache: dict[tuple[str, int], tuple[int, str]] = {}

    aidev_dir = paths.scratch_dir / "aidev"
    aidev_pr_pq = aidev_dir / "pull_request.parquet"
    aidev_hpr_pq = aidev_dir / "human_pull_request.parquet"
    aidev_repo_pq = aidev_dir / "repository.parquet"
    aidev_commits_pq = aidev_dir / "pr_commits.parquet"
    aidev_task_pq = aidev_dir / "pr_task_type.parquet"
    aidev_htask_pq = aidev_dir / "human_pr_task_type.parquet"

    # 1. AIDev Coding_Agent PRs
    if aidev_pr_pq.exists() and aidev_repo_pq.exists():
        pr_total = con.execute(f"SELECT COUNT(*) FROM read_parquet('{aidev_pr_pq.as_posix()}')").fetchone()[0]
        repo_total = con.execute(f"SELECT COUNT(*) FROM read_parquet('{aidev_repo_pq.as_posix()}')").fetchone()[0]
        artifacts["aidev_pull_request"] = _log_input_artifact(log, "aidev_pull_request", aidev_pr_pq, int(pr_total))
        artifacts["aidev_repository"] = _log_input_artifact(log, "aidev_repository", aidev_repo_pq, int(repo_total))

        has_commits = aidev_commits_pq.exists()
        if has_commits:
            cm_total = con.execute(f"SELECT COUNT(*) FROM read_parquet('{aidev_commits_pq.as_posix()}')").fetchone()[0]
            artifacts["aidev_pr_commits"] = _log_input_artifact(log, "aidev_pr_commits", aidev_commits_pq, int(cm_total))

        has_task = aidev_task_pq.exists()
        task_join = f"LEFT JOIN read_parquet('{aidev_task_pq.as_posix()}') t ON p.id = t.id" if has_task else ""
        task_col = "COALESCE(t.type, 'unknown')" if has_task else "'unknown'"

        if has_commits:
            sql = f"""
                WITH target_prs AS (
                    SELECT
                        LOWER(r.full_name) AS repo_lower,
                        p.id AS pr_id,
                        p.number AS pr_number,
                        COALESCE(p.agent, 'unknown') AS agent_name,
                        CAST(p.merged_at AS VARCHAR) AS merged_at,
                        {task_col} AS task_type
                    FROM read_parquet('{aidev_pr_pq.as_posix()}') p
                    JOIN read_parquet('{aidev_repo_pq.as_posix()}') r ON p.repo_id = r.id
                    JOIN roster_repos rr ON LOWER(r.full_name) = rr.repo_lower
                    {task_join}
                    WHERE p.merged_at IS NOT NULL
                ),
                shas AS (
                    SELECT pc.pr_id, string_agg(pc.sha, ';') AS pr_shas
                    FROM read_parquet('{aidev_commits_pq.as_posix()}') pc
                    JOIN (SELECT DISTINCT pr_id FROM target_prs) tp ON pc.pr_id = tp.pr_id
                    WHERE pc.sha IS NOT NULL
                    GROUP BY pc.pr_id
                )
                SELECT
                    tp.repo_lower,
                    tp.pr_number,
                    tp.agent_name,
                    tp.merged_at,
                    tp.task_type,
                    COALESCE(s.pr_shas, '') AS pr_shas
                FROM target_prs tp
                LEFT JOIN shas s ON tp.pr_id = s.pr_id
            """
        else:
            sql = f"""
                SELECT
                    LOWER(r.full_name) AS repo_lower,
                    p.number AS pr_number,
                    COALESCE(p.agent, 'unknown') AS agent_name,
                    CAST(p.merged_at AS VARCHAR) AS merged_at,
                    {task_col} AS task_type,
                    '' AS pr_shas
                FROM read_parquet('{aidev_pr_pq.as_posix()}') p
                JOIN read_parquet('{aidev_repo_pq.as_posix()}') r ON p.repo_id = r.id
                JOIN roster_repos rr ON LOWER(r.full_name) = rr.repo_lower
                {task_join}
                WHERE p.merged_at IS NOT NULL
            """
        rows = con.execute(sql).fetchall()
        raw_counts["AIDev"] = len(rows)
        for r_low, pnum, agent_name, merged_at, task_type, pr_shas in rows:
            candidates_by_key[(str(r_low), int(pnum))].append(
                {
                    "author_origin": "Coding_Agent",
                    "agent_name": str(agent_name or "unknown"),
                    "merged_at": str(merged_at or ""),
                    "task_type": str(task_type or "unknown"),
                    "pr_shas": [s for s in str(pr_shas or "").split(";") if s],
                    "corpus": "AIDev",
                }
            )
    else:
        artifacts["aidev_pull_request"] = _log_input_artifact(log, "aidev_pull_request", aidev_pr_pq, 0)

    # 2. AIDev Human_Engineer PRs
    if aidev_hpr_pq.exists() and aidev_repo_pq.exists():
        hpr_total = con.execute(f"SELECT COUNT(*) FROM read_parquet('{aidev_hpr_pq.as_posix()}')").fetchone()[0]
        artifacts["aidev_human_pull_request"] = _log_input_artifact(
            log, "aidev_human_pull_request", aidev_hpr_pq, int(hpr_total)
        )
        has_htask = aidev_htask_pq.exists()
        htask_join = f"LEFT JOIN read_parquet('{aidev_htask_pq.as_posix()}') ht ON h.id = ht.id" if has_htask else ""
        htask_col = "COALESCE(ht.type, 'unknown')" if has_htask else "'unknown'"
        rows = con.execute(
            f"""
            WITH h_norm AS (
                SELECT
                    h.id,
                    h.number,
                    h.user,
                    h.merged_at,
                    LOWER(
                        COALESCE(
                            r.full_name,
                            REGEXP_REPLACE(h.repo_url, '^https?://(api\\.)?github\\.com/(repos/)?', '')
                        )
                    ) AS repo_lower
                FROM read_parquet('{aidev_hpr_pq.as_posix()}') h
                LEFT JOIN read_parquet('{aidev_repo_pq.as_posix()}') r ON LOWER(h.repo_url) = LOWER(r.url)
                WHERE h.merged_at IS NOT NULL
            )
            SELECT
                hn.repo_lower,
                hn.number,
                COALESCE(hn.user, 'human') AS agent_name,
                CAST(hn.merged_at AS VARCHAR) AS merged_at,
                {htask_col} AS task_type
            FROM h_norm hn
            JOIN roster_repos rr ON hn.repo_lower = rr.repo_lower
            {htask_join.replace('h.id', 'hn.id')}
            """
        ).fetchall()
        raw_counts["AIDev_HumanBaseline"] = len(rows)
        for r_low, pnum, agent_name, merged_at, task_type in rows:
            candidates_by_key[(str(r_low), int(pnum))].append(
                {
                    "author_origin": "Human_Engineer",
                    "agent_name": str(agent_name or "human"),
                    "merged_at": str(merged_at or ""),
                    "task_type": str(task_type or "unknown"),
                    "pr_shas": [],
                    "corpus": "AIDev_HumanBaseline",
                }
            )
    else:
        artifacts["aidev_human_pull_request"] = _log_input_artifact(log, "aidev_human_pull_request", aidev_hpr_pq, 0)

    # 3. AgenticPRs (Coding_Agent & Human_Engineer)
    tq_pq = paths.scratch_dir / "agentic_prs" / "pr_test_quality.parquet"
    if tq_pq.exists():
        tq_total = con.execute(f"SELECT COUNT(*) FROM read_parquet('{tq_pq.as_posix()}')").fetchone()[0]
        artifacts["agentic_prs_test_quality"] = _log_input_artifact(
            log, "agentic_prs_test_quality", tq_pq, int(tq_total)
        )
        rows = con.execute(
            f"""
            SELECT
                LOWER(tq.repo_name) AS repo_lower,
                tq.number AS pr_number,
                tq.is_agent,
                COALESCE(tq.btype, 'unknown') AS task_type
            FROM read_parquet('{tq_pq.as_posix()}') tq
            JOIN roster_repos rr ON LOWER(tq.repo_name) = rr.repo_lower
            WHERE tq.merged = true AND tq.number IS NOT NULL
            """
        ).fetchall()
        raw_counts["AgenticPRs_Agent"] = sum(1 for r in rows if bool(r[2]))
        raw_counts["AgenticPRs_Human"] = sum(1 for r in rows if not bool(r[2]))
        for r_low, pnum, is_agent, task_type in rows:
            is_ag = bool(is_agent)
            candidates_by_key[(str(r_low), int(pnum))].append(
                {
                    "author_origin": "Coding_Agent" if is_ag else "Human_Engineer",
                    "agent_name": "AgenticPRs_Agent" if is_ag else "human",
                    "merged_at": "",
                    "task_type": str(task_type or "unknown"),
                    "pr_shas": [],
                    "corpus": "AgenticPRs_Agent" if is_ag else "AgenticPRs_Human",
                }
            )
    else:
        artifacts["agentic_prs_test_quality"] = _log_input_artifact(log, "agentic_prs_test_quality", tq_pq, 0)

    # 4. AgenticFlict (Coding_Agent PRs + zero-network churn)
    af_csv = paths.scratch_dir / "agenticflict" / "data" / "clean" / "agenticflict_pr_clean.csv"
    if af_csv.exists():
        af_total = con.execute(
            f"SELECT COUNT(*) FROM read_csv('{af_csv.as_posix()}', quote='\"', escape='\"', header=true)"
        ).fetchone()[0]
        artifacts["agenticflict_pr_clean"] = _log_input_artifact(log, "agenticflict_pr_clean", af_csv, int(af_total))
        rows = con.execute(
            f"""
            SELECT
                LOWER(af.repo_full_name) AS repo_lower,
                af.pr_number,
                af.agent,
                CAST(af.merged_at AS VARCHAR) AS merged_at_str,
                COALESCE(af.head_oid, '') AS head_oid
            FROM read_csv('{af_csv.as_posix()}', quote='"', escape='"', header=true) af
            JOIN roster_repos rr ON LOWER(af.repo_full_name) = rr.repo_lower
            WHERE af.merged_at IS NOT NULL
              AND LOWER(COALESCE(af.agent, '')) NOT IN ('human', '')
              AND af.pr_number IS NOT NULL
            """
        ).fetchall()
        raw_counts["AgenticFlict"] = len(rows)
        for r_low, pnum, agent_name, merged_at_str, head_oid in rows:
            shas = [str(head_oid)] if head_oid and len(str(head_oid)) == 40 else []
            candidates_by_key[(str(r_low), int(pnum))].append(
                {
                    "author_origin": "Coding_Agent",
                    "agent_name": str(agent_name or "AgenticFlict_Agent"),
                    "merged_at": str(merged_at_str or ""),
                    "task_type": "unknown",
                    "pr_shas": shas,
                    "corpus": "AgenticFlict",
                }
            )

        af_churn_rows = con.execute(
            f"""
            SELECT
                LOWER(af.repo_full_name) AS repo_lower,
                af.pr_number,
                MAX(CAST(COALESCE(af.pr_additions, 0) + COALESCE(af.pr_deletions, 0) AS BIGINT)) AS churn
            FROM read_csv('{af_csv.as_posix()}', quote='"', escape='"', header=true) af
            JOIN roster_repos rr ON LOWER(af.repo_full_name) = rr.repo_lower
            WHERE af.pr_number IS NOT NULL
              AND (af.pr_additions IS NOT NULL OR af.pr_deletions IS NOT NULL)
            GROUP BY 1, 2
            """
        ).fetchall()
        for r_low, pnum, churn in af_churn_rows:
            churn_cache[(str(r_low), int(pnum))] = (max(0, int(churn)), "AgenticFlict")
    else:
        artifacts["agenticflict_pr_clean"] = _log_input_artifact(log, "agenticflict_pr_clean", af_csv, 0)

    # 5. CodAGE (Coding_Agent)
    codage_pq = paths.scratch_dir / "codage" / "codage_pr_sample.parquet"
    if codage_pq.exists():
        cdg_total = con.execute(f"SELECT COUNT(*) FROM read_parquet('{codage_pq.as_posix()}')").fetchone()[0]
        artifacts["codage_pr_sample"] = _log_input_artifact(log, "codage_pr_sample", codage_pq, int(cdg_total))
        rows = con.execute(
            f"""
            SELECT
                LOWER(c.repo_name) AS repo_lower,
                c.pr_number,
                COALESCE(NULLIF(c.agent_type, ''), NULLIF(c.actor_login, ''), 'CodAGE_Agent') AS agent_name,
                CAST(COALESCE(c.merged_at, '') AS VARCHAR) AS merged_at_str
            FROM read_parquet('{codage_pq.as_posix()}') c
            JOIN roster_repos rr ON LOWER(c.repo_name) = rr.repo_lower
            WHERE c.is_merged = true AND c.pr_number IS NOT NULL
            """
        ).fetchall()
        raw_counts["CodAGE"] = len(rows)
        for r_low, pnum, agent_name, merged_at_str in rows:
            candidates_by_key[(str(r_low), int(pnum))].append(
                {
                    "author_origin": "Coding_Agent",
                    "agent_name": str(agent_name or "CodAGE_Agent"),
                    "merged_at": str(merged_at_str or ""),
                    "task_type": "unknown",
                    "pr_shas": [],
                    "corpus": "CodAGE",
                }
            )
    else:
        artifacts["codage_pr_sample"] = _log_input_artifact(log, "codage_pr_sample", codage_pq, 0)

    # 6. SWE-PolyBench (Human_Engineer; check if `merged_at` column exists)
    swepb_pq = paths.scratch_dir / "swebench" / "swe_polybench.parquet"
    if swepb_pq.exists():
        swe_total = con.execute(f"SELECT COUNT(*) FROM read_parquet('{swepb_pq.as_posix()}')").fetchone()[0]
        artifacts["swe_polybench"] = _log_input_artifact(log, "swe_polybench", swepb_pq, int(swe_total))
        swe_cols = {
            r[0].lower()
            for r in con.execute(f"DESCRIBE SELECT * FROM read_parquet('{swepb_pq.as_posix()}')").fetchall()
        }
        merged_col = "CAST(COALESCE(s.merged_at, '') AS VARCHAR)" if "merged_at" in swe_cols else "''"
        task_col = "COALESCE(s.task_category, 'unknown')" if "task_category" in swe_cols else "'unknown'"
        rows = con.execute(
            f"""
            SELECT
                LOWER(s.repo) AS repo_lower,
                CAST(s.pull_number AS BIGINT) AS pr_number,
                {merged_col} AS merged_at_str,
                {task_col} AS task_type
            FROM read_parquet('{swepb_pq.as_posix()}') s
            JOIN roster_repos rr ON LOWER(s.repo) = rr.repo_lower
            WHERE s.pull_number IS NOT NULL
            """
        ).fetchall()
        raw_counts["SWE_PolyBench"] = len(rows)
        for r_low, pnum, merged_at_str, task_type in rows:
            candidates_by_key[(str(r_low), int(pnum))].append(
                {
                    "author_origin": "Human_Engineer",
                    "agent_name": "human",
                    "merged_at": str(merged_at_str or ""),
                    "task_type": str(task_type or "unknown"),
                    "pr_shas": [],
                    "corpus": "SWE_PolyBench",
                }
            )
    else:
        artifacts["swe_polybench"] = _log_input_artifact(log, "swe_polybench", swepb_pq, 0)

    # 7. Zero-network PR churn lookup from AgenticPRs `pr_review_comments.parquet` (takes priority over AgenticFlict if both exist)
    rc_pq = paths.scratch_dir / "agentic_prs" / "pr_review_comments.parquet"
    if rc_pq.exists():
        rc_total = con.execute(f"SELECT COUNT(*) FROM read_parquet('{rc_pq.as_posix()}')").fetchone()[0]
        artifacts["agentic_prs_review_comments"] = _log_input_artifact(
            log, "agentic_prs_review_comments", rc_pq, int(rc_total)
        )
        rc_rows = con.execute(
            f"""
            SELECT
                LOWER(rc.repo_name) AS repo_lower,
                rc.number AS pr_number,
                MAX(CAST(COALESCE(rc.additions, 0) + COALESCE(rc.deletions, 0) AS BIGINT)) AS churn
            FROM read_parquet('{rc_pq.as_posix()}') rc
            JOIN roster_repos rr ON LOWER(rc.repo_name) = rr.repo_lower
            WHERE rc.number IS NOT NULL
              AND (rc.additions IS NOT NULL OR rc.deletions IS NOT NULL)
            GROUP BY 1, 2
            """
        ).fetchall()
        for r_low, pnum, churn in rc_rows:
            churn_cache[(str(r_low), int(pnum))] = (max(0, int(churn)), "AgenticPRs")
    else:
        artifacts["agentic_prs_review_comments"] = _log_input_artifact(
            log, "agentic_prs_review_comments", rc_pq, 0
        )

    prs_by_repo_lower, dedup_stats = _merge_pr_records(candidates_by_key, roster_by_lower)
    log.info(
        "PR Ingestion & Deduplication complete: raw_counts=%s | unique_dedup=%d (Coding_Agent=%d, Human_Engineer=%d, cross_arm_resolved_to_agent=%d, multi_corpus=%d) | churn_cache=%d",
        raw_counts,
        dedup_stats["unique_prs_dedup"],
        dedup_stats["coding_agent_prs"],
        dedup_stats["human_engineer_prs"],
        dedup_stats["cross_arm_conflicts_resolved_to_agent"],
        dedup_stats["multi_corpus_overlaps"],
        len(churn_cache),
    )
    return prs_by_repo_lower, churn_cache, artifacts, {**raw_counts, **dedup_stats}


def _is_bot_or_agent_author(author: str, author_email: str = "") -> bool:
    """Return True if a git commit author/email or PR actor matches bot or coding-agent signatures."""
    a_low = (author or "").strip().lower()
    e_low = (author_email or "").strip().lower()
    if not a_low:
        return True
    if any(tok in a_low for tok in _AGENT_BOT_SUBSTRINGS) or any(tok in e_low for tok in _AGENT_BOT_SUBSTRINGS):
        return True
    if _AUTHOR_BOT_WORD_RE.search(a_low) or _AUTHOR_BOT_WORD_RE.search(e_low):
        return True
    return False


def _is_bot_or_agent_commit(author: str, author_email: str, subject: str, body: str) -> bool:
    """Return True if commit author, email, subject, or co-author/generator trailer indicates a bot or AI agent."""
    if _is_bot_or_agent_author(author, author_email):
        return True
    if _SUBJECT_AGENT_BOT_RE.search(subject or ""):
        return True
    if _BODY_TRAILER_AGENT_RE.search(body or ""):
        return True
    return False


def load_known_agent_pr_nums_by_repo(
    paths: PolyglotPathConfig,
    roster_by_lower: dict[str, dict[str, str]],
    log: Any,
) -> dict[str, set[int]]:
    """
    Build per-repo exclusion sets containing EVERY `pr_number` associated with ANY coding
    agent across ALL ingested corpora (`AIDev`, `AgenticPRs`, `AgenticFlict`, `CodAGE`,
    and any non-human entries in `SWE-PolyBench` / `AIDev_HumanBaseline`), including unmerged PRs.
    """
    con = duckdb.connect()
    con.execute("CREATE TEMP TABLE roster_repos (repo_lower VARCHAR)")
    con.executemany(
        "INSERT INTO roster_repos VALUES (?)",
        [(r_low,) for r_low in sorted(roster_by_lower.keys())],
    )

    known_by_repo: dict[str, set[int]] = defaultdict(set)
    corpus_counts: dict[str, int] = {}

    aidev_dir = paths.scratch_dir / "aidev"
    aidev_pr_pq = aidev_dir / "pull_request.parquet"
    aidev_hpr_pq = aidev_dir / "human_pull_request.parquet"
    aidev_repo_pq = aidev_dir / "repository.parquet"

    if aidev_pr_pq.exists():
        if aidev_repo_pq.exists():
            rows = con.execute(
                f"""
                SELECT
                    LOWER(
                        COALESCE(
                            r.full_name,
                            REGEXP_REPLACE(p.repo_url, '^https?://(api\\.)?github\\.com/(repos/)?', '')
                        )
                    ) AS repo_lower,
                    CAST(p.number AS BIGINT) AS pr_number
                FROM read_parquet('{aidev_pr_pq.as_posix()}') p
                LEFT JOIN read_parquet('{aidev_repo_pq.as_posix()}') r ON p.repo_id = r.id
                JOIN roster_repos rr
                  ON LOWER(
                         COALESCE(
                             r.full_name,
                             REGEXP_REPLACE(p.repo_url, '^https?://(api\\.)?github\\.com/(repos/)?', '')
                         )
                     ) = rr.repo_lower
                WHERE p.number IS NOT NULL
                """
            ).fetchall()
        else:
            rows = con.execute(
                f"""
                SELECT
                    LOWER(REGEXP_REPLACE(p.repo_url, '^https?://(api\\.)?github\\.com/(repos/)?', '')) AS repo_lower,
                    CAST(p.number AS BIGINT) AS pr_number
                FROM read_parquet('{aidev_pr_pq.as_posix()}') p
                JOIN roster_repos rr
                  ON LOWER(REGEXP_REPLACE(p.repo_url, '^https?://(api\\.)?github\\.com/(repos/)?', '')) = rr.repo_lower
                WHERE p.number IS NOT NULL
                """
            ).fetchall()
        corpus_counts["AIDev_all"] = len(rows)
        for r_low, pnum in rows:
            known_by_repo[str(r_low)].add(int(pnum))

    if aidev_hpr_pq.exists():
        hpr_cols = {
            r[0].lower()
            for r in con.execute(f"DESCRIBE SELECT * FROM read_parquet('{aidev_hpr_pq.as_posix()}')").fetchall()
        }
        if "agent" in hpr_cols:
            repo_expr = (
                "LOWER(COALESCE(r.full_name, REGEXP_REPLACE(h.repo_url, '^https?://(api\\.)?github\\.com/(repos/)?', '')))"
                if aidev_repo_pq.exists()
                else "LOWER(REGEXP_REPLACE(h.repo_url, '^https?://(api\\.)?github\\.com/(repos/)?', ''))"
            )
            repo_join = (
                f"LEFT JOIN read_parquet('{aidev_repo_pq.as_posix()}') r ON LOWER(h.repo_url) = LOWER(r.url)"
                if aidev_repo_pq.exists()
                else ""
            )
            rows = con.execute(
                f"""
                SELECT {repo_expr} AS repo_lower, CAST(h.number AS BIGINT) AS pr_number
                FROM read_parquet('{aidev_hpr_pq.as_posix()}') h
                {repo_join}
                JOIN roster_repos rr ON {repo_expr} = rr.repo_lower
                WHERE h.number IS NOT NULL
                  AND LOWER(COALESCE(h.agent, '')) NOT IN ('human', '')
                """
            ).fetchall()
            corpus_counts["AIDev_human_table_nonhuman"] = len(rows)
            for r_low, pnum in rows:
                known_by_repo[str(r_low)].add(int(pnum))

    tq_pq = paths.scratch_dir / "agentic_prs" / "pr_test_quality.parquet"
    if tq_pq.exists():
        rows = con.execute(
            f"""
            SELECT LOWER(tq.repo_name) AS repo_lower, CAST(tq.number AS BIGINT) AS pr_number
            FROM read_parquet('{tq_pq.as_posix()}') tq
            JOIN roster_repos rr ON LOWER(tq.repo_name) = rr.repo_lower
            WHERE tq.is_agent = true AND tq.number IS NOT NULL
            """
        ).fetchall()
        corpus_counts["AgenticPRs_all_agent"] = len(rows)
        for r_low, pnum in rows:
            known_by_repo[str(r_low)].add(int(pnum))

    af_csv = paths.scratch_dir / "agenticflict" / "data" / "clean" / "agenticflict_pr_clean.csv"
    if af_csv.exists():
        rows = con.execute(
            f"""
            SELECT LOWER(af.repo_full_name) AS repo_lower, CAST(af.pr_number AS BIGINT) AS pr_number
            FROM read_csv('{af_csv.as_posix()}', quote='"', escape='"', header=true) af
            JOIN roster_repos rr ON LOWER(af.repo_full_name) = rr.repo_lower
            WHERE LOWER(COALESCE(af.agent, '')) NOT IN ('human', '')
              AND af.pr_number IS NOT NULL
            """
        ).fetchall()
        corpus_counts["AgenticFlict_all_agent"] = len(rows)
        for r_low, pnum in rows:
            known_by_repo[str(r_low)].add(int(pnum))

    codage_pq = paths.scratch_dir / "codage" / "codage_pr_sample.parquet"
    if codage_pq.exists():
        rows = con.execute(
            f"""
            SELECT LOWER(c.repo_name) AS repo_lower, CAST(c.pr_number AS BIGINT) AS pr_number
            FROM read_parquet('{codage_pq.as_posix()}') c
            JOIN roster_repos rr ON LOWER(c.repo_name) = rr.repo_lower
            WHERE c.pr_number IS NOT NULL
              AND LOWER(COALESCE(c.agent_type, '')) != 'human'
            """
        ).fetchall()
        corpus_counts["CodAGE_all_agent"] = len(rows)
        for r_low, pnum in rows:
            known_by_repo[str(r_low)].add(int(pnum))

    swepb_pq = paths.scratch_dir / "swebench" / "swe_polybench.parquet"
    if swepb_pq.exists():
        swe_cols = {
            r[0].lower()
            for r in con.execute(f"DESCRIBE SELECT * FROM read_parquet('{swepb_pq.as_posix()}')").fetchall()
        }
        if "agent" in swe_cols or "is_agent" in swe_cols:
            pred = (
                "LOWER(COALESCE(s.agent, '')) NOT IN ('human', '')"
                if "agent" in swe_cols
                else "s.is_agent = true"
            )
            rows = con.execute(
                f"""
                SELECT LOWER(s.repo) AS repo_lower, CAST(s.pull_number AS BIGINT) AS pr_number
                FROM read_parquet('{swepb_pq.as_posix()}') s
                JOIN roster_repos rr ON LOWER(s.repo) = rr.repo_lower
                WHERE s.pull_number IS NOT NULL AND {pred}
                """
            ).fetchall()
            corpus_counts["SWE_PolyBench_agent"] = len(rows)
            for r_low, pnum in rows:
                known_by_repo[str(r_low)].add(int(pnum))

    total_unique = sum(len(v) for v in known_by_repo.values())
    log.info(
        "Known coding-agent PR exclusion map built (including unmerged): repos=%d | unique_agent_prs=%d | by_corpus=%s",
        len(known_by_repo),
        total_unique,
        corpus_counts,
    )
    return known_by_repo


def extract_subject_pr_nums(subj: str, is_revert: bool) -> set[int]:
    """
    Extract PR numbers strictly from commit subject `subj`.
    When `is_revert` is True, strip quoted `"..."` / `'...'` substrings first so
    reverted PR numbers are never falsely bound to the revert commit itself.
    When `is_revert` is False, also recognize gitmoji-prefixed PR subjects (`:art: #3655 ...`).
    """
    scan_text = subj
    if is_revert:
        scan_text = re.sub(r'^(revert\s+)"(.+)"(.*)$', r"\1 \3", scan_text, flags=re.I)
        scan_text = re.sub(r"^(revert\s+)'(.+)'(.*)$", r"\1 \3", scan_text, flags=re.I)
        scan_text = re.sub(r'"[^"]*"', " ", scan_text)
        scan_text = re.sub(r"(?:^|\s)'[^']*'", " ", scan_text)
    pr_nums: set[int] = set()
    for m in PR_NUM_IN_SUBJECT_RE.finditer(scan_text):
        num_str = m.group(1) or m.group(2)
        if num_str:
            pr_nums.add(int(num_str))
    if not is_revert:
        gm = GITMOJI_PREFIX_PR_RE.match(scan_text.strip())
        if gm and gm.group(1):
            pr_nums.add(int(gm.group(1)))
    return pr_nums


def extract_repo_commit_history(bare_dir: Path) -> list[dict[str, Any]]:
    """
    Extract chronological HEAD-reachable commits using:
      `git -C <bare_dir> -c credential.helper= -c gc.auto=0 -c diff.renames=false log --diff-merges=first-parent --no-renames --since=2023-06-01 -n 120000 ... --name-only HEAD`
    falling back without `--since` with `-n 25000` if needed. Never passes global `--numstat`.
    Using `--diff-merges=first-parent` keeps all branch commits reachable from `HEAD` while
    emitting strictly one block per merge commit diffed only against parent 1.
    """
    fmt = "__COMMIT__%H\x1f%cI\x1f%an\x1f%ae\x1f%s\x1f%b__FILES__"
    git_env = _anonymous_git_env()

    p = subprocess.run(
        [
            "git",
            "-C",
            str(bare_dir),
            "-c",
            "credential.helper=",
            "-c",
            "gc.auto=0",
            "-c",
            "diff.renames=false",
            "log",
            "--diff-merges=first-parent",
            "--no-renames",
            "--since=2023-06-01",
            "-n",
            "120000",
            f"--format={fmt}",
            "--name-only",
            "HEAD",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=240,
        check=False,
        env=git_env,
    )
    if p.returncode != 0 or not p.stdout.strip():
        p = subprocess.run(
            [
                "git",
                "-C",
                str(bare_dir),
                "-c",
                "credential.helper=",
                "-c",
                "gc.auto=0",
                "-c",
                "diff.renames=false",
                "log",
                "--diff-merges=first-parent",
                "--no-renames",
                "-n",
                "25000",
                f"--format={fmt}",
                "--name-only",
                "HEAD",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=180,
            check=False,
            env=git_env,
        )
        if p.returncode != 0 or not p.stdout.strip():
            return []

    commits: list[dict[str, Any]] = []
    for ch in p.stdout.split("__COMMIT__"):
        ch = ch.strip()
        if not ch or "__FILES__" not in ch:
            continue
        header, files_blob = ch.split("__FILES__", 1)
        parts = header.split("\x1f")
        if len(parts) < 5:
            continue
        sha = parts[0].strip()
        ts_str = parts[1].strip()
        dt = parse_iso_ts(ts_str)
        if dt is None:
            continue
        author = parts[2].strip()
        author_email = parts[3].strip()
        subj = parts[4].strip()
        body = "\x1f".join(parts[5:]).strip() if len(parts) > 5 else ""
        files = [ln.strip() for ln in files_blob.splitlines() if ln.strip()]

        src_files = {f for f in files if not TEST_PATH_RE.search(f)}
        test_files = {f for f in files if TEST_PATH_RE.search(f)}
        iac_files = {f for f in files if IAC_BOUNDARY_RE.search(f)}

        is_revert = bool(re.search(r"\brevert\b", subj, re.I))
        pr_nums = extract_subject_pr_nums(subj, is_revert=is_revert)

        reverted_prs: set[int] = set()
        reverted_shas: set[str] = set()
        if is_revert:
            for m in REVERT_PR_RE.finditer(subj + " " + body):
                if m.group(1):
                    reverted_prs.add(int(m.group(1)))
                if m.group(2):
                    reverted_shas.add(m.group(2).lower())

        is_bugfix = bool(BUGFIX_SUBJECT_RE.search(subj)) and not bool(NON_BUG_EXCLUSION_RE.search(subj))
        is_bot_or_agent_commit = _is_bot_or_agent_commit(author, author_email, subj, body)

        commits.append(
            {
                "sha": sha,
                "dt": dt,
                "ts_iso": ts_str,
                "author": author,
                "author_email": author_email,
                "subject": subj[:240],
                "files": files,
                "src_files": src_files,
                "test_files": test_files,
                "iac_files": iac_files,
                "pr_nums": pr_nums,
                "is_revert": is_revert,
                "reverted_prs": reverted_prs,
                "reverted_shas": reverted_shas,
                "is_bugfix": is_bugfix,
                "is_bot_or_agent_commit": is_bot_or_agent_commit,
            }
        )

    commits.sort(key=lambda c: c["dt"])
    return commits


def resolve_commit_index_for_pr(
    pr: dict[str, Any],
    commits: list[dict[str, Any]],
    pr_num_to_candidates: dict[int, list[int]],
    sha_to_idx: dict[str, int],
) -> tuple[int | None, bool]:
    """
    Resolve `c_idx` for a PR:
      1. Check `pr_shas` in `sha_to_idx`.
      2. Otherwise pick from `pr_num_to_candidates[pr_number]`, disambiguating multi-candidate
         matches by closest `merged_at` within +/-7 days (or earliest candidate if missing).
    """
    for psha in reversed(pr.get("pr_shas") or []):
        if psha in sha_to_idx:
            return sha_to_idx[psha], False

    pnum = int(pr["pr_number"])
    cands = pr_num_to_candidates.get(pnum, [])
    if not cands:
        return None, False
    if len(cands) == 1:
        return cands[0], False

    merged_dt = parse_iso_ts(pr.get("merged_at"))
    if merged_dt is not None:
        within_7d = [
            idx
            for idx in cands
            if abs((commits[idx]["dt"] - merged_dt).total_seconds()) <= 7 * 86400
        ]
        if within_7d:
            best = min(
                within_7d,
                key=lambda idx: abs((commits[idx]["dt"] - merged_dt).total_seconds()),
            )
            return best, True
    return cands[0], True


def fetch_batched_commit_churn(
    bare_dir: Path,
    shas: list[str],
    log: Any,
    repo_full_name: str,
) -> dict[str, int]:
    """
    Fetch `insertions + deletions` per matched commit SHA in chunks of 20 using
    `git -C <bare_dir> -c credential.helper= -c gc.auto=0 -c diff.renames=false log --no-walk --no-renames -m --first-parent --numstat --format=__CHURN__%H <shas>`.
    Falls back to per-SHA queries on chunk timeout/error and defaults only unrecoverable SHAs to `0`.
    """
    churn_by_sha: dict[str, int] = {sha: 0 for sha in shas}
    if not shas:
        return churn_by_sha

    git_env = _anonymous_git_env()

    def _run_numstat_batch(batch_shas: list[str], timeout_s: int) -> tuple[bool, str, str]:
        try:
            proc = subprocess.run(
                [
                    "git",
                    "-C",
                    str(bare_dir),
                    "-c",
                    "credential.helper=",
                    "-c",
                    "gc.auto=0",
                    "-c",
                    "diff.renames=false",
                    "log",
                    "--no-walk",
                    "--no-renames",
                    "-m",
                    "--first-parent",
                    "--numstat",
                    "--format=__CHURN__%H",
                    *batch_shas,
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout_s,
                check=False,
                env=git_env,
            )
            if proc.returncode != 0:
                return False, "", f"code={proc.returncode}"
            return True, proc.stdout, ""
        except Exception as exc:
            return False, "", str(exc)

    def _parse_numstat_stdout(stdout_text: str) -> None:
        cur_sha: str | None = None
        for raw_line in stdout_text.splitlines():
            stripped = raw_line.strip()
            if not stripped:
                continue
            if stripped.startswith("__CHURN__"):
                cur_sha = stripped[len("__CHURN__") :].strip()
                churn_by_sha.setdefault(cur_sha, 0)
                continue
            if cur_sha is None:
                continue
            parts = stripped.split("\t")
            if len(parts) >= 2 and parts[0].isdigit() and parts[1].isdigit():
                churn_by_sha[cur_sha] += int(parts[0]) + int(parts[1])

    for start in range(0, len(shas), 20):
        chunk = shas[start : start + 20]
        ok, stdout_text, err_msg = _run_numstat_batch(chunk, timeout_s=60)
        if ok:
            _parse_numstat_stdout(stdout_text)
            continue
        log.warning(
            "  [%s] Batched numstat (%s) for %d SHAs; falling back per-SHA.",
            repo_full_name,
            err_msg,
            len(chunk),
        )
        for single_sha in chunk:
            s_ok, s_out, s_err = _run_numstat_batch([single_sha], timeout_s=20)
            if s_ok:
                _parse_numstat_stdout(s_out)
            else:
                log.warning(
                    "  [%s] Per-SHA numstat skipped for %s (%s); defaulting to 0.",
                    repo_full_name,
                    single_sha[:12],
                    s_err,
                )
    return churn_by_sha


def _get_earliest_repo_commit_dt(bare_dir: Path, fallback_dt: datetime.datetime) -> datetime.datetime:
    """Resolve earliest root commit UTC timestamp in `bare_dir` cleanly via zero-blob rev-list."""
    git_env = _anonymous_git_env()
    try:
        proc = subprocess.run(
            [
                "git",
                "-C",
                str(bare_dir),
                "-c",
                "credential.helper=",
                "-c",
                "gc.auto=0",
                "rev-list",
                "--max-parents=0",
                "--format=%cI",
                "HEAD",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
            check=False,
            env=git_env,
        )
        if proc.returncode == 0 and proc.stdout:
            dts: list[datetime.datetime] = []
            for line in proc.stdout.splitlines():
                s = line.strip()
                if not s or s.startswith("commit "):
                    continue
                dt = parse_iso_ts(s)
                if dt is not None:
                    dts.append(dt)
            if dts:
                return min(dts)
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        logging.getLogger("m02_paired_polyglot_szz_engine").debug(
            "Root commit lookup failed for %s: %s", bare_dir.name, exc
        )
    return fallback_dt


def _classify_agent_family(author_origin: str, agent_name: str, is_bot_baseline: int) -> str:
    """Normalize PR actor into durable agent-family or human-baseline stratum."""
    if is_bot_baseline == 1:
        return "Bot_Baseline"
    if author_origin != "Coding_Agent":
        return "Human_Engineer"
    low = (agent_name or "").strip().lower()
    if "codex" in low:
        return "OpenAI_Codex"
    if "copilot" in low:
        return "Copilot"
    if "devin" in low:
        return "Devin"
    if "cursor" in low:
        return "Cursor"
    if "claude" in low:
        return "Claude_Code"
    if "agenticprs" in low:
        return "AgenticPRs_Agent"
    return "Other_Agent"


def _augment_java_baregit_human_prs(
    *,
    repo_meta: dict[str, str],
    commits: list[dict[str, Any]],
    matched_items: list[tuple[dict[str, Any], int]],
    repo_prs: list[dict[str, Any]],
    max_repo_dt: datetime.datetime,
    known_agent_pr_nums: set[int] | None,
    missing_shas: list[str],
    seen_missing: set[str],
    churn_cache: dict[tuple[str, int], tuple[int, str]],
    log: Any,
) -> tuple[int, int]:
    """
    Pair Java repositories with verifiable same-window, same-repo Human_Engineer PRs
    from first-parent bare-git history (`source_corpus = 'BareGit_SameWindow_Human'`).
    Returns `(candidates_count, added_count)` and appends selected PRs in-place.
    """
    rname = repo_meta["repo_full_name"]
    r_low = repo_meta["repo_lower"]

    ag_dts = [
        (parse_iso_ts(pr.get("merged_at")) or commits[c_idx]["dt"])
        for pr, c_idx in matched_items
        if pr["author_origin"] == "Coding_Agent"
    ]
    n_ag_matched = len(ag_dts)
    if n_ag_matched < 1:
        return 0, 0

    n_hu_existing = 0
    for pr, c_idx in matched_items:
        if pr["author_origin"] != "Human_Engineer":
            continue
        if len(commits[c_idx]["src_files"]) < 1:
            continue
        hu_dt = parse_iso_ts(pr.get("merged_at")) or commits[c_idx]["dt"]
        if (max_repo_dt - hu_dt).total_seconds() < 30 * 86400:
            continue
        if _is_bot_or_agent_author(pr.get("agent_name") or ""):
            continue
        n_hu_existing += 1

    target_cap = min(200, max(40, 4 * n_ag_matched))
    cap = max(0, target_cap - n_hu_existing)
    if n_hu_existing >= max(30, 3 * n_ag_matched) or cap <= 0:
        return 0, 0

    win_start = min(ag_dts) - datetime.timedelta(days=30)
    win_end = min(
        max(ag_dts) + datetime.timedelta(days=30),
        max_repo_dt - datetime.timedelta(days=30),
    )
    if win_start > win_end:
        return 0, 0

    existing_pr_nums_in_repo = {int(pr["pr_number"]) for pr in repo_prs}
    matched_c_indices = {c_idx for _, c_idx in matched_items}
    agent_pr_nums_excl = known_agent_pr_nums or set()
    bot_commit_pr_nums = {
        pnum
        for cm in commits
        if not cm["is_revert"]
        and len(cm["pr_nums"]) == 1
        and cm.get("is_bot_or_agent_commit")
        for pnum in cm["pr_nums"]
    }

    candidates_by_pnum: dict[int, int] = {}
    for c_idx, cm in enumerate(commits):
        if cm["dt"] < win_start:
            continue
        if cm["dt"] > win_end:
            break
        if c_idx in matched_c_indices:
            continue
        if cm["is_revert"]:
            continue
        if len(cm["pr_nums"]) != 1:
            continue
        if len(cm["src_files"]) < 1:
            continue
        if cm.get("is_bot_or_agent_commit") or _is_bot_or_agent_author(
            cm.get("author", ""), cm.get("author_email", "")
        ):
            continue
        pnum = next(iter(cm["pr_nums"]))
        if (
            pnum in agent_pr_nums_excl
            or pnum in existing_pr_nums_in_repo
            or pnum in bot_commit_pr_nums
        ):
            continue
        if pnum not in candidates_by_pnum:
            candidates_by_pnum[pnum] = c_idx

    n_candidates = len(candidates_by_pnum)
    if n_candidates == 0:
        return 0, 0

    ordered_candidates = sorted(
        candidates_by_pnum.items(),
        key=lambda kv: (hashlib.sha256(f"{r_low}::{kv[0]}".encode("utf-8")).hexdigest(), kv[0]),
    )
    selected = ordered_candidates[:cap]

    for pnum, c_idx in selected:
        cm = commits[c_idx]
        pr_rec: dict[str, Any] = {
            "repo_full_name": rname,
            "repo_lower": r_low,
            "pr_number": int(pnum),
            "pr_url": f"https://github.com/{rname}/pull/{int(pnum)}",
            "author_origin": "Human_Engineer",
            "agent_name": cm["author"],
            "source_corpus": "BareGit_SameWindow_Human",
            "merged_at": cm["ts_iso"],
            "merge_commit_sha": cm["sha"],
            "task_type": "unknown",
            "pr_shas": [cm["sha"]],
            "is_bot_baseline": 0,
        }
        matched_items.append((pr_rec, c_idx))
        key = (r_low, int(pnum))
        if key not in churn_cache:
            sha = cm["sha"]
            if sha not in seen_missing:
                seen_missing.add(sha)
                missing_shas.append(sha)

    log.info(
        "  [%s] BareGit_SameWindow_Human pairing: ag_matched=%d | hu_clean=%d | win=[%s..%s] | candidates=%d -> added=%d (cap=%d)",
        rname,
        n_ag_matched,
        n_hu_existing,
        win_start.date().isoformat(),
        win_end.date().isoformat(),
        n_candidates,
        len(selected),
        cap,
    )
    return n_candidates, len(selected)


def process_single_polyglot_repo(
    repo_meta: dict[str, str],
    bare_dir: Path,
    repo_prs: list[dict[str, Any]],
    churn_cache: dict[tuple[str, int], tuple[int, str]],
    shield_meta: dict[str, str],
    shield_fields: list[str],
    log: Any,
    shield_timeline: dict[str, list[dict[str, Any]]] | None = None,
    known_agent_pr_nums: set[int] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Run commit-history extraction, PR matching, batched churn, and SZZ windowing for one repo."""
    rname = repo_meta["repo_full_name"]
    r_low = repo_meta["repo_lower"]
    repo_lang = repo_meta["repo_language"]
    regime = repo_meta["language_regime"]

    stat_counts = {
        "prs_attempted": len(repo_prs),
        "prs_matched": 0,
        "multi_candidate_disambiguated": 0,
        "churn_cache_hits": 0,
        "churn_git_fetched": 0,
        "baregit_java_human_candidates": 0,
        "baregit_java_human_added": 0,
        "baregit_java_repos_augmented": 0,
        "total_rows_emitted": 0,
    }
    if not repo_prs:
        return [], stat_counts

    commits = extract_repo_commit_history(bare_dir)
    if not commits:
        log.warning("  [%s] No mainline commits extracted from %s.", rname, bare_dir)
        return [], stat_counts

    commit_dts = [cm["dt"] for cm in commits]
    earliest_repo_dt = _get_earliest_repo_commit_dt(bare_dir, commits[0]["dt"])
    max_repo_dt = commits[-1]["dt"]

    pr_num_to_candidates: dict[int, list[int]] = defaultdict(list)
    sha_to_idx: dict[str, int] = {}
    for idx, cm in enumerate(commits):
        sha_to_idx[cm["sha"]] = idx
        if not cm["is_revert"]:
            for pnum in cm["pr_nums"]:
                pr_num_to_candidates[pnum].append(idx)

    matched_items: list[tuple[dict[str, Any], int]] = []
    missing_shas: list[str] = []
    seen_missing: set[str] = set()

    for pr in repo_prs:
        c_idx, was_disambig = resolve_commit_index_for_pr(
            pr=pr,
            commits=commits,
            pr_num_to_candidates=pr_num_to_candidates,
            sha_to_idx=sha_to_idx,
        )
        if was_disambig:
            stat_counts["multi_candidate_disambiguated"] += 1
        if c_idx is None:
            continue
        matched_items.append((pr, c_idx))
        key = (r_low, int(pr["pr_number"]))
        if key not in churn_cache:
            sha = commits[c_idx]["sha"]
            if sha not in seen_missing:
                seen_missing.add(sha)
                missing_shas.append(sha)

    stat_counts["prs_matched"] = len(matched_items)
    if repo_lang == "Java":
        bg_cands, bg_added = _augment_java_baregit_human_prs(
            repo_meta=repo_meta,
            commits=commits,
            matched_items=matched_items,
            repo_prs=repo_prs,
            max_repo_dt=max_repo_dt,
            known_agent_pr_nums=known_agent_pr_nums,
            missing_shas=missing_shas,
            seen_missing=seen_missing,
            churn_cache=churn_cache,
            log=log,
        )
        stat_counts["baregit_java_human_candidates"] = bg_cands
        stat_counts["baregit_java_human_added"] = bg_added
        stat_counts["baregit_java_repos_augmented"] = 1 if bg_added > 0 else 0

    stat_counts["total_rows_emitted"] = len(matched_items)
    git_churn_by_sha = fetch_batched_commit_churn(bare_dir, missing_shas, log, rname)

    target_exts = tuple(ext.lower() for ext in PR_SOURCE_EXT_BY_LANG.get(repo_lang, ()))
    repo_rows: list[dict[str, Any]] = []

    for pr, c_idx in matched_items:
        pnum = int(pr["pr_number"])
        target_cm = commits[c_idx]
        merged_dt = parse_iso_ts(pr.get("merged_at")) or target_cm["dt"]
        merged_at_out = pr["merged_at"] if parse_iso_ts(pr.get("merged_at")) is not None else target_cm["ts_iso"]

        src_files = target_cm["src_files"]
        src_cnt = len(src_files)

        uncensored_14d = int((max_repo_dt - merged_dt).total_seconds() >= 14 * 86400)
        uncensored_30d = int((max_repo_dt - merged_dt).total_seconds() >= 30 * 86400)
        uncensored_60d = int((max_repo_dt - merged_dt).total_seconds() >= 60 * 86400)
        uncensored_90d = int((max_repo_dt - merged_dt).total_seconds() >= 90 * 86400)
        # Strict censoring monotonicity safeguard
        uncensored_30d = min(uncensored_30d, uncensored_14d)
        uncensored_60d = min(uncensored_60d, uncensored_30d)
        uncensored_90d = min(uncensored_90d, uncensored_60d)

        # Pre-PR hotspots strictly in [-30.0, 0.0) days before merged_dt
        # plus Conway 90d distinct committers & Lehman repo age
        pre_pr_14d_hotspot_fixes = 0
        pre_pr_30d_hotspot_fixes = 0
        pre_pr_30d_hotspot_commits = 0
        lo_90 = bisect.bisect_left(commit_dts, merged_dt - datetime.timedelta(days=90))
        hi_pre = bisect.bisect_left(commit_dts, merged_dt)
        distinct_authors_90d = {
            commits[pre_idx]["author"].strip().lower()
            for pre_idx in range(lo_90, hi_pre)
            if pre_idx != c_idx and commits[pre_idx]["author"].strip()
        }
        pre_pr_90d_distinct_authors = len(distinct_authors_90d)
        repo_age_days = round(max(0.0, (merged_dt - earliest_repo_dt).total_seconds() / 86400.0), 2)

        if src_files:
            lo_pre = bisect.bisect_left(commit_dts, merged_dt - datetime.timedelta(days=30))
            for pre_idx in range(lo_pre, hi_pre):
                if pre_idx == c_idx:
                    continue
                pre_cm = commits[pre_idx]
                pre_delta_days = (pre_cm["dt"] - merged_dt).total_seconds() / 86400.0
                if not (-30.0 <= pre_delta_days < 0.0):
                    continue
                if src_files & pre_cm["src_files"]:
                    pre_pr_30d_hotspot_commits += 1
                    if pre_cm["is_bugfix"]:
                        pre_pr_30d_hotspot_fixes += 1
                        if pre_delta_days >= -14.0:
                            pre_pr_14d_hotspot_fixes += 1

        # Post-merge SZZ window strictly in (0.0, 90.0] days after merged_dt
        rev_14d = rev_30d = rev_60d = rev_90d = 0
        szz_14d = szz_30d = szz_60d = szz_90d = 0
        days_to_first_revert: float | None = None
        days_to_first_szz_fix: float | None = None
        first_szz_fix_sha = ""
        fixing_shas_30d: list[str] = []
        fixing_shas_30d_seen: set[str] = set()
        bugfixed_files_30d: set[str] = set()
        touched_files_14d: set[str] = set()
        touched_files_30d: set[str] = set()

        lo_post = bisect.bisect_right(commit_dts, merged_dt)
        hi_post = bisect.bisect_right(commit_dts, merged_dt + datetime.timedelta(days=90))
        for sub_idx in range(lo_post, hi_post):
            if sub_idx == c_idx:
                continue
            sub_cm = commits[sub_idx]
            delta_days = (sub_cm["dt"] - merged_dt).total_seconds() / 86400.0
            if delta_days <= 0.0:
                continue
            if delta_days > 90.0:
                break

            is_pr_revert = sub_cm["is_revert"] and (
                pnum in sub_cm["reverted_prs"]
                or any(target_cm["sha"].startswith(s) for s in sub_cm["reverted_shas"])
            )
            overlap = (src_files & sub_cm["src_files"]) if (sub_cm["is_bugfix"] and src_files) else set()

            if delta_days <= 30.0 and src_files:
                any_overlap = src_files & sub_cm["src_files"]
                if delta_days <= 14.0:
                    if any_overlap:
                        touched_files_14d |= any_overlap
                    if is_pr_revert:
                        touched_files_14d |= src_files
                if any_overlap:
                    touched_files_30d |= any_overlap
                if is_pr_revert:
                    touched_files_30d |= src_files

            if is_pr_revert:
                if days_to_first_revert is None:
                    days_to_first_revert = max(0.0001, round(delta_days, 4))
                if delta_days <= 14.0:
                    rev_14d = 1
                if delta_days <= 30.0:
                    rev_30d = 1
                if delta_days <= 60.0:
                    rev_60d = 1
                rev_90d = 1

            if is_pr_revert or overlap:
                if days_to_first_szz_fix is None:
                    days_to_first_szz_fix = max(0.0001, round(delta_days, 4))
                if delta_days <= 14.0:
                    szz_14d = 1
                if delta_days <= 30.0:
                    szz_30d = 1
                    if not first_szz_fix_sha:
                        first_szz_fix_sha = sub_cm["sha"]
                    if sub_cm["sha"] not in fixing_shas_30d_seen:
                        fixing_shas_30d_seen.add(sub_cm["sha"])
                        fixing_shas_30d.append(sub_cm["sha"])
                    bugfixed_files_30d |= src_files if is_pr_revert else overlap
                if delta_days <= 60.0:
                    szz_60d = 1
                szz_90d = 1

        file_survival_14d_pct = round(100.0 * (1.0 - len(touched_files_14d) / src_cnt), 2) if src_cnt > 0 else 100.0
        file_survival_30d_pct = round(100.0 * (1.0 - len(bugfixed_files_30d) / src_cnt), 2) if src_cnt > 0 else 100.0
        file_survival_30d_all_commits_pct = (
            round(100.0 * (1.0 - len(touched_files_30d) / src_cnt), 2) if src_cnt > 0 else 100.0
        )

        key = (r_low, pnum)
        if key in churn_cache:
            diff_churn, churn_source = churn_cache[key]
            stat_counts["churn_cache_hits"] += 1
        else:
            diff_churn = git_churn_by_sha.get(target_cm["sha"], 0)
            churn_source = "git_numstat"
            stat_counts["churn_git_fetched"] += 1

        dom_lang, _ = classify_pr_source_language(src_files)
        pr_touches_target_lang = int(
            bool(target_exts) and any(f.lower().endswith(target_exts) for f in src_files)
        )
        src_pkgs = {"/".join(f.split("/")[:2]) for f in src_files if f}
        all_pkgs = {"/".join(f.split("/")[:2]) for f in target_cm["files"] if f}
        cross_package_touch_count = len(src_pkgs) if src_pkgs else len(all_pkgs)

        agent_raw_low = (pr["agent_name"] or "").strip().lower()
        is_bot_baseline = int(
            pr["author_origin"] == "Human_Engineer"
            and ("[bot]" in agent_raw_low or "maestro" in agent_raw_low or agent_raw_low == "bot")
        )
        is_non_prod_repo = int(r_low in _NON_PROD_DOCS_REPOS)
        agent_family = _classify_agent_family(pr["author_origin"], pr["agent_name"], is_bot_baseline)
        merged_quarter = f"{merged_dt.year}-Q{(merged_dt.month - 1) // 3 + 1}"

        pit_res = resolve_shields_at_timestamp(r_low, merged_dt, shield_meta, shield_timeline)
        pit_gt = int(pit_res.get("pit_guardrail_tier", 0))
        pit_arch = int(pit_res.get("pit_has_arch_fitness_function", 0))
        pit_strict = int(pit_res.get("pit_has_strict_compiler_warnings", 0))
        pit_null = int(pit_res.get("pit_has_nullable_enable", 0))
        pit_stat = int(pit_res.get("pit_has_static_analyzer", 0))
        pit_has_strict_shield = 1 if (pit_gt >= 2 or pit_arch == 1 or pit_strict == 1) else 0

        head_gt = int(float(shield_meta.get("guardrail_tier") or 0))
        head_arch = int(float(shield_meta.get("has_arch_fitness_function") or 0))
        head_strict = int(float(shield_meta.get("has_strict_compiler_warnings") or 0))
        head_null = int(float(shield_meta.get("has_nullable_enable") or 0))
        head_stat = int(float(shield_meta.get("has_static_analyzer") or 0))
        shield_changed_post_pr = int(
            (pit_gt, pit_arch, pit_strict, pit_null, pit_stat)
            != (head_gt, head_arch, head_strict, head_null, head_stat)
        )

        row: dict[str, Any] = {
            "repo_full_name": rname,
            "repo_lower": r_low,
            "repo_language": repo_lang,
            "language_regime": regime,
            "pr_number": pnum,
            "pr_url": f"https://github.com/{rname}/pull/{pnum}",
            "author_origin": pr["author_origin"],
            "agent_name": pr["agent_name"],
            "agent_family": agent_family,
            "is_bot_baseline": is_bot_baseline,
            "is_non_prod_repo": is_non_prod_repo,
            "source_corpus": pr["source_corpus"],
            "task_type": pr["task_type"],
            "merge_commit_sha": target_cm["sha"],
            "merged_at": merged_at_out,
            "merged_quarter": merged_quarter,
            "diff_churn": diff_churn,
            "churn_source": churn_source,
            "files_changed": len(target_cm["files"]),
            "src_files_count": src_cnt,
            "test_files_count": len(target_cm["test_files"]),
            "cross_package_touch_count": cross_package_touch_count,
            "pre_pr_90d_distinct_authors": pre_pr_90d_distinct_authors,
            "repo_age_days": repo_age_days,
            "iac_boundary_touched": int(len(target_cm["iac_files"]) > 0),
            "pr_dominant_language": dom_lang,
            "pr_touches_target_lang": pr_touches_target_lang,
            "pre_pr_14d_hotspot_fixes": pre_pr_14d_hotspot_fixes,
            "pre_pr_30d_hotspot_fixes": pre_pr_30d_hotspot_fixes,
            "pre_pr_30d_hotspot_commits": pre_pr_30d_hotspot_commits,
            "uncensored_14d": uncensored_14d,
            "uncensored_30d": uncensored_30d,
            "uncensored_60d": uncensored_60d,
            "uncensored_90d": uncensored_90d,
            "reverted_14d": rev_14d,
            "reverted_30d": rev_30d,
            "reverted_60d": rev_60d,
            "reverted_90d": rev_90d,
            "szz_bugfix_14d": szz_14d,
            "szz_bugfix_30d": szz_30d,
            "szz_bugfix_60d": szz_60d,
            "szz_bugfix_90d": szz_90d,
            "file_survival_14d_pct": file_survival_14d_pct,
            "file_survival_30d_pct": file_survival_30d_pct,
            "file_survival_30d_all_commits_pct": file_survival_30d_all_commits_pct,
            "days_to_first_revert": "" if days_to_first_revert is None else days_to_first_revert,
            "days_to_first_szz_fix": "" if days_to_first_szz_fix is None else days_to_first_szz_fix,
            "first_szz_fix_sha": first_szz_fix_sha,
            "fixing_commit_shas": ";".join(fixing_shas_30d[:10]),
            "pit_guardrail_tier": pit_gt,
            "pit_has_arch_fitness_function": pit_arch,
            "pit_has_strict_compiler_warnings": pit_strict,
            "pit_has_nullable_enable": pit_null,
            "pit_has_static_analyzer": pit_stat,
            "pit_has_strict_shield": pit_has_strict_shield,
            "pit_resolution_source": str(pit_res.get("pit_resolution_source", "")),
            "shield_changed_post_pr": shield_changed_post_pr,
        }
        for sf in shield_fields:
            row[sf] = shield_meta.get(sf, "")
        repo_rows.append(row)

    return repo_rows, stat_counts


def _median(vals: list[float]) -> float | None:
    if not vals:
        return None
    s = sorted(vals)
    m = len(s)
    return round(s[m // 2] if m % 2 == 1 else 0.5 * (s[m // 2 - 1] + s[m // 2]), 2)


def _agg_window(grp: list[dict[str, Any]], window_days: int) -> dict[str, Any]:
    n = len(grp)
    rev_key = f"reverted_{window_days}d"
    szz_key = f"szz_bugfix_{window_days}d"
    cold = [r for r in grp if int(r["pre_pr_30d_hotspot_fixes"]) == 0]
    hot = [r for r in grp if int(r["pre_pr_30d_hotspot_fixes"]) > 0]
    tgt = [r for r in grp if int(r["pr_touches_target_lang"]) == 1]
    churns = [float(r["diff_churn"]) for r in grp]
    return {
        f"n_uncensored_{window_days}d": n,
        "n_touches_target_lang": len(tgt),
        f"reverted_{window_days}d_n": sum(int(r[rev_key]) for r in grp),
        f"reverted_{window_days}d_pct": round(100.0 * sum(int(r[rev_key]) for r in grp) / max(1, n), 2),
        f"szz_bugfix_{window_days}d_n": sum(int(r[szz_key]) for r in grp),
        f"szz_bugfix_{window_days}d_pct": round(100.0 * sum(int(r[szz_key]) for r in grp) / max(1, n), 2),
        "szz_bugfix_target_lang_pct": round(
            100.0 * sum(int(r[szz_key]) for r in tgt) / max(1, len(tgt)), 2
        )
        if tgt
        else None,
        "n_cold_file": len(cold),
        "szz_bugfix_cold_file_pct": round(
            100.0 * sum(int(r[szz_key]) for r in cold) / max(1, len(cold)), 2
        )
        if cold
        else None,
        "n_hot_file": len(hot),
        "szz_bugfix_hot_file_pct": round(
            100.0 * sum(int(r[szz_key]) for r in hot) / max(1, len(hot)), 2
        )
        if hot
        else None,
        "mean_file_survival_14d_pct": round(sum(float(r["file_survival_14d_pct"]) for r in grp) / max(1, n), 2),
        "mean_file_survival_30d_pct": round(sum(float(r["file_survival_30d_pct"]) for r in grp) / max(1, n), 2),
        "mean_pre_pr_30d_hotspot_fixes": round(
            sum(int(r["pre_pr_30d_hotspot_fixes"]) for r in grp) / max(1, n), 3
        ),
        "median_diff_churn": _median(churns),
    }


def _build_paired_coverage(rows: list[dict[str, Any]]) -> dict[str, Any]:
    by_lang_repo: dict[str, dict[str, dict[str, int]]] = defaultdict(
        lambda: defaultdict(lambda: {"Coding_Agent": 0, "Human_Engineer": 0})
    )
    for r in rows:
        if int(r["uncensored_30d"]) != 1:
            continue
        by_lang_repo[r["repo_language"]][r["repo_lower"]][r["author_origin"]] += 1

    out: dict[str, Any] = {}
    for lang, rmap in sorted(by_lang_repo.items()):
        paired_ge1 = [
            (repo, cnts)
            for repo, cnts in rmap.items()
            if cnts["Coding_Agent"] >= 1 and cnts["Human_Engineer"] >= 1
        ]
        paired_ge5 = [
            (repo, cnts)
            for repo, cnts in rmap.items()
            if cnts["Coding_Agent"] >= 5 and cnts["Human_Engineer"] >= 5
        ]
        out[lang] = {
            "total_repos_with_u30_prs": len(rmap),
            "paired_repos_ge1_per_arm": len(paired_ge1),
            "paired_repos_ge5_per_arm": len(paired_ge5),
            "paired_ge1_coding_agent_prs": sum(c["Coding_Agent"] for _, c in paired_ge1),
            "paired_ge1_human_engineer_prs": sum(c["Human_Engineer"] for _, c in paired_ge1),
            "paired_ge5_coding_agent_prs": sum(c["Coding_Agent"] for _, c in paired_ge5),
            "paired_ge5_human_engineer_prs": sum(c["Human_Engineer"] for _, c in paired_ge5),
        }
    return out


def run_m02(
    paths: PolyglotPathConfig | None = None,
    workers: int = 8,
) -> dict[str, Any]:
    """Execute Step M02 paired polyglot bare-git SZZ & churn attribution."""
    if paths is None:
        paths = get_polyglot_paths()
    paths.ensure_dirs()

    log, ts_log = setup_verbose_logger(
        "m02_paired_polyglot_szz_engine",
        paths.logs_dir,
        cumulative_filename="polyglot_execution.log",
    )
    log.info("Starting M02 Paired Polyglot Bare-Git SZZ Engine (ts_log=%s)", ts_log)

    roster_by_lower, shields_by_lower, shield_fields, meta_artifacts = _load_roster_and_shields(paths, log)
    shield_timeline = load_shield_timeline(paths=paths)
    prs_by_repo_lower, churn_cache, data_artifacts, pr_load_stats = load_roster_merged_prs_and_churn(
        paths, roster_by_lower, log
    )
    known_agent_pr_nums_by_repo = load_known_agent_pr_nums_by_repo(paths, roster_by_lower, log)

    cloned_tasks: list[tuple[dict[str, str], Path, list[dict[str, Any]]]] = []
    uncloned_repos: list[str] = []
    for r_low, repo_meta in sorted(roster_by_lower.items()):
        bare_dir = resolve_tier2_bare_dir(repo_meta["repo_full_name"], paths)
        if bare_dir is None:
            uncloned_repos.append(repo_meta["repo_full_name"])
            continue
        cloned_tasks.append((repo_meta, bare_dir, prs_by_repo_lower.get(r_low, [])))

    log.info(
        "Roster resolution: total=%d | cloned=%d | uncloned_skipped=%d",
        len(roster_by_lower),
        len(cloned_tasks),
        len(uncloned_repos),
    )

    all_rows: list[dict[str, Any]] = []
    agg_repo_stats = {
        "prs_attempted": 0,
        "prs_matched": 0,
        "multi_candidate_disambiguated": 0,
        "churn_cache_hits": 0,
        "churn_git_fetched": 0,
        "baregit_java_human_candidates": 0,
        "baregit_java_human_added": 0,
        "baregit_java_repos_augmented": 0,
        "total_rows_emitted": 0,
    }

    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        fut_map = {
            pool.submit(
                process_single_polyglot_repo,
                repo_meta,
                bare_dir,
                repo_prs,
                churn_cache,
                shields_by_lower.get(repo_meta["repo_lower"], {}),
                shield_fields,
                log,
                shield_timeline,
                known_agent_pr_nums_by_repo.get(repo_meta["repo_lower"], set()),
            ): repo_meta["repo_full_name"]
            for repo_meta, bare_dir, repo_prs in cloned_tasks
        }
        for idx, fut in enumerate(as_completed(fut_map), 1):
            rname = fut_map[fut]
            try:
                repo_rows, r_stats = fut.result()
                all_rows.extend(repo_rows)
                for k in agg_repo_stats:
                    agg_repo_stats[k] += r_stats.get(k, 0)
            except Exception as exc:
                log.warning("Error processing repo %s: %s", rname, exc)
            if idx % 20 == 0 or idx == len(cloned_tasks):
                log.info(
                    "  M02 SZZ progress: %d/%d repos | matched_prs=%d | baregit_java_human=%d | cache_hits=%d | git_numstat=%d",
                    idx,
                    len(cloned_tasks),
                    len(all_rows),
                    agg_repo_stats["baregit_java_human_added"],
                    agg_repo_stats["churn_cache_hits"],
                    agg_repo_stats["churn_git_fetched"],
                )

    all_rows.sort(key=lambda r: (r["repo_language"], r["repo_lower"], int(r["pr_number"])))

    out_csv = paths.tables_dir / "polyglot_szz_pr_ledger.csv"
    fieldnames = list(_BASE_LEDGER_FIELDS) + [c for c in shield_fields if c not in _BASE_LEDGER_FIELDS]
    write_csv_strict(out_csv, fieldnames, all_rows)
    out_csv_sha = compute_sha256(out_csv)
    log.info("Exported SZZ PR ledger: %s (rows=%d, sha256=%s)", out_csv, len(all_rows), out_csv_sha)

    for sample_idx, sample in enumerate(all_rows[:3], 1):
        log.info(
            "  Sample PR #%d: %s | pr=%s | origin=%s | lang=%s | churn=%s(%s) | u30=%s | szz30=%s | rev30=%s | sha=%s",
            sample_idx,
            sample["repo_full_name"],
            sample["pr_number"],
            sample["author_origin"],
            sample["repo_language"],
            sample["diff_churn"],
            sample["churn_source"],
            sample["uncensored_30d"],
            sample["szz_bugfix_30d"],
            sample["reverted_30d"],
            sample["merge_commit_sha"][:10],
        )

    by_lang_origin_14d: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_lang_origin_30d: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_regime_origin_30d: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_corpus_30d: dict[str, list[dict[str, Any]]] = defaultdict(list)

    for row in all_rows:
        lo_key = f"{row['repo_language']}::{row['author_origin']}"
        ro_key = f"{row['language_regime']}::{row['author_origin']}"
        if int(row["uncensored_14d"]) == 1:
            by_lang_origin_14d[lo_key].append(row)
        if int(row["uncensored_30d"]) == 1:
            by_lang_origin_30d[lo_key].append(row)
            by_regime_origin_30d[ro_key].append(row)
            for corp in str(row["source_corpus"]).split(";"):
                if corp:
                    by_corpus_30d[f"{corp}::{row['author_origin']}"].append(row)

    baregit_cands_total = int(agg_repo_stats["baregit_java_human_candidates"])
    baregit_added_total = int(agg_repo_stats["baregit_java_human_added"])
    baregit_repos_aug = int(agg_repo_stats["baregit_java_repos_augmented"])

    summary = {
        "execution_timestamp_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "ts_log_path": str(ts_log),
        "szz_methodology_note": (
            "Paired within-repo bare-git SZZ via `git -c gc.auto=0 -c diff.renames=false "
            "log --diff-merges=first-parent --no-renames --name-only HEAD` with revert-safe PR "
            "matching (`extract_subject_pr_nums`), strict censoring monotonicity "
            "(`uncensored_14d >= 30d >= 60d >= 90d`), pre-PR hotspots "
            "`-30.0 <= pre_delta_days < 0.0`, post-merge SZZ windows strictly `0.0 < delta_days <= W`, "
            "and deterministic zero-API bare-git same-window Java Human_Engineer pairing (`BareGit_SameWindow_Human`)."
        ),
        "input_artifacts": {**meta_artifacts, **data_artifacts},
        "roster_repos_count": len(roster_by_lower),
        "cloned_repos_scanned": len(cloned_tasks),
        "uncloned_repos_skipped": uncloned_repos,
        "pr_load_and_dedup_stats": pr_load_stats,
        "szz_matching_and_churn_stats": agg_repo_stats,
        "baregit_java_human_candidates_total": baregit_cands_total,
        "baregit_java_human_added_total": baregit_added_total,
        "baregit_java_repos_augmented": baregit_repos_aug,
        "attrition_conservation": {
            "repository_clones_linked": make_attrition_record(
                "m02_repository_clones_linked",
                len(roster_by_lower),
                len(cloned_tasks),
                "Tier-2 roster repositories to accessible bare clones scanned by SZZ.",
            ),
            "corpus_dedup_pr_loading": make_attrition_record(
                "m02_corpus_dedup_pr_loading",
                int(pr_load_stats["unique_prs_dedup"]) + int(pr_load_stats["multi_corpus_overlaps"]),
                int(pr_load_stats["unique_prs_dedup"]),
                "Raw cross-corpus PR rows deduplicated to unique (repo, pr_number) pairs.",
            ),
            "szz_merge_commit_matching": make_attrition_record(
                "m02_szz_merge_commit_matching",
                int(agg_repo_stats["prs_attempted"]),
                int(agg_repo_stats["prs_matched"]),
                "Deduplicated candidate PRs matched to first-parent bare-git merge commits in scanned clones.",
            ),
            "baregit_java_human_pairing": make_attrition_record(
                "m02_baregit_java_human_pairing",
                baregit_cands_total,
                baregit_added_total,
                "Eligible same-window first-parent bare-git Java Human_Engineer PR candidates retained after deterministic SHA-256 cap.",
            ),
        },
        "paired_repo_coverage_u30": _build_paired_coverage(all_rows),
        "by_language_and_origin_14d": {k: _agg_window(v, 14) for k, v in sorted(by_lang_origin_14d.items())},
        "by_language_and_origin_30d": {k: _agg_window(v, 30) for k, v in sorted(by_lang_origin_30d.items())},
        "by_regime_and_origin_30d": {k: _agg_window(v, 30) for k, v in sorted(by_regime_origin_30d.items())},
        "by_source_corpus_30d": {k: _agg_window(v, 30) for k, v in sorted(by_corpus_30d.items())},
        "outputs": {
            "polyglot_szz_pr_ledger_csv": str(out_csv),
            "polyglot_szz_pr_ledger_sha256": out_csv_sha,
            "polyglot_szz_pr_ledger_rows": len(all_rows),
        },
    }

    out_json = paths.results_dir / "polyglot_szz_summary.json"
    out_json.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    out_json_sha = compute_sha256(out_json)
    log.info("Exported SZZ summary JSON: %s (sha256=%s)", out_json, out_json_sha)
    log.info(
        "BareGit Java Human Pairing summary: repos_augmented=%d | candidates=%d | added=%d",
        baregit_repos_aug,
        baregit_cands_total,
        baregit_added_total,
    )

    for key, st in summary["by_language_and_origin_30d"].items():
        log.info(
            "  30d %-28s | n=%-5d | tgt=%-5d | szz30=%5.2f%% | rev30=%5.2f%% | cold30=%s | surv30=%5.2f%% | med_churn=%s",
            key,
            st["n_uncensored_30d"],
            st["n_touches_target_lang"],
            st["szz_bugfix_30d_pct"],
            st["reverted_30d_pct"],
            f"{st['szz_bugfix_cold_file_pct']:.2f}%" if st["szz_bugfix_cold_file_pct"] is not None else "n/a",
            st["mean_file_survival_30d_pct"],
            st["median_diff_churn"],
        )

    return summary


def main() -> None:
    parser = argparse.ArgumentParser(
        description="M02: Paired Polyglot Bare-Git SZZ Defect Attribution & Churn Engine"
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=8,
        help="Parallel worker threads for local bare-git SZZ scanning.",
    )
    args = parser.parse_args()
    run_m02(paths=None, workers=args.workers)


if __name__ == "__main__":
    main()
