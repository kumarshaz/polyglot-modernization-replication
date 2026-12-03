"""Deterministic statistical primitives, Mantel-Haenszel, fixed-effects logit, and logging helpers."""

from __future__ import annotations

import csv
import hashlib
import math
from pathlib import Path
from typing import Any, Sequence

import numpy as np
from scipy import stats

from .logging_utils import setup_verbose_logger
from .stats_utils import (
    bh_fdr,
    fisher_exact_2x2,
    two_prop_z_test,
    wilson_ci,
    yaml_frontmatter,
)

_Z_975 = 1.959963984540054


def _norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def compute_sha256(filepath: Path) -> str:
    """Compute hex SHA-256 digest of a local file for Rule 6 provenance logging."""
    h = hashlib.sha256()
    with Path(filepath).open("rb") as f:
        while chunk := f.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def write_csv_strict(path: Path, fieldnames: list[str], rows: list[dict[str, Any]]) -> None:
    """Write a deterministic UTF-8 CSV file creating parent directories as needed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def mantel_haenszel_2x2(strata: Sequence[tuple[int, int, int, int]]) -> dict[str, Any]:
    """
    Exact Cochran-Mantel-Haenszel pooled odds ratio with Robins-Breslow-Greenland
    95% CI and CMH chi-square p-value.
    Each tuple is `(a, b, c, d)`:
      - Treatment arm: `a` events, `b` non-events (`n1 = a + b`)
      - Control arm:   `c` events, `d` non-events (`n0 = c + d`)
    """
    valid = [(a, b, c, d) for (a, b, c, d) in strata if (a + b) > 0 and (c + d) > 0]
    if not valid:
        return {
            "matched_strata": 0,
            "treat_k": 0,
            "treat_n": 0,
            "treat_pct": 0.0,
            "ctrl_k": 0,
            "ctrl_n": 0,
            "ctrl_pct": 0.0,
            "or_mh": None,
            "ci95_low": None,
            "ci95_high": None,
            "cmh_chi2": None,
            "p_value": 1.0,
        }

    num_or = den_or = cmh_num = cmh_var = 0.0
    p_r = p_s = q_r = q_s = 0.0
    t_k = t_n = c_k = c_n = 0

    for a, b, c, d in valid:
        n1 = a + b
        n0 = c + d
        m1 = a + c
        m0 = b + d
        n = n1 + n0
        t_k += a
        t_n += n1
        c_k += c
        c_n += n0
        if n <= 1:
            continue
        r_i = (a * d) / n
        s_i = (b * c) / n
        num_or += r_i
        den_or += s_i
        p_i = (a + d) / n
        q_i = (b + c) / n
        p_r += p_i * r_i
        p_s += p_i * s_i
        q_r += q_i * r_i
        q_s += q_i * s_i

        exp_a = (n1 * m1) / n
        var_a = (n1 * n0 * m1 * m0) / (n * n * (n - 1.0))
        cmh_num += a - exp_a
        cmh_var += var_a

    if cmh_var > 0.0:
        chi2 = (abs(cmh_num) - 0.5) ** 2 / cmh_var if abs(cmh_num) > 0.5 else (cmh_num ** 2) / cmh_var
        p_val = float(stats.chi2.sf(chi2, df=1))
    else:
        chi2 = 0.0
        p_val = 1.0

    if num_or > 0.0 and den_or > 0.0:
        or_mh = num_or / den_or
        var_log_or = (
            p_r / (2.0 * num_or * num_or)
            + (p_s + q_r) / (2.0 * num_or * den_or)
            + q_s / (2.0 * den_or * den_or)
        )
        se = math.sqrt(max(0.0, var_log_or))
        ci_lo = math.exp(math.log(or_mh) - _Z_975 * se)
        ci_hi = math.exp(math.log(or_mh) + _Z_975 * se)
    else:
        or_mh = ci_lo = ci_hi = None

    return {
        "matched_strata": len(valid),
        "treat_k": t_k,
        "treat_n": t_n,
        "treat_pct": round(100.0 * t_k / t_n, 2) if t_n else 0.0,
        "ctrl_k": c_k,
        "ctrl_n": c_n,
        "ctrl_pct": round(100.0 * c_k / c_n, 2) if c_n else 0.0,
        "or_mh": round(or_mh, 4) if or_mh is not None else None,
        "ci95_low": round(ci_lo, 4) if ci_lo is not None else None,
        "ci95_high": round(ci_hi, 4) if ci_hi is not None else None,
        "cmh_chi2": round(chi2, 4),
        "p_value": p_val,
    }


def _compute_cluster_sandwich_se(
    inv_bread: np.ndarray,
    row_scores: np.ndarray,
    cluster_ids: Sequence[str],
    fallback_se: np.ndarray,
) -> tuple[np.ndarray, int]:
    """Compute Lin-Wei / Liang-Zeger cluster-robust sandwich SEs with G/(G-1) correction."""
    if len(cluster_ids) != row_scores.shape[0]:
        raise ValueError(
            f"cluster_ids length ({len(cluster_ids)}) does not match observations ({row_scores.shape[0]})"
        )
    if row_scores.shape[0] == 0:
        return fallback_se.copy(), 0
    _, inv_idx = np.unique(np.asarray([str(c) for c in cluster_ids], dtype=object), return_inverse=True)
    n_clusters = int(inv_idx.max()) + 1
    if n_clusters < 2:
        return fallback_se.copy(), n_clusters
    k = row_scores.shape[1]
    cluster_sums = np.zeros((n_clusters, k), dtype=np.float64)
    np.add.at(cluster_sums, inv_idx, row_scores)
    scale = n_clusters / float(n_clusters - 1)
    meat = (cluster_sums.T @ cluster_sums) * scale
    v_rob = inv_bread @ meat @ inv_bread
    se_rob = np.sqrt(np.maximum(1e-18, np.diag(v_rob)))
    return se_rob, n_clusters


def fit_fixed_effects_logistic_regression(
    X_cov: np.ndarray,
    y: np.ndarray,
    cov_names: list[str],
    repo_ids: list[str] | None = None,
    cov_ridge: float = 1e-6,
    fe_ridge: float = 1e-3,
    min_stratum_obs: int = 2,
    cluster_ids: Sequence[str] | None = None,
) -> dict[str, Any]:
    """
    Exact Maximum Likelihood Logistic Regression via IRLS/Newton-Raphson with optional
    repository fixed effects (`repo_id` one-hot dummies restricted to informative strata
    having both event and non-event observations) and optional Lin-Wei / Liang-Zeger
    cluster-robust sandwich variance (`cluster_ids`).
    """
    n = len(y)
    if cluster_ids is not None and len(cluster_ids) != n:
        raise ValueError(
            f"cluster_ids length ({len(cluster_ids)}) must match y length ({n})"
        )
    if n < 10 or len(set(int(v) for v in y)) < 2:
        res_empty: dict[str, Any] = {
            "n_obs": int(n),
            "n_events": int(np.sum(y)) if n else 0,
            "n_repo_fixed_effects": 0,
            "converged": False,
            "coefficients": [],
        }
        if cluster_ids is not None:
            res_empty["n_clusters"] = 0
        return res_empty

    # Filter to informative repo strata when fixed effects are requested
    keep_mask = np.ones(n, dtype=bool)
    fe_cols: list[np.ndarray] = []
    fe_names: list[str] = []

    if repo_ids is not None:
        by_repo: dict[str, list[int]] = {}
        for idx, rid in enumerate(repo_ids):
            by_repo.setdefault(rid, []).append(idx)
        informative_repos = sorted(
            rid
            for rid, idxs in by_repo.items()
            if len(idxs) >= min_stratum_obs and len({int(y[i]) for i in idxs}) == 2
        )
        inf_set = set(informative_repos)
        keep_mask = np.array([rid in inf_set for rid in repo_ids], dtype=bool)
        if int(np.sum(keep_mask)) >= 15 and len(informative_repos) >= 2:
            kept_rids = [rid for rid, m in zip(repo_ids, keep_mask) if m]
            # Drop first informative repo as reference level
            for rid in informative_repos[1:]:
                fe_cols.append(np.array([1.0 if r == rid else 0.0 for r in kept_rids], dtype=np.float64))
                fe_names.append(f"fe_repo::{rid}")
        else:
            keep_mask = np.ones(n, dtype=bool)

    X_sub = X_cov[keep_mask].astype(np.float64)
    y_sub = y[keep_mask].astype(np.float64)
    kept_clusters = (
        [str(cid) for cid, m in zip(cluster_ids, keep_mask) if m]
        if cluster_ids is not None
        else None
    )
    n_sub = len(y_sub)
    if n_sub < 10 or len(set(int(v) for v in y_sub)) < 2:
        res_sub_empty: dict[str, Any] = {
            "n_obs": int(n_sub),
            "n_events": int(np.sum(y_sub)) if n_sub else 0,
            "n_repo_fixed_effects": 0,
            "converged": False,
            "coefficients": [],
        }
        if cluster_ids is not None:
            res_sub_empty["n_clusters"] = 0
        return res_sub_empty

    cols = [np.ones(n_sub, dtype=np.float64), X_sub]
    if fe_cols:
        cols.extend(col[:, None] for col in fe_cols)
    X_design = np.column_stack(cols)
    all_names = ["intercept"] + list(cov_names) + fe_names
    k = X_design.shape[1]

    pen_diag = np.zeros(k, dtype=np.float64)
    pen_diag[1 : 1 + len(cov_names)] = cov_ridge
    pen_diag[1 + len(cov_names) :] = fe_ridge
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
    inv_H = np.linalg.pinv(H)
    se_naive = np.sqrt(np.maximum(1e-18, np.diag(inv_H)))

    n_clusters: int | None = None
    if kept_clusters is not None:
        u_scores = (y_sub - mu)[:, None] * X_design
        se, n_clusters = _compute_cluster_sandwich_se(
            inv_H, u_scores, kept_clusters, se_naive
        )
    else:
        se = se_naive

    ll_full = float(
        np.sum(y_sub * np.log(np.clip(mu, 1e-12, 1.0)) + (1.0 - y_sub) * np.log(np.clip(1.0 - mu, 1e-12, 1.0)))
    )
    ll_null = float(n_sub * (p_bar * math.log(p_bar) + (1.0 - p_bar) * math.log(1.0 - p_bar)))
    mcfadden_r2 = 1.0 - (ll_full / ll_null) if ll_null < 0 else 0.0
    lr_stat = max(0.0, 2.0 * (ll_full - ll_null))
    lr_p = float(stats.chi2.sf(lr_stat, df=max(1, k - 1)))

    # Emit intercept + primary covariates cleanly (summarize FE count separately)
    report_count = 1 + len(cov_names)
    coefs = []
    for idx in range(report_count):
        nm = all_names[idx]
        b = float(beta[idx])
        s = float(se[idx])
        z = b / s if s > 0 else 0.0
        or_val = math.exp(min(30.0, max(-30.0, b)))
        ci_lo = math.exp(min(30.0, max(-30.0, b - _Z_975 * s)))
        ci_hi = math.exp(min(30.0, max(-30.0, b + _Z_975 * s)))
        if n_clusters is not None:
            s_naive = float(se_naive[idx])
            z_naive = b / s_naive if s_naive > 0 else 0.0
            pv_naive = float(2.0 * stats.norm.sf(abs(z_naive)))
            pv = float(2.0 * stats.norm.sf(abs(z)))
            t_df_pv = float(2.0 * stats.t.sf(abs(z), df=max(1, n_clusters - 1)))
            coefs.append(
                {
                    "feature": nm,
                    "coef": round(b, 5),
                    "se": round(s, 5),
                    "naive_se": round(s_naive, 5),
                    "z_stat": round(z, 3),
                    "p_value": pv,
                    "naive_p_value": pv_naive,
                    "t_df_p_value": t_df_pv,
                    "n_clusters": int(n_clusters),
                    "odds_ratio": round(or_val, 4),
                    "or_ci95_low": round(ci_lo, 4),
                    "or_ci95_high": round(ci_hi, 4),
                }
            )
        else:
            pv = 2.0 * (1.0 - _norm_cdf(abs(z)))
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

    out: dict[str, Any] = {
        "n_obs": int(n_sub),
        "n_events": int(np.sum(y_sub)),
        "event_rate_pct": round(100.0 * float(np.mean(y_sub)), 2),
        "n_repo_fixed_effects": len(fe_names) + (1 if fe_names else 0),
        "converged": converged,
        "log_likelihood": round(ll_full, 3),
        "ll_null": round(ll_null, 3),
        "mcfadden_r2": round(mcfadden_r2, 4),
        "lr_chi2": round(lr_stat, 3),
        "lr_p_value": lr_p,
        "coefficients": coefs,
    }
    if n_clusters is not None:
        out["n_clusters"] = int(n_clusters)
    return out


def fit_cox_ph_mle(
    times: np.ndarray,
    events: np.ndarray,
    X: np.ndarray,
    feature_names: list[str],
    ridge_eps: float = 1e-4,
    strata: Sequence[str] | None = None,
    cluster_ids: Sequence[str] | None = None,
) -> dict[str, Any]:
    """
    Stratified Breslow Cox Proportional Hazards Maximum Likelihood Estimator via
    Newton-Raphson with backtracking line search and L2 ridge regularization.
    When `strata` is supplied, restricts to informative strata having >= 1 event and
    >= 2 observations so baseline hazards cancel identically per repository.
    When `cluster_ids` is supplied, computes Lin-Wei (1989) martingale score-residual
    cluster-robust sandwich standard errors with G/(G-1) finite-cluster correction.
    """
    t_arr = np.asarray(times, dtype=np.float64)
    e_arr = np.asarray(events, dtype=np.int64)
    X_arr = np.asarray(X, dtype=np.float64)
    p = len(feature_names)
    n_total = len(t_arr)
    if cluster_ids is not None and len(cluster_ids) != n_total:
        raise ValueError(
            f"cluster_ids length ({len(cluster_ids)}) must match times length ({n_total})"
        )

    if n_total < 15 or p == 0 or X_arr.shape != (n_total, p):
        res_empty: dict[str, Any] = {
            "n_obs": int(n_total),
            "n_events": int(np.sum(e_arr)) if n_total else 0,
            "n_strata": 0,
            "converged": False,
            "partial_ll": 0.0,
            "partial_ll_null": 0.0,
            "lr_chi2": 0.0,
            "lr_p_value": 1.0,
            "coefficients": [],
        }
        if cluster_ids is not None:
            res_empty["n_clusters"] = 0
        return res_empty

    # Build ordered stratum index blocks; informative strata require >=2 obs and >=1 event.
    stratum_groups: list[tuple[np.ndarray, np.ndarray, np.ndarray, list[tuple[int, int]]]] = []
    n_obs_used = 0
    n_events_used = 0

    raw_blocks: dict[str, list[int]] = {}
    if strata is not None:
        for idx, sid in enumerate(strata):
            raw_blocks.setdefault(str(sid), []).append(idx)
    else:
        raw_blocks["__global__"] = list(range(n_total))

    for sid in sorted(raw_blocks):
        idxs = np.asarray(raw_blocks[sid], dtype=np.int64)
        ev_cnt = int(np.sum(e_arr[idxs]))
        if len(idxs) < 2 or ev_cnt < 1:
            continue
        order = np.argsort(t_arr[idxs], kind="mergesort")
        s_idx = idxs[order]
        s_t = t_arr[s_idx]
        s_e = e_arr[s_idx]
        s_X = X_arr[s_idx]

        # Precompute unique event-time tie slices (Breslow risk sets start at lo).
        tie_slices: list[tuple[int, int]] = []
        m = len(s_t)
        pos = 0
        while pos < m:
            end = pos + 1
            while end < m and s_t[end] == s_t[pos]:
                end += 1
            if int(np.sum(s_e[pos:end])) > 0:
                tie_slices.append((pos, end))
            pos = end
        if tie_slices:
            stratum_groups.append((s_e, s_X, s_idx, tie_slices))
            n_obs_used += m
            n_events_used += ev_cnt

    if n_obs_used < 15 or n_events_used < 2 or not stratum_groups:
        res_sub_empty: dict[str, Any] = {
            "n_obs": int(n_obs_used),
            "n_events": int(n_events_used),
            "n_strata": len(stratum_groups),
            "converged": False,
            "partial_ll": 0.0,
            "partial_ll_null": 0.0,
            "lr_chi2": 0.0,
            "lr_p_value": 1.0,
            "coefficients": [],
        }
        if cluster_ids is not None:
            res_sub_empty["n_clusters"] = 0
        return res_sub_empty

    def _eval_partial(beta_vec: np.ndarray, need_hess: bool = True) -> tuple[float, np.ndarray, np.ndarray]:
        ll = -0.5 * ridge_eps * float(np.dot(beta_vec, beta_vec))
        grad = -ridge_eps * beta_vec
        info = ridge_eps * np.eye(p, dtype=np.float64)

        for s_e, s_X, _, tie_slices in stratum_groups:
            eta = s_X @ beta_vec
            # Shift per stratum to prevent overflow cleanly because shift cancels in log(sum exp).
            eta_shift = float(np.clip(np.max(eta), -500.0, 500.0))
            w = np.exp(np.clip(eta - eta_shift, -30.0, 30.0))
            wx = w[:, None] * s_X

            # Reverse cumulative sums give risk-set totals S0[lo], S1[lo] in O(m * p).
            s0_rev = np.cumsum(w[::-1])[::-1]
            s1_rev = np.cumsum(wx[::-1], axis=0)[::-1]

            if need_hess:
                wxx = w[:, None, None] * (s_X[:, :, None] * s_X[:, None, :])
                s2_rev = np.cumsum(wxx[::-1], axis=0)[::-1]
            else:
                s2_rev = None

            for lo, hi in tie_slices:
                ev_mask = s_e[lo:hi] == 1
                d_t = int(np.sum(ev_mask))
                if d_t == 0:
                    continue
                s0 = max(1e-12, float(s0_rev[lo]))
                s1 = s1_rev[lo]
                mean_x = s1 / s0
                ll += float(np.sum(eta[lo:hi][ev_mask]) - eta_shift * d_t - d_t * math.log(s0))
                grad += np.sum(s_X[lo:hi][ev_mask], axis=0) - d_t * mean_x
                if need_hess and s2_rev is not None:
                    e_xx = s2_rev[lo] / s0
                    info += d_t * (e_xx - np.outer(mean_x, mean_x))

        return ll, grad, info

    beta = np.zeros(p, dtype=np.float64)
    ll_null, _, _ = _eval_partial(beta, need_hess=False)
    ll_cur = ll_null
    converged = False

    for _ in range(40):
        ll_cur, grad, info = _eval_partial(beta, need_hess=True)
        try:
            step = np.linalg.solve(info, grad)
        except np.linalg.LinAlgError:
            step = np.linalg.lstsq(info + np.eye(p) * 1e-4, grad, rcond=None)[0]
        max_step = float(np.max(np.abs(step)))
        if max_step > 2.0:
            step = step * (2.0 / max_step)

        alpha = 1.0
        accepted = False
        beta_next = beta
        for _bt in range(10):
            cand = beta + alpha * step
            ll_cand, _, _ = _eval_partial(cand, need_hess=False)
            if math.isfinite(ll_cand) and ll_cand >= ll_cur - 1e-7:
                beta_next = cand
                accepted = True
                break
            alpha *= 0.5
        if not accepted:
            break
        diff = float(np.max(np.abs(beta_next - beta)))
        beta = beta_next
        if diff < 1e-6:
            converged = True
            break

    ll_final, _, info_final = _eval_partial(beta, need_hess=True)
    inv_info = np.linalg.pinv(info_final)
    se_naive = np.sqrt(np.maximum(1e-18, np.diag(inv_info)))

    n_clusters: int | None = None
    if cluster_ids is not None:
        all_scores: list[np.ndarray] = []
        all_clusters: list[str] = []
        for s_e, s_X, s_idx, tie_slices in stratum_groups:
            m = len(s_e)
            eta = s_X @ beta
            eta_shift = float(np.clip(np.max(eta), -500.0, 500.0))
            w = np.exp(np.clip(eta - eta_shift, -30.0, 30.0))
            wx = w[:, None] * s_X
            s0_rev = np.cumsum(w[::-1])[::-1]
            s1_rev = np.cumsum(wx[::-1], axis=0)[::-1]

            event_term = np.zeros((m, p), dtype=np.float64)
            d_haz = np.zeros(m, dtype=np.float64)
            d_haz_x = np.zeros((m, p), dtype=np.float64)

            for lo, hi in tie_slices:
                ev_local = np.flatnonzero(s_e[lo:hi] == 1)
                d_t = int(len(ev_local))
                if d_t == 0:
                    continue
                s0 = max(1e-12, float(s0_rev[lo]))
                mean_x = s1_rev[lo] / s0
                ev_rows = lo + ev_local
                event_term[ev_rows] = s_X[ev_rows] - mean_x
                inc = d_t / s0
                d_haz[lo] += inc
                d_haz_x[lo] += inc * mean_x

            cum_haz = np.cumsum(d_haz)
            cum_haz_x = np.cumsum(d_haz_x, axis=0)
            scores_s = event_term - w[:, None] * (s_X * cum_haz[:, None] - cum_haz_x)
            all_scores.append(scores_s)
            all_clusters.extend(str(cluster_ids[i]) for i in s_idx)

        score_mat = np.vstack(all_scores) if all_scores else np.empty((0, p), dtype=np.float64)
        se_arr, n_clusters = _compute_cluster_sandwich_se(
            inv_info, score_mat, all_clusters, se_naive
        )
    else:
        se_arr = se_naive

    lr_chi2 = max(0.0, 2.0 * (ll_final - ll_null))
    lr_p = float(stats.chi2.sf(lr_chi2, df=max(1, p)))

    coefs: list[dict[str, Any]] = []
    for idx, nm in enumerate(feature_names):
        b = float(beta[idx])
        s = float(se_arr[idx])
        z = b / s if s > 0 else 0.0
        hr = math.exp(min(30.0, max(-30.0, b)))
        ci_lo = math.exp(min(30.0, max(-30.0, b - _Z_975 * s)))
        ci_hi = math.exp(min(30.0, max(-30.0, b + _Z_975 * s)))
        if n_clusters is not None:
            s_naive = float(se_naive[idx])
            z_naive = b / s_naive if s_naive > 0 else 0.0
            pv_naive = float(2.0 * stats.norm.sf(abs(z_naive)))
            pv = float(2.0 * stats.norm.sf(abs(z)))
            t_df_pv = float(2.0 * stats.t.sf(abs(z), df=max(1, n_clusters - 1)))
            coefs.append(
                {
                    "feature": nm,
                    "coef": round(b, 5),
                    "se": round(s, 5),
                    "naive_se": round(s_naive, 5),
                    "z_stat": round(z, 3),
                    "p_value": pv,
                    "naive_p_value": pv_naive,
                    "t_df_p_value": t_df_pv,
                    "n_clusters": int(n_clusters),
                    "hazard_ratio": round(hr, 4),
                    "hr_ci95_low": round(ci_lo, 4),
                    "hr_ci95_high": round(ci_hi, 4),
                }
            )
        else:
            pv = 2.0 * (1.0 - _norm_cdf(abs(z)))
            coefs.append(
                {
                    "feature": nm,
                    "coef": round(b, 5),
                    "se": round(s, 5),
                    "z_stat": round(z, 3),
                    "p_value": float(pv),
                    "hazard_ratio": round(hr, 4),
                    "hr_ci95_low": round(ci_lo, 4),
                    "hr_ci95_high": round(ci_hi, 4),
                }
            )

    out: dict[str, Any] = {
        "n_obs": int(n_obs_used),
        "n_events": int(n_events_used),
        "n_strata": len(stratum_groups),
        "converged": converged,
        "partial_ll": round(ll_final, 3),
        "partial_ll_null": round(ll_null, 3),
        "lr_chi2": round(lr_chi2, 3),
        "lr_p_value": lr_p,
        "coefficients": coefs,
    }
    if n_clusters is not None:
        out["n_clusters"] = int(n_clusters)
    return out
