#!/usr/bin/env python3
"""
Step M06: Reviewer-#2 Sensitivity, Clean-Cohort Hygiene, Cluster-Robust Component Cox,
          Point-in-Time Shields, Shield-Adoption DiD, Other-Java Blame & Vignettes
========================================================================================
Addresses reviewer sensitivity diagnostics strictly from on-disk verified bare-git
ledgers without modifying upstream m00..m05 contracts:

  1. Clean Cohort Hygiene & Explicit Unfiltered-vs-Clean Sensitivity (RQ1/RQ2/RQ3):
     Enforces `src_files_count >= 1`, excludes `[bot]`/`maestro` accounts from the
     `Human_Engineer` baseline (`is_bot_baseline` or `agent_name`), and excludes
     documentation/tutorial repositories (`dotnet/dotnet-api-docs`,
     `microsoft/generative-ai-for-beginners-dotnet`) with sequential integer
     attrition conservation (`make_attrition_record`), while emitting explicit
     `Unfiltered` vs `Clean` parity sensitivity rows.
  2. Cluster-Robust Sandwich SEs (Lin-Wei 1989) & Expanded Covariate Cox Models:
     Safely passes `cluster_ids=[r["repo_full_name"] for r in ...]` via
     `inspect.signature(fit_cox_ph_mle)` across all paired, tier, component, PIT,
     expanded, and DiD Cox models, logging `naive_se`, `naive_p_value`,
     `t_df_p_value`, and `n_clusters`, and controlling for `cross_package_touch_count`,
     `pre_pr_90d_distinct_authors`, `repo_age_days`, `agent_family`, and
     `merged_quarter` when present in `polyglot_szz_pr_ledger.csv`.
  3. Point-in-Time (`pit_*`) Shield Sensitivity & Within-Repo Shield-Adoption DiD:
     Resolves `pit_guardrail_tier`, `pit_has_nullable_enable`, `pit_has_strict_warnings`,
     `pit_has_arch_fitness`, and `pit_has_static_analyzer` from the SZZ ledger or
     `polyglot_shield_adoption_timeline.csv` (falling back cleanly to HEAD flags),
     runs `Pit_CoxPH_ManagedOO_ExclHmis_TierDecomposition` and
     `Pit_CoxPH_ManagedOO_ExclHmis_ComponentFlags`, and conducts a within-repo
     pre-vs-post DiD / event study on `0 -> 1` switcher repositories (`>=5` pre,
     `>=5` post clean u30 PRs).
  4. Round-Robin Balanced `Other_Java` Blame Sensitivity, `NQ-07` Survival & Vignettes:
     Balances `Other_Java::Coding_Agent` blame sampling via deterministic SHA-256
     round-robin with a per-repo cap, integrates `NQ-07` `file_survival_30d_pct` /
     turnover across `Tier 1/2/3` and `Java/C#/Go/Rust`, and preserves `VIG-01..VIG-07`.

Outputs:
  - results/data_tables/polyglot_sensitivity_leave_one_out.csv
  - results/data_tables/polyglot_shield_component_cox_log.csv
  - results/data_tables/polyglot_other_java_blame_sensitivity_ledger.csv
  - results/data_tables/polyglot_verified_case_studies.csv
  - results/polyglot_sensitivity_and_tooling_summary.json
"""

from __future__ import annotations

import argparse
import bisect
import csv
import datetime
import hashlib
import inspect
import json
import math
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Sequence

import numpy as np
from scipy import stats

_POLYGLOT_ROOT = Path(__file__).resolve().parents[1]
if str(_POLYGLOT_ROOT) in sys.path:
    sys.path.remove(str(_POLYGLOT_ROOT))
sys.path.insert(0, str(_POLYGLOT_ROOT))

from config.paths import PolyglotPathConfig, get_polyglot_paths, resolve_tier2_bare_dir
from src.m03b_polyglot_line_blame_calibration import (
    BLAME_LEDGER_FIELDS,
    _audit_single_pr,
    _parse_iso_utc,
    _summarize_calibration_slice,
)
from src.utils.attrition_utils import make_attrition_record
from src.utils.stats_helpers import (
    bh_fdr,
    compute_sha256,
    fisher_exact_2x2,
    fit_cox_ph_mle,
    fit_fixed_effects_logistic_regression,
    mantel_haenszel_2x2,
    setup_verbose_logger,
    two_prop_z_test,
    wilson_ci,
    write_csv_strict,
)

EXCLUDED_DOC_TUTORIAL_REPOS: frozenset[str] = frozenset(
    {
        "dotnet/dotnet-api-docs",
        "microsoft/generative-ai-for-beginners-dotnet",
    }
)
EXCLUDED_JAVA_TOP_OUTLIERS: frozenset[str] = frozenset(
    {
        "hmislk/hmis",
        "starrocks/starrocks",
        "datahub-project/datahub",
        "camunda/camunda",
    }
)
ORIGINAL_HUMAN_CORPORA: frozenset[str] = frozenset(
    {
        "AgenticPRs_Human",
        "AIDev_HumanBaseline",
    }
)
BAREGIT_HUMAN_CORPUS: str = "BareGit_SameWindow_Human"
TARGET_LANGUAGES: frozenset[str] = frozenset({"Java", "C#", "Go", "Rust"})

TRACKED_DID_SHIELDS: tuple[tuple[str, str, str], ...] = (
    ("has_nullable_enable", "NullableEnable", "pit_has_nullable_enable_i"),
    ("has_strict_compiler_warnings", "StrictWarnings", "pit_has_strict_warnings_i"),
    ("has_arch_fitness_function", "ArchFitness", "pit_has_arch_fitness_i"),
)

SENSITIVITY_FIELDS: list[str] = [
    "family",
    "slice_id",
    "description",
    "excluded_repos",
    "cohort_filter",
    "matched_strata",
    "arm1_label",
    "arm1_k",
    "arm1_n",
    "arm1_pct",
    "arm1_ci95_low",
    "arm1_ci95_high",
    "arm2_label",
    "arm2_k",
    "arm2_n",
    "arm2_pct",
    "arm2_ci95_low",
    "arm2_ci95_high",
    "diff_pp",
    "or_mh",
    "or_mh_ci95_low",
    "or_mh_ci95_high",
    "mh_p_value",
    "fe_logit_or",
    "fe_logit_p",
    "strat_cox_hr",
    "strat_cox_ci95_low",
    "strat_cox_ci95_high",
    "strat_cox_p",
    "z_p_value",
    "fisher_p_value",
    "achieved_power_pct",
    "bh_fdr_q",
    "arm1_file_survival_30d_pct",
    "arm2_file_survival_30d_pct",
    "file_survival_diff_pp",
    "arm1_turnover_30d_pct",
    "arm2_turnover_30d_pct",
]

COX_COMP_FIELDS: list[str] = [
    "model_name",
    "cohort_scope",
    "stratified_by",
    "excluded_repos",
    "n_obs",
    "n_events",
    "event_rate_pct",
    "n_strata",
    "n_clusters",
    "converged",
    "partial_ll",
    "lr_chi2",
    "lr_p_value",
    "feature",
    "coef",
    "se",
    "naive_se",
    "z_stat",
    "p_value",
    "naive_p_value",
    "t_df_p_value",
    "bh_fdr_q",
    "hazard_ratio",
    "hr_ci95_low",
    "hr_ci95_high",
]

VIGNETTE_FIELDS: list[str] = [
    "vignette_id",
    "vignette_role",
    "repo_full_name",
    "repo_language",
    "author_origin",
    "pr_number",
    "pr_url",
    "guardrail_tier",
    "has_nullable_enable",
    "pre_pr_30d_hotspot_fixes",
    "test_files_count",
    "szz_bugfix_30d",
    "days_to_first_szz_fix",
    "merge_commit_sha",
    "first_szz_fix_sha",
    "fix_subject",
    "mechanism_primary",
    "matched_tokens",
    "blame_strict_hit",
    "blame_prox5_hit",
    "tq_adapted",
    "tq_assertion_count",
]


def _to_int(val: Any, default: int = 0) -> int:
    try:
        s = str(val or "").strip()
        return int(float(s)) if s else default
    except ValueError:
        return default


def _to_opt_int(val: Any) -> int | None:
    s = str(val if val is not None else "").strip()
    if not s:
        return None
    try:
        return int(float(s))
    except ValueError:
        return None


def _to_float(val: Any, default: float | None = None) -> float | None:
    try:
        s = str(val if val is not None else "").strip()
        if not s:
            return default
        out = float(s)
        return out if math.isfinite(out) else default
    except ValueError:
        return default


def _is_truthy(val: Any) -> bool:
    if isinstance(val, bool):
        return val
    return str(val or "").strip().lower() in {"1", "true", "yes", "y"}


def _fmt_opt(val: float | None, digits: int = 4) -> str | float:
    if val is None or not math.isfinite(val):
        return ""
    return round(float(val), digits)


def _mean_opt(vals: list[float | None]) -> float | None:
    clean = [float(v) for v in vals if v is not None and math.isfinite(v)]
    if not clean:
        return None
    return round(sum(clean) / len(clean), 2)


def _median_opt(vals: list[float | None]) -> float | None:
    clean = sorted(float(v) for v in vals if v is not None and math.isfinite(v))
    if not clean:
        return None
    m = len(clean)
    mid = clean[m // 2] if m % 2 == 1 else 0.5 * (clean[m // 2 - 1] + clean[m // 2])
    return round(mid, 2)


def _two_arm_stats(k1: int, n1: int, k2: int, n2: int) -> tuple[float, float, float]:
    """Return `(z_p_value, fisher_p_value, achieved_power_pct)` using shared stats_utils primitives."""
    z_res = two_prop_z_test(k1, n1, k2, n2)
    fp = fisher_exact_2x2(k1, n1, k2, n2)
    return float(z_res["p_value"]), float(fp), float(z_res["achieved_power_pct"])


def _is_bot_human_baseline(row: dict[str, Any]) -> bool:
    """Return True if a Human_Engineer baseline PR comes from a bot or maestro account."""
    origin = (row.get("author_origin") or "").strip()
    if origin != "Human_Engineer":
        return False
    if _is_truthy(row.get("is_bot_baseline")):
        return True
    agent_name = (row.get("agent_name") or "").strip().lower()
    return (
        "[bot]" in agent_name
        or "maestro" in agent_name
        or agent_name == "dotnet-bot"
        or agent_name.endswith("-bot")
    )


def _derive_guardrail_tier(
    *,
    has_arch_fitness: int,
    has_strict_warnings: int,
    has_static_analyzer: int,
    has_nullable_enable: int,
    has_rust_unsafe_forbid: int = 0,
    has_race_detector: int = 0,
    has_codeowners: int = 0,
    workflow_files_count: int = 0,
    has_go_vet: int = 0,
) -> int:
    """Deterministic M01 guardrail tier formula (0..3) for point-in-time shield state."""
    if has_arch_fitness or (
        has_strict_warnings
        and has_static_analyzer
        and (has_nullable_enable or has_rust_unsafe_forbid or has_race_detector or has_codeowners)
    ):
        return 3
    if has_strict_warnings or (
        has_static_analyzer and (has_nullable_enable or workflow_files_count > 0)
    ):
        return 2
    if workflow_files_count > 0 or has_static_analyzer or has_go_vet or has_codeowners:
        return 1
    return 0


def _call_fit_cox_ph_mle(
    times: np.ndarray,
    events: np.ndarray,
    X: np.ndarray,
    feature_names: list[str],
    *,
    strata: Sequence[str] | None = None,
    cluster_ids: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Call `fit_cox_ph_mle`, passing `cluster_ids` safely when supported."""
    sig = inspect.signature(fit_cox_ph_mle)
    kwargs: dict[str, Any] = {"strata": strata}
    if cluster_ids is not None and "cluster_ids" in sig.parameters:
        kwargs["cluster_ids"] = cluster_ids
    return fit_cox_ph_mle(times, events, X, feature_names, **kwargs)


def _call_fit_fe_logit(
    X_cov: np.ndarray,
    y: np.ndarray,
    cov_names: list[str],
    repo_ids: list[str] | None = None,
    *,
    cluster_ids: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Call `fit_fixed_effects_logistic_regression`, passing `cluster_ids` safely when supported."""
    sig = inspect.signature(fit_fixed_effects_logistic_regression)
    kwargs: dict[str, Any] = {}
    if cluster_ids is not None and "cluster_ids" in sig.parameters:
        kwargs["cluster_ids"] = cluster_ids
    return fit_fixed_effects_logistic_regression(X_cov, y, cov_names, repo_ids, **kwargs)


def _derive_quarter_from_dt(dt: datetime.datetime | None) -> str:
    if dt is None:
        return ""
    q = ((dt.month - 1) // 3) + 1
    return f"{dt.year}Q{q}"


def _source_corpus_tokens(row: dict[str, Any]) -> set[str]:
    """Return stripped provenance tokens from semicolon-delimited `source_corpus`."""
    raw = str(row.get("source_corpus") or "").strip()
    if not raw:
        return set()
    return {tok.strip() for tok in raw.split(";") if tok.strip()}


def _load_shields_by_repo(shields_path: Path) -> tuple[dict[str, dict[str, str]], str | None, int]:
    """Load `polyglot_compiler_shields_ledger.csv` indexed by `repo_lower`."""
    if not shields_path.exists():
        return {}, None, 0
    sha = compute_sha256(shields_path)
    n_bytes = shields_path.stat().st_size
    by_repo: dict[str, dict[str, str]] = {}
    with shields_path.open("r", encoding="utf-8", newline="") as f:
        for raw in csv.DictReader(f):
            rlow = (raw.get("repo_lower") or raw.get("repo_full_name") or "").strip().lower()
            if rlow:
                by_repo[rlow] = dict(raw)
    return by_repo, sha, n_bytes


def _enrich_rows_with_shields(
    rows: list[dict[str, Any]],
    shields_by_repo: dict[str, dict[str, str]],
) -> dict[str, int]:
    """Join `repo_source_files_count` and `has_framework_di_orm` from shields ledger by `repo_lower`."""
    matched = 0
    fallback = 0
    for r in rows:
        sh = shields_by_repo.get(r["repo_lower"], {})
        if sh:
            matched += 1
        else:
            fallback += 1
        sh_src = _to_opt_int(sh.get("repo_source_files_count"))
        szz_src = _to_opt_int(r.get("repo_source_files_count"))
        src_count = max(0, sh_src) if sh_src is not None else max(0, szz_src or 0)

        sh_di = _to_opt_int(sh.get("has_framework_di_orm"))
        szz_di = _to_opt_int(r.get("has_framework_di_orm"))
        has_di = (1 if sh_di > 0 else 0) if sh_di is not None else (1 if (szz_di or 0) > 0 else 0)

        r["repo_source_files_count_i"] = src_count
        r["has_framework_di_i"] = has_di
        r["agent_x_framework_di"] = float(r["is_coding_agent"] * has_di)
        r["is_enterprise_di_or_monorepo"] = 1 if (has_di == 1 or src_count >= 2000) else 0
    return {
        "n_rows": len(rows),
        "n_matched_shields": matched,
        "n_fallback_szz": fallback,
    }


def _canonical_shield_flag(raw_name: str) -> str | None:
    low = (raw_name or "").strip().lower()
    if not low:
        return None
    if "nullable" in low:
        return "has_nullable_enable"
    if "strict" in low or "warning" in low or "werror" in low:
        return "has_strict_compiler_warnings"
    if "arch" in low or "fitness" in low:
        return "has_arch_fitness_function"
    if "static" in low or "analyzer" in low:
        return "has_static_analyzer"
    return None


def _parse_shield_adoption_timeline(timeline_path: Path) -> dict[str, Any]:
    """
    Parse `polyglot_shield_adoption_timeline.csv` defensively across snapshot-series,
    long toggle-event, or wide adoption-date schemas.
    Returns `snapshots_by_repo` (chronological list of `(dt, state_dict)`) and
    `adoptions_by_repo` (`{repo_lower: {canonical_flag: adoption_dt}}`).
    """
    out: dict[str, Any] = {
        "exists": False,
        "path": str(timeline_path),
        "sha256": None,
        "n_rows": 0,
        "snapshots_by_repo": {},
        "adoptions_by_repo": {},
    }
    if not timeline_path.exists():
        return out

    out["exists"] = True
    out["sha256"] = compute_sha256(timeline_path)
    with timeline_path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        fields = list(reader.fieldnames or [])
        t_rows = list(reader)
    out["n_rows"] = len(t_rows)
    if not t_rows:
        return out

    field_set = set(fields)
    snapshots: dict[str, list[tuple[datetime.datetime, dict[str, int]]]] = defaultdict(list)
    adoptions: dict[str, dict[str, datetime.datetime]] = defaultdict(dict)

    ts_candidates = (
        "effective_from_utc",
        "snapshot_at",
        "committed_at",
        "effective_at",
        "as_of",
        "as_of_date",
        "date",
        "quarter_end",
        "window_end",
        "timestamp",
        "merged_at",
    )
    ts_col = next((c for c in ts_candidates if c in field_set), None)
    event_ts_candidates = (
        "adopted_at",
        "transition_at",
        "toggled_at",
        "first_enabled_at",
        "enabled_at",
        "adoption_date",
        "first_seen_at",
    )
    event_ts_col = next((c for c in event_ts_candidates if c in field_set), None)
    shield_name_col = next(
        (c for c in ("shield_name", "shield", "shield_flag", "flag", "feature", "component", "metric") if c in field_set),
        None,
    )

    wide_date_cols: dict[str, str] = {}
    for col in fields:
        clow = col.lower()
        if any(
            suf in clow
            for suf in (
                "adopted_at",
                "toggled_at",
                "transition_at",
                "enabled_at",
                "first_seen_at",
                "adoption_date",
                "introduced_at",
            )
        ) or (clow.startswith("first_") and clow.endswith("_at")):
            canon = _canonical_shield_flag(clow)
            if canon:
                wide_date_cols[col] = canon

    def _extract_state(raw: dict[str, str]) -> dict[str, int]:
        st: dict[str, int] = {}
        gt = _to_opt_int(raw.get("pit_guardrail_tier"))
        if gt is None:
            gt = _to_opt_int(raw.get("guardrail_tier"))
        if gt is not None:
            st["guardrail_tier"] = gt

        aliases = (
            ("has_nullable_enable", ("pit_has_nullable_enable", "has_nullable_enable")),
            ("has_strict_compiler_warnings", ("pit_has_strict_warnings", "pit_has_strict_compiler_warnings", "has_strict_compiler_warnings", "has_strict_warnings")),
            ("has_arch_fitness_function", ("pit_has_arch_fitness", "pit_has_arch_fitness_function", "has_arch_fitness_function", "has_arch_fitness")),
            ("has_static_analyzer", ("pit_has_static_analyzer", "has_static_analyzer")),
        )
        for canon, cols in aliases:
            for c in cols:
                v = _to_opt_int(raw.get(c))
                if v is not None:
                    st[canon] = 1 if v > 0 else 0
                    break
        return st

    for raw in t_rows:
        rlow = (
            raw.get("repo_lower")
            or raw.get("repo_full_name")
            or raw.get("repo_name")
            or raw.get("full_name")
            or ""
        ).strip().lower()
        if not rlow:
            continue

        # Layout 1: Long event/toggle row (`shield_name` + adoption timestamp)
        if shield_name_col is not None:
            canon = _canonical_shield_flag(raw.get(shield_name_col, ""))
            dt = _parse_iso_utc(raw.get(event_ts_col or ts_col or "", ""))
            if canon and dt is not None:
                from_v = _to_opt_int(raw.get("from_val") or raw.get("initial_val") or raw.get("from_value") or raw.get("baseline_value"))
                to_v = _to_opt_int(raw.get("to_val") or raw.get("final_val") or raw.get("to_value") or raw.get("head_value"))
                toggled_col = raw.get("toggled_0_to_1") or raw.get("is_0_to_1_toggle")
                ok_toggle = True
                if toggled_col is not None and str(toggled_col).strip() != "":
                    ok_toggle = _is_truthy(toggled_col)
                elif from_v is not None and to_v is not None:
                    ok_toggle = from_v == 0 and to_v == 1
                elif to_v is not None:
                    ok_toggle = to_v == 1
                if ok_toggle:
                    prev_dt = adoptions[rlow].get(canon)
                    if prev_dt is None or dt < prev_dt:
                        adoptions[rlow][canon] = dt
            continue

        # Layout 2: Wide per-repo adoption-date columns
        if wide_date_cols and ts_col is None:
            for col, canon in wide_date_cols.items():
                dt = _parse_iso_utc(raw.get(col, ""))
                if dt is not None:
                    init_v = _to_opt_int(raw.get(f"initial_{canon}") or raw.get(f"baseline_{canon}"))
                    if init_v is None or init_v == 0:
                        prev_dt = adoptions[rlow].get(canon)
                        if prev_dt is None or dt < prev_dt:
                            adoptions[rlow][canon] = dt
            continue

        # Layout 3: Time-series snapshots per repo
        if ts_col is not None:
            dt = _parse_iso_utc(raw.get(ts_col, ""))
            if dt is not None:
                st = _extract_state(raw)
                if st:
                    snapshots[rlow].append((dt, st))

    # Derive chronological 0 -> 1 adoption dates from snapshot series when present
    sorted_snapshots: dict[str, tuple[list[datetime.datetime], list[dict[str, int]]]] = {}
    for rlow, items in snapshots.items():
        items.sort(key=lambda pair: pair[0])
        dts = [pair[0] for pair in items]
        sts = [pair[1] for pair in items]
        sorted_snapshots[rlow] = (dts, sts)
        for canon in ("has_nullable_enable", "has_strict_compiler_warnings", "has_arch_fitness_function", "has_static_analyzer"):
            seq = [(dt, st[canon]) for dt, st in items if canon in st]
            if len(seq) < 2:
                continue
            saw_zero = False
            adopt_dt: datetime.datetime | None = None
            for dt, val in seq:
                if val == 0:
                    saw_zero = True
                    adopt_dt = None
                elif val == 1 and saw_zero and adopt_dt is None:
                    adopt_dt = dt
            if adopt_dt is not None and seq[-1][1] == 1 and canon not in adoptions[rlow]:
                adoptions[rlow][canon] = adopt_dt

    out["snapshots_by_repo"] = sorted_snapshots
    out["adoptions_by_repo"] = {k: dict(v) for k, v in adoptions.items()}
    return out


def _load_u30_szz_dataset(ledger_path: Path) -> tuple[list[dict[str, Any]], list[str], str, int]:
    """Load strictly `uncensored_30d == 1` rows with cleaned numeric, hygiene, and expanded covariates."""
    sha = compute_sha256(ledger_path)
    n_bytes = ledger_path.stat().st_size
    rows: list[dict[str, Any]] = []
    with ledger_path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        fieldnames = list(reader.fieldnames or [])
        for raw in reader:
            if _to_int(raw.get("uncensored_30d"), 0) != 1:
                continue
            event = _to_int(raw.get("szz_bugfix_30d"), 0)
            d_fix = _to_float(raw.get("days_to_first_szz_fix"))
            if event == 1 and d_fix is not None and 0.0 < d_fix <= 30.0:
                time_30d = d_fix
            else:
                time_30d = 30.0
            churn = max(0.0, _to_float(raw.get("diff_churn"), 0.0) or 0.0)
            files = max(0, _to_int(raw.get("files_changed"), 0))
            src_cnt = max(0, _to_int(raw.get("src_files_count"), 0))
            hotspot_30 = max(0, _to_int(raw.get("pre_pr_30d_hotspot_fixes"), 0))
            test_files = max(0, _to_int(raw.get("test_files_count"), 0))
            origin = (raw.get("author_origin") or "").strip()
            lang = (raw.get("repo_language") or "").strip()
            regime = (raw.get("language_regime") or "").strip()
            repo_full = (raw.get("repo_full_name") or "").strip()
            repo_lower = (raw.get("repo_lower") or repo_full).strip().lower()
            gt = _to_int(raw.get("guardrail_tier"), 1)
            merged_dt = _parse_iso_utc(raw.get("merged_at") or "")

            # Clean cohort flags
            is_bot_human = _is_bot_human_baseline(raw)
            is_doc_repo = repo_lower in EXCLUDED_DOC_TUTORIAL_REPOS
            is_clean = (src_cnt >= 1) and (not is_bot_human) and (not is_doc_repo)

            # Expanded covariates (graceful .get(..., 0) fallback when absent)
            cross_pkg = max(0.0, _to_float(raw.get("cross_package_touch_count", 0), 0.0) or 0.0)
            authors_90d = max(0.0, _to_float(raw.get("pre_pr_90d_distinct_authors", 0), 0.0) or 0.0)
            repo_age = max(0.0, _to_float(raw.get("repo_age_days", 0), 0.0) or 0.0)
            agent_family_norm = (raw.get("agent_family") or "").strip()
            merged_quarter_col = (raw.get("merged_quarter") or "").strip()
            merged_quarter_derived = merged_quarter_col or _derive_quarter_from_dt(merged_dt)

            # NQ-07 File Survival / Turnover
            surv30 = _to_float(raw.get("file_survival_30d_pct"))
            surv30_all = _to_float(raw.get("file_survival_30d_all_commits_pct"))
            turn30 = round(max(0.0, 100.0 - surv30), 2) if surv30 is not None else None

            row = dict(raw)
            row.update(
                {
                    "repo_lower": repo_lower,
                    "repo_full_name": repo_full,
                    "repo_language": lang,
                    "language_regime": regime,
                    "author_origin": origin,
                    "is_coding_agent": 1 if origin == "Coding_Agent" else 0,
                    "szz_30": 1 if event == 1 else 0,
                    "time_30d": float(time_30d),
                    "merged_dt": merged_dt,
                    "src_files_count_i": src_cnt,
                    "is_bot_human_baseline": is_bot_human,
                    "is_doc_tutorial_repo": is_doc_repo,
                    "is_clean_cohort": is_clean,
                    "log_churn": math.log1p(churn),
                    "log_files": math.log1p(files),
                    "log_hotspot_30d": math.log1p(hotspot_30),
                    "log_cross_package": math.log1p(cross_pkg),
                    "log_pre_pr_90d_authors": math.log1p(authors_90d),
                    "log_repo_age_days": math.log1p(repo_age),
                    "agent_family_norm": agent_family_norm,
                    "merged_quarter_norm": merged_quarter_col,
                    "merged_quarter_derived": merged_quarter_derived,
                    "pre_pr_30d_hotspot_fixes_i": hotspot_30,
                    "is_cold": 1 if hotspot_30 == 0 else 0,
                    "has_test_files": 1 if test_files > 0 else 0,
                    "guardrail_tier_i": gt,
                    "tier2_shield": 1 if gt == 2 else 0,
                    "tier3_monolith_arch": 1 if gt >= 3 else 0,
                    "has_nullable_enable_i": _to_int(raw.get("has_nullable_enable"), 0),
                    "has_strict_warnings_i": _to_int(raw.get("has_strict_compiler_warnings"), 0),
                    "has_static_analyzer_i": _to_int(raw.get("has_static_analyzer"), 0),
                    "has_arch_fitness_i": _to_int(raw.get("has_arch_fitness_function"), 0),
                    "has_framework_di_i": _to_int(raw.get("has_framework_di_orm"), 0),
                    "has_rust_unsafe_forbid_i": _to_int(raw.get("has_rust_unsafe_forbid"), 0),
                    "has_race_detector_i": _to_int(raw.get("has_race_detector"), 0),
                    "has_codeowners_i": _to_int(raw.get("has_codeowners"), 0),
                    "has_go_vet_i": _to_int(raw.get("has_go_vet"), 0),
                    "workflow_files_count_i": _to_int(raw.get("workflow_files_count"), 0),
                    "is_java": 1 if lang == "Java" else 0,
                    "is_managed_oo": 1 if regime == "Managed_OO" else 0,
                    "file_survival_30d_pct_f": surv30,
                    "file_survival_30d_all_commits_pct_f": surv30_all,
                    "turnover_30d_pct_f": turn30,
                }
            )
            rows.append(row)
    return rows, fieldnames, sha, n_bytes


def _load_u30_szz_rows(ledger_path: Path) -> tuple[list[dict[str, Any]], str, int]:
    """Backward-compatible wrapper returning `(rows, sha256, n_bytes)` for `uncensored_30d == 1`."""
    rows, _fields, sha, n_bytes = _load_u30_szz_dataset(ledger_path)
    return rows, sha, n_bytes


def _resolve_pit_shields(
    rows: list[dict[str, Any]],
    ledger_fieldnames: list[str],
    timeline_info: dict[str, Any],
) -> str:
    """
    Populate `pit_guardrail_tier_i`, `pit_tier2_shield`, `pit_tier3_monolith_arch`,
    `pit_has_nullable_enable_i`, `pit_has_strict_warnings_i`, `pit_has_arch_fitness_i`,
    and `pit_has_static_analyzer_i` on every row.
    Precedence: ledger `pit_*` columns -> `polyglot_shield_adoption_timeline.csv` -> HEAD fallback.
    """
    field_set = set(ledger_fieldnames)
    ledger_has_pit = any(
        c in field_set
        for c in (
            "pit_guardrail_tier",
            "pit_has_nullable_enable",
            "pit_has_strict_warnings",
            "pit_has_strict_compiler_warnings",
            "pit_has_arch_fitness",
            "pit_has_arch_fitness_function",
            "pit_has_static_analyzer",
        )
    )
    snapshots_by_repo: dict[str, tuple[list[datetime.datetime], list[dict[str, int]]]] = timeline_info.get(
        "snapshots_by_repo", {}
    )
    adoptions_by_repo: dict[str, dict[str, datetime.datetime]] = timeline_info.get(
        "adoptions_by_repo", {}
    )

    used_ledger = 0
    used_timeline = 0
    used_fallback = 0

    for r in rows:
        rlow = r["repo_lower"]
        mdt = r.get("merged_dt")

        # Start from HEAD baseline fallback
        pit_null = r["has_nullable_enable_i"]
        pit_warn = r["has_strict_warnings_i"]
        pit_arch = r["has_arch_fitness_i"]
        pit_stat = r["has_static_analyzer_i"]
        pit_gt: int | None = None
        row_src = "head_fallback"

        # Timeline resolution when available
        if mdt is not None:
            snap_entry = snapshots_by_repo.get(rlow)
            adopt_entry = adoptions_by_repo.get(rlow, {})
            if snap_entry is not None:
                dts, sts = snap_entry
                pos = bisect.bisect_right(dts, mdt)
                snap_st = sts[pos - 1] if pos > 0 else sts[0]
                if "has_nullable_enable" in snap_st:
                    pit_null = snap_st["has_nullable_enable"]
                if "has_strict_compiler_warnings" in snap_st:
                    pit_warn = snap_st["has_strict_compiler_warnings"]
                if "has_arch_fitness_function" in snap_st:
                    pit_arch = snap_st["has_arch_fitness_function"]
                if "has_static_analyzer" in snap_st:
                    pit_stat = snap_st["has_static_analyzer"]
                if "guardrail_tier" in snap_st:
                    pit_gt = snap_st["guardrail_tier"]
                row_src = "timeline_csv"
            elif adopt_entry:
                if "has_nullable_enable" in adopt_entry:
                    pit_null = 1 if mdt >= adopt_entry["has_nullable_enable"] else 0
                if "has_strict_compiler_warnings" in adopt_entry:
                    pit_warn = 1 if mdt >= adopt_entry["has_strict_compiler_warnings"] else 0
                if "has_arch_fitness_function" in adopt_entry:
                    pit_arch = 1 if mdt >= adopt_entry["has_arch_fitness_function"] else 0
                if "has_static_analyzer" in adopt_entry:
                    pit_stat = 1 if mdt >= adopt_entry["has_static_analyzer"] else 0
                row_src = "timeline_csv"

        # Ledger pit_* columns override if non-empty
        if ledger_has_pit:
            l_null = _to_opt_int(r.get("pit_has_nullable_enable"))
            l_warn = _to_opt_int(r.get("pit_has_strict_warnings"))
            if l_warn is None:
                l_warn = _to_opt_int(r.get("pit_has_strict_compiler_warnings"))
            l_arch = _to_opt_int(r.get("pit_has_arch_fitness"))
            if l_arch is None:
                l_arch = _to_opt_int(r.get("pit_has_arch_fitness_function"))
            l_stat = _to_opt_int(r.get("pit_has_static_analyzer"))
            l_gt = _to_opt_int(r.get("pit_guardrail_tier"))

            if any(v is not None for v in (l_null, l_warn, l_arch, l_stat, l_gt)):
                if l_null is not None:
                    pit_null = 1 if l_null > 0 else 0
                if l_warn is not None:
                    pit_warn = 1 if l_warn > 0 else 0
                if l_arch is not None:
                    pit_arch = 1 if l_arch > 0 else 0
                if l_stat is not None:
                    pit_stat = 1 if l_stat > 0 else 0
                if l_gt is not None:
                    pit_gt = l_gt
                row_src = "ledger_pit_cols"

        if pit_gt is None:
            if row_src == "head_fallback":
                pit_gt = r["guardrail_tier_i"]
            else:
                pit_gt = _derive_guardrail_tier(
                    has_arch_fitness=pit_arch,
                    has_strict_warnings=pit_warn,
                    has_static_analyzer=pit_stat,
                    has_nullable_enable=pit_null,
                    has_rust_unsafe_forbid=r["has_rust_unsafe_forbid_i"],
                    has_race_detector=r["has_race_detector_i"],
                    has_codeowners=r["has_codeowners_i"],
                    workflow_files_count=r["workflow_files_count_i"],
                    has_go_vet=r["has_go_vet_i"],
                )

        if row_src == "ledger_pit_cols":
            used_ledger += 1
        elif row_src == "timeline_csv":
            used_timeline += 1
        else:
            used_fallback += 1

        r["pit_has_nullable_enable_i"] = pit_null
        r["pit_has_strict_warnings_i"] = pit_warn
        r["pit_has_arch_fitness_i"] = pit_arch
        r["pit_has_static_analyzer_i"] = pit_stat
        r["pit_guardrail_tier_i"] = pit_gt
        r["pit_tier2_shield"] = 1 if pit_gt == 2 else 0
        r["pit_tier3_monolith_arch"] = 1 if pit_gt >= 3 else 0
        r["pit_resolution_source"] = row_src

    if used_ledger > 0 and used_timeline == 0 and used_fallback == 0:
        return "ledger_pit_cols"
    if used_ledger > 0:
        return "ledger_pit_cols+hybrid"
    if used_timeline > 0:
        return "timeline_csv" if used_fallback == 0 else "timeline_csv+head_fallback"
    return "head_fallback"


def _extract_paired_arm_rows(
    rows: list[dict[str, Any]],
    *,
    excluded_repos: set[str],
    lang_filter: set[str],
    cold_only: bool = False,
    row_predicate: Any = None,
    arm1_label: str = "Human_Engineer",
    arm2_label: str = "Coding_Agent",
    arm_classifier: Any = None,
) -> tuple[
    list[str],
    list[dict[str, Any]],
    list[dict[str, Any]],
    list[dict[str, Any]],
    list[tuple[int, int, int, int]],
]:
    """Filter rows and return paired within-repo arm lists and 2x2 MH strata."""
    sub: list[dict[str, Any]] = []
    for r in rows:
        if r["repo_language"] not in lang_filter or r["repo_lower"] in excluded_repos:
            continue
        if cold_only and r["is_cold"] != 1:
            continue
        if row_predicate is not None and not row_predicate(r):
            continue
        arm = arm_classifier(r) if arm_classifier is not None else r["author_origin"]
        if arm not in {arm1_label, arm2_label}:
            continue
        sub.append((r, arm))

    by_repo: dict[str, dict[str, list[dict[str, Any]]]] = defaultdict(
        lambda: {arm1_label: [], arm2_label: []}
    )
    for r, arm in sub:
        by_repo[r["repo_lower"]][arm].append(r)

    paired_repos = sorted(
        repo
        for repo, arms in by_repo.items()
        if len(arms[arm2_label]) >= 1 and len(arms[arm1_label]) >= 1
    )
    paired_rows: list[dict[str, Any]] = []
    arm1_rows_all: list[dict[str, Any]] = []
    arm2_rows_all: list[dict[str, Any]] = []
    strata: list[tuple[int, int, int, int]] = []
    for repo in paired_repos:
        a2s = by_repo[repo][arm2_label]
        a1s = by_repo[repo][arm1_label]
        a = sum(r["szz_30"] for r in a2s)
        b = len(a2s) - a
        c = sum(r["szz_30"] for r in a1s)
        d = len(a1s) - c
        strata.append((a, b, c, d))
        arm1_rows_all.extend(a1s)
        arm2_rows_all.extend(a2s)
        paired_rows.extend(a1s)
        paired_rows.extend(a2s)
    return paired_repos, paired_rows, arm1_rows_all, arm2_rows_all, strata


def _paired_subset_metrics(
    rows: list[dict[str, Any]],
    *,
    family: str,
    slice_id: str,
    description: str,
    excluded_repos: set[str],
    lang_filter: set[str],
    cohort_filter: str = "Clean_All_Paired",
    cold_only: bool = False,
    row_predicate: Any = None,
    filter_constant_covs: bool = False,
    min_paired_rows: int = 30,
    min_arm_n: int = 10,
    arm1_label: str = "Human_Engineer",
    arm2_label: str = "Coding_Agent",
    arm_classifier: Any = None,
    treatment_feature: str = "is_coding_agent",
) -> dict[str, Any]:
    """Run paired MH, FE Logit, and cluster-robust repo-stratified Cox PH on a target slice."""
    paired_repos, paired_rows, hu_rows_all, ag_rows_all, strata = _extract_paired_arm_rows(
        rows,
        excluded_repos=excluded_repos,
        lang_filter=lang_filter,
        cold_only=cold_only,
        row_predicate=row_predicate,
        arm1_label=arm1_label,
        arm2_label=arm2_label,
        arm_classifier=arm_classifier,
    )
    hu_n = len(hu_rows_all)
    hu_k = sum(r["szz_30"] for r in hu_rows_all)
    ag_n = len(ag_rows_all)
    ag_k = sum(r["szz_30"] for r in ag_rows_all)

    mh = mantel_haenszel_2x2(strata)
    hu_pct = round(100.0 * hu_k / hu_n, 2) if hu_n else 0.0
    ag_pct = round(100.0 * ag_k / ag_n, 2) if ag_n else 0.0
    hu_lo, hu_hi = wilson_ci(hu_k, hu_n)
    ag_lo, ag_hi = wilson_ci(ag_k, ag_n)
    zp, fp, pwr = _two_arm_stats(hu_k, hu_n, ag_k, ag_n)

    hu_surv = _mean_opt([r.get("file_survival_30d_pct_f") for r in hu_rows_all])
    ag_surv = _mean_opt([r.get("file_survival_30d_pct_f") for r in ag_rows_all])
    surv_diff = round(ag_surv - hu_surv, 2) if (ag_surv is not None and hu_surv is not None) else None
    hu_turn = round(max(0.0, 100.0 - hu_surv), 2) if hu_surv is not None else None
    ag_turn = round(max(0.0, 100.0 - ag_surv), 2) if ag_surv is not None else None

    fe_res = {"odds_ratio": None, "p_value": None}
    cox_res = {"hazard_ratio": None, "ci95_low": None, "ci95_high": None, "p_value": None}

    if len(paired_rows) >= min_paired_rows and ag_n >= min_arm_n and hu_n >= min_arm_n:
        cov_names = [treatment_feature, "has_test_files", "log_churn", "log_files", "log_hotspot_30d"]
        if filter_constant_covs:
            cov_names = _filter_non_constant_features(paired_rows, cov_names)
        if treatment_feature in cov_names and (not filter_constant_covs or len(paired_repos) >= 2):
            X_fe = np.asarray([[float(r.get(c, 0.0) or 0.0) for c in cov_names] for r in paired_rows], dtype=np.float64)
            y_fe = np.asarray([r["szz_30"] for r in paired_rows], dtype=np.float64)
            repo_ids = [r["repo_full_name"] for r in paired_rows]
            fe = _call_fit_fe_logit(X_fe, y_fe, cov_names, repo_ids, cluster_ids=repo_ids)
            if fe.get("converged"):
                for coef in fe.get("coefficients", []):
                    if coef["feature"] == treatment_feature:
                        if not filter_constant_covs or (
                            float(coef.get("se", 0.0)) > 0.0
                            and math.isfinite(float(coef.get("odds_ratio", 0.0)))
                            and math.isfinite(float(coef.get("p_value", 1.0)))
                        ):
                            fe_res = {"odds_ratio": coef["odds_ratio"], "p_value": coef["p_value"]}
                        break

            t_arr = np.asarray([r["time_30d"] for r in paired_rows], dtype=np.float64)
            e_arr = np.asarray([r["szz_30"] for r in paired_rows], dtype=np.int64)
            cox = _call_fit_cox_ph_mle(
                t_arr,
                e_arr,
                X_fe,
                cov_names,
                strata=repo_ids,
                cluster_ids=repo_ids,
            )
            if cox.get("converged"):
                n_cl = int(cox.get("n_clusters") or cox.get("n_strata") or len(paired_repos))
                for coef in cox.get("coefficients", []):
                    if coef["feature"] == treatment_feature:
                        hr_v = float(coef.get("hazard_ratio", 1.0))
                        lo_v = float(coef.get("hr_ci95_low", 1.0))
                        hi_v = float(coef.get("hr_ci95_high", 1.0))
                        se_v = float(coef.get("se", 0.0))
                        if not filter_constant_covs or (
                            n_cl >= 2
                            and se_v > 0.0
                            and math.isfinite(hr_v)
                            and math.isfinite(lo_v)
                            and math.isfinite(hi_v)
                            and lo_v <= hr_v <= hi_v
                        ):
                            cox_res = {
                                "hazard_ratio": coef["hazard_ratio"],
                                "ci95_low": coef["hr_ci95_low"],
                                "ci95_high": coef["hr_ci95_high"],
                                "p_value": coef["p_value"],
                            }
                        break

    return {
        "family": family,
        "slice_id": slice_id,
        "description": description,
        "excluded_repos": ";".join(sorted(excluded_repos)) if excluded_repos else "None",
        "cohort_filter": cohort_filter,
        "matched_strata": len(paired_repos),
        "arm1_label": arm1_label,
        "arm1_k": hu_k,
        "arm1_n": hu_n,
        "arm1_pct": hu_pct,
        "arm1_ci95_low": round(100.0 * hu_lo, 2),
        "arm1_ci95_high": round(100.0 * hu_hi, 2),
        "arm2_label": arm2_label,
        "arm2_k": ag_k,
        "arm2_n": ag_n,
        "arm2_pct": ag_pct,
        "arm2_ci95_low": round(100.0 * ag_lo, 2),
        "arm2_ci95_high": round(100.0 * ag_hi, 2),
        "diff_pp": round(ag_pct - hu_pct, 2),
        "or_mh": _fmt_opt(mh.get("or_mh"), 4),
        "or_mh_ci95_low": _fmt_opt(mh.get("ci95_low"), 4),
        "or_mh_ci95_high": _fmt_opt(mh.get("ci95_high"), 4),
        "mh_p_value": round(float(mh.get("p_value", 1.0)), 8),
        "fe_logit_or": _fmt_opt(fe_res["odds_ratio"], 4),
        "fe_logit_p": _fmt_opt(fe_res["p_value"], 8),
        "strat_cox_hr": _fmt_opt(cox_res["hazard_ratio"], 4),
        "strat_cox_ci95_low": _fmt_opt(cox_res["ci95_low"], 4),
        "strat_cox_ci95_high": _fmt_opt(cox_res["ci95_high"], 4),
        "strat_cox_p": _fmt_opt(cox_res["p_value"], 8),
        "z_p_value": round(float(zp), 8),
        "fisher_p_value": round(float(fp), 8),
        "achieved_power_pct": pwr,
        "bh_fdr_q": "",
        "arm1_file_survival_30d_pct": _fmt_opt(hu_surv, 2),
        "arm2_file_survival_30d_pct": _fmt_opt(ag_surv, 2),
        "file_survival_diff_pp": _fmt_opt(surv_diff, 2),
        "arm1_turnover_30d_pct": _fmt_opt(hu_turn, 2),
        "arm2_turnover_30d_pct": _fmt_opt(ag_turn, 2),
    }


def _two_group_sensitivity_row(
    *,
    family: str,
    slice_id: str,
    description: str,
    excluded_repos: set[str],
    cohort_filter: str,
    arm1_label: str,
    arm1_k: int,
    arm1_n: int,
    arm2_label: str,
    arm2_k: int,
    arm2_n: int,
    arm1_survival: float | None = None,
    arm2_survival: float | None = None,
) -> dict[str, Any]:
    """Build two-group proportion contrast row using shared sensitivity schema."""
    p1 = round(100.0 * arm1_k / arm1_n, 2) if arm1_n else 0.0
    p2 = round(100.0 * arm2_k / arm2_n, 2) if arm2_n else 0.0
    l1, h1 = wilson_ci(arm1_k, arm1_n)
    l2, h2 = wilson_ci(arm2_k, arm2_n)
    zp, fp, pwr = _two_arm_stats(arm1_k, arm1_n, arm2_k, arm2_n)
    a, b = arm2_k, max(0, arm2_n - arm2_k)
    c, d = arm1_k, max(0, arm1_n - arm1_k)
    or_raw = (a * d) / (b * c) if (b > 0 and c > 0) else None
    surv_diff = (
        round(arm2_survival - arm1_survival, 2)
        if (arm1_survival is not None and arm2_survival is not None)
        else None
    )
    t1 = round(max(0.0, 100.0 - arm1_survival), 2) if arm1_survival is not None else None
    t2 = round(max(0.0, 100.0 - arm2_survival), 2) if arm2_survival is not None else None
    return {
        "family": family,
        "slice_id": slice_id,
        "description": description,
        "excluded_repos": ";".join(sorted(excluded_repos)) if excluded_repos else "None",
        "cohort_filter": cohort_filter,
        "matched_strata": 0,
        "arm1_label": arm1_label,
        "arm1_k": arm1_k,
        "arm1_n": arm1_n,
        "arm1_pct": p1,
        "arm1_ci95_low": round(100.0 * l1, 2),
        "arm1_ci95_high": round(100.0 * h1, 2),
        "arm2_label": arm2_label,
        "arm2_k": arm2_k,
        "arm2_n": arm2_n,
        "arm2_pct": p2,
        "arm2_ci95_low": round(100.0 * l2, 2),
        "arm2_ci95_high": round(100.0 * h2, 2),
        "diff_pp": round(p2 - p1, 2),
        "or_mh": _fmt_opt(or_raw, 4),
        "or_mh_ci95_low": "",
        "or_mh_ci95_high": "",
        "mh_p_value": round(float(fp), 8),
        "fe_logit_or": "",
        "fe_logit_p": "",
        "strat_cox_hr": "",
        "strat_cox_ci95_low": "",
        "strat_cox_ci95_high": "",
        "strat_cox_p": "",
        "z_p_value": round(float(zp), 8),
        "fisher_p_value": round(float(fp), 8),
        "achieved_power_pct": pwr,
        "bh_fdr_q": "",
        "arm1_file_survival_30d_pct": _fmt_opt(arm1_survival, 2),
        "arm2_file_survival_30d_pct": _fmt_opt(arm2_survival, 2),
        "file_survival_diff_pp": _fmt_opt(surv_diff, 2),
        "arm1_turnover_30d_pct": _fmt_opt(t1, 2),
        "arm2_turnover_30d_pct": _fmt_opt(t2, 2),
    }


def _filter_non_constant_features(
    rows: list[dict[str, Any]],
    features: list[str],
) -> list[str]:
    """Keep only features with >1 distinct value in `rows` so MLE design stays full-rank."""
    if not rows:
        return []
    kept: list[str] = []
    for feat in features:
        vals = {float(r.get(feat, 0.0) or 0.0) for r in rows}
        if len(vals) > 1:
            kept.append(feat)
    return kept


def _build_expanded_cox_features(
    rows: list[dict[str, Any]],
    base_features: list[str],
    ledger_fieldnames: list[str],
    *,
    min_level_obs: int = 20,
    min_level_events: int = 3,
) -> tuple[list[str], list[str]]:
    """
    Append optional expanded covariates (`cross_package_touch_count`, `pre_pr_90d_distinct_authors`,
    `repo_age_days`, `agent_family`, `merged_quarter`) when present in `polyglot_szz_pr_ledger.csv`
    with non-trivial support and zero collinearity against `is_coding_agent`.
    """
    field_set = set(ledger_fieldnames)
    expanded = list(base_features)
    added: list[str] = []

    cont_specs = (
        ("cross_package_touch_count", "log_cross_package"),
        ("pre_pr_90d_distinct_authors", "log_pre_pr_90d_authors"),
        ("repo_age_days", "log_repo_age_days"),
    )
    for raw_col, mapped_col in cont_specs:
        if raw_col in field_set and mapped_col not in expanded:
            if len({float(r.get(mapped_col, 0.0) or 0.0) for r in rows}) > 1:
                expanded.append(mapped_col)
                added.append(mapped_col)

    # `agent_family` contrasts (only within `is_coding_agent == 1`, omitting modal agent family so
    # `is_coding_agent` remains identifiable without exact collinearity).
    if "agent_family" in field_set:
        fam_counts: Counter[str] = Counter()
        fam_events: Counter[str] = Counter()
        for r in rows:
            if r["is_coding_agent"] != 1:
                continue
            fam = str(r.get("agent_family_norm") or "").strip()
            if not fam or fam.lower() in {"human", "human_engineer"}:
                continue
            fam_counts[fam] += 1
            fam_events[fam] += int(r["szz_30"])
        if len(fam_counts) >= 2:
            ref_fam = max(sorted(fam_counts.keys()), key=lambda k: (fam_counts[k], k))
            for fam in sorted(fam_counts.keys()):
                if fam == ref_fam:
                    continue
                cnt = fam_counts[fam]
                ev = fam_events[fam]
                if cnt >= min_level_obs and ev >= min_level_events and (cnt - ev) >= min_level_events:
                    col_nm = f"agent_family__{fam}"
                    for r in rows:
                        r[col_nm] = 1.0 if (r["is_coding_agent"] == 1 and r.get("agent_family_norm") == fam) else 0.0
                    expanded.append(col_nm)
                    added.append(col_nm)

    # `merged_quarter` fixed effects (omitting modal quarter as reference level)
    if "merged_quarter" in field_set:
        q_counts: Counter[str] = Counter()
        q_events: Counter[str] = Counter()
        for r in rows:
            q_val = str(r.get("merged_quarter_norm") or "").strip()
            if not q_val:
                continue
            q_counts[q_val] += 1
            q_events[q_val] += int(r["szz_30"])
        if len(q_counts) >= 2:
            ref_q = max(sorted(q_counts.keys()), key=lambda k: (q_counts[k], k))
            for q_val in sorted(q_counts.keys()):
                if q_val == ref_q:
                    continue
                cnt = q_counts[q_val]
                ev = q_events[q_val]
                if cnt >= min_level_obs and ev >= min_level_events and (cnt - ev) >= min_level_events:
                    col_nm = f"merged_quarter__{q_val}"
                    for r in rows:
                        r[col_nm] = 1.0 if r.get("merged_quarter_norm") == q_val else 0.0
                    expanded.append(col_nm)
                    added.append(col_nm)

    return expanded, added


def _fit_and_collect_cox_rows(
    *,
    model_name: str,
    cohort_scope: str,
    rows: list[dict[str, Any]],
    features: list[str],
    strata_by_repo: bool,
    excluded_repos: set[str],
    cox_log_rows: list[dict[str, Any]],
    only_append_if_valid: bool = False,
    min_clusters: int = 1,
) -> dict[str, Any]:
    """Fit Cox PH via shared `fit_cox_ph_mle` with cluster-robust SEs and emit log rows."""
    active_features = _filter_non_constant_features(rows, features)
    excl_str = ";".join(sorted(excluded_repos)) if excluded_repos else "None"
    if len(rows) < 15 or not active_features:
        return {
            "model_name": model_name,
            "cohort_scope": cohort_scope,
            "n_obs": len(rows),
            "n_events": sum(int(r.get("szz_30", 0)) for r in rows),
            "event_rate_pct": 0.0,
            "n_clusters": len({r["repo_full_name"] for r in rows if r.get("repo_full_name")}),
            "converged": False,
            "valid_for_table": False,
            "partial_ll": 0.0,
            "lr_chi2": 0.0,
            "lr_p_value": 1.0,
            "active_features": active_features,
            "coefficients": {},
        }

    t_arr = np.asarray([r["time_30d"] for r in rows], dtype=np.float64)
    e_arr = np.asarray([r["szz_30"] for r in rows], dtype=np.int64)
    X_arr = np.asarray([[float(r.get(f, 0.0) or 0.0) for f in active_features] for r in rows], dtype=np.float64)
    repo_clusters = [r["repo_full_name"] for r in rows]
    strata = repo_clusters if strata_by_repo else None
    res = _call_fit_cox_ph_mle(
        t_arr,
        e_arr,
        X_arr,
        active_features,
        strata=strata,
        cluster_ids=repo_clusters,
    )

    n_obs = int(res.get("n_obs", 0))
    n_events = int(res.get("n_events", 0))
    ev_rate = round(100.0 * n_events / n_obs, 2) if n_obs else 0.0
    n_clusters_raw = res.get("n_clusters")
    if n_clusters_raw is not None and int(n_clusters_raw) > 0:
        n_clusters = int(n_clusters_raw)
    elif strata_by_repo and res.get("n_strata"):
        n_clusters = int(res["n_strata"])
    else:
        n_clusters = len({c for c in repo_clusters if c})

    raw_coefs = res.get("coefficients", [])
    enriched_coefs: list[dict[str, Any]] = []
    all_valid = bool(res.get("converged", False)) and len(raw_coefs) > 0 and n_clusters >= min_clusters

    for coef in raw_coefs:
        se_val = float(coef.get("se", 0.0))
        p_val = float(coef.get("p_value", 1.0))
        z_stat = float(coef.get("z_stat", 0.0))
        naive_se = float(coef.get("naive_se", se_val))
        naive_p = float(coef.get("naive_p_value", p_val))
        t_df_raw = coef.get("t_df_p_value")
        if t_df_raw is not None and math.isfinite(float(t_df_raw)):
            t_df_p = float(t_df_raw)
        elif n_clusters >= 2 and math.isfinite(z_stat):
            t_df_p = float(2.0 * stats.t.sf(abs(z_stat), df=max(1, n_clusters - 1)))
        else:
            t_df_p = p_val

        hr = float(coef.get("hazard_ratio", 1.0))
        ci_lo = float(coef.get("hr_ci95_low", 1.0))
        ci_hi = float(coef.get("hr_ci95_high", 1.0))

        if not (
            math.isfinite(se_val)
            and se_val > 0.0
            and math.isfinite(naive_se)
            and naive_se > 0.0
            and math.isfinite(hr)
            and math.isfinite(ci_lo)
            and math.isfinite(ci_hi)
            and ci_lo <= hr <= ci_hi
            and math.isfinite(p_val)
            and math.isfinite(naive_p)
            and math.isfinite(t_df_p)
        ):
            all_valid = False

        enriched = dict(coef)
        enriched["naive_se"] = round(naive_se, 5)
        enriched["naive_p_value"] = float(naive_p)
        enriched["t_df_p_value"] = float(t_df_p)
        enriched["n_clusters"] = n_clusters
        enriched_coefs.append(enriched)

    if (not only_append_if_valid) or all_valid:
        for ec in enriched_coefs:
            cox_log_rows.append(
                {
                    "model_name": model_name,
                    "cohort_scope": cohort_scope,
                    "stratified_by": "repo_full_name" if strata_by_repo else "None (pool w/ shield covariates)",
                    "excluded_repos": excl_str,
                    "n_obs": n_obs,
                    "n_events": n_events,
                    "event_rate_pct": ev_rate,
                    "n_strata": res.get("n_strata", 0),
                    "n_clusters": n_clusters,
                    "converged": bool(res.get("converged", False)),
                    "partial_ll": res.get("partial_ll", 0.0),
                    "lr_chi2": res.get("lr_chi2", 0.0),
                    "lr_p_value": res.get("lr_p_value", 1.0),
                    "feature": ec["feature"],
                    "coef": ec["coef"],
                    "se": ec["se"],
                    "naive_se": ec["naive_se"],
                    "z_stat": ec["z_stat"],
                    "p_value": ec["p_value"],
                    "naive_p_value": ec["naive_p_value"],
                    "t_df_p_value": ec["t_df_p_value"],
                    "bh_fdr_q": "",
                    "hazard_ratio": ec["hazard_ratio"],
                    "hr_ci95_low": ec["hr_ci95_low"],
                    "hr_ci95_high": ec["hr_ci95_high"],
                }
            )

    return {
        "model_name": model_name,
        "cohort_scope": cohort_scope,
        "n_obs": n_obs,
        "n_events": n_events,
        "event_rate_pct": ev_rate,
        "n_clusters": n_clusters,
        "converged": bool(res.get("converged", False)),
        "valid_for_table": all_valid,
        "partial_ll": res.get("partial_ll", 0.0),
        "lr_chi2": res.get("lr_chi2", 0.0),
        "lr_p_value": res.get("lr_p_value", 1.0),
        "coefficients": {c["feature"]: c for c in enriched_coefs},
    }


def _summarize_tier_breakdown(
    rows: list[dict[str, Any]],
    *,
    excluded_repos: set[str],
    lang_filter: set[str] | None = None,
    use_pit: bool = False,
) -> list[dict[str, Any]]:
    """Compute Tier 1 / Tier 2 / Tier 3 descriptive + NQ-07 file survival stats."""
    tier_key = "pit_guardrail_tier_i" if use_pit else "guardrail_tier_i"
    sub = [
        r
        for r in rows
        if r["is_managed_oo"] == 1
        and r["repo_lower"] not in excluded_repos
        and (lang_filter is None or r["repo_language"] in lang_filter)
    ]
    out: list[dict[str, Any]] = []
    for tier in (1, 2, 3):
        t_rows = [r for r in sub if r[tier_key] == tier]
        repos = sorted({r["repo_full_name"] for r in t_rows})
        ag = [r for r in t_rows if r["is_coding_agent"] == 1]
        hu = [r for r in t_rows if r["is_coding_agent"] == 0]
        ag_cold = [r for r in ag if r["is_cold"] == 1]
        hu_cold = [r for r in hu if r["is_cold"] == 1]
        ag_hs_mean = round(sum(r["pre_pr_30d_hotspot_fixes_i"] for r in ag) / len(ag), 2) if ag else 0.0
        hu_hs_mean = round(sum(r["pre_pr_30d_hotspot_fixes_i"] for r in hu) / len(hu), 2) if hu else 0.0

        ag_surv = _mean_opt([r.get("file_survival_30d_pct_f") for r in ag])
        hu_surv = _mean_opt([r.get("file_survival_30d_pct_f") for r in hu])
        ag_surv_all = _mean_opt([r.get("file_survival_30d_all_commits_pct_f") for r in ag])
        hu_surv_all = _mean_opt([r.get("file_survival_30d_all_commits_pct_f") for r in hu])
        ag_cold_surv = _mean_opt([r.get("file_survival_30d_pct_f") for r in ag_cold])
        hu_cold_surv = _mean_opt([r.get("file_survival_30d_pct_f") for r in hu_cold])

        out.append(
            {
                "guardrail_tier": tier,
                "n_repos": len(repos),
                "repos": repos[:12],
                "agent_n": len(ag),
                "agent_k": sum(r["szz_30"] for r in ag),
                "agent_szz_30d_pct": round(100.0 * sum(r["szz_30"] for r in ag) / len(ag), 2) if ag else 0.0,
                "agent_mean_hotspot_30d": ag_hs_mean,
                "agent_file_survival_30d_mean_pct": ag_surv,
                "agent_turnover_30d_mean_pct": round(max(0.0, 100.0 - ag_surv), 2) if ag_surv is not None else None,
                "agent_all_commits_survival_30d_mean_pct": ag_surv_all,
                "agent_cold_n": len(ag_cold),
                "agent_cold_k": sum(r["szz_30"] for r in ag_cold),
                "agent_cold_szz_30d_pct": round(100.0 * sum(r["szz_30"] for r in ag_cold) / len(ag_cold), 2)
                if ag_cold
                else 0.0,
                "agent_cold_file_survival_30d_mean_pct": ag_cold_surv,
                "human_n": len(hu),
                "human_k": sum(r["szz_30"] for r in hu),
                "human_szz_30d_pct": round(100.0 * sum(r["szz_30"] for r in hu) / len(hu), 2) if hu else 0.0,
                "human_mean_hotspot_30d": hu_hs_mean,
                "human_file_survival_30d_mean_pct": hu_surv,
                "human_turnover_30d_mean_pct": round(max(0.0, 100.0 - hu_surv), 2) if hu_surv is not None else None,
                "human_all_commits_survival_30d_mean_pct": hu_surv_all,
                "human_cold_n": len(hu_cold),
                "human_cold_k": sum(r["szz_30"] for r in hu_cold),
                "human_cold_szz_30d_pct": round(100.0 * sum(r["szz_30"] for r in hu_cold) / len(hu_cold), 2)
                if hu_cold
                else 0.0,
                "human_cold_file_survival_30d_mean_pct": hu_cold_surv,
            }
        )
    return out


def _summarize_nq07_file_survival(
    clean_rows: list[dict[str, Any]],
    *,
    excluded_repos: set[str] | None = None,
) -> dict[str, Any]:
    """Summarize NQ-07 30-day file survival and language turnover across languages & shield tiers."""
    excl_default = excluded_repos if excluded_repos is not None else {"hmislk/hmis"}

    def _arm_stats(sub: list[dict[str, Any]]) -> dict[str, Any]:
        s30 = [r.get("file_survival_30d_pct_f") for r in sub]
        s30_all = [r.get("file_survival_30d_all_commits_pct_f") for r in sub]
        cold_s30 = [r.get("file_survival_30d_pct_f") for r in sub if r["is_cold"] == 1]
        m_s30 = _mean_opt(s30)
        m_s30_all = _mean_opt(s30_all)
        m_cold = _mean_opt(cold_s30)
        return {
            "n": len(sub),
            "n_with_survival": sum(1 for v in s30 if v is not None),
            "mean_file_survival_30d_pct": m_s30,
            "median_file_survival_30d_pct": _median_opt(s30),
            "mean_turnover_30d_pct": round(max(0.0, 100.0 - m_s30), 2) if m_s30 is not None else None,
            "mean_file_survival_30d_all_commits_pct": m_s30_all,
            "cold_n": len(cold_s30),
            "cold_mean_file_survival_30d_pct": m_cold,
        }

    lang_slices: list[tuple[str, set[str], set[str]]] = [
        ("Java", {"Java"}, set()),
        ("Java_Excl_hmislk_hmis", {"Java"}, excl_default),
        ("C#", {"C#"}, set()),
        ("Go", {"Go"}, set()),
        ("Rust", {"Rust"}, set()),
        ("Managed_OO", {"Java", "C#"}, set()),
        ("Managed_OO_Excl_hmislk_hmis", {"Java", "C#"}, excl_default),
        ("Compiled_Systems", {"Go", "Rust"}, set()),
        ("Pooled_Excl_hmislk_hmis", {"Java", "C#", "Go", "Rust"}, excl_default),
    ]

    by_language: dict[str, Any] = {}
    for label, langs, excl in lang_slices:
        sub = [
            r
            for r in clean_rows
            if r["repo_language"] in langs
            and r["repo_lower"] not in excl
            and r["author_origin"] in {"Coding_Agent", "Human_Engineer"}
        ]
        ag = [r for r in sub if r["is_coding_agent"] == 1]
        hu = [r for r in sub if r["is_coding_agent"] == 0]

        by_repo: dict[str, dict[str, list[float]]] = defaultdict(
            lambda: {"Coding_Agent": [], "Human_Engineer": []}
        )
        for r in sub:
            sv = r.get("file_survival_30d_pct_f")
            if sv is not None:
                by_repo[r["repo_lower"]][r["author_origin"]].append(sv)

        paired_repo_ag: list[float] = []
        paired_repo_hu: list[float] = []
        paired_ag_vals: list[float] = []
        paired_hu_vals: list[float] = []
        for _rk, arms in sorted(by_repo.items()):
            if arms["Coding_Agent"] and arms["Human_Engineer"]:
                paired_repo_ag.append(sum(arms["Coding_Agent"]) / len(arms["Coding_Agent"]))
                paired_repo_hu.append(sum(arms["Human_Engineer"]) / len(arms["Human_Engineer"]))
                paired_ag_vals.extend(arms["Coding_Agent"])
                paired_hu_vals.extend(arms["Human_Engineer"])

        paired_p: float | None = None
        if len(paired_repo_ag) >= 2:
            diffs = [a - h for a, h in zip(paired_repo_ag, paired_repo_hu)]
            if len({round(d, 8) for d in diffs}) > 1:
                _, p_val = stats.ttest_rel(paired_repo_ag, paired_repo_hu)
                if math.isfinite(float(p_val)):
                    paired_p = round(float(p_val), 8)

        ag_paired_mean = round(sum(paired_ag_vals) / len(paired_ag_vals), 2) if paired_ag_vals else None
        hu_paired_mean = round(sum(paired_hu_vals) / len(paired_hu_vals), 2) if paired_hu_vals else None
        repo_diff_pp = (
            round(sum(a - h for a, h in zip(paired_repo_ag, paired_repo_hu)) / len(paired_repo_ag), 2)
            if paired_repo_ag
            else None
        )

        by_language[label] = {
            "coding_agent": _arm_stats(ag),
            "human_engineer": _arm_stats(hu),
            "combined": _arm_stats(sub),
            "paired_within_repo": {
                "paired_repos": len(paired_repo_ag),
                "paired_agent_n": len(paired_ag_vals),
                "paired_human_n": len(paired_hu_vals),
                "paired_agent_mean_survival_30d_pct": ag_paired_mean,
                "paired_human_mean_survival_30d_pct": hu_paired_mean,
                "paired_pr_weighted_diff_pp": round(ag_paired_mean - hu_paired_mean, 2)
                if (ag_paired_mean is not None and hu_paired_mean is not None)
                else None,
                "repo_equal_weighted_diff_pp": repo_diff_pp,
                "repo_paired_t_p_value": paired_p,
            },
        }

    tier_scopes: list[tuple[str, set[str], set[str]]] = [
        ("Managed_OO_Excl_hmislk_hmis", {"Java", "C#"}, excl_default),
        ("Managed_OO_All", {"Java", "C#"}, set()),
        ("Java_Excl_hmislk_hmis", {"Java"}, excl_default),
        ("CSharp_All", {"C#"}, set()),
    ]
    by_guardrail_tier: dict[str, Any] = {}
    for scope_name, langs, excl in tier_scopes:
        tier_dict: dict[str, Any] = {}
        for tier in (1, 2, 3):
            t_sub = [
                r
                for r in clean_rows
                if r["repo_language"] in langs
                and r["repo_lower"] not in excl
                and r["guardrail_tier_i"] == tier
            ]
            tier_dict[f"Tier_{tier}"] = {
                "n_repos": len({r["repo_full_name"] for r in t_sub}),
                "coding_agent": _arm_stats([r for r in t_sub if r["is_coding_agent"] == 1]),
                "human_engineer": _arm_stats([r for r in t_sub if r["is_coding_agent"] == 0]),
                "combined": _arm_stats(t_sub),
            }
        by_guardrail_tier[scope_name] = tier_dict

    return {
        "metric": "file_survival_30d_pct (NQ-07, complement = turnover_30d_pct)",
        "cohort": "Clean_Cohort",
        "by_language": by_language,
        "by_guardrail_tier": by_guardrail_tier,
    }


def _compute_rq2_sensitivity(
    mech_path: Path,
    excluded_repos: set[str],
    sens_rows: list[dict[str, Any]],
    *,
    clean_keys: set[tuple[str, str]] | None = None,
    u30_all_keys: set[tuple[str, str]] | None = None,
) -> dict[str, Any]:
    """Test whether Framework_DI_ORM_Config divergence holds in Clean Cohort excl. hmislk/hmis."""
    with mech_path.open("r", encoding="utf-8", newline="") as f:
        all_mrows = list(csv.DictReader(f))

    if clean_keys is not None:
        mrows = [
            r
            for r in all_mrows
            if (r.get("repo_full_name", "").strip().lower(), str(r.get("pr_number", "")).strip()) in clean_keys
        ]
    else:
        mrows = all_mrows

    if u30_all_keys is not None:
        unfiltered_mrows = [
            r
            for r in all_mrows
            if (r.get("repo_full_name", "").strip().lower(), str(r.get("pr_number", "")).strip()) in u30_all_keys
        ]
    else:
        unfiltered_mrows = all_mrows

    managed_all = [r for r in mrows if r.get("repo_language") in {"Java", "C#"}]
    managed_ex = [
        r
        for r in managed_all
        if r.get("repo_full_name", "").strip().lower() not in excluded_repos
    ]
    comp = [r for r in mrows if r.get("repo_language") in {"Rust", "Go"}]
    java_ex = [r for r in managed_ex if r.get("repo_language") == "Java"]
    java_ex_ag = [r for r in java_ex if r.get("author_origin") == "Coding_Agent"]
    java_ex_hu = [r for r in java_ex if r.get("author_origin") == "Human_Engineer"]

    managed_ex_unfiltered = [
        r
        for r in unfiltered_mrows
        if r.get("repo_language") in {"Java", "C#"}
        and r.get("repo_full_name", "").strip().lower() not in excluded_repos
    ]

    def _cnt(items: list[dict[str, str]], mech: str) -> tuple[int, int]:
        return sum(1 for r in items if r.get("mechanism_primary") == mech), len(items)

    results: dict[str, Any] = {
        "cohort": "Clean_Cohort" if clean_keys is not None else "Unfiltered",
        "n_total_mech_rows_raw": len(all_mrows),
        "n_total_mech_rows_clean": len(mrows),
        "n_managed_oo_all": len(managed_all),
        "n_managed_oo_excl_hmis": len(managed_ex),
        "n_managed_oo_excl_hmis_unfiltered": len(managed_ex_unfiltered),
        "n_compiled_systems": len(comp),
        "n_java_excl_hmis_agent": len(java_ex_ag),
        "n_java_excl_hmis_human": len(java_ex_hu),
        "mechanisms": {},
    }
    for mech in (
        "Framework_DI_ORM_Config",
        "Concurrency_Async_Lifetime",
        "Nullability_Option_Boundary",
        "Boundary_Import_Type_Contract",
        "Pure_Domain_Logic",
    ):
        mk, mn = _cnt(managed_ex, mech)
        ck, cn = _cnt(comp, mech)
        jak, jan = _cnt(java_ex_ag, mech)
        jhk, jhn = _cnt(java_ex_hu, mech)
        umk, umn = _cnt(managed_ex_unfiltered, mech)
        results["mechanisms"][mech] = {
            "managed_oo_excl_hmis": {"k": mk, "n": mn, "pct": round(100.0 * mk / mn, 2) if mn else 0.0},
            "managed_oo_excl_hmis_unfiltered": {"k": umk, "n": umn, "pct": round(100.0 * umk / umn, 2) if umn else 0.0},
            "compiled_systems": {"k": ck, "n": cn, "pct": round(100.0 * ck / cn, 2) if cn else 0.0},
            "java_excl_hmis_agent": {"k": jak, "n": jan, "pct": round(100.0 * jak / jan, 2) if jan else 0.0},
            "java_excl_hmis_human": {"k": jhk, "n": jhn, "pct": round(100.0 * jhk / jhn, 2) if jhn else 0.0},
        }
        sens_rows.append(
            _two_group_sensitivity_row(
                family="RQ2_Mechanism_Sensitivity",
                slice_id=f"RQ2_ExclHmis_Compiled_vs_ManagedOO_{mech}",
                description=f"Clean Mechanism `{mech}`: Compiled_Systems vs Managed_OO excl. hmislk/hmis",
                excluded_repos=excluded_repos,
                cohort_filter="Clean_SZZ_30d_Bugfix_Diffs",
                arm1_label="Compiled_Systems",
                arm1_k=ck,
                arm1_n=cn,
                arm2_label="Managed_OO_Excl_hmis",
                arm2_k=mk,
                arm2_n=mn,
            )
        )
    return results


def _run_shield_adoption_did(
    clean_rows: list[dict[str, Any]],
    timeline_info: dict[str, Any],
    sens_rows: list[dict[str, Any]],
    cox_log_rows: list[dict[str, Any]],
) -> dict[str, Any]:
    """
    Within-Repo Shield-Adoption Difference-in-Differences (DiD) / Pre-vs-Post Event Study.
    Identifies repos toggling `has_nullable_enable`, `has_strict_compiler_warnings`, or
    `has_arch_fitness_function` from `0 -> 1` inside the PR window with >=5 pre-adoption
    and >=5 post-adoption clean u30 PRs, and estimates both within-switcher paired models
    and two-way FE/Cox DiD models including non-switcher same-language controls + quarter FEs.
    """
    adoptions_by_repo: dict[str, dict[str, datetime.datetime]] = timeline_info.get(
        "adoptions_by_repo", {}
    )
    rows_with_dt = [
        r
        for r in clean_rows
        if r.get("merged_dt") is not None and r.get("repo_language") in TARGET_LANGUAGES
    ]
    by_repo_prs: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in rows_with_dt:
        by_repo_prs[r["repo_lower"]].append(r)
    for rlow in by_repo_prs:
        by_repo_prs[rlow].sort(key=lambda r: (r["merged_dt"], int(float(r["pr_number"]))))

    def _detect_switchers_for_flag(canon_flag: str, pit_key: str) -> dict[str, dict[str, Any]]:
        found: dict[str, dict[str, Any]] = {}
        for rlow, rprs in sorted(by_repo_prs.items()):
            adopt_dt = adoptions_by_repo.get(rlow, {}).get(canon_flag)
            if adopt_dt is not None:
                pre = [r for r in rprs if r["merged_dt"] < adopt_dt and r[pit_key] == 0]
                post = [r for r in rprs if r["merged_dt"] >= adopt_dt and r[pit_key] == 1]
            else:
                # Chronological 0 -> 1 fallback when ledger pit_* encodes transition directly
                saw_zero = False
                inferred_dt: datetime.datetime | None = None
                for r in rprs:
                    if r[pit_key] == 0:
                        saw_zero = True
                    elif r[pit_key] == 1 and saw_zero and inferred_dt is None:
                        inferred_dt = r["merged_dt"]
                if inferred_dt is None:
                    continue
                adopt_dt = inferred_dt
                pre = [r for r in rprs if r["merged_dt"] < adopt_dt and r[pit_key] == 0]
                post = [r for r in rprs if r["merged_dt"] >= adopt_dt and r[pit_key] == 1]

            if len(pre) >= 5 and len(post) >= 5:
                found[rlow] = {
                    "repo_full_name": rprs[0]["repo_full_name"],
                    "repo_language": rprs[0]["repo_language"],
                    "adoption_dt": adopt_dt,
                    "adoption_at": adopt_dt.isoformat(),
                    "pre_rows": pre,
                    "post_rows": post,
                }
        return found

    switchers_by_shield: dict[str, dict[str, dict[str, Any]]] = {}
    for canon_flag, short_label, pit_key in TRACKED_DID_SHIELDS:
        switchers_by_shield[short_label] = _detect_switchers_for_flag(canon_flag, pit_key)

    # Combined union: earliest qualifying 0 -> 1 toggle across any of the 3 tracked shields
    any_switchers: dict[str, dict[str, Any]] = {}
    for rlow, rprs in sorted(by_repo_prs.items()):
        qualifying_dts: list[tuple[datetime.datetime, str]] = []
        for canon_flag, short_label, _pit_key in TRACKED_DID_SHIELDS:
            sw = switchers_by_shield[short_label].get(rlow)
            if sw is not None:
                qualifying_dts.append((sw["adoption_dt"], short_label))
        if not qualifying_dts:
            continue
        qualifying_dts.sort(key=lambda pair: pair[0])
        earliest_dt, earliest_shield = qualifying_dts[0]
        pre = [r for r in rprs if r["merged_dt"] < earliest_dt]
        post = [r for r in rprs if r["merged_dt"] >= earliest_dt]
        if len(pre) >= 5 and len(post) >= 5:
            any_switchers[rlow] = {
                "repo_full_name": rprs[0]["repo_full_name"],
                "repo_language": rprs[0]["repo_language"],
                "adoption_dt": earliest_dt,
                "adoption_at": earliest_dt.isoformat(),
                "trigger_shields": sorted({s for _dt, s in qualifying_dts}),
                "earliest_shield": earliest_shield,
                "pre_rows": pre,
                "post_rows": post,
            }

    all_did_groups: list[tuple[str, str, dict[str, dict[str, Any]]]] = [
        ("AnyTrackedShield", "any_tracked_shield", any_switchers),
    ] + [
        (short_label, canon_flag, switchers_by_shield[short_label])
        for canon_flag, short_label, _pit_key in TRACKED_DID_SHIELDS
    ]

    did_results: dict[str, Any] = {}
    for short_label, canon_flag, sw_map in all_did_groups:
        if not sw_map:
            did_results[short_label] = {
                "shield_flag": canon_flag,
                "n_switcher_repos": 0,
                "switcher_repos": [],
                "status": "no_qualifying_switchers_ge5_pre_post",
            }
            continue

        repo_summaries: list[dict[str, Any]] = []
        strata: list[tuple[int, int, int, int]] = []
        pre_all: list[dict[str, Any]] = []
        post_all: list[dict[str, Any]] = []
        sw_langs: set[str] = set()

        for rlow, info in sorted(sw_map.items()):
            pre = info["pre_rows"]
            post = info["post_rows"]
            sw_langs.add(info["repo_language"])
            pre_k = sum(r["szz_30"] for r in pre)
            post_k = sum(r["szz_30"] for r in post)
            pre_pct = round(100.0 * pre_k / len(pre), 2)
            post_pct = round(100.0 * post_k / len(post), 2)
            strata.append((post_k, len(post) - post_k, pre_k, len(pre) - pre_k))

            for r in pre:
                rc = dict(r)
                rc["post_adoption"] = 0
                pre_all.append(rc)
            for r in post:
                rc = dict(r)
                rc["post_adoption"] = 1
                post_all.append(rc)

            repo_summaries.append(
                {
                    "repo_full_name": info["repo_full_name"],
                    "repo_language": info["repo_language"],
                    "adoption_at": info["adoption_at"],
                    "pre_n": len(pre),
                    "pre_k": pre_k,
                    "pre_szz_30d_pct": pre_pct,
                    "post_n": len(post),
                    "post_k": post_k,
                    "post_szz_30d_pct": post_pct,
                    "diff_pp": round(post_pct - pre_pct, 2),
                }
            )

        pre_n = len(pre_all)
        pre_k = sum(r["szz_30"] for r in pre_all)
        post_n = len(post_all)
        post_k = sum(r["szz_30"] for r in post_all)
        pre_pct = round(100.0 * pre_k / pre_n, 2) if pre_n else 0.0
        post_pct = round(100.0 * post_k / post_n, 2) if post_n else 0.0
        pre_lo, pre_hi = wilson_ci(pre_k, pre_n)
        post_lo, post_hi = wilson_ci(post_k, post_n)
        zp, fp, pwr = _two_arm_stats(pre_k, pre_n, post_k, post_n)
        mh = mantel_haenszel_2x2(strata)

        pre_surv = _mean_opt([r.get("file_survival_30d_pct_f") for r in pre_all])
        post_surv = _mean_opt([r.get("file_survival_30d_pct_f") for r in post_all])
        surv_diff = round(post_surv - pre_surv, 2) if (pre_surv is not None and post_surv is not None) else None
        pre_turn = round(max(0.0, 100.0 - pre_surv), 2) if pre_surv is not None else None
        post_turn = round(max(0.0, 100.0 - post_surv), 2) if post_surv is not None else None

        combined_sw = pre_all + post_all
        base_covs = ["post_adoption", "is_coding_agent", "has_test_files", "log_churn", "log_files", "log_hotspot_30d"]
        ws_covs = _filter_non_constant_features(combined_sw, base_covs)

        fe_or: float | None = None
        fe_p: float | None = None
        ws_cox: dict[str, Any] = {}
        ws_cox_post: dict[str, Any] = {}
        if len(sw_map) >= 2 and len(combined_sw) >= 15 and "post_adoption" in ws_covs:
            X_ws = np.asarray([[float(r[c]) for c in ws_covs] for r in combined_sw], dtype=np.float64)
            y_ws = np.asarray([r["szz_30"] for r in combined_sw], dtype=np.float64)
            rids_ws = [r["repo_full_name"] for r in combined_sw]
            fe = _call_fit_fe_logit(X_ws, y_ws, ws_covs, rids_ws, cluster_ids=rids_ws)
            if fe.get("converged"):
                for coef in fe.get("coefficients", []):
                    if coef["feature"] == "post_adoption":
                        fe_or = coef["odds_ratio"]
                        fe_p = coef["p_value"]
                        break

            ws_cox = _fit_and_collect_cox_rows(
                model_name=f"DiD_CoxPH_WithinSwitcher_{short_label}",
                cohort_scope=f"Clean_Switchers_{short_label}",
                rows=combined_sw,
                features=ws_covs,
                strata_by_repo=True,
                excluded_repos=set(),
                cox_log_rows=cox_log_rows,
                only_append_if_valid=True,
            )
            ws_cox_post = ws_cox.get("coefficients", {}).get("post_adoption", {})

        sens_rows.append(
            {
                "family": "RQ3_Shield_Adoption_DiD",
                "slice_id": f"DiD_WithinSwitcher_{short_label}",
                "description": f"Within-switcher pre-vs-post `{canon_flag}` adoption (N_repos={len(sw_map)})",
                "excluded_repos": "None",
                "cohort_filter": "Clean_Switcher_Repos_ge5_PrePost",
                "matched_strata": len(sw_map),
                "arm1_label": "Pre_Adoption",
                "arm1_k": pre_k,
                "arm1_n": pre_n,
                "arm1_pct": pre_pct,
                "arm1_ci95_low": round(100.0 * pre_lo, 2),
                "arm1_ci95_high": round(100.0 * pre_hi, 2),
                "arm2_label": "Post_Adoption",
                "arm2_k": post_k,
                "arm2_n": post_n,
                "arm2_pct": post_pct,
                "arm2_ci95_low": round(100.0 * post_lo, 2),
                "arm2_ci95_high": round(100.0 * post_hi, 2),
                "diff_pp": round(post_pct - pre_pct, 2),
                "or_mh": _fmt_opt(mh.get("or_mh"), 4),
                "or_mh_ci95_low": _fmt_opt(mh.get("ci95_low"), 4),
                "or_mh_ci95_high": _fmt_opt(mh.get("ci95_high"), 4),
                "mh_p_value": round(float(mh.get("p_value", 1.0)), 8),
                "fe_logit_or": _fmt_opt(fe_or, 4),
                "fe_logit_p": _fmt_opt(fe_p, 8),
                "strat_cox_hr": _fmt_opt(ws_cox_post.get("hazard_ratio"), 4),
                "strat_cox_ci95_low": _fmt_opt(ws_cox_post.get("hr_ci95_low"), 4),
                "strat_cox_ci95_high": _fmt_opt(ws_cox_post.get("hr_ci95_high"), 4),
                "strat_cox_p": _fmt_opt(ws_cox_post.get("p_value"), 8),
                "z_p_value": round(float(zp), 8),
                "fisher_p_value": round(float(fp), 8),
                "achieved_power_pct": pwr,
                "bh_fdr_q": "",
                "arm1_file_survival_30d_pct": _fmt_opt(pre_surv, 2),
                "arm2_file_survival_30d_pct": _fmt_opt(post_surv, 2),
                "file_survival_diff_pp": _fmt_opt(surv_diff, 2),
                "arm1_turnover_30d_pct": _fmt_opt(pre_turn, 2),
                "arm2_turnover_30d_pct": _fmt_opt(post_turn, 2),
            }
        )

        # Coding_Agent subgroup pre-vs-post inside switchers
        ag_pre = [r for r in pre_all if r["is_coding_agent"] == 1]
        ag_post = [r for r in post_all if r["is_coding_agent"] == 1]
        ag_pre_k = sum(r["szz_30"] for r in ag_pre)
        ag_post_k = sum(r["szz_30"] for r in ag_post)
        agent_subgroup = {
            "pre_n": len(ag_pre),
            "pre_k": ag_pre_k,
            "pre_szz_30d_pct": round(100.0 * ag_pre_k / len(ag_pre), 2) if ag_pre else None,
            "post_n": len(ag_post),
            "post_k": ag_post_k,
            "post_szz_30d_pct": round(100.0 * ag_post_k / len(ag_post), 2) if ag_post else None,
            "fisher_p_value": round(float(fisher_exact_2x2(ag_pre_k, len(ag_pre), ag_post_k, len(ag_post))), 8)
            if (ag_pre and ag_post)
            else None,
        }

        # Two-Way DiD with non-switcher same-language controls + quarter fixed effects
        ctrl_rows: list[dict[str, Any]] = []
        for rlow, rprs in by_repo_prs.items():
            if rlow in sw_map or len(rprs) < 5:
                continue
            if rprs[0]["repo_language"] not in sw_langs:
                continue
            for r in rprs:
                rc = dict(r)
                rc["post_adoption"] = 0
                ctrl_rows.append(rc)

        twoway_summary: dict[str, Any] = {
            "n_control_repos": len({r["repo_lower"] for r in ctrl_rows}),
            "n_control_prs": len(ctrl_rows),
        }
        if len(sw_map) < 2:
            twoway_summary["status"] = "single_treated_cluster_underpowered"
        if ctrl_rows and len(sw_map) >= 2:
            tw_pool = combined_sw + ctrl_rows
            q_counts: Counter[str] = Counter()
            q_events: Counter[str] = Counter()
            for r in tw_pool:
                qv = str(r.get("merged_quarter_derived") or "").strip()
                if qv:
                    q_counts[qv] += 1
                    q_events[qv] += int(r["szz_30"])
            q_dummies: list[str] = []
            if len(q_counts) >= 2:
                ref_q = max(sorted(q_counts.keys()), key=lambda k: (q_counts[k], k))
                for qv in sorted(q_counts.keys()):
                    if qv == ref_q:
                        continue
                    cnt = q_counts[qv]
                    ev = q_events[qv]
                    if cnt >= 10 and ev >= 2 and (cnt - ev) >= 2:
                        dcol = f"did_quarter__{qv}"
                        for r in tw_pool:
                            r[dcol] = 1.0 if r.get("merged_quarter_derived") == qv else 0.0
                        q_dummies.append(dcol)

            tw_covs = _filter_non_constant_features(tw_pool, base_covs + q_dummies)
            if "post_adoption" in tw_covs:
                tw_fe_or: float | None = None
                tw_fe_p: float | None = None
                X_tw = np.asarray([[float(r[c]) for c in tw_covs] for r in tw_pool], dtype=np.float64)
                y_tw = np.asarray([r["szz_30"] for r in tw_pool], dtype=np.float64)
                rids_tw = [r["repo_full_name"] for r in tw_pool]
                tw_fe = _call_fit_fe_logit(X_tw, y_tw, tw_covs, rids_tw, cluster_ids=rids_tw)
                if tw_fe.get("converged"):
                    for coef in tw_fe.get("coefficients", []):
                        if coef["feature"] == "post_adoption":
                            tw_fe_or = coef["odds_ratio"]
                            tw_fe_p = coef["p_value"]
                            break

                tw_cox = _fit_and_collect_cox_rows(
                    model_name=f"DiD_CoxPH_TwoWay_{short_label}",
                    cohort_scope=f"Clean_Switchers_Plus_Controls_{short_label}",
                    rows=tw_pool,
                    features=tw_covs,
                    strata_by_repo=True,
                    excluded_repos=set(),
                    cox_log_rows=cox_log_rows,
                    only_append_if_valid=True,
                )
                tw_cox_post = tw_cox.get("coefficients", {}).get("post_adoption", {})
                twoway_summary.update(
                    {
                        "quarter_dummies_included": q_dummies,
                        "fe_logit_or": tw_fe_or,
                        "fe_logit_p": tw_fe_p,
                        "strat_cox": tw_cox_post,
                        "cox_converged": tw_cox.get("converged", False),
                    }
                )
                if tw_cox.get("valid_for_table") and tw_cox_post:
                    sens_rows.append(
                        {
                            "family": "RQ3_Shield_Adoption_DiD",
                            "slice_id": f"DiD_TwoWay_{short_label}",
                            "description": (
                                f"Two-Way DiD (repo strata + quarter FE) for `{canon_flag}` "
                                f"({len(sw_map)} switchers + {twoway_summary['n_control_repos']} controls)"
                            ),
                            "excluded_repos": "None",
                            "cohort_filter": "Clean_TwoWay_DiD_Switchers_Plus_Controls",
                            "matched_strata": len(sw_map),
                            "arm1_label": "Switcher_Pre_Adoption",
                            "arm1_k": pre_k,
                            "arm1_n": pre_n,
                            "arm1_pct": pre_pct,
                            "arm1_ci95_low": round(100.0 * pre_lo, 2),
                            "arm1_ci95_high": round(100.0 * pre_hi, 2),
                            "arm2_label": "Switcher_Post_Adoption",
                            "arm2_k": post_k,
                            "arm2_n": post_n,
                            "arm2_pct": post_pct,
                            "arm2_ci95_low": round(100.0 * post_lo, 2),
                            "arm2_ci95_high": round(100.0 * post_hi, 2),
                            "diff_pp": round(post_pct - pre_pct, 2),
                            "or_mh": _fmt_opt(mh.get("or_mh"), 4),
                            "or_mh_ci95_low": _fmt_opt(mh.get("ci95_low"), 4),
                            "or_mh_ci95_high": _fmt_opt(mh.get("ci95_high"), 4),
                            "mh_p_value": round(float(mh.get("p_value", 1.0)), 8),
                            "fe_logit_or": _fmt_opt(tw_fe_or, 4),
                            "fe_logit_p": _fmt_opt(tw_fe_p, 8),
                            "strat_cox_hr": _fmt_opt(tw_cox_post.get("hazard_ratio"), 4),
                            "strat_cox_ci95_low": _fmt_opt(tw_cox_post.get("hr_ci95_low"), 4),
                            "strat_cox_ci95_high": _fmt_opt(tw_cox_post.get("hr_ci95_high"), 4),
                            "strat_cox_p": _fmt_opt(tw_cox_post.get("p_value"), 8),
                            "z_p_value": round(float(zp), 8),
                            "fisher_p_value": round(float(fp), 8),
                            "achieved_power_pct": pwr,
                            "bh_fdr_q": "",
                            "arm1_file_survival_30d_pct": _fmt_opt(pre_surv, 2),
                            "arm2_file_survival_30d_pct": _fmt_opt(post_surv, 2),
                            "file_survival_diff_pp": _fmt_opt(surv_diff, 2),
                            "arm1_turnover_30d_pct": _fmt_opt(pre_turn, 2),
                            "arm2_turnover_30d_pct": _fmt_opt(post_turn, 2),
                        }
                    )

        did_results[short_label] = {
            "shield_flag": canon_flag,
            "n_switcher_repos": len(sw_map),
            "switcher_repos": repo_summaries,
            "pre_n": pre_n,
            "pre_k": pre_k,
            "pre_szz_30d_pct": pre_pct,
            "post_n": post_n,
            "post_k": post_k,
            "post_szz_30d_pct": post_pct,
            "diff_pp": round(post_pct - pre_pct, 2),
            "mantel_haenszel": mh,
            "within_switcher_fe_logit": {"odds_ratio": fe_or, "p_value": fe_p},
            "within_switcher_strat_cox": ws_cox_post,
            "coding_agent_subgroup": agent_subgroup,
            "twoway_did": twoway_summary,
        }

    return {
        "timeline_path": timeline_info.get("path"),
        "timeline_exists": bool(timeline_info.get("exists", False)),
        "timeline_sha256": timeline_info.get("sha256"),
        "timeline_rows": int(timeline_info.get("n_rows", 0)),
        "min_pre_post_prs_per_repo": 5,
        "results_by_shield": did_results,
    }


def _select_round_robin_candidates(
    cands: list[dict[str, str]],
    sample_cap: int = 30,
    max_per_repo: int = 4,
) -> list[dict[str, str]]:
    """
    Deterministically sample up to `sample_cap` PRs via SHA-256 round-robin across
    repositories with a per-repo cap so dominant repos (`StarRocks`, `datahub`) cannot
    crowd out smaller Java repositories.
    """
    if sample_cap <= 0 or not cands:
        return []
    by_repo: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in cands:
        rkey = (row.get("repo_lower") or row.get("repo_full_name") or "").strip().lower()
        by_repo[rkey].append(row)

    for rkey in by_repo:
        by_repo[rkey].sort(
            key=lambda r: hashlib.sha256(
                f"other_java_sens|{r['repo_full_name']}|{r['pr_number']}".encode("utf-8")
            ).hexdigest()
        )

    ordered_repos = sorted(
        by_repo.keys(),
        key=lambda rk: (
            hashlib.sha256(f"other_java_repo|{rk}".encode("utf-8")).hexdigest(),
            rk,
        ),
    )

    chosen: list[dict[str, str]] = []
    used_idx: dict[str, int] = {rk: 0 for rk in ordered_repos}

    # Phase 1: capped round-robin across all repos
    for _round in range(max(1, max_per_repo)):
        progressed = False
        for rk in ordered_repos:
            idx = used_idx[rk]
            if idx < len(by_repo[rk]) and idx < max_per_repo:
                chosen.append(by_repo[rk][idx])
                used_idx[rk] = idx + 1
                progressed = True
                if len(chosen) >= sample_cap:
                    return chosen
        if not progressed:
            break

    # Phase 2: fill up to sample_cap if fewer repos exist than needed to reach sample_cap
    while len(chosen) < sample_cap:
        progressed = False
        for rk in ordered_repos:
            idx = used_idx[rk]
            if idx < len(by_repo[rk]):
                chosen.append(by_repo[rk][idx])
                used_idx[rk] = idx + 1
                progressed = True
                if len(chosen) >= sample_cap:
                    return chosen
        if not progressed:
            break

    return chosen


def _run_other_java_blame_sensitivity(
    raw_szz_rows: list[dict[str, str]],
    m03b_ledger_path: Path,
    resolved: PolyglotPathConfig,
    workers: int,
    sample_cap: int = 30,
    max_per_repo: int = 4,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Run identical m03b bounded `--first-parent --since` blame audit on clean non-`hmislk/hmis` Java Agent PRs."""
    cands: list[dict[str, str]] = []
    eligible_no_clone = 0
    bare_dir_cache: dict[str, Path | None] = {}
    for row in raw_szz_rows:
        if row.get("uncensored_30d") != "1" or row.get("szz_bugfix_30d") != "1":
            continue
        if row.get("reverted_30d") == "1":
            continue
        if _to_int(row.get("src_files_count"), 0) < 1:
            continue
        rlow = (row.get("repo_lower") or row.get("repo_full_name") or "").strip().lower()
        if rlow in EXCLUDED_DOC_TUTORIAL_REPOS or rlow == "hmislk/hmis":
            continue
        if _is_bot_human_baseline(row):
            continue
        if (row.get("repo_language") or "").strip() != "Java":
            continue
        if (row.get("author_origin") or "").strip() != "Coding_Agent":
            continue
        if not (row.get("first_szz_fix_sha") or "").strip() or not (row.get("merge_commit_sha") or "").strip():
            continue
        if _parse_iso_utc(row.get("merged_at") or "") is None:
            continue
        eligible_no_clone += 1
        rname = row["repo_full_name"]
        if rname not in bare_dir_cache:
            bare_dir_cache[rname] = resolve_tier2_bare_dir(rname, resolved)
        if bare_dir_cache[rname] is None:
            continue
        cands.append(row)

    chosen = _select_round_robin_candidates(cands, sample_cap=sample_cap, max_per_repo=max_per_repo)
    tasks: list[tuple[dict[str, str], Path]] = [
        (row, bare_dir_cache[row["repo_full_name"]])
        for row in chosen
        if bare_dir_cache[row["repo_full_name"]] is not None
    ]

    results: list[dict[str, Any]] = []
    cached_other_path = resolved.tables_dir / "polyglot_other_java_blame_sensitivity_ledger.csv"
    if not tasks and cached_other_path.exists():
        with cached_other_path.open("r", encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                results.append(dict(r))
        eligible_count = max(eligible_no_clone, len(results))
    else:
        with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
            futs = [pool.submit(_audit_single_pr, row, bdir) for row, bdir in tasks]
            for fut in as_completed(futs):
                results.append(fut.result())
        eligible_count = len(cands)

    results.sort(key=lambda r: (r["repo_full_name"].lower(), int(float(r["pr_number"]))))
    other_summary = _summarize_calibration_slice(results)

    # Compare with m03b baseline hmislk/hmis vs Java Human_Engineer
    hmis_ag: list[dict[str, Any]] = []
    java_hu: list[dict[str, Any]] = []
    with m03b_ledger_path.open("r", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if r.get("repo_language") != "Java":
                continue
            if r.get("author_origin") == "Human_Engineer":
                java_hu.append(r)
            elif r.get("repo_full_name", "").strip().lower() == "hmislk/hmis":
                hmis_ag.append(r)

    hmis_sum = _summarize_calibration_slice(hmis_ag)
    jhu_sum = _summarize_calibration_slice(java_hu)
    p_vs_hmis = float(
        two_prop_z_test(
            other_summary["proximity_5_hit_k"],
            other_summary["n_audited"],
            hmis_sum["proximity_5_hit_k"],
            hmis_sum["n_audited"],
        )["p_value"]
    )
    p_vs_hu = float(
        two_prop_z_test(
            other_summary["proximity_5_hit_k"],
            other_summary["n_audited"],
            jhu_sum["proximity_5_hit_k"],
            jhu_sum["n_audited"],
        )["p_value"]
    )

    repo_counts: dict[str, int] = defaultdict(int)
    for r in results:
        repo_counts[r["repo_full_name"]] += 1

    comparison = {
        "sampling_strategy": f"sha256_round_robin_capped_{max_per_repo}_per_repo",
        "max_per_repo_cap": max_per_repo,
        "other_java_coding_agent_eligible_n": eligible_count,
        "n_distinct_repos": len(repo_counts),
        "other_java_coding_agent": other_summary,
        "other_java_repo_distribution": dict(sorted(repo_counts.items())),
        "m03b_hmislk_hmis_coding_agent": hmis_sum,
        "m03b_java_human_engineer": jhu_sum,
        "prox5_diff_other_java_vs_hmis_pp": round(
            other_summary["proximity_5_hit_pct"] - hmis_sum["proximity_5_hit_pct"], 2
        ),
        "prox5_z_p_other_java_vs_hmis": round(float(p_vs_hmis), 6),
        "prox5_diff_other_java_vs_human_pp": round(
            other_summary["proximity_5_hit_pct"] - jhu_sum["proximity_5_hit_pct"], 2
        ),
        "prox5_z_p_other_java_vs_human": round(float(p_vs_hu), 6),
    }
    return results, comparison


def _extract_verified_case_studies(
    clean_u30_rows: list[dict[str, Any]],
    mech_path: Path,
    blame_paths: list[Path],
    tq_path: Path,
) -> list[dict[str, Any]]:
    """Extract real verifiable GitHub PR/SHA vignettes across Track-2 failure/shield mechanisms."""
    mech_by_key: dict[tuple[str, str], dict[str, str]] = {}
    with mech_path.open("r", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            mech_by_key[(r["repo_full_name"].strip().lower(), str(r["pr_number"]).strip())] = r

    blame_by_key: dict[tuple[str, str], dict[str, str]] = {}
    for bp in blame_paths:
        if bp.exists():
            with bp.open("r", encoding="utf-8", newline="") as f:
                for r in csv.DictReader(f):
                    blame_by_key[(r["repo_full_name"].strip().lower(), str(r["pr_number"]).strip())] = r

    tq_by_key: dict[tuple[str, str], dict[str, str]] = {}
    if tq_path.exists():
        with tq_path.open("r", encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                tq_by_key[(r["repo_full_name"].strip().lower(), str(r["pr_number"]).strip())] = r

    enriched: list[tuple[dict[str, Any], dict[str, str], dict[str, str], dict[str, str]]] = []
    for r in clean_u30_rows:
        key = (r["repo_lower"], str(r["pr_number"]).strip())
        enriched.append((r, mech_by_key.get(key, {}), blame_by_key.get(key, {}), tq_by_key.get(key, {})))

    specs: list[tuple[str, str, Any]] = [
        (
            "VIG-01",
            "Java_Agent_DI_ORM_Failure",
            lambda r, m, b, t: (
                r["repo_language"] == "Java"
                and r["is_coding_agent"] == 1
                and r["repo_lower"] != "hmislk/hmis"
                and r["szz_30"] == 1
                and m.get("mechanism_primary") == "Framework_DI_ORM_Config"
                and b.get("strict_line_hit") == "1"
            ),
        ),
        (
            "VIG-01B",
            "Java_Agent_DI_ORM_Failure_Any",
            lambda r, m, b, t: (
                r["repo_language"] == "Java"
                and r["is_coding_agent"] == 1
                and r["repo_lower"] != "hmislk/hmis"
                and r["szz_30"] == 1
                and m.get("mechanism_primary") == "Framework_DI_ORM_Config"
                and bool(m.get("fix_subject"))
            ),
        ),
        (
            "VIG-02",
            "Java_hmislk_CoChurn_Hotspot_FP",
            lambda r, m, b, t: (
                r["repo_lower"] == "hmislk/hmis"
                and r["is_coding_agent"] == 1
                and r["szz_30"] == 1
                and r["pre_pr_30d_hotspot_fixes_i"] >= 3
                and b.get("file_only_fp") == "1"
            ),
        ),
        (
            "VIG-02B",
            "Java_hmislk_CoChurn_FP_Any",
            lambda r, m, b, t: (
                r["repo_lower"] == "hmislk/hmis"
                and r["is_coding_agent"] == 1
                and r["szz_30"] == 1
                and b.get("file_only_fp") == "1"
            ),
        ),
        (
            "VIG-03",
            "CSharp_Nullable_Shielded_Agent_Clean",
            lambda r, m, b, t: (
                r["repo_language"] == "C#"
                and r["is_coding_agent"] == 1
                and r["guardrail_tier_i"] == 2
                and r["has_nullable_enable_i"] == 1
                and r["has_test_files"] == 1
                and r["is_cold"] == 1
                and r["szz_30"] == 0
            ),
        ),
        (
            "VIG-04",
            "CSharp_Unshielded_Agent_Nullability_Bugfix",
            lambda r, m, b, t: (
                r["repo_language"] == "C#"
                and r["is_coding_agent"] == 1
                and r["szz_30"] == 1
                and r["has_nullable_enable_i"] == 0
                and r["guardrail_tier_i"] == 1
                and m.get("mechanism_primary") == "Nullability_Option_Boundary"
            ),
        ),
        (
            "VIG-04B",
            "CSharp_NoNullable_Agent_Nullability_Bugfix",
            lambda r, m, b, t: (
                r["repo_language"] == "C#"
                and r["is_coding_agent"] == 1
                and r["szz_30"] == 1
                and r["has_nullable_enable_i"] == 0
                and m.get("mechanism_primary") == "Nullability_Option_Boundary"
            ),
        ),
        (
            "VIG-05",
            "Rust_Agent_Concurrency_Async_Bugfix",
            lambda r, m, b, t: (
                r["repo_language"] == "Rust"
                and r["is_coding_agent"] == 1
                and r["szz_30"] == 1
                and m.get("mechanism_primary") == "Concurrency_Async_Lifetime"
                and b.get("strict_line_hit") == "1"
            ),
        ),
        (
            "VIG-05B",
            "Rust_Agent_Concurrency_Async_Bugfix_Any",
            lambda r, m, b, t: (
                r["repo_language"] == "Rust"
                and r["is_coding_agent"] == 1
                and r["szz_30"] == 1
                and m.get("mechanism_primary") == "Concurrency_Async_Lifetime"
                and bool(m.get("fix_subject"))
            ),
        ),
        (
            "VIG-06",
            "Go_Agent_Nullability_Nil_Bugfix",
            lambda r, m, b, t: (
                r["repo_language"] == "Go"
                and r["is_coding_agent"] == 1
                and r["szz_30"] == 1
                and m.get("mechanism_primary") == "Nullability_Option_Boundary"
                and b.get("strict_line_hit") == "1"
            ),
        ),
        (
            "VIG-06B",
            "Go_Agent_Nullability_Nil_Bugfix_Any",
            lambda r, m, b, t: (
                r["repo_language"] == "Go"
                and r["is_coding_agent"] == 1
                and r["szz_30"] == 1
                and m.get("mechanism_primary") == "Nullability_Option_Boundary"
                and bool(m.get("fix_subject"))
            ),
        ),
        (
            "VIG-07",
            "AgenticPRs_Cold_Adapted_Clean",
            lambda r, m, b, t: (
                r["is_coding_agent"] == 1
                and r["is_cold"] == 1
                and r["szz_30"] == 0
                and t.get("adapted") == "true"
                and _to_int(t.get("assertion_count"), 0) >= 3
            ),
        ),
    ]

    fallback_pairs = {
        "VIG-01B": "VIG-01",
        "VIG-02B": "VIG-02",
        "VIG-04B": "VIG-04",
        "VIG-05B": "VIG-05",
        "VIG-06B": "VIG-06",
    }

    vignettes: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for vid, vrole, pred in specs:
        primary_id = fallback_pairs.get(vid)
        if primary_id is not None and primary_id in seen_ids:
            continue
        matches = [item for item in enriched if pred(*item)]
        if not matches:
            continue
        matches.sort(key=lambda item: (item[0]["repo_lower"], int(float(item[0]["pr_number"]))))
        r, m, b, t = matches[0]
        seen_ids.add(vid)
        d_fix = _to_float(r.get("days_to_first_szz_fix"))
        vignettes.append(
            {
                "vignette_id": vid,
                "vignette_role": vrole,
                "repo_full_name": r["repo_full_name"],
                "repo_language": r["repo_language"],
                "author_origin": r["author_origin"],
                "pr_number": _to_int(r["pr_number"]),
                "pr_url": r["pr_url"],
                "guardrail_tier": r["guardrail_tier_i"],
                "has_nullable_enable": r["has_nullable_enable_i"],
                "pre_pr_30d_hotspot_fixes": r["pre_pr_30d_hotspot_fixes_i"],
                "test_files_count": _to_int(r.get("test_files_count"), 0),
                "szz_bugfix_30d": r["szz_30"],
                "days_to_first_szz_fix": _fmt_opt(d_fix, 2),
                "merge_commit_sha": r.get("merge_commit_sha", ""),
                "first_szz_fix_sha": r.get("first_szz_fix_sha", ""),
                "fix_subject": (m.get("fix_subject") or "")[:160],
                "mechanism_primary": m.get("mechanism_primary", ""),
                "matched_tokens": (m.get("matched_tokens") or "")[:120],
                "blame_strict_hit": b.get("strict_line_hit", ""),
                "blame_prox5_hit": b.get("proximity_5_hit", ""),
                "tq_adapted": t.get("adapted", ""),
                "tq_assertion_count": t.get("assertion_count", ""),
            }
        )
    return vignettes


def _summarize_java_stratum_all_prs(sub_rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Summarize all-PR and cold-file SZZ rates and 30d survival for a Java stratum."""
    def _arm_block(arm_rows: list[dict[str, Any]]) -> dict[str, Any]:
        n = len(arm_rows)
        k = sum(r["szz_30"] for r in arm_rows)
        cold = [r for r in arm_rows if r["is_cold"] == 1]
        cold_n = len(cold)
        cold_k = sum(r["szz_30"] for r in cold)
        surv = _mean_opt([r.get("file_survival_30d_pct_f") for r in arm_rows])
        cold_surv = _mean_opt([r.get("file_survival_30d_pct_f") for r in cold])
        return {
            "n": n,
            "k": k,
            "szz_30d_pct": round(100.0 * k / n, 2) if n else 0.0,
            "cold_n": cold_n,
            "cold_k": cold_k,
            "cold_szz_30d_pct": round(100.0 * cold_k / cold_n, 2) if cold_n else 0.0,
            "cold_share_pct": round(100.0 * cold_n / n, 2) if n else 0.0,
            "file_survival_30d_mean_pct": surv,
            "turnover_30d_mean_pct": round(max(0.0, 100.0 - surv), 2) if surv is not None else None,
            "cold_file_survival_30d_mean_pct": cold_surv,
        }

    return {
        "coding_agent": _arm_block([r for r in sub_rows if r["is_coding_agent"] == 1]),
        "human_engineer": _arm_block([r for r in sub_rows if r["is_coding_agent"] == 0]),
    }


def _run_deepdive_stratum(
    u30_clean_rows: list[dict[str, Any]],
    *,
    family: str,
    slice_id: str,
    description: str,
    excluded_repos: set[str],
    row_predicate: Any,
    cox_model_name: str,
    sens_rows: list[dict[str, Any]],
    cox_log_rows: list[dict[str, Any]],
    cox_models: dict[str, Any],
    emit_cold_sens_row: bool = True,
    cohort_filter: str = "Clean_Java_Arch_Stratum",
) -> dict[str, Any]:
    """Evaluate a Java architectural or provenance stratum across MH, FE Logit, Stratified Cox, cold rates, and survival."""
    lang_filter = {"Java"}
    all_stratum_rows = [
        r
        for r in u30_clean_rows
        if r["repo_language"] in lang_filter
        and r["repo_lower"] not in excluded_repos
        and r["author_origin"] in {"Coding_Agent", "Human_Engineer"}
        and (row_predicate is None or row_predicate(r))
    ]
    paired_metrics = _paired_subset_metrics(
        u30_clean_rows,
        family=family,
        slice_id=slice_id,
        description=description,
        excluded_repos=excluded_repos,
        lang_filter=lang_filter,
        cohort_filter=cohort_filter,
        cold_only=False,
        row_predicate=row_predicate,
        filter_constant_covs=True,
        min_paired_rows=15,
        min_arm_n=5,
    )
    sens_rows.append(paired_metrics)

    cold_metrics = _paired_subset_metrics(
        u30_clean_rows,
        family=family,
        slice_id=f"{slice_id}_Cold",
        description=f"{description} (Cold-File only)",
        excluded_repos=excluded_repos,
        lang_filter=lang_filter,
        cohort_filter=f"{cohort_filter}_Cold",
        cold_only=True,
        row_predicate=row_predicate,
        filter_constant_covs=True,
        min_paired_rows=15,
        min_arm_n=5,
    )
    if emit_cold_sens_row:
        sens_rows.append(cold_metrics)

    paired_repos, paired_rows, _arm1_r, _arm2_r, _strata = _extract_paired_arm_rows(
        u30_clean_rows,
        excluded_repos=excluded_repos,
        lang_filter=lang_filter,
        cold_only=False,
        row_predicate=row_predicate,
    )
    cox_res = _fit_and_collect_cox_rows(
        model_name=cox_model_name,
        cohort_scope=f"{cohort_filter}::{slice_id}",
        rows=paired_rows,
        features=["is_coding_agent", "has_test_files", "log_churn", "log_files", "log_hotspot_30d"],
        strata_by_repo=True,
        excluded_repos=excluded_repos,
        cox_log_rows=cox_log_rows,
        only_append_if_valid=True,
        min_clusters=2,
    )
    cox_models[cox_model_name] = cox_res

    return {
        "slice_id": slice_id,
        "description": description,
        "excluded_repos": sorted(excluded_repos),
        "n_repos_all": len({r["repo_lower"] for r in all_stratum_rows}),
        "n_repos_paired": len(paired_repos),
        "repos_paired": paired_repos,
        "all_prs_summary": _summarize_java_stratum_all_prs(all_stratum_rows),
        "paired_metrics": paired_metrics,
        "paired_cold_metrics": cold_metrics,
        "stratified_cox_model": cox_res,
    }


def _run_java_architecture_deepdive(
    u30_clean_rows: list[dict[str, Any]],
    sens_rows: list[dict[str, Any]],
    cox_log_rows: list[dict[str, Any]],
    cox_models: dict[str, Any],
    shields_meta: dict[str, Any],
) -> dict[str, Any]:
    """
    Run Java architectural stratification (Enterprise DI/Monorepo vs Compact/Library),
    Leave-Top-Enterprise-Out robustness, Human-baseline provenance sensitivity, and
    expanded Java DI-interaction Cox modeling on Clean Java excl. `hmislk/hmis`.
    """
    excl_hmis = {"hmislk/hmis"}
    java_ex_rows = [
        r for r in u30_clean_rows if r["repo_language"] == "Java" and r["repo_lower"] != "hmislk/hmis"
    ]

    # A. Java Enterprise DI/Monorepo vs. Compact/Library Stratification (Excl. hmislk/hmis)
    arch_specs: list[tuple[str, str, Any, bool, str]] = [
        (
            "Java_Enterprise_DI_Or_LargeMonorepo",
            "Clean Java excl. hmislk/hmis: Enterprise DI (has_framework_di_orm=1) OR Large Monorepo (repo_source_files_count>=2000)",
            lambda r: r["has_framework_di_i"] == 1 or r["repo_source_files_count_i"] >= 2000,
            True,
            "CoxPH_Java_ExclHmis_Enterprise_DI_Or_LargeMonorepo",
        ),
        (
            "Java_Compact_Library_NoDI",
            "Clean Java excl. hmislk/hmis: Compact Library (has_framework_di_orm=0 AND repo_source_files_count<2000)",
            lambda r: r["has_framework_di_i"] == 0 and r["repo_source_files_count_i"] < 2000,
            True,
            "CoxPH_Java_ExclHmis_Compact_Library_NoDI",
        ),
        (
            "Java_Framework_DI_Only",
            "Clean Java excl. hmislk/hmis: Framework DI/ORM Present (has_framework_di_orm=1)",
            lambda r: r["has_framework_di_i"] == 1,
            False,
            "CoxPH_Java_ExclHmis_Framework_DI_Only",
        ),
        (
            "Java_No_Framework_DI_Only",
            "Clean Java excl. hmislk/hmis: No Framework DI/ORM (has_framework_di_orm=0)",
            lambda r: r["has_framework_di_i"] == 0,
            False,
            "CoxPH_Java_ExclHmis_No_Framework_DI_Only",
        ),
    ]
    stratification: dict[str, Any] = {}
    for sid, desc, pred, emit_cold, cox_nm in arch_specs:
        stratification[sid] = _run_deepdive_stratum(
            u30_clean_rows,
            family="RQ1_Java_Arch_Stratification",
            slice_id=sid,
            description=desc,
            excluded_repos=excl_hmis,
            row_predicate=pred,
            cox_model_name=cox_nm,
            sens_rows=sens_rows,
            cox_log_rows=cox_log_rows,
            cox_models=cox_models,
            emit_cold_sens_row=emit_cold,
            cohort_filter="Clean_Java_Arch_Stratum",
        )

    # B. Leave-Top-Enterprise-Out Robustness (Excl. hmislk/hmis + StarRocks + datahub + camunda)
    excl_top3 = set(EXCLUDED_JAVA_TOP_OUTLIERS)
    top3_bundle = _run_deepdive_stratum(
        u30_clean_rows,
        family="RQ1_LeaveOneOut",
        slice_id="Java_Excl_hmislk_Top3",
        description="Clean Java paired excluding hmislk/hmis, StarRocks, datahub, and camunda",
        excluded_repos=excl_top3,
        row_predicate=None,
        cox_model_name="CoxPH_Java_ExclHmis_Top3_LeaveOut",
        sens_rows=sens_rows,
        cox_log_rows=cox_log_rows,
        cox_models=cox_models,
        emit_cold_sens_row=True,
        cohort_filter="Clean_Java_Leave_Top_Enterprise_Out",
    )

    # C. Human-Baseline Provenance Sensitivity (Original Corpus vs BareGit vs Combined)
    prov_specs: list[tuple[str, str, Any, str]] = [
        (
            "Java_ExclHmis_HumanProv_OriginalCorpus",
            "Clean Java excl. hmislk/hmis: Coding_Agent vs Original Corpus Human (AgenticPRs_Human / AIDev_HumanBaseline)",
            lambda r: r["author_origin"] == "Coding_Agent"
            or (r["author_origin"] == "Human_Engineer" and bool(_source_corpus_tokens(r) & ORIGINAL_HUMAN_CORPORA)),
            "CoxPH_Java_ExclHmis_HumanProv_OriginalCorpus",
        ),
        (
            "Java_ExclHmis_HumanProv_BareGit",
            "Clean Java excl. hmislk/hmis: Coding_Agent vs BareGit Same-Window Human (BareGit_SameWindow_Human)",
            lambda r: r["author_origin"] == "Coding_Agent"
            or (r["author_origin"] == "Human_Engineer" and BAREGIT_HUMAN_CORPUS in _source_corpus_tokens(r)),
            "CoxPH_Java_ExclHmis_HumanProv_BareGit",
        ),
        (
            "Java_ExclHmis_HumanProv_Combined",
            "Clean Java excl. hmislk/hmis: Coding_Agent vs Combined Clean Java Human Baseline",
            lambda r: r["author_origin"] in {"Coding_Agent", "Human_Engineer"},
            "CoxPH_Java_ExclHmis_HumanProv_Combined",
        ),
    ]
    provenance_sensitivity: dict[str, Any] = {}
    for sid, desc, pred, cox_nm in prov_specs:
        provenance_sensitivity[sid] = _run_deepdive_stratum(
            u30_clean_rows,
            family="RQ1_Human_Provenance_Sensitivity",
            slice_id=sid,
            description=desc,
            excluded_repos=excl_hmis,
            row_predicate=pred,
            cox_model_name=cox_nm,
            sens_rows=sens_rows,
            cox_log_rows=cox_log_rows,
            cox_models=cox_models,
            emit_cold_sens_row=False,
            cohort_filter="Clean_Java_Human_Provenance",
        )

    # Count Java Human_Engineer provenance buckets and identify dual-source repos
    orig_hu_n = baregit_hu_n = other_hu_n = ag_n = 0
    hu_sources_by_repo: dict[str, dict[str, int]] = defaultdict(lambda: {"orig": 0, "baregit": 0})
    dual_human_rows: list[dict[str, Any]] = []
    for r in java_ex_rows:
        if r["author_origin"] == "Coding_Agent":
            ag_n += 1
            continue
        if r["author_origin"] != "Human_Engineer":
            continue
        toks = _source_corpus_tokens(r)
        is_bg = BAREGIT_HUMAN_CORPUS in toks
        is_orig = bool(toks & ORIGINAL_HUMAN_CORPORA)
        if is_bg and not is_orig:
            baregit_hu_n += 1
            hu_sources_by_repo[r["repo_lower"]]["baregit"] += 1
            rc = dict(r)
            rc["is_baregit_human"] = 1.0
            dual_human_rows.append(rc)
        elif is_orig and not is_bg:
            orig_hu_n += 1
            hu_sources_by_repo[r["repo_lower"]]["orig"] += 1
            rc = dict(r)
            rc["is_baregit_human"] = 0.0
            dual_human_rows.append(rc)
        else:
            other_hu_n += 1

    dual_source_repos = sorted(
        repo
        for repo, cnts in hu_sources_by_repo.items()
        if cnts["orig"] >= 1 and cnts["baregit"] >= 1
    )
    shift_summary: dict[str, Any] = {
        "n_dual_source_repos": len(dual_source_repos),
        "dual_source_repos": dual_source_repos,
        "status": "no_dual_source_human_repos" if not dual_source_repos else "completed",
    }
    if dual_source_repos:
        dual_set = set(dual_source_repos)
        dual_filtered = [r for r in dual_human_rows if r["repo_lower"] in dual_set]

        def _human_arm_fn(row: dict[str, Any]) -> str:
            return (
                "BareGit_SameWindow_Human"
                if row["is_baregit_human"] == 1.0
                else "OriginalCorpus_Human"
            )

        shift_paired = _paired_subset_metrics(
            dual_filtered,
            family="RQ1_Human_Provenance_Sensitivity",
            slice_id="Java_ExclHmis_HumanOnly_BareGitShift",
            description="Human-only Java excl. hmislk/hmis within-repo shift test: BareGit_SameWindow_Human vs OriginalCorpus_Human",
            excluded_repos=excl_hmis,
            lang_filter={"Java"},
            cohort_filter="Clean_Java_HumanOnly_DualSource",
            cold_only=False,
            filter_constant_covs=True,
            min_paired_rows=15,
            min_arm_n=5,
            arm1_label="OriginalCorpus_Human",
            arm2_label="BareGit_SameWindow_Human",
            arm_classifier=_human_arm_fn,
            treatment_feature="is_baregit_human",
        )
        sens_rows.append(shift_paired)
        _, dual_paired_rows, _, _, _ = _extract_paired_arm_rows(
            dual_filtered,
            excluded_repos=excl_hmis,
            lang_filter={"Java"},
            arm1_label="OriginalCorpus_Human",
            arm2_label="BareGit_SameWindow_Human",
            arm_classifier=_human_arm_fn,
        )
        shift_cox = _fit_and_collect_cox_rows(
            model_name="CoxPH_Java_ExclHmis_HumanOnly_BareGitShift",
            cohort_scope="Clean_Java_ExclHmis_HumanOnly_DualSource",
            rows=dual_paired_rows,
            features=["is_baregit_human", "has_test_files", "log_churn", "log_files", "log_hotspot_30d"],
            strata_by_repo=True,
            excluded_repos=excl_hmis,
            cox_log_rows=cox_log_rows,
            only_append_if_valid=True,
            min_clusters=2,
        )
        cox_models["CoxPH_Java_ExclHmis_HumanOnly_BareGitShift"] = shift_cox
        shift_summary["paired_metrics"] = shift_paired
        shift_summary["stratified_cox_model"] = shift_cox

    provenance_sensitivity["java_excl_hmis_counts"] = {
        "coding_agent_n": ag_n,
        "original_corpus_human_n": orig_hu_n,
        "baregit_human_n": baregit_hu_n,
        "other_human_n": other_hu_n,
    }
    provenance_sensitivity["within_repo_baregit_vs_original_human_shift"] = shift_summary

    # D. Expanded Java Shield Component & DI Interaction Cox Model
    java_ent_di_expanded_feats = [
        "is_coding_agent",
        "has_framework_di_i",
        "agent_x_framework_di",
        "has_strict_warnings_i",
        "has_nullable_enable_i",
        "has_arch_fitness_i",
        "has_static_analyzer_i",
        "has_test_files",
        "log_churn",
        "log_files",
        "log_hotspot_30d",
        "log_repo_age_days",
        "log_cross_package",
        "log_pre_pr_90d_authors",
    ]
    ent_di_cox = _fit_and_collect_cox_rows(
        model_name="CoxPH_Java_ExclHmis_Enterprise_DI_Expanded",
        cohort_scope="Clean_Java_Excl_hmislk_hmis_Enterprise_DI_Expanded",
        rows=java_ex_rows,
        features=java_ent_di_expanded_feats,
        strata_by_repo=False,
        excluded_repos=excl_hmis,
        cox_log_rows=cox_log_rows,
        only_append_if_valid=True,
        min_clusters=2,
    )
    cox_models["CoxPH_Java_ExclHmis_Enterprise_DI_Expanded"] = ent_di_cox

    return {
        "cohort": "Clean_Java_Excl_hmislk_hmis",
        "shields_join_summary": shields_meta,
        "stratification": stratification,
        "leave_top_enterprise_out": {
            "excluded_repos": sorted(excl_top3),
            "Java_Excl_hmislk_Top3": top3_bundle,
        },
        "human_baseline_provenance_sensitivity": provenance_sensitivity,
        "expanded_enterprise_di_cox_model": ent_di_cox,
    }


def run_m06(paths: PolyglotPathConfig | None = None, workers: int = 8) -> dict[str, Any]:
    """Execute complete clean-cohort sensitivity, cluster-robust/PIT/expanded Cox, DiD, blame, and vignette suite."""
    resolved = paths if paths is not None else get_polyglot_paths()
    resolved.ensure_dirs()

    log, ts_log = setup_verbose_logger(
        "m06_polyglot_sensitivity_and_tooling",
        resolved.logs_dir,
        cumulative_filename="polyglot_execution.log",
    )
    t_start = time.time()
    log.info("M06 Sensitivity & Tooling Stratification started (ts_log=%s)", ts_log)

    szz_path = resolved.tables_dir / "polyglot_szz_pr_ledger.csv"
    shields_path = resolved.tables_dir / "polyglot_compiler_shields_ledger.csv"
    mech_path = resolved.tables_dir / "polyglot_bugfix_mechanisms_ledger.csv"
    blame_path = resolved.tables_dir / "polyglot_line_blame_calibration_ledger.csv"
    tq_path = resolved.tables_dir / "polyglot_test_quality_szz_ledger.csv"
    timeline_path = resolved.tables_dir / "polyglot_shield_adoption_timeline.csv"

    for req in (szz_path, mech_path, blame_path, tq_path):
        if not req.exists():
            raise FileNotFoundError(f"Missing required upstream ledger: {req}")

    u30_all_rows, szz_fieldnames, szz_sha, szz_bytes = _load_u30_szz_dataset(szz_path)
    with szz_path.open("r", encoding="utf-8", newline="") as f:
        raw_szz_rows = list(csv.DictReader(f))

    shields_by_repo, shields_sha, shields_bytes = _load_shields_by_repo(shields_path)
    shields_join_counts = _enrich_rows_with_shields(u30_all_rows, shields_by_repo)
    shields_meta: dict[str, Any] = {
        "shields_ledger_exists": shields_path.exists(),
        "shields_ledger_path": str(shields_path),
        "shields_ledger_sha256": shields_sha,
        "shields_repos_count": len(shields_by_repo),
        **shields_join_counts,
    }

    timeline_info = _parse_shield_adoption_timeline(timeline_path)
    pit_source = _resolve_pit_shields(u30_all_rows, szz_fieldnames, timeline_info)

    if shields_path.exists():
        log.info(
            "[INPUT] %-22s | path=%s | bytes=%d | repos=%d | sha256=%s",
            "shields_ledger",
            shields_path,
            shields_bytes,
            len(shields_by_repo),
            str(shields_sha or "")[:16],
        )
    for req_label, req_path in (
        ("mechanisms_ledger", mech_path),
        ("line_blame_ledger", blame_path),
        ("test_quality_ledger", tq_path),
    ):
        log.info(
            "[INPUT] %-22s | path=%s | bytes=%d | sha256=%s",
            req_label,
            req_path,
            req_path.stat().st_size,
            compute_sha256(req_path)[:16],
        )
    if timeline_info["exists"]:
        log.info(
            "[INPUT] %-22s | path=%s | rows=%d | sha256=%s",
            "shield_timeline",
            timeline_path,
            timeline_info["n_rows"],
            str(timeline_info["sha256"])[:16],
        )

    # Clean cohort hygiene pipeline (sequential attrition conservation)
    u30_src_rows = [r for r in u30_all_rows if r["src_files_count_i"] >= 1]
    u30_nobot_rows = [r for r in u30_src_rows if not r["is_bot_human_baseline"]]
    u30_clean_rows = [r for r in u30_nobot_rows if not r["is_doc_tutorial_repo"]]

    log.info(
        "Loaded SZZ ledger %s (bytes=%d, sha256=%s) | u30_unfiltered=%d -> src>=1=%d -> no_bot=%d -> clean_prod=%d | pit_source=%s | timeline_exists=%s",
        szz_path,
        szz_bytes,
        szz_sha[:16],
        len(u30_all_rows),
        len(u30_src_rows),
        len(u30_nobot_rows),
        len(u30_clean_rows),
        pit_source,
        timeline_info["exists"],
    )
    if u30_clean_rows:
        sample_r = u30_clean_rows[0]
        log.info(
            "Sample clean u30 record[0]: repo=%s | pr=%s | origin=%s | lang=%s | tier=%s | pit_tier=%s | szz_30=%s | surv30=%s",
            sample_r["repo_full_name"],
            sample_r["pr_number"],
            sample_r["author_origin"],
            sample_r["repo_language"],
            sample_r["guardrail_tier_i"],
            sample_r["pit_guardrail_tier_i"],
            sample_r["szz_30"],
            sample_r.get("file_survival_30d_pct_f"),
        )

    # 1. Leave-one-repo-out paired sensitivity rows on Clean Cohort
    sens_specs = [
        ("RQ1_LeaveOneOut", "Java_All_Baseline", "Clean Java paired baseline (shared repos)", set(), {"Java"}, False),
        ("RQ1_LeaveOneOut", "Java_Excl_hmislk_hmis", "Clean Java paired excluding dominant EHR outlier hmislk/hmis", {"hmislk/hmis"}, {"Java"}, False),
        ("RQ1_LeaveOneOut", "Java_Excl_hmislk_hmis_Cold", "Clean Java paired Cold-File only excluding hmislk/hmis", {"hmislk/hmis"}, {"Java"}, True),
        ("RQ1_LeaveOneOut", "CSharp_All_Baseline", "Clean C# paired baseline (no-bot, src>0, prod repos)", set(), {"C#"}, False),
        ("RQ1_LeaveOneOut", "ManagedOO_All_Baseline", "Clean Managed_OO (Java+C#) paired baseline", set(), {"Java", "C#"}, False),
        ("RQ1_LeaveOneOut", "ManagedOO_Excl_hmislk_hmis", "Clean Managed_OO paired excluding hmislk/hmis", {"hmislk/hmis"}, {"Java", "C#"}, False),
        ("RQ1_LeaveOneOut", "ManagedOO_Excl_hmislk_hmis_Cold", "Clean Managed_OO paired Cold-File only excluding hmislk/hmis", {"hmislk/hmis"}, {"Java", "C#"}, True),
        ("RQ1_LeaveOneOut", "Go_All_Baseline", "Clean Go paired baseline", set(), {"Go"}, False),
        ("RQ1_LeaveOneOut", "Go_Excl_tphakala_birdnet_go", "Clean Go paired excluding top agent repo tphakala/birdnet-go", {"tphakala/birdnet-go"}, {"Go"}, False),
        ("RQ1_LeaveOneOut", "Rust_All_Baseline", "Clean Rust paired baseline", set(), {"Rust"}, False),
        ("RQ1_LeaveOneOut", "Rust_Excl_jdx_mise", "Clean Rust paired excluding jdx/mise", {"jdx/mise"}, {"Rust"}, False),
        ("RQ1_LeaveOneOut", "Rust_Excl_oxc_project_oxc", "Clean Rust paired excluding oxc-project/oxc", {"oxc-project/oxc"}, {"Rust"}, False),
        ("RQ1_LeaveOneOut", "Rust_Excl_mise_and_oxc", "Clean Rust paired excluding top 2 repos (jdx/mise & oxc-project/oxc)", {"jdx/mise", "oxc-project/oxc"}, {"Rust"}, False),
        ("RQ1_LeaveOneOut", "Pooled_Excl_hmislk_hmis", "Clean Pooled 4-language paired excluding hmislk/hmis", {"hmislk/hmis"}, {"Java", "C#", "Go", "Rust"}, False),
    ]
    sens_rows: list[dict[str, Any]] = []
    clean_paired_by_id: dict[str, dict[str, Any]] = {}
    for fam, sid, desc, excl, langs, cold in sens_specs:
        cfilt = "Clean_Cold_Files_Only" if cold else "Clean_All_Paired"
        row = _paired_subset_metrics(
            u30_clean_rows,
            family=fam,
            slice_id=sid,
            description=desc,
            excluded_repos=excl,
            lang_filter=langs,
            cohort_filter=cfilt,
            cold_only=cold,
        )
        sens_rows.append(row)
        clean_paired_by_id[sid] = row

    # 1B. Explicit Unfiltered vs Clean Sensitivity rows
    unfiltered_paired_specs = [
        ("Unfiltered_Java_All_Baseline", "Unfiltered Java paired baseline (for Unfiltered-vs-Clean check)", set(), {"Java"}),
        ("Unfiltered_Java_Excl_hmislk_hmis", "Unfiltered Java paired excl. hmislk/hmis", {"hmislk/hmis"}, {"Java"}),
        ("Unfiltered_CSharp_All_Baseline", "Unfiltered C# paired baseline (includes bots/docs/src=0)", set(), {"C#"}),
        ("Unfiltered_ManagedOO_All_Baseline", "Unfiltered Managed_OO paired baseline", set(), {"Java", "C#"}),
        ("Unfiltered_ManagedOO_Excl_hmislk_hmis", "Unfiltered Managed_OO paired excl. hmislk/hmis", {"hmislk/hmis"}, {"Java", "C#"}),
        ("Unfiltered_Go_All_Baseline", "Unfiltered Go paired baseline", set(), {"Go"}),
        ("Unfiltered_Rust_All_Baseline", "Unfiltered Rust paired baseline", set(), {"Rust"}),
        ("Unfiltered_Pooled_Excl_hmislk_hmis", "Unfiltered Pooled paired excl. hmislk/hmis", {"hmislk/hmis"}, {"Java", "C#", "Go", "Rust"}),
    ]
    unfiltered_paired_by_id: dict[str, dict[str, Any]] = {}
    for sid, desc, excl, langs in unfiltered_paired_specs:
        urow = _paired_subset_metrics(
            u30_all_rows,
            family="Unfiltered_vs_Clean_Sensitivity",
            slice_id=sid,
            description=desc,
            excluded_repos=excl,
            lang_filter=langs,
            cohort_filter="Unfiltered_All_Paired",
            cold_only=False,
        )
        sens_rows.append(urow)
        unfiltered_paired_by_id[sid] = urow

    # Direct Unfiltered vs Clean proportion contrast rows on key affected cohorts
    direct_contrast_specs = [
        (
            "Contrast_Unfiltered_vs_Clean_Pooled_All",
            "Pooled Target Languages (All PRs): Unfiltered vs Clean Cohort",
            set(),
            lambda r: r["repo_language"] in {"Java", "C#", "Go", "Rust"},
        ),
        (
            "Contrast_Unfiltered_vs_Clean_CSharp_Human",
            "C# Human_Engineer Baseline: Unfiltered (w/ maestro/bots/docs) vs Clean",
            set(),
            lambda r: r["repo_language"] == "C#" and r["author_origin"] == "Human_Engineer",
        ),
        (
            "Contrast_Unfiltered_vs_Clean_CSharp_Agent",
            "C# Coding_Agent: Unfiltered (w/ docs/src=0) vs Clean",
            set(),
            lambda r: r["repo_language"] == "C#" and r["author_origin"] == "Coding_Agent",
        ),
        (
            "Contrast_Unfiltered_vs_Clean_ManagedOO_ExclHmis_Agent",
            "Managed_OO excl. hmislk/hmis Coding_Agent: Unfiltered vs Clean",
            {"hmislk/hmis"},
            lambda r: r["is_managed_oo"] == 1 and r["repo_lower"] != "hmislk/hmis" and r["is_coding_agent"] == 1,
        ),
        (
            "Contrast_Unfiltered_vs_Clean_ManagedOO_ExclHmis_Tier2_Agent",
            "Managed_OO excl. hmislk/hmis Tier-2 Coding_Agent: Unfiltered vs Clean",
            {"hmislk/hmis"},
            lambda r: (
                r["is_managed_oo"] == 1
                and r["repo_lower"] != "hmislk/hmis"
                and r["is_coding_agent"] == 1
                and r["guardrail_tier_i"] == 2
            ),
        ),
    ]
    for sid, desc, excl, pred in direct_contrast_specs:
        u_sub = [r for r in u30_all_rows if pred(r)]
        c_sub = [r for r in u30_clean_rows if pred(r)]
        sens_rows.append(
            _two_group_sensitivity_row(
                family="Unfiltered_vs_Clean_Sensitivity",
                slice_id=sid,
                description=desc,
                excluded_repos=excl,
                cohort_filter="Unfiltered_vs_Clean",
                arm1_label="Unfiltered_u30",
                arm1_k=sum(r["szz_30"] for r in u_sub),
                arm1_n=len(u_sub),
                arm2_label="Clean_u30",
                arm2_k=sum(r["szz_30"] for r in c_sub),
                arm2_n=len(c_sub),
                arm1_survival=_mean_opt([r.get("file_survival_30d_pct_f") for r in u_sub]),
                arm2_survival=_mean_opt([r.get("file_survival_30d_pct_f") for r in c_sub]),
            )
        )

    # 2. Endogenous Shield Paradox on Clean Cohort: Tier 1 vs Tier 2 vs Tier 3 across Managed_OO
    tier_all = _summarize_tier_breakdown(u30_clean_rows, excluded_repos=set())
    tier_ex = _summarize_tier_breakdown(u30_clean_rows, excluded_repos={"hmislk/hmis"})
    tier_java_ex = _summarize_tier_breakdown(u30_clean_rows, excluded_repos={"hmislk/hmis"}, lang_filter={"Java"})
    tier_cs = _summarize_tier_breakdown(u30_clean_rows, excluded_repos=set(), lang_filter={"C#"})
    tier_ex_unfiltered = _summarize_tier_breakdown(u30_all_rows, excluded_repos={"hmislk/hmis"})

    t_map_ex = {t["guardrail_tier"]: t for t in tier_ex}
    rust_cold_clean = [
        r for r in u30_clean_rows if r["repo_language"] == "Rust" and r["is_coding_agent"] == 1 and r["is_cold"] == 1
    ]
    t2_cold_clean = [
        r
        for r in u30_clean_rows
        if r["is_managed_oo"] == 1
        and r["repo_lower"] != "hmislk/hmis"
        and r["guardrail_tier_i"] == 2
        and r["is_coding_agent"] == 1
        and r["is_cold"] == 1
    ]
    sens_rows.append(
        _two_group_sensitivity_row(
            family="RQ3_Shield_Tier_Sensitivity",
            slice_id="RQ3_ExclHmis_Tier2_vs_Tier1_Agent",
            description="Clean Managed_OO excl. hmislk/hmis Coding_Agent: Tier 2 Local Shields vs Tier 1 Basic",
            excluded_repos={"hmislk/hmis"},
            cohort_filter="Clean_Coding_Agent",
            arm1_label="Tier1_Basic",
            arm1_k=t_map_ex[1]["agent_k"],
            arm1_n=t_map_ex[1]["agent_n"],
            arm2_label="Tier2_Strict_Compiler_Analyzer",
            arm2_k=t_map_ex[2]["agent_k"],
            arm2_n=t_map_ex[2]["agent_n"],
            arm1_survival=t_map_ex[1]["agent_file_survival_30d_mean_pct"],
            arm2_survival=t_map_ex[2]["agent_file_survival_30d_mean_pct"],
        )
    )
    sens_rows.append(
        _two_group_sensitivity_row(
            family="RQ3_Shield_Tier_Sensitivity",
            slice_id="RQ3_ExclHmis_Tier2_vs_Tier3_Agent",
            description="Clean Managed_OO excl. hmislk/hmis Coding_Agent: Tier 2 Local vs Tier 3 Monolith ArchFitness",
            excluded_repos={"hmislk/hmis"},
            cohort_filter="Clean_Coding_Agent",
            arm1_label="Tier3_Monolith_ArchFitness",
            arm1_k=t_map_ex[3]["agent_k"],
            arm1_n=t_map_ex[3]["agent_n"],
            arm2_label="Tier2_Strict_Compiler_Analyzer",
            arm2_k=t_map_ex[2]["agent_k"],
            arm2_n=t_map_ex[2]["agent_n"],
            arm1_survival=t_map_ex[3]["agent_file_survival_30d_mean_pct"],
            arm2_survival=t_map_ex[2]["agent_file_survival_30d_mean_pct"],
        )
    )
    sens_rows.append(
        _two_group_sensitivity_row(
            family="RQ3_Shield_Tier_Sensitivity",
            slice_id="RQ3_ExclHmis_Tier2_Cold_vs_Rust_Cold_Agent",
            description="Clean Managed_OO excl. hmislk/hmis Tier-2 Cold Agent vs Rust Cold Agent",
            excluded_repos={"hmislk/hmis"},
            cohort_filter="Clean_Coding_Agent_Cold",
            arm1_label="Rust_Cold_Agent",
            arm1_k=sum(r["szz_30"] for r in rust_cold_clean),
            arm1_n=len(rust_cold_clean),
            arm2_label="ManagedOO_Tier2_Cold_Agent",
            arm2_k=t_map_ex[2]["agent_cold_k"],
            arm2_n=t_map_ex[2]["agent_cold_n"],
            arm1_survival=_mean_opt([r.get("file_survival_30d_pct_f") for r in rust_cold_clean]),
            arm2_survival=_mean_opt([r.get("file_survival_30d_pct_f") for r in t2_cold_clean]),
        )
    )

    # 3. RQ2 Mechanism invariance on Clean Cohort excl hmislk/hmis
    clean_keys = {(r["repo_lower"], str(r["pr_number"]).strip()) for r in u30_clean_rows}
    u30_all_keys = {(r["repo_lower"], str(r["pr_number"]).strip()) for r in u30_all_rows}
    rq2_sens = _compute_rq2_sensitivity(
        mech_path,
        {"hmislk/hmis"},
        sens_rows,
        clean_keys=clean_keys,
        u30_all_keys=u30_all_keys,
    )
    fw_clean = rq2_sens["mechanisms"]["Framework_DI_ORM_Config"]["managed_oo_excl_hmis"]
    fw_unfilt = rq2_sens["mechanisms"]["Framework_DI_ORM_Config"]["managed_oo_excl_hmis_unfiltered"]
    sens_rows.append(
        _two_group_sensitivity_row(
            family="Unfiltered_vs_Clean_Sensitivity",
            slice_id="Contrast_Unfiltered_vs_Clean_RQ2_Framework_DI",
            description="RQ2 Framework_DI_ORM_Config in Managed_OO excl. hmislk/hmis: Unfiltered vs Clean",
            excluded_repos={"hmislk/hmis"},
            cohort_filter="Unfiltered_vs_Clean",
            arm1_label="Unfiltered_ManagedOO_ExclHmis",
            arm1_k=fw_unfilt["k"],
            arm1_n=fw_unfilt["n"],
            arm2_label="Clean_ManagedOO_ExclHmis",
            arm2_k=fw_clean["k"],
            arm2_n=fw_clean["n"],
        )
    )

    # 4. Component, Tier-Decomposition, PIT, & Expanded Cox PH models on Clean Cohort
    cox_log_rows: list[dict[str, Any]] = []
    moo_ex = [r for r in u30_clean_rows if r["is_managed_oo"] == 1 and r["repo_lower"] != "hmislk/hmis"]
    java_ex_rows = [r for r in u30_clean_rows if r["repo_language"] == "Java" and r["repo_lower"] != "hmislk/hmis"]
    cs_rows = [r for r in u30_clean_rows if r["repo_language"] == "C#"]

    for r in moo_ex:
        r["agent_x_tier2"] = r["is_coding_agent"] * r["tier2_shield"]
        r["agent_x_tier3"] = r["is_coding_agent"] * r["tier3_monolith_arch"]

    cox_models: dict[str, Any] = {}
    tier_decomp_feats = [
        "is_coding_agent",
        "tier2_shield",
        "tier3_monolith_arch",
        "has_test_files",
        "log_churn",
        "log_files",
        "log_hotspot_30d",
        "is_java",
    ]
    comp_flags_feats = [
        "is_coding_agent",
        "has_nullable_enable_i",
        "has_strict_warnings_i",
        "has_static_analyzer_i",
        "has_arch_fitness_i",
        "has_test_files",
        "log_churn",
        "log_files",
        "log_hotspot_30d",
        "is_java",
    ]
    tier_inter_feats = [
        "is_coding_agent",
        "tier2_shield",
        "tier3_monolith_arch",
        "agent_x_tier2",
        "agent_x_tier3",
        "has_test_files",
        "log_churn",
        "log_files",
        "log_hotspot_30d",
        "is_java",
    ]
    java_comp_feats = [
        "is_coding_agent",
        "has_strict_warnings_i",
        "has_static_analyzer_i",
        "has_arch_fitness_i",
        "has_test_files",
        "log_churn",
        "log_files",
        "log_hotspot_30d",
    ]
    cs_comp_feats = [
        "is_coding_agent",
        "has_nullable_enable_i",
        "has_strict_warnings_i",
        "has_static_analyzer_i",
        "has_arch_fitness_i",
        "has_test_files",
        "log_churn",
        "log_files",
        "log_hotspot_30d",
    ]

    cox_models["CoxPH_ManagedOO_ExclHmis_TierDecomposition"] = _fit_and_collect_cox_rows(
        model_name="CoxPH_ManagedOO_ExclHmis_TierDecomposition",
        cohort_scope="Clean_Managed_OO_Excl_hmislk_hmis",
        rows=moo_ex,
        features=tier_decomp_feats,
        strata_by_repo=False,
        excluded_repos={"hmislk/hmis"},
        cox_log_rows=cox_log_rows,
    )
    cox_models["CoxPH_ManagedOO_ExclHmis_ComponentFlags"] = _fit_and_collect_cox_rows(
        model_name="CoxPH_ManagedOO_ExclHmis_ComponentFlags",
        cohort_scope="Clean_Managed_OO_Excl_hmislk_hmis",
        rows=moo_ex,
        features=comp_flags_feats,
        strata_by_repo=False,
        excluded_repos={"hmislk/hmis"},
        cox_log_rows=cox_log_rows,
    )
    cox_models["CoxPH_ManagedOO_ExclHmis_TierInteraction"] = _fit_and_collect_cox_rows(
        model_name="CoxPH_ManagedOO_ExclHmis_TierInteraction",
        cohort_scope="Clean_Managed_OO_Excl_hmislk_hmis",
        rows=moo_ex,
        features=tier_inter_feats,
        strata_by_repo=False,
        excluded_repos={"hmislk/hmis"},
        cox_log_rows=cox_log_rows,
    )
    cox_models["CoxPH_Java_ExclHmis_Components"] = _fit_and_collect_cox_rows(
        model_name="CoxPH_Java_ExclHmis_Components",
        cohort_scope="Clean_Java_Excl_hmislk_hmis",
        rows=java_ex_rows,
        features=java_comp_feats,
        strata_by_repo=False,
        excluded_repos={"hmislk/hmis"},
        cox_log_rows=cox_log_rows,
    )
    cox_models["CoxPH_CSharp_Components"] = _fit_and_collect_cox_rows(
        model_name="CoxPH_CSharp_Components",
        cohort_scope="Clean_CSharp_All",
        rows=cs_rows,
        features=cs_comp_feats,
        strata_by_repo=False,
        excluded_repos=set(),
        cox_log_rows=cox_log_rows,
    )

    # 4B. Point-in-Time (PIT) Shield Sensitivity Cox Models
    cox_models["Pit_CoxPH_ManagedOO_ExclHmis_TierDecomposition"] = _fit_and_collect_cox_rows(
        model_name="Pit_CoxPH_ManagedOO_ExclHmis_TierDecomposition",
        cohort_scope=f"Clean_Managed_OO_Excl_hmislk_hmis_PIT ({pit_source})",
        rows=moo_ex,
        features=[
            "is_coding_agent",
            "pit_tier2_shield",
            "pit_tier3_monolith_arch",
            "has_test_files",
            "log_churn",
            "log_files",
            "log_hotspot_30d",
            "is_java",
        ],
        strata_by_repo=False,
        excluded_repos={"hmislk/hmis"},
        cox_log_rows=cox_log_rows,
        only_append_if_valid=True,
    )
    cox_models["Pit_CoxPH_ManagedOO_ExclHmis_ComponentFlags"] = _fit_and_collect_cox_rows(
        model_name="Pit_CoxPH_ManagedOO_ExclHmis_ComponentFlags",
        cohort_scope=f"Clean_Managed_OO_Excl_hmislk_hmis_PIT ({pit_source})",
        rows=moo_ex,
        features=[
            "is_coding_agent",
            "pit_has_nullable_enable_i",
            "pit_has_strict_warnings_i",
            "pit_has_static_analyzer_i",
            "pit_has_arch_fitness_i",
            "has_test_files",
            "log_churn",
            "log_files",
            "log_hotspot_30d",
            "is_java",
        ],
        strata_by_repo=False,
        excluded_repos={"hmislk/hmis"},
        cox_log_rows=cox_log_rows,
        only_append_if_valid=True,
    )

    # 4C. Expanded Component Cox Sensitivity when additional PR/repo controls exist
    expanded_specs = [
        ("CoxPH_ManagedOO_ExclHmis_TierDecomposition_Expanded", "Clean_Managed_OO_Excl_hmislk_hmis_Expanded", moo_ex, tier_decomp_feats, {"hmislk/hmis"}),
        ("CoxPH_ManagedOO_ExclHmis_ComponentFlags_Expanded", "Clean_Managed_OO_Excl_hmislk_hmis_Expanded", moo_ex, comp_flags_feats, {"hmislk/hmis"}),
        ("CoxPH_Java_ExclHmis_Components_Expanded", "Clean_Java_Excl_hmislk_hmis_Expanded", java_ex_rows, java_comp_feats, {"hmislk/hmis"}),
        ("CoxPH_CSharp_Components_Expanded", "Clean_CSharp_All_Expanded", cs_rows, cs_comp_feats, set()),
    ]
    expanded_controls_used: dict[str, list[str]] = {}
    for mname, scope, mrows, base_f, excl in expanded_specs:
        exp_f, added_f = _build_expanded_cox_features(mrows, base_f, szz_fieldnames)
        if added_f:
            expanded_controls_used[mname] = added_f
            cox_models[mname] = _fit_and_collect_cox_rows(
                model_name=mname,
                cohort_scope=scope,
                rows=mrows,
                features=exp_f,
                strata_by_repo=False,
                excluded_repos=excl,
                cox_log_rows=cox_log_rows,
                only_append_if_valid=True,
            )

    # 4D. Java Architectural Stratification, Leave-Top3-Out & Human-Baseline Provenance Deep-Dive
    java_architecture_deepdive = _run_java_architecture_deepdive(
        u30_clean_rows,
        sens_rows,
        cox_log_rows,
        cox_models,
        shields_meta,
    )

    # 5. Within-Repo Shield-Adoption Difference-in-Differences (DiD) / Event Study
    shield_adoption_did = _run_shield_adoption_did(
        u30_clean_rows,
        timeline_info,
        sens_rows,
        cox_log_rows,
    )

    # BH-FDR across all sensitivity rows and all Cox coefficients
    q_sens = bh_fdr([float(r["mh_p_value"]) for r in sens_rows])
    for row, qv in zip(sens_rows, q_sens):
        row["bh_fdr_q"] = round(float(qv), 8)

    q_cox = bh_fdr([float(r["p_value"]) for r in cox_log_rows])
    for row, qv in zip(cox_log_rows, q_cox):
        row["bh_fdr_q"] = round(float(qv), 8)

    # 6. NQ-07 File Survival / Turnover Summary across Tier 1/2/3 & Java/C#/Go/Rust
    nq07_summary = _summarize_nq07_file_survival(u30_clean_rows, excluded_repos={"hmislk/hmis"})

    # 7. Bounded line-level git blame sensitivity on Other_Java::Coding_Agent (round-robin balanced, excl. hmislk/hmis)
    other_java_blame_rows, other_java_comp = _run_other_java_blame_sensitivity(
        raw_szz_rows, blame_path, resolved, workers=workers, sample_cap=30, max_per_repo=4
    )

    out_sens = resolved.tables_dir / "polyglot_sensitivity_leave_one_out.csv"
    out_cox = resolved.tables_dir / "polyglot_shield_component_cox_log.csv"
    out_blame = resolved.tables_dir / "polyglot_other_java_blame_sensitivity_ledger.csv"
    out_vig = resolved.tables_dir / "polyglot_verified_case_studies.csv"

    write_csv_strict(out_sens, SENSITIVITY_FIELDS, sens_rows)
    write_csv_strict(out_cox, COX_COMP_FIELDS, cox_log_rows)
    write_csv_strict(out_blame, BLAME_LEDGER_FIELDS, other_java_blame_rows)

    # 8. Extract verified real GitHub PR vignettes strictly from Clean Cohort
    vignettes = _extract_verified_case_studies(
        u30_clean_rows, mech_path, [blame_path, out_blame], tq_path
    )
    write_csv_strict(out_vig, VIGNETTE_FIELDS, vignettes)

    elapsed_s = round(time.time() - t_start, 2)
    managed_oo_clean_n = sum(1 for r in u30_clean_rows if r["language_regime"] == "Managed_OO")
    managed_oo_clean_ex_hmis_n = sum(
        1 for r in u30_clean_rows if r["language_regime"] == "Managed_OO" and r["repo_lower"] != "hmislk/hmis"
    )
    attrition_conservation = {
        "u30_raw_to_src_ge1": make_attrition_record(
            "m06_u30_to_src_ge1",
            len(u30_all_rows),
            len(u30_src_rows),
            "Uncensored-30d SZZ ledger filtered to PRs touching >=1 source file (src_files_count >= 1).",
        ),
        "u30_src_ge1_to_no_bot_baseline": make_attrition_record(
            "m06_u30_src_to_no_bot_baseline",
            len(u30_src_rows),
            len(u30_nobot_rows),
            "Excluding automated [bot] and maestro accounts from Human_Engineer baseline.",
        ),
        "u30_no_bot_to_clean_prod_repos": make_attrition_record(
            "m06_u30_to_clean_cohort",
            len(u30_nobot_rows),
            len(u30_clean_rows),
            "Excluding documentation/tutorial repositories (dotnet/dotnet-api-docs, microsoft/generative-ai-for-beginners-dotnet) to form Clean Cohort.",
        ),
        "clean_u30_to_managed_oo": make_attrition_record(
            "m06_clean_u30_to_managed_oo",
            len(u30_clean_rows),
            managed_oo_clean_n,
            "Clean uncensored-30d cohort filtered to Managed_OO (Java + C#) PRs.",
        ),
        "managed_oo_excl_hmislk_hmis": make_attrition_record(
            "m06_clean_managed_oo_leave_one_out",
            managed_oo_clean_n,
            managed_oo_clean_ex_hmis_n,
            "Clean Managed_OO uncensored-30d PRs excluding single dominant Java outlier hmislk/hmis.",
        ),
        "other_java_blame_eligible_to_sample": make_attrition_record(
            "m06_other_java_blame_sample",
            int(other_java_comp["other_java_coding_agent_eligible_n"]),
            int(other_java_comp["other_java_coding_agent"]["n_audited"]),
            "Eligible clean non-hmislk/hmis Java Coding_Agent SZZ+ PRs round-robin sampled into bounded git blame audit.",
        ),
    }

    unfiltered_vs_clean_comparison = {
        "paired_invariance": {
            clean_id: {
                "unfiltered": unfiltered_paired_by_id.get(f"Unfiltered_{clean_id}"),
                "clean": clean_row,
            }
            for clean_id, clean_row in clean_paired_by_id.items()
            if f"Unfiltered_{clean_id}" in unfiltered_paired_by_id
        },
        "rq2_framework_di_managed_oo_excl_hmis": {
            "unfiltered": fw_unfilt,
            "clean": fw_clean,
        },
        "rq3_tier_managed_oo_excl_hmis": {
            "unfiltered": tier_ex_unfiltered,
            "clean": tier_ex,
        },
    }

    summary = {
        "execution_timestamp_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "ts_log_path": str(ts_log),
        "elapsed_sec": elapsed_s,
        "input_ledger_sha256": szz_sha,
        "cohort_hygiene": {
            "excluded_doc_tutorial_repos": sorted(EXCLUDED_DOC_TUTORIAL_REPOS),
            "unfiltered_u30_n": len(u30_all_rows),
            "src_ge1_u30_n": len(u30_src_rows),
            "no_bot_u30_n": len(u30_nobot_rows),
            "clean_u30_n": len(u30_clean_rows),
            "pit_source": pit_source,
            "timeline_csv_exists": bool(timeline_info["exists"]),
            "expanded_cox_columns_available": [
                c
                for c in (
                    "cross_package_touch_count",
                    "pre_pr_90d_distinct_authors",
                    "repo_age_days",
                    "agent_family",
                    "merged_quarter",
                )
                if c in szz_fieldnames
            ],
            "expanded_cox_controls_used": expanded_controls_used,
        },
        "attrition_conservation": attrition_conservation,
        "leave_one_out_sensitivity": sens_rows,
        "unfiltered_vs_clean_comparison": unfiltered_vs_clean_comparison,
        "endogenous_shield_paradox": {
            "cohort": "Clean_Cohort",
            "managed_oo_all_u30_repos_total": sum(t["n_repos"] for t in tier_all),
            "managed_oo_all_u30_repos": tier_all,
            "managed_oo_excl_hmislk_hmis_u30_repos_total": sum(t["n_repos"] for t in tier_ex),
            "managed_oo_excl_hmislk_hmis_u30_repos": tier_ex,
            "java_excl_hmislk_hmis_u30_repos": tier_java_ex,
            "csharp_all_u30_repos": tier_cs,
            "unfiltered_managed_oo_excl_hmislk_hmis_u30_repos": tier_ex_unfiltered,
        },
        "nq07_file_survival_summary": nq07_summary,
        "rq2_mechanism_invariance": rq2_sens,
        "component_cox_models": cox_models,
        "java_architecture_deepdive": java_architecture_deepdive,
        "shield_adoption_did": shield_adoption_did,
        "other_java_line_blame_sensitivity": other_java_comp,
        "verified_case_studies_count": len(vignettes),
        "verified_case_studies": vignettes,
        "outputs": {
            "polyglot_sensitivity_leave_one_out_csv": str(out_sens),
            "polyglot_sensitivity_leave_one_out_sha256": compute_sha256(out_sens),
            "polyglot_shield_component_cox_log_csv": str(out_cox),
            "polyglot_shield_component_cox_log_sha256": compute_sha256(out_cox),
            "polyglot_other_java_blame_sensitivity_ledger_csv": str(out_blame),
            "polyglot_other_java_blame_sensitivity_ledger_sha256": compute_sha256(out_blame),
            "polyglot_verified_case_studies_csv": str(out_vig),
            "polyglot_verified_case_studies_sha256": compute_sha256(out_vig),
        },
    }

    out_json = resolved.results_dir / "polyglot_sensitivity_and_tooling_summary.json"
    with out_json.open("w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, allow_nan=False)

    for mname, mres in cox_models.items():
        log.info(
            "  [Cox] %-48s | n=%d | ev=%d | clusters=%d | conv=%s | partial_ll=%.3f",
            mname,
            mres.get("n_obs", 0),
            mres.get("n_events", 0),
            mres.get("n_clusters", 0),
            mres.get("converged", False),
            float(mres.get("partial_ll", 0.0)),
        )
    for t_blk in tier_ex:
        log.info(
            "  [NQ-07 Clean ManagedOO ExclHmis Tier %d] repos=%d | agent_szz=%.2f%% (n=%d, surv30=%s%%) | human_szz=%.2f%% (n=%d, surv30=%s%%)",
            t_blk["guardrail_tier"],
            t_blk["n_repos"],
            t_blk["agent_szz_30d_pct"],
            t_blk["agent_n"],
            t_blk["agent_file_survival_30d_mean_pct"],
            t_blk["human_szz_30d_pct"],
            t_blk["human_n"],
            t_blk["human_file_survival_30d_mean_pct"],
        )
    for sh_lbl, sh_res in shield_adoption_did.get("results_by_shield", {}).items():
        log.info(
            "  [DiD] %-18s | switchers=%d | pre=%s/%s (%s%%) | post=%s/%s (%s%%)",
            sh_lbl,
            sh_res.get("n_switcher_repos", 0),
            sh_res.get("pre_k", 0),
            sh_res.get("pre_n", 0),
            sh_res.get("pre_szz_30d_pct", "n/a"),
            sh_res.get("post_k", 0),
            sh_res.get("post_n", 0),
            sh_res.get("post_szz_30d_pct", "n/a"),
        )
    log.info(
        "  [Other_Java Blame] strategy=%s | distinct_repos=%d | dist=%s",
        other_java_comp["sampling_strategy"],
        other_java_comp["n_distinct_repos"],
        other_java_comp["other_java_repo_distribution"],
    )
    for st_name, st_blk in java_architecture_deepdive.get("stratification", {}).items():
        pm = st_blk.get("paired_metrics", {})
        log.info(
            "  [Java DeepDive] %-35s | repos=%d | hu=%.2f%% (n=%d) | ag=%.2f%% (n=%d) | cox_hr=%s (p=%s)",
            st_name,
            pm.get("matched_strata", 0),
            pm.get("arm1_pct", 0.0),
            pm.get("arm1_n", 0),
            pm.get("arm2_pct", 0.0),
            pm.get("arm2_n", 0),
            pm.get("strat_cox_hr", ""),
            pm.get("strat_cox_p", ""),
        )
    top3_pm = (
        java_architecture_deepdive.get("leave_top_enterprise_out", {})
        .get("Java_Excl_hmislk_Top3", {})
        .get("paired_metrics", {})
    )
    log.info(
        "  [Java Top3-Out] repos=%d | hu=%.2f%% (n=%d) | ag=%.2f%% (n=%d) | cox_hr=%s (p=%s)",
        top3_pm.get("matched_strata", 0),
        top3_pm.get("arm1_pct", 0.0),
        top3_pm.get("arm1_n", 0),
        top3_pm.get("arm2_pct", 0.0),
        top3_pm.get("arm2_n", 0),
        top3_pm.get("strat_cox_hr", ""),
        top3_pm.get("strat_cox_p", ""),
    )
    for out_key, out_p in (
        ("sensitivity_csv", out_sens),
        ("component_cox_csv", out_cox),
        ("other_java_blame_csv", out_blame),
        ("verified_case_studies_csv", out_vig),
        ("summary_json", out_json),
    ):
        log.info("[OUTPUT] %-25s | path=%s | sha256=%s", out_key, out_p, compute_sha256(out_p)[:16])

    log.info(
        "M06 complete in %.2fs | clean=%d/%d | sens_rows=%d | cox_rows=%d | other_java_blame=%d (repos=%d, prox5=%.2f%% vs hmis=%.2f%% vs hu=%.2f%%) | vignettes=%d | json_sha=%s",
        elapsed_s,
        len(u30_clean_rows),
        len(u30_all_rows),
        len(sens_rows),
        len(cox_log_rows),
        other_java_comp["other_java_coding_agent"]["n_audited"],
        other_java_comp["n_distinct_repos"],
        other_java_comp["other_java_coding_agent"]["proximity_5_hit_pct"],
        other_java_comp["m03b_hmislk_hmis_coding_agent"]["proximity_5_hit_pct"],
        other_java_comp["m03b_java_human_engineer"]["proximity_5_hit_pct"],
        len(vignettes),
        compute_sha256(out_json)[:16],
    )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(
        description="M06: Clean-Cohort Sensitivity, Component/PIT/DiD Cox & Other-Java Blame Sensitivity",
    )
    parser.add_argument("--workers", type=int, default=8, help="Thread count for bounded git blame (default: 8).")
    args = parser.parse_args()
    run_m06(workers=max(1, args.workers))


if __name__ == "__main__":
    main()
