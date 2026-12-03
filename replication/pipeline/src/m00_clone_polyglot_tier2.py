#!/usr/bin/env python3
"""
Step M00: Zero-API-Key Tier-2 Polyglot Modernization & Test-Quality Repo Roster + Bare-Git Cloner
==================================================================================================
Builds the balanced Tier-2 repository roster across Enterprise Managed/OO (Java, C#) and
Compiled Systems (Go, Rust) cohorts plus top AgenticPRs test-quality repositories (`G-05`),
strictly from on-disk datasets inside `paths.scratch_dir`:

  - `aidev/pull_request.parquet`
  - `aidev/human_pull_request.parquet`
  - `aidev/repository.parquet`
  - `aidev/aidev_all_repo.parquet`
  - `agentic_prs/pr_test_quality.parquet`
  - `agenticflict/data/clean/agenticflict_pr_clean.csv`
  - `codage/codage_pr_sample.parquet`
  - `coderabbit/repositories.parquet`
  - `swebench/swe_polybench.parquet`

Clones bare blobless repositories (`--bare --filter=blob:none --quiet`) into
`paths.tier2_clones_dir` using anonymous HTTPS transport (`GIT_TERMINAL_PROMPT=0`,
`GCM_INTERACTIVE=never`, `-c credential.helper=`), never modifying `paths.existing_clones_dir`.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import tomllib
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

_POLYGLOT_ROOT = Path(__file__).resolve().parents[1]
if str(_POLYGLOT_ROOT) in sys.path:
    sys.path.remove(str(_POLYGLOT_ROOT))
sys.path.insert(0, str(_POLYGLOT_ROOT))

import duckdb

from config.paths import PolyglotPathConfig, get_polyglot_paths, resolve_tier2_bare_dir
from src.utils.attrition_utils import make_attrition_record
from src.utils.stats_helpers import compute_sha256, setup_verbose_logger, write_csv_strict

_MANIFEST_LANG_KEY_TO_CANONICAL: dict[str, str] = {
    "java": "Java",
    "csharp": "C#",
    "go": "Go",
    "rust": "Rust",
}

# Enterprise repositories whose GitHub Linguist byte count is dominated by template/markup
# files (e.g., JSF `.xhtml` pages) despite canonical Maven `pom.xml` + `.java` architecture
# and `java` language classification in AgenticPRs.
_LINGUIST_LANGUAGE_OVERRIDES: dict[str, str] = {
    "hmislk/hmis": "Java",
}

# Repositories confirmed inaccessible (deleted or private on GitHub) under anonymous HTTPS.
_UNCLONABLE_REPO_DENYLIST: frozenset[str] = frozenset(
    {
        "odigos-io/odigos",
        "veloera/veloera",
        "wgzhao/dbeaver-agent",
    }
)

_COHORT_BY_LANG_KEY: dict[str, str] = {
    "java": "paired_java",
    "csharp": "paired_csharp",
    "go": "paired_go",
    "rust": "paired_rust",
}

_COHORT_ORDER: dict[str, int] = {
    "paired_java": 0,
    "paired_csharp": 1,
    "paired_go": 2,
    "paired_rust": 3,
    "agentic_tq": 4,
}

_TQ_LANG_NORMALIZE: dict[str, str] = {
    "java": "Java",
    "csharp": "C#",
    "go": "Go",
    "rust": "Rust",
    "typescript": "TypeScript",
    "javascript": "JavaScript",
    "python": "Python",
    "cpp": "C++",
    "c": "C",
    "ruby": "Ruby",
    "php": "PHP",
    "swift": "Swift",
    "kotlin": "Kotlin",
    "scala": "Scala",
}

_ROSTER_FIELDNAMES: list[str] = [
    "repo_full_name",
    "repo_language",
    "stars",
    "agent_prs_expected",
    "human_prs_expected",
    "tq_merged_expected",
    "tq_adapted_expected",
    "cohorts",
    "bare_dir",
    "clone_status",
    "head_sha",
    "head_committed_at",
    "elapsed_sec",
    "clone_error",
]

_REQUIRED_DATASET_RELPATHS: tuple[tuple[str, str, str], ...] = (
    ("aidev_pull_request", "aidev/pull_request.parquet", "parquet"),
    ("aidev_human_pull_request", "aidev/human_pull_request.parquet", "parquet"),
    ("aidev_repository", "aidev/repository.parquet", "parquet"),
    ("aidev_all_repo", "aidev/aidev_all_repo.parquet", "parquet"),
    ("agentic_prs_test_quality", "agentic_prs/pr_test_quality.parquet", "parquet"),
    ("agenticflict_pr_clean", "agenticflict/data/clean/agenticflict_pr_clean.csv", "csv"),
    ("codage_pr_sample", "codage/codage_pr_sample.parquet", "parquet"),
    ("coderabbit_repositories", "coderabbit/repositories.parquet", "parquet"),
    ("swe_polybench", "swebench/swe_polybench.parquet", "parquet"),
)


def _sql_quote(path: Path) -> str:
    return "'" + str(path).replace("'", "''") + "'"


def _anonymous_git_env() -> dict[str, str]:
    """Return environment forcing non-interactive anonymous git transport with gc.auto=0."""
    return {
        **os.environ,
        "GIT_TERMINAL_PROMPT": "0",
        "GCM_INTERACTIVE": "never",
        "GIT_CONFIG_COUNT": "1",
        "GIT_CONFIG_KEY_0": "gc.auto",
        "GIT_CONFIG_VALUE_0": "0",
    }


def _load_manifest(manifest_path: Path, log: Any) -> dict[str, Any]:
    """Load `polyglot_manifest.toml` and log its SHA-256 digest."""
    if not manifest_path.exists():
        raise FileNotFoundError(f"Missing manifest file: {manifest_path}")
    sha = compute_sha256(manifest_path)
    sz = manifest_path.stat().st_size
    log.info("Loaded manifest | path=%s | bytes=%d | sha256=%s", manifest_path, sz, sha)
    with manifest_path.open("rb") as f:
        return tomllib.load(f)


def _audit_input_datasets(
    scratch_dir: Path,
    con: duckdb.DuckDBPyConnection,
    log: Any,
) -> dict[str, dict[str, Any]]:
    """Verify all 9 on-disk datasets exist and log SHA-256, byte sizes, and row counts."""
    provenance: dict[str, dict[str, Any]] = {}
    for key, rel_path, fmt in _REQUIRED_DATASET_RELPATHS:
        fpath = scratch_dir / rel_path
        if not fpath.exists():
            raise FileNotFoundError(f"Required on-disk dataset missing: {fpath}")
        sha = compute_sha256(fpath)
        size_bytes = fpath.stat().st_size
        qpath = _sql_quote(fpath)
        if fmt == "parquet":
            row_count = int(con.execute(f"SELECT COUNT(*) FROM read_parquet({qpath})").fetchone()[0])
        else:
            row_count = int(con.execute(f"SELECT COUNT(*) FROM read_csv_auto({qpath})").fetchone()[0])
        provenance[key] = {
            "path": str(fpath),
            "relative_path": rel_path,
            "format": fmt,
            "size_bytes": size_bytes,
            "sha256": sha,
            "row_count": row_count,
        }
        log.info(
            "[INPUT] %-26s | rows=%7d | bytes=%10d | sha256=%s | path=%s",
            key,
            row_count,
            size_bytes,
            sha,
            fpath,
        )
    return provenance


def _extract_repo_metadata_index(
    scratch_dir: Path,
    con: duckdb.DuckDBPyConnection,
    log: Any,
) -> dict[str, dict[str, Any]]:
    """
    Build a case-insensitive (`repo_full_name.lower()`) metadata and PR-count index
    across all 9 on-disk datasets without returning raw TIMESTAMPTZ objects to Python.
    """
    pr_pq = _sql_quote(scratch_dir / "aidev/pull_request.parquet")
    hpr_pq = _sql_quote(scratch_dir / "aidev/human_pull_request.parquet")
    repo_pq = _sql_quote(scratch_dir / "aidev/repository.parquet")
    all_repo_pq = _sql_quote(scratch_dir / "aidev/aidev_all_repo.parquet")
    tq_pq = _sql_quote(scratch_dir / "agentic_prs/pr_test_quality.parquet")
    af_csv = _sql_quote(scratch_dir / "agenticflict/data/clean/agenticflict_pr_clean.csv")
    cod_pq = _sql_quote(scratch_dir / "codage/codage_pr_sample.parquet")
    cr_pq = _sql_quote(scratch_dir / "coderabbit/repositories.parquet")
    sw_pq = _sql_quote(scratch_dir / "swebench/swe_polybench.parquet")

    index: dict[str, dict[str, Any]] = {}

    def _entry(rk: str) -> dict[str, Any]:
        if rk not in index:
            index[rk] = {
                "canonical_name": "",
                "canonical_priority": 99,
                "repo_language": "",
                "lang_priority": 99,
                "stars": 0,
                "agent_prs_expected": 0,
                "human_prs_expected": 0,
                "tq_merged_expected": 0,
                "tq_adapted_expected": 0,
                "tq_agent_merged": 0,
                "tq_agent_adapted": 0,
                "af_total_prs": 0,
                "af_merged_prs": 0,
                "af_conflict_prs": 0,
                "codage_prs": 0,
                "coderabbit_prs": 0,
                "swebench_prs": 0,
            }
        return index[rk]

    def _set_name(rec: dict[str, Any], name: str, prio: int) -> None:
        clean = (name or "").strip()
        if clean and "/" in clean and prio < rec["canonical_priority"]:
            rec["canonical_name"] = clean
            rec["canonical_priority"] = prio

    def _set_lang(rec: dict[str, Any], lang: str, prio: int) -> None:
        clean = (lang or "").strip()
        if clean and clean.lower() not in ("unknown", "none", "null") and prio < rec["lang_priority"]:
            rec["repo_language"] = clean
            rec["lang_priority"] = prio

    # 1. AIDev curated repository.parquet (priority 1)
    for full_name, language, stars in con.execute(
        f"""
        SELECT full_name, COALESCE(language, ''), COALESCE(CAST(stars AS BIGINT), 0)
        FROM read_parquet({repo_pq})
        WHERE full_name IS NOT NULL
        """
    ).fetchall():
        rk = str(full_name).strip().lower()
        rec = _entry(rk)
        _set_name(rec, str(full_name), 1)
        _set_lang(rec, str(language), 1)
        if rk in _LINGUIST_LANGUAGE_OVERRIDES:
            _set_lang(rec, _LINGUIST_LANGUAGE_OVERRIDES[rk], 0)
        rec["stars"] = max(rec["stars"], int(stars or 0))

    # 2. AIDev all_repo.parquet (priority 2)
    for full_name, language, stars in con.execute(
        f"""
        SELECT full_name, COALESCE(language, ''), COALESCE(CAST(stars AS BIGINT), 0)
        FROM read_parquet({all_repo_pq})
        WHERE full_name IS NOT NULL
        """
    ).fetchall():
        rk = str(full_name).strip().lower()
        rec = _entry(rk)
        _set_name(rec, str(full_name), 2)
        _set_lang(rec, str(language), 2)
        if rk in _LINGUIST_LANGUAGE_OVERRIDES:
            _set_lang(rec, _LINGUIST_LANGUAGE_OVERRIDES[rk], 0)
        rec["stars"] = max(rec["stars"], int(stars or 0))

    # 3. AIDev agent PR counts
    for rk, cnt in con.execute(
        f"""
        SELECT lower(regexp_replace(repo_url, '^https://api\\.github\\.com/repos/', '')) AS rk,
               COUNT(*) AS cnt
        FROM read_parquet({pr_pq})
        WHERE repo_url IS NOT NULL
        GROUP BY 1
        """
    ).fetchall():
        if rk:
            _entry(str(rk))["agent_prs_expected"] = int(cnt)

    # 4. AIDev human PR counts
    for rk, cnt in con.execute(
        f"""
        SELECT lower(regexp_replace(repo_url, '^https://api\\.github\\.com/repos/', '')) AS rk,
               COUNT(*) AS cnt
        FROM read_parquet({hpr_pq})
        WHERE repo_url IS NOT NULL
        GROUP BY 1
        """
    ).fetchall():
        if rk:
            _entry(str(rk))["human_prs_expected"] = int(cnt)

    # 5. AgenticPRs pr_test_quality.parquet (merged PRs, adapted PRs, mode language)
    for repo_name, lang, tq_m, tq_a, tq_am, tq_aa in con.execute(
        f"""
        SELECT ANY_VALUE(repo_name) AS repo_name,
               COALESCE(
                   LIST(language ORDER BY cnt DESC) FILTER (WHERE language IS NOT NULL AND lower(language) <> 'unknown'),
                   []
               )[1] AS dom_lang,
               SUM(cnt) AS tq_merged,
               SUM(adapted_cnt) AS tq_adapted,
               SUM(agent_cnt) AS tq_agent_merged,
               SUM(agent_adapted_cnt) AS tq_agent_adapted
        FROM (
            SELECT lower(repo_name) AS rk,
                   ANY_VALUE(repo_name) AS repo_name,
                   language,
                   COUNT(*) AS cnt,
                   COUNT(*) FILTER (WHERE adapted) AS adapted_cnt,
                   COUNT(*) FILTER (WHERE is_agent) AS agent_cnt,
                   COUNT(*) FILTER (WHERE is_agent AND adapted) AS agent_adapted_cnt
            FROM read_parquet({tq_pq})
            WHERE merged = true AND repo_name IS NOT NULL
            GROUP BY 1, language
        )
        GROUP BY rk
        """
    ).fetchall():
        rk = str(repo_name).strip().lower()
        rec = _entry(rk)
        _set_name(rec, str(repo_name), 3)
        norm_lang = _TQ_LANG_NORMALIZE.get(str(lang or "").strip().lower(), str(lang or "").strip())
        _set_lang(rec, norm_lang, 5)
        rec["tq_merged_expected"] = int(tq_m or 0)
        rec["tq_adapted_expected"] = int(tq_a or 0)
        rec["tq_agent_merged"] = int(tq_am or 0)
        rec["tq_agent_adapted"] = int(tq_aa or 0)

    # 6. AgenticFlict CSV (CRITICAL: CAST(merged_at AS VARCHAR) or merged_at IS NOT NULL — never return TIMESTAMPTZ!)
    for repo_name, total_cnt, merged_cnt, conflict_cnt, _max_merged_str in con.execute(
        f"""
        SELECT ANY_VALUE(repo_full_name) AS repo_full_name,
               COUNT(*) AS total_cnt,
               COUNT(*) FILTER (WHERE merged_at IS NOT NULL) AS merged_cnt,
               COUNT(*) FILTER (WHERE conflict_label = true) AS conflict_cnt,
               MAX(CAST(merged_at AS VARCHAR)) AS max_merged_str
        FROM read_csv_auto({af_csv})
        WHERE repo_full_name IS NOT NULL
        GROUP BY lower(repo_full_name)
        """
    ).fetchall():
        rk = str(repo_name).strip().lower()
        rec = _entry(rk)
        _set_name(rec, str(repo_name), 4)
        rec["af_total_prs"] = int(total_cnt or 0)
        rec["af_merged_prs"] = int(merged_cnt or 0)
        rec["af_conflict_prs"] = int(conflict_cnt or 0)

    # 7. CodAGE PR sample
    for repo_name, cnt in con.execute(
        f"""
        SELECT ANY_VALUE(repo_name) AS repo_name,
               COUNT(*) AS cnt
        FROM read_parquet({cod_pq})
        WHERE repo_name IS NOT NULL
        GROUP BY lower(repo_name)
        """
    ).fetchall():
        rk = str(repo_name).strip().lower()
        rec = _entry(rk)
        _set_name(rec, str(repo_name), 5)
        rec["codage_prs"] = int(cnt or 0)

    # 8. CodeRabbit repositories (priority 3 language/stars)
    for repo_name, language, stars in con.execute(
        f"""
        SELECT repo_name, COALESCE(language, ''), COALESCE(CAST(stargazers AS BIGINT), 0)
        FROM read_parquet({cr_pq})
        WHERE repo_name IS NOT NULL
        """
    ).fetchall():
        rk = str(repo_name).strip().lower()
        rec = _entry(rk)
        _set_name(rec, str(repo_name), 4)
        _set_lang(rec, str(language), 3)
        rec["stars"] = max(rec["stars"], int(stars or 0))
        rec["coderabbit_prs"] += 1

    # 9. SWE-PolyBench (priority 4 language)
    for repo_name, language, cnt in con.execute(
        f"""
        SELECT ANY_VALUE(repo) AS repo,
               ANY_VALUE(COALESCE(language, '')) AS language,
               COUNT(*) AS cnt
        FROM read_parquet({sw_pq})
        WHERE repo IS NOT NULL
        GROUP BY lower(repo)
        """
    ).fetchall():
        rk = str(repo_name).strip().lower()
        rec = _entry(rk)
        _set_name(rec, str(repo_name), 5)
        _set_lang(rec, str(language), 4)
        rec["swebench_prs"] = int(cnt or 0)

    log.info("Indexed %d distinct repositories across all 9 on-disk datasets.", len(index))
    return index


def build_tier2_roster(
    paths: PolyglotPathConfig,
    manifest: dict[str, Any],
    con: duckdb.DuckDBPyConnection,
    log: Any,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """
    Build the balanced Tier-2 polyglot + AgenticPRs test-quality repository roster
    from `polyglot_manifest.toml` and on-disk datasets.
    """
    quotas = manifest.get("quotas", {}) or {}
    targets = manifest.get("targets", {}) or {}
    pinned_map = manifest.get("pinned_priority_repos", {}) or {}
    min_stars_curated = int(targets.get("min_stars_curated", 100))

    meta_index = _extract_repo_metadata_index(paths.scratch_dir, con, log)

    roster_by_key: dict[str, dict[str, Any]] = {}

    def _ensure_roster_entry(
        raw_name: str,
        cohort: str,
        fallback_lang: str = "",
        is_pinned: bool = False,
    ) -> dict[str, Any]:
        rk = raw_name.strip().lower()
        meta = meta_index.get(rk, {})
        canonical = meta.get("canonical_name") or raw_name.strip()
        lang = meta.get("repo_language") or fallback_lang or "Unknown"

        if rk not in roster_by_key:
            roster_by_key[rk] = {
                "repo_key": rk,
                "repo_full_name": canonical,
                "repo_language": lang,
                "stars": int(meta.get("stars", 0)),
                "agent_prs_expected": int(meta.get("agent_prs_expected", 0)),
                "human_prs_expected": int(meta.get("human_prs_expected", 0)),
                "tq_merged_expected": int(meta.get("tq_merged_expected", 0)),
                "tq_adapted_expected": int(meta.get("tq_adapted_expected", 0)),
                "tq_agent_merged": int(meta.get("tq_agent_merged", 0)),
                "tq_agent_adapted": int(meta.get("tq_agent_adapted", 0)),
                "af_total_prs": int(meta.get("af_total_prs", 0)),
                "af_merged_prs": int(meta.get("af_merged_prs", 0)),
                "af_conflict_prs": int(meta.get("af_conflict_prs", 0)),
                "codage_prs": int(meta.get("codage_prs", 0)),
                "coderabbit_prs": int(meta.get("coderabbit_prs", 0)),
                "swebench_prs": int(meta.get("swebench_prs", 0)),
                "is_pinned": is_pinned,
                "cohort_set": set(),
            }
        entry = roster_by_key[rk]
        if is_pinned:
            entry["is_pinned"] = True
        if not entry["repo_language"] or entry["repo_language"] == "Unknown":
            if fallback_lang:
                entry["repo_language"] = fallback_lang
        entry["cohort_set"].add(cohort)
        return entry

    # 1. Include ALL pinned repos in [pinned_priority_repos]
    pinned_keys_by_lang: dict[str, set[str]] = {}
    for lang_key, canonical_lang in _MANIFEST_LANG_KEY_TO_CANONICAL.items():
        cohort = _COHORT_BY_LANG_KEY[lang_key]
        pinned_list = [
            str(r).strip()
            for r in (pinned_map.get(lang_key, []) or [])
            if str(r).strip() and str(r).strip().lower() not in _UNCLONABLE_REPO_DENYLIST
        ]
        pinned_keys_by_lang[lang_key] = {r.lower() for r in pinned_list}
        for rname in pinned_list:
            _ensure_roster_entry(rname, cohort=cohort, fallback_lang=canonical_lang, is_pinned=True)
        log.info(
            "Seeded %d pinned priority repos for %s (%s).",
            len(pinned_list),
            canonical_lang,
            cohort,
        )

    pinned_tq_list = [str(r).strip() for r in (pinned_map.get("agentic_tq", []) or []) if str(r).strip()]
    for rname in pinned_tq_list:
        _ensure_roster_entry(rname, cohort="agentic_tq", fallback_lang="", is_pinned=True)
    if pinned_tq_list:
        log.info("Seeded %d pinned priority repos for agentic_tq.", len(pinned_tq_list))

    # 2. Dynamically discover and rank shared repos (agent_prs > 0 AND human_prs > 0)
    #    for Java, C#, Go, Rust up to quotas.max_repos_* (30 each), prioritizing curated
    #    repos (stars >= 100 or in pinned_priority_repos) sorted by LEAST(agent_prs, human_prs) desc,
    #    then total PRs desc.
    pr_pq = _sql_quote(paths.scratch_dir / "aidev/pull_request.parquet")
    hpr_pq = _sql_quote(paths.scratch_dir / "aidev/human_pull_request.parquet")
    repo_pq = _sql_quote(paths.scratch_dir / "aidev/repository.parquet")
    all_repo_pq = _sql_quote(paths.scratch_dir / "aidev/aidev_all_repo.parquet")
    java_curated_added = 0

    for lang_key, canonical_lang in _MANIFEST_LANG_KEY_TO_CANONICAL.items():
        cohort = _COHORT_BY_LANG_KEY[lang_key]
        quota_key = f"max_repos_{lang_key}"
        max_repos_lang = int(quotas.get(quota_key, 30))
        pinned_set = pinned_keys_by_lang[lang_key]

        shared_rows = con.execute(
            f"""
            WITH a_pr AS (
                SELECT lower(regexp_replace(repo_url, '^https://api\\.github\\.com/repos/', '')) AS rk,
                       COUNT(*) AS agent_prs
                FROM read_parquet({pr_pq})
                WHERE repo_url IS NOT NULL
                GROUP BY 1
            ),
            h_pr AS (
                SELECT lower(regexp_replace(repo_url, '^https://api\\.github\\.com/repos/', '')) AS rk,
                       COUNT(*) AS human_prs
                FROM read_parquet({hpr_pq})
                WHERE repo_url IS NOT NULL
                GROUP BY 1
            ),
            repos AS (
                SELECT lower(full_name) AS rk,
                       ANY_VALUE(full_name) AS full_name,
                       ANY_VALUE(language) AS language,
                       MAX(COALESCE(CAST(stars AS BIGINT), 0)) AS stars
                FROM (
                    SELECT full_name, language, stars FROM read_parquet({repo_pq})
                    UNION ALL
                    SELECT full_name, language, CAST(stars AS BIGINT) AS stars FROM read_parquet({all_repo_pq})
                )
                WHERE full_name IS NOT NULL
                GROUP BY 1
            )
            SELECT r.full_name,
                   r.stars,
                   a.agent_prs,
                   h.human_prs
            FROM repos r
            JOIN a_pr a ON r.rk = a.rk
            JOIN h_pr h ON r.rk = h.rk
            WHERE r.language = ?
              AND a.agent_prs > 0
              AND h.human_prs > 0
            """,
            [canonical_lang],
        ).fetchall()

        # Rank deterministically prioritizing (stars >= min_stars_curated or in pinned_set),
        # then LEAST(agent_prs, human_prs) desc, then total PRs desc, then canonical name asc.
        ranked_shared = sorted(
            shared_rows,
            key=lambda row: (
                0 if (int(row[1]) >= min_stars_curated or str(row[0]).lower() in pinned_set) else 1,
                -min(int(row[2]), int(row[3])),
                -(int(row[2]) + int(row[3])),
                str(row[0]).lower(),
            ),
        )

        # Count repos currently in this cohort (pinned seed)
        current_cohort_keys = {
            rk for rk, rec in roster_by_key.items() if cohort in rec["cohort_set"]
        }
        added_dynamic = 0
        for full_name, stars, a_cnt, h_cnt in ranked_shared:
            rk = str(full_name).strip().lower()
            if rk in _UNCLONABLE_REPO_DENYLIST:
                continue
            if rk in current_cohort_keys:
                # Already in cohort (pinned); ensure cohort membership is recorded
                _ensure_roster_entry(str(full_name), cohort=cohort, fallback_lang=canonical_lang)
                continue
            if len(current_cohort_keys) >= max_repos_lang:
                break
            _ensure_roster_entry(str(full_name), cohort=cohort, fallback_lang=canonical_lang)
            current_cohort_keys.add(rk)
            added_dynamic += 1

        log.info(
            "Cohort %-13s | discovered_shared=%d | dynamic_added=%d | cohort_total=%d (quota=%d)",
            cohort,
            len(ranked_shared),
            added_dynamic,
            len(current_cohort_keys),
            max_repos_lang,
        )

        # 2b. For paired_java ONLY, admit all remaining accessible AIDev Curated Java repos
        #     (stars >= min_stars_curated, merged_agent_prs >= 1 in repository.parquet + pull_request.parquet)
        #     up to max_repos_java so bare-git same-window pairing in m02 has full Java coverage.
        if lang_key == "java" and len(current_cohort_keys) < max_repos_lang:
            curated_java_rows = con.execute(
                f"""
                WITH a_pr AS (
                    SELECT lower(regexp_replace(repo_url, '^https://api\\.github\\.com/repos/', '')) AS rk,
                           COUNT(*) AS agent_prs,
                           COUNT(*) FILTER (WHERE merged_at IS NOT NULL) AS merged_agent_prs
                    FROM read_parquet({pr_pq})
                    WHERE repo_url IS NOT NULL
                    GROUP BY 1
                )
                SELECT r.full_name,
                       COALESCE(CAST(r.stars AS BIGINT), 0) AS stars,
                       a.agent_prs,
                       a.merged_agent_prs
                FROM read_parquet({repo_pq}) r
                JOIN a_pr a ON lower(r.full_name) = a.rk
                WHERE r.full_name IS NOT NULL
                  AND r.language = 'Java'
                  AND COALESCE(CAST(r.stars AS BIGINT), 0) >= ?
                  AND a.merged_agent_prs >= 1
                ORDER BY a.merged_agent_prs DESC,
                         COALESCE(CAST(r.stars AS BIGINT), 0) DESC,
                         lower(r.full_name) ASC
                """,
                [min_stars_curated],
            ).fetchall()

            added_curated_java = 0
            for full_name, _stars, _a_cnt, _m_cnt in curated_java_rows:
                rk = str(full_name).strip().lower()
                if not rk or rk in _UNCLONABLE_REPO_DENYLIST or rk in current_cohort_keys:
                    continue
                if len(current_cohort_keys) >= max_repos_lang:
                    break
                _ensure_roster_entry(str(full_name), cohort=cohort, fallback_lang=canonical_lang)
                current_cohort_keys.add(rk)
                added_curated_java += 1
            java_curated_added = added_curated_java

            log.info(
                "Cohort %-13s | aidev_curated_candidates=%d | curated_added=%d | cohort_total=%d (quota=%d)",
                cohort,
                len(curated_java_rows),
                added_curated_java,
                len(current_cohort_keys),
                max_repos_lang,
            )

    # 3. Select top quotas.max_repos_agentic_tq (45) repos from agentic_prs/pr_test_quality.parquet
    tq_pq = _sql_quote(paths.scratch_dir / "agentic_prs/pr_test_quality.parquet")
    max_tq = int(quotas.get("max_repos_agentic_tq", 45))
    tq_rows = con.execute(
        f"""
        SELECT ANY_VALUE(repo_name) AS repo_name,
               COUNT(*) AS merged_cnt,
               COUNT(*) FILTER (WHERE is_agent) AS agent_merged_cnt,
               COUNT(*) FILTER (WHERE is_agent AND adapted) AS agent_adapted_cnt
        FROM read_parquet({tq_pq})
        WHERE merged = true AND repo_name IS NOT NULL
        GROUP BY lower(repo_name)
        ORDER BY COUNT(*) FILTER (WHERE is_agent AND adapted) DESC,
                 COUNT(*) FILTER (WHERE is_agent) DESC,
                 COUNT(*) DESC,
                 lower(ANY_VALUE(repo_name)) ASC
        LIMIT ?
        """,
        [max_tq],
    ).fetchall()

    tq_new = 0
    tq_overlap = 0
    for repo_name, _m_cnt, _am_cnt, _aa_cnt in tq_rows:
        rk = str(repo_name).strip().lower()
        existed = rk in roster_by_key
        _ensure_roster_entry(str(repo_name), cohort="agentic_tq")
        if existed:
            tq_overlap += 1
        else:
            tq_new += 1

    log.info(
        "Cohort agentic_tq    | selected=%d (quota=%d) | overlap_with_paired=%d | net_new=%d",
        len(tq_rows),
        max_tq,
        tq_overlap,
        tq_new,
    )

    # Materialize sorted deterministic list
    roster_list: list[dict[str, Any]] = []
    for rec in roster_by_key.values():
        ordered_cohorts = sorted(rec["cohort_set"], key=lambda c: (_COHORT_ORDER.get(c, 99), c))
        rec["cohorts"] = ";".join(ordered_cohorts)
        roster_list.append(rec)

    roster_list.sort(
        key=lambda r: (
            0 if r["is_pinned"] else 1,
            -min(r["agent_prs_expected"], r["human_prs_expected"]),
            -(r["agent_prs_expected"] + r["human_prs_expected"]),
            -r["tq_merged_expected"],
            r["repo_full_name"].lower(),
        )
    )

    # Log sample concrete records for Rule 6 provenance
    for idx, sample in enumerate(roster_list[:5], 1):
        log.info(
            "Sample roster[%d]: repo=%s | lang=%s | stars=%d | agent=%d | human=%d | tq_m=%d | cohorts=%s",
            idx,
            sample["repo_full_name"],
            sample["repo_language"],
            sample["stars"],
            sample["agent_prs_expected"],
            sample["human_prs_expected"],
            sample["tq_merged_expected"],
            sample["cohorts"],
        )

    selection_stats = {
        "total_unique_repos": len(roster_list),
        "pinned_repos_count": sum(1 for r in roster_list if r["is_pinned"]),
        "java_curated_added": java_curated_added,
        "denylisted_inaccessible_repos": sorted(_UNCLONABLE_REPO_DENYLIST),
        "tq_selected_count": len(tq_rows),
        "tq_overlap_with_paired": tq_overlap,
        "tq_net_new": tq_new,
    }
    return roster_list, selection_stats


def _read_bare_head_info(bare_dir: Path, git_env: dict[str, str]) -> tuple[str, str]:
    """Return `(head_sha, head_committed_at)` strictly for `bare_dir` via `--git-dir`."""
    head_file = bare_dir / "HEAD"
    if not head_file.is_file() or head_file.stat().st_size == 0:
        return "", ""
    p = subprocess.run(
        [
            "git",
            "-c",
            "credential.helper=",
            "-c",
            "gc.auto=0",
            "--git-dir",
            str(bare_dir),
            "log",
            "-1",
            "--format=%H|%cI",
            "HEAD",
            "--",
        ],
        capture_output=True,
        text=True,
        timeout=20,
        env=git_env,
        check=False,
    )
    if p.returncode == 0 and p.stdout.strip():
        first_line = p.stdout.strip().splitlines()[0]
        if "|" in first_line:
            sha, iso = first_line.split("|", 1)
            return sha.strip(), iso.strip()
        return first_line.strip(), ""
    return "", ""


def _is_valid_bare_repo(bare_dir: Path, git_env: dict[str, str]) -> tuple[bool, str, str]:
    """Verify `bare_dir` is a non-empty bare git repository with a resolvable HEAD commit."""
    head_file = bare_dir / "HEAD"
    if not head_file.is_file() or head_file.stat().st_size == 0:
        return False, "", ""
    if not (bare_dir / "objects").is_dir() or not (bare_dir / "refs").is_dir():
        return False, "", ""
    p_bare = subprocess.run(
        [
            "git",
            "-c",
            "credential.helper=",
            "-c",
            "gc.auto=0",
            "--git-dir",
            str(bare_dir),
            "rev-parse",
            "--is-bare-repository",
        ],
        capture_output=True,
        text=True,
        timeout=20,
        env=git_env,
        check=False,
    )
    if p_bare.returncode != 0 or p_bare.stdout.strip() != "true":
        return False, "", ""
    head_sha, head_iso = _read_bare_head_info(bare_dir, git_env)
    return bool(head_sha), head_sha, head_iso


def _resolve_existing_bare_dir(repo_full_name: str, paths: PolyglotPathConfig) -> Path | None:
    """Locate an existing read-only bare repository inside `paths.existing_clones_dir`."""
    if not paths.existing_clones_dir.exists():
        return None
    slug = repo_full_name.replace("/", "__")
    exact = paths.existing_clones_dir / f"{slug}.git"
    if (exact / "HEAD").is_file() and (exact / "HEAD").stat().st_size > 0:
        return exact
    target_low = f"{slug}.git".lower()
    for cand in paths.existing_clones_dir.iterdir():
        if (
            cand.name.lower() == target_low
            and (cand / "HEAD").is_file()
            and (cand / "HEAD").stat().st_size > 0
        ):
            return cand
    return None


def _reuse_existing_bare_clone(
    source_bare_dir: Path,
    exact_bare_dir: Path,
    repo_full_name: str,
    git_env: dict[str, str],
) -> tuple[bool, str, str, str]:
    """
    Copy an existing bare repository from `paths.existing_clones_dir` into
    `paths.tier2_clones_dir` without mutating `source_bare_dir`.
    Returns `(ok, head_sha, head_committed_at, error_msg)`.
    """
    if source_bare_dir.resolve() == exact_bare_dir.resolve():
        return False, "", "", "source_bare_dir matches exact_bare_dir"

    staging_dir = exact_bare_dir.parent / (
        f".reuse_{exact_bare_dir.name}_{os.getpid()}_{threading.get_ident()}"
    )
    shutil.rmtree(staging_dir, ignore_errors=True)
    try:
        shutil.copytree(source_bare_dir, staging_dir, symlinks=False)
        expected_url = f"https://github.com/{repo_full_name}.git"
        rem_proc = subprocess.run(
            ["git", "-c", "credential.helper=", "-c", "gc.auto=0", "--git-dir", str(staging_dir), "remote", "get-url", "origin"],
            capture_output=True,
            text=True,
            timeout=20,
            env=git_env,
            check=False,
        )
        cur_url = rem_proc.stdout.strip() if rem_proc.returncode == 0 else ""
        if cur_url != expected_url:
            set_cmd = (
                ["git", "--git-dir", str(staging_dir), "remote", "set-url", "origin", expected_url]
                if cur_url
                else ["git", "--git-dir", str(staging_dir), "remote", "add", "origin", expected_url]
            )
            subprocess.run(set_cmd, capture_output=True, text=True, timeout=20, env=git_env, check=True)

        valid, head_sha, head_iso = _is_valid_bare_repo(staging_dir, git_env)
        if not valid:
            shutil.rmtree(staging_dir, ignore_errors=True)
            return False, "", "", "reused bare directory failed validation"

        shutil.rmtree(exact_bare_dir, ignore_errors=True)
        staging_dir.rename(exact_bare_dir)
        return True, head_sha, head_iso, ""
    except Exception as exc:
        shutil.rmtree(staging_dir, ignore_errors=True)
        err_clean = " ".join(str(exc).splitlines())[:200]
        return False, "", "", err_clean


def _clone_or_inspect_single_repo(
    repo_entry: dict[str, Any],
    paths: PolyglotPathConfig,
    skip_clone: bool = False,
    fetch_existing: bool = False,
    clone_timeout_s: int = 600,
    fetch_timeout_s: int = 120,
) -> dict[str, Any]:
    """
    Anonymously clone (`--bare --filter=blob:none --quiet`), inspect, or fetch a single
    repository inside `paths.tier2_clones_dir`.
    """
    rname = repo_entry["repo_full_name"]
    slug = rname.replace("/", "__")
    exact_bare_dir = paths.tier2_clones_dir / f"{slug}.git"
    existing_dir = resolve_tier2_bare_dir(rname, paths)
    bare_dir = existing_dir if existing_dir is not None else exact_bare_dir

    t0 = time.time()
    git_env = _anonymous_git_env()

    try:
        if (bare_dir / "HEAD").exists():
            is_valid, cached_sha, cached_iso = _is_valid_bare_repo(bare_dir, git_env)
            if not is_valid:
                if skip_clone:
                    return {
                        **repo_entry,
                        "bare_dir": str(exact_bare_dir),
                        "clone_status": "skipped",
                        "head_sha": "",
                        "head_committed_at": "",
                        "elapsed_sec": round(time.time() - t0, 2),
                        "clone_error": "invalid_partial_bare_dir",
                    }
                shutil.rmtree(bare_dir, ignore_errors=True)
            else:
                if fetch_existing and not skip_clone:
                    p1 = subprocess.run(
                        [
                            "git",
                            "-C",
                            str(bare_dir),
                            "-c",
                            "credential.helper=",
                            "fetch",
                            "--filter=blob:none",
                            "--all",
                            "--quiet",
                        ],
                        capture_output=True,
                        text=True,
                        timeout=fetch_timeout_s,
                        env=git_env,
                        check=False,
                    )
                    p2 = subprocess.run(
                        [
                            "git",
                            "-C",
                            str(bare_dir),
                            "-c",
                            "credential.helper=",
                            "fetch",
                            "--filter=blob:none",
                            "--quiet",
                            "origin",
                            "+refs/heads/*:refs/heads/*",
                        ],
                        capture_output=True,
                        text=True,
                        timeout=fetch_timeout_s,
                        env=git_env,
                        check=False,
                    )
                    head_sha, head_iso = _read_bare_head_info(bare_dir, git_env)
                    if p1.returncode != 0 and p2.returncode != 0:
                        err = (p2.stderr or p1.stderr or p2.stdout or p1.stdout or f"exit={p2.returncode}").strip()
                        err_clean = " ".join(err.splitlines())[:240]
                        return {
                            **repo_entry,
                            "bare_dir": str(bare_dir),
                            "clone_status": "fetch_failed",
                            "head_sha": head_sha,
                            "head_committed_at": head_iso,
                            "elapsed_sec": round(time.time() - t0, 2),
                            "clone_error": err_clean,
                        }
                    return {
                        **repo_entry,
                        "bare_dir": str(bare_dir),
                        "clone_status": "fetched",
                        "head_sha": head_sha,
                        "head_committed_at": head_iso,
                        "elapsed_sec": round(time.time() - t0, 2),
                        "clone_error": "",
                    }

                return {
                    **repo_entry,
                    "bare_dir": str(bare_dir),
                    "clone_status": "cached",
                    "head_sha": cached_sha,
                    "head_committed_at": cached_iso,
                    "elapsed_sec": round(time.time() - t0, 2),
                    "clone_error": "",
                }

        if skip_clone:
            return {
                **repo_entry,
                "bare_dir": str(exact_bare_dir),
                "clone_status": "skipped",
                "head_sha": "",
                "head_committed_at": "",
                "elapsed_sec": round(time.time() - t0, 2),
                "clone_error": "",
            }

        paths.tier2_clones_dir.mkdir(parents=True, exist_ok=True)
        source_existing_dir = _resolve_existing_bare_dir(rname, paths)
        if source_existing_dir is not None:
            reused_ok, head_sha, head_iso, _reuse_err = _reuse_existing_bare_clone(
                source_existing_dir,
                exact_bare_dir,
                rname,
                git_env,
            )
            if reused_ok:
                return {
                    **repo_entry,
                    "bare_dir": str(exact_bare_dir),
                    "clone_status": "reused",
                    "head_sha": head_sha,
                    "head_committed_at": head_iso,
                    "elapsed_sec": round(time.time() - t0, 2),
                    "clone_error": "",
                }

        url = f"https://github.com/{rname}.git"
        staging_clone_dir = exact_bare_dir.parent / (
            f".clone_{exact_bare_dir.name}_{os.getpid()}_{threading.get_ident()}"
        )
        shutil.rmtree(staging_clone_dir, ignore_errors=True)
        cmd = [
            "git",
            "-c",
            "credential.helper=",
            "-c",
            "http.version=HTTP/1.1",
            "-c",
            "http.postBuffer=524288000",
            "clone",
            "--bare",
            "--filter=blob:none",
            "--quiet",
            url,
            str(staging_clone_dir),
        ]
        p = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=clone_timeout_s,
            env=git_env,
            check=False,
        )
        valid_clone, head_sha, head_iso = (
            _is_valid_bare_repo(staging_clone_dir, git_env) if p.returncode == 0 else (False, "", "")
        )
        if not valid_clone:
            shutil.rmtree(staging_clone_dir, ignore_errors=True)
            time.sleep(3)
            p = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=clone_timeout_s,
                env=git_env,
                check=False,
            )
            valid_clone, head_sha, head_iso = (
                _is_valid_bare_repo(staging_clone_dir, git_env) if p.returncode == 0 else (False, "", "")
            )
        if not valid_clone:
            shutil.rmtree(staging_clone_dir, ignore_errors=True)
            err = (p.stderr or p.stdout or f"exit={p.returncode}").strip()
            err_clean = " ".join(err.splitlines())[:240]
            return {
                **repo_entry,
                "bare_dir": str(exact_bare_dir),
                "clone_status": "failed",
                "head_sha": "",
                "head_committed_at": "",
                "elapsed_sec": round(time.time() - t0, 2),
                "clone_error": err_clean,
            }

        shutil.rmtree(exact_bare_dir, ignore_errors=True)
        staging_clone_dir.rename(exact_bare_dir)
        return {
            **repo_entry,
            "bare_dir": str(exact_bare_dir),
            "clone_status": "cloned",
            "head_sha": head_sha,
            "head_committed_at": head_iso,
            "elapsed_sec": round(time.time() - t0, 2),
            "clone_error": "",
        }
    except Exception as exc:
        if not (exact_bare_dir / "HEAD").exists():
            shutil.rmtree(exact_bare_dir, ignore_errors=True)
        err_clean = " ".join(str(exc).splitlines())[:240]
        return {
            **repo_entry,
            "bare_dir": str(bare_dir),
            "clone_status": "failed",
            "head_sha": "",
            "head_committed_at": "",
            "elapsed_sec": round(time.time() - t0, 2),
            "clone_error": err_clean,
        }


def run_m00(
    paths: PolyglotPathConfig | None = None,
    skip_clone: bool = False,
    fetch_existing: bool = False,
    max_repos: int | None = None,
) -> dict[str, Any]:
    """
    Execute Step M00: audit on-disk datasets, build balanced Tier-2 polyglot + AgenticPRs
    repository roster, anonymously bare-clone into `paths.tier2_clones_dir`, and export
    `tier2_polyglot_repo_roster.csv` + `tier2_clone_summary.json`.
    """
    resolved_paths = paths if paths is not None else get_polyglot_paths()
    resolved_paths.ensure_dirs()

    # Strict path isolation guard: never write outside resolved tier2_clones_dir
    if resolved_paths.tier2_clones_dir.resolve() == resolved_paths.existing_clones_dir.resolve():
        raise ValueError(
            f"Path isolation violation: tier2_clones_dir ({resolved_paths.tier2_clones_dir}) "
            f"matches existing_clones_dir ({resolved_paths.existing_clones_dir})."
        )

    log, ts_log = setup_verbose_logger(
        "m00_clone_polyglot_tier2",
        resolved_paths.logs_dir,
        cumulative_filename="polyglot_execution.log",
    )
    t_start = time.time()
    log.info(
        "M00 started | scratch_dir=%s | tier2_clones_dir=%s | results_dir=%s | skip_clone=%s | fetch_existing=%s | max_repos=%s",
        resolved_paths.scratch_dir,
        resolved_paths.tier2_clones_dir,
        resolved_paths.results_dir,
        skip_clone,
        fetch_existing,
        max_repos,
    )

    manifest = _load_manifest(resolved_paths.manifest_path, log)
    quotas = manifest.get("quotas", {}) or {}
    workers = max(1, int(quotas.get("clone_workers", 6)))
    clone_timeout_s = max(30, int(quotas.get("clone_timeout_s", 600)))

    con = duckdb.connect()
    try:
        dataset_provenance = _audit_input_datasets(resolved_paths.scratch_dir, con, log)
        roster, selection_stats = build_tier2_roster(resolved_paths, manifest, con, log)
    finally:
        con.close()

    roster = [
        r for r in roster if str(r.get("repo_full_name", "")).strip().lower() not in _UNCLONABLE_REPO_DENYLIST
    ]
    total_before_cap = len(roster)
    if max_repos is not None and max_repos > 0:
        roster = roster[:max_repos]
        log.info("Applied --max-repos=%d cap (%d -> %d repositories).", max_repos, total_before_cap, len(roster))

    log.info(
        "Processing %d repositories (workers=%d, clone_timeout_s=%d, skip_clone=%s, fetch_existing=%s)...",
        len(roster),
        workers,
        clone_timeout_s,
        skip_clone,
        fetch_existing,
    )

    cloned_results: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=workers) as executor:
        fut_map = {
            executor.submit(
                _clone_or_inspect_single_repo,
                entry,
                resolved_paths,
                skip_clone,
                fetch_existing,
                clone_timeout_s,
            ): entry
            for entry in roster
        }
        for idx, fut in enumerate(as_completed(fut_map), 1):
            res = fut.result()
            cloned_results.append(res)
            if (
                idx % 15 == 0
                or idx == len(roster)
                or res["clone_status"] in ("cloned", "reused", "fetched", "failed", "fetch_failed")
            ):
                log.info(
                    "[%d/%d] %-38s | lang=%-10s | status=%-12s | head=%s | %.2fs%s",
                    idx,
                    len(roster),
                    res["repo_full_name"],
                    res["repo_language"],
                    res["clone_status"],
                    res["head_sha"][:10] if res["head_sha"] else "n/a",
                    res["elapsed_sec"],
                    f" | err={res['clone_error']}" if res["clone_error"] else "",
                )

    cloned_results.sort(
        key=lambda r: (
            0 if r["is_pinned"] else 1,
            -min(r["agent_prs_expected"], r["human_prs_expected"]),
            -(r["agent_prs_expected"] + r["human_prs_expected"]),
            -r["tq_merged_expected"],
            r["repo_full_name"].lower(),
        )
    )

    csv_rows: list[dict[str, Any]] = [
        {field: row.get(field, "") for field in _ROSTER_FIELDNAMES}
        for row in cloned_results
    ]
    roster_csv_path = resolved_paths.tables_dir / "tier2_polyglot_repo_roster.csv"
    write_csv_strict(roster_csv_path, _ROSTER_FIELDNAMES, csv_rows)
    roster_csv_sha = compute_sha256(roster_csv_path)
    roster_csv_bytes = roster_csv_path.stat().st_size
    log.info(
        "Exported Tier-2 roster CSV | rows=%d | bytes=%d | sha256=%s | path=%s",
        len(csv_rows),
        roster_csv_bytes,
        roster_csv_sha,
        roster_csv_path,
    )

    # Compute per-language, per-cohort, and clone-status breakdowns
    status_counts: dict[str, int] = {}
    per_language_counts: dict[str, dict[str, int]] = {}
    per_cohort_counts: dict[str, dict[str, int]] = {}

    for row in cloned_results:
        st = row["clone_status"]
        status_counts[st] = status_counts.get(st, 0) + 1

        lang = row["repo_language"] or "Unknown"
        if lang not in per_language_counts:
            per_language_counts[lang] = {
                "total": 0,
                "available_bare_clones": 0,
                "cloned": 0,
                "reused": 0,
                "cached": 0,
                "fetched": 0,
                "failed": 0,
                "skipped": 0,
                "agent_prs_expected": 0,
                "human_prs_expected": 0,
                "tq_merged_expected": 0,
                "tq_adapted_expected": 0,
            }
        lc = per_language_counts[lang]
        lc["total"] += 1
        if st in ("cloned", "reused", "cached", "fetched"):
            lc["available_bare_clones"] += 1
        lc[st] = lc.get(st, 0) + 1
        lc["agent_prs_expected"] += int(row["agent_prs_expected"])
        lc["human_prs_expected"] += int(row["human_prs_expected"])
        lc["tq_merged_expected"] += int(row["tq_merged_expected"])
        lc["tq_adapted_expected"] += int(row["tq_adapted_expected"])

        for cohort in (row["cohorts"].split(";") if row["cohorts"] else []):
            if cohort not in per_cohort_counts:
                per_cohort_counts[cohort] = {
                    "total": 0,
                    "available_bare_clones": 0,
                    "failed": 0,
                    "skipped": 0,
                    "agent_prs_expected": 0,
                    "human_prs_expected": 0,
                    "tq_merged_expected": 0,
                    "tq_adapted_expected": 0,
                }
            cc = per_cohort_counts[cohort]
            cc["total"] += 1
            if st in ("cloned", "reused", "cached", "fetched"):
                cc["available_bare_clones"] += 1
            elif st in ("failed", "fetch_failed"):
                cc["failed"] += 1
            elif st == "skipped":
                cc["skipped"] += 1
            cc["agent_prs_expected"] += int(row["agent_prs_expected"])
            cc["human_prs_expected"] += int(row["human_prs_expected"])
            cc["tq_merged_expected"] += int(row["tq_merged_expected"])
            cc["tq_adapted_expected"] += int(row["tq_adapted_expected"])

    failed_repos = [
        {
            "repo_full_name": r["repo_full_name"],
            "repo_language": r["repo_language"],
            "cohorts": r["cohorts"],
            "clone_status": r["clone_status"],
            "clone_error": r["clone_error"],
        }
        for r in cloned_results
        if r["clone_status"] in ("failed", "fetch_failed")
    ]

    summary: dict[str, Any] = {
        "stage": "m00_clone_polyglot_tier2",
        "timestamp_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "elapsed_sec": round(time.time() - t_start, 2),
        "manifest_version": str(manifest.get("version", "")),
        "manifest_path": str(resolved_paths.manifest_path),
        "tier2_clones_dir": str(resolved_paths.tier2_clones_dir),
        "skip_clone": bool(skip_clone),
        "fetch_existing": bool(fetch_existing),
        "max_repos": max_repos,
        "total_roster_before_cap": total_before_cap,
        "total_roster_processed": len(cloned_results),
        "selection_stats": selection_stats,
        "clone_status_breakdown": {
            "cloned": status_counts.get("cloned", 0),
            "reused": status_counts.get("reused", 0),
            "cached": status_counts.get("cached", 0),
            "fetched": status_counts.get("fetched", 0),
            "failed": status_counts.get("failed", 0) + status_counts.get("fetch_failed", 0),
            "skipped": status_counts.get("skipped", 0),
            "available_bare_clones": (
                status_counts.get("cloned", 0)
                + status_counts.get("reused", 0)
                + status_counts.get("cached", 0)
                + status_counts.get("fetched", 0)
            ),
            "raw_counts": status_counts,
        },
        "attrition_conservation": {
            "roster_bare_clones": make_attrition_record(
                "m00_tier2_bare_clone_roster",
                total_before_cap,
                status_counts.get("cloned", 0)
                + status_counts.get("reused", 0)
                + status_counts.get("cached", 0)
                + status_counts.get("fetched", 0),
                "Ranked Tier-2 polyglot & AgenticPRs roster to accessible anonymous bare clones.",
            ),
        },
        "per_language_counts": dict(sorted(per_language_counts.items())),
        "per_cohort_counts": dict(
            sorted(per_cohort_counts.items(), key=lambda kv: (_COHORT_ORDER.get(kv[0], 99), kv[0]))
        ),
        "dataset_cross_coverage": {
            "in_aidev_agent": sum(1 for r in cloned_results if r["agent_prs_expected"] > 0),
            "in_aidev_human": sum(1 for r in cloned_results if r["human_prs_expected"] > 0),
            "in_agentic_tq": sum(1 for r in cloned_results if r["tq_merged_expected"] > 0),
            "in_agenticflict": sum(1 for r in cloned_results if r["af_total_prs"] > 0),
            "in_codage": sum(1 for r in cloned_results if r["codage_prs"] > 0),
            "in_coderabbit": sum(1 for r in cloned_results if r["coderabbit_prs"] > 0),
            "in_swe_polybench": sum(1 for r in cloned_results if r["swebench_prs"] > 0),
        },
        "failed_repositories": failed_repos,
        "input_dataset_provenance": dataset_provenance,
        "outputs": {
            "roster_csv": str(roster_csv_path),
            "roster_csv_sha256": roster_csv_sha,
            "summary_json": str(resolved_paths.results_dir / "tier2_clone_summary.json"),
            "verbose_log": str(ts_log),
        },
    }

    summary_json_path = resolved_paths.results_dir / "tier2_clone_summary.json"
    summary_json_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    summary_sha = compute_sha256(summary_json_path)
    summary_bytes = summary_json_path.stat().st_size

    log.info(
        "Per-language summary: %s",
        json.dumps(
            {
                lang: {
                    "total": c["total"],
                    "avail": c["available_bare_clones"],
                    "agent_prs": c["agent_prs_expected"],
                    "human_prs": c["human_prs_expected"],
                    "tq_merged": c["tq_merged_expected"],
                }
                for lang, c in sorted(per_language_counts.items())
            }
        ),
    )
    log.info(
        "Clone breakdown: cloned=%d, reused=%d, cached=%d, fetched=%d, failed=%d, skipped=%d, available=%d",
        summary["clone_status_breakdown"]["cloned"],
        summary["clone_status_breakdown"]["reused"],
        summary["clone_status_breakdown"]["cached"],
        summary["clone_status_breakdown"]["fetched"],
        summary["clone_status_breakdown"]["failed"],
        summary["clone_status_breakdown"]["skipped"],
        summary["clone_status_breakdown"]["available_bare_clones"],
    )
    log.info(
        "Exported Tier-2 summary JSON | bytes=%d | sha256=%s | path=%s",
        summary_bytes,
        summary_sha,
        summary_json_path,
    )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Step M00: Zero-API Tier-2 polyglot & test-quality bare-git cloner."
    )
    parser.add_argument(
        "--skip-clone",
        action="store_true",
        help="Inspect existing bare clones in tier2_clones_dir without cloning missing repositories.",
    )
    parser.add_argument(
        "--fetch-existing",
        action="store_true",
        help="Anonymously fetch updates for already-cached bare repositories.",
    )
    parser.add_argument(
        "--max-repos",
        type=int,
        default=None,
        help="Optional cap on the number of repositories processed from the ranked Tier-2 roster.",
    )
    args = parser.parse_args()
    run_m00(
        skip_clone=args.skip_clone,
        fetch_existing=args.fetch_existing,
        max_repos=args.max_repos,
    )


if __name__ == "__main__":
    main()
