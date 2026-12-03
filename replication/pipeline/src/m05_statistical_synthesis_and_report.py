#!/usr/bin/env python3
"""
Module m05: Polyglot Modernization Statistical Synthesis & Gap-Closure Report
============================================================================
Ingests the deduplicated paired bare-git SZZ ledger (`polyglot_szz_pr_ledger.csv`)
and upstream JSON summaries (`m00`–`m04`), enforces strict `uncensored_30d == 1`
censoring hygiene, and computes:

  1. RQ1 Paired Intra-Repository Mantel-Haenszel (`Java`, `C#`, `Go`, `Rust`)
     across `All_Paired`, `Cold_Files_Only`, and `Target_Ext_Verified` with
     `>= 1` per-arm primary pairing and `>= 3` per-arm sensitivity, 14d & 30d
     SZZ + turnover, Wilson 95% CIs, two-proportion Z-tests, and achieved power.
  2. RQ2 Bugfix Mechanism Decomposition synthesis (`Framework_DI_ORM_Config`,
     `Nullability_Option_Boundary`, `Concurrency_Async_Lifetime`,
     `Boundary_Import_Type_Contract`, `Pure_Domain_Logic`).
  3. RQ3 / G-03 Compensatory Deterministic Shield contrasts (`High_Shield` vs.
     `Low_Shield` within `Java`, `C#`, and pooled `Managed_OO`, plus
     `High_Shield + Has_Cold_Test` vs. `Rust` parity).
  4. RQ4 / G-05 Test Adaptedness (`AgenticPRs`), post-review force-push, and
     `AgenticFlict` cross-file conflict synthesis.
  5. Six Repository Fixed-Effects Logistic Regressions (`FE_Logit_Java`,
     `FE_Logit_CSharp`, `FE_Logit_Go`, `FE_Logit_Rust`,
     `FE_Logit_Pooled_Polyglot_Regime`, `FE_Logit_ManagedOO_Shield_Interaction`).
  6. Unified Benjamini-Hochberg FDR (`bh_fdr_q`) across all hypothesis p-values
     and Gap Closure Audit (`G-01`–`G-05`).

Outputs:
  - results/data_tables/polyglot_mh_and_power_summary.csv
  - results/data_tables/polyglot_fixed_effects_regression_log.csv
  - results/polyglot_statistical_synthesis.json
  - results/POLYGLOT_MODERNIZATION_REPORT.md
"""

from __future__ import annotations

import csv
import datetime
import json
import math
import sys
import tomllib
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np

_POLYGLOT_ROOT = Path(__file__).resolve().parents[1]
if str(_POLYGLOT_ROOT) in sys.path:
    sys.path.remove(str(_POLYGLOT_ROOT))
sys.path.insert(0, str(_POLYGLOT_ROOT))

from config.guardrail_signatures import LANGUAGE_TO_REGIME, TARGET_LANGUAGES
from config.paths import PolyglotPathConfig, get_polyglot_paths
from src.utils.attrition_utils import make_attrition_record
from src.utils.stats_helpers import (
    bh_fdr,
    compute_sha256,
    fisher_exact_2x2,
    fit_fixed_effects_logistic_regression,
    mantel_haenszel_2x2,
    setup_verbose_logger,
    two_prop_z_test,
    wilson_ci,
    write_csv_strict,
    yaml_frontmatter,
)

DEFAULT_MANIFEST_TARGETS: dict[str, int] = {
    "min_shared_repos_per_language": 15,
    "min_paired_human_prs_per_language": 250,
    "min_paired_agent_prs_per_language": 250,
    "min_agentic_prs_tq_szz": 400,
    "min_stars_curated": 100,
}

NON_APPLICATION_DOCS_REPOS: frozenset[str] = frozenset(
    {
        "dotnet/dotnet-api-docs",
        "microsoft/generative-ai-for-beginners-dotnet",
    }
)

AGENT_FAMILY_COLUMNS: tuple[str, ...] = (
    "is_codex",
    "is_copilot",
    "is_devin",
    "is_cursor",
    "is_claude_code",
)

FE_MODEL_SPECS: list[tuple[str, str, list[str]]] = [
    (
        "FE_Logit_Java",
        "Java",
        [
            "is_coding_agent",
            "log_churn",
            "log1p_files_changed",
            "log1p_pre_pr_30d_hotspot_fixes",
            "has_test_files",
        ],
    ),
    (
        "FE_Logit_CSharp",
        "C#",
        [
            "is_coding_agent",
            "log_churn",
            "log1p_files_changed",
            "log1p_pre_pr_30d_hotspot_fixes",
            "has_test_files",
        ],
    ),
    (
        "FE_Logit_Go",
        "Go",
        [
            "is_coding_agent",
            "log_churn",
            "log1p_files_changed",
            "log1p_pre_pr_30d_hotspot_fixes",
            "has_test_files",
        ],
    ),
    (
        "FE_Logit_Rust",
        "Rust",
        [
            "is_coding_agent",
            "log_churn",
            "log1p_files_changed",
            "log1p_pre_pr_30d_hotspot_fixes",
            "has_test_files",
        ],
    ),
    (
        "FE_Logit_Pooled_Polyglot_Regime",
        "Pooled_Target",
        [
            "is_coding_agent",
            "agent_x_Managed_OO",
            "log_churn",
            "log1p_files_changed",
            "log1p_pre_pr_30d_hotspot_fixes",
            "has_test_files",
        ],
    ),
    (
        "FE_Logit_ManagedOO_Shield_Interaction",
        "Managed_OO",
        [
            "is_coding_agent",
            "agent_x_strict_shield",
            "has_test_files",
            "log_churn",
            "log1p_files_changed",
            "log1p_pre_pr_30d_hotspot_fixes",
        ],
    ),
]

MH_CSV_FIELDS = [
    "analysis_family",
    "hypothesis_id",
    "language_or_regime",
    "stratum_filter",
    "outcome_metric",
    "min_prs_per_arm",
    "matched_strata",
    "arm1_label",
    "arm1_k",
    "arm1_n",
    "arm1_pct",
    "arm1_ci95_low_pct",
    "arm1_ci95_high_pct",
    "arm2_label",
    "arm2_k",
    "arm2_n",
    "arm2_pct",
    "arm2_ci95_low_pct",
    "arm2_ci95_high_pct",
    "diff_pp",
    "relative_shift_pct",
    "or_mh",
    "or_mh_ci95_low",
    "or_mh_ci95_high",
    "cmh_chi2",
    "mh_p_value",
    "z_stat",
    "z_p_value",
    "fisher_p_value",
    "cohens_h",
    "achieved_power_pct",
    "n_per_arm_for_80pct_power",
    "n_per_arm_for_90pct_power",
    "power_status",
    "p_value",
    "bh_fdr_q",
    "arm1_turnover_14d_mean_pct",
    "arm2_turnover_14d_mean_pct",
    "arm1_turnover_30d_mean_pct",
    "arm2_turnover_30d_mean_pct",
    "arm1_revert_pct",
    "arm2_revert_pct",
]

FE_CSV_FIELDS = [
    "model_name",
    "cohort_scope",
    "outcome",
    "n_obs",
    "n_events",
    "event_rate_pct",
    "n_repo_fixed_effects",
    "n_clusters",
    "converged",
    "log_likelihood",
    "ll_null",
    "mcfadden_r2",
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
    "odds_ratio",
    "or_ci95_low",
    "or_ci95_high",
]

COX_CSV_FIELDS = [
    "model_name",
    "cohort_scope",
    "stratified_by",
    "outcome",
    "n_obs",
    "n_events",
    "event_rate_pct",
    "n_repo_strata",
    "n_clusters",
    "converged",
    "partial_ll",
    "partial_ll_null",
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

# Repo-invariant covariates (`regime_Managed_OO`, static `has_strict_shield`) cannot be identified
# inside repo-stratified risk sets, so within-repo stratified models test interactions while
# cross-repo models use Between-Within (Mundlak) controls and repo-clustered SEs.
COX_MODEL_SPECS: list[tuple[str, str, bool, list[str]]] = [
    (
        "CoxPH_Java",
        "Java",
        True,
        [
            "is_coding_agent",
            "log_churn",
            "log1p_files_changed",
            "log1p_pre_pr_30d_hotspot_fixes",
            "has_test_files",
        ],
    ),
    (
        "CoxPH_CSharp",
        "C#",
        True,
        [
            "is_coding_agent",
            "log_churn",
            "log1p_files_changed",
            "log1p_pre_pr_30d_hotspot_fixes",
            "has_test_files",
        ],
    ),
    (
        "CoxPH_Go",
        "Go",
        True,
        [
            "is_coding_agent",
            "log_churn",
            "log1p_files_changed",
            "log1p_pre_pr_30d_hotspot_fixes",
            "has_test_files",
        ],
    ),
    (
        "CoxPH_Rust",
        "Rust",
        True,
        [
            "is_coding_agent",
            "log_churn",
            "log1p_files_changed",
            "log1p_pre_pr_30d_hotspot_fixes",
            "has_test_files",
        ],
    ),
    (
        "CoxPH_Pooled_WithinRepo_Interaction",
        "Pooled_Target",
        True,
        [
            "is_coding_agent",
            "agent_x_Managed_OO",
            "log_churn",
            "log1p_files_changed",
            "log1p_pre_pr_30d_hotspot_fixes",
            "has_test_files",
        ],
    ),
    (
        "CoxPH_Pooled_Regime_Shield",
        "Pooled_Target",
        False,
        [
            "is_coding_agent",
            "regime_Managed_OO",
            "agent_x_Managed_OO",
            "log_churn",
            "log1p_files_changed",
            "log1p_pre_pr_30d_hotspot_fixes",
            "has_test_files",
            "has_strict_shield",
            "repo_mean_is_coding_agent",
            "repo_mean_agent_x_Managed_OO",
            "repo_mean_log_churn",
            "repo_mean_log1p_files_changed",
            "repo_mean_hotspot_30d",
            "repo_mean_has_test_files",
        ],
    ),
    (
        "CoxPH_ManagedOO_Shield_Interaction",
        "Managed_OO",
        False,
        [
            "is_coding_agent",
            "has_strict_shield",
            "agent_x_strict_shield",
            "has_test_files",
            "log_churn",
            "log1p_files_changed",
            "log1p_pre_pr_30d_hotspot_fixes",
        ],
    ),
]


def _get_feature_val(row: dict[str, Any], col: str) -> float:
    """Resolve regular numeric covariates and dynamic `q_<YYYYQn>` quarter indicators."""
    if col.startswith("q_"):
        return 1.0 if row.get("merged_quarter") == col[2:] else 0.0
    return float(row.get(col, 0.0))


def _attach_repo_means(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return shallow copies augmented with Mundlak repository cluster means for hybrid Cox."""
    if not rows:
        return []
    by_repo: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        by_repo[r["repo_full_name"]].append(r)

    mean_specs = (
        ("is_coding_agent", "repo_mean_is_coding_agent"),
        ("agent_x_Managed_OO", "repo_mean_agent_x_Managed_OO"),
        ("log_churn", "repo_mean_log_churn"),
        ("log1p_files_changed", "repo_mean_log1p_files_changed"),
        ("log1p_pre_pr_30d_hotspot_fixes", "repo_mean_hotspot_30d"),
        ("has_test_files", "repo_mean_has_test_files"),
    )
    repo_means_by_name: dict[str, dict[str, float]] = {}
    for rp, rlist in by_repo.items():
        n_r = float(len(rlist))
        repo_means_by_name[rp] = {
            dst_k: sum(float(x.get(src_k, 0.0)) for x in rlist) / n_r
            for src_k, dst_k in mean_specs
        }
    ordered: list[dict[str, Any]] = []
    for r in rows:
        copy_r = dict(r)
        copy_r.update(repo_means_by_name[r["repo_full_name"]])
        ordered.append(copy_r)
    return ordered


def _select_active_covariates(
    sub: list[dict[str, Any]],
    base_covs: list[str],
    *,
    within_repo_only: bool,
    allow_pit_shield: bool = False,
    min_indicator_count: int = 15,
) -> list[str]:
    """
    Assemble non-collinear covariates for an estimation cohort, automatically guarding
    against zero-variance or repo-invariant predictors in within-repo models and adding
    active optional covariates, agent-family indicators, and calendar quarter dummies.
    """
    if not sub:
        return list(base_covs)

    if within_repo_only:
        by_repo: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for r in sub:
            by_repo[r["repo_full_name"]].append(r)
        active_by_repo = {
            rp: rlist
            for rp, rlist in by_repo.items()
            if len(rlist) >= 2 and len({int(r["szz_bugfix_30d"]) for r in rlist}) == 2
        }
        active = [r for rlist in active_by_repo.values() for r in rlist]
        if not active:
            active = sub
            active_by_repo = by_repo
    else:
        active = sub
        active_by_repo = {}

    def _varies(col_name: str) -> bool:
        vals = [_get_feature_val(r, col_name) for r in active]
        if not vals or (max(vals) - min(vals)) <= 1e-9:
            return False
        if within_repo_only:
            return any(
                len({round(_get_feature_val(r, col_name), 9) for r in rlist}) > 1
                for rlist in active_by_repo.values()
            )
        return True

    covs = [c for c in base_covs if _varies(c)]

    if allow_pit_shield and any(r.get("has_pit_shield_col") for r in active):
        if "pit_has_strict_shield" not in covs and _varies("pit_has_strict_shield"):
            # Require >=2 switching strata with >=10 minor-state PRs to avoid single-PR separation
            sw_repos = 0
            sw_minor_obs = 0
            sw_pool = active_by_repo.values() if within_repo_only else [active]
            for rlist in sw_pool:
                c0 = sum(1 for r in rlist if _get_feature_val(r, "pit_has_strict_shield") == 0.0)
                c1 = sum(1 for r in rlist if _get_feature_val(r, "pit_has_strict_shield") == 1.0)
                if c0 > 0 and c1 > 0:
                    sw_repos += 1
                    sw_minor_obs += min(c0, c1)
            if (not within_repo_only or sw_repos >= 2) and sw_minor_obs >= 10:
                covs.append("pit_has_strict_shield")

    for opt_col in ("log1p_cross_package_touch_count", "log1p_pre_pr_90d_distinct_authors"):
        if opt_col not in covs and _varies(opt_col):
            covs.append(opt_col)

    n_agent_active = sum(1 for r in active if int(r.get("is_coding_agent", 0)) == 1)
    assigned_agent_fam = 0
    for fam_col in AGENT_FAMILY_COLUMNS:
        cnt = sum(1 for r in active if _get_feature_val(r, fam_col) == 1.0)
        if (
            cnt >= min_indicator_count
            and (n_agent_active - assigned_agent_fam - cnt) >= min_indicator_count
            and _varies(fam_col)
        ):
            covs.append(fam_col)
            assigned_agent_fam += cnt

    quarters_ge_2025q2 = sorted(
        {
            str(r.get("merged_quarter") or "")
            for r in active
            if str(r.get("merged_quarter") or "") >= "2025Q2"
        }
    )
    if quarters_ge_2025q2:
        n_ref_q = sum(
            1
            for r in active
            if str(r.get("merged_quarter") or "") and str(r.get("merged_quarter") or "") < "2025Q2"
        )
        candidate_qs = quarters_ge_2025q2 if n_ref_q >= min_indicator_count else quarters_ge_2025q2[1:]
        for q_str in candidate_qs:
            q_col = f"q_{q_str}"
            cnt = sum(1 for r in active if r.get("merged_quarter") == q_str)
            if cnt >= min_indicator_count and cnt < len(active) and _varies(q_col):
                covs.append(q_col)

    return covs


def _run_cox_ph_models(
    rows: list[dict[str, Any]],
    tables_dir: Path,
    log: Any,
) -> dict[str, Any]:
    """Fit 30-day time-to-SZZ-fix Cox PH models with Lin-Wei repo-clustered SEs."""
    from src.utils.stats_helpers import fit_cox_ph_mle

    target_obs: list[dict[str, Any]] = []
    for r in rows:
        if r["target_language"] in TARGET_LANGUAGES:
            copy_r = dict(r)
            copy_r["has_strict_shield"] = r.get("effective_shield", r["has_strict_shield"])
            target_obs.append(copy_r)
    obs_hybrid = _attach_repo_means(target_obs)

    cox_models: dict[str, Any] = {}
    csv_rows: list[dict[str, Any]] = []
    all_pvals: list[tuple[str, int, float]] = []

    for model_name, scope_label, use_strata, base_covs in COX_MODEL_SPECS:
        pool_src = obs_hybrid if model_name == "CoxPH_Pooled_Regime_Shield" else target_obs
        if scope_label == "Pooled_Target":
            sub = pool_src
        elif scope_label == "Managed_OO":
            sub = [o for o in pool_src if o["regime_Managed_OO"] == 1]
        else:
            sub = [o for o in pool_src if o["target_language"] == scope_label]

        allow_pit = model_name == "CoxPH_Pooled_WithinRepo_Interaction"
        cov_names = _select_active_covariates(
            sub,
            base_covs,
            within_repo_only=use_strata,
            allow_pit_shield=allow_pit,
        )
        times_arr = np.asarray([o["t_30d"] for o in sub], dtype=np.float64)
        events_arr = np.asarray([o["szz_bugfix_30d"] for o in sub], dtype=np.int64)
        X_mat = (
            np.asarray(
                [[_get_feature_val(o, c) for c in cov_names] for o in sub],
                dtype=np.float64,
            )
            if sub and cov_names
            else np.empty((0, len(cov_names)), dtype=np.float64)
        )
        repo_ids = [o["repo_full_name"] for o in sub]
        repo_strata = repo_ids if use_strata else None

        fit = fit_cox_ph_mle(
            times=times_arr,
            events=events_arr,
            X=X_mat,
            feature_names=cov_names,
            ridge_eps=1e-4,
            strata=repo_strata,
            cluster_ids=repo_ids,
        )
        fit["cohort_scope"] = scope_label
        fit["stratified_by"] = "repo_full_name" if use_strata else "none_pooled_hybrid"
        fit["outcome"] = "time_to_szz_bugfix_30d"
        fit["event_rate_pct"] = (
            round(100.0 * fit["n_events"] / max(1, fit["n_obs"]), 2) if fit.get("n_obs") else 0.0
        )
        cox_models[model_name] = fit

        for idx, c in enumerate(fit.get("coefficients", [])):
            all_pvals.append((model_name, idx, float(c["p_value"])))

        log.info(
            "Cox PH [%s | strata=%s]: n_obs=%d, events=%d (%.2f%%), repo_strata=%d, clusters=%d, converged=%s, lr_chi2=%.2f",
            model_name,
            fit["stratified_by"],
            fit.get("n_obs", 0),
            fit.get("n_events", 0),
            fit["event_rate_pct"],
            fit.get("n_strata", 0),
            fit.get("n_clusters", 0),
            fit.get("converged", False),
            fit.get("lr_chi2", 0.0),
        )

    if all_pvals:
        q_vals = bh_fdr([item[2] for item in all_pvals])
        for (mname, cidx, _), q in zip(all_pvals, q_vals):
            cox_models[mname]["coefficients"][cidx]["bh_fdr_q"] = float(q)

    for model_name, _, _, _ in COX_MODEL_SPECS:
        fit = cox_models[model_name]
        for c in fit.get("coefficients", []):
            csv_rows.append(
                {
                    "model_name": model_name,
                    "cohort_scope": fit["cohort_scope"],
                    "stratified_by": fit["stratified_by"],
                    "outcome": fit["outcome"],
                    "n_obs": fit.get("n_obs", 0),
                    "n_events": fit.get("n_events", 0),
                    "event_rate_pct": fit["event_rate_pct"],
                    "n_repo_strata": fit.get("n_strata", 0),
                    "n_clusters": fit.get("n_clusters", c.get("n_clusters", 0)),
                    "converged": fit.get("converged", False),
                    "partial_ll": fit.get("partial_ll", 0.0),
                    "partial_ll_null": fit.get("partial_ll_null", 0.0),
                    "lr_chi2": fit.get("lr_chi2", 0.0),
                    "lr_p_value": fit.get("lr_p_value", 1.0),
                    "feature": c["feature"],
                    "coef": c["coef"],
                    "se": c["se"],
                    "naive_se": c.get("naive_se", c["se"]),
                    "z_stat": c["z_stat"],
                    "p_value": c["p_value"],
                    "naive_p_value": c.get("naive_p_value", c["p_value"]),
                    "t_df_p_value": c.get("t_df_p_value", ""),
                    "bh_fdr_q": c.get("bh_fdr_q", ""),
                    "hazard_ratio": c["hazard_ratio"],
                    "hr_ci95_low": c["hr_ci95_low"],
                    "hr_ci95_high": c["hr_ci95_high"],
                }
            )

    cox_csv_path = tables_dir / "polyglot_cox_ph_regression_log.csv"
    write_csv_strict(cox_csv_path, COX_CSV_FIELDS, csv_rows)
    log.info("Exported %s (%d rows, sha256=%s)", cox_csv_path, len(csv_rows), compute_sha256(cox_csv_path))
    return cox_models


def _run_cox_ph_models_from_ledger(
    ledger_path: Path,
    tables_dir: Path,
    log: Any,
) -> dict[str, Any]:
    """Read SZZ PR ledger, enforce Clean Primary Cohort hygiene, and fit Cox PH models."""
    with ledger_path.open("r", encoding="utf-8", newline="") as f:
        raw_rows = list(csv.DictReader(f))
    rows, _ = _normalize_ledger_rows(raw_rows)
    return _run_cox_ph_models(rows, tables_dir, log)


def _render_cox_and_blame_sections(
    cox_models: dict[str, Any],
    blame_summary: dict[str, Any],
) -> str:
    """Render Markdown sections for Multivariable Cox PH survival & Bounded git-blame calibration."""
    lines: list[str] = [
        "---",
        "",
        "## 8. Multivariable Cox Proportional Hazards Models (`30d` Time-to-SZZ-Fix)",
        "",
        "Each per-language and within-repo interaction Cox model stratifies baseline hazards $h_{0,r}(t)$ strictly by `repo_full_name`; `CoxPH_Pooled_Regime_Shield` estimates Between-Within (Mundlak) regime and shield hazard ratios across repositories. All standard errors and p-values use Lin–Wei (1989) repository-clustered sandwich variance with $G/(G-1)$ finite-cluster adjustment.",
        "",
        "| Model | Stratification | N Obs | Events | Strata | Clusters | Converged | `is_coding_agent` HR | Agent 95% CI | `hotspot` HR | `has_test_files` HR | Interaction / Shield HR |",
        "| :--- | :--- | ---: | ---: | ---: | ---: | :---: | ---: | :---: | ---: | ---: | ---: |",
    ]
    for model_name, _, _, _ in COX_MODEL_SPECS:
        fit = cox_models.get(model_name, {})
        cmap = {c["feature"]: c for c in fit.get("coefficients", [])}
        ag = cmap.get("is_coding_agent")
        hs = cmap.get("log1p_pre_pr_30d_hotspot_fixes")
        tf = cmap.get("has_test_files")
        inter = (
            cmap.get("agent_x_Managed_OO")
            or cmap.get("agent_x_strict_shield")
            or cmap.get("pit_has_strict_shield")
            or cmap.get("has_strict_shield")
        )
        ag_hr = f"{ag['hazard_ratio']:.3f} (`{_fmt_p(ag['p_value'])}`)" if ag else "N/A"
        ag_ci = f"[{ag['hr_ci95_low']:.3f}, {ag['hr_ci95_high']:.3f}]" if ag else "N/A"
        hs_hr = f"{hs['hazard_ratio']:.3f} (`{_fmt_p(hs['p_value'])}`)" if hs else "N/A"
        tf_hr = f"{tf['hazard_ratio']:.3f} (`{_fmt_p(tf['p_value'])}`)" if tf else "N/A"
        in_hr = f"`{inter['feature']}` {inter['hazard_ratio']:.3f} (`{_fmt_p(inter['p_value'])}`)" if inter else "—"
        lines.append(
            f"| `{model_name}` | `{fit.get('stratified_by', 'N/A')}` | {fit.get('n_obs', 0)} | {fit.get('n_events', 0)} | "
            f"{fit.get('n_strata', 0)} | {fit.get('n_clusters', 0)} | {'Yes' if fit.get('converged') else 'No'} | {ag_hr} | {ag_ci} | {hs_hr} | {tf_hr} | {in_hr} |"
        )

    lines.extend([
        "",
        "## 9. Bounded Line-Level `git blame` SZZ Calibration (`--first-parent --since=<merged_dt - 14d>`)",
        "",
    ])
    overall = blame_summary.get("overall") if isinstance(blame_summary, dict) else None
    if overall and overall.get("n_audited", 0) > 0:
        lines.extend([
            f"Overall audited non-revert SZZ+ PRs across 8 `language x author_origin` cells: **N = {overall['n_audited']}** | Strict Line Hit = **{overall['strict_hit_pct']:.2f}%** (`{overall['strict_hit_k']}/{overall['n_audited']}`) | Strict + +/-5-Line Proximity = **{overall['proximity_5_hit_pct']:.2f}%** (`{overall['proximity_5_hit_k']}/{overall['n_audited']}`) | File-Only False Positive = **{overall['file_only_fp_pct']:.2f}%**.",
            "",
            "| Language | N Audited | Strict Line Hit | Strict 95% CI | +/-5-Line Proximity | Prox 95% CI | File-Only FP Rate | Agent vs. Human Prox5 (`diff pp`, `p`) |",
            "| :--- | ---: | ---: | :---: | ---: | :---: | ---: | :---: |",
        ])
        by_lang = blame_summary.get("by_language") or {}
        avh = blame_summary.get("agent_vs_human_by_language") or {}
        for lang in ("Java", "C#", "Go", "Rust"):
            st = by_lang.get(lang, {})
            cmp_st = avh.get(lang, {})
            n_au = st.get("n_audited", 0)
            lines.append(
                f"| `{lang}` | {n_au} | {st.get('strict_hit_pct', 0.0):.2f}% | "
                f"[{st.get('strict_ci95_low_pct', 0.0):.1f}, {st.get('strict_ci95_high_pct', 0.0):.1f}]% | "
                f"{st.get('proximity_5_hit_pct', 0.0):.2f}% | "
                f"[{st.get('proximity_5_ci95_low_pct', 0.0):.1f}, {st.get('proximity_5_ci95_high_pct', 0.0):.1f}]% | "
                f"{st.get('file_only_fp_pct', 0.0):.2f}% | "
                f"{cmp_st.get('agent_proximity_5_pct', 0.0):.1f}% vs {cmp_st.get('human_proximity_5_pct', 0.0):.1f}% (`{cmp_st.get('prox_diff_pp', 0.0):+.2f} pp`, `p={_fmt_p(cmp_st.get('prox_z_p_value'))}`) |"
            )
    else:
        lines.append("> `polyglot_line_blame_calibration_summary.json` not yet populated; run `m03b_polyglot_line_blame_calibration.py` before `m05`.")
    return "\n".join(lines)


def _to_int(val: Any, default: int = 0) -> int:
    """Parse integer/boolean-like CSV cells deterministically without failing on strings."""
    if val is None:
        return default
    if isinstance(val, bool):
        return 1 if val else 0
    if isinstance(val, (int, np.integer)):
        return int(val)
    if isinstance(val, (float, np.floating)):
        if math.isnan(float(val)) or math.isinf(float(val)):
            return default
        return int(round(float(val)))
    s = str(val).strip()
    if not s:
        return default
    low = s.lower()
    if low in {"true", "yes", "y"}:
        return 1
    if low in {"false", "no", "n", "nan", "none", "null"}:
        return 0
    try:
        return int(float(s))
    except ValueError:
        return default


def _to_float(val: Any, default: float | None = None) -> float | None:
    """Parse finite floating-point numbers from CSV/JSON fields."""
    if val is None:
        return default
    if isinstance(val, bool):
        return 1.0 if val else 0.0
    if isinstance(val, (int, float, np.integer, np.floating)):
        fval = float(val)
        return fval if math.isfinite(fval) else default
    s = str(val).strip()
    if not s or s.lower() in {"nan", "none", "null", "inf", "-inf"}:
        return default
    try:
        fval = float(s)
        return fval if math.isfinite(fval) else default
    except ValueError:
        return default


def _sanitize_json(obj: Any) -> Any:
    """Recursively convert numpy types and replace any NaN/Inf with None for strict JSON."""
    if obj is None or isinstance(obj, (bool, str)):
        return obj
    if isinstance(obj, (int, np.integer)):
        return int(obj)
    if isinstance(obj, (float, np.floating)):
        fval = float(obj)
        return fval if math.isfinite(fval) else None
    if isinstance(obj, Path):
        return str(obj)
    if isinstance(obj, dict):
        return {str(k): _sanitize_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_sanitize_json(v) for v in obj]
    return str(obj)


def _fmt_p(p_val: float | None) -> str:
    if p_val is None or not math.isfinite(p_val):
        return "N/A"
    if p_val < 1e-4:
        return f"{p_val:.2e}"
    return f"{p_val:.4f}"


def _fmt_num(val: float | None, decimals: int = 2, suffix: str = "") -> str:
    if val is None or not math.isfinite(val):
        return "N/A"
    return f"{val:.{decimals}f}{suffix}"


def _load_manifest_targets(manifest_path: Path, log: Any) -> dict[str, int]:
    targets = dict(DEFAULT_MANIFEST_TARGETS)
    if not manifest_path.exists():
        log.warning("Manifest file missing at %s; using default targets.", manifest_path)
        return targets
    sha = compute_sha256(manifest_path)
    with manifest_path.open("rb") as f:
        data = tomllib.load(f)
    raw_targets = data.get("targets", {})
    for key in targets:
        if key in raw_targets:
            targets[key] = _to_int(raw_targets[key], targets[key])
    log.info(
        "Loaded manifest targets from %s (sha256=%s): %s",
        manifest_path,
        sha,
        targets,
    )
    return targets


def _load_json_with_provenance(path: Path, log: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    if not path.exists():
        log.warning("Upstream summary JSON not found (continuing gracefully): %s", path)
        return {}, {"path": str(path), "exists": False, "sha256": None, "bytes": 0}
    sha = compute_sha256(path)
    size_bytes = path.stat().st_size
    with path.open("r", encoding="utf-8") as f:
        payload = json.load(f)
    log.info(
        "Ingested JSON %s (bytes=%d, sha256=%s, top_keys=%s)",
        path,
        size_bytes,
        sha,
        list(payload.keys())[:12] if isinstance(payload, dict) else type(payload).__name__,
    )
    return payload, {"path": str(path), "exists": True, "sha256": sha, "bytes": size_bytes}


def _normalize_language(raw_lang: str) -> str:
    s = (raw_lang or "").strip()
    low = s.lower()
    if low == "java":
        return "Java"
    if low in {"c#", "csharp", "c_sharp", "dotnet", ".net"}:
        return "C#"
    if low in {"go", "golang"}:
        return "Go"
    if low in {"rust", "rs"}:
        return "Rust"
    return s or "Other"


def _normalize_cohort(row: dict[str, str]) -> str:
    raw = (row.get("author_origin") or row.get("cohort") or "").strip()
    low = raw.lower()
    if raw in {"Coding_Agent", "Human_Engineer"}:
        return raw
    if "agent" in low:
        return "Coding_Agent"
    if "human" in low:
        return "Human_Engineer"
    return "Coding_Agent" if _to_int(row.get("is_coding_agent"), 0) == 1 else "Human_Engineer"


def _extract_numeric_pct(row: dict[str, str], candidates: tuple[str, ...]) -> float | None:
    for col in candidates:
        if col in row and str(row[col]).strip() != "":
            val = _to_float(row[col])
            if val is not None:
                if not col.endswith("_pct") and 0.0 <= val <= 1.0:
                    return 100.0 * val
                return val
    return None


def _parse_quarter(raw_row: dict[str, str]) -> str:
    """Parse ISO timestamp (`merged_at` fallback `created_at`) to calendar quarter `YYYYQn`."""
    for col in ("merged_at", "created_at", "closed_at"):
        s = (raw_row.get(col) or "").strip()
        if len(s) >= 7 and s[:4].isdigit() and s[5:7].isdigit():
            month = int(s[5:7])
            if 1 <= month <= 12:
                return f"{s[:4]}Q{(month - 1) // 3 + 1}"
    return ""


def _normalize_ledger_rows(
    raw_rows: list[dict[str, str]],
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """
    Parse CSV rows, enforce Clean Primary Cohort hygiene:
      1. `uncensored_30d == 1`
      2. `src_files_count > 0` (exclude non-source / test-only PRs)
      3. Exclude bot accounts from `Human_Engineer` (`[bot]`, `maestro`, or `is_bot_baseline == 1`)
      4. Exclude non-application docs/tutorial repos (`NON_APPLICATION_DOCS_REPOS`)
    and derive regression, time-to-event, agent-family, and quarter indicators.
    """
    normalized: list[dict[str, Any]] = []
    censored_excluded = 0
    non_source_excluded = 0
    human_bot_excluded = 0
    docs_repo_excluded = 0
    non_target_lang = 0

    for raw in raw_rows:
        uncensored_30d = _to_int(raw.get("uncensored_30d"), 0)
        if uncensored_30d != 1:
            censored_excluded += 1
            continue

        if _to_int(raw.get("src_files_count"), 0) <= 0:
            non_source_excluded += 1
            continue

        cohort = _normalize_cohort(raw)
        agent_raw_low = (raw.get("agent_name") or "").strip().lower()
        if cohort == "Human_Engineer":
            is_bot_flag = _to_int(raw.get("is_bot_baseline"), 0) == 1
            if (
                "[bot]" in agent_raw_low
                or "maestro" in agent_raw_low
                or agent_raw_low == "dotnet-bot"
                or agent_raw_low.endswith("-bot")
                or is_bot_flag
            ):
                human_bot_excluded += 1
                continue

        repo_id = (raw.get("repo_full_name") or raw.get("repo_id") or raw.get("repo") or "").strip()
        if repo_id.lower() in NON_APPLICATION_DOCS_REPOS:
            docs_repo_excluded += 1
            continue

        lang = _normalize_language(
            raw.get("repo_language")
            or raw.get("target_language")
            or raw.get("language")
            or ""
        )
        if lang not in TARGET_LANGUAGES:
            non_target_lang += 1

        is_agent = 1 if cohort == "Coding_Agent" else 0

        szz_30d = 1 if _to_int(raw.get("szz_bugfix_30d"), 0) == 1 else 0
        szz_14d = 1 if _to_int(raw.get("szz_bugfix_14d"), 0) == 1 else 0
        uncensored_14d = (
            _to_int(raw.get("uncensored_14d"), 1)
            if "uncensored_14d" in raw and str(raw.get("uncensored_14d", "")).strip() != ""
            else 1
        )
        raw_days_fix = _to_float(raw.get("days_to_first_szz_fix"))
        if szz_30d == 1 and raw_days_fix is not None and raw_days_fix > 0.0:
            t_30d = min(30.0, max(0.0001, raw_days_fix))
        else:
            t_30d = 30.0

        hotspot_30d = max(0.0, _to_float(raw.get("pre_pr_30d_hotspot_fixes"), 0.0) or 0.0)
        pr_touches_target = _to_int(raw.get("pr_touches_target_lang"), 0)

        guardrail_tier = _to_int(raw.get("guardrail_tier"), 0)
        has_arch_fitness = _to_int(raw.get("has_arch_fitness_function"), 0)
        has_strict_warnings = _to_int(raw.get("has_strict_compiler_warnings"), 0)
        has_strict_shield = (
            1
            if (guardrail_tier >= 2 or has_arch_fitness == 1 or has_strict_warnings == 1)
            else 0
        )
        has_pit_shield_col = (
            "pit_has_strict_shield" in raw
            and str(raw.get("pit_has_strict_shield", "")).strip() != ""
        )
        pit_has_strict_shield = (
            1 if _to_int(raw.get("pit_has_strict_shield"), 0) == 1 else 0
        ) if has_pit_shield_col else has_strict_shield
        effective_shield = pit_has_strict_shield if has_pit_shield_col else has_strict_shield

        has_test_files = (
            1
            if (
                _to_int(raw.get("has_test_files"), 0) > 0
                or _to_int(raw.get("has_coauthored_tests"), 0) > 0
                or _to_int(raw.get("test_files_count"), 0) > 0
            )
            else 0
        )

        # Churn / files changed covariates
        log_churn = _to_float(raw.get("log_churn"))
        if log_churn is None:
            churn_raw = None
            for ccol in ("diff_churn", "diff_lines", "total_churn", "churn", "lines_changed"):
                if ccol in raw and str(raw.get(ccol, "")).strip() != "":
                    churn_raw = _to_float(raw.get(ccol))
                    if churn_raw is not None:
                        break
            if churn_raw is None:
                add_val = _to_float(raw.get("additions"), 0.0) or 0.0
                del_val = _to_float(raw.get("deletions"), 0.0) or 0.0
                churn_raw = add_val + del_val
            log_churn = math.log1p(max(0.0, churn_raw))

        log1p_files = _to_float(raw.get("log1p_files_changed"))
        if log1p_files is None:
            files_changed = max(0.0, _to_float(raw.get("files_changed"), 0.0) or 0.0)
            log1p_files = math.log1p(files_changed)

        log1p_hotspot = _to_float(raw.get("log1p_pre_pr_30d_hotspot_fixes"))
        if log1p_hotspot is None:
            log1p_hotspot = math.log1p(hotspot_30d)

        cross_pkg_raw = max(0.0, _to_float(raw.get("cross_package_touch_count", 0), 0.0) or 0.0)
        authors_90d_raw = max(0.0, _to_float(raw.get("pre_pr_90d_distinct_authors", 0), 0.0) or 0.0)
        log1p_cross_pkg = math.log1p(cross_pkg_raw)
        log1p_authors_90d = math.log1p(authors_90d_raw)

        regime = LANGUAGE_TO_REGIME.get(lang, raw.get("language_regime") or "Other")
        regime_managed_oo = 1 if (lang in {"Java", "C#"} or regime == "Managed_OO") else 0

        is_codex = 1 if (is_agent == 1 and "codex" in agent_raw_low) else 0
        is_copilot = 1 if (is_agent == 1 and "copilot" in agent_raw_low) else 0
        is_devin = 1 if (is_agent == 1 and "devin" in agent_raw_low) else 0
        is_cursor = 1 if (is_agent == 1 and "cursor" in agent_raw_low) else 0
        is_claude_code = 1 if (is_agent == 1 and "claude" in agent_raw_low) else 0
        merged_quarter = _parse_quarter(raw)

        turnover_14d = _extract_numeric_pct(
            raw,
            (
                "turnover_14d_pct",
                "all_commit_turnover_14d_pct",
                "file_turnover_14d_pct",
                "bugfix_turnover_14d_pct",
                "turnover_14d",
            ),
        )
        if turnover_14d is None:
            surv14 = _extract_numeric_pct(raw, ("file_survival_14d_pct",))
            if surv14 is not None:
                turnover_14d = round(max(0.0, 100.0 - surv14), 2)

        turnover_30d = _extract_numeric_pct(
            raw,
            (
                "turnover_30d_pct",
                "all_commit_turnover_30d_pct",
                "file_turnover_30d_pct",
                "bugfix_turnover_30d_pct",
                "turnover_30d",
            ),
        )
        if turnover_30d is None:
            surv30 = _extract_numeric_pct(
                raw,
                ("file_survival_30d_all_commits_pct", "file_survival_30d_pct"),
            )
            if surv30 is not None:
                turnover_30d = round(max(0.0, 100.0 - surv30), 2)
        is_reverted = None
        for rcol in ("is_reverted", "hard_revert", "reverted_30d", "szz_hard_revert"):
            if rcol in raw and str(raw[rcol]).strip() != "":
                is_reverted = 1 if _to_int(raw[rcol], 0) == 1 else 0
                break

        normalized.append(
            {
                "repo_full_name": repo_id,
                "pr_id": (raw.get("pr_id") or "").strip(),
                "pr_number": (raw.get("pr_number") or "").strip(),
                "target_language": lang,
                "language_regime": regime,
                "cohort": cohort,
                "is_coding_agent": is_agent,
                "uncensored_30d": 1,
                "uncensored_14d": uncensored_14d,
                "szz_bugfix_30d": szz_30d,
                "szz_bugfix_14d": szz_14d,
                "t_30d": t_30d,
                "pre_pr_30d_hotspot_fixes": hotspot_30d,
                "is_cold_file": 1 if hotspot_30d == 0.0 else 0,
                "pr_touches_target_lang": 1 if pr_touches_target == 1 else 0,
                "guardrail_tier": guardrail_tier,
                "has_arch_fitness_function": has_arch_fitness,
                "has_strict_compiler_warnings": has_strict_warnings,
                "has_strict_shield": has_strict_shield,
                "pit_has_strict_shield": pit_has_strict_shield,
                "has_pit_shield_col": has_pit_shield_col,
                "effective_shield": effective_shield,
                "has_test_files": has_test_files,
                "regime_Managed_OO": regime_managed_oo,
                "agent_x_Managed_OO": is_agent * regime_managed_oo,
                "agent_x_strict_shield": is_agent * effective_shield,
                "log_churn": log_churn,
                "log1p_files_changed": log1p_files,
                "log1p_pre_pr_30d_hotspot_fixes": log1p_hotspot,
                "log1p_cross_package_touch_count": log1p_cross_pkg,
                "log1p_pre_pr_90d_distinct_authors": log1p_authors_90d,
                "is_codex": is_codex,
                "is_copilot": is_copilot,
                "is_devin": is_devin,
                "is_cursor": is_cursor,
                "is_claude_code": is_claude_code,
                "merged_quarter": merged_quarter,
                "turnover_14d_pct": turnover_14d,
                "turnover_30d_pct": turnover_30d,
                "is_reverted": is_reverted,
            }
        )

    u30_raw = len(raw_rows) - censored_excluded
    u30_after_src = u30_raw - non_source_excluded
    u30_after_bots = u30_after_src - human_bot_excluded
    counts = {
        "raw_rows": len(raw_rows),
        "censored_30d_excluded": censored_excluded,
        "uncensored_30d_raw": u30_raw,
        "non_source_prs_excluded": non_source_excluded,
        "u30_after_src_filter": u30_after_src,
        "human_bot_baseline_excluded": human_bot_excluded,
        "u30_after_bot_filter": u30_after_bots,
        "docs_tutorial_repo_excluded": docs_repo_excluded,
        "uncensored_30d_retained": len(normalized),
        "non_target_language_rows": non_target_lang,
        "clean_target_language_rows": len(normalized) - non_target_lang,
    }
    return normalized, counts


def _summarize_arm_auxiliary(rows: list[dict[str, Any]]) -> dict[str, float | None]:
    t14 = [r["turnover_14d_pct"] for r in rows if r["turnover_14d_pct"] is not None]
    t30 = [r["turnover_30d_pct"] for r in rows if r["turnover_30d_pct"] is not None]
    rev = [r["is_reverted"] for r in rows if r["is_reverted"] is not None]
    return {
        "turnover_14d_mean_pct": round(sum(t14) / len(t14), 2) if t14 else None,
        "turnover_30d_mean_pct": round(sum(t30) / len(t30), 2) if t30 else None,
        "revert_pct": round(100.0 * sum(rev) / len(rev), 2) if rev else None,
    }


def _build_contrast_record(
    *,
    analysis_family: str,
    hypothesis_id: str,
    language_or_regime: str,
    stratum_filter: str,
    outcome_metric: str,
    min_prs_per_arm: int,
    arm1_label: str,
    arm1_k: int,
    arm1_n: int,
    arm2_label: str,
    arm2_k: int,
    arm2_n: int,
    mh_result: dict[str, Any] | None = None,
    arm1_aux: dict[str, float | None] | None = None,
    arm2_aux: dict[str, float | None] | None = None,
) -> dict[str, Any]:
    """Assemble a uniform statistical contrast row with Wilson CIs, Z-test, Fisher, and optional MH."""
    z_res = two_prop_z_test(arm1_k, arm1_n, arm2_k, arm2_n)
    f_p = fisher_exact_2x2(arm1_k, arm1_n, arm2_k, arm2_n)
    lo1, hi1 = wilson_ci(arm1_k, arm1_n)
    lo2, hi2 = wilson_ci(arm2_k, arm2_n)

    matched_strata = int(mh_result["matched_strata"]) if mh_result else 0
    mh_p = float(mh_result["p_value"]) if mh_result and matched_strata > 0 else None
    primary_p = mh_p if mh_p is not None else float(z_res["p_value"])

    a1_aux = arm1_aux or {}
    a2_aux = arm2_aux or {}

    return {
        "analysis_family": analysis_family,
        "hypothesis_id": hypothesis_id,
        "language_or_regime": language_or_regime,
        "stratum_filter": stratum_filter,
        "outcome_metric": outcome_metric,
        "min_prs_per_arm": min_prs_per_arm,
        "matched_strata": matched_strata,
        "arm1_label": arm1_label,
        "arm1_k": arm1_k,
        "arm1_n": arm1_n,
        "arm1_pct": z_res["p1_pct"],
        "arm1_ci95_low_pct": round(100.0 * lo1, 2),
        "arm1_ci95_high_pct": round(100.0 * hi1, 2),
        "arm2_label": arm2_label,
        "arm2_k": arm2_k,
        "arm2_n": arm2_n,
        "arm2_pct": z_res["p2_pct"],
        "arm2_ci95_low_pct": round(100.0 * lo2, 2),
        "arm2_ci95_high_pct": round(100.0 * hi2, 2),
        "diff_pp": z_res["diff_pp"],
        "relative_shift_pct": z_res["relative_shift_pct"],
        "or_mh": mh_result["or_mh"] if mh_result else None,
        "or_mh_ci95_low": mh_result["ci95_low"] if mh_result else None,
        "or_mh_ci95_high": mh_result["ci95_high"] if mh_result else None,
        "cmh_chi2": mh_result["cmh_chi2"] if mh_result else None,
        "mh_p_value": mh_p,
        "z_stat": z_res["z_stat"],
        "z_p_value": z_res["p_value"],
        "fisher_p_value": f_p,
        "cohens_h": z_res["cohens_h"],
        "achieved_power_pct": z_res["achieved_power_pct"],
        "n_per_arm_for_80pct_power": z_res["n_per_arm_for_80pct_power"],
        "n_per_arm_for_90pct_power": z_res["n_per_arm_for_90pct_power"],
        "power_status": z_res["power_status"],
        "p_value": primary_p,
        "bh_fdr_q": None,
        "arm1_turnover_14d_mean_pct": a1_aux.get("turnover_14d_mean_pct"),
        "arm2_turnover_14d_mean_pct": a2_aux.get("turnover_14d_mean_pct"),
        "arm1_turnover_30d_mean_pct": a1_aux.get("turnover_30d_mean_pct"),
        "arm2_turnover_30d_mean_pct": a2_aux.get("turnover_30d_mean_pct"),
        "arm1_revert_pct": a1_aux.get("revert_pct"),
        "arm2_revert_pct": a2_aux.get("revert_pct"),
    }


def _run_paired_mh_stratum(
    rows: list[dict[str, Any]],
    *,
    analysis_family: str,
    hypothesis_id: str,
    language_or_regime: str,
    stratum_filter: str,
    outcome_key: str,
    min_per_arm: int,
) -> dict[str, Any]:
    """Group rows by `repo_full_name`, retain shared repos meeting `min_per_arm`, and run MH + Z-test."""
    by_repo: dict[str, dict[str, list[dict[str, Any]]]] = defaultdict(
        lambda: {"Coding_Agent": [], "Human_Engineer": []}
    )
    for r in rows:
        if outcome_key == "szz_bugfix_14d" and r["uncensored_14d"] != 1:
            continue
        by_repo[r["repo_full_name"]][r["cohort"]].append(r)

    strata: list[tuple[int, int, int, int]] = []
    agent_rows: list[dict[str, Any]] = []
    human_rows: list[dict[str, Any]] = []

    for repo_name in sorted(by_repo):
        a_list = by_repo[repo_name]["Coding_Agent"]
        h_list = by_repo[repo_name]["Human_Engineer"]
        if len(a_list) >= min_per_arm and len(h_list) >= min_per_arm:
            a_k = sum(r[outcome_key] for r in a_list)
            a_n = len(a_list)
            h_k = sum(r[outcome_key] for r in h_list)
            h_n = len(h_list)
            strata.append((a_k, a_n - a_k, h_k, h_n - h_k))
            agent_rows.extend(a_list)
            human_rows.extend(h_list)

    mh = mantel_haenszel_2x2(strata)
    human_k = sum(r[outcome_key] for r in human_rows)
    agent_k = sum(r[outcome_key] for r in agent_rows)

    return _build_contrast_record(
        analysis_family=analysis_family,
        hypothesis_id=hypothesis_id,
        language_or_regime=language_or_regime,
        stratum_filter=stratum_filter,
        outcome_metric=outcome_key,
        min_prs_per_arm=min_per_arm,
        arm1_label="Human_Engineer",
        arm1_k=human_k,
        arm1_n=len(human_rows),
        arm2_label="Coding_Agent",
        arm2_k=agent_k,
        arm2_n=len(agent_rows),
        mh_result=mh,
        arm1_aux=_summarize_arm_auxiliary(human_rows),
        arm2_aux=_summarize_arm_auxiliary(agent_rows),
    )


def _compute_rq1_paired_mh(
    rows: list[dict[str, Any]],
    log: Any,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Compute RQ1 paired intra-repository MH models across all target languages and sensitivity checks."""
    subset_defs: list[tuple[str, Any]] = [
        ("All_Paired", lambda r: True),
        ("Cold_Files_Only", lambda r: r["is_cold_file"] == 1),
        ("Target_Ext_Verified", lambda r: r["pr_touches_target_lang"] == 1),
    ]
    language_scopes: list[tuple[str, set[str]]] = [
        ("Java", {"Java"}),
        ("C#", {"C#"}),
        ("Go", {"Go"}),
        ("Rust", {"Rust"}),
        ("Managed_OO", {"Java", "C#"}),
        ("Compiled_Systems", {"Go", "Rust"}),
    ]

    records: list[dict[str, Any]] = []
    repo_pairing_stats: dict[str, dict[str, Any]] = {}

    # Compute exact pairing inventory for G-01/G-02 audit (All_Paired >= 1 and >= 3)
    for lang in TARGET_LANGUAGES:
        lang_rows = [r for r in rows if r["target_language"] == lang]
        by_repo: dict[str, dict[str, int]] = defaultdict(lambda: {"Coding_Agent": 0, "Human_Engineer": 0})
        for r in lang_rows:
            by_repo[r["repo_full_name"]][r["cohort"]] += 1
        shared_1 = [rp for rp, c in by_repo.items() if c["Coding_Agent"] >= 1 and c["Human_Engineer"] >= 1]
        shared_3 = [rp for rp, c in by_repo.items() if c["Coding_Agent"] >= 3 and c["Human_Engineer"] >= 3]
        shared_5 = [rp for rp, c in by_repo.items() if c["Coding_Agent"] >= 5 and c["Human_Engineer"] >= 5]
        repo_pairing_stats[lang] = {
            "total_uncensored_prs": len(lang_rows),
            "total_agent_prs": sum(1 for r in lang_rows if r["is_coding_agent"] == 1),
            "total_human_prs": sum(1 for r in lang_rows if r["is_coding_agent"] == 0),
            "shared_repos_min1": len(shared_1),
            "paired_agent_prs_min1": sum(by_repo[rp]["Coding_Agent"] for rp in shared_1),
            "paired_human_prs_min1": sum(by_repo[rp]["Human_Engineer"] for rp in shared_1),
            "shared_repos_min3": len(shared_3),
            "paired_agent_prs_min3": sum(by_repo[rp]["Coding_Agent"] for rp in shared_3),
            "paired_human_prs_min3": sum(by_repo[rp]["Human_Engineer"] for rp in shared_3),
            "shared_repos_min5": len(shared_5),
        }

    for scope_name, lang_set in language_scopes:
        scoped_rows = [r for r in rows if r["target_language"] in lang_set]
        for stratum_name, pred in subset_defs:
            sub_rows = [r for r in scoped_rows if pred(r)]
            # Primary 30d SZZ (>= 1 per arm)
            rec_30_1 = _run_paired_mh_stratum(
                sub_rows,
                analysis_family="RQ1_Paired_MH",
                hypothesis_id=f"RQ1_{scope_name}_{stratum_name}_30d_min1",
                language_or_regime=scope_name,
                stratum_filter=stratum_name,
                outcome_key="szz_bugfix_30d",
                min_per_arm=1,
            )
            records.append(rec_30_1)

            # Primary 14d SZZ (>= 1 per arm)
            rec_14_1 = _run_paired_mh_stratum(
                sub_rows,
                analysis_family="RQ1_Paired_MH_14d",
                hypothesis_id=f"RQ1_{scope_name}_{stratum_name}_14d_min1",
                language_or_regime=scope_name,
                stratum_filter=stratum_name,
                outcome_key="szz_bugfix_14d",
                min_per_arm=1,
            )
            records.append(rec_14_1)

            # Sensitivity >= 3 per arm (30d SZZ)
            rec_30_3 = _run_paired_mh_stratum(
                sub_rows,
                analysis_family="RQ1_Paired_MH_Sens3",
                hypothesis_id=f"RQ1_{scope_name}_{stratum_name}_30d_min3",
                language_or_regime=scope_name,
                stratum_filter=f"{stratum_name}_Min3",
                outcome_key="szz_bugfix_30d",
                min_per_arm=3,
            )
            records.append(rec_30_3)

    for rec in records:
        if rec["analysis_family"] == "RQ1_Paired_MH" and rec["language_or_regime"] in TARGET_LANGUAGES:
            log.info(
                "RQ1 MH [%s | %s]: strata=%d, Human=%d/%d (%.2f%%), Agent=%d/%d (%.2f%%), "
                "diff=%+.2f pp, OR_MH=%s (95%% CI %s-%s), CMH p=%s, power=%.1f%%",
                rec["language_or_regime"],
                rec["stratum_filter"],
                rec["matched_strata"],
                rec["arm1_k"],
                rec["arm1_n"],
                rec["arm1_pct"],
                rec["arm2_k"],
                rec["arm2_n"],
                rec["arm2_pct"],
                rec["diff_pp"],
                rec["or_mh"],
                rec["or_mh_ci95_low"],
                rec["or_mh_ci95_high"],
                _fmt_p(rec["p_value"]),
                rec["achieved_power_pct"],
            )

    return records, repo_pairing_stats


def _compute_rq3_shield_contrasts(
    rows: list[dict[str, Any]],
    log: Any,
) -> list[dict[str, Any]]:
    """Compute RQ3/G-03 compensatory deterministic shield contrasts and Rust parity tests."""
    records: list[dict[str, Any]] = []
    rust_agent_all = [
        r for r in rows if r["target_language"] == "Rust" and r["is_coding_agent"] == 1
    ]
    rust_agent_cold = [r for r in rust_agent_all if r["is_cold_file"] == 1]

    scopes: list[tuple[str, set[str]]] = [
        ("Java", {"Java"}),
        ("C#", {"C#"}),
        ("Managed_OO", {"Java", "C#"}),
    ]

    for scope_name, lang_set in scopes:
        agent_rows = [
            r
            for r in rows
            if r["target_language"] in lang_set and r["is_coding_agent"] == 1
        ]
        low_shield = [r for r in agent_rows if r["has_strict_shield"] == 0]
        high_shield = [r for r in agent_rows if r["has_strict_shield"] == 1]

        # Stratified MH by language when pooled Managed_OO, else 1-stratum or repo-level
        mh_high_low: dict[str, Any] | None = None
        if scope_name == "Managed_OO":
            strata_lang: list[tuple[int, int, int, int]] = []
            for l_name in ("Java", "C#"):
                hi_l = [r for r in high_shield if r["target_language"] == l_name]
                lo_l = [r for r in low_shield if r["target_language"] == l_name]
                if hi_l and lo_l:
                    hi_k = sum(r["szz_bugfix_30d"] for r in hi_l)
                    lo_k = sum(r["szz_bugfix_30d"] for r in lo_l)
                    strata_lang.append((hi_k, len(hi_l) - hi_k, lo_k, len(lo_l) - lo_k))
            if strata_lang:
                mh_high_low = mantel_haenszel_2x2(strata_lang)

        rec_hl = _build_contrast_record(
            analysis_family="RQ3_Deterministic_Shields",
            hypothesis_id=f"RQ3_{scope_name}_High_vs_Low_Shield_Agent",
            language_or_regime=scope_name,
            stratum_filter="Agent_All_High_vs_Low_Shield",
            outcome_metric="szz_bugfix_30d",
            min_prs_per_arm=0,
            arm1_label=f"{scope_name}_Low_Shield_Agent",
            arm1_k=sum(r["szz_bugfix_30d"] for r in low_shield),
            arm1_n=len(low_shield),
            arm2_label=f"{scope_name}_High_Shield_Agent",
            arm2_k=sum(r["szz_bugfix_30d"] for r in high_shield),
            arm2_n=len(high_shield),
            mh_result=mh_high_low,
            arm1_aux=_summarize_arm_auxiliary(low_shield),
            arm2_aux=_summarize_arm_auxiliary(high_shield),
        )
        records.append(rec_hl)

        # Cold-file High_Shield vs Low_Shield
        low_cold = [r for r in low_shield if r["is_cold_file"] == 1]
        high_cold = [r for r in high_shield if r["is_cold_file"] == 1]
        rec_hl_cold = _build_contrast_record(
            analysis_family="RQ3_Deterministic_Shields",
            hypothesis_id=f"RQ3_{scope_name}_High_vs_Low_Shield_Cold_Agent",
            language_or_regime=scope_name,
            stratum_filter="Agent_Cold_Files_High_vs_Low_Shield",
            outcome_metric="szz_bugfix_30d",
            min_prs_per_arm=0,
            arm1_label=f"{scope_name}_Low_Shield_Cold_Agent",
            arm1_k=sum(r["szz_bugfix_30d"] for r in low_cold),
            arm1_n=len(low_cold),
            arm2_label=f"{scope_name}_High_Shield_Cold_Agent",
            arm2_k=sum(r["szz_bugfix_30d"] for r in high_cold),
            arm2_n=len(high_cold),
            arm1_aux=_summarize_arm_auxiliary(low_cold),
            arm2_aux=_summarize_arm_auxiliary(high_cold),
        )
        records.append(rec_hl_cold)

        # High_Shield + Has_Cold_Test vs Low_Shield
        high_cold_test = [r for r in high_cold if r["has_test_files"] == 1]
        rec_hct_low = _build_contrast_record(
            analysis_family="RQ3_Deterministic_Shields",
            hypothesis_id=f"RQ3_{scope_name}_HighShield_ColdTest_vs_LowShield",
            language_or_regime=scope_name,
            stratum_filter="Agent_High_Shield_Cold_Test_vs_Low_Shield",
            outcome_metric="szz_bugfix_30d",
            min_prs_per_arm=0,
            arm1_label=f"{scope_name}_Low_Shield_Agent",
            arm1_k=sum(r["szz_bugfix_30d"] for r in low_shield),
            arm1_n=len(low_shield),
            arm2_label=f"{scope_name}_High_Shield_Has_Cold_Test_Agent",
            arm2_k=sum(r["szz_bugfix_30d"] for r in high_cold_test),
            arm2_n=len(high_cold_test),
            arm1_aux=_summarize_arm_auxiliary(low_shield),
            arm2_aux=_summarize_arm_auxiliary(high_cold_test),
        )
        records.append(rec_hct_low)

        # High_Shield + Has_Cold_Test vs Rust parity (both All Rust Agent and Cold Rust Agent)
        rec_parity_all = _build_contrast_record(
            analysis_family="RQ3_Rust_Parity",
            hypothesis_id=f"RQ3_{scope_name}_HighShield_ColdTest_vs_Rust_All",
            language_or_regime=scope_name,
            stratum_filter="High_Shield_Cold_Test_vs_Rust_All_Agent",
            outcome_metric="szz_bugfix_30d",
            min_prs_per_arm=0,
            arm1_label="Rust_All_Agent",
            arm1_k=sum(r["szz_bugfix_30d"] for r in rust_agent_all),
            arm1_n=len(rust_agent_all),
            arm2_label=f"{scope_name}_High_Shield_Has_Cold_Test_Agent",
            arm2_k=sum(r["szz_bugfix_30d"] for r in high_cold_test),
            arm2_n=len(high_cold_test),
            arm1_aux=_summarize_arm_auxiliary(rust_agent_all),
            arm2_aux=_summarize_arm_auxiliary(high_cold_test),
        )
        records.append(rec_parity_all)

        rec_parity_cold = _build_contrast_record(
            analysis_family="RQ3_Rust_Parity",
            hypothesis_id=f"RQ3_{scope_name}_HighShield_ColdTest_vs_Rust_Cold",
            language_or_regime=scope_name,
            stratum_filter="High_Shield_Cold_Test_vs_Rust_Cold_Agent",
            outcome_metric="szz_bugfix_30d",
            min_prs_per_arm=0,
            arm1_label="Rust_Cold_Agent",
            arm1_k=sum(r["szz_bugfix_30d"] for r in rust_agent_cold),
            arm1_n=len(rust_agent_cold),
            arm2_label=f"{scope_name}_High_Shield_Has_Cold_Test_Agent",
            arm2_k=sum(r["szz_bugfix_30d"] for r in high_cold_test),
            arm2_n=len(high_cold_test),
            arm1_aux=_summarize_arm_auxiliary(rust_agent_cold),
            arm2_aux=_summarize_arm_auxiliary(high_cold_test),
        )
        records.append(rec_parity_cold)

        log.info(
            "RQ3 Shields [%s]: Low=%d/%d (%.2f%%) vs High=%d/%d (%.2f%%, diff=%+.2f pp, p=%s) | "
            "High+ColdTest=%d/%d (%.2f%%) vs Rust_All=%d/%d (%.2f%%, p=%s)",
            scope_name,
            rec_hl["arm1_k"],
            rec_hl["arm1_n"],
            rec_hl["arm1_pct"],
            rec_hl["arm2_k"],
            rec_hl["arm2_n"],
            rec_hl["arm2_pct"],
            rec_hl["diff_pp"],
            _fmt_p(rec_hl["p_value"]),
            rec_parity_all["arm2_k"],
            rec_parity_all["arm2_n"],
            rec_parity_all["arm2_pct"],
            rec_parity_all["arm1_k"],
            rec_parity_all["arm1_n"],
            rec_parity_all["arm1_pct"],
            _fmt_p(rec_parity_all["p_value"]),
        )

    return records


def _run_fixed_effects_regressions(
    rows: list[dict[str, Any]],
    log: Any,
) -> dict[str, dict[str, Any]]:
    """Run all 6 fixed-effects logistic regression models on `szz_bugfix_30d` with Lin-Wei cluster SEs."""
    results: dict[str, dict[str, Any]] = {}

    for model_name, scope_label, base_covs in FE_MODEL_SPECS:
        if scope_label == "Pooled_Target":
            sub = [r for r in rows if r["target_language"] in TARGET_LANGUAGES]
        elif scope_label == "Managed_OO":
            sub = [r for r in rows if r["target_language"] in {"Java", "C#"}]
        else:
            sub = [r for r in rows if r["target_language"] == scope_label]

        allow_pit = model_name in {
            "FE_Logit_Pooled_Polyglot_Regime",
            "FE_Logit_ManagedOO_Shield_Interaction",
        }
        cov_names = _select_active_covariates(
            sub,
            base_covs,
            within_repo_only=True,
            allow_pit_shield=allow_pit,
        )
        if sub and cov_names:
            X = np.array(
                [[_get_feature_val(r, c) for c in cov_names] for r in sub],
                dtype=np.float64,
            )
            y = np.array([int(r["szz_bugfix_30d"]) for r in sub], dtype=np.float64)
            repo_ids = [str(r["repo_full_name"]) for r in sub]
            fit = fit_fixed_effects_logistic_regression(
                X_cov=X,
                y=y,
                cov_names=cov_names,
                repo_ids=repo_ids,
                cluster_ids=repo_ids,
            )
        else:
            fit = {
                "n_obs": 0,
                "n_events": 0,
                "event_rate_pct": 0.0,
                "n_repo_fixed_effects": 0,
                "n_clusters": 0,
                "converged": False,
                "log_likelihood": 0.0,
                "ll_null": 0.0,
                "mcfadden_r2": 0.0,
                "lr_chi2": 0.0,
                "lr_p_value": 1.0,
                "coefficients": [],
            }

        fit["model_name"] = model_name
        fit["cohort_scope"] = scope_label
        fit["outcome"] = "szz_bugfix_30d"
        results[model_name] = fit

        agent_coef = next(
            (c for c in fit.get("coefficients", []) if c["feature"] == "is_coding_agent"),
            None,
        )
        log.info(
            "%s (scope=%s): n_obs=%d, events=%d (%.2f%%), repo_FEs=%d, clusters=%d, converged=%s, R2=%.4f, "
            "agent_OR=%s (cluster_p=%s, naive_p=%s)",
            model_name,
            scope_label,
            fit.get("n_obs", 0),
            fit.get("n_events", 0),
            fit.get("event_rate_pct", 0.0),
            fit.get("n_repo_fixed_effects", 0),
            fit.get("n_clusters", 0),
            fit.get("converged", False),
            fit.get("mcfadden_r2", 0.0),
            agent_coef["odds_ratio"] if agent_coef else "N/A",
            _fmt_p(agent_coef["p_value"]) if agent_coef else "N/A",
            _fmt_p(agent_coef.get("naive_p_value")) if agent_coef else "N/A",
        )

    return results


def _extract_rq4_contrasts_from_summary(
    tq_fp_summary: dict[str, Any],
) -> list[dict[str, Any]]:
    """Extract testable contrasts from m04 JSON summary (`part_a_test_quality_szz` & `part_b_forcepush_and_agenticflict`)."""
    contrasts: list[dict[str, Any]] = []
    if not tq_fp_summary:
        return contrasts

    part_a = tq_fp_summary.get("part_a_test_quality_szz") or {}
    part_a_list = part_a.get("statistical_contrasts") if isinstance(part_a, dict) else None
    if isinstance(part_a_list, list):
        target_a = {
            "All_Matched::adapted::false_vs_true": ("RQ4_AgenticPRs_All_Adapted_vs_Unadapted", "AgenticPRs_TQ_All"),
            "Coding_Agent::adapted::false_vs_true": ("RQ4_AgenticPRs_Agent_Adapted_vs_Unadapted", "AgenticPRs_TQ_Agent"),
            "Human_Engineer::adapted::false_vs_true": ("RQ4_AgenticPRs_Human_Adapted_vs_Unadapted", "AgenticPRs_TQ_Human"),
            "Cold_Files_Only::adapted::false_vs_true": ("RQ4_AgenticPRs_ColdFiles_Adapted_vs_Unadapted", "AgenticPRs_TQ_Cold"),
            "Language_Regime::Managed_OO::adapted::false_vs_true": ("RQ4_AgenticPRs_ManagedOO_Adapted_vs_Unadapted", "Managed_OO"),
            "Language_Regime::Compiled_Systems::adapted::false_vs_true": ("RQ4_AgenticPRs_Compiled_Adapted_vs_Unadapted", "Compiled_Systems"),
            "All_Matched::assertion_count::0_vs_6plus": ("RQ4_AgenticPRs_Assertions_0_vs_6plus", "AgenticPRs_TQ_All"),
        }
        a_by_key = {str(item.get("contrast", "")): item for item in part_a_list if isinstance(item, dict)}
        for cname, (hyp_id, reg_label) in target_a.items():
            item = a_by_key.get(cname)
            if not item:
                continue
            n1 = _to_int(item.get("n1"), 0)
            k1 = _to_int(item.get("k1"), 0)
            n2 = _to_int(item.get("n2"), 0)
            k2 = _to_int(item.get("k2"), 0)
            if n1 > 0 and n2 > 0:
                contrasts.append(
                    _build_contrast_record(
                        analysis_family="RQ4_Test_Adaptedness_ForcePush",
                        hypothesis_id=hyp_id,
                        language_or_regime=reg_label,
                        stratum_filter=cname,
                        outcome_metric="szz_bugfix_30d",
                        min_prs_per_arm=0,
                        arm1_label=str(item.get("arm1_label") or "arm1"),
                        arm1_k=k1,
                        arm1_n=n1,
                        arm2_label=str(item.get("arm2_label") or "arm2"),
                        arm2_k=k2,
                        arm2_n=n2,
                    )
                )

    part_b = tq_fp_summary.get("part_b_forcepush_and_agenticflict") or {}
    part_b_list = part_b.get("statistical_contrasts") if isinstance(part_b, dict) else None
    if isinstance(part_b_list, list):
        target_b = {
            "ALL_u30::force_pushed::0_no_force_push_vs_1_force_pushed": ("RQ4_PostReview_ForcePush_All", "Pooled_ForcePush"),
            "Cold_Files_Only::force_pushed::0_no_force_push_vs_1_force_pushed": ("RQ4_PostReview_ForcePush_ColdFiles", "Cold_Files_Only"),
            "Regime::Managed_OO::force_pushed::0_no_force_push_vs_1_force_pushed": ("RQ4_PostReview_ForcePush_ManagedOO", "Managed_OO"),
            "Regime::Compiled_Systems::force_pushed::0_no_force_push_vs_1_force_pushed": ("RQ4_PostReview_ForcePush_Compiled", "Compiled_Systems"),
            "ALL_u30::rework_after_inline_comment::0_no_rework_vs_1_rework": ("RQ4_Inline_Rework_All", "Pooled_Rework"),
            "ALL_u30::conflict_label::0_clean_vs_1_conflict": ("RQ4_AgenticFlict_SZZ_Conflict_vs_Clean", "AgenticFlict_x_SZZ"),
            "Global_AgenticFlict::Managed_OO_vs_Compiled_Systems": ("RQ4_Global_AgenticFlict_ManagedOO_vs_Compiled", "AgenticFlict_Global"),
        }
        b_by_key = {str(item.get("contrast", "")): item for item in part_b_list if isinstance(item, dict)}
        for cname, (hyp_id, reg_label) in target_b.items():
            item = b_by_key.get(cname)
            if not item:
                continue
            n1 = _to_int(item.get("n1"), 0)
            k1 = _to_int(item.get("k1"), 0)
            n2 = _to_int(item.get("n2"), 0)
            k2 = _to_int(item.get("k2"), 0)
            if n1 > 0 and n2 > 0:
                outcome_m = "merge_conflict_rate" if cname.startswith("Global_AgenticFlict") else "szz_bugfix_30d"
                contrasts.append(
                    _build_contrast_record(
                        analysis_family="RQ4_Test_Adaptedness_ForcePush",
                        hypothesis_id=hyp_id,
                        language_or_regime=reg_label,
                        stratum_filter=cname,
                        outcome_metric=outcome_m,
                        min_prs_per_arm=0,
                        arm1_label=str(item.get("arm1_label") or "arm1"),
                        arm1_k=k1,
                        arm1_n=n1,
                        arm2_label=str(item.get("arm2_label") or "arm2"),
                        arm2_k=k2,
                        arm2_n=n2,
                    )
                )

    return contrasts


def _apply_unified_bh_fdr(
    mh_rows: list[dict[str, Any]],
    fe_models: dict[str, dict[str, Any]],
    log: Any,
) -> dict[str, Any]:
    """Apply `bh_fdr` across ALL hypothesis p-values in MH/shield contrasts + FE regressions."""
    hypothesis_entries: list[tuple[str, float, Any]] = []

    for idx, row in enumerate(mh_rows):
        # Only include rows with non-empty observations in multiple-testing correction
        if row["arm1_n"] > 0 and row["arm2_n"] > 0:
            hypothesis_entries.append((row["hypothesis_id"], float(row["p_value"]), ("mh", idx)))
        else:
            row["bh_fdr_q"] = 1.0

    for model_name, model_dict in fe_models.items():
        for c_idx, coef in enumerate(model_dict.get("coefficients", [])):
            if coef.get("feature") == "intercept":
                coef["bh_fdr_q"] = None
                continue
            hypothesis_entries.append(
                (
                    f"{model_name}::{coef['feature']}",
                    float(coef["p_value"]),
                    ("fe", model_name, c_idx),
                )
            )

    raw_p_vals = [entry[1] for entry in hypothesis_entries]
    q_vals = bh_fdr(raw_p_vals)

    ordered_summary: list[dict[str, Any]] = []
    for (hyp_id, p_val, target), q_val in zip(hypothesis_entries, q_vals):
        q_round = round(float(q_val), 6)
        if target[0] == "mh":
            mh_rows[target[1]]["bh_fdr_q"] = q_round
        else:
            _, m_name, c_idx = target
            fe_models[m_name]["coefficients"][c_idx]["bh_fdr_q"] = q_round
        ordered_summary.append(
            {
                "hypothesis_id": hyp_id,
                "p_value": float(p_val),
                "bh_fdr_q": q_round,
            }
        )

    n_sig_05 = sum(1 for item in ordered_summary if item["bh_fdr_q"] < 0.05)
    n_sig_01 = sum(1 for item in ordered_summary if item["bh_fdr_q"] < 0.01)
    log.info(
        "Applied unified BH-FDR across M=%d hypotheses: %d significant at q<0.05, %d at q<0.01",
        len(ordered_summary),
        n_sig_05,
        n_sig_01,
    )
    return {
        "total_hypotheses_tested": len(ordered_summary),
        "significant_q_lt_0_05": n_sig_05,
        "significant_q_lt_0_01": n_sig_01,
        "hypotheses": ordered_summary,
    }


def _build_gap_closure_audit(
    targets: dict[str, int],
    pairing_stats: dict[str, dict[str, Any]],
    rows: list[dict[str, Any]],
    clone_summary: dict[str, Any],
    shields_summary: dict[str, Any],
    mech_summary: dict[str, Any],
    tq_fp_summary: dict[str, Any],
    log: Any,
) -> dict[str, dict[str, Any]]:
    """Compute exact G-01 through G-05 Gap Closure Audit against manifest thresholds."""
    min_repos = targets["min_shared_repos_per_language"]
    min_human = targets["min_paired_human_prs_per_language"]
    min_agent = targets["min_paired_agent_prs_per_language"]
    min_tq = targets["min_agentic_prs_tq_szz"]

    # G-01: Missing Paired Java Human Baseline
    java_st = pairing_stats.get("Java", {})
    j_repos = _to_int(java_st.get("shared_repos_min1"), 0)
    j_hum = _to_int(java_st.get("paired_human_prs_min1"), 0)
    j_agt = _to_int(java_st.get("paired_agent_prs_min1"), 0)
    g01_closed = j_repos >= min_repos and j_hum >= min_human and j_agt >= min_agent
    g01_status = "CLOSED" if g01_closed else ("PARTIAL" if j_hum > 0 else "OPEN")

    # G-02: Underpowered C# (.NET) & Go Human Baselines
    cs_st = pairing_stats.get("C#", {})
    go_st = pairing_stats.get("Go", {})
    cs_repos = _to_int(cs_st.get("shared_repos_min1"), 0)
    cs_hum = _to_int(cs_st.get("paired_human_prs_min1"), 0)
    cs_agt = _to_int(cs_st.get("paired_agent_prs_min1"), 0)
    go_repos = _to_int(go_st.get("shared_repos_min1"), 0)
    go_hum = _to_int(go_st.get("paired_human_prs_min1"), 0)
    go_agt = _to_int(go_st.get("paired_agent_prs_min1"), 0)
    g02_closed = (
        cs_repos >= min_repos
        and cs_hum >= min_human
        and cs_agt >= min_agent
        and go_repos >= min_repos
        and go_hum >= min_human
        and go_agt >= min_agent
    )
    g02_status = "CLOSED" if g02_closed else ("PARTIAL" if (cs_hum > 56 or go_hum > 48) else "OPEN")

    # G-03: Compensatory Architectural Guardrails
    clone_breakdown = clone_summary.get("clone_status_breakdown") or {}
    total_cloned = _to_int(
        clone_breakdown.get("available_bare_clones")
        or shields_summary.get("cloned_repos_scanned")
        or shields_summary.get("total_repos_scanned")
        or clone_summary.get("total_cloned_repos"),
        0,
    )
    fingerprinted = _to_int(
        shields_summary.get("cloned_repos_scanned")
        or shields_summary.get("fingerprinted_repos")
        or shields_summary.get("repos_fingerprinted")
        or shields_summary.get("total_repos_fingerprinted"),
        0,
    )
    distinct_ledger_repos = len({r["repo_full_name"] for r in rows if r["repo_full_name"]})
    if total_cloned == 0 and distinct_ledger_repos > 0:
        total_cloned = distinct_ledger_repos
    if fingerprinted == 0 and distinct_ledger_repos > 0:
        fingerprinted = len(
            {
                r["repo_full_name"]
                for r in rows
                if r["repo_full_name"] and r["guardrail_tier"] >= 0
            }
        )
    g03_cov_pct = round(100.0 * fingerprinted / total_cloned, 2) if total_cloned > 0 else 0.0
    managed_oo_high_repos = len(
        {
            r["repo_full_name"]
            for r in rows
            if r["target_language"] in {"Java", "C#"} and r["has_strict_shield"] == 1
        }
    )
    g03_closed = g03_cov_pct >= 99.9 and fingerprinted > 0 and managed_oo_high_repos > 0
    g03_status = "CLOSED" if g03_closed else ("PARTIAL" if fingerprinted > 0 else "OPEN")

    # G-04: Bugfix Mechanism Decomposition
    mech_meta = mech_summary.get("metadata") or {}
    mech_overall = mech_summary.get("overall_summary") or {}
    total_bugfix_diffs = _to_int(
        mech_meta.get("filtered_szz_bugfix_rows")
        or mech_summary.get("total_szz_bugfix_diffs")
        or mech_summary.get("total_bugfix_prs")
        or mech_summary.get("total_scanned"),
        0,
    )
    classified_diffs = _to_int(
        mech_meta.get("classified_pr_rows")
        or mech_overall.get("n_prs")
        or mech_summary.get("classified_bugfix_diffs")
        or mech_summary.get("total_classified"),
        0,
    )
    if total_bugfix_diffs == 0:
        total_bugfix_diffs = sum(1 for r in rows if r["szz_bugfix_30d"] == 1 and r["target_language"] in TARGET_LANGUAGES)
    g04_cov_pct = (
        round(100.0 * classified_diffs / total_bugfix_diffs, 2)
        if total_bugfix_diffs > 0 and mech_summary
        else 0.0
    )
    g04_closed = bool(mech_summary) and g04_cov_pct >= 99.9 and classified_diffs > 0
    g04_status = "CLOSED" if g04_closed else ("PARTIAL" if classified_diffs > 0 and mech_summary else "OPEN")

    # G-05: Broadened AgenticPRs Test Adaptedness & Force-Push
    part_a = tq_fp_summary.get("part_a_test_quality_szz") or {}
    part_a_contrasts = (
        {str(c.get("contrast", "")): c for c in part_a.get("statistical_contrasts", []) if isinstance(c, dict)}
        if isinstance(part_a, dict)
        else {}
    )
    matched_tq = _to_int(
        part_a.get("matched_prs_n") if isinstance(part_a, dict) else tq_fp_summary.get("matched_agentic_tq_szz_n"),
        0,
    )
    all_adapted_c = part_a_contrasts.get("All_Matched::adapted::false_vs_true", {})
    agent_adapted_c = part_a_contrasts.get("Coding_Agent::adapted::false_vs_true", {})
    cold_adapted_c = part_a_contrasts.get("Cold_Files_Only::adapted::false_vs_true", {})
    compiled_adapted_c = part_a_contrasts.get("Language_Regime::Compiled_Systems::adapted::false_vs_true", {})
    tq_power = _to_float(
        all_adapted_c.get("achieved_power_pct") or agent_adapted_c.get("achieved_power_pct"),
        0.0,
    ) or 0.0
    agent_tq_power = _to_float(agent_adapted_c.get("achieved_power_pct"), 0.0) or 0.0
    cold_tq_power = _to_float(cold_adapted_c.get("achieved_power_pct"), 0.0) or 0.0
    compiled_tq_power = _to_float(compiled_adapted_c.get("achieved_power_pct"), 0.0) or 0.0
    max_stratum_power = max(tq_power, agent_tq_power, cold_tq_power, compiled_tq_power)
    g05_closed = matched_tq >= min_tq and max_stratum_power >= 85.0
    g05_status = "CLOSED" if g05_closed else ("PARTIAL" if matched_tq >= min_tq or matched_tq > 189 else "OPEN")

    audit = {
        "G-01": {
            "gap_name": "Missing Paired Java Human Baseline",
            "baseline_pr_analysis": "Java Human N=0, Java Agent N=241",
            "target_threshold": f">={min_repos} shared repos, >={min_human} human & >={min_agent} agent PRs",
            "observed": {
                "shared_repos_min1": j_repos,
                "paired_human_prs": j_hum,
                "paired_agent_prs": j_agt,
                "shared_repos_min3": _to_int(java_st.get("shared_repos_min3"), 0),
            },
            "status": g01_status,
        },
        "G-02": {
            "gap_name": "Underpowered C# (.NET) & Go Human Baselines",
            "baseline_pr_analysis": "C# Human N=56, Go Human N=48",
            "target_threshold": f">={min_repos} shared repos & >={min_human} paired human PRs each in C# and Go",
            "observed": {
                "csharp_shared_repos_min1": cs_repos,
                "csharp_paired_human_prs": cs_hum,
                "csharp_paired_agent_prs": cs_agt,
                "go_shared_repos_min1": go_repos,
                "go_paired_human_prs": go_hum,
                "go_paired_agent_prs": go_agt,
            },
            "status": g02_status,
        },
        "G-03": {
            "gap_name": "Zero Measurement of Compensatory Architectural Guardrails",
            "baseline_pr_analysis": "0% language-specific fitness/compiler shield fingerprinting",
            "target_threshold": "100% cloned target repos fingerprinted at HEAD + Java/.NET High vs Low Shield stratification",
            "observed": {
                "fingerprinted_repos": fingerprinted,
                "total_cloned_repos": total_cloned,
                "coverage_pct": g03_cov_pct,
                "managed_oo_high_shield_repos": managed_oo_high_repos,
            },
            "status": g03_status,
        },
        "G-04": {
            "gap_name": "Missing Mechanism Decomposition (Framework Magic vs Type Safety)",
            "baseline_pr_analysis": "0% diff-level mechanism classification",
            "target_threshold": "100% of SZZ bugfix diffs classified across Java/C#/Go/Rust",
            "observed": {
                "classified_bugfix_diffs": classified_diffs,
                "total_szz_bugfix_diffs": total_bugfix_diffs,
                "coverage_pct": g04_cov_pct,
            },
            "status": g04_status,
        },
        "G-05": {
            "gap_name": "Underpowered Agent::adapted_true & Force-Push Coupling",
            "baseline_pr_analysis": "AgenticPRs x SZZ N=189 (adapted_true N=27, Power 29%)",
            "target_threshold": f"N>={min_tq} matched AgenticPRs TQ x SZZ (>=85% power)",
            "observed": {
                "matched_agentic_tq_szz_n": matched_tq,
                "all_matched_adapted_power_pct": round(tq_power, 2),
                "coding_agent_adapted_power_pct": round(agent_tq_power, 2),
                "cold_files_adapted_power_pct": round(cold_tq_power, 2),
                "compiled_systems_adapted_power_pct": round(compiled_tq_power, 2),
                "max_stratum_power_pct": round(max_stratum_power, 2),
                "sample_target_met": matched_tq >= min_tq,
                "power_target_met": max_stratum_power >= 85.0,
            },
            "status": g05_status,
        },
    }

    for gid, info in audit.items():
        log.info("Gap Audit %s [%s]: observed=%s", gid, info["status"], info["observed"])
    return audit


def _render_markdown_report(
    *,
    synthesis: dict[str, Any],
    mh_rows: list[dict[str, Any]],
    fe_models: dict[str, dict[str, Any]],
    mech_summary: dict[str, Any],
    tq_fp_summary: dict[str, Any],
    shields_summary: dict[str, Any],
) -> str:
    """Render complete publication-grade Markdown report with Rule-0 YAML frontmatter."""
    fm = yaml_frontmatter(
        title="Track 2 Polyglot Modernization & Compiler Shields Statistical Synthesis Report",
        intent=(
            "Synthesizes paired intra-repository bare-git SZZ, compensatory deterministic "
            "compiler/fitness-function shields, bugfix diff mechanism decomposition, "
            "AgenticPRs test adaptedness/force-push hazards, fixed-effects logistic regressions, "
            "and G-01 through G-05 gap-closure audits for Scope A."
        ),
        doc_type="study-protocol",
        status="active",
        skills=["empirical-methodologist", "skeptic-architect"],
    )

    meta = synthesis["metadata"]
    gap_audit = synthesis["gap_closure_audit"]
    mt = synthesis["multiple_testing_summary"]

    lines: list[str] = [
        fm,
        "# Track 2 Polyglot Modernization & Compiler Shields: Statistical Synthesis Report",
        "",
        f"- **Generated (UTC):** `{meta['generated_utc']}`",
        f"- **Primary Cohort Hygiene (`uncensored_30d == 1` + Clean Source Cohort):** "
        f"`{meta['ledger_counts']['uncensored_30d_retained']:,}` clean retained / "
        f"`{meta['ledger_counts']['raw_rows']:,}` raw ledger rows "
        f"(`{meta['ledger_counts']['censored_30d_excluded']:,}` censored excluded; "
        f"`{meta['ledger_counts'].get('non_source_prs_excluded', 0):,}` non-source `src_files_count==0` excluded; "
        f"`{meta['ledger_counts'].get('human_bot_baseline_excluded', 0):,}` human-baseline bots excluded; "
        f"`{meta['ledger_counts'].get('docs_tutorial_repo_excluded', 0):,}` docs/tutorial repo PRs excluded)",
        f"- **Multiple-Testing Control:** Benjamini-Hochberg FDR across `{mt['total_hypotheses_tested']}` "
        f"hypotheses (`{mt['significant_q_lt_0_05']}` with `q < 0.05`, `{mt['significant_q_lt_0_01']}` with `q < 0.01`)",
        "",
        "## 1. Input Provenance & Reproducibility",
        "",
        "| Artifact | Exists | Size (bytes) | SHA-256 Prefix |",
        "| :--- | :---: | :---: | :--- |",
    ]
    for label, info in meta["inputs"].items():
        sha_disp = f"`{info['sha256'][:16]}...`" if info.get("sha256") else "`MISSING`"
        lines.append(
            f"| `{label}` (`{Path(info['path']).name}`) | {info['exists']} | "
            f"{info['bytes']:,} | {sha_disp} |"
        )

    lines.extend(
        [
            "",
            "## 2. Gap Closure Audit (`G-01`–`G-05`)",
            "",
            "| Gap ID | Prior Baseline | Target Threshold | Observed (Track 2) | Status |",
            "| :---: | :--- | :--- | :--- | :---: |",
        ]
    )
    for gid in ("G-01", "G-02", "G-03", "G-04", "G-05"):
        g = gap_audit[gid]
        obs_str = ", ".join(f"{k}={v}" for k, v in g["observed"].items())
        lines.append(
            f"| **{gid}** ({g['gap_name']}) | {g['baseline_pr_analysis']} | "
            f"{g['target_threshold']} | {obs_str} | **{g['status']}** |"
        )

    # Section 3: RQ1
    lines.extend(
        [
            "",
            "## 3. RQ1: Paired Intra-Repository Mantel-Haenszel (`Java`, `C#`, `Go`, `Rust`)",
            "",
            "Strictly restricted to shared repositories hosting both `Coding_Agent` and `Human_Engineer` PRs "
            "within each stratum (`>= 1` per arm primary; `>= 3` per arm sensitivity).",
            "",
            "| Language / Regime | Stratum | Window | Min/Arm | Shared Repos | Human SZZ (k/n, %, 95% CI) | Agent SZZ (k/n, %, 95% CI) | Diff (pp) | OR_MH (95% CI) | CMH / Z p | BH-FDR q | Power |",
            "| :--- | :--- | :---: | :---: | :---: | :--- | :--- | :---: | :--- | :---: | :---: | :---: |",
        ]
    )
    for row in mh_rows:
        if not row["analysis_family"].startswith("RQ1_"):
            continue
        h_str = (
            f"{row['arm1_k']}/{row['arm1_n']} ({row['arm1_pct']:.2f}%, "
            f"[{row['arm1_ci95_low_pct']:.1f}, {row['arm1_ci95_high_pct']:.1f}])"
        )
        a_str = (
            f"{row['arm2_k']}/{row['arm2_n']} ({row['arm2_pct']:.2f}%, "
            f"[{row['arm2_ci95_low_pct']:.1f}, {row['arm2_ci95_high_pct']:.1f}])"
        )
        or_str = (
            f"{row['or_mh']:.3f} ({row['or_mh_ci95_low']:.3f}–{row['or_mh_ci95_high']:.3f})"
            if row["or_mh"] is not None
            and row["or_mh_ci95_low"] is not None
            and row["or_mh_ci95_high"] is not None
            else "N/A"
        )
        lines.append(
            f"| {row['language_or_regime']} | {row['stratum_filter']} | {row['outcome_metric']} | "
            f"{row['min_prs_per_arm']} | {row['matched_strata']} | {h_str} | {a_str} | "
            f"{row['diff_pp']:+.2f} | {or_str} | {_fmt_p(row['p_value'])} | "
            f"{_fmt_p(row['bh_fdr_q'])} | {row['achieved_power_pct']:.1f}% |"
        )

    # Turnover & Reverts Table for RQ1 Primary 30d
    lines.extend(
        [
            "",
            "### 3.1 RQ1 Auxiliary All-Commit File Turnover & Hard Revert Rates (`All_Paired`, `min >= 1`)",
            "",
            "All-commit churn (`100 - file_survival_30d_all_commits_pct`); see `m06` `nq07_file_survival_summary` for bugfix-only 30d survival.",
            "",
            "| Language / Regime | Human 14d All-Commit Turnover | Agent 14d All-Commit Turnover | Human 30d All-Commit Turnover | Agent 30d All-Commit Turnover | Human Revert % | Agent Revert % |",
            "| :--- | :---: | :---: | :---: | :---: | :---: | :---: |",
        ]
    )
    for row in mh_rows:
        if row["analysis_family"] == "RQ1_Paired_MH" and row["stratum_filter"] == "All_Paired":
            lines.append(
                f"| {row['language_or_regime']} | "
                f"{_fmt_num(row['arm1_turnover_14d_mean_pct'], 2, '%')} | "
                f"{_fmt_num(row['arm2_turnover_14d_mean_pct'], 2, '%')} | "
                f"{_fmt_num(row['arm1_turnover_30d_mean_pct'], 2, '%')} | "
                f"{_fmt_num(row['arm2_turnover_30d_mean_pct'], 2, '%')} | "
                f"{_fmt_num(row['arm1_revert_pct'], 2, '%')} | "
                f"{_fmt_num(row['arm2_revert_pct'], 2, '%')} |"
            )

    # Section 4: RQ2 Bugfix Mechanism Decomposition
    lines.extend(
        [
            "",
            "## 4. RQ2: Bugfix Diff Mechanism Decomposition (`G-04`)",
            "",
        ]
    )
    if mech_summary:
        mech_slices = mech_summary.get("slices") or {}
        mech_clean = mech_slices.get("clean_src_gt0_nobot") or mech_summary
        mech_n_clean = (mech_clean.get("overall_summary") or {}).get("n_prs", 0)
        mech_n_all = (mech_summary.get("overall_summary") or {}).get("n_prs", mech_n_clean)
        lines.extend(
            [
                f"Reported on the Clean Target-Language SZZ+ Bugfix Cohort (`clean_src_gt0_nobot`: `N = {mech_n_clean:,}`; "
                f"unfiltered SZZ+ target diffs `N = {mech_n_all:,}`). For Leave-One-Out `hmislk/hmis` exclusion contrasts, "
                "see `m06` `rq2_mechanism_invariance`.",
                "",
            ]
        )
        by_lo = mech_clean.get("by_language_author_origin") or []
        if by_lo:
            lines.extend(
                [
                    "| Language | Author Origin | N Bugfix PRs | Framework/DI/ORM % | Nullability/Option % | Concurrency/Async % | Boundary/Import % | Pure Domain Logic % |",
                    "| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |",
                ]
            )
            for grp in by_lo:
                pcts = grp.get("mechanism_pcts") or {}
                lines.append(
                    f"| {grp.get('repo_language')} | {grp.get('author_origin')} | {grp.get('n_prs')} | "
                    f"{pcts.get('Framework_DI_ORM_Config', 0.0):.2f}% | "
                    f"{pcts.get('Nullability_Option_Boundary', 0.0):.2f}% | "
                    f"{pcts.get('Concurrency_Async_Lifetime', 0.0):.2f}% | "
                    f"{pcts.get('Boundary_Import_Type_Contract', 0.0):.2f}% | "
                    f"{pcts.get('Pure_Domain_Logic', 0.0):.2f}% |"
                )
            lines.append("")
        reg_c = (mech_clean.get("regime_contrasts") or {}).get("overall") or []
        if reg_c:
            lines.extend(
                [
                    "### 4.1 `Managed_OO` (`Java`/`C#`) vs. `Compiled_Systems` (`Rust`/`Go`) Mechanism Contrasts (Clean Slice)",
                    "",
                    "| Mechanism | Managed_OO (k/n, %) | Compiled_Systems (k/n, %) | Diff (pp) | Z p-value | Fisher p | BH-FDR q | Power |",
                    "| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: |",
                ]
            )
            for rc in reg_c:
                zt = rc.get("two_prop_z_test") or {}
                lines.append(
                    f"| `{rc.get('mechanism')}` | {zt.get('k1', 0)}/{zt.get('n1', 0)} ({zt.get('p1_pct', 0.0):.2f}%) | "
                    f"{zt.get('k2', 0)}/{zt.get('n2', 0)} ({zt.get('p2_pct', 0.0):.2f}%) | "
                    f"{zt.get('diff_pp', 0.0):+.2f} | {_fmt_p(zt.get('p_value'))} | "
                    f"{_fmt_p(rc.get('fisher_exact_p_value'))} | "
                    f"{_fmt_p(rc.get('bh_fdr_joint_q_z', rc.get('bh_fdr_q_z')))} | "
                    f"{zt.get('achieved_power_pct', 0.0):.1f}% |"
                )
            lines.append("")
    else:
        lines.append(
            "> Upstream `polyglot_bugfix_mechanisms_summary.json` was not present during this run; "
            "execute `m03_bugfix_diff_mechanism_miner.py` to populate `G-04` mechanism proportions."
        )

    # Section 5: RQ3 Compensatory Deterministic Shields
    lines.extend(
        [
            "",
            "## 5. RQ3: Compensatory Deterministic Shields (`G-03`) & Rust Parity",
            "",
            "`High_Shield` defined as `guardrail_tier >= 2` OR `has_arch_fitness_function == 1` OR "
            "`has_strict_compiler_warnings == 1`; `Low_Shield` otherwise (`guardrail_tier <= 1`).",
            "",
            "| Scope | Contrast | Arm 1 (Control) | Arm 2 (Treatment) | Diff (pp) | Z p-value | Fisher p | BH-FDR q | Power |",
            "| :--- | :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: |",
        ]
    )
    for row in mh_rows:
        if not row["analysis_family"].startswith("RQ3_"):
            continue
        a1 = f"{row['arm1_label']}: {row['arm1_k']}/{row['arm1_n']} ({row['arm1_pct']:.2f}%)"
        a2 = f"{row['arm2_label']}: {row['arm2_k']}/{row['arm2_n']} ({row['arm2_pct']:.2f}%)"
        lines.append(
            f"| {row['language_or_regime']} | {row['stratum_filter']} | {a1} | {a2} | "
            f"{row['diff_pp']:+.2f} | {_fmt_p(row['z_p_value'])} | {_fmt_p(row['fisher_p_value'])} | "
            f"{_fmt_p(row['bh_fdr_q'])} | {row['achieved_power_pct']:.1f}% |"
        )

    if shields_summary:
        by_lang_sh = shields_summary.get("by_primary_build_language") or {}
        if by_lang_sh:
            lines.extend(
                [
                    "",
                    "### 5.1 Repository Shield Fingerprinting Summary (`m01`)",
                    "",
                    "| Build Language | Repos | Arch Fitness % | Strict Compiler Warnings % | Nullable Enable % | Static Analyzer % |",
                    "| :--- | :---: | :---: | :---: | :---: | :---: |",
                ]
            )
            for blang, blk in sorted(by_lang_sh.items()):
                m = blk.get("metrics") or {}
                lines.append(
                    f"| {blang} | {blk.get('repos_count', 0)} | "
                    f"{(m.get('has_arch_fitness_function') or {}).get('pct', 0.0):.1f}% | "
                    f"{(m.get('has_strict_compiler_warnings') or {}).get('pct', 0.0):.1f}% | "
                    f"{(m.get('has_nullable_enable') or {}).get('pct', 0.0):.1f}% | "
                    f"{(m.get('has_static_analyzer') or {}).get('pct', 0.0):.1f}% |"
                )

    # Section 6: RQ4 Test Adaptedness & Force-Push
    lines.extend(
        [
            "",
            "## 6. RQ4: Test Adaptedness (`AgenticPRs`), Post-Review Force-Push & `AgenticFlict` (`G-05`)",
            "",
        ]
    )
    rq4_rows = [r for r in mh_rows if r["analysis_family"].startswith("RQ4_")]
    if rq4_rows:
        lines.extend(
            [
                "| Contrast | Arm 1 | Arm 2 | Diff (pp) | Z p-value | BH-FDR q | Power |",
                "| :--- | :--- | :--- | :---: | :---: | :---: | :---: |",
            ]
        )
        for row in rq4_rows:
            a1 = f"{row['arm1_label']}: {row['arm1_k']}/{row['arm1_n']} ({row['arm1_pct']:.2f}%)"
            a2 = f"{row['arm2_label']}: {row['arm2_k']}/{row['arm2_n']} ({row['arm2_pct']:.2f}%)"
            lines.append(
                f"| {row['hypothesis_id']} | {a1} | {a2} | {row['diff_pp']:+.2f} | "
                f"{_fmt_p(row['z_p_value'])} | {_fmt_p(row['bh_fdr_q'])} | {row['achieved_power_pct']:.1f}% |"
            )
        lines.append("")
    if tq_fp_summary:
        def _append_m04_logit_block(title: str, models_dict: dict[str, Any]) -> None:
            if not models_dict:
                return
            lines.extend([title, ""])
            for mkey, fit in models_dict.items():
                if not isinstance(fit, dict) or not fit.get("coefficients"):
                    continue
                lines.extend(
                    [
                        f"- **{mkey}** (`n_obs={fit.get('n_obs', 0)}`, `n_events={fit.get('n_events', 0)}`, "
                        f"`clusters G={fit.get('n_clusters', 0)}`, `converged={fit.get('converged', False)}`)",
                        "",
                        "| Feature | Coef | Cluster SE (Naive SE) | OR (95% CI) | Cluster p (t-df p) |",
                        "| :--- | :---: | :---: | :--- | :---: |",
                    ]
                )
                for c in fit.get("coefficients", []):
                    se_s = f"{c['se']:.4f} ({c.get('naive_se', c['se']):.4f})"
                    or_s = f"{c['odds_ratio']:.3f} ({c['or_ci95_low']:.3f}–{c['or_ci95_high']:.3f})"
                    p_s = f"{_fmt_p(c['p_value'])} ({_fmt_p(c.get('t_df_p_value'))})"
                    lines.append(
                        f"| `{c['feature']}` | {c['coef']:+.4f} | {se_s} | {or_s} | {p_s} |"
                    )
                lines.append("")

        pa = tq_fp_summary.get("part_a_test_quality_szz") or {}
        pb = tq_fp_summary.get("part_b_forcepush_and_agenticflict") or {}
        _append_m04_logit_block(
            "### 6.1 Clean `AgenticPRs` Test-Quality FE Logistic Regressions (`m04` Part A)",
            pa.get("fe_logistic_models") or {},
        )
        _append_m04_logit_block(
            "### 6.2 Clean `AIDev` Post-Review Force-Push & Inline-Rework FE Logistic Regressions (`m04` Part B)",
            pb.get("fe_logistic_models") or {},
        )
        gaf = pb.get("global_agenticflict_all_repo") or {}
        if gaf:
            lines.extend(["### 6.3 Global `AgenticFlict x aidev_all_repo` Merge-Conflict Regressions", ""])
            by_lang_gaf = gaf.get("by_language") or []
            if by_lang_gaf:
                lines.extend(
                    [
                        "| Language | Regime | Evaluated PRs | Conflicts | Conflict Rate (95% CI) | Median Conflict Lines |",
                        "| :--- | :--- | ---: | ---: | :---: | ---: |",
                    ]
                )
                for row_g in by_lang_gaf:
                    lines.append(
                        f"| `{row_g.get('language')}` | `{row_g.get('language_regime')}` | "
                        f"{row_g.get('evaluated_prs_n', 0):,} | {row_g.get('conflict_prs_k', 0):,} | "
                        f"{row_g.get('conflict_rate_pct', 0.0):.2f}% "
                        f"[{row_g.get('conflict_ci95_low', 0.0):.1f}, {row_g.get('conflict_ci95_high', 0.0):.1f}] | "
                        f"{row_g.get('median_conflict_lines_conflicting', 0.0):.1f} |"
                    )
                lines.append("")
            _append_m04_logit_block(
                "#### Clustered Logistic Regressions (`has_conflict`)",
                gaf.get("repo_clustered_logistic_regressions") or {},
            )
    else:
        lines.append(
            "> Upstream `polyglot_test_adaptedness_and_forcepush_summary.json` was not present during this run; "
            "execute `m04_test_adaptedness_and_forcepush.py` to populate `G-05`."
        )

    # Section 7: Fixed-Effects Logistic Regressions
    lines.extend(
        [
            "",
            "## 7. Repository Fixed-Effects Logistic Regressions (`szz_bugfix_30d`)",
            "",
            "Estimated via regularized Newton-Raphson/IRLS MLE on informative repository strata "
            "(`repo_id` fixed effects) with Lin–Wei (1989) repository-clustered sandwich standard errors, "
            "small-sample $G/(G-1)$ & $t_{G-1}$ inference, calendar quarter controls, and agent-family indicators. "
            "Repo-invariant covariates (`regime_Managed_OO`, static `has_strict_shield`) are omitted from FE models "
            "to prevent repository-FE collinearity and evaluated instead via Between-Within Cox (`CoxPH_Pooled_Regime_Shield`).",
            "",
        ]
    )
    for model_name, _, _ in FE_MODEL_SPECS:
        fit = fe_models[model_name]
        lines.extend(
            [
                f"### {model_name} (`scope={fit.get('cohort_scope')}`)",
                "",
                f"- `n_obs={fit.get('n_obs', 0)}`, `n_events={fit.get('n_events', 0)}` "
                f"(`{fit.get('event_rate_pct', 0.0):.2f}%`), `repo_FEs={fit.get('n_repo_fixed_effects', 0)}`, "
                f"`clusters G={fit.get('n_clusters', 0)}`, `converged={fit.get('converged', False)}`, "
                f"`McFadden R2={fit.get('mcfadden_r2', 0.0):.4f}`, "
                f"`LR chi2={fit.get('lr_chi2', 0.0):.3f}` (`p={_fmt_p(fit.get('lr_p_value'))}`)",
                "",
                "| Feature | Coef | Cluster SE (Naive SE) | z-stat | OR (95% CI) | Cluster p (t-df p) | BH-FDR q |",
                "| :--- | :---: | :---: | :---: | :--- | :---: | :---: |",
            ]
        )
        for c in fit.get("coefficients", []):
            or_ci = f"{c['odds_ratio']:.3f} ({c['or_ci95_low']:.3f}–{c['or_ci95_high']:.3f})"
            q_str = _fmt_p(c.get("bh_fdr_q")) if c.get("bh_fdr_q") is not None else "—"
            se_str = f"{c['se']:.4f} ({c.get('naive_se', c['se']):.4f})"
            p_str = f"{_fmt_p(c['p_value'])} ({_fmt_p(c.get('t_df_p_value'))})"
            lines.append(
                f"| `{c['feature']}` | {c['coef']:+.4f} | {se_str} | {c['z_stat']:+.3f} | "
                f"{or_ci} | {p_str} | {q_str} |"
            )
        lines.append("")

    # Section 8: Methodological Limitations
    lines.extend(
        [
            "## 8. Methodological Limitations & Threats to Validity",
            "",
            "1. **Construct Validity:** SZZ 14d/30d bugfix linkage relies on commit-message heuristics and "
            "blame/file attribution across bare-git clones; Clean Primary Cohort hygiene excludes non-source PRs "
            "(`src_files_count == 0`), automated bot baselines, and non-application docs/tutorial repositories, while "
            "cold-file stratification (`pre_pr_30d_hotspot_fixes == 0`) and `pr_touches_target_lang == 1` isolate "
            "true language-specific defect escape.",
            "2. **Internal Validity:** Paired intra-repository Mantel-Haenszel (`min >= 1` and `min >= 3` sensitivity), "
            "explicit `repo_id` fixed-effects logistic regressions, and repo-stratified / Between-Within Mundlak Cox PH "
            "models hold project architecture, calendar quarter, agent family, and hotspot history constant, with "
            "Lin–Wei (1989) repository-clustered sandwich variance preventing within-repo residual correlation inflation.",
            "3. **External Validity:** Sampled repositories represent active open-source Java, C#, Go, and Rust systems "
            "(>= 100 stars curated or manifest-pinned); closed-source enterprise monoliths with stricter internal CI gates "
            "may exhibit lower baseline defect escape.",
            "4. **Conclusion Validity:** Every primary and secondary hypothesis p-value uses repository-clustered "
            "inference alongside small-sample $t_{G-1}$ p-values, Benjamini-Hochberg FDR (`bh_fdr_q`), and achieved "
            "statistical power (`two_prop_z_test`) to prevent over-claiming underpowered cells.",
            "",
        ]
    )
    return "\n".join(lines)


def run_m05(paths: PolyglotPathConfig | None = None) -> dict[str, Any]:
    """Execute Module m05 statistical synthesis, CSV/JSON exports, and Markdown report generation."""
    if paths is None:
        paths = get_polyglot_paths()
    paths.ensure_dirs()

    log, ts_log = setup_verbose_logger(
        "m05_statistical_synthesis_and_report",
        paths.logs_dir,
        cumulative_filename="polyglot_execution.log",
    )
    log.info("Starting Module m05 statistical synthesis (log=%s)", ts_log)

    targets = _load_manifest_targets(paths.manifest_path, log)

    ledger_path = paths.tables_dir / "polyglot_szz_pr_ledger.csv"
    if not ledger_path.exists():
        log.error("Required SZZ PR ledger missing at %s", ledger_path)
        raise FileNotFoundError(f"Required input ledger not found: {ledger_path}")

    ledger_sha = compute_sha256(ledger_path)
    ledger_bytes = ledger_path.stat().st_size
    with ledger_path.open("r", encoding="utf-8") as f:
        raw_rows = list(csv.DictReader(f))
    log.info(
        "Ingested %s (bytes=%d, sha256=%s, raw_rows=%d)",
        ledger_path,
        ledger_bytes,
        ledger_sha,
        len(raw_rows),
    )

    rows, ledger_counts = _normalize_ledger_rows(raw_rows)
    log.info(
        "Applied Clean Primary Cohort filters: raw=%d, censored_30d_excl=%d, u30_raw=%d, "
        "non_source_excl=%d, human_bot_excl=%d, docs_repo_excl=%d, clean_u30_retained=%d (target_lang=%d)",
        ledger_counts["raw_rows"],
        ledger_counts["censored_30d_excluded"],
        ledger_counts["uncensored_30d_raw"],
        ledger_counts["non_source_prs_excluded"],
        ledger_counts["human_bot_baseline_excluded"],
        ledger_counts["docs_tutorial_repo_excluded"],
        ledger_counts["uncensored_30d_retained"],
        ledger_counts["clean_target_language_rows"],
    )
    for sample_idx, sample_row in enumerate(rows[:3]):
        log.info(
            "Sample uncensored PR #%d: repo=%s, pr=%s, lang=%s, cohort=%s, szz30=%d, shield=%d, cold=%d",
            sample_idx + 1,
            sample_row["repo_full_name"],
            sample_row["pr_number"],
            sample_row["target_language"],
            sample_row["cohort"],
            sample_row["szz_bugfix_30d"],
            sample_row["has_strict_shield"],
            sample_row["is_cold_file"],
        )

    clone_summary, clone_meta = _load_json_with_provenance(
        paths.results_dir / "tier2_clone_summary.json", log
    )
    shields_summary, shields_meta = _load_json_with_provenance(
        paths.results_dir / "polyglot_compiler_shields_summary.json", log
    )
    mech_summary, mech_meta = _load_json_with_provenance(
        paths.results_dir / "polyglot_bugfix_mechanisms_summary.json", log
    )
    tq_fp_summary, tq_fp_meta = _load_json_with_provenance(
        paths.results_dir / "polyglot_test_adaptedness_and_forcepush_summary.json", log
    )

    rq1_rows, pairing_stats = _compute_rq1_paired_mh(rows, log)
    rq3_rows = _compute_rq3_shield_contrasts(rows, log)
    rq4_rows = _extract_rq4_contrasts_from_summary(tq_fp_summary)
    all_mh_rows = rq1_rows + rq3_rows + rq4_rows

    fe_models = _run_fixed_effects_regressions(rows, log)
    mt_summary = _apply_unified_bh_fdr(all_mh_rows, fe_models, log)
    gap_audit = _build_gap_closure_audit(
        targets=targets,
        pairing_stats=pairing_stats,
        rows=rows,
        clone_summary=clone_summary,
        shields_summary=shields_summary,
        mech_summary=mech_summary,
        tq_fp_summary=tq_fp_summary,
        log=log,
    )

    # Export CSV 1: polyglot_mh_and_power_summary.csv
    mh_csv_path = paths.tables_dir / "polyglot_mh_and_power_summary.csv"
    write_csv_strict(mh_csv_path, MH_CSV_FIELDS, all_mh_rows)
    log.info(
        "Exported %s (%d rows, sha256=%s)",
        mh_csv_path,
        len(all_mh_rows),
        compute_sha256(mh_csv_path),
    )

    # Export CSV 2: polyglot_fixed_effects_regression_log.csv
    fe_csv_rows: list[dict[str, Any]] = []
    for model_name, _, _ in FE_MODEL_SPECS:
        fit = fe_models[model_name]
        for c in fit.get("coefficients", []):
            fe_csv_rows.append(
                {
                    "model_name": model_name,
                    "cohort_scope": fit.get("cohort_scope", ""),
                    "outcome": fit.get("outcome", "szz_bugfix_30d"),
                    "n_obs": fit.get("n_obs", 0),
                    "n_events": fit.get("n_events", 0),
                    "event_rate_pct": fit.get("event_rate_pct", 0.0),
                    "n_repo_fixed_effects": fit.get("n_repo_fixed_effects", 0),
                    "n_clusters": fit.get("n_clusters", c.get("n_clusters", 0)),
                    "converged": fit.get("converged", False),
                    "log_likelihood": fit.get("log_likelihood", 0.0),
                    "ll_null": fit.get("ll_null", 0.0),
                    "mcfadden_r2": fit.get("mcfadden_r2", 0.0),
                    "lr_chi2": fit.get("lr_chi2", 0.0),
                    "lr_p_value": fit.get("lr_p_value", 1.0),
                    "feature": c["feature"],
                    "coef": c["coef"],
                    "se": c["se"],
                    "naive_se": c.get("naive_se", c["se"]),
                    "z_stat": c["z_stat"],
                    "p_value": c["p_value"],
                    "naive_p_value": c.get("naive_p_value", c["p_value"]),
                    "t_df_p_value": c.get("t_df_p_value", ""),
                    "bh_fdr_q": c.get("bh_fdr_q") if c.get("bh_fdr_q") is not None else "",
                    "odds_ratio": c["odds_ratio"],
                    "or_ci95_low": c["or_ci95_low"],
                    "or_ci95_high": c["or_ci95_high"],
                }
            )
    fe_csv_path = paths.tables_dir / "polyglot_fixed_effects_regression_log.csv"
    write_csv_strict(fe_csv_path, FE_CSV_FIELDS, fe_csv_rows)
    log.info(
        "Exported %s (%d rows, sha256=%s)",
        fe_csv_path,
        len(fe_csv_rows),
        compute_sha256(fe_csv_path),
    )

    cox_models = _run_cox_ph_models(rows, paths.tables_dir, log)
    blame_summary, blame_meta = _load_json_with_provenance(
        paths.results_dir / "polyglot_line_blame_calibration_summary.json", log
    )
    szz_summary_path = paths.results_dir / "polyglot_szz_summary.json"
    szz_summary_data: dict[str, Any] = {}
    if szz_summary_path.exists():
        szz_summary_data, _ = _load_json_with_provenance(szz_summary_path, log)

    target_lang_u30_n = int(ledger_counts["clean_target_language_rows"])
    cox_pooled_n = int(
        cox_models.get("CoxPH_Pooled_WithinRepo_Interaction", {}).get("n_obs") or 0
    )
    pr_dedup = szz_summary_data.get("pr_load_and_dedup_stats", {})
    szz_match = szz_summary_data.get("szz_matching_and_churn_stats", {})
    tq_prov = {
        str(p.get("label", "")): int(p.get("rows") or 0)
        for p in tq_fp_summary.get("input_provenance", [])
        if isinstance(p, dict)
    }
    blame_eligible_total = sum(
        int(v.get("eligible", 0))
        for v in blame_summary.get("sampling_counts_by_cell", {}).values()
        if isinstance(v, dict)
    )
    attrition_conservation: dict[str, Any] = {
        "m00_tier2_bare_clone_roster": make_attrition_record(
            "m00_tier2_bare_clone_roster",
            int(clone_summary.get("total_roster_before_cap", 0)),
            int(clone_summary.get("clone_status_breakdown", {}).get("available_bare_clones", 0)),
            "Ranked Tier-2 polyglot & AgenticPRs roster to accessible anonymous bare clones.",
        ),
        "m01_compiler_shield_roster_scan": make_attrition_record(
            "m01_compiler_shield_roster_scan",
            int(shields_summary.get("unique_roster_repos", 0)),
            int(shields_summary.get("cloned_repos_scanned", 0)),
            "Unique roster repositories scanned locally for HEAD build/compiler/fitness shields.",
        ),
        "m03_szz_to_target_bugfix_cohort": make_attrition_record(
            "m03_szz_to_target_bugfix_cohort",
            int(mech_summary.get("metadata", {}).get("total_input_rows", 0)),
            int(mech_summary.get("metadata", {}).get("filtered_szz_bugfix_rows", 0)),
            "Uncensored-30d SZZ PRs filtered to target-language 30-day bugfix diffs classified by m03.",
        ),
        "m03b_stratified_line_blame_audit": make_attrition_record(
            "m03b_stratified_line_blame_audit",
            blame_eligible_total,
            int(blame_summary.get("overall", {}).get("n_audited", 0)),
            "Eligible non-revert target-language SZZ+ PRs sampled equally into 8-cell bounded line-blame audit.",
        ),
        "m04_agentic_prs_test_quality_szz_match": make_attrition_record(
            "m04_agentic_prs_test_quality_szz_match",
            tq_prov.get(
                "agentic_prs_test_quality",
                int(tq_fp_summary.get("part_a_test_quality_szz", {}).get("matched_prs_n", 0)),
            ),
            int(tq_fp_summary.get("part_a_test_quality_szz", {}).get("matched_prs_n", 0)),
            "Raw AgenticPRs test-quality rows matched to uncensored-30d polyglot SZZ ledger.",
        ),
        "m05_raw_ledger_to_u30": make_attrition_record(
            "m05_raw_ledger_to_u30",
            int(ledger_counts["raw_rows"]),
            int(ledger_counts["uncensored_30d_raw"]),
            "Raw polyglot SZZ ledger filtered strictly to uncensored_30d == 1.",
        ),
        "m05_u30_excl_non_source_prs": make_attrition_record(
            "m05_u30_excl_non_source_prs",
            int(ledger_counts["uncensored_30d_raw"]),
            int(ledger_counts["u30_after_src_filter"]),
            "Exclude non-source / test-only PRs (src_files_count == 0) where source SZZ cannot trigger.",
        ),
        "m05_u30_excl_human_bots": make_attrition_record(
            "m05_u30_excl_human_bots",
            int(ledger_counts["u30_after_src_filter"]),
            int(ledger_counts["u30_after_bot_filter"]),
            "Exclude automated bot accounts ([bot], maestro, is_bot_baseline == 1) from Human_Engineer baseline.",
        ),
        "m05_u30_excl_docs_tutorial_repos": make_attrition_record(
            "m05_u30_excl_docs_tutorial_repos",
            int(ledger_counts["u30_after_bot_filter"]),
            int(ledger_counts["uncensored_30d_retained"]),
            "Exclude non-application docs/tutorial repositories (dotnet-api-docs, generative-ai-for-beginners-dotnet).",
        ),
        "m05_u30_to_target_language_prs": make_attrition_record(
            "m05_u30_to_target_language_prs",
            int(ledger_counts["uncensored_30d_retained"]),
            target_lang_u30_n,
            "Clean Primary Cohort uncensored-30d PRs filtered to Java/C#/Go/Rust target-language PRs.",
        ),
    }
    if pr_dedup and szz_match:
        attrition_conservation["m02_corpus_dedup_pr_loading"] = make_attrition_record(
            "m02_corpus_dedup_pr_loading",
            int(pr_dedup["unique_prs_dedup"]) + int(pr_dedup["multi_corpus_overlaps"]),
            int(pr_dedup["unique_prs_dedup"]),
            "Raw cross-corpus PR rows deduplicated to unique (repo, pr_number) keys.",
        )
        attrition_conservation["m02_szz_merge_commit_matching"] = make_attrition_record(
            "m02_szz_merge_commit_matching",
            int(szz_match["prs_attempted"]),
            int(szz_match["prs_matched"]),
            "Deduplicated candidate PRs matched to uncensored-30d first-parent merge commits.",
        )
    if cox_pooled_n > 0:
        attrition_conservation["m05_target_lang_to_within_repo_cox"] = make_attrition_record(
            "m05_target_lang_to_within_repo_cox",
            target_lang_u30_n,
            cox_pooled_n,
            "Target-language uncensored-30d PRs inside paired shared repos evaluated by Stratified Cox PH.",
        )

    # Assemble strict finite JSON synthesis
    synthesis_raw: dict[str, Any] = {
        "metadata": {
            "generated_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "primary_censoring_filter": "uncensored_30d == 1",
            "ledger_counts": ledger_counts,
            "manifest_targets": targets,
            "inputs": {
                "polyglot_szz_pr_ledger": {
                    "path": str(ledger_path),
                    "exists": True,
                    "sha256": ledger_sha,
                    "bytes": ledger_bytes,
                },
                "tier2_clone_summary": clone_meta,
                "polyglot_compiler_shields_summary": shields_meta,
                "polyglot_bugfix_mechanisms_summary": mech_meta,
                "polyglot_line_blame_calibration_summary": blame_meta,
                "polyglot_test_adaptedness_and_forcepush_summary": tq_fp_meta,
            },
        },
        "attrition_conservation": attrition_conservation,
        "gap_closure_audit": gap_audit,
        "pairing_inventory": pairing_stats,
        "rq1_paired_mantel_haenszel": rq1_rows,
        "rq2_bugfix_mechanisms": mech_summary,
        "rq3_compensatory_shields": rq3_rows,
        "rq4_test_adaptedness_and_forcepush": {
            "contrasts": rq4_rows,
            "upstream_summary": tq_fp_summary,
        },
        "compiler_shields_upstream_summary": shields_summary,
        "tier2_clone_upstream_summary": clone_summary,
        "fixed_effects_logistic_regressions": fe_models,
        "cox_ph_regressions": cox_models,
        "line_blame_calibration": blame_summary,
        "multiple_testing_summary": mt_summary,
    }
    synthesis = _sanitize_json(synthesis_raw)

    json_path = paths.results_dir / "polyglot_statistical_synthesis.json"
    with json_path.open("w", encoding="utf-8") as f:
        json.dump(synthesis, f, indent=2, allow_nan=False)
    log.info("Exported %s (sha256=%s)", json_path, compute_sha256(json_path))

    attr_path = paths.results_dir / "attrition_summary.json"
    attr_payload = {
        "generated_utc": synthesis["metadata"]["generated_utc"],
        "source_synthesis_sha256": compute_sha256(json_path),
        "attrition_conservation": synthesis["attrition_conservation"],
    }
    with attr_path.open("w", encoding="utf-8") as f:
        json.dump(attr_payload, f, indent=2, allow_nan=False)
    log.info("Synchronized standalone attrition ledger %s (sha256=%s)", attr_path, compute_sha256(attr_path))

    # Export Markdown report
    report_md = _render_markdown_report(
        synthesis=synthesis,
        mh_rows=all_mh_rows,
        fe_models=fe_models,
        mech_summary=mech_summary,
        tq_fp_summary=tq_fp_summary,
        shields_summary=shields_summary,
    )
    extra_md = _render_cox_and_blame_sections(cox_models=cox_models, blame_summary=blame_summary)
    if extra_md:
        lim_marker = "## 8. Methodological Limitations & Threats to Validity"
        if lim_marker in report_md:
            report_md = report_md.replace(
                lim_marker,
                extra_md.rstrip() + "\n\n---\n\n## 10. Methodological Limitations & Threats to Validity",
                1,
            )
        else:
            report_md = report_md.rstrip() + "\n\n" + extra_md + "\n"
    report_path = paths.results_dir / "POLYGLOT_MODERNIZATION_REPORT.md"
    report_path.write_text(report_md, encoding="utf-8")
    log.info("Exported %s (sha256=%s)", report_path, compute_sha256(report_path))

    return synthesis


def main() -> None:
    run_m05()


if __name__ == "__main__":
    main()
