#!/usr/bin/env python3
"""
Module m04: Test Adaptedness (G-05), Force-Push/Rework (NQ-04) & AgenticFlict Analysis
======================================================================================
Executes Part A (AgenticPRs `pr_test_quality.parquet` x clean Polyglot SZZ u30 with
`src_files_count >= 1`, excluding non-production doc repos and `[bot]`/`maestro`
Human_Engineer baselines, plus multivariable repo-clustered FE logistic regression)
and Part B (AIDev timestamp-verified `post_review_force_pushed` vs. `any_force_pushed`,
inline-review rework depth, repo-clustered FE logit across `All_Clean`/`Excl_hmislk_hmis`,
retired zero-conflict `AgenticFlict_SZZ` diagnostic, and global `AgenticFlict` x
`aidev_all_repo.parquet` repo-clustered logistic regression across Java/C#/Go/Rust).

Exports:
  - results/data_tables/polyglot_test_quality_szz_ledger.csv
  - results/data_tables/polyglot_forcepush_agenticflict_ledger.csv
  - results/polyglot_test_adaptedness_and_forcepush_summary.json
"""

from __future__ import annotations

import argparse
import csv
import datetime
import inspect
import json
import math
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

import duckdb
import numpy as np
from scipy import stats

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
    fit_fixed_effects_logistic_regression,
    fisher_exact_2x2,
    setup_verbose_logger,
    two_prop_z_test,
    wilson_ci,
    write_csv_strict,
)

_NON_PROD_EXCLUDED_REPOS = (
    "dotnet/dotnet-api-docs",
    "microsoft/generative-ai-for-beginners-dotnet",
)
_Z_975 = 1.959963984540054

_LANG_NORMALIZE_MAP: dict[str, str] = {
    "java": "Java",
    "csharp": "C#",
    "c#": "C#",
    "go": "Go",
    "golang": "Go",
    "rust": "Rust",
    "typescript": "TypeScript",
    "javascript": "JavaScript",
    "python": "Python",
    "cpp": "C++",
    "c++": "C++",
    "c": "C",
    "ruby": "Ruby",
    "php": "PHP",
    "kotlin": "Kotlin",
    "swift": "Swift",
    "scala": "Scala",
}


def _safe_rate(k: int, n: int) -> float | None:
    """Return percentage rounded to 2 decimal places, or None when n == 0."""
    return round(100.0 * k / n, 2) if n > 0 else None


def _wilson_pct(k: int, n: int) -> tuple[float, float]:
    """Return Wilson 95% CI scaled to [0, 100] percentages rounded to 2 decimals."""
    lo, hi = wilson_ci(k, n)
    return round(100.0 * lo, 2), round(100.0 * hi, 2)


def _normalize_language(raw_lang: str | None) -> str:
    """Normalize language aliases (e.g., 'csharp' -> 'C#') to canonical labels."""
    if raw_lang is None:
        return "Unknown"
    cleaned = str(raw_lang).strip()
    if not cleaned:
        return "Unknown"
    low = cleaned.lower()
    if low in ("unknown", "none", "null", "na", "n/a"):
        return "Unknown"
    return _LANG_NORMALIZE_MAP.get(low, cleaned)


def _map_regime(lang: str | None) -> str:
    """Map canonical language name to Polyglot language regime."""
    norm = _normalize_language(lang)
    return LANGUAGE_TO_REGIME.get(norm, "Other")


def _describe_columns(con: duckdb.DuckDBPyConnection, reader_sql: str) -> set[str]:
    """Inspect column names of a Parquet/CSV relation without loading rows."""
    rows = con.execute(f"DESCRIBE SELECT * FROM {reader_sql}").fetchall()
    return {str(r[0]) for r in rows}


def _log_input_provenance(
    con: duckdb.DuckDBPyConnection,
    label: str,
    filepath: Path,
    reader_kind: str,
    log: Any,
    required: bool = True,
) -> dict[str, Any]:
    """Verify input existence, log path/SHA-256/bytes/row count, and return metadata."""
    if not filepath.exists():
        msg = f"Input dataset '{label}' missing at {filepath}"
        if required:
            log.error(msg)
            raise FileNotFoundError(msg)
        log.warning("%s (optional — skipping)", msg)
        return {"label": label, "path": str(filepath), "exists": False, "rows": 0}

    sha = compute_sha256(filepath)
    size_bytes = filepath.stat().st_size
    if reader_kind == "parquet":
        n_rows = int(
            con.execute(f"SELECT COUNT(*) FROM read_parquet('{filepath.as_posix()}')").fetchone()[0]
        )
    elif reader_kind == "csv":
        n_rows = int(
            con.execute(
                f"SELECT COUNT(*) FROM read_csv_auto('{filepath.as_posix()}', header=true)"
            ).fetchone()[0]
        )
    else:
        raise ValueError(f"Unsupported reader_kind: {reader_kind}")

    log.info(
        "Input [%s]: path=%s | rows=%d | bytes=%d | sha256=%s",
        label,
        filepath,
        n_rows,
        size_bytes,
        sha,
    )
    return {
        "label": label,
        "path": str(filepath),
        "exists": True,
        "rows": n_rows,
        "size_bytes": size_bytes,
        "sha256": sha,
    }


def _build_contrast_record(
    *,
    panel: str,
    dimension: str,
    scope: str,
    contrast_name: str,
    arm1_label: str,
    k1: int,
    n1: int,
    arm2_label: str,
    k2: int,
    n2: int,
) -> dict[str, Any]:
    """Run two-proportion z-test + 2x2 Fisher exact test and return structured contrast dict."""
    z_res = two_prop_z_test(k1, n1, k2, n2)
    f_p = fisher_exact_2x2(k1, n1, k2, n2)
    return {
        "panel": panel,
        "dimension": dimension,
        "scope": scope,
        "contrast": contrast_name,
        "arm1_label": arm1_label,
        "arm2_label": arm2_label,
        **z_res,
        "fisher_p": float(f_p),
    }


def _apply_bh_fdr(contrasts: list[dict[str, Any]]) -> None:
    """Attach Benjamini-Hochberg FDR-adjusted q-values (z & Fisher) in-place."""
    if not contrasts:
        return
    p_z = [float(c["p_value"]) for c in contrasts]
    p_f = [float(c["fisher_p"]) for c in contrasts]
    q_z = bh_fdr(p_z)
    q_f = bh_fdr(p_f)
    for item, qz, qf in zip(contrasts, q_z, q_f):
        item["q_value_z"] = float(qz)
        item["q_value_fisher"] = float(qf)


def _norm_cdf_val(x: float) -> float:
    """Standard normal CDF without external dependencies."""
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def _sanitize_finite(obj: Any) -> Any:
    """Recursively replace non-finite floats with None so serialized JSON/CSV stays strict."""
    if isinstance(obj, float):
        return obj if math.isfinite(obj) else None
    if isinstance(obj, np.floating):
        val = float(obj)
        return val if math.isfinite(val) else None
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, dict):
        return {k: _sanitize_finite(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_sanitize_finite(v) for v in obj]
    return obj


def _fit_clustered_fe_logistic_regression(
    X_cov: np.ndarray,
    y: np.ndarray,
    cov_names: list[str],
    *,
    repo_ids: list[str] | None,
    cluster_ids: list[str] | None,
    model_name: str,
    cohort_scope: str,
    outcome: str,
    log: Any,
    cov_ridge: float = 1e-6,
    fe_ridge: float = 1e-3,
    min_stratum_obs: int = 2,
) -> dict[str, Any]:
    """
    Fit regularized logistic regression with optional repository fixed effects and
    Liang-Zeger cluster-robust standard errors.

    Drops zero-variance covariate columns before estimation to prevent singular ridge
    standard-error blowups (e.g., `log_hs` on Cold_Files_Only cohorts). Inspects
    `inspect.signature(fit_fixed_effects_logistic_regression)` and delegates directly
    with `cluster_ids=...` when supported by `stats_helpers.py`, falling back cleanly
    to an identical IRLS + vectorized cluster-sandwich computation otherwise.
    """
    n_input = int(len(y))
    if n_input < 10 or len(set(int(v) for v in y)) < 2:
        return {
            "model_name": model_name,
            "cohort_scope": cohort_scope,
            "outcome": outcome,
            "n_input": n_input,
            "n_obs": n_input,
            "n_events": int(np.sum(y)) if n_input else 0,
            "event_rate_pct": round(100.0 * float(np.mean(y)), 2) if n_input else 0.0,
            "n_repo_fixed_effects": 0,
            "n_clusters": len(set(cluster_ids)) if cluster_ids else 0,
            "se_type": "none",
            "dropped_zero_variance_covariates": [],
            "converged": False,
            "coefficients": [],
        }

    X_arr = np.asarray(X_cov, dtype=np.float64)
    y_arr = np.asarray(y, dtype=np.float64)

    active_idx: list[int] = []
    dropped_cols: list[str] = []
    for j, cname in enumerate(cov_names):
        col_vals = X_arr[:, j]
        if float(np.ptp(col_vals)) <= 1e-12:
            dropped_cols.append(cname)
        else:
            active_idx.append(j)

    if not active_idx:
        return {
            "model_name": model_name,
            "cohort_scope": cohort_scope,
            "outcome": outcome,
            "n_input": n_input,
            "n_obs": n_input,
            "n_events": int(np.sum(y_arr)),
            "event_rate_pct": round(100.0 * float(np.mean(y_arr)), 2),
            "n_repo_fixed_effects": 0,
            "n_clusters": len(set(cluster_ids)) if cluster_ids else 0,
            "se_type": "none",
            "dropped_zero_variance_covariates": dropped_cols,
            "converged": False,
            "coefficients": [],
        }

    X_active = X_arr[:, active_idx]
    active_names = [cov_names[j] for j in active_idx]

    sig = inspect.signature(fit_fixed_effects_logistic_regression)
    if "cluster_ids" in sig.parameters:
        fit = fit_fixed_effects_logistic_regression(
            X_cov=X_active,
            y=y_arr,
            cov_names=active_names,
            repo_ids=repo_ids,
            cluster_ids=cluster_ids,
            cov_ridge=cov_ridge,
            fe_ridge=fe_ridge,
            min_stratum_obs=min_stratum_obs,
        )
        fit["model_name"] = model_name
        fit["cohort_scope"] = cohort_scope
        fit["outcome"] = outcome
        fit["n_input"] = n_input
        fit.setdefault("n_clusters", len(set(cluster_ids)) if cluster_ids else 0)
        fit.setdefault("se_type", "repo_clustered_sandwich" if cluster_ids else "hessian_model_based")
        fit["dropped_zero_variance_covariates"] = dropped_cols
        log.info(
            "FE/Clustered Logit [%s | scope=%s]: n_obs=%d (input=%d), events=%d (%.2f%%), "
            "repo_FEs=%d, clusters=%d, se_type=%s, conv=%s, R2=%.4f, dropped=%s",
            model_name,
            cohort_scope,
            int(fit.get("n_obs", 0)),
            n_input,
            int(fit.get("n_events", 0)),
            float(fit.get("event_rate_pct", 0.0)),
            int(fit.get("n_repo_fixed_effects", 0)),
            int(fit.get("n_clusters", 0)),
            fit.get("se_type", "unknown"),
            bool(fit.get("converged", False)),
            float(fit.get("mcfadden_r2", 0.0)),
            dropped_cols,
        )
        return fit

    # Fallback path matching stats_helpers IRLS while adding Liang-Zeger cluster-robust SEs
    keep_mask = np.ones(n_input, dtype=bool)
    fe_cols: list[np.ndarray] = []
    fe_names: list[str] = []

    if repo_ids is not None:
        by_repo: dict[str, list[int]] = {}
        for idx, rid in enumerate(repo_ids):
            by_repo.setdefault(str(rid), []).append(idx)
        informative_repos = sorted(
            rid
            for rid, idxs in by_repo.items()
            if len(idxs) >= min_stratum_obs and len({int(y_arr[i]) for i in idxs}) == 2
        )
        inf_set = set(informative_repos)
        keep_mask = np.array([str(rid) in inf_set for rid in repo_ids], dtype=bool)
        if int(np.sum(keep_mask)) >= 15 and len(informative_repos) >= 2:
            kept_rids = [str(rid) for rid, m in zip(repo_ids, keep_mask) if m]
            for rid in informative_repos[1:]:
                fe_cols.append(np.array([1.0 if r == rid else 0.0 for r in kept_rids], dtype=np.float64))
                fe_names.append(f"fe_repo::{rid}")
        else:
            keep_mask = np.ones(n_input, dtype=bool)

    X_sub = X_active[keep_mask]
    y_sub = y_arr[keep_mask]
    n_sub = int(len(y_sub))
    if n_sub < 10 or len(set(int(v) for v in y_sub)) < 2:
        return {
            "model_name": model_name,
            "cohort_scope": cohort_scope,
            "outcome": outcome,
            "n_input": n_input,
            "n_obs": n_sub,
            "n_events": int(np.sum(y_sub)) if n_sub else 0,
            "event_rate_pct": round(100.0 * float(np.mean(y_sub)), 2) if n_sub else 0.0,
            "n_repo_fixed_effects": 0,
            "n_clusters": 0,
            "se_type": "none",
            "dropped_zero_variance_covariates": dropped_cols,
            "converged": False,
            "coefficients": [],
        }

    cols = [np.ones(n_sub, dtype=np.float64), X_sub]
    if fe_cols:
        cols.extend(col[:, None] for col in fe_cols)
    X_design = np.column_stack(cols)
    all_names = ["intercept"] + active_names + fe_names
    k = X_design.shape[1]

    pen_diag = np.zeros(k, dtype=np.float64)
    pen_diag[1 : 1 + len(active_names)] = cov_ridge
    pen_diag[1 + len(active_names) :] = fe_ridge
    pen = np.diag(pen_diag)

    beta = np.zeros(k, dtype=np.float64)
    p_bar = float(np.clip(np.mean(y_sub), 1e-6, 1.0 - 1e-6))
    beta[0] = math.log(p_bar / (1.0 - p_bar))

    converged = False
    for _ in range(80):
        eta = np.clip(X_design @ beta, -25.0, 25.0)
        mu = 1.0 / (1.0 + np.exp(-eta))
        w = np.clip(mu * (1.0 - mu), 1e-9, 0.25)
        grad = X_design.T @ (y_sub - mu) - (pen @ beta)
        H = (X_design.T * w) @ X_design + pen
        try:
            step = np.linalg.solve(H, grad)
        except np.linalg.LinAlgError:
            step = np.linalg.lstsq(H + np.eye(k) * 1e-4, grad, rcond=None)[0]
        max_step = float(np.max(np.abs(step)))
        if max_step > 4.0:
            step = step * (4.0 / max_step)
        beta_new = beta + step
        if float(np.max(np.abs(beta_new - beta))) < 1e-7:
            beta = beta_new
            converged = True
            break
        beta = beta_new

    eta = np.clip(X_design @ beta, -25.0, 25.0)
    mu = 1.0 / (1.0 + np.exp(-eta))
    w = np.clip(mu * (1.0 - mu), 1e-9, 0.25)
    H = (X_design.T * w) @ X_design + pen
    H_inv = np.linalg.pinv(H)
    se_vec = np.sqrt(np.maximum(1e-18, np.diag(H_inv)))
    se_type = "hessian_model_based"
    n_clusters = 0

    if cluster_ids is not None:
        c_sub = [str(cid) for cid, m in zip(cluster_ids, keep_mask) if m]
        uniq_c: dict[str, int] = {}
        c_idx = np.empty(n_sub, dtype=np.int64)
        for row_i, cid in enumerate(c_sub):
            mapped = uniq_c.get(cid)
            if mapped is None:
                mapped = len(uniq_c)
                uniq_c[cid] = mapped
            c_idx[row_i] = mapped
        n_clusters = len(uniq_c)
        if n_clusters >= 2:
            scores = X_design * (y_sub - mu)[:, None]
            s_clust = np.zeros((n_clusters, k), dtype=np.float64)
            np.add.at(s_clust, c_idx, scores)
            meat = s_clust.T @ s_clust
            scale = (n_clusters / (n_clusters - 1.0)) * ((n_sub - 1.0) / max(1.0, n_sub - k))
            v_clust = scale * (H_inv @ meat @ H_inv)
            se_vec = np.sqrt(np.maximum(1e-18, np.diag(v_clust)))
            se_type = "repo_clustered_sandwich"

    ll_full = float(
        np.sum(
            y_sub * np.log(np.clip(mu, 1e-12, 1.0))
            + (1.0 - y_sub) * np.log(np.clip(1.0 - mu, 1e-12, 1.0))
        )
    )
    ll_null = float(n_sub * (p_bar * math.log(p_bar) + (1.0 - p_bar) * math.log(1.0 - p_bar)))
    mcfadden_r2 = 1.0 - (ll_full / ll_null) if ll_null < 0 else 0.0
    lr_stat = max(0.0, 2.0 * (ll_full - ll_null))
    lr_p = float(stats.chi2.sf(lr_stat, df=max(1, k - 1)))

    report_count = 1 + len(active_names)
    coefs: list[dict[str, Any]] = []
    for idx in range(report_count):
        nm = all_names[idx]
        b = float(beta[idx])
        s = float(se_vec[idx])
        z = b / s if s > 0 else 0.0
        pv = 2.0 * (1.0 - _norm_cdf_val(abs(z)))
        or_val = math.exp(min(30.0, max(-30.0, b)))
        ci_lo = math.exp(min(30.0, max(-30.0, b - _Z_975 * s)))
        ci_hi = math.exp(min(30.0, max(-30.0, b + _Z_975 * s)))
        coefs.append(
            {
                "feature": nm,
                "coef": round(b, 5),
                "se": round(s, 5),
                "z_stat": round(z, 3),
                "p_value": float(pv),
                "odds_ratio": round(or_val, 4),
                "or_ci95_low": round(ci_lo, 4),
                "or_ci95_high": round(ci_hi, 4),
            }
        )

    res = {
        "model_name": model_name,
        "cohort_scope": cohort_scope,
        "outcome": outcome,
        "n_input": n_input,
        "n_obs": n_sub,
        "n_events": int(np.sum(y_sub)),
        "event_rate_pct": round(100.0 * float(np.mean(y_sub)), 2),
        "n_repo_fixed_effects": len(fe_names) + (1 if fe_names else 0),
        "n_clusters": n_clusters,
        "se_type": se_type,
        "dropped_zero_variance_covariates": dropped_cols,
        "converged": converged,
        "log_likelihood": round(ll_full, 3),
        "ll_null": round(ll_null, 3),
        "mcfadden_r2": round(mcfadden_r2, 4),
        "lr_chi2": round(lr_stat, 3),
        "lr_p_value": lr_p,
        "coefficients": coefs,
    }
    log.info(
        "FE/Clustered Logit [%s | scope=%s]: n_obs=%d (input=%d), events=%d (%.2f%%), "
        "repo_FEs=%d, clusters=%d, se_type=%s, conv=%s, R2=%.4f, dropped=%s",
        model_name,
        cohort_scope,
        res["n_obs"],
        n_input,
        res["n_events"],
        res["event_rate_pct"],
        res["n_repo_fixed_effects"],
        n_clusters,
        se_type,
        converged,
        res["mcfadden_r2"],
        dropped_cols,
    )
    return res


def _attach_fe_bh_fdr(models: dict[str, dict[str, Any]]) -> None:
    """Attach BH-FDR q-values across all non-intercept coefficients in a model family."""
    targets: list[tuple[str, int]] = []
    p_vals: list[float] = []
    for m_name, fit in models.items():
        for idx, c in enumerate(fit.get("coefficients", [])):
            if c.get("feature") == "intercept":
                c["bh_fdr_q"] = None
                continue
            targets.append((m_name, idx))
            p_vals.append(float(c["p_value"]))
    if not p_vals:
        return
    q_vals = bh_fdr(p_vals)
    for (m_name, idx), qv in zip(targets, q_vals):
        models[m_name]["coefficients"][idx]["bh_fdr_q"] = float(qv)


def _log_fe_model_coefficients(
    prefix: str,
    models: dict[str, dict[str, Any]],
    log: Any,
) -> None:
    """Log non-intercept coefficients with OR, 95% CI, SE, p-value, and BH-FDR q-value."""
    for scope_key, fit in models.items():
        for c in fit.get("coefficients", []):
            if c["feature"] == "intercept":
                continue
            q_val = c.get("bh_fdr_q")
            log.info(
                "%s [%s] %s: OR=%.4f (95%% CI %.4f-%.4f) | SE=%.4f | z=%.3f | p=%.4g | q=%.4g",
                prefix,
                scope_key,
                c["feature"],
                c["odds_ratio"],
                c["or_ci95_low"],
                c["or_ci95_high"],
                c["se"],
                c["z_stat"],
                c["p_value"],
                float(q_val) if q_val is not None else 1.0,
            )


def _prepare_szz_u30_view(
    con: duckdb.DuckDBPyConnection,
    paths: PolyglotPathConfig,
    log: Any,
) -> dict[str, Any]:
    """
    Create normalized, deduplicated TEMP VIEWs `v_m04_szz_u30` and `v_m04_szz_u30_clean`
    from `polyglot_szz_pr_ledger.csv` filtered strictly to `uncensored_30d == 1`,
    exposing `src_files_count`, `diff_churn`, `files_changed`, and `agent_name`.

    `v_m04_szz_u30_clean` enforces `src_files_count >= 1` and excludes non-production
    doc repos (`dotnet/dotnet-api-docs`, `microsoft/generative-ai-for-beginners-dotnet`)
    as well as `[bot]` / `maestro` `Human_Engineer` baselines.
    """
    f_szz = paths.tables_dir / "polyglot_szz_pr_ledger.csv"
    f_shields = paths.tables_dir / "polyglot_compiler_shields_ledger.csv"
    f_repo = paths.scratch_dir / "aidev" / "repository.parquet"
    f_all_repo = paths.scratch_dir / "aidev" / "aidev_all_repo.parquet"

    szz_cols = _describe_columns(con, f"read_csv_auto('{f_szz.as_posix()}', header=true)")
    log.info("Detected columns in polyglot_szz_pr_ledger.csv: %s", sorted(szz_cols))

    if "uncensored_30d" not in szz_cols:
        raise KeyError("polyglot_szz_pr_ledger.csv missing required column 'uncensored_30d'")

    # Optional enrichment from m01 compiler shields ledger
    has_shields = f_shields.exists()
    shield_tier_col = None
    if has_shields:
        shield_cols = _describe_columns(
            con, f"read_csv_auto('{f_shields.as_posix()}', header=true)"
        )
        for cand in ("guardrail_tier", "shield_tier", "constraint_tier"):
            if cand in shield_cols:
                shield_tier_col = cand
                break

    lang_sources: list[str] = []
    if "repo_language" in szz_cols:
        lang_sources.append("NULLIF(TRIM(CAST(s.repo_language AS VARCHAR)), '')")
    if "language" in szz_cols:
        lang_sources.append("NULLIF(TRIM(CAST(s.language AS VARCHAR)), '')")
    lang_sources.append("NULLIF(TRIM(CAST(r.language AS VARCHAR)), '')")
    lang_sources.append("NULLIF(TRIM(CAST(ar.language AS VARCHAR)), '')")
    lang_expr = f"COALESCE({', '.join(lang_sources)}, 'Unknown')"

    tier_sources: list[str] = []
    if "guardrail_tier" in szz_cols:
        tier_sources.append("NULLIF(TRIM(CAST(s.guardrail_tier AS VARCHAR)), '')")
    if "constraint_tier" in szz_cols:
        tier_sources.append("NULLIF(TRIM(CAST(s.constraint_tier AS VARCHAR)), '')")
    if has_shields and shield_tier_col:
        tier_sources.append(f"NULLIF(TRIM(CAST(sh.{shield_tier_col} AS VARCHAR)), '')")
    tier_expr = (
        f"COALESCE({', '.join(tier_sources)}, 'Unknown')" if tier_sources else "'Unknown'"
    )

    if "pr_url" in szz_cols:
        pr_url_expr = (
            "COALESCE(NULLIF(TRIM(CAST(s.pr_url AS VARCHAR)), ''), "
            "'https://github.com/' || s.repo_full_name || '/pull/' || CAST(s.pr_number AS VARCHAR))"
        )
    else:
        pr_url_expr = (
            "'https://github.com/' || s.repo_full_name || '/pull/' || CAST(s.pr_number AS VARCHAR)"
        )

    if "author_origin" in szz_cols:
        author_expr = "COALESCE(NULLIF(TRIM(CAST(s.author_origin AS VARCHAR)), ''), 'Unknown')"
    elif "corpus" in szz_cols:
        author_expr = (
            "CASE WHEN LOWER(CAST(s.corpus AS VARCHAR)) LIKE '%human%' "
            "THEN 'Human_Engineer' ELSE 'Coding_Agent' END"
        )
    else:
        author_expr = "'Unknown'"

    hotspot_expr = (
        "COALESCE(CAST(s.pre_pr_30d_hotspot_fixes AS BIGINT), 0)"
        if "pre_pr_30d_hotspot_fixes" in szz_cols
        else "0::BIGINT"
    )
    if "pre_pr_30d_hotspot_fixes" not in szz_cols:
        log.warning("polyglot_szz_pr_ledger.csv missing 'pre_pr_30d_hotspot_fixes'; defaulting to 0.")

    src_files_expr = (
        "COALESCE(CAST(s.src_files_count AS BIGINT), 0)"
        if "src_files_count" in szz_cols
        else "1::BIGINT"
    )
    diff_churn_expr = (
        "COALESCE(CAST(s.diff_churn AS DOUBLE), 0.0)"
        if "diff_churn" in szz_cols
        else "0.0::DOUBLE"
    )
    files_changed_expr = (
        "COALESCE(CAST(s.files_changed AS BIGINT), 0)"
        if "files_changed" in szz_cols
        else "0::BIGINT"
    )
    agent_name_expr = (
        "COALESCE(NULLIF(TRIM(CAST(s.agent_name AS VARCHAR)), ''), 'unknown')"
        if "agent_name" in szz_cols
        else "'unknown'"
    )

    surv30_expr = (
        "CAST(s.file_survival_30d_pct AS DOUBLE)"
        if "file_survival_30d_pct" in szz_cols
        else "NULL::DOUBLE"
    )
    u60_expr = "COALESCE(CAST(s.uncensored_60d AS BIGINT), 0)" if "uncensored_60d" in szz_cols else "0::BIGINT"
    k60_expr = (
        "CAST(s.fix_induces_fix_k60d AS DOUBLE)"
        if "fix_induces_fix_k60d" in szz_cols
        else "NULL::DOUBLE"
    )
    task_expr = (
        "COALESCE(NULLIF(TRIM(CAST(s.task_type AS VARCHAR)), ''), 'unknown')"
        if "task_type" in szz_cols
        else "'unknown'"
    )

    non_prod_sql = ", ".join(f"'{repo}'" for repo in _NON_PROD_EXCLUDED_REPOS)

    shields_join = ""
    if has_shields and shield_tier_col:
        shields_join = f"""
            LEFT JOIN (
                SELECT LOWER(repo_full_name) AS repo_l, ANY_VALUE({shield_tier_col}) AS {shield_tier_col}
                FROM read_csv_auto('{f_shields.as_posix()}', header=true)
                GROUP BY 1
            ) sh ON LOWER(s.repo_full_name) = sh.repo_l
        """

    raw_u30_count = int(
        con.execute(
            f"SELECT COUNT(*) FROM read_csv_auto('{f_szz.as_posix()}', header=true) "
            "WHERE uncensored_30d = 1"
        ).fetchone()[0]
    )

    con.execute(f"""
        CREATE OR REPLACE TEMP VIEW v_m04_szz_u30 AS
        WITH enriched AS (
            SELECT
                TRIM(CAST(s.repo_full_name AS VARCHAR)) AS repo_full_name,
                LOWER(TRIM(CAST(s.repo_full_name AS VARCHAR))) AS repo_l,
                CAST(s.pr_number AS BIGINT) AS pr_number,
                {pr_url_expr} AS pr_url,
                {lang_expr} AS raw_repo_language,
                {author_expr} AS author_origin,
                {agent_name_expr} AS agent_name,
                {tier_expr} AS guardrail_tier,
                {src_files_expr} AS src_files_count,
                {diff_churn_expr} AS diff_churn,
                {files_changed_expr} AS files_changed,
                {hotspot_expr} AS pre_pr_30d_hotspot_fixes,
                COALESCE(CAST(s.szz_bugfix_14d AS BIGINT), 0) AS szz_bugfix_14d,
                COALESCE(CAST(s.szz_bugfix_30d AS BIGINT), 0) AS szz_bugfix_30d,
                {surv30_expr} AS file_survival_30d_pct,
                {u60_expr} AS uncensored_60d,
                {k60_expr} AS fix_induces_fix_k60d,
                {task_expr} AS task_type
            FROM read_csv_auto('{f_szz.as_posix()}', header=true) s
            LEFT JOIN read_parquet('{f_repo.as_posix()}') r
              ON LOWER(TRIM(CAST(s.repo_full_name AS VARCHAR))) = LOWER(r.full_name)
            LEFT JOIN read_parquet('{f_all_repo.as_posix()}') ar
              ON LOWER(TRIM(CAST(s.repo_full_name AS VARCHAR))) = LOWER(ar.full_name)
            {shields_join}
            WHERE s.uncensored_30d = 1
        ),
        deduped AS (
            SELECT *
            FROM enriched
            QUALIFY ROW_NUMBER() OVER (
                PARTITION BY repo_l, pr_number
                ORDER BY szz_bugfix_30d DESC, szz_bugfix_14d DESC
            ) = 1
        )
        SELECT
            *,
            CASE WHEN repo_l IN ({non_prod_sql}) THEN 1 ELSE 0 END AS is_non_prod_repo,
            CASE
                WHEN author_origin = 'Human_Engineer'
                 AND (
                     LOWER(agent_name) LIKE '%[bot]%'
                     OR LOWER(agent_name) LIKE '%maestro%'
                     OR LOWER(agent_name) = 'dotnet-bot'
                     OR LOWER(agent_name) LIKE '%-bot'
                 )
                THEN 1 ELSE 0
            END AS is_human_bot,
            CASE WHEN src_files_count < 1 THEN 1 ELSE 0 END AS is_src_zero
        FROM deduped
    """)

    con.execute("""
        CREATE OR REPLACE TEMP VIEW v_m04_szz_u30_clean AS
        SELECT *
        FROM v_m04_szz_u30
        WHERE src_files_count >= 1
          AND is_non_prod_repo = 0
          AND is_human_bot = 0
    """)

    counts_row = con.execute("""
        SELECT
            COUNT(*) AS dedup_n,
            SUM(is_src_zero) AS src0_n,
            SUM(is_non_prod_repo) AS non_prod_n,
            SUM(is_human_bot) AS human_bot_n,
            SUM(CASE WHEN src_files_count >= 1 AND is_non_prod_repo = 0 AND is_human_bot = 0 THEN 1 ELSE 0 END) AS clean_n
        FROM v_m04_szz_u30
    """).fetchone()
    dedup_u30_count = int(counts_row[0] or 0)
    src0_count = int(counts_row[1] or 0)
    non_prod_count = int(counts_row[2] or 0)
    human_bot_count = int(counts_row[3] or 0)
    clean_u30_count = int(counts_row[4] or 0)

    origin_dist_all = con.execute(
        "SELECT author_origin, COUNT(*) FROM v_m04_szz_u30 GROUP BY 1 ORDER BY 2 DESC"
    ).fetchall()
    origin_dist_clean = con.execute(
        "SELECT author_origin, COUNT(*) FROM v_m04_szz_u30_clean GROUP BY 1 ORDER BY 2 DESC"
    ).fetchall()
    sample_rows = con.execute(
        "SELECT repo_full_name, pr_number, raw_repo_language, author_origin, agent_name, "
        "src_files_count, diff_churn, files_changed, guardrail_tier, pre_pr_30d_hotspot_fixes, szz_bugfix_30d "
        "FROM v_m04_szz_u30_clean ORDER BY repo_full_name, pr_number LIMIT 3"
    ).fetchall()

    log.info(
        "Prepared v_m04_szz_u30 -> v_m04_szz_u30_clean: raw_u30=%d | dedup_u30=%d | "
        "excluded_total=%d (src0=%d, non_prod=%d, human_bot=%d) | clean_u30=%d | clean_origin=%s",
        raw_u30_count,
        dedup_u30_count,
        dedup_u30_count - clean_u30_count,
        src0_count,
        non_prod_count,
        human_bot_count,
        clean_u30_count,
        origin_dist_clean,
    )
    log.info("Sample v_m04_szz_u30_clean records (top 3): %s", sample_rows)
    return {
        "raw_uncensored_30d_rows": raw_u30_count,
        "deduplicated_uncensored_30d_rows": dedup_u30_count,
        "excluded_src_files_zero": src0_count,
        "excluded_non_prod_repo": non_prod_count,
        "excluded_human_bot": human_bot_count,
        "excluded_total_src0_nonprod_bot": dedup_u30_count - clean_u30_count,
        "clean_uncensored_30d_rows": clean_u30_count,
        "author_origin_counts_all": {str(r[0]): int(r[1]) for r in origin_dist_all},
        "author_origin_counts": {str(r[0]): int(r[1]) for r in origin_dist_clean},
    }


def _run_part_a_test_quality(
    con: duckdb.DuckDBPyConnection,
    paths: PolyglotPathConfig,
    log: Any,
) -> dict[str, Any]:
    """
    Part A (G-05): Join `v_m04_szz_u30_clean` (`src_files_count >= 1`, excluding
    non-production doc repos and `[bot]`/`maestro` Human_Engineer baselines) with
    `agentic_prs/pr_test_quality.parquet`, export `polyglot_test_quality_szz_ledger.csv`,
    compute stratified TestQuality_SZZ contrasts & Assertion_Count_Bins, log exact
    `N_all -> N_excluded_src0_bot -> N_clean` attrition, and fit multivariable
    repo-clustered FE logistic regression across `All_Clean`, `Cold_Clean`,
    `Target4_Clean`, and `Target4_Cold_Clean`.
    """
    log.info("=== Part A (G-05): Test Adaptedness & Assertion Quality x Clean Polyglot SZZ u30 ===")
    f_tq = paths.scratch_dir / "agentic_prs" / "pr_test_quality.parquet"

    # Diagnostic attrition over unfiltered v_m04_szz_u30 vs v_m04_szz_u30_clean
    attr_row = con.execute(f"""
        SELECT
            COUNT(*) AS matched_all_u30,
            SUM(s.is_src_zero) AS matched_src0,
            SUM(s.is_non_prod_repo) AS matched_non_prod,
            SUM(s.is_human_bot) AS matched_human_bot,
            SUM(CASE WHEN s.src_files_count >= 1 AND s.is_non_prod_repo = 0 AND s.is_human_bot = 0 THEN 1 ELSE 0 END) AS matched_clean_u30,
            SUM(CASE WHEN s.is_src_zero = 1 THEN s.szz_bugfix_30d ELSE 0 END) AS src0_b30,
            SUM(CASE WHEN s.is_src_zero = 1 AND tq.adapted THEN 1 ELSE 0 END) AS src0_adapted_true,
            SUM(CASE WHEN s.is_src_zero = 1 AND NOT tq.adapted THEN 1 ELSE 0 END) AS src0_adapted_false
        FROM v_m04_szz_u30 s
        JOIN read_parquet('{f_tq.as_posix()}') tq
          ON s.repo_l = LOWER(tq.repo_name)
         AND s.pr_number = tq.number
    """).fetchone()

    matched_all_u30_n = int(attr_row[0] or 0)
    matched_src0_n = int(attr_row[1] or 0)
    matched_non_prod_n = int(attr_row[2] or 0)
    matched_human_bot_n = int(attr_row[3] or 0)
    matched_clean_u30_n = int(attr_row[4] or 0)
    matched_excluded_n = matched_all_u30_n - matched_clean_u30_n
    src0_b30_k = int(attr_row[5] or 0)
    src0_adapted_true_n = int(attr_row[6] or 0)
    src0_adapted_false_n = int(attr_row[7] or 0)

    log.info(
        "Part A attrition (AgenticPRs x SZZ u30): N_all=%d -> N_excluded_src0_bot=%d "
        "(src0=%d, non_prod=%d, human_bot=%d) -> N_clean=%d | src0_artifact: b30=%d/%d (%.2f%%), "
        "adapted_true=%d, adapted_false=%d",
        matched_all_u30_n,
        matched_excluded_n,
        matched_src0_n,
        matched_non_prod_n,
        matched_human_bot_n,
        matched_clean_u30_n,
        src0_b30_k,
        matched_src0_n,
        _safe_rate(src0_b30_k, matched_src0_n) or 0.0,
        src0_adapted_true_n,
        src0_adapted_false_n,
    )

    raw_matched = con.execute(f"""
        SELECT
            s.repo_full_name,
            s.pr_number,
            s.pr_url,
            s.raw_repo_language,
            tq.language AS tq_language,
            s.author_origin,
            s.agent_name,
            tq.is_agent,
            tq.adapted,
            tq.trivial,
            tq.specific,
            tq.relevant,
            tq.assertion_count,
            tq.n_test_files,
            s.src_files_count,
            s.diff_churn,
            s.files_changed,
            s.pre_pr_30d_hotspot_fixes,
            s.szz_bugfix_14d,
            s.szz_bugfix_30d,
            s.guardrail_tier
        FROM v_m04_szz_u30_clean s
        JOIN read_parquet('{f_tq.as_posix()}') tq
          ON s.repo_l = LOWER(tq.repo_name)
         AND s.pr_number = tq.number
        ORDER BY s.repo_full_name, s.pr_number
    """).fetchall()

    matched_rows: list[tuple[Any, ...]] = []
    ledger_csv_rows: list[dict[str, Any]] = []
    for row in raw_matched:
        (
            repo_full_name,
            pr_number,
            pr_url,
            raw_repo_lang,
            tq_lang,
            author_origin,
            agent_name,
            is_agent,
            adapted,
            trivial,
            specific,
            relevant,
            assertion_count,
            n_test_files,
            src_files_count,
            diff_churn,
            files_changed,
            pre_hotspot,
            b14,
            b30,
            guardrail_tier,
        ) = row
        norm_repo_lang = _normalize_language(raw_repo_lang)
        if norm_repo_lang == "Unknown":
            norm_repo_lang = _normalize_language(tq_lang)
        regime = _map_regime(norm_repo_lang)

        if author_origin in ("Unknown", "", None):
            norm_origin = "Coding_Agent" if bool(is_agent) else "Human_Engineer"
        else:
            norm_origin = str(author_origin)

        is_agent_int = 1 if norm_origin == "Coding_Agent" else 0
        adapted_str = "true" if bool(adapted) else "false"
        trivial_str = "true" if bool(trivial) else "false"
        specific_str = "true" if bool(specific) else "false"
        relevant_str = "true" if bool(relevant) else "false"
        acnt = int(assertion_count)
        ntf = int(n_test_files)
        sfc = int(src_files_count or 0)
        dch = float(diff_churn or 0.0)
        if not math.isfinite(dch) or dch < 0.0:
            dch = 0.0
        fchg = int(files_changed or 0)
        hs = int(pre_hotspot or 0)
        s14 = int(b14 or 0)
        s30 = int(b30 or 0)
        gtier = str(guardrail_tier)
        ag_nm = str(agent_name or "unknown")

        matched_rows.append(
            (
                repo_full_name,
                int(pr_number),
                pr_url,
                norm_repo_lang,
                regime,
                norm_origin,
                ag_nm,
                is_agent_int,
                adapted_str,
                trivial_str,
                specific_str,
                relevant_str,
                acnt,
                ntf,
                sfc,
                dch,
                fchg,
                hs,
                s14,
                s30,
                gtier,
            )
        )
        ledger_csv_rows.append(
            {
                "repo_full_name": repo_full_name,
                "pr_number": int(pr_number),
                "pr_url": pr_url,
                "repo_language": norm_repo_lang,
                "language_regime": regime,
                "author_origin": norm_origin,
                "agent_name": ag_nm,
                "is_agent": is_agent_int,
                "adapted": adapted_str,
                "trivial": trivial_str,
                "specific": specific_str,
                "relevant": relevant_str,
                "assertion_count": acnt,
                "n_test_files": ntf,
                "src_files_count": sfc,
                "diff_churn": round(dch, 2) if dch != int(dch) else int(dch),
                "files_changed": fchg,
                "pre_pr_30d_hotspot_fixes": hs,
                "szz_bugfix_14d": s14,
                "szz_bugfix_30d": s30,
                "guardrail_tier": gtier,
            }
        )

    ledger_out_path = paths.tables_dir / "polyglot_test_quality_szz_ledger.csv"
    ledger_fields = [
        "repo_full_name",
        "pr_number",
        "pr_url",
        "repo_language",
        "language_regime",
        "author_origin",
        "agent_name",
        "is_agent",
        "adapted",
        "trivial",
        "specific",
        "relevant",
        "assertion_count",
        "n_test_files",
        "src_files_count",
        "diff_churn",
        "files_changed",
        "pre_pr_30d_hotspot_fixes",
        "szz_bugfix_14d",
        "szz_bugfix_30d",
        "guardrail_tier",
    ]
    write_csv_strict(ledger_out_path, ledger_fields, ledger_csv_rows)
    log.info(
        "Exported Part A PR-level clean ledger: path=%s | rows=%d | sha256=%s",
        ledger_out_path,
        len(ledger_csv_rows),
        compute_sha256(ledger_out_path),
    )
    if ledger_csv_rows:
        log.info("Sample Part A PR-level clean records (top 3): %s", ledger_csv_rows[:3])

    con.execute("DROP TABLE IF EXISTS _tmp_m04_tq_szz")
    con.execute("""
        CREATE TEMP TABLE _tmp_m04_tq_szz (
            repo_full_name VARCHAR,
            pr_number BIGINT,
            pr_url VARCHAR,
            repo_language VARCHAR,
            language_regime VARCHAR,
            author_origin VARCHAR,
            agent_name VARCHAR,
            is_agent BIGINT,
            adapted VARCHAR,
            trivial VARCHAR,
            specific VARCHAR,
            relevant VARCHAR,
            assertion_count BIGINT,
            n_test_files BIGINT,
            src_files_count BIGINT,
            diff_churn DOUBLE,
            files_changed BIGINT,
            pre_pr_30d_hotspot_fixes BIGINT,
            szz_bugfix_14d BIGINT,
            szz_bugfix_30d BIGINT,
            guardrail_tier VARCHAR
        )
    """)
    if matched_rows:
        con.executemany(
            "INSERT INTO _tmp_m04_tq_szz VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            matched_rows,
        )

    target_langs_sql = ", ".join(f"'{lang}'" for lang in TARGET_LANGUAGES)
    panels = [
        ("All_Matched", "1=1"),
        ("Cold_Files_Only", "pre_pr_30d_hotspot_fixes = 0"),
        ("Target_4Langs", f"repo_language IN ({target_langs_sql})"),
        (
            "Target_4Langs_Cold",
            f"repo_language IN ({target_langs_sql}) AND pre_pr_30d_hotspot_fixes = 0",
        ),
        ("Coding_Agent", "author_origin = 'Coding_Agent'"),
        ("Human_Engineer", "author_origin = 'Human_Engineer'"),
        ("Language_Regime::Managed_OO", "language_regime = 'Managed_OO'"),
        ("Language_Regime::Compiled_Systems", "language_regime = 'Compiled_Systems'"),
        ("Language_Regime::Dynamic_Gradual", "language_regime = 'Dynamic_Gradual'"),
    ]

    strata_records: list[dict[str, Any]] = []
    contrasts: list[dict[str, Any]] = []
    assertion_bins_summary: dict[str, list[dict[str, Any]]] = {}

    for panel_name, where_sql in panels:
        for col in ("adapted", "trivial", "specific", "relevant"):
            rows = con.execute(f"""
                SELECT
                    {col} AS val,
                    COUNT(*) AS n,
                    SUM(szz_bugfix_14d) AS b14,
                    SUM(szz_bugfix_30d) AS b30,
                    SUM(CASE WHEN pre_pr_30d_hotspot_fixes = 0 THEN 1 ELSE 0 END) AS cold_n,
                    SUM(CASE WHEN pre_pr_30d_hotspot_fixes = 0 THEN szz_bugfix_30d ELSE 0 END) AS cold_b30
                FROM _tmp_m04_tq_szz
                WHERE {where_sql}
                GROUP BY 1
                ORDER BY 1
            """).fetchall()
            rmap: dict[str, tuple[int, int, int, int, int]] = {}
            for r in rows:
                val = str(r[0])
                n, b14, b30, cold_n, cold_b30 = int(r[1]), int(r[2]), int(r[3]), int(r[4]), int(r[5])
                ci30_lo, ci30_hi = _wilson_pct(b30, n)
                cold_ci_lo, cold_ci_hi = _wilson_pct(cold_b30, cold_n)
                rmap[val] = (n, b14, b30, cold_n, cold_b30)
                strata_records.append(
                    {
                        "panel": panel_name,
                        "dimension": col,
                        "stratum": f"{col}={val}",
                        "n": n,
                        "k14": b14,
                        "szz_14d_pct": _safe_rate(b14, n),
                        "k30": b30,
                        "szz_30d_pct": _safe_rate(b30, n),
                        "szz_30d_ci95_low": ci30_lo,
                        "szz_30d_ci95_high": ci30_hi,
                        "cold_n": cold_n,
                        "cold_k30": cold_b30,
                        "cold_file_szz_30d_pct": _safe_rate(cold_b30, cold_n),
                        "cold_file_szz_30d_ci95_low": cold_ci_lo if cold_n > 0 else None,
                        "cold_file_szz_30d_ci95_high": cold_ci_hi if cold_n > 0 else None,
                    }
                )
            if "false" in rmap and "true" in rmap:
                nf, _, bf, cnf, cbf = rmap["false"]
                nt, _, bt, cnt, cbt = rmap["true"]
                contrasts.append(
                    _build_contrast_record(
                        panel=panel_name,
                        dimension=col,
                        scope=panel_name,
                        contrast_name=f"{panel_name}::{col}::false_vs_true",
                        arm1_label=f"{col}=false",
                        k1=bf,
                        n1=nf,
                        arm2_label=f"{col}=true",
                        k2=bt,
                        n2=nt,
                    )
                )
                if cnf > 0 and cnt > 0 and panel_name not in ("Cold_Files_Only", "Target_4Langs_Cold"):
                    contrasts.append(
                        _build_contrast_record(
                            panel=panel_name,
                            dimension=f"{col}__cold_files",
                            scope=f"{panel_name}::Cold_Files",
                            contrast_name=f"{panel_name}::{col}::cold_false_vs_true",
                            arm1_label=f"{col}=false (cold)",
                            k1=cbf,
                            n1=cnf,
                            arm2_label=f"{col}=true (cold)",
                            k2=cbt,
                            n2=cnt,
                        )
                    )

        tier_rows = con.execute(f"""
            SELECT
                CASE
                    WHEN assertion_count = 0 THEN '0'
                    WHEN assertion_count <= 5 THEN '1-5'
                    ELSE '6+'
                END AS tier,
                COUNT(*) AS n,
                SUM(szz_bugfix_14d) AS b14,
                SUM(szz_bugfix_30d) AS b30,
                SUM(CASE WHEN pre_pr_30d_hotspot_fixes = 0 THEN 1 ELSE 0 END) AS cold_n,
                SUM(CASE WHEN pre_pr_30d_hotspot_fixes = 0 THEN szz_bugfix_30d ELSE 0 END) AS cold_b30
            FROM _tmp_m04_tq_szz
            WHERE {where_sql}
            GROUP BY 1
            ORDER BY CASE tier WHEN '0' THEN 1 WHEN '1-5' THEN 2 ELSE 3 END
        """).fetchall()
        tmap: dict[str, tuple[int, int, int, int, int]] = {}
        for r in tier_rows:
            tier = str(r[0])
            n, b14, b30, cold_n, cold_b30 = int(r[1]), int(r[2]), int(r[3]), int(r[4]), int(r[5])
            ci30_lo, ci30_hi = _wilson_pct(b30, n)
            cold_ci_lo, cold_ci_hi = _wilson_pct(cold_b30, cold_n)
            tmap[tier] = (n, b14, b30, cold_n, cold_b30)
            strata_records.append(
                {
                    "panel": panel_name,
                    "dimension": "assertion_count_tier",
                    "stratum": f"assertions={tier}",
                    "n": n,
                    "k14": b14,
                    "szz_14d_pct": _safe_rate(b14, n),
                    "k30": b30,
                    "szz_30d_pct": _safe_rate(b30, n),
                    "szz_30d_ci95_low": ci30_lo,
                    "szz_30d_ci95_high": ci30_hi,
                    "cold_n": cold_n,
                    "cold_k30": cold_b30,
                    "cold_file_szz_30d_pct": _safe_rate(cold_b30, cold_n),
                    "cold_file_szz_30d_ci95_low": cold_ci_lo if cold_n > 0 else None,
                    "cold_file_szz_30d_ci95_high": cold_ci_hi if cold_n > 0 else None,
                }
            )
        if "0" in tmap and "6+" in tmap:
            n0, _, b0, _, _ = tmap["0"]
            n6, _, b6, _, _ = tmap["6+"]
            contrasts.append(
                _build_contrast_record(
                    panel=panel_name,
                    dimension="assertion_count_tier",
                    scope=panel_name,
                    contrast_name=f"{panel_name}::assertion_count::0_vs_6plus",
                    arm1_label="assertions=0",
                    k1=b0,
                    n1=n0,
                    arm2_label="assertions=6+",
                    k2=b6,
                    n2=n6,
                )
            )
        if "0" in tmap and "1-5" in tmap:
            n0, _, b0, _, _ = tmap["0"]
            n15, _, b15, _, _ = tmap["1-5"]
            contrasts.append(
                _build_contrast_record(
                    panel=panel_name,
                    dimension="assertion_count_tier",
                    scope=panel_name,
                    contrast_name=f"{panel_name}::assertion_count::0_vs_1_5",
                    arm1_label="assertions=0",
                    k1=b0,
                    n1=n0,
                    arm2_label="assertions=1-5",
                    k2=b15,
                    n2=n15,
                )
            )
        if "1-5" in tmap and "6+" in tmap:
            n15, _, b15, _, _ = tmap["1-5"]
            n6, _, b6, _, _ = tmap["6+"]
            contrasts.append(
                _build_contrast_record(
                    panel=panel_name,
                    dimension="assertion_count_tier",
                    scope=panel_name,
                    contrast_name=f"{panel_name}::assertion_count::1_5_vs_6plus",
                    arm1_label="assertions=1-5",
                    k1=b15,
                    n1=n15,
                    arm2_label="assertions=6+",
                    k2=b6,
                    n2=n6,
                )
            )

        # Fine-grained Assertion_Count_Bins (0, 1-2, 3-5, 6-10, 11+)
        bin_rows = con.execute(f"""
            SELECT
                CASE
                    WHEN assertion_count = 0 THEN '0'
                    WHEN assertion_count <= 2 THEN '1-2'
                    WHEN assertion_count <= 5 THEN '3-5'
                    WHEN assertion_count <= 10 THEN '6-10'
                    ELSE '11+'
                END AS abin,
                COUNT(*) AS n,
                SUM(szz_bugfix_14d) AS b14,
                SUM(szz_bugfix_30d) AS b30,
                SUM(CASE WHEN pre_pr_30d_hotspot_fixes = 0 THEN 1 ELSE 0 END) AS cold_n,
                SUM(CASE WHEN pre_pr_30d_hotspot_fixes = 0 THEN szz_bugfix_30d ELSE 0 END) AS cold_b30
            FROM _tmp_m04_tq_szz
            WHERE {where_sql}
            GROUP BY 1
            ORDER BY CASE abin WHEN '0' THEN 1 WHEN '1-2' THEN 2 WHEN '3-5' THEN 3 WHEN '6-10' THEN 4 ELSE 5 END
        """).fetchall()
        panel_bins: list[dict[str, Any]] = []
        for r in bin_rows:
            abin = str(r[0])
            n, b14, b30, cold_n, cold_b30 = int(r[1]), int(r[2]), int(r[3]), int(r[4]), int(r[5])
            ci30_lo, ci30_hi = _wilson_pct(b30, n)
            cold_ci_lo, cold_ci_hi = _wilson_pct(cold_b30, cold_n)
            bin_rec = {
                "panel": panel_name,
                "dimension": "assertion_count_bin",
                "stratum": f"assertions_bin={abin}",
                "n": n,
                "k14": b14,
                "szz_14d_pct": _safe_rate(b14, n),
                "k30": b30,
                "szz_30d_pct": _safe_rate(b30, n),
                "szz_30d_ci95_low": ci30_lo,
                "szz_30d_ci95_high": ci30_hi,
                "cold_n": cold_n,
                "cold_k30": cold_b30,
                "cold_file_szz_30d_pct": _safe_rate(cold_b30, cold_n),
                "cold_file_szz_30d_ci95_low": cold_ci_lo if cold_n > 0 else None,
                "cold_file_szz_30d_ci95_high": cold_ci_hi if cold_n > 0 else None,
            }
            strata_records.append(bin_rec)
            panel_bins.append(bin_rec)
        assertion_bins_summary[panel_name] = panel_bins

    _apply_bh_fdr(contrasts)

    hyp_id_map = {
        "All_Matched::adapted::false_vs_true": "RQ4_AgenticPRs_All_Adapted_vs_Unadapted",
        "Coding_Agent::adapted::false_vs_true": "RQ4_AgenticPRs_Agent_Adapted_vs_Unadapted",
        "Human_Engineer::adapted::false_vs_true": "RQ4_AgenticPRs_Human_Adapted_vs_Unadapted",
        "Cold_Files_Only::adapted::false_vs_true": "RQ4_AgenticPRs_ColdFiles_Adapted_vs_Unadapted",
        "Target_4Langs::adapted::false_vs_true": "RQ4_AgenticPRs_Target4Langs_Adapted_vs_Unadapted",
        "Language_Regime::Managed_OO::adapted::false_vs_true": "RQ4_AgenticPRs_ManagedOO_Adapted_vs_Unadapted",
        "Language_Regime::Compiled_Systems::adapted::false_vs_true": "RQ4_AgenticPRs_Compiled_Adapted_vs_Unadapted",
        "All_Matched::assertion_count::0_vs_6plus": "RQ4_AgenticPRs_Assertions_0_vs_6plus",
    }
    for c in contrasts:
        hid = hyp_id_map.get(c["contrast"])
        if hid:
            c["hypothesis_id"] = hid

    regime_counts = con.execute(
        "SELECT language_regime, author_origin, COUNT(*) FROM _tmp_m04_tq_szz GROUP BY 1, 2 ORDER BY 3 DESC"
    ).fetchall()

    # Multivariable Repo-Clustered FE Logistic Regression over polyglot_test_quality_szz_ledger.csv
    with ledger_out_path.open("r", encoding="utf-8", newline="") as lf:
        tq_ledger_rows = list(csv.DictReader(lf))

    fe_cov_names = [
        "is_agent",
        "adapted",
        "trivial",
        "assert_ge6",
        "log_churn",
        "log_files",
        "log_hs",
    ]
    fe_scopes: list[tuple[str, Any]] = [
        ("All_Clean", lambda r: True),
        ("Cold_Clean", lambda r: int(r["pre_pr_30d_hotspot_fixes"]) == 0),
        ("Target4_Clean", lambda r: r["repo_language"] in TARGET_LANGUAGES),
        (
            "Target4_Cold_Clean",
            lambda r: r["repo_language"] in TARGET_LANGUAGES
            and int(r["pre_pr_30d_hotspot_fixes"]) == 0,
        ),
    ]
    fe_logistic_models: dict[str, dict[str, Any]] = {}
    for scope_key, pred in fe_scopes:
        sub = [r for r in tq_ledger_rows if pred(r)]
        if sub:
            X_fe = np.array(
                [
                    [
                        1.0 if r["is_agent"] in ("1", "true", "True") else 0.0,
                        1.0 if r["adapted"] == "true" else 0.0,
                        1.0 if r["trivial"] == "true" else 0.0,
                        1.0 if int(r["assertion_count"]) >= 6 else 0.0,
                        math.log1p(max(0.0, float(r["diff_churn"] or 0.0))),
                        math.log1p(max(0.0, float(r["files_changed"] or 0.0))),
                        math.log1p(max(0.0, float(r["pre_pr_30d_hotspot_fixes"] or 0.0))),
                    ]
                    for r in sub
                ],
                dtype=np.float64,
            )
            y_fe = np.array([int(r["szz_bugfix_30d"]) for r in sub], dtype=np.float64)
            rids_fe = [r["repo_full_name"].strip().lower() for r in sub]
        else:
            X_fe = np.empty((0, len(fe_cov_names)), dtype=np.float64)
            y_fe = np.empty((0,), dtype=np.float64)
            rids_fe = []

        fe_logistic_models[scope_key] = _fit_clustered_fe_logistic_regression(
            X_fe,
            y_fe,
            fe_cov_names,
            repo_ids=rids_fe,
            cluster_ids=rids_fe,
            model_name=f"PartA_FE_Logit_{scope_key}",
            cohort_scope=scope_key,
            outcome="szz_bugfix_30d",
            log=log,
        )
    _attach_fe_bh_fdr(fe_logistic_models)
    _log_fe_model_coefficients("Part A FE Logit", fe_logistic_models, log)

    log.info(
        "Part A complete (clean cohort): matched_all=%d -> excluded=%d -> matched_clean=%d | "
        "strata_rows=%d | contrasts=%d | fe_models=%d | regime_origin=%s",
        matched_all_u30_n,
        matched_excluded_n,
        matched_clean_u30_n,
        len(strata_records),
        len(contrasts),
        len(fe_logistic_models),
        regime_counts,
    )
    for c in contrasts:
        if c["dimension"] == "adapted":
            log.info(
                "Part A contrast [%s]: %s (%.2f%%, n=%d) vs %s (%.2f%%, n=%d) | diff=%.2f pp | "
                "p_z=%.4g (q=%.4g) | fisher_p=%.4g (q=%.4g) | power=%.2f%%",
                c["contrast"],
                c["arm1_label"],
                c["p1_pct"],
                c["n1"],
                c["arm2_label"],
                c["p2_pct"],
                c["n2"],
                c["diff_pp"],
                c["p_value"],
                c["q_value_z"],
                c["fisher_p"],
                c["q_value_fisher"],
                c["achieved_power_pct"],
            )

    con.execute("DROP TABLE IF EXISTS _tmp_m04_tq_szz")
    return {
        "cohort_filter": "v_m04_szz_u30_clean (uncensored_30d == 1 AND src_files_count >= 1 AND NOT non_prod_repo AND NOT human_bot)",
        "matched_all_u30_n": matched_all_u30_n,
        "excluded_src0_nonprod_bot_n": matched_excluded_n,
        "matched_prs_n": len(matched_rows),
        "src_zero_artifact_diagnostic": {
            "excluded_src_files_zero_n": matched_src0_n,
            "excluded_non_prod_repo_n": matched_non_prod_n,
            "excluded_human_bot_n": matched_human_bot_n,
            "src_zero_szz_bugfix_30d_k": src0_b30_k,
            "src_zero_szz_bugfix_30d_pct": _safe_rate(src0_b30_k, matched_src0_n),
            "src_zero_adapted_true_n": src0_adapted_true_n,
            "src_zero_adapted_false_n": src0_adapted_false_n,
            "explanation": (
                "PRs with src_files_count == 0 cannot yield file-level SZZ source-file matches "
                "and were disproportionately labeled adapted=true, artificially depressing adapted=true "
                "SZZ rates in unfiltered AgenticPRs matches."
            ),
        },
        "ledger_csv": str(ledger_out_path),
        "regime_x_origin_counts": [
            {"language_regime": str(r[0]), "author_origin": str(r[1]), "n": int(r[2])}
            for r in regime_counts
        ],
        "assertion_count_bins": assertion_bins_summary,
        "strata": strata_records,
        "statistical_contrasts": contrasts,
        "fe_logistic_models": fe_logistic_models,
    }


def _compute_reply_depth_and_rework(
    con: duckdb.DuckDBPyConnection,
    f_rc2: Path,
    f_rev: Path,
    log: Any,
) -> int:
    """Compute exact inline review reply-thread depth & rework flags into `_tmp_m04_pingpong`."""
    rc2_edges = con.execute(f"""
        SELECT
            r.pr_id,
            rc.id,
            CAST(rc.in_reply_to_id AS BIGINT) AS parent_id,
            CASE WHEN rc.commit_id IS NOT NULL
                  AND rc.original_commit_id IS NOT NULL
                  AND rc.commit_id != rc.original_commit_id
                 THEN 1 ELSE 0 END AS is_rework
        FROM read_parquet('{f_rc2.as_posix()}') rc
        JOIN read_parquet('{f_rev.as_posix()}') r
          ON rc.pull_request_review_id = r.id
    """).fetchall()

    parent_of: dict[int, int] = {}
    pr_comments: dict[int, list[tuple[int, int | None, int]]] = defaultdict(list)
    for pr_id, cid, pid, rew in rc2_edges:
        c_int = int(cid)
        p_int = int(pid) if pid is not None and not (isinstance(pid, float) and math.isnan(pid)) else None
        if p_int is not None:
            parent_of[c_int] = p_int
        pr_comments[int(pr_id)].append((c_int, p_int, int(rew)))

    depth_cache: dict[int, int] = {}

    def _depth(cid: int) -> int:
        if cid in depth_cache:
            return depth_cache[cid]
        seen: set[int] = set()
        cur = cid
        d = 0
        while cur in parent_of and cur not in seen:
            seen.add(cur)
            cur = parent_of[cur]
            d += 1
        depth_cache[cid] = d
        return d

    pingpong_rows: list[tuple[int, int, int, int, int, int]] = []
    for pr_id, items in pr_comments.items():
        n_inline = len(items)
        n_replies = sum(1 for _, p, _ in items if p is not None)
        max_d = max((_depth(c) for c, _, _ in items), default=0)
        rew_cnt = sum(r for _, _, r in items)
        pingpong_rows.append(
            (pr_id, n_inline, n_replies, max_d, 1 if rew_cnt > 0 else 0, rew_cnt)
        )

    con.execute("DROP TABLE IF EXISTS _tmp_m04_pingpong")
    con.execute("""
        CREATE TEMP TABLE _tmp_m04_pingpong (
            pr_id BIGINT,
            inline_comments BIGINT,
            reply_turns BIGINT,
            max_thread_depth BIGINT,
            rework_after_inline BIGINT,
            rework_comments BIGINT
        )
    """)
    if pingpong_rows:
        con.executemany(
            "INSERT INTO _tmp_m04_pingpong VALUES (?, ?, ?, ?, ?, ?)",
            pingpong_rows,
        )
    log.info(
        "Computed inline review thread depths: comment_edges=%d | distinct_prs=%d",
        len(rc2_edges),
        len(pingpong_rows),
    )
    return len(pingpong_rows)


def _run_part_b_forcepush_and_agenticflict(
    con: duckdb.DuckDBPyConnection,
    paths: PolyglotPathConfig,
    log: Any,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """
    Part B (NQ-04 + AgenticFlict):
      1) Join `v_m04_szz_u30_clean` with `aidev/pull_request.parquet`, `aidev/repository.parquet`,
         `aidev/pr_timeline.parquet` (`head_ref_force_pushed`), `aidev/pr_reviews.parquet` (`submitted_at`),
         `aidev/pr_review_comments_v2.parquet` (`created_at`), and `agenticflict_pr_clean.csv`
         + `agenticflict_conflict_files_clean.csv` (always CAST(merged_at AS VARCHAR)).
         Compute `first_review_at` per PR (`MIN` of review/inline-comment timestamps) and
         separate timestamp-verified `post_review_force_pushed` (force-push strictly AFTER
         `first_review_at`) from `any_force_pushed`, across `All_Clean`, `Excl_hmislk_hmis`,
         `Cold_Files_Only`, `Managed_OO`, and `Compiled_Systems`, plus repo-clustered FE logit.
      2) Retire zero-conflict `AgenticFlict_SZZ` sub-contrast cleanly with diagnostic provenance,
         and upgrade `Global_AgenticFlict_AllRepo` (`AgenticFlict` x `aidev_all_repo.parquet`)
         with a repo-clustered logistic regression adjusting for churn, files, and commits.
    """
    log.info("=== Part B (NQ-04 + AgenticFlict): Post-Review Force-Push, Rework & Conflict Coupling ===")
    aidev_dir = paths.scratch_dir / "aidev"
    f_pr = aidev_dir / "pull_request.parquet"
    f_repo = aidev_dir / "repository.parquet"
    f_all_repo = aidev_dir / "aidev_all_repo.parquet"
    f_tl = aidev_dir / "pr_timeline.parquet"
    f_rev = aidev_dir / "pr_reviews.parquet"
    f_rc2 = aidev_dir / "pr_review_comments_v2.parquet"
    f_af_pr = paths.scratch_dir / "agenticflict" / "data" / "clean" / "agenticflict_pr_clean.csv"
    f_af_files = (
        paths.scratch_dir / "agenticflict" / "data" / "clean" / "agenticflict_conflict_files_clean.csv"
    )

    _compute_reply_depth_and_rework(con, f_rc2, f_rev, log)

    matched_all_aidev_n = int(
        con.execute(f"""
            SELECT COUNT(*)
            FROM v_m04_szz_u30 s
            JOIN read_parquet('{f_repo.as_posix()}') r
              ON s.repo_l = LOWER(r.full_name)
            JOIN read_parquet('{f_pr.as_posix()}') p
              ON p.repo_id = r.id
             AND p.number = s.pr_number
        """).fetchone()[0]
        or 0
    )

    # CRITICAL: Explicitly project columns and CAST(merged_at AS VARCHAR) on agenticflict_pr_clean.csv
    con.execute(f"""
        CREATE OR REPLACE TEMP VIEW v_m04_forcepush_base AS
        WITH first_rev AS (
            SELECT pr_id, MIN(ts) AS first_review_at
            FROM (
                SELECT pr_id, TRY_CAST(submitted_at AS TIMESTAMPTZ) AS ts
                FROM read_parquet('{f_rev.as_posix()}')
                WHERE submitted_at IS NOT NULL
                UNION ALL
                SELECT r.pr_id, TRY_CAST(rc.created_at AS TIMESTAMPTZ) AS ts
                FROM read_parquet('{f_rc2.as_posix()}') rc
                JOIN read_parquet('{f_rev.as_posix()}') r
                  ON rc.pull_request_review_id = r.id
                WHERE rc.created_at IS NOT NULL
            ) rev_ts
            WHERE ts IS NOT NULL
            GROUP BY 1
        ),
        fp AS (
            SELECT
                tl.pr_id,
                COUNT(*) AS force_push_cnt,
                SUM(
                    CASE
                        WHEN fr.first_review_at IS NOT NULL
                         AND TRY_CAST(tl.created_at AS TIMESTAMPTZ) > fr.first_review_at
                        THEN 1 ELSE 0
                    END
                ) AS post_review_force_push_cnt
            FROM read_parquet('{f_tl.as_posix()}') tl
            LEFT JOIN first_rev fr
              ON tl.pr_id = fr.pr_id
            WHERE tl.event = 'head_ref_force_pushed'
            GROUP BY 1
        ),
        af_pr AS (
            SELECT
                LOWER(TRIM(repo_full_name)) AS af_repo_l,
                CAST(pr_number AS BIGINT) AS af_pr_number,
                CAST(merged_at AS VARCHAR) AS af_merged_at,
                conflict_label,
                COALESCE(CAST(num_conflict_files AS DOUBLE), 0.0) AS num_conflict_files,
                COALESCE(CAST(num_conflict_regions AS DOUBLE), 0.0) AS num_conflict_regions,
                COALESCE(CAST(conflict_lines AS DOUBLE), 0.0) AS conflict_lines,
                CAST(status_code AS VARCHAR) AS status_code
            FROM read_csv_auto('{f_af_pr.as_posix()}', header=true)
        ),
        af_files AS (
            SELECT
                LOWER(TRIM(repo_full_name)) AS af_repo_l,
                CAST(pr_number AS BIGINT) AS af_pr_number,
                COUNT(*) AS conflict_file_rows,
                SUM(COALESCE(CAST(conflict_lines_in_file AS BIGINT), 0)) AS file_conflict_lines,
                SUM(CASE WHEN conflict_type = 'both_modified' THEN 1 ELSE 0 END) AS both_modified_files
            FROM read_csv_auto('{f_af_files.as_posix()}', quote='"', escape='"', header=true)
            GROUP BY 1, 2
        )
        SELECT
            s.repo_full_name,
            s.repo_l,
            s.pr_number,
            p.id AS pr_id,
            CASE
                WHEN LOWER(COALESCE(NULLIF(s.raw_repo_language, 'Unknown'), r.language, 'Unknown')) = 'java' THEN 'Java'
                WHEN LOWER(COALESCE(NULLIF(s.raw_repo_language, 'Unknown'), r.language, 'Unknown')) IN ('c#', 'csharp') THEN 'C#'
                WHEN LOWER(COALESCE(NULLIF(s.raw_repo_language, 'Unknown'), r.language, 'Unknown')) IN ('go', 'golang') THEN 'Go'
                WHEN LOWER(COALESCE(NULLIF(s.raw_repo_language, 'Unknown'), r.language, 'Unknown')) = 'rust' THEN 'Rust'
                ELSE COALESCE(NULLIF(s.raw_repo_language, 'Unknown'), r.language, 'Unknown')
            END AS repo_language,
            s.author_origin,
            s.agent_name,
            s.guardrail_tier,
            s.src_files_count,
            s.diff_churn,
            s.files_changed,
            s.pre_pr_30d_hotspot_fixes,
            s.szz_bugfix_14d,
            s.szz_bugfix_30d,
            s.file_survival_30d_pct,
            CAST(fr.first_review_at AS VARCHAR) AS first_review_at,
            CASE WHEN fr.first_review_at IS NOT NULL THEN 1 ELSE 0 END AS has_review_timestamp,
            COALESCE(pp.inline_comments, 0) AS inline_comments,
            COALESCE(pp.reply_turns, 0) AS reply_turns,
            COALESCE(pp.max_thread_depth, 0) AS max_thread_depth,
            COALESCE(pp.rework_after_inline, 0) AS rework_after_inline,
            CASE WHEN COALESCE(fp.force_push_cnt, 0) > 0 THEN 1 ELSE 0 END AS any_force_pushed,
            CASE WHEN COALESCE(fp.post_review_force_push_cnt, 0) > 0 THEN 1 ELSE 0 END AS post_review_force_pushed,
            CASE
                WHEN COALESCE(fp.force_push_cnt, 0) > 0
                 AND COALESCE(fp.post_review_force_push_cnt, 0) = 0
                THEN 1 ELSE 0
            END AS pre_review_only_force_pushed,
            COALESCE(fp.force_push_cnt, 0) AS force_push_cnt,
            COALESCE(fp.post_review_force_push_cnt, 0) AS post_review_force_push_cnt,
            af.af_merged_at,
            af.conflict_label,
            af.num_conflict_files,
            af.num_conflict_regions,
            af.conflict_lines,
            af.status_code AS af_status_code,
            COALESCE(aff.conflict_file_rows, 0) AS af_conflict_file_rows,
            COALESCE(aff.file_conflict_lines, 0) AS af_file_conflict_lines
        FROM v_m04_szz_u30_clean s
        JOIN read_parquet('{f_repo.as_posix()}') r
          ON s.repo_l = LOWER(r.full_name)
        JOIN read_parquet('{f_pr.as_posix()}') p
          ON p.repo_id = r.id
         AND p.number = s.pr_number
        LEFT JOIN first_rev fr
          ON p.id = fr.pr_id
        LEFT JOIN _tmp_m04_pingpong pp
          ON p.id = pp.pr_id
        LEFT JOIN fp
          ON p.id = fp.pr_id
        LEFT JOIN af_pr af
          ON s.repo_l = af.af_repo_l
         AND s.pr_number = af.af_pr_number
        LEFT JOIN af_files aff
          ON s.repo_l = aff.af_repo_l
         AND s.pr_number = aff.af_pr_number
    """)

    base_stats = con.execute("""
        SELECT
            COUNT(*) AS n_total,
            COALESCE(SUM(any_force_pushed), 0) AS n_any_fp,
            COALESCE(SUM(post_review_force_pushed), 0) AS n_post_fp,
            COALESCE(SUM(pre_review_only_force_pushed), 0) AS n_pre_only_fp,
            COALESCE(SUM(rework_after_inline), 0) AS n_rew,
            COALESCE(SUM(has_review_timestamp), 0) AS n_has_rev_ts,
            COALESCE(SUM(CASE WHEN conflict_label IS NOT NULL THEN 1 ELSE 0 END), 0) AS n_af_eval,
            COALESCE(SUM(CASE WHEN conflict_label = true THEN 1 ELSE 0 END), 0) AS n_af_conf
        FROM v_m04_forcepush_base
    """).fetchone()
    n_clean_aidev = int(base_stats[0] or 0)
    n_any_fp = int(base_stats[1] or 0)
    n_post_fp = int(base_stats[2] or 0)
    n_pre_only_fp = int(base_stats[3] or 0)
    n_rew = int(base_stats[4] or 0)
    n_has_rev_ts = int(base_stats[5] or 0)
    n_af_eval = int(base_stats[6] or 0)
    n_af_conf = int(base_stats[7] or 0)

    log.info(
        "Part B AIDev x SZZ u30 attrition: N_all=%d -> N_excluded_src0_bot=%d -> N_clean=%d | "
        "any_fp=%d | post_review_fp=%d | pre_review_only_fp=%d | rework_inline=%d | "
        "with_review_ts=%d | af_eval=%d | af_conflicts=%d",
        matched_all_aidev_n,
        matched_all_aidev_n - n_clean_aidev,
        n_clean_aidev,
        n_any_fp,
        n_post_fp,
        n_pre_only_fp,
        n_rew,
        n_has_rev_ts,
        n_af_eval,
        n_af_conf,
    )
    sample_fp = con.execute("""
        SELECT repo_full_name, pr_number, repo_language, guardrail_tier,
               any_force_pushed, post_review_force_pushed, first_review_at,
               rework_after_inline, reply_turns, szz_bugfix_30d
        FROM v_m04_forcepush_base
        ORDER BY post_review_force_pushed DESC, any_force_pushed DESC, repo_full_name, pr_number
        LIMIT 3
    """).fetchall()
    log.info("Sample v_m04_forcepush_base records (top 3): %s", sample_fp)

    distinct_tiers = [
        str(r[0])
        for r in con.execute(
            "SELECT DISTINCT guardrail_tier FROM v_m04_forcepush_base ORDER BY 1"
        ).fetchall()
    ]
    distinct_langs = [
        str(r[0])
        for r in con.execute(
            "SELECT DISTINCT repo_language FROM v_m04_forcepush_base ORDER BY 1"
        ).fetchall()
    ]
    log.info(
        "Part B observed guardrail_tiers=%s | languages=%s",
        distinct_tiers,
        distinct_langs,
    )

    scopes: list[tuple[str, str]] = [
        ("All_Clean", "1=1"),
        ("Excl_hmislk_hmis", "repo_l != 'hmislk/hmis'"),
        ("Cold_Files_Only", "pre_pr_30d_hotspot_fixes = 0"),
        ("Regime::Managed_OO", "repo_language IN ('Java', 'C#')"),
        (
            "Regime::Managed_OO_Excl_hmislk_hmis",
            "repo_language IN ('Java', 'C#') AND repo_l != 'hmislk/hmis'",
        ),
        ("Regime::Compiled_Systems", "repo_language IN ('Rust', 'Go')"),
    ]
    for lang in TARGET_LANGUAGES:
        if lang in distinct_langs:
            esc_lang = lang.replace("'", "''")
            scopes.append((f"Language::{lang}", f"repo_language = '{esc_lang}'"))
    for tier in distinct_tiers:
        esc_tier = tier.replace("'", "''")
        scopes.append((f"GuardrailTier::{tier}", f"guardrail_tier = '{esc_tier}'"))
        scopes.append(
            (
                f"Regime::Managed_OO::GuardrailTier::{tier}",
                f"repo_language IN ('Java', 'C#') AND guardrail_tier = '{esc_tier}'",
            )
        )
        scopes.append(
            (
                f"Regime::Compiled_Systems::GuardrailTier::{tier}",
                f"repo_language IN ('Rust', 'Go') AND guardrail_tier = '{esc_tier}'",
            )
        )

    dimensions: list[tuple[str, str, str, str, str, str]] = [
        (
            "ForcePush_Rework_SZZ",
            "post_review_force_pushed",
            "CASE WHEN post_review_force_pushed = 1 THEN '1_post_review_fp' ELSE '0_no_post_review_fp' END",
            "1=1",
            "0_no_post_review_fp",
            "1_post_review_fp",
        ),
        (
            "ForcePush_Rework_SZZ",
            "any_force_pushed",
            "CASE WHEN any_force_pushed = 1 THEN '1_any_fp' ELSE '0_no_any_fp' END",
            "1=1",
            "0_no_any_fp",
            "1_any_fp",
        ),
        (
            "ForcePush_Rework_SZZ",
            "rework_after_inline_comment",
            "CASE WHEN rework_after_inline = 1 THEN '1_rework' ELSE '0_no_rework' END",
            "1=1",
            "0_no_rework",
            "1_rework",
        ),
        (
            "ForcePush_Rework_SZZ",
            "reply_thread_turns",
            "CASE WHEN reply_turns = 0 THEN '0_turns' WHEN reply_turns <= 2 THEN '1-2_turns' ELSE '3+_turns' END",
            "1=1",
            "0_turns",
            "3+_turns",
        ),
    ]

    strata_rows: list[dict[str, Any]] = []
    contrasts: list[dict[str, Any]] = []
    ledger_csv_rows: list[dict[str, Any]] = []

    for panel_name, dim_name, dim_sql, dim_filter, arm1_key, arm2_key in dimensions:
        for scope_name, scope_where in scopes:
            rows = con.execute(f"""
                SELECT
                    {dim_sql} AS stratum,
                    COUNT(*) AS n,
                    SUM(szz_bugfix_14d) AS b14,
                    SUM(szz_bugfix_30d) AS b30,
                    SUM(CASE WHEN pre_pr_30d_hotspot_fixes = 0 THEN 1 ELSE 0 END) AS cold_n,
                    SUM(CASE WHEN pre_pr_30d_hotspot_fixes = 0 THEN szz_bugfix_30d ELSE 0 END) AS cold_b30,
                    ROUND(AVG(file_survival_30d_pct), 2) AS surv30,
                    SUM(CASE WHEN conflict_label IS NOT NULL THEN 1 ELSE 0 END) AS af_eval_n,
                    SUM(CASE WHEN conflict_label = true THEN 1 ELSE 0 END) AS af_conf_k,
                    ROUND(AVG(num_conflict_files) FILTER (WHERE conflict_label IS NOT NULL), 3) AS mean_cf_files,
                    ROUND(AVG(conflict_lines) FILTER (WHERE conflict_label IS NOT NULL), 2) AS mean_cf_lines,
                    ROUND(AVG(conflict_lines) FILTER (WHERE conflict_label = true), 2) AS mean_cf_lines_conf
                FROM v_m04_forcepush_base
                WHERE ({scope_where}) AND ({dim_filter})
                GROUP BY 1
                ORDER BY 1
            """).fetchall()
            if not rows:
                continue

            rmap: dict[str, tuple[int, int]] = {}
            for r in rows:
                stratum = str(r[0])
                n = int(r[1])
                b14, b30 = int(r[2]), int(r[3])
                cold_n, cold_b30 = int(r[4]), int(r[5])
                surv30 = float(r[6]) if r[6] is not None else None
                af_eval_n_r, af_conf_k_r = int(r[7]), int(r[8])
                mean_cf_files = float(r[9]) if r[9] is not None else None
                mean_cf_lines = float(r[10]) if r[10] is not None else None
                mean_cf_lines_conf = float(r[11]) if r[11] is not None else None
                ci30_lo, ci30_hi = _wilson_pct(b30, n)

                rmap[stratum] = (n, b30)
                rec = {
                    "record_type": "stratum",
                    "panel": panel_name,
                    "dimension": dim_name,
                    "scope": scope_name,
                    "stratum": stratum,
                    "n": n,
                    "k_event": b30,
                    "rate_pct": _safe_rate(b30, n),
                    "ci95_low": ci30_lo,
                    "ci95_high": ci30_hi,
                    "szz_14d_pct": _safe_rate(b14, n),
                    "szz_30d_pct": _safe_rate(b30, n),
                    "szz_30d_ci95_low": ci30_lo,
                    "szz_30d_ci95_high": ci30_hi,
                    "cold_file_szz_30d_pct": _safe_rate(cold_b30, cold_n),
                    "file_survival_30d_pct": surv30,
                    "conflict_rate_pct": _safe_rate(af_conf_k_r, af_eval_n_r),
                    "mean_conflict_files": mean_cf_files,
                    "mean_conflict_lines": mean_cf_lines,
                    "mean_conflict_lines_conflicting": mean_cf_lines_conf,
                }
                strata_rows.append(rec)
                ledger_csv_rows.append(rec)

            if arm1_key in rmap and arm2_key in rmap:
                n1, k1 = rmap[arm1_key]
                n2, k2 = rmap[arm2_key]
                contrasts.append(
                    _build_contrast_record(
                        panel=panel_name,
                        dimension=dim_name,
                        scope=scope_name,
                        contrast_name=f"{scope_name}::{dim_name}::{arm1_key}_vs_{arm2_key}",
                        arm1_label=arm1_key,
                        k1=k1,
                        n1=n1,
                        arm2_label=arm2_key,
                        k2=k2,
                        n2=n2,
                    )
                )

    # Repo-Clustered FE Logistic Regressions for Part B (post_review_force_pushed & rework_after_inline_comment)
    pb_reg_rows = con.execute("""
        SELECT
            repo_l,
            repo_language,
            pre_pr_30d_hotspot_fixes,
            diff_churn,
            files_changed,
            szz_bugfix_30d,
            post_review_force_pushed,
            any_force_pushed,
            rework_after_inline
        FROM v_m04_forcepush_base
    """).fetchall()
    pb_fe_scopes: list[tuple[str, Any]] = [
        ("All_Clean", lambda r: True),
        ("Excl_hmislk_hmis", lambda r: r[0] != "hmislk/hmis"),
        ("Cold_Files_Only", lambda r: int(r[2] or 0) == 0),
        ("Managed_OO", lambda r: r[1] in ("Java", "C#")),
        ("Compiled_Systems", lambda r: r[1] in ("Rust", "Go")),
    ]
    pb_fe_cov_names = [
        "post_review_force_pushed",
        "rework_after_inline_comment",
        "log_churn",
        "log_files",
        "log_hs",
    ]
    part_b_fe_models: dict[str, dict[str, Any]] = {}
    for scope_key, pred in pb_fe_scopes:
        sub = [r for r in pb_reg_rows if pred(r)]
        if sub:
            X_pb = np.array(
                [
                    [
                        float(int(r[6] or 0)),
                        float(int(r[8] or 0)),
                        math.log1p(max(0.0, float(r[3] or 0.0))),
                        math.log1p(max(0.0, float(r[4] or 0.0))),
                        math.log1p(max(0.0, float(r[2] or 0.0))),
                    ]
                    for r in sub
                ],
                dtype=np.float64,
            )
            y_pb = np.array([int(r[5] or 0) for r in sub], dtype=np.float64)
            rids_pb = [str(r[0]) for r in sub]
        else:
            X_pb = np.empty((0, len(pb_fe_cov_names)), dtype=np.float64)
            y_pb = np.empty((0,), dtype=np.float64)
            rids_pb = []

        part_b_fe_models[scope_key] = _fit_clustered_fe_logistic_regression(
            X_pb,
            y_pb,
            pb_fe_cov_names,
            repo_ids=rids_pb,
            cluster_ids=rids_pb,
            model_name=f"PartB_FE_Logit_{scope_key}",
            cohort_scope=scope_key,
            outcome="szz_bugfix_30d",
            log=log,
        )

    # Sensitivity model replacing post_review_force_pushed with any_force_pushed on Excl_hmislk_hmis
    sub_any_ex = [r for r in pb_reg_rows if r[0] != "hmislk/hmis"]
    if sub_any_ex:
        X_any = np.array(
            [
                [
                    float(int(r[7] or 0)),
                    float(int(r[8] or 0)),
                    math.log1p(max(0.0, float(r[3] or 0.0))),
                    math.log1p(max(0.0, float(r[4] or 0.0))),
                    math.log1p(max(0.0, float(r[2] or 0.0))),
                ]
                for r in sub_any_ex
            ],
            dtype=np.float64,
        )
        y_any = np.array([int(r[5] or 0) for r in sub_any_ex], dtype=np.float64)
        rids_any = [str(r[0]) for r in sub_any_ex]
        part_b_fe_models["Excl_hmislk_hmis_AnyForcePush_Sensitivity"] = _fit_clustered_fe_logistic_regression(
            X_any,
            y_any,
            [
                "any_force_pushed",
                "rework_after_inline_comment",
                "log_churn",
                "log_files",
                "log_hs",
            ],
            repo_ids=rids_any,
            cluster_ids=rids_any,
            model_name="PartB_FE_Logit_Excl_hmislk_hmis_AnyForcePush",
            cohort_scope="Excl_hmislk_hmis",
            outcome="szz_bugfix_30d",
            log=log,
        )
    _attach_fe_bh_fdr(part_b_fe_models)
    _log_fe_model_coefficients("Part B FE Logit", part_b_fe_models, log)

    # Diagnostic summary for retired zero-conflict AgenticFlict_SZZ sub-contrast
    af_state_dist = con.execute(f"""
        SELECT
            COALESCE(CAST(gh_state AS VARCHAR), 'NULL') AS gh_state,
            COALESCE(CAST(conflict_label AS VARCHAR), 'NULL') AS conflict_label,
            COUNT(*) AS n
        FROM read_csv_auto('{f_af_pr.as_posix()}', header=true)
        GROUP BY 1, 2
        ORDER BY 3 DESC
    """).fetchall()
    agenticflict_szz_diagnostic = {
        "status": "RETIRED_ZERO_MERGED_CONFLICTS",
        "szz_clean_evaluated_n": n_af_eval,
        "szz_clean_merged_conflict_k": n_af_conf,
        "reason": (
            f"Only {n_af_eval} clean u30 SZZ PRs matched AgenticFlict and {n_af_conf} had conflict_label=true "
            "because 99.8% of AgenticFlict conflicting PRs are OPEN or unmerged CLOSED PRs blocked from merge."
        ),
        "global_agenticflict_gh_state_breakdown": [
            {"gh_state": str(r[0]), "conflict_label": str(r[1]), "n": int(r[2])}
            for r in af_state_dist
        ],
    }
    log.info(
        "AgenticFlict_SZZ retired cleanly from causal claims: evaluated=%d, merged_conflicts=%d",
        n_af_eval,
        n_af_conf,
    )
    diag_row = {
        "record_type": "diagnostic_note",
        "panel": "AgenticFlict_SZZ_Retired",
        "dimension": "conflict_label",
        "scope": "All_Clean",
        "stratum": "0_merged_conflicts_retired",
        "n": n_af_eval,
        "k_event": n_af_conf,
        "rate_pct": 0.0,
        "ci95_low": 0.0,
        "ci95_high": _wilson_pct(n_af_conf, n_af_eval)[1] if n_af_eval > 0 else 0.0,
        "szz_14d_pct": "",
        "szz_30d_pct": "",
        "szz_30d_ci95_low": "",
        "szz_30d_ci95_high": "",
        "cold_file_szz_30d_pct": "",
        "file_survival_30d_pct": "",
        "conflict_rate_pct": 0.0,
        "mean_conflict_files": 0.0,
        "mean_conflict_lines": 0.0,
        "mean_conflict_lines_conflicting": "",
    }
    strata_rows.append(diag_row)
    ledger_csv_rows.append(diag_row)

    # ------------------------------------------------------------------
    # Part B2: Global AgenticFlict x aidev_all_repo across Java, C#, Go, Rust
    # ------------------------------------------------------------------
    log.info("Computing Global AgenticFlict x aidev_all_repo across Java, C#, Go, Rust")
    global_af_raw = con.execute(f"""
        SELECT
            r.language,
            COUNT(*) AS total_matched_prs,
            SUM(CASE WHEN af.conflict_label IS NOT NULL THEN 1 ELSE 0 END) AS eval_n,
            SUM(CASE WHEN af.conflict_label = true THEN 1 ELSE 0 END) AS conflict_k,
            ROUND(AVG(COALESCE(CAST(af.num_conflict_files AS DOUBLE), 0.0))
                  FILTER (WHERE af.conflict_label IS NOT NULL), 3) AS mean_cf_files_all,
            ROUND(AVG(COALESCE(CAST(af.num_conflict_files AS DOUBLE), 0.0))
                  FILTER (WHERE af.conflict_label = true), 3) AS mean_cf_files_conf,
            ROUND(AVG(COALESCE(CAST(af.conflict_lines AS DOUBLE), 0.0))
                  FILTER (WHERE af.conflict_label IS NOT NULL), 2) AS mean_cf_lines_all,
            ROUND(AVG(COALESCE(CAST(af.conflict_lines AS DOUBLE), 0.0))
                  FILTER (WHERE af.conflict_label = true), 2) AS mean_cf_lines_conf,
            ROUND(MEDIAN(COALESCE(CAST(af.conflict_lines AS DOUBLE), 0.0))
                  FILTER (WHERE af.conflict_label = true), 2) AS median_cf_lines_conf,
            ROUND(QUANTILE_CONT(COALESCE(CAST(af.conflict_lines AS DOUBLE), 0.0), 0.90)
                  FILTER (WHERE af.conflict_label = true), 2) AS p90_cf_lines_conf,
            ROUND(AVG(COALESCE(CAST(af.num_conflict_regions AS DOUBLE), 0.0))
                  FILTER (WHERE af.conflict_label = true), 2) AS mean_cf_regions_conf
        FROM read_csv_auto('{f_af_pr.as_posix()}', header=true) af
        JOIN read_parquet('{f_all_repo.as_posix()}') r
          ON LOWER(TRIM(af.repo_full_name)) = LOWER(r.full_name)
        WHERE r.language IN ('Java', 'C#', 'Go', 'Rust')
        GROUP BY 1
        ORDER BY eval_n DESC
    """).fetchall()

    global_af_files_rows = con.execute(f"""
        SELECT
            r.language,
            COUNT(*) AS conflict_file_rows,
            SUM(CASE WHEN aff.conflict_type = 'both_modified' THEN 1 ELSE 0 END) AS both_modified_files,
            SUM(CASE WHEN aff.conflict_type IN ('deleted_by_us', 'deleted_by_them') THEN 1 ELSE 0 END) AS delete_conflict_files,
            SUM(CASE WHEN aff.conflict_type IN ('added_by_us', 'added_by_them', 'both_added') THEN 1 ELSE 0 END) AS add_conflict_files,
            ROUND(AVG(COALESCE(CAST(aff.conflict_lines_in_file AS DOUBLE), 0.0)), 2) AS mean_conflict_lines_in_file
        FROM read_csv_auto('{f_af_files.as_posix()}', quote='"', escape='"', header=true) aff
        JOIN read_parquet('{f_all_repo.as_posix()}') r
          ON LOWER(TRIM(aff.repo_full_name)) = LOWER(r.full_name)
        WHERE r.language IN ('Java', 'C#', 'Go', 'Rust')
        GROUP BY 1
        ORDER BY conflict_file_rows DESC
    """).fetchall()
    af_file_map = {
        str(r[0]): {
            "conflict_file_rows": int(r[1]),
            "both_modified_files": int(r[2]),
            "delete_conflict_files": int(r[3]),
            "add_conflict_files": int(r[4]),
            "mean_conflict_lines_in_file": float(r[5]) if r[5] is not None else None,
        }
        for r in global_af_files_rows
    }

    global_af_by_lang: list[dict[str, Any]] = []
    lang_eval_map: dict[str, tuple[int, int]] = {}
    for r in global_af_raw:
        lang = str(r[0])
        total_matched, eval_n, conf_k = int(r[1]), int(r[2]), int(r[3])
        ci_lo, ci_hi = _wilson_pct(conf_k, eval_n)
        crate = _safe_rate(conf_k, eval_n)
        lang_eval_map[lang] = (eval_n, conf_k)
        fstats = af_file_map.get(lang, {})
        entry = {
            "language": lang,
            "language_regime": _map_regime(lang),
            "total_matched_prs": total_matched,
            "evaluated_prs_n": eval_n,
            "conflict_prs_k": conf_k,
            "conflict_rate_pct": crate,
            "conflict_ci95_low": ci_lo,
            "conflict_ci95_high": ci_hi,
            "mean_conflict_files_all": float(r[4]) if r[4] is not None else None,
            "mean_conflict_files_conflicting": float(r[5]) if r[5] is not None else None,
            "mean_conflict_lines_all": float(r[6]) if r[6] is not None else None,
            "mean_conflict_lines_conflicting": float(r[7]) if r[7] is not None else None,
            "median_conflict_lines_conflicting": float(r[8]) if r[8] is not None else None,
            "p90_conflict_lines_conflicting": float(r[9]) if r[9] is not None else None,
            "mean_conflict_regions_conflicting": float(r[10]) if r[10] is not None else None,
            **fstats,
        }
        global_af_by_lang.append(entry)
        ledger_csv_rows.append(
            {
                "record_type": "stratum",
                "panel": "Global_AgenticFlict_AllRepo",
                "dimension": "target_language",
                "scope": "AgenticFlict_x_aidev_all_repo",
                "stratum": lang,
                "n": eval_n,
                "k_event": conf_k,
                "rate_pct": crate,
                "ci95_low": ci_lo,
                "ci95_high": ci_hi,
                "szz_14d_pct": "",
                "szz_30d_pct": "",
                "szz_30d_ci95_low": "",
                "szz_30d_ci95_high": "",
                "cold_file_szz_30d_pct": "",
                "file_survival_30d_pct": "",
                "conflict_rate_pct": crate,
                "mean_conflict_files": entry["mean_conflict_files_all"],
                "mean_conflict_lines": entry["mean_conflict_lines_all"],
                "mean_conflict_lines_conflicting": entry["mean_conflict_lines_conflicting"],
            }
        )

    global_af_regime_raw = con.execute(f"""
        SELECT
            CASE
                WHEN r.language IN ('Java', 'C#') THEN 'Managed_OO'
                WHEN r.language IN ('Rust', 'Go') THEN 'Compiled_Systems'
                ELSE 'Other'
            END AS regime,
            COUNT(*) AS total_matched_prs,
            SUM(CASE WHEN af.conflict_label IS NOT NULL THEN 1 ELSE 0 END) AS eval_n,
            SUM(CASE WHEN af.conflict_label = true THEN 1 ELSE 0 END) AS conflict_k,
            ROUND(AVG(COALESCE(CAST(af.num_conflict_files AS DOUBLE), 0.0))
                  FILTER (WHERE af.conflict_label IS NOT NULL), 3) AS mean_cf_files_all,
            ROUND(AVG(COALESCE(CAST(af.conflict_lines AS DOUBLE), 0.0))
                  FILTER (WHERE af.conflict_label IS NOT NULL), 2) AS mean_cf_lines_all,
            ROUND(AVG(COALESCE(CAST(af.conflict_lines AS DOUBLE), 0.0))
                  FILTER (WHERE af.conflict_label = true), 2) AS mean_cf_lines_conf,
            ROUND(MEDIAN(COALESCE(CAST(af.conflict_lines AS DOUBLE), 0.0))
                  FILTER (WHERE af.conflict_label = true), 2) AS median_cf_lines_conf
        FROM read_csv_auto('{f_af_pr.as_posix()}', header=true) af
        JOIN read_parquet('{f_all_repo.as_posix()}') r
          ON LOWER(TRIM(af.repo_full_name)) = LOWER(r.full_name)
        WHERE r.language IN ('Java', 'C#', 'Go', 'Rust')
        GROUP BY 1
        ORDER BY 1
    """).fetchall()

    global_af_by_regime: list[dict[str, Any]] = []
    regime_eval_map: dict[str, tuple[int, int]] = {}
    for r in global_af_regime_raw:
        reg = str(r[0])
        total_matched, eval_n, conf_k = int(r[1]), int(r[2]), int(r[3])
        ci_lo, ci_hi = _wilson_pct(conf_k, eval_n)
        crate = _safe_rate(conf_k, eval_n)
        regime_eval_map[reg] = (eval_n, conf_k)
        entry = {
            "language_regime": reg,
            "total_matched_prs": total_matched,
            "evaluated_prs_n": eval_n,
            "conflict_prs_k": conf_k,
            "conflict_rate_pct": crate,
            "conflict_ci95_low": ci_lo,
            "conflict_ci95_high": ci_hi,
            "mean_conflict_files_all": float(r[4]) if r[4] is not None else None,
            "mean_conflict_lines_all": float(r[5]) if r[5] is not None else None,
            "mean_conflict_lines_conflicting": float(r[6]) if r[6] is not None else None,
            "median_conflict_lines_conflicting": float(r[7]) if r[7] is not None else None,
        }
        global_af_by_regime.append(entry)
        ledger_csv_rows.append(
            {
                "record_type": "stratum",
                "panel": "Global_AgenticFlict_AllRepo",
                "dimension": "language_regime",
                "scope": "AgenticFlict_x_aidev_all_repo",
                "stratum": reg,
                "n": eval_n,
                "k_event": conf_k,
                "rate_pct": crate,
                "ci95_low": ci_lo,
                "ci95_high": ci_hi,
                "szz_14d_pct": "",
                "szz_30d_pct": "",
                "szz_30d_ci95_low": "",
                "szz_30d_ci95_high": "",
                "cold_file_szz_30d_pct": "",
                "file_survival_30d_pct": "",
                "conflict_rate_pct": crate,
                "mean_conflict_files": entry["mean_conflict_files_all"],
                "mean_conflict_lines": entry["mean_conflict_lines_all"],
                "mean_conflict_lines_conflicting": entry["mean_conflict_lines_conflicting"],
            }
        )

    # Repo-clustered multivariable logistic regression on Global AgenticFlict x aidev_all_repo
    global_af_reg_rows = con.execute(f"""
        SELECT
            LOWER(TRIM(af.repo_full_name)) AS repo_l,
            r.language,
            CASE WHEN r.language IN ('Rust', 'Go') THEN 1 ELSE 0 END AS is_compiled_systems,
            CASE WHEN af.conflict_label = true THEN 1 ELSE 0 END AS has_conflict,
            LN(1.0 + GREATEST(0.0, COALESCE(CAST(af.pr_additions AS DOUBLE), 0.0)
                                 + COALESCE(CAST(af.pr_deletions AS DOUBLE), 0.0))) AS log_churn,
            LN(1.0 + GREATEST(0.0, COALESCE(CAST(af.pr_changed_files AS DOUBLE), 0.0))) AS log_files,
            LN(1.0 + GREATEST(0.0, COALESCE(CAST(af.pr_commits AS DOUBLE), 0.0))) AS log_commits
        FROM read_csv_auto('{f_af_pr.as_posix()}', header=true) af
        JOIN read_parquet('{f_all_repo.as_posix()}') r
          ON LOWER(TRIM(af.repo_full_name)) = LOWER(r.full_name)
        WHERE r.language IN ('Java', 'C#', 'Go', 'Rust')
          AND af.conflict_label IS NOT NULL
    """).fetchall()

    global_af_logistic_models: dict[str, dict[str, Any]] = {}
    if global_af_reg_rows:
        af_repos = [str(r[0]) for r in global_af_reg_rows]
        af_y = np.array([int(r[3]) for r in global_af_reg_rows], dtype=np.float64)
        af_X_regime = np.array(
            [[float(r[2]), float(r[4]), float(r[5]), float(r[6])] for r in global_af_reg_rows],
            dtype=np.float64,
        )
        global_af_logistic_models["primary_regime_model"] = _fit_clustered_fe_logistic_regression(
            af_X_regime,
            af_y,
            ["is_compiled_systems", "log_churn", "log_files", "log_commits"],
            repo_ids=None,
            cluster_ids=af_repos,
            model_name="Global_AgenticFlict_Regime_ClusteredLogit",
            cohort_scope="AgenticFlict_x_aidev_all_repo_4Langs",
            outcome="has_conflict",
            log=log,
        )
        af_X_lang = np.array(
            [
                [
                    1.0 if r[1] == "C#" else 0.0,
                    1.0 if r[1] == "Go" else 0.0,
                    1.0 if r[1] == "Rust" else 0.0,
                    float(r[4]),
                    float(r[5]),
                    float(r[6]),
                ]
                for r in global_af_reg_rows
            ],
            dtype=np.float64,
        )
        global_af_logistic_models["language_dummy_model"] = _fit_clustered_fe_logistic_regression(
            af_X_lang,
            af_y,
            ["is_csharp", "is_go", "is_rust", "log_churn", "log_files", "log_commits"],
            repo_ids=None,
            cluster_ids=af_repos,
            model_name="Global_AgenticFlict_LangDummies_ClusteredLogit",
            cohort_scope="AgenticFlict_x_aidev_all_repo_4Langs_JavaRef",
            outcome="has_conflict",
            log=log,
        )
        _attach_fe_bh_fdr(global_af_logistic_models)
        _log_fe_model_coefficients(
            "Global AgenticFlict Clustered Logit", global_af_logistic_models, log
        )

    # Global AgenticFlict contrasts (Regime + pairwise target languages)
    if "Managed_OO" in regime_eval_map and "Compiled_Systems" in regime_eval_map:
        n1, k1 = regime_eval_map["Managed_OO"]
        n2, k2 = regime_eval_map["Compiled_Systems"]
        contrasts.append(
            _build_contrast_record(
                panel="Global_AgenticFlict_AllRepo",
                dimension="regime_conflict_rate",
                scope="AgenticFlict_x_aidev_all_repo",
                contrast_name="Global_AgenticFlict::Managed_OO_vs_Compiled_Systems",
                arm1_label="Managed_OO",
                k1=k1,
                n1=n1,
                arm2_label="Compiled_Systems",
                k2=k2,
                n2=n2,
            )
        )
    for l1, l2 in (
        ("Java", "Rust"),
        ("C#", "Rust"),
        ("Java", "Go"),
        ("C#", "Go"),
        ("Java", "C#"),
        ("Go", "Rust"),
    ):
        if l1 in lang_eval_map and l2 in lang_eval_map:
            n1, k1 = lang_eval_map[l1]
            n2, k2 = lang_eval_map[l2]
            contrasts.append(
                _build_contrast_record(
                    panel="Global_AgenticFlict_AllRepo",
                    dimension="language_conflict_rate",
                    scope="AgenticFlict_x_aidev_all_repo",
                    contrast_name=f"Global_AgenticFlict::{l1}_vs_{l2}",
                    arm1_label=l1,
                    k1=k1,
                    n1=n1,
                    arm2_label=l2,
                    k2=k2,
                    n2=n2,
                )
            )

    # Apply BH-FDR across unique primary Part B contrasts BEFORE adding m05 compat aliases
    _apply_bh_fdr(contrasts)

    pb_hyp_map = {
        "All_Clean::post_review_force_pushed::0_no_post_review_fp_vs_1_post_review_fp": "RQ4_PostReview_ForcePush_All",
        "Excl_hmislk_hmis::post_review_force_pushed::0_no_post_review_fp_vs_1_post_review_fp": "RQ4_PostReview_ForcePush_ExclHmis",
        "Cold_Files_Only::post_review_force_pushed::0_no_post_review_fp_vs_1_post_review_fp": "RQ4_PostReview_ForcePush_ColdFiles",
        "Regime::Managed_OO::post_review_force_pushed::0_no_post_review_fp_vs_1_post_review_fp": "RQ4_PostReview_ForcePush_ManagedOO",
        "Regime::Compiled_Systems::post_review_force_pushed::0_no_post_review_fp_vs_1_post_review_fp": "RQ4_PostReview_ForcePush_Compiled",
        "All_Clean::any_force_pushed::0_no_any_fp_vs_1_any_fp": "RQ4_Any_ForcePush_All",
        "Excl_hmislk_hmis::any_force_pushed::0_no_any_fp_vs_1_any_fp": "RQ4_Any_ForcePush_ExclHmis",
        "All_Clean::rework_after_inline_comment::0_no_rework_vs_1_rework": "RQ4_Inline_Rework_All",
        "Excl_hmislk_hmis::rework_after_inline_comment::0_no_rework_vs_1_rework": "RQ4_Inline_Rework_ExclHmis",
        "Global_AgenticFlict::Managed_OO_vs_Compiled_Systems": "RQ4_Global_AgenticFlict_ManagedOO_vs_Compiled",
    }
    for c in contrasts:
        hid = pb_hyp_map.get(c["contrast"])
        if hid:
            c["hypothesis_id"] = hid

    # Mann-Whitney U test on conflict_lines among conflicting PRs: Managed_OO vs Compiled_Systems
    mwu_lines_rows = con.execute(f"""
        SELECT
            CASE WHEN r.language IN ('Java', 'C#') THEN 'Managed_OO' ELSE 'Compiled_Systems' END AS reg,
            COALESCE(CAST(af.conflict_lines AS DOUBLE), 0.0) AS clines,
            COALESCE(CAST(af.num_conflict_files AS DOUBLE), 0.0) AS cfiles
        FROM read_csv_auto('{f_af_pr.as_posix()}', header=true) af
        JOIN read_parquet('{f_all_repo.as_posix()}') r
          ON LOWER(TRIM(af.repo_full_name)) = LOWER(r.full_name)
        WHERE r.language IN ('Java', 'C#', 'Go', 'Rust')
          AND af.conflict_label = true
    """).fetchall()
    moo_lines = [float(r[1]) for r in mwu_lines_rows if r[0] == "Managed_OO"]
    cs_lines = [float(r[1]) for r in mwu_lines_rows if r[0] == "Compiled_Systems"]
    moo_files = [float(r[2]) for r in mwu_lines_rows if r[0] == "Managed_OO"]
    cs_files = [float(r[2]) for r in mwu_lines_rows if r[0] == "Compiled_Systems"]

    mwu_summary: dict[str, Any] = {}
    if moo_lines and cs_lines:
        u_lines, p_lines = stats.mannwhitneyu(moo_lines, cs_lines, alternative="two-sided")
        u_files, p_files = stats.mannwhitneyu(moo_files, cs_files, alternative="two-sided")
        mwu_summary = {
            "managed_oo_conflicting_n": len(moo_lines),
            "compiled_systems_conflicting_n": len(cs_lines),
            "conflict_lines_mannwhitney_u": float(u_lines),
            "conflict_lines_p_value": float(p_lines),
            "managed_oo_median_conflict_lines": round(float(np.median(moo_lines)), 2),
            "compiled_systems_median_conflict_lines": round(float(np.median(cs_lines)), 2),
            "conflict_files_mannwhitney_u": float(u_files),
            "conflict_files_p_value": float(p_files),
        }

    # Append unique non-alias contrast rows into unified CSV ledger
    for c in contrasts:
        ledger_csv_rows.append(
            {
                "record_type": "contrast",
                "panel": c["panel"],
                "dimension": c["dimension"],
                "scope": c["scope"],
                "stratum": c["contrast"],
                "n": int(c["n1"]) + int(c["n2"]),
                "k_event": int(c["k1"]) + int(c["k2"]),
                "rate_pct": "",
                "ci95_low": "",
                "ci95_high": "",
                "szz_14d_pct": "",
                "szz_30d_pct": "",
                "szz_30d_ci95_low": "",
                "szz_30d_ci95_high": "",
                "cold_file_szz_30d_pct": "",
                "file_survival_30d_pct": "",
                "conflict_rate_pct": "",
                "mean_conflict_files": "",
                "mean_conflict_lines": "",
                "mean_conflict_lines_conflicting": "",
                "arm1_label": c["arm1_label"],
                "arm1_n": c["n1"],
                "arm1_k": c["k1"],
                "arm1_pct": c["p1_pct"],
                "arm2_label": c["arm2_label"],
                "arm2_n": c["n2"],
                "arm2_k": c["k2"],
                "arm2_pct": c["p2_pct"],
                "diff_pp": c["diff_pp"],
                "relative_shift_pct": c["relative_shift_pct"],
                "z_stat": c["z_stat"],
                "p_value_z": c["p_value"],
                "q_value_z": round(float(c["q_value_z"]), 8),
                "fisher_p": c["fisher_p"],
                "q_value_fisher": round(float(c["q_value_fisher"]), 8),
                "cohens_h": c["cohens_h"],
                "achieved_power_pct": c["achieved_power_pct"],
                "power_status": c["power_status"],
            }
        )

    # Preserve m05 downstream lookup keys pointing strictly to true post_review_force_pushed & rework values
    contrasts_by_name = {c["contrast"]: c for c in contrasts}
    compat_alias_map = [
        (
            "All_Clean::post_review_force_pushed::0_no_post_review_fp_vs_1_post_review_fp",
            "ALL_u30::force_pushed::0_no_force_push_vs_1_force_pushed",
            "ALL_u30",
            "post_review_force_pushed",
            "RQ4_PostReview_ForcePush_All",
        ),
        (
            "Cold_Files_Only::post_review_force_pushed::0_no_post_review_fp_vs_1_post_review_fp",
            "Cold_Files_Only::force_pushed::0_no_force_push_vs_1_force_pushed",
            "Cold_Files_Only",
            "post_review_force_pushed",
            "RQ4_PostReview_ForcePush_ColdFiles",
        ),
        (
            "Regime::Managed_OO::post_review_force_pushed::0_no_post_review_fp_vs_1_post_review_fp",
            "Regime::Managed_OO::force_pushed::0_no_force_push_vs_1_force_pushed",
            "Regime::Managed_OO",
            "post_review_force_pushed",
            "RQ4_PostReview_ForcePush_ManagedOO",
        ),
        (
            "Regime::Compiled_Systems::post_review_force_pushed::0_no_post_review_fp_vs_1_post_review_fp",
            "Regime::Compiled_Systems::force_pushed::0_no_force_push_vs_1_force_pushed",
            "Regime::Compiled_Systems",
            "post_review_force_pushed",
            "RQ4_PostReview_ForcePush_Compiled",
        ),
        (
            "All_Clean::rework_after_inline_comment::0_no_rework_vs_1_rework",
            "ALL_u30::rework_after_inline_comment::0_no_rework_vs_1_rework",
            "ALL_u30",
            "rework_after_inline_comment",
            "RQ4_Inline_Rework_All",
        ),
    ]
    for src_name, alias_name, alias_scope, alias_dim, hyp_id in compat_alias_map:
        src = contrasts_by_name.get(src_name)
        if src and alias_name not in contrasts_by_name:
            alias_rec = dict(src)
            alias_rec["contrast"] = alias_name
            alias_rec["scope"] = alias_scope
            alias_rec["dimension"] = alias_dim
            alias_rec["hypothesis_id"] = hyp_id
            alias_rec["is_m05_compat_alias"] = True
            alias_rec["source_contrast"] = src_name
            contrasts.append(alias_rec)

    ledger_out_path = paths.tables_dir / "polyglot_forcepush_agenticflict_ledger.csv"
    ledger_fields = [
        "record_type",
        "panel",
        "dimension",
        "scope",
        "stratum",
        "n",
        "k_event",
        "rate_pct",
        "ci95_low",
        "ci95_high",
        "szz_14d_pct",
        "szz_30d_pct",
        "szz_30d_ci95_low",
        "szz_30d_ci95_high",
        "cold_file_szz_30d_pct",
        "file_survival_30d_pct",
        "conflict_rate_pct",
        "mean_conflict_files",
        "mean_conflict_lines",
        "mean_conflict_lines_conflicting",
        "arm1_label",
        "arm1_n",
        "arm1_k",
        "arm1_pct",
        "arm2_label",
        "arm2_n",
        "arm2_k",
        "arm2_pct",
        "diff_pp",
        "relative_shift_pct",
        "z_stat",
        "p_value_z",
        "q_value_z",
        "fisher_p",
        "q_value_fisher",
        "cohens_h",
        "achieved_power_pct",
        "power_status",
    ]
    write_csv_strict(ledger_out_path, ledger_fields, ledger_csv_rows)
    log.info(
        "Exported Part B ledger: path=%s | rows=%d | sha256=%s",
        ledger_out_path,
        len(ledger_csv_rows),
        compute_sha256(ledger_out_path),
    )
    log.info("Global AgenticFlict x aidev_all_repo by language: %s", global_af_by_lang)
    log.info("Global AgenticFlict x aidev_all_repo by regime: %s", global_af_by_regime)
    log.info("Global AgenticFlict Mann-Whitney U (conflicting PRs): %s", mwu_summary)

    con.execute("DROP TABLE IF EXISTS _tmp_m04_pingpong")
    return {
        "cohort_filter": "v_m04_szz_u30_clean (uncensored_30d == 1 AND src_files_count >= 1 AND NOT non_prod_repo AND NOT human_bot)",
        "matched_all_aidev_szz_u30_n": matched_all_aidev_n,
        "excluded_src0_nonprod_bot_n": matched_all_aidev_n - n_clean_aidev,
        "matched_aidev_szz_u30_n": n_clean_aidev,
        "any_force_pushed_n": n_any_fp,
        "post_review_force_pushed_n": n_post_fp,
        "pre_review_only_force_pushed_n": n_pre_only_fp,
        "force_pushed_n": n_post_fp,
        "rework_after_inline_n": n_rew,
        "with_review_timestamp_n": n_has_rev_ts,
        "agenticflict_evaluated_in_szz_n": n_af_eval,
        "agenticflict_conflicts_in_szz_n": n_af_conf,
        "agenticflict_szz_diagnostic": agenticflict_szz_diagnostic,
        "observed_guardrail_tiers": distinct_tiers,
        "observed_languages": distinct_langs,
        "ledger_csv": str(ledger_out_path),
        "strata": strata_rows,
        "statistical_contrasts": contrasts,
        "fe_logistic_models": part_b_fe_models,
        "global_agenticflict_all_repo": {
            "by_language": global_af_by_lang,
            "by_regime": global_af_by_regime,
            "mannwhitney_conflicting_prs": mwu_summary,
            "repo_clustered_logistic_regressions": global_af_logistic_models,
        },
    }, ledger_csv_rows


def run_m04(paths: PolyglotPathConfig | None = None) -> dict[str, Any]:
    """Execute Module m04 end-to-end and write CSV/JSON artifacts."""
    cfg = paths if paths is not None else get_polyglot_paths()
    cfg.ensure_dirs()

    log, ts_log_path = setup_verbose_logger(
        "m04_test_adaptedness_and_forcepush",
        cfg.logs_dir,
        cumulative_filename="polyglot_execution.log",
    )
    log.info("Starting m04_test_adaptedness_and_forcepush (log=%s)", ts_log_path)

    con = duckdb.connect()
    try:
        provenance = [
            _log_input_provenance(
                con,
                "polyglot_szz_pr_ledger",
                cfg.tables_dir / "polyglot_szz_pr_ledger.csv",
                "csv",
                log,
                required=True,
            ),
            _log_input_provenance(
                con,
                "polyglot_compiler_shields_ledger",
                cfg.tables_dir / "polyglot_compiler_shields_ledger.csv",
                "csv",
                log,
                required=False,
            ),
            _log_input_provenance(
                con,
                "agentic_prs_test_quality",
                cfg.scratch_dir / "agentic_prs" / "pr_test_quality.parquet",
                "parquet",
                log,
                required=True,
            ),
            _log_input_provenance(
                con,
                "aidev_pull_request",
                cfg.scratch_dir / "aidev" / "pull_request.parquet",
                "parquet",
                log,
                required=True,
            ),
            _log_input_provenance(
                con,
                "aidev_repository",
                cfg.scratch_dir / "aidev" / "repository.parquet",
                "parquet",
                log,
                required=True,
            ),
            _log_input_provenance(
                con,
                "aidev_all_repo",
                cfg.scratch_dir / "aidev" / "aidev_all_repo.parquet",
                "parquet",
                log,
                required=True,
            ),
            _log_input_provenance(
                con,
                "aidev_pr_timeline",
                cfg.scratch_dir / "aidev" / "pr_timeline.parquet",
                "parquet",
                log,
                required=True,
            ),
            _log_input_provenance(
                con,
                "aidev_pr_reviews",
                cfg.scratch_dir / "aidev" / "pr_reviews.parquet",
                "parquet",
                log,
                required=True,
            ),
            _log_input_provenance(
                con,
                "aidev_pr_review_comments_v2",
                cfg.scratch_dir / "aidev" / "pr_review_comments_v2.parquet",
                "parquet",
                log,
                required=True,
            ),
            _log_input_provenance(
                con,
                "agenticflict_pr_clean",
                cfg.scratch_dir / "agenticflict" / "data" / "clean" / "agenticflict_pr_clean.csv",
                "csv",
                log,
                required=True,
            ),
            _log_input_provenance(
                con,
                "agenticflict_conflict_files_clean",
                cfg.scratch_dir
                / "agenticflict"
                / "data"
                / "clean"
                / "agenticflict_conflict_files_clean.csv",
                "csv",
                log,
                required=True,
            ),
        ]

        szz_summary = _prepare_szz_u30_view(con, cfg, log)
        part_a = _run_part_a_test_quality(con, cfg, log)
        part_b, _ = _run_part_b_forcepush_and_agenticflict(con, cfg, log)

        prov_rows = {str(p.get("label", "")): int(p.get("rows") or 0) for p in provenance}
        af_by_regime = part_b.get("global_agenticflict_all_repo", {}).get("by_regime", [])
        af_evaluated_total = sum(int(r.get("evaluated_prs_n", 0)) for r in af_by_regime)
        attrition_conservation = {
            "szz_u30_to_clean_prod": make_attrition_record(
                "m04_szz_u30_to_clean_prod",
                int(szz_summary["deduplicated_uncensored_30d_rows"]),
                int(szz_summary["clean_uncensored_30d_rows"]),
                "Deduplicated uncensored-30d SZZ rows filtered to src_files_count >= 1, excluding non-prod doc repos and [bot]/maestro Human_Engineer baselines.",
            ),
            "agentic_prs_to_szz_u30_all": make_attrition_record(
                "m04_agentic_prs_test_quality_szz_all_match",
                prov_rows.get("agentic_prs_test_quality", int(part_a["matched_all_u30_n"])),
                int(part_a["matched_all_u30_n"]),
                "Raw AgenticPRs test-quality rows matched to unfiltered uncensored-30d polyglot SZZ ledger.",
            ),
            "agentic_prs_szz_u30_all_to_clean": make_attrition_record(
                "m04_agentic_prs_szz_u30_all_to_clean",
                int(part_a["matched_all_u30_n"]),
                int(part_a["matched_prs_n"]),
                "Matched AgenticPRs x SZZ u30 cohort after removing src_files_count == 0, non-prod doc repos, and [bot]/maestro baselines.",
            ),
            "agentic_prs_to_szz_u30": make_attrition_record(
                "m04_agentic_prs_test_quality_szz_match",
                prov_rows.get("agentic_prs_test_quality", int(part_a["matched_prs_n"])),
                int(part_a["matched_prs_n"]),
                "Raw AgenticPRs test-quality rows matched to clean (src_files_count >= 1) uncensored-30d polyglot SZZ ledger.",
            ),
            "aidev_forcepush_to_szz_u30_all": make_attrition_record(
                "m04_aidev_forcepush_szz_all_match",
                prov_rows.get("aidev_pull_request", int(part_b["matched_all_aidev_szz_u30_n"])),
                int(part_b["matched_all_aidev_szz_u30_n"]),
                "Raw AIDev PR rows matched to unfiltered uncensored-30d polyglot SZZ ledger.",
            ),
            "aidev_forcepush_szz_u30_all_to_clean": make_attrition_record(
                "m04_aidev_forcepush_szz_all_to_clean",
                int(part_b["matched_all_aidev_szz_u30_n"]),
                int(part_b["matched_aidev_szz_u30_n"]),
                "Matched AIDev x SZZ u30 cohort after removing src_files_count == 0, non-prod doc repos, and [bot]/maestro baselines.",
            ),
            "aidev_forcepush_to_szz_u30": make_attrition_record(
                "m04_aidev_forcepush_szz_match",
                prov_rows.get("aidev_pull_request", int(part_b["matched_aidev_szz_u30_n"])),
                int(part_b["matched_aidev_szz_u30_n"]),
                "Raw AIDev PR rows matched into clean uncensored-30d force-push/inline-rework SZZ cohort.",
            ),
            "agenticflict_target_regimes": make_attrition_record(
                "m04_agenticflict_target_regimes",
                prov_rows.get("agenticflict_pr_clean", af_evaluated_total),
                af_evaluated_total,
                "Raw AgenticFlict PR rows mapped to Managed_OO (Java/C#) vs. Compiled_Systems (Go/Rust).",
            ),
        }

        summary = _sanitize_finite(
            {
                "module": "m04_test_adaptedness_and_forcepush",
                "generated_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                "log_file": str(ts_log_path),
                "input_provenance": provenance,
                "szz_u30_cohort": szz_summary,
                "attrition_conservation": attrition_conservation,
                "part_a_test_quality_szz": part_a,
                "part_b_forcepush_and_agenticflict": part_b,
            }
        )

        json_out_path = cfg.results_dir / "polyglot_test_adaptedness_and_forcepush_summary.json"
        json_out_path.parent.mkdir(parents=True, exist_ok=True)
        json_out_path.write_text(json.dumps(summary, indent=2, allow_nan=False), encoding="utf-8")
        log.info(
            "Exported m04 summary JSON: path=%s | sha256=%s",
            json_out_path,
            compute_sha256(json_out_path),
        )
        return summary
    finally:
        con.close()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Module m04: Test Adaptedness (G-05), Force-Push/Rework & AgenticFlict Analysis"
    )
    parser.parse_args()
    run_m04()


if __name__ == "__main__":
    main()
