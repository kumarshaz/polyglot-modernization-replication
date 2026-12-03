#!/usr/bin/env python3
"""
Step 02: Track-2 181-Repo Publication Figures (300 DPI) & Academic PDF Compiler
================================================================================
Generates four publication-grade, Okabe-Ito colorblind-safe PNG figures in
`paper/figures/` dynamically loaded from the canonical CSV/JSON ledgers in
`replication/results/`, and compiles `paper/manuscript.md` + `paper/references.bib`
into Classic Academic Working-Paper Typesetting (LaTeX/Elsevier STIX serif style)
via headless Chromium.

Usage:
  python3 replication/scripts/02_generate_figures_and_pdf.py --figures-only
  python3 replication/scripts/02_generate_figures_and_pdf.py --zenodo-doi 10.5281/zenodo.XXXXXXX
  python3 replication/scripts/02_generate_figures_and_pdf.py --zenodo-doi 10.5281/zenodo.XXXXXXX --ssrn-id 7890123
  python3 replication/scripts/02_generate_figures_and_pdf.py --out-pdf paper/Mirages_of_Language_and_Compiler_Shields_SSRN_Working_Paper.pdf
"""

from __future__ import annotations

import argparse
import base64
import csv
import glob
import html
import json
import os
import re
import subprocess
import sys
import tempfile
import unicodedata
from pathlib import Path
from typing import Any, Callable


def _ensure_env() -> None:
    try:
        import matplotlib  # noqa: F401
        import numpy  # noqa: F401
    except ImportError:
        repo_root = Path(__file__).resolve().parents[2]
        for venv_py in (
            repo_root / ".venv" / "bin" / "python",
            repo_root / "replication" / ".venv" / "bin" / "python",
        ):
            if venv_py.exists() and Path(sys.executable).resolve() != venv_py.resolve():
                os.execv(str(venv_py), [str(venv_py), *sys.argv])
        raise


_ensure_env()

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np

mpl.use("Agg")

SCRIPT_DIR = Path(__file__).resolve().parent
REPLICATION_DIR = SCRIPT_DIR.parent
REPO_ROOT = REPLICATION_DIR.parent
RESULTS_DIR = REPLICATION_DIR / "results"
TABLES_DIR = RESULTS_DIR / "data_tables"
PAPER_DIR = REPO_ROOT / "paper"
FIGURES_DIR = PAPER_DIR / "figures"
MD_SOURCE = PAPER_DIR / "manuscript.md"
BIB_SOURCE = PAPER_DIR / "references.bib"
DEFAULT_PDF = PAPER_DIR / "Mirages_of_Language_and_Compiler_Shields_SSRN_Working_Paper.pdf"

OKABE_ITO = {
    "orange": "#E69F00",
    "sky": "#56B4E9",
    "bluish_green": "#009E73",
    "yellow": "#F0E442",
    "blue": "#0072B2",
    "vermilion": "#D55E00",
    "purple": "#CC79A7",
    "slate": "#4B5563",
    "black": "#111827",
}

FIGURE_FILENAMES = (
    "fig1_polyglot_parity_and_monorepo_scale.png",
    "fig2_bugfix_mechanisms_and_blame_calibration.png",
    "fig3_compiler_shield_selection_mirage.png",
    "fig4_agenticflict_and_review_rework.png",
)


def setup_pub_rc() -> None:
    plt.rcParams.update(
        {
            "figure.facecolor": "#FFFFFF",
            "axes.facecolor": "#FFFFFF",
            "axes.edgecolor": "#333333",
            "axes.linewidth": 0.85,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.grid": True,
            "grid.color": "#E5E7EB",
            "grid.linestyle": "--",
            "grid.linewidth": 0.6,
            "font.family": "sans-serif",
            "font.sans-serif": ["DejaVu Sans", "Liberation Sans", "Arial"],
            "font.size": 9.1,
            "axes.titlesize": 10.0,
            "axes.titleweight": "bold",
            "axes.labelsize": 9.0,
            "xtick.labelsize": 8.2,
            "ytick.labelsize": 8.2,
            "legend.fontsize": 7.9,
            "figure.dpi": 300,
        }
    )


def style_axes_clean(ax: plt.Axes, grid_axis: str = "x") -> None:
    ax.set_axisbelow(True)
    ax.grid(False)
    ax.grid(True, axis=grid_axis, color="#E5E7EB", linewidth=0.65, linestyle="--", alpha=0.9)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color("#333333")
    ax.spines["bottom"].set_color("#333333")


def _read_csv(results_dir: Path, name: str) -> list[dict[str, str]]:
    with (results_dir / "data_tables" / name).open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _load_json(results_dir: Path, name: str) -> dict[str, Any]:
    return json.loads((results_dir / name).read_text(encoding="utf-8"))


def _fmt_p(pv: float) -> str:
    if pv < 1e-3:
        return f"p={pv:.1e}"
    return f"p={pv:.3f}"


# ==============================================================================
# FIGURE 1: Within-Repo Polyglot Parity & Java Monorepo-Scale Decomposition (RQ1)
# ==============================================================================
def build_figure_1(out_path: Path, results_dir: Path) -> None:
    mh_rows = {r["hypothesis_id"]: r for r in _read_csv(results_dir, "polyglot_mh_and_power_summary.csv")}
    fe_rows = {
        (r["model_name"], r["feature"]): r
        for r in _read_csv(results_dir, "polyglot_fixed_effects_regression_log.csv")
    }
    cox_rows = {
        (r["model_name"], r["feature"]): r
        for r in _read_csv(results_dir, "polyglot_cox_ph_regression_log.csv")
    }
    comp_cox = {
        (r["model_name"], r["feature"]): r
        for r in _read_csv(results_dir, "polyglot_shield_component_cox_log.csv")
    }

    langs_spec = [
        ("Java", "RQ1_Java_All_Paired_30d_min1"),
        ("C#", "RQ1_C#_All_Paired_30d_min1"),
        ("Go", "RQ1_Go_All_Paired_30d_min1"),
        ("Rust", "RQ1_Rust_All_Paired_30d_min1"),
    ]
    bar_labels = [f"{lang}\n({int(mh_rows[hid]['matched_strata'])} repos)" for lang, hid in langs_spec]
    hu_vals = [float(mh_rows[hid]["arm1_pct"]) for _, hid in langs_spec]
    ag_vals = [float(mh_rows[hid]["arm2_pct"]) for _, hid in langs_spec]

    fig = plt.figure(figsize=(13.6, 5.8))
    gs_outer = fig.add_gridspec(1, 2, width_ratios=[1.05, 1.30], wspace=0.36)
    gs_left = gs_outer[0].subgridspec(2, 1, height_ratios=[1.22, 1.05], hspace=0.46)
    ax_a1 = fig.add_subplot(gs_left[0])
    ax_a2 = fig.add_subplot(gs_left[1])
    ax_b = fig.add_subplot(gs_outer[1])

    # Panel A (Top): Raw Unadjusted Paired 30d SZZ
    x = np.arange(len(langs_spec))
    w = 0.36
    b_hu = ax_a1.bar(
        x - w / 2, hu_vals, w, label="Human Engineer", color=OKABE_ITO["blue"], edgecolor="#111827", linewidth=0.55
    )
    b_ag = ax_a1.bar(
        x + w / 2, ag_vals, w, label="Coding Agent", color=OKABE_ITO["vermilion"], edgecolor="#111827", linewidth=0.55
    )
    for rect, val in zip(b_hu, hu_vals):
        ax_a1.text(
            rect.get_x() + rect.get_width() / 2 - 0.01,
            val + 1.4,
            f"{val:.1f}%",
            ha="center",
            va="bottom",
            fontsize=7.5,
            color="#1F2937",
        )
    for rect, val in zip(b_ag, ag_vals):
        ax_a1.text(
            rect.get_x() + rect.get_width() / 2 + 0.01,
            val + 1.4,
            f"{val:.1f}%",
            ha="center",
            va="bottom",
            fontsize=7.5,
            fontweight="bold",
            color="#111827",
        )
    ax_a1.set_xticks(x)
    ax_a1.set_xticklabels(bar_labels, fontsize=7.9)
    ax_a1.set_ylim(0, 108)
    ax_a1.set_ylabel("Raw 30d SZZ (%)")
    ax_a1.set_title("A1. Raw Paired 30d SZZ (Unadjusted)", loc="left", pad=6)
    ax_a1.legend(loc="upper center", ncol=2, frameon=True, framealpha=0.96, fontsize=7.5)
    style_axes_clean(ax_a1, grid_axis="y")

    # Panel A (Bottom): Within-Repo FE Logit OR Forest Strip
    fe_specs = [
        ("Java", fe_rows[("FE_Logit_Java", "is_coding_agent")], OKABE_ITO["vermilion"], "s"),
        ("C#", fe_rows[("FE_Logit_CSharp", "is_coding_agent")], OKABE_ITO["bluish_green"], "s"),
        ("Go", fe_rows[("FE_Logit_Go", "is_coding_agent")], OKABE_ITO["blue"], "s"),
        ("Rust", fe_rows[("FE_Logit_Rust", "is_coding_agent")], OKABE_ITO["purple"], "s"),
        ("Pooled Target-4", fe_rows[("FE_Logit_Pooled_Polyglot_Regime", "is_coding_agent")], OKABE_ITO["black"], "D"),
    ]
    ys_a2 = np.arange(len(fe_specs))[::-1]
    ax_a2.axvline(1.0, color="#111827", linestyle="--", linewidth=1.0, zorder=1)
    ax_a2.axhline(0.5, color="#D1D5DB", linestyle=":", linewidth=0.9, zorder=1)
    lbls_a2: list[str] = []
    for y, (name, row, col, mkr) in zip(ys_a2, fe_specs):
        or_v = float(row["odds_ratio"])
        lo = float(row["or_ci95_low"])
        hi = float(row["or_ci95_high"])
        pv = float(row["p_value"])
        cl = int(float(row["n_clusters"]))
        lbls_a2.append(f"{name} (G={cl})")
        ax_a2.errorbar(
            or_v,
            y,
            xerr=[[or_v - lo], [hi - or_v]],
            fmt=mkr,
            color=col,
            ecolor=col,
            elinewidth=1.4,
            capsize=3,
            markersize=5.6,
            zorder=3,
        )
        ax_a2.text(
            max(hi + 0.08, 2.32),
            y,
            f"OR={or_v:.3f} ({_fmt_p(pv)})",
            va="center",
            ha="left",
            fontsize=7.3,
            fontweight="bold" if name == "Pooled Target-4" else "normal",
            color="#111827",
        )
    ax_a2.set_yticks(ys_a2)
    ax_a2.set_yticklabels(lbls_a2, fontsize=7.8)
    ax_a2.set_xscale("log")
    ax_a2.set_xlim(0.40, 5.40)
    ax_a2.set_xticks([0.5, 0.75, 1.0, 1.5, 2.0])
    ax_a2.xaxis.set_major_formatter(mpl.ticker.ScalarFormatter())
    ax_a2.xaxis.set_minor_formatter(mpl.ticker.NullFormatter())
    ax_a2.tick_params(axis="x", which="minor", bottom=False)
    ax_a2.set_xlabel("Within-Repo FE Logit OR (95% CI, Clustered)")
    ax_a2.set_title("A2. Within-Repo FE Logit Parity (Pooled G=105)", loc="left", pad=6)
    style_axes_clean(ax_a2, grid_axis="x")

    # Panel B: Java Architectural Decomposition & BareGit Provenance Shift (Stratified Cox PH)
    java_all = cox_rows[("CoxPH_Java", "is_coding_agent")]
    java_ex = comp_cox[("CoxPH_Java_ExclHmis_HumanProv_Combined", "is_coding_agent")]
    java_ent = comp_cox[("CoxPH_Java_ExclHmis_Enterprise_DI_Or_LargeMonorepo", "is_coding_agent")]
    java_top3 = comp_cox[("CoxPH_Java_ExclHmis_Top3_LeaveOut", "is_coding_agent")]
    java_cmp = comp_cox[("CoxPH_Java_ExclHmis_Compact_Library_NoDI", "is_coding_agent")]
    java_bg = comp_cox[("CoxPH_Java_ExclHmis_HumanOnly_BareGitShift", "is_baregit_human")]

    b_specs = [
        (
            f"All Paired Java\n(n={int(float(java_all['n_obs'])):,}, cl={int(float(java_all['n_clusters']))})",
            java_all,
            OKABE_ITO["vermilion"],
            "s",
        ),
        (
            f"Excl. hmislk/hmis\n(n={int(float(java_ex['n_obs'])):,}, cl={int(float(java_ex['n_clusters']))})",
            java_ex,
            OKABE_ITO["orange"],
            "s",
        ),
        (
            f"Enterprise DI / Large Monorepo\n(n={int(float(java_ent['n_obs'])):,}, cl={int(float(java_ent['n_clusters']))})",
            java_ent,
            OKABE_ITO["purple"],
            "D",
        ),
        (
            f"Excl. hmislk + Top-3 Monorepos\n(n={int(float(java_top3['n_obs'])):,}, cl={int(float(java_top3['n_clusters']))})",
            java_top3,
            OKABE_ITO["bluish_green"],
            "o",
        ),
        (
            f"Compact Library (No DI)\n(n={int(float(java_cmp['n_obs'])):,}, cl={int(float(java_cmp['n_clusters']))})",
            java_cmp,
            OKABE_ITO["sky"],
            "^",
        ),
        (
            f"HumanOnly BareGit Shift\n(n={int(float(java_bg['n_obs'])):,}, cl={int(float(java_bg['n_clusters']))})",
            java_bg,
            OKABE_ITO["black"],
            "D",
        ),
    ]
    ys_b = np.arange(len(b_specs))[::-1]
    ax_b.axvline(1.0, color="#111827", linestyle="--", linewidth=1.0, zorder=1)
    ax_b.axhline(0.5, color="#D1D5DB", linestyle=":", linewidth=0.9, zorder=1)
    for y, (lbl, row, col, mkr) in zip(ys_b, b_specs):
        hr = float(row["hazard_ratio"])
        lo = float(row["hr_ci95_low"])
        hi = float(row["hr_ci95_high"])
        pv = float(row["p_value"])
        ax_b.errorbar(
            hr,
            y,
            xerr=[[hr - lo], [hi - hr]],
            fmt=mkr,
            color=col,
            ecolor=col,
            elinewidth=1.5,
            capsize=3.2,
            markersize=6.2,
            zorder=3,
        )
        ax_b.text(
            max(hi + 0.05, 1.92),
            y,
            f"HR={hr:.3f} [{lo:.2f}, {hi:.2f}] ({_fmt_p(pv)})",
            va="center",
            ha="left",
            fontsize=7.3,
            fontweight="bold" if "Top-3" in lbl or "BareGit" in lbl else "normal",
            color="#111827",
        )
    ax_b.set_yticks(ys_b)
    ax_b.set_yticklabels([s[0] for s in b_specs], fontsize=7.8)
    ax_b.set_xlim(0.68, 2.98)
    ax_b.set_xlabel("Repo-Stratified Cox PH Hazard Ratio (95% CI, Clustered)")
    ax_b.set_title("B. Java Architectural Decomposition & Provenance Shift", loc="left", pad=6)
    style_axes_clean(ax_b, grid_axis="x")

    fig.suptitle(
        "Polyglot Parity Across 181 Repositories and Java Monorepo-Scale Concentration (RQ1)",
        fontsize=11.0,
        fontweight="bold",
        y=0.99,
    )
    fig.savefig(out_path, dpi=300, bbox_inches="tight", pad_inches=0.16)
    plt.close(fig)


# ==============================================================================
# FIGURE 2: Clean RQ2 Bugfix Mechanisms & m03b Line-Level git blame Calibration
# ==============================================================================
def build_figure_2(out_path: Path, results_dir: Path) -> None:
    sens = _load_json(results_dir, "polyglot_sensitivity_and_tooling_summary.json")
    mech = _load_json(results_dir, "polyglot_bugfix_mechanisms_summary.json")
    bl = _load_json(results_dir, "polyglot_line_blame_calibration_summary.json")

    rq2_ex = sens["rq2_mechanism_invariance"]["mechanisms"]
    clean_by_lo = {
        (d["repo_language"], d["author_origin"]): d
        for d in mech["slices"]["clean_src_gt0_nobot"]["by_language_author_origin"]
    }

    cohorts = [
        (
            f"Managed_OO Excl. hmislk\n(n={int(sens['rq2_mechanism_invariance']['n_managed_oo_excl_hmis']):,})",
            {k: rq2_ex[k]["managed_oo_excl_hmis"]["pct"] for k in rq2_ex},
        ),
        (
            f"Compiled_Systems Clean\n(n={int(sens['rq2_mechanism_invariance']['n_compiled_systems']):,})",
            {k: rq2_ex[k]["compiled_systems"]["pct"] for k in rq2_ex},
        ),
        (
            f"Java Agent Excl. hmis\n(n={int(sens['rq2_mechanism_invariance']['n_java_excl_hmis_agent']):,})",
            {k: rq2_ex[k]["java_excl_hmis_agent"]["pct"] for k in rq2_ex},
        ),
        (
            f"Java Human Excl. hmis\n(n={int(sens['rq2_mechanism_invariance']['n_java_excl_hmis_human']):,})",
            {k: rq2_ex[k]["java_excl_hmis_human"]["pct"] for k in rq2_ex},
        ),
        (
            f"C# Coding_Agent\n(n={int(clean_by_lo[('C#', 'Coding_Agent')]['n_prs']):,})",
            clean_by_lo[("C#", "Coding_Agent")]["mechanism_pcts"],
        ),
        (
            f"Go Coding_Agent\n(n={int(clean_by_lo[('Go', 'Coding_Agent')]['n_prs']):,})",
            clean_by_lo[("Go", "Coding_Agent")]["mechanism_pcts"],
        ),
        (
            f"Rust Coding_Agent\n(n={int(clean_by_lo[('Rust', 'Coding_Agent')]['n_prs']):,})",
            clean_by_lo[("Rust", "Coding_Agent")]["mechanism_pcts"],
        ),
    ]

    mechs = [
        ("Framework_DI_ORM_Config", "Framework / DI / ORM", OKABE_ITO["vermilion"]),
        ("Concurrency_Async_Lifetime", "Concurrency / Lifetime", OKABE_ITO["blue"]),
        ("Nullability_Option_Boundary", "Nullability / Option / nil", OKABE_ITO["orange"]),
        ("Boundary_Import_Type_Contract", "Boundary / Import / Contract", OKABE_ITO["purple"]),
        ("Pure_Domain_Logic", "Pure Domain Logic", OKABE_ITO["bluish_green"]),
    ]

    fig, (ax_a, ax_b) = plt.subplots(1, 2, figsize=(13.6, 5.2), gridspec_kw={"width_ratios": [1.18, 1.0]})
    fig.subplots_adjust(wspace=0.34)

    y_pos = np.arange(len(cohorts))[::-1]
    lefts = np.zeros(len(cohorts))
    for key, label, color in mechs:
        vals = np.array([float(c[1][key]) for c in cohorts], dtype=float)
        ax_a.barh(y_pos, vals, left=lefts, height=0.62, color=color, edgecolor="#FFFFFF", linewidth=0.8, label=label)
        for yp, lft, v in zip(y_pos, lefts, vals):
            if v >= 9.8:
                txt_col = "#111827" if key == "Nullability_Option_Boundary" else "#FFFFFF"
                ax_a.text(
                    lft + v / 2.0,
                    yp,
                    f"{v:.2f}%",
                    va="center",
                    ha="center",
                    fontsize=6.9,
                    color=txt_col,
                    fontweight="bold",
                )
        lefts += vals

    ax_a.axhline(4.5, color="#9CA3AF", linestyle=":", linewidth=0.9)
    ax_a.axhline(2.5, color="#9CA3AF", linestyle=":", linewidth=0.9)
    ax_a.set_yticks(y_pos)
    ax_a.set_yticklabels([c[0] for c in cohorts], fontsize=7.8)
    ax_a.set_xlim(0, 100)
    ax_a.set_xlabel("Share of Clean 30-Day Target-Language Bugfix Diffs (%)")
    ax_a.set_title("A. Bugfix Mechanisms (Symmetric Java DI/ORM vs. Rust Concurrency)", loc="left", pad=8)
    ax_a.legend(loc="upper center", bbox_to_anchor=(0.48, -0.15), ncol=3, frameon=False, fontsize=7.5)
    style_axes_clean(ax_a, grid_axis="x")

    # Panel B: m03b N=240 (110 repos) Bounded Line-Level git blame Calibration
    oj = sens["other_java_line_blame_sensitivity"]["other_java_coding_agent"]
    ov = bl["overall"]
    bl_slices = [
        (
            f"Java\n(n={bl['by_language']['Java']['n_audited']})",
            float(bl["by_language"]["Java"]["strict_hit_pct"]),
            float(bl["by_language"]["Java"]["proximity_5_hit_pct"]),
            float(bl["by_language"]["Java"]["file_only_fp_pct"]),
        ),
        (
            f"C#\n(n={bl['by_language']['C#']['n_audited']})",
            float(bl["by_language"]["C#"]["strict_hit_pct"]),
            float(bl["by_language"]["C#"]["proximity_5_hit_pct"]),
            float(bl["by_language"]["C#"]["file_only_fp_pct"]),
        ),
        (
            f"Go\n(n={bl['by_language']['Go']['n_audited']})",
            float(bl["by_language"]["Go"]["strict_hit_pct"]),
            float(bl["by_language"]["Go"]["proximity_5_hit_pct"]),
            float(bl["by_language"]["Go"]["file_only_fp_pct"]),
        ),
        (
            f"Rust\n(n={bl['by_language']['Rust']['n_audited']})",
            float(bl["by_language"]["Rust"]["strict_hit_pct"]),
            float(bl["by_language"]["Rust"]["proximity_5_hit_pct"]),
            float(bl["by_language"]["Rust"]["file_only_fp_pct"]),
        ),
        (
            f"Overall\n(N={ov['n_audited']}, {ov['n_repos']}r)",
            float(ov["strict_hit_pct"]),
            float(ov["proximity_5_hit_pct"]),
            float(ov["file_only_fp_pct"]),
        ),
        (
            f"Other Java Ag\n(m06, n={oj['n_audited']})",
            float(oj["strict_hit_pct"]),
            float(oj["proximity_5_hit_pct"]),
            float(oj["file_only_fp_pct"]),
        ),
    ]
    xb = np.arange(len(bl_slices))
    strict_vals = [s[1] for s in bl_slices]
    prox_vals = [s[2] for s in bl_slices]
    band_vals = [p - st for p, st in zip(prox_vals, strict_vals)]
    fp_vals = [s[3] for s in bl_slices]

    ax_b.bar(xb, strict_vals, 0.54, label="Strict Line Hit", color=OKABE_ITO["blue"], edgecolor="#111827", linewidth=0.55)
    ax_b.bar(
        xb,
        band_vals,
        0.54,
        bottom=strict_vals,
        label="±5-Line Proximity Band",
        color=OKABE_ITO["sky"],
        edgecolor="#111827",
        linewidth=0.55,
    )
    ax_b.bar(
        xb,
        fp_vals,
        0.54,
        bottom=prox_vals,
        label="File-Only Co-Churn FP",
        color="#F3F4F6",
        edgecolor="#9CA3AF",
        linewidth=0.55,
        hatch="//",
    )
    ax_b.axvline(3.5, color="#9CA3AF", linestyle=":", linewidth=0.9)
    for idx, (st, pv, fp) in enumerate(zip(strict_vals, prox_vals, fp_vals)):
        ax_b.text(idx, st / 2.0, f"{st:.2f}%", ha="center", va="center", fontsize=6.6, color="#FFFFFF", fontweight="bold")
        ax_b.text(
            idx,
            pv + 1.8,
            f"±5L: {pv:.2f}%",
            ha="center",
            va="bottom",
            fontsize=6.5,
            fontweight="bold" if idx == 4 else "normal",
            color="#111827",
            bbox=dict(facecolor="#FFFFFF", edgecolor="#D1D5DB", alpha=0.94, pad=1.0, linewidth=0.4),
        )
        ax_b.text(
            idx,
            82.5,
            f"FP: {fp:.2f}%",
            ha="center",
            va="center",
            fontsize=6.5,
            fontweight="bold" if idx == 4 else "normal",
            color="#991B1B",
            bbox=dict(facecolor="#FEF2F2", edgecolor="#FCA5A5", alpha=0.94, pad=1.0, linewidth=0.45),
        )

    ax_b.set_xticks(xb)
    ax_b.set_xticklabels([s[0] for s in bl_slices], rotation=20, ha="right", fontsize=7.6)
    ax_b.set_ylim(0, 114)
    ax_b.set_ylabel("Attribution Share (%)")
    ax_b.set_title(
        f"B. Bounded git blame Calibration (N={ov['n_audited']}, {ov['n_repos']} Repos)", loc="left", pad=8
    )
    ax_b.legend(loc="upper center", bbox_to_anchor=(0.50, -0.18), ncol=2, frameon=False, fontsize=7.5)
    style_axes_clean(ax_b, grid_axis="y")

    fig.suptitle(
        "Bugfix Failure-Mode Physics (RQ2) and Bounded Line-Level git blame Calibration",
        fontsize=11.0,
        fontweight="bold",
        y=1.01,
    )
    fig.savefig(out_path, dpi=300, bbox_inches="tight", pad_inches=0.18)
    plt.close(fig)


# ==============================================================================
# FIGURE 3: Compiler-Shield Selection Mirage & Maturity-Controlled Cox (RQ3)
# ==============================================================================
def build_figure_3(out_path: Path, results_dir: Path) -> None:
    mh_rows = {r["hypothesis_id"]: r for r in _read_csv(results_dir, "polyglot_mh_and_power_summary.csv")}
    cox_comp = {
        (r["model_name"], r["feature"]): r
        for r in _read_csv(results_dir, "polyglot_shield_component_cox_log.csv")
    }
    sens = _load_json(results_dir, "polyglot_sensitivity_and_tooling_summary.json")
    did_sw = sens["shield_adoption_did"]["results_by_shield"]["StrictWarnings"]

    fig, (ax_a, ax_b) = plt.subplots(1, 2, figsize=(13.8, 5.2), gridspec_kw={"width_ratios": [1.0, 1.32]})
    fig.subplots_adjust(wspace=0.56)

    # Panel A: Raw Cross-Sectional Illusion
    illusions = [
        ("Java Agent\n(All PRs)", mh_rows["RQ3_Java_High_vs_Low_Shield_Agent"]),
        ("Managed_OO\nAgent (All)", mh_rows["RQ3_Managed_OO_High_vs_Low_Shield_Agent"]),
        ("Java Agent\n(Cold Files)", mh_rows["RQ3_Java_High_vs_Low_Shield_Cold_Agent"]),
        ("C# Agent\n(All PRs)", mh_rows["RQ3_C#_High_vs_Low_Shield_Agent"]),
    ]
    xa = np.arange(len(illusions))
    w = 0.35
    low_vals = [float(r["arm1_pct"]) for _, r in illusions]
    high_vals = [float(r["arm2_pct"]) for _, r in illusions]
    diffs = [float(r["diff_pp"]) for _, r in illusions]

    b_lo = ax_a.bar(xa - w / 2, low_vals, w, label="Low-Shield Repos", color=OKABE_ITO["vermilion"], edgecolor="#111827", linewidth=0.55)
    b_hi = ax_a.bar(xa + w / 2, high_vals, w, label="High-Shield Repos", color=OKABE_ITO["blue"], edgecolor="#111827", linewidth=0.55)
    for rect, v in zip(b_lo, low_vals):
        ax_a.text(
            rect.get_x() + rect.get_width() * 0.42,
            v + 1.3,
            f"{v:.2f}%",
            ha="center",
            va="bottom",
            fontsize=6.9,
        )
    for idx, (rect, v, df) in enumerate(zip(b_hi, high_vals, diffs)):
        tag = f"{v:.2f}%\n({df:+.2f} pp)" if idx < 3 else f"{v:.2f}%\n({df:+.2f}, ns)"
        ax_a.text(
            rect.get_x() + 0.02,
            v + 1.3,
            tag,
            ha="left",
            va="bottom",
            fontsize=6.7,
            fontweight="bold" if idx < 2 else "normal",
            color="#111827",
        )
    ax_a.set_xticks(xa)
    ax_a.set_xticklabels([x[0] for x in illusions], fontsize=7.9)
    ax_a.set_xlim(-0.52, 3.68)
    ax_a.set_ylim(0, 108)
    ax_a.set_ylabel("Unadjusted 30-Day Agent SZZ Rate (%)")
    ax_a.set_title("A. The Raw Cross-Sectional Illusion", loc="left", pad=8)
    ax_a.legend(loc="upper right", ncol=2, frameon=True, framealpha=0.96, fontsize=7.5)
    style_axes_clean(ax_a, grid_axis="y")

    # Panel B: Maturity-Controlled Reality (CoxPH_Java_ExclHmis_Enterprise_DI_Expanded)
    mname = "CoxPH_Java_ExclHmis_Enterprise_DI_Expanded"
    model_meta = cox_comp[(mname, "has_strict_warnings_i")]
    n_obs = int(float(model_meta["n_obs"]))
    n_cl = int(float(model_meta["n_clusters"]))

    cov_specs = [
        ("-Werror / Strict Warnings", "has_strict_warnings_i", OKABE_ITO["blue"], "s", False),
        ("ArchUnit Fitness Rules", "has_arch_fitness_i", OKABE_ITO["blue"], "s", False),
        ("NullAway / Nullable Gate", "has_nullable_enable_i", OKABE_ITO["blue"], "s", False),
        ("Static Analyzer Flag", "has_static_analyzer_i", OKABE_ITO["blue"], "s", False),
        ("Repo Age\n(log_repo_age_days)", "log_repo_age_days", OKABE_ITO["bluish_green"], "D", True),
        ("Author Breadth\n(log_pre_pr_90d_authors)", "log_pre_pr_90d_authors", OKABE_ITO["bluish_green"], "D", True),
        ("30d Hotspot History\n(log_hotspot_30d)", "log_hotspot_30d", OKABE_ITO["vermilion"], "^", True),
    ]
    ys_b = np.arange(len(cov_specs))[::-1]
    ax_b.axvline(1.0, color="#111827", linestyle="--", linewidth=1.0, zorder=1)
    ax_b.axhline(2.5, color="#9CA3AF", linestyle=":", linewidth=0.95, zorder=1)

    for y, (lbl, feat, col, mkr, is_driver) in zip(ys_b, cov_specs):
        row = cox_comp[(mname, feat)]
        hr = float(row["hazard_ratio"])
        lo = float(row["hr_ci95_low"])
        hi = float(row["hr_ci95_high"])
        pv = float(row["p_value"])
        ax_b.errorbar(
            hr,
            y,
            xerr=[[hr - lo], [hi - hr]],
            fmt=mkr,
            color=col,
            ecolor=col,
            elinewidth=1.5,
            capsize=3.2,
            markersize=6.2,
            zorder=3,
        )
        ax_b.text(
            max(hi + 0.12, 2.95),
            y,
            f"HR={hr:.3f} [{lo:.2f}, {hi:.2f}] ({_fmt_p(pv)})",
            va="center",
            ha="left",
            fontsize=7.2,
            fontweight="bold" if is_driver else "normal",
            color="#111827",
        )

    ax_b.set_yticks(ys_b)
    ax_b.set_yticklabels([s[0] for s in cov_specs], fontsize=7.8)
    ax_b.set_ylim(-1.35, len(cov_specs) - 0.35)
    ax_b.set_xscale("log")
    ax_b.set_xlim(0.38, 8.20)
    ax_b.set_xticks([0.5, 0.75, 1.0, 1.5, 2.0, 3.0])
    ax_b.xaxis.set_major_formatter(mpl.ticker.ScalarFormatter())
    ax_b.xaxis.set_minor_formatter(mpl.ticker.NullFormatter())
    ax_b.tick_params(axis="x", which="minor", bottom=False)
    ax_b.set_xlabel("Multivariable Cox Hazard Ratio (95% CI, Clustered)")
    ax_b.set_title(f"B. Maturity-Controlled Java Cox (n={n_obs:,}, cl={n_cl})", loc="left", pad=8)
    style_axes_clean(ax_b, grid_axis="x")

    # Inset annotation for 6-switcher longitudinal DiD (placed below lowest row cleanly)
    w_cox = did_sw["within_switcher_strat_cox"]
    tw_cox = did_sw["twoway_did"]["strat_cox"]
    did_txt = (
        f"Supplementary {int(did_sw['n_switcher_repos'])}-Switcher DiD: "
        f"within_switcher HR={float(w_cox['hazard_ratio']):.3f} ({_fmt_p(float(w_cox['p_value']))}); "
        f"twoway_did HR={float(tw_cox['hazard_ratio']):.3f} ({_fmt_p(float(tw_cox['p_value']))})"
    )
    ax_b.text(
        0.02,
        0.03,
        did_txt,
        transform=ax_b.transAxes,
        ha="left",
        va="bottom",
        fontsize=6.9,
        color="#111827",
        bbox=dict(boxstyle="round,pad=0.32", facecolor="#F9FAFB", edgecolor="#9CA3AF", linewidth=0.7),
    )

    fig.suptitle(
        "The Compiler-Shield Selection Mirage: Cross-Sectional Illusion vs. Maturity-Controlled Null (RQ3)",
        fontsize=11.0,
        fontweight="bold",
        y=1.01,
    )
    fig.savefig(out_path, dpi=300, bbox_inches="tight", pad_inches=0.16)
    plt.close(fig)


# ==============================================================================
# FIGURE 4: Global AgenticFlict Conflict Tax & Actionable RQ4 Levers
# ==============================================================================
def build_figure_4(out_path: Path, results_dir: Path) -> None:
    tq = _load_json(results_dir, "polyglot_test_adaptedness_and_forcepush_summary.json")
    ag = tq["part_b_forcepush_and_agenticflict"]["global_agenticflict_all_repo"]
    by_lang = {d["language"]: d for d in ag["by_language"]}
    by_reg = {d["language_regime"]: d for d in ag["by_regime"]}
    reg_mod = ag["repo_clustered_logistic_regressions"]["primary_regime_model"]
    reg_coef = {c["feature"]: c for c in reg_mod["coefficients"]}["is_compiled_systems"]

    fig, (ax_a, ax_b) = plt.subplots(1, 2, figsize=(13.4, 5.0), gridspec_kw={"width_ratios": [1.0, 1.25]})
    fig.subplots_adjust(wspace=0.45)

    # Panel A: Global AgenticFlict Merge-Conflict Rates
    lang_order = [
        ("Rust", OKABE_ITO["vermilion"]),
        ("Go", OKABE_ITO["orange"]),
        ("C#", OKABE_ITO["sky"]),
        ("Java", OKABE_ITO["blue"]),
    ]
    xa = np.arange(len(lang_order))
    rates = [float(by_lang[lg]["conflict_rate_pct"]) for lg, _ in lang_order]
    lo_errs = [float(by_lang[lg]["conflict_rate_pct"]) - float(by_lang[lg]["conflict_ci95_low"]) for lg, _ in lang_order]
    hi_errs = [float(by_lang[lg]["conflict_ci95_high"]) - float(by_lang[lg]["conflict_rate_pct"]) for lg, _ in lang_order]

    bars = ax_a.bar(
        xa,
        rates,
        0.54,
        color=[c for _, c in lang_order],
        edgecolor="#111827",
        linewidth=0.55,
        yerr=[lo_errs, hi_errs],
        capsize=3.5,
        error_kw=dict(ecolor="#111827", elinewidth=1.1),
    )
    for rect, (lg, _), r in zip(bars, lang_order, rates):
        row = by_lang[lg]
        ax_a.text(
            rect.get_x() + rect.get_width() / 2,
            r + (float(row["conflict_ci95_high"]) - r) + 1.4,
            f"{r:.2f}%\n({int(row['conflict_prs_k']):,}/{int(row['evaluated_prs_n']):,})",
            ha="center",
            va="bottom",
            fontsize=7.3,
            fontweight="bold" if lg in ("Rust", "Go") else "normal",
        )
    ax_a.axvline(1.5, color="#9CA3AF", linestyle=":", linewidth=0.95)
    ax_a.set_xticks(xa)
    ax_a.set_xticklabels([lg for lg, _ in lang_order], fontsize=8.4)
    ax_a.set_ylim(0, 56)
    ax_a.set_ylabel("PR Merge-Conflict Rate (%)")
    ax_a.set_title(
        f"A. Global AgenticFlict ({int(reg_mod['n_clusters']):,} Repos, {int(reg_mod['n_obs']):,} PRs)",
        loc="left",
        pad=8,
    )
    style_axes_clean(ax_a, grid_axis="y")

    comp_r = float(by_reg["Compiled_Systems"]["conflict_rate_pct"])
    man_r = float(by_reg["Managed_OO"]["conflict_rate_pct"])
    reg_or = float(reg_coef["odds_ratio"])
    reg_p = float(reg_coef["p_value"])
    ax_a.text(
        0.97,
        0.95,
        f"Compiled ({comp_r:.2f}%) vs. Managed ({man_r:.2f}%)\n"
        f"Clustered OR = {reg_or:.3f} (p = {reg_p:.2e})",
        transform=ax_a.transAxes,
        ha="right",
        va="top",
        fontsize=7.3,
        fontweight="bold",
        color="#111827",
        bbox=dict(boxstyle="round,pad=0.35", facecolor="#FFF7ED", edgecolor=OKABE_ITO["vermilion"], linewidth=0.8),
    )

    # Panel B: RQ4 Actionable Verification Levers (FE Logit ORs)
    pa_models = tq["part_a_test_quality_szz"]["fe_logistic_models"]
    pb_models = tq["part_b_forcepush_and_agenticflict"]["fe_logistic_models"]

    def _get_coef(mod: dict[str, Any], feat: str) -> tuple[dict[str, Any], int, int]:
        row = {c["feature"]: c for c in mod["coefficients"]}[feat]
        return row, int(mod["n_obs"]), int(mod["n_repo_fixed_effects"])

    r_adap, n_adap, g_adap = _get_coef(pa_models["All_Clean"], "adapted")
    r_as6, n_as6, g_as6 = _get_coef(pa_models["All_Clean"], "assert_ge6")
    r_as6_c, n_as6_c, g_as6_c = _get_coef(pa_models["Cold_Clean"], "assert_ge6")
    r_anyfp, n_anyfp, g_anyfp = _get_coef(pb_models["Excl_hmislk_hmis_AnyForcePush_Sensitivity"], "any_force_pushed")
    r_prfp_all, n_prfp_all, g_prfp_all = _get_coef(pb_models["All_Clean"], "post_review_force_pushed")
    r_prfp_cold, n_prfp_cold, g_prfp_cold = _get_coef(pb_models["Cold_Files_Only"], "post_review_force_pushed")
    r_prfp_comp, n_prfp_comp, g_prfp_comp = _get_coef(pb_models["Compiled_Systems"], "post_review_force_pushed")

    b_specs = [
        (f"AgenticPRs: adapted=true\n(n={n_adap:,}, G={g_adap})", r_adap, OKABE_ITO["slate"], "o", "[null]"),
        (f"AgenticPRs: assert_ge6\n(n={n_as6:,}, G={g_as6})", r_as6, OKABE_ITO["blue"], "s", ""),
        (f"AgenticPRs Cold: assert_ge6\n(n={n_as6_c:,}, G={g_as6_c})", r_as6_c, OKABE_ITO["sky"], "s", ""),
        (f"AIDev: any_force_pushed\n(n={n_anyfp:,}, G={g_anyfp})", r_anyfp, OKABE_ITO["slate"], "o", "[null]"),
        (f"AIDev All: post_review_fp\n(n={n_prfp_all:,}, G={g_prfp_all})", r_prfp_all, OKABE_ITO["bluish_green"], "D", ""),
        (f"AIDev Cold: post_review_fp\n(n={n_prfp_cold:,}, G={g_prfp_cold})", r_prfp_cold, OKABE_ITO["bluish_green"], "D", ""),
        (f"AIDev Compiled: post_review_fp\n(n={n_prfp_comp:,}, G={g_prfp_comp})", r_prfp_comp, OKABE_ITO["purple"], "D", ""),
    ]

    ys_b = np.arange(len(b_specs))[::-1]
    ax_b.axvline(1.0, color="#111827", linestyle="--", linewidth=1.0, zorder=1)
    ax_b.axhline(3.5, color="#9CA3AF", linestyle=":", linewidth=0.95, zorder=1)
    for y, (lbl, row, col, mkr, note) in zip(ys_b, b_specs):
        or_v = float(row["odds_ratio"])
        lo = float(row["or_ci95_low"])
        hi = float(row["or_ci95_high"])
        pv = float(row["p_value"])
        ax_b.errorbar(
            or_v,
            y,
            xerr=[[or_v - lo], [hi - or_v]],
            fmt=mkr,
            color=col,
            ecolor=col,
            elinewidth=1.5,
            capsize=3.2,
            markersize=6.2,
            zorder=3,
        )
        suffix = f" {note}" if note else ""
        ax_b.text(
            max(hi + 0.08, 1.55),
            y,
            f"OR={or_v:.3f} [{lo:.2f}, {hi:.2f}] ({_fmt_p(pv)}){suffix}",
            va="center",
            ha="left",
            fontsize=7.2,
            fontweight="bold" if col == OKABE_ITO["bluish_green"] or "assert_ge6\n(n=16" in lbl else "normal",
            color="#111827",
        )

    ax_b.set_yticks(ys_b)
    ax_b.set_yticklabels([s[0] for s in b_specs], fontsize=7.6)
    ax_b.set_xscale("log")
    ax_b.set_xlim(0.06, 5.50)
    ax_b.set_xticks([0.1, 0.25, 0.5, 1.0, 1.5])
    ax_b.xaxis.set_major_formatter(mpl.ticker.ScalarFormatter())
    ax_b.xaxis.set_minor_formatter(mpl.ticker.NullFormatter())
    ax_b.tick_params(axis="x", which="minor", bottom=False)
    ax_b.set_xlabel("Repository Fixed-Effects Logit OR (95% CI, Clustered)")
    ax_b.set_title("B. Actionable Test-Density & Post-Review Rework Levers", loc="left", pad=8)
    style_axes_clean(ax_b, grid_axis="x")

    fig.suptitle(
        "Merge-Conflict Externalities in Compiled Systems and Verification/Rework Levers (RQ4)",
        fontsize=11.0,
        fontweight="bold",
        y=1.01,
    )
    fig.savefig(out_path, dpi=300, bbox_inches="tight", pad_inches=0.16)
    plt.close(fig)


# ==============================================================================
# PURE-PYTHON BIBTEX PARSER & AUTHOR-YEAR CITATION RESOLVER
# ==============================================================================
_LATEX_REPLACEMENTS = (
    (r"{\\'S}", "Ś"),
    (r"\'S", "Ś"),
    (r"{\'s}", "ś"),
    (r"\'s", "ś"),
    (r"{\'a}", "á"),
    (r"{\'e}", "é"),
    (r"{\'i}", "í"),
    (r"{\'o}", "ó"),
    (r"{\'u}", "ú"),
    (r'{\"a}', "ä"),
    (r'{\"o}', "ö"),
    (r'{\"u}', "ü"),
    (r"\&", "&"),
)


def _clean_bib_text(raw: str) -> str:
    s = " ".join(raw.split())
    for pat, rep in _LATEX_REPLACEMENTS:
        s = s.replace(pat, rep)
    s = s.replace("{", "").replace("}", "")
    s = s.replace("--", "–")
    return s.strip()


def _ascii_sort_key(s: str) -> str:
    nfkd = unicodedata.normalize("NFKD", s)
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch)).lower().strip()


def _parse_author_list(author_raw: str) -> tuple[str, str, str, list[tuple[str, str]]]:
    parts = [p.strip() for p in re.split(r"\s+and\s+", author_raw.strip()) if p.strip()]
    parsed: list[tuple[str, str]] = []
    has_others = False
    for part in parts:
        clean_p = _clean_bib_text(part)
        if clean_p.lower() == "others":
            has_others = True
            continue
        if "," in clean_p:
            last, first = [x.strip() for x in clean_p.split(",", 1)]
        else:
            toks = clean_p.split()
            last = toks[-1] if toks else clean_p
            first = " ".join(toks[:-1])
        initials = " ".join(f"{w[0]}." for w in re.split(r"[\s-]+", first) if w)
        parsed.append((last, initials))

    if not parsed:
        return "Unknown", "Unknown", "unknown", []
    if len(parsed) == 1 and not has_others:
        last0 = parsed[0][0]
        return last0, last0, _ascii_sort_key(last0), parsed
    if len(parsed) == 2 and not has_others:
        l0, l1 = parsed[0][0], parsed[1][0]
        return f"{l0} & {l1}", f"{l0} and {l1}", f"{_ascii_sort_key(l0)} {_ascii_sort_key(l1)}", parsed
    return f"{parsed[0][0]} et al.", f"{parsed[0][0]} et al.", _ascii_sort_key(parsed[0][0]), parsed


def _format_ref_authors(parsed: list[tuple[str, str]], raw_author: str) -> str:
    has_others = bool(re.search(r"\band\s+others\b", raw_author))
    if not parsed:
        return _clean_bib_text(raw_author)
    formatted = [f"{ini} {last}".strip() for last, ini in parsed]
    if has_others:
        return ", ".join(formatted) + ", et al."
    if len(formatted) == 1:
        return formatted[0]
    if len(formatted) == 2:
        return f"{formatted[0]} and {formatted[1]}"
    return ", ".join(formatted[:-1]) + f", and {formatted[-1]}"


def parse_bibtex_entries(bib_path: Path) -> dict[str, dict[str, Any]]:
    if not bib_path.exists():
        return {}
    text = bib_path.read_text(encoding="utf-8")
    entries: dict[str, dict[str, Any]] = {}
    idx = 0
    n = len(text)
    while idx < n:
        at_pos = text.find("@", idx)
        if at_pos == -1:
            break
        m = re.match(r"@(\w+)\s*\{", text[at_pos:])
        if not m:
            idx = at_pos + 1
            continue
        entry_type = m.group(1).lower()
        body_start = at_pos + m.end()
        depth = 1
        pos = body_start
        while pos < n and depth > 0:
            ch = text[pos]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
            pos += 1
        raw_body = text[body_start : pos - 1]
        idx = pos
        if entry_type in {"comment", "preamble", "string"}:
            continue
        comma_idx = raw_body.find(",")
        if comma_idx == -1:
            continue
        citekey = raw_body[:comma_idx].strip()
        fields_str = raw_body[comma_idx + 1 :]
        fields: dict[str, str] = {}
        f_pos = 0
        fn = len(fields_str)
        while f_pos < fn:
            fm = re.match(r"[\s,]*([A-Za-z0-9_-]+)\s*=\s*", fields_str[f_pos:])
            if not fm:
                break
            fname = fm.group(1).lower()
            v_pos = f_pos + fm.end()
            if v_pos >= fn:
                break
            if fields_str[v_pos] == "{":
                d = 1
                v_start = v_pos + 1
                cur = v_start
                while cur < fn and d > 0:
                    if fields_str[cur] == "{":
                        d += 1
                    elif fields_str[cur] == "}":
                        d -= 1
                    cur += 1
                fval = fields_str[v_start : cur - 1]
                f_pos = cur
            elif fields_str[v_pos] == '"':
                v_start = v_pos + 1
                cur = v_start
                while cur < fn:
                    if fields_str[cur] == '"' and fields_str[cur - 1] != "\\":
                        break
                    cur += 1
                fval = fields_str[v_start:cur]
                f_pos = cur + 1
            else:
                vm = re.match(r"([^,\s}]+)", fields_str[v_pos:])
                fval = vm.group(1) if vm else ""
                f_pos = v_pos + (vm.end() if vm else 1)
            fields[fname] = fval.strip()

        raw_author = fields.get("author", "")
        short_paren, short_narr, sort_auth, parsed_authors = _parse_author_list(raw_author)
        year_str = _clean_bib_text(fields.get("year", ""))
        title_clean = _clean_bib_text(fields.get("title", ""))
        entries[citekey] = {
            "key": citekey,
            "entry_type": entry_type,
            "fields": fields,
            "short_paren": short_paren,
            "short_narr": short_narr,
            "sort_key": (sort_auth, year_str, _ascii_sort_key(title_clean)),
            "year": year_str,
            "year_disp": year_str,
            "title": title_clean,
            "authors_display": _format_ref_authors(parsed_authors, raw_author),
        }

    # Disambiguate colliding (short_paren, year) labels deterministically in sorted order
    sorted_keys = sorted(entries.keys(), key=lambda k: entries[k]["sort_key"])
    buckets: dict[tuple[str, str], list[str]] = {}
    for k in sorted_keys:
        sig = (entries[k]["short_paren"], entries[k]["year"])
        buckets.setdefault(sig, []).append(k)
    for sig, keys in buckets.items():
        if len(keys) > 1:
            for idx_k, k in enumerate(keys):
                entries[k]["year_disp"] = f"{sig[1]}{chr(ord('a') + idx_k)}"
    return entries


def _format_reference_html(entry: dict[str, Any]) -> str:
    key = entry["key"]
    f = entry["fields"]
    etype = entry["entry_type"]
    authors_h = html.escape(entry["authors_display"])
    year_disp = html.escape(entry["year_disp"])
    title_h = html.escape(entry["title"])
    parts: list[str] = [f"{authors_h} ({year_disp})."]

    if etype == "book":
        parts.append(f"<em>{title_h}</em>.")
        if f.get("edition"):
            parts.append(f"{html.escape(_clean_bib_text(f['edition']))} ed.")
        if f.get("publisher"):
            parts.append(f"{html.escape(_clean_bib_text(f['publisher']))}.")
        if f.get("isbn"):
            parts.append(f"ISBN: {html.escape(_clean_bib_text(f['isbn']))}.")
    else:
        title_end = "" if entry["title"].rstrip().endswith(("?", "!", ".")) else "."
        parts.append(f"&ldquo;{title_h}{title_end}&rdquo;")
        if f.get("journal"):
            j_txt = html.escape(_clean_bib_text(f["journal"]))
            vol_str = ""
            if f.get("volume"):
                vol_str += f", vol. {html.escape(_clean_bib_text(f['volume']))}"
            if f.get("number"):
                vol_str += f", no. {html.escape(_clean_bib_text(f['number']))}"
            if f.get("pages"):
                vol_str += f", pp. {html.escape(_clean_bib_text(f['pages']))}"
            parts.append(f"<em>{j_txt}</em>{vol_str}.")
        elif f.get("booktitle"):
            bt_txt = html.escape(_clean_bib_text(f["booktitle"]))
            pg_str = f", pp. {html.escape(_clean_bib_text(f['pages']))}" if f.get("pages") else ""
            parts.append(f"In <em>{bt_txt}</em>{pg_str}.")
        elif f.get("howpublished"):
            parts.append(f"{html.escape(_clean_bib_text(f['howpublished']))}.")

    if f.get("eprint"):
        ep = html.escape(_clean_bib_text(f["eprint"]))
        prefix = _clean_bib_text(f.get("archiveprefix", "arXiv"))
        if prefix.lower() == "arxiv":
            ep_clean = re.sub(r"v\d+$", "", ep)
            parts.append(f'<a href="https://arxiv.org/abs/{ep_clean}">arXiv:{ep}</a>.')
        else:
            parts.append(f"{html.escape(prefix)}:{ep}.")
    if f.get("doi"):
        doi_clean = _clean_bib_text(f["doi"])
        doi_esc = html.escape(doi_clean, quote=True)
        parts.append(f'DOI: <a href="https://doi.org/{doi_esc}">{html.escape(doi_clean)}</a>.')

    return f'<p class="ref-entry" id="ref-{html.escape(key, quote=True)}">' + " ".join(parts) + "</p>"


# ==============================================================================
# PURE-PYTHON MARKDOWN + MATH + MERMAID SVG -> CLASSIC ACADEMIC HTML -> PDF
# ==============================================================================
_TRUE_CODE_TOKENS = (
    ".csproj", ".xml", ".gradle", ".toml", ".mod", ".parquet", ".csv", ".json", ".py", ".md", ".git",
    "--bare", "--filter", "--first-parent", "--since", "--diff-merges", "-Werror", "-Xlint", "ArchUnit",
    "NetArchTest", "<Nullable>", "</Nullable>", "<TreatWarningsAsErrors>", "git ", "python3 ", "log1p(",
    "is_coding_agent", "is_baregit_human", "is_compiled_systems", "has_nullable_enable", "has_test_files",
    "has_framework_di", "tier2_shield", "tier3_monolith_arch", "has_arch_fitness", "has_strict_warnings",
    "has_static_analyzer", "pre_pr_30d_hotspot_fixes", "src_files_count", "uncensored_30d",
    "days_to_first_szz_fix", "repo_full_name", "repo_source_files_count", "Framework_DI_ORM_Config",
    "Concurrency_Async_Lifetime", "Nullability_Option_Boundary", "Boundary_Import_Type_Contract",
    "Pure_Domain_Logic", "Managed_OO", "Compiled_Systems", "Cold_Files_Only", "Enterprise_DI_Or_LargeMonorepo",
    "Compact_Library_NoDI", "BareGit_SameWindow_Human", "OriginalCorpus_Human", "HumanOnly_BareGitShift",
    "OR_MH", "bh_fdr_q", "adapted=true", "assertions=6+", "assert_ge6", "post_review_force_pushed",
    "any_force_pushed", "within_switcher", "twoway_did", "shield_adoption_did", "@Transactional", "@Column",
    "RoleValidator", "mod.rs", "go build", "log_repo_age_days", "log_pre_pr_90d_authors", "log_hotspot_30d",
)


def _is_true_code_token(raw: str) -> bool:
    s = raw.strip()
    if not s:
        return False
    if any(tok in s for tok in _TRUE_CODE_TOKENS):
        return True
    if s.startswith("@") and not re.search(r"\s", s):
        return True
    if "_" in s and not re.search(r"</?(?:sub|sup)>", s, flags=re.I) and "{" not in s:
        return True
    if re.fullmatch(r"[A-Za-z][A-Za-z0-9_.-]*/[A-Za-z][A-Za-z0-9_.-]*", s):
        return True
    return False


def _latex_math_to_html(expr: str) -> str:
    s = expr.strip()

    def _fmt_sub_sup(inner: str) -> str:
        t = inner.strip()
        m_txt = re.fullmatch(r"\\text\{([^}]+)\}", t)
        if m_txt:
            return html.escape(m_txt.group(1))
        t = re.sub(r"\\text\{([^}]+)\}", lambda m: html.escape(m.group(1)), t)
        t = t.replace("-", "&minus;")
        t = re.sub(r"\b([A-Za-z])\b", r"<em>\1</em>", t)
        return t

    s = re.sub(r"_\{([^}]+)\}", lambda m: f"<sub>{_fmt_sub_sup(m.group(1))}</sub>", s)
    s = re.sub(r"\^\{([^}]+)\}", lambda m: f"<sup>{_fmt_sub_sup(m.group(1))}</sup>", s)
    s = re.sub(r"_([A-Za-z0-9])", lambda m: f"<sub><em>{m.group(1)}</em></sub>", s)
    s = re.sub(r"\^([A-Za-z0-9])", lambda m: f"<sup><em>{m.group(1)}</em></sup>", s)
    s = s.replace("\\ge", "&ge;").replace("\\le", "&le;").replace("\\times", "&times;")
    s = re.sub(r"\s+-\s+", " &minus; ", s)
    s = re.sub(r"(?<![A-Za-z<>])([A-Za-z])(?![A-Za-z<>])", r"<em>\1</em>", s)
    return f'<span class="math-inline">{s}</span>'


def _build_stix_font_css() -> str:
    ttf_dir = Path(mpl.get_data_path()) / "fonts" / "ttf"
    face_specs = [
        ("STIXGeneral.ttf", "normal", "normal"),
        ("STIXGeneralBol.ttf", "700", "normal"),
        ("STIXGeneralItalic.ttf", "normal", "italic"),
        ("STIXGeneralBolIta.ttf", "700", "italic"),
    ]
    blocks: list[str] = []
    for fname, weight, style in face_specs:
        fpath = ttf_dir / fname
        if fpath.exists():
            b64 = base64.b64encode(fpath.read_bytes()).decode("ascii")
            blocks.append(
                f"""@font-face {{
  font-family: "STIX Academic";
  font-style: {style};
  font-weight: {weight};
  src: url(data:font/ttf;base64,{b64}) format("truetype");
}}"""
            )
    return "\n".join(blocks)


def _inline_md_to_html(text: str, bib_entries: dict[str, dict[str, Any]] | None = None) -> str:
    bib = bib_entries or {}
    links: list[str] = []

    def _stash_link(m: re.Match[str]) -> str:
        label = m.group(1)
        url = html.escape(m.group(2).strip(), quote=True)
        idx = len(links)
        links.append(f'<a href="{url}">{_inline_md_to_html(label, bib)}</a>')
        return f"\x00LINK{idx}\x00"

    text = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", _stash_link, text)

    codes: list[str] = []

    def _stash_code(m: re.Match[str]) -> str:
        raw = m.group(1)
        idx = len(codes)
        if re.fullmatch(r"t_\{G-1\}", raw.strip()):
            codes.append(_latex_math_to_html(raw.strip()))
        else:
            esc = html.escape(raw)
            if _is_true_code_token(raw):
                codes.append(f'<code class="id-code">{esc}</code>')
            else:
                codes.append(f'<span class="stat-val">{esc}</span>')
        return f"\x00CODE{idx}\x00"

    text = re.sub(r"`([^`]+)`", _stash_code, text)

    maths: list[str] = []

    def _stash_math(m: re.Match[str]) -> str:
        idx = len(maths)
        maths.append(_latex_math_to_html(m.group(1)))
        return f"\x00MATH{idx}\x00"

    text = re.sub(r"\$([^$\n]+)\$", _stash_math, text)

    cites: list[str] = []

    def _resolve_bracket_cite(m: re.Match[str]) -> str:
        inner = m.group(1)
        segs = [s.strip() for s in inner.split(";")]
        rendered_items: list[str] = []
        for seg in segs:
            km = re.search(r"@([A-Za-z0-9_:-]+)", seg)
            if not km:
                rendered_items.append(html.escape(seg))
                continue
            key = km.group(1)
            if key not in bib:
                raise ValueError(f"Unresolved bracketed citation key: @{key}")
            ent = bib[key]
            pre = html.escape(seg[: km.start()])
            post = html.escape(seg[km.end() :])
            link = (
                f'<a class="cite-link" href="#ref-{html.escape(key, quote=True)}">'
                f"{html.escape(ent['short_paren'])}, {html.escape(ent['year_disp'])}</a>"
            )
            rendered_items.append(f"{pre}{link}{post}")
        idx = len(cites)
        cites.append("(" + "; ".join(rendered_items) + ")")
        return f"\x00CITE{idx}\x00"

    def _resolve_narr_cite(m: re.Match[str]) -> str:
        key = m.group(1)
        if key not in bib:
            raise ValueError(f"Unresolved narrative citation key: @{key}")
        ent = bib[key]
        idx = len(cites)
        cites.append(
            f'<a class="cite-link" href="#ref-{html.escape(key, quote=True)}">'
            f"{html.escape(ent['short_narr'])} ({html.escape(ent['year_disp'])})</a>"
        )
        return f"\x00CITE{idx}\x00"

    if bib:
        text = re.sub(r"\[([^\]]*@[A-Za-z0-9_:-]+[^\]]*)\]", _resolve_bracket_cite, text)
        text = re.sub(r"(?<![A-Za-z0-9_.`\x00])@([A-Za-z0-9_:-]+)", _resolve_narr_cite, text)

    out = html.escape(text, quote=False)
    out = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", out)
    out = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", out)
    out = out.replace(" -- ", " &mdash; ").replace("--", "&ndash;")

    for idx, ch in enumerate(cites):
        out = out.replace(f"\x00CITE{idx}\x00", ch)
    for idx, mh in enumerate(maths):
        out = out.replace(f"\x00MATH{idx}\x00", mh)
    for idx, c_html in enumerate(codes):
        out = out.replace(f"\x00CODE{idx}\x00", c_html)
    for idx, l_html in enumerate(links):
        out = out.replace(f"\x00LINK{idx}\x00", l_html)
    return out


def _render_mermaid_block_svg(mermaid_lines: list[str]) -> str:
    """Parse flowchart subgraphs/nodes/edges from Mermaid source and render clean vector SVG."""
    subgraphs: list[dict[str, Any]] = []
    nodes: dict[str, dict[str, Any]] = {}
    edges: list[tuple[str, str, bool, str]] = []
    cur_sg: dict[str, Any] | None = None

    for raw_line in mermaid_lines:
        line = raw_line.strip()
        if not line or line.startswith(("flowchart", "graph", "%%")):
            continue
        if line == "end":
            cur_sg = None
            continue
        sg_m = re.match(r'^subgraph\s+([A-Za-z0-9_]+)\s*\["([^"]+)"\]', line)
        if sg_m:
            cur_sg = {"id": sg_m.group(1), "title": sg_m.group(2), "nodes": []}
            subgraphs.append(cur_sg)
            continue
        node_m = re.match(r'^([A-Za-z0-9_]+)\s*\["([^"]+)"\]\s*$', line)
        if node_m:
            nid = node_m.group(1)
            parts = [p.strip() for p in re.split(r"<br\s*/?>", node_m.group(2), flags=re.I) if p.strip()]
            nodes[nid] = {"id": nid, "lines": parts, "subgraph": cur_sg["id"] if cur_sg else None}
            if cur_sg is not None:
                cur_sg["nodes"].append(nid)
            continue
        if "-->" in line or "-.->" in line:
            tokens = re.split(r'\s*(-->|-.->(?:\|"[^"]*"\|)?)\s*', line)
            for k in range(0, len(tokens) - 2, 2):
                src = tokens[k].strip()
                op = tokens[k + 1].strip()
                dst = tokens[k + 2].strip()
                dashed = op.startswith("-.->")
                lbl_m = re.search(r'\|"([^"]*)"\|', op)
                edges.append((src, dst, dashed, lbl_m.group(1) if lbl_m else ""))

    if not subgraphs or not nodes:
        return ""

    # Clean deterministic architectural layout matching the 4-cluster causal flow
    w_svg = 840
    sg_rects: dict[str, tuple[float, float, float, float]] = {}
    node_rects: dict[str, tuple[float, float, float, float]] = {}
    sg_styles = {
        "Stress": ("#FFFBEB", "#D97706", "#FEF3C7", "#92400E"),
        "ManagedOO": ("#EFF6FF", OKABE_ITO["blue"], "#DBEAFE", "#1E3A8A"),
        "Compiled": ("#FFF7ED", OKABE_ITO["vermilion"], "#FFEDD5", "#9A3412"),
        "Levers": ("#ECFDF5", OKABE_ITO["bluish_green"], "#D1FAE5", "#065F46"),
    }

    def _box_h(n_lines: int) -> float:
        return 18.0 + n_lines * 15.0

    # Top cluster (first subgraph, centered)
    sg0 = subgraphs[0]
    n0 = sg0["nodes"][0]
    h0 = _box_h(len(nodes[n0]["lines"]))
    sg_rects[sg0["id"]] = (205.0, 12.0, 430.0, h0 + 44.0)
    node_rects[n0] = (223.0, 44.0, 394.0, h0)
    y_mid_top = 12.0 + h0 + 44.0 + 36.0

    # Middle two clusters side-by-side if >= 3 subgraphs
    mid_sgs = subgraphs[1:-1] if len(subgraphs) >= 3 else subgraphs[1:]
    col_x = [16.0, 434.0]
    col_w = 390.0
    max_mid_bottom = y_mid_top
    for idx_s, sg in enumerate(mid_sgs[:2]):
        cx = col_x[idx_s]
        cy = y_mid_top + 32.0
        for nid in sg["nodes"]:
            bh = _box_h(len(nodes[nid]["lines"]))
            node_rects[nid] = (cx + 14.0, cy, col_w - 28.0, bh)
            cy += bh + 22.0
        sg_h = (cy - 22.0) - y_mid_top + 14.0
        sg_rects[sg["id"]] = (cx, y_mid_top, col_w, sg_h)
        max_mid_bottom = max(max_mid_bottom, y_mid_top + sg_h)

    # Bottom cluster (last subgraph if >= 4 subgraphs)
    if len(subgraphs) >= 4:
        sg_last = subgraphs[-1]
        y_bot = max_mid_bottom + 36.0
        cy = y_bot + 32.0
        for nid in sg_last["nodes"]:
            bh = _box_h(len(nodes[nid]["lines"]))
            node_rects[nid] = (180.0, cy, 480.0, bh)
            cy += bh + 16.0
        sg_h = (cy - 16.0) - y_bot + 14.0
        sg_rects[sg_last["id"]] = (160.0, y_bot, 520.0, sg_h)
        h_svg = int(y_bot + sg_h + 14.0)
    else:
        h_svg = int(max_mid_bottom + 14.0)

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w_svg} {h_svg}" width="100%" '
        f'style="max-width:6.6in;height:auto;display:block;margin:0 auto;font-family:\'DejaVu Sans\',Arial,sans-serif;">',
        "<defs>"
        '<marker id="arr-solid" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">'
        '<path d="M 0 1.5 L 9 5 L 0 8.5 z" fill="#374151"/></marker>'
        '<marker id="arr-dash" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">'
        '<path d="M 0 1.5 L 9 5 L 0 8.5 z" fill="#D55E00"/></marker>'
        "</defs>",
    ]

    for sg in subgraphs:
        if sg["id"] not in sg_rects:
            continue
        x, y, w, h = sg_rects[sg["id"]]
        bg, brd, hdr_bg, hdr_col = sg_styles.get(sg["id"], ("#F9FAFB", "#4B5563", "#F3F4F6", "#111827"))
        parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="{bg}" stroke="{brd}" stroke-width="1.2"/>')
        parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="22" rx="6" fill="{hdr_bg}"/>')
        parts.append(
            f'<text x="{x + w / 2:.1f}" y="{y + 15.0:.1f}" text-anchor="middle" font-size="10.2" '
            f'font-weight="700" fill="{hdr_col}">{html.escape(sg["title"])}</text>'
        )

    for nid, nd in nodes.items():
        if nid not in node_rects:
            continue
        x, y, w, h = node_rects[nid]
        parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="4" fill="#FFFFFF" stroke="#6B7280" stroke-width="0.95"/>')
        for l_idx, line_txt in enumerate(nd["lines"]):
            ly = y + 17.0 + l_idx * 15.0
            fw = "700" if l_idx == 0 else "400"
            fsize = "9.8" if l_idx == 0 else "9.0"
            col = "#111827" if l_idx == 0 else "#374151"
            parts.append(
                f'<text x="{x + w / 2:.1f}" y="{ly:.1f}" text-anchor="middle" font-size="{fsize}" '
                f'font-weight="{fw}" fill="{col}">{html.escape(line_txt)}</text>'
            )

    for src, dst, dashed, elabel in edges:
        if src not in node_rects or dst not in node_rects:
            continue
        sx, sy, sw, sh = node_rects[src]
        dx, dy, dw, dh = node_rects[dst]
        x1, y1 = sx + sw / 2.0, sy + sh
        x2, y2 = dx + dw / 2.0, dy
        if abs(x1 - x2) < 12.0 and y2 > y1:
            path_d = f"M {x1:.1f} {y1:.1f} L {x2:.1f} {y2:.1f}"
        else:
            ymid = (y1 + y2) / 2.0
            path_d = f"M {x1:.1f} {y1:.1f} C {x1:.1f} {ymid:.1f}, {x2:.1f} {ymid:.1f}, {x2:.1f} {y2:.1f}"
        stroke = OKABE_ITO["vermilion"] if dashed else "#374151"
        dash_attr = ' stroke-dasharray="5,4"' if dashed else ""
        mk = "url(#arr-dash)" if dashed else "url(#arr-solid)"
        parts.append(f'<path d="{path_d}" fill="none" stroke="{stroke}" stroke-width="1.35"{dash_attr} marker-end="{mk}"/>')
        if elabel:
            lx = (x1 + x2) / 2.0 + 18.0
            ly = (y1 + y2) / 2.0 - 2.0
            parts.append(
                f'<rect x="{lx - 58:.1f}" y="{ly - 10:.1f}" width="116" height="15" rx="3" fill="#FFFFFF" stroke="{stroke}" stroke-width="0.6"/>'
            )
            parts.append(
                f'<text x="{lx:.1f}" y="{ly + 1:.1f}" text-anchor="middle" font-size="8.6" '
                f'font-weight="700" fill="{stroke}">{html.escape(elabel)}</text>'
            )

    parts.append("</svg>")
    return "".join(parts)


def _is_table_sep(line: str) -> list[str] | None:
    s = line.strip()
    if "|" not in s:
        return None
    parts = [p.strip() for p in s.strip("|").split("|")]
    if not parts or any(not re.fullmatch(r":?-{3,}:?", p) for p in parts):
        return None
    aligns: list[str] = []
    for p in parts:
        if p.startswith(":") and p.endswith(":"):
            aligns.append("center")
        elif p.endswith(":"):
            aligns.append("right")
        else:
            aligns.append("left")
    return aligns


def _parse_table_row(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _figure_html_tag(fig_dir: Path, fname: str, fig_num: int, caption_md: str, bib: dict[str, dict[str, Any]]) -> str:
    p_img = (fig_dir / fname).resolve()
    src = (
        f"data:image/png;base64,{base64.b64encode(p_img.read_bytes()).decode('ascii')}"
        if p_img.exists()
        else html.escape(f"figures/{fname}", quote=True)
    )
    cap_h = _inline_md_to_html(caption_md, bib)
    return (
        f'<figure class="academic-figure"><img src="{src}" alt="Figure {fig_num}">'
        f"<figcaption><strong>Figure {fig_num}.</strong> {cap_h}</figcaption></figure>"
    )


def markdown_to_academic_html(
    md_text: str,
    base_dir: Path,
    figures_dir: Path,
    bib_entries: dict[str, dict[str, Any]],
    zenodo_doi: str,
    ssrn_id: str,
) -> str:
    if zenodo_doi:
        doi_url = f"https://doi.org/{zenodo_doi}"
        md_text = md_text.replace(
            "{{ZENODO_ARCHIVE_LINE}}",
            f"Zenodo Dataset DOI [`{zenodo_doi}`]({doi_url})",
        )
        footer_doi = f"Replication Archive: DOI {zenodo_doi}"
    else:
        md_text = md_text.replace(
            "{{ZENODO_ARCHIVE_LINE}}",
            "Open-Science Replication Archive (`polyglot-modernization-replication`)",
        )
        footer_doi = "Open-Science Replication Archive: polyglot-modernization-replication"

    if ssrn_id:
        footer_doi = f"SSRN Abstract ID {ssrn_id} · {footer_doi}"

    lines = md_text.splitlines()
    raw_title = "Mirages of Language and Compiler Shields"
    if lines and lines[0].strip() == "---":
        for idx in range(1, min(len(lines), 60)):
            if lines[idx].strip() == "---":
                lines = lines[idx + 1 :]
                break

    has_fig = [any(fn in md_text for fn in (FIGURE_FILENAMES[k], f"Figure {k + 1}")) for k in range(4)]
    # Only skip auto-injection when explicit image markdown for that figure already exists
    explicit_imgs = [bool(re.search(rf"!\[[^\]]*\]\([^)]*{re.escape(fn)}[^)]*\)", md_text)) for fn in FIGURE_FILENAMES]

    auto_fig_specs = {
        "fig1": (
            1,
            FIGURE_FILENAMES[0],
            "Polyglot within-repository parity (`RQ1`, Panel A) across `Java` (`28`), `C#` (`25`), `Go` (`27`), and `Rust` (`28`) "
            "contrasted with pooled FE Logit (`G = 105`, `OR = 1.113`), alongside post-hoc (`m06`) Java architectural decomposition "
            "and `BareGit` human provenance validation (Panel B).",
        ),
        "fig2": (
            2,
            FIGURE_FILENAMES[1],
            "Clean `RQ2` bugfix diff mechanism distribution (`Managed_OO` excl. `hmislk/hmis` vs. `Compiled_Systems`, symmetric Java "
            "`11.16%`/`11.18%` `Framework_DI_ORM_Config`, elevated Java agent `Pure_Domain_Logic` `44.89%`, and Rust `35.51%` "
            "`Concurrency_Async_Lifetime`, Panel A) alongside `m03b` `N = 240` (`110` repos) bounded line-level `git blame` calibration (Panel B).",
        ),
        "fig3": (
            3,
            FIGURE_FILENAMES[2],
            "The Compiler-Shield Selection Mirage (`RQ3`): raw unadjusted cross-sectional drops in Java (`-45.32 pp`) and "
            "`Managed_OO` (`-49.38 pp`, Panel A) versus maturity-controlled Java survival (`CoxPH_Java_ExclHmis_Enterprise_DI_Expanded`, "
            "`n = 3,360, cl = 44`) and supplementary `6`-switcher longitudinal DiD (Panel B).",
        ),
        "fig4": (
            4,
            FIGURE_FILENAMES[3],
            "Global `AgenticFlict` merge-conflict externalities across `4,708` repositories (`12,564` PRs, Panel A) and clean "
            "fixed-effects logistic estimates for `AgenticPRs` test density (`n = 16,214, G = 60`) vs. `AIDev` post-review "
            "force-push rework (`n = 2,437, G = 88`, Panel B).",
        ),
    }

    body_parts: list[str] = []
    n = len(lines)
    i = 0
    while i < n and not lines[i].strip():
        i += 1
    title_html = ""
    if i < n and lines[i].strip().startswith("# "):
        raw_title = lines[i].strip()[2:].strip()
        title_html = _inline_md_to_html(raw_title, bib_entries)
        i += 1
    short_title = raw_title.split(":", 1)[0].strip() if ":" in raw_title else raw_title[:64]

    while i < n and not lines[i].strip():
        i += 1
    meta_fields: dict[str, str] = {}
    while i < n and lines[i].strip() and not re.fullmatch(r"[-*_]{3,}", lines[i].strip()):
        km = re.match(r"^\*\*([^*:]+):\*\*\s*(.*)$", lines[i].strip())
        if km:
            meta_fields[km.group(1).strip()] = km.group(2).strip()
        i += 1
    while i < n and (not lines[i].strip() or re.fullmatch(r"[-*_]{3,}", lines[i].strip())):
        i += 1

    abstract_html = ""
    if i < n and re.fullmatch(r"##\s+Abstract", lines[i].strip(), flags=re.I):
        i += 1
        while i < n and not lines[i].strip():
            i += 1
        abs_lines: list[str] = []
        while (
            i < n
            and lines[i].strip()
            and not lines[i].strip().startswith("#")
            and not re.fullmatch(r"[-*_]{3,}", lines[i].strip())
        ):
            abs_lines.append(lines[i].strip())
            i += 1
        abstract_html = _inline_md_to_html(" ".join(abs_lines), bib_entries)
        while i < n and (not lines[i].strip() or re.fullmatch(r"[-*_]{3,}", lines[i].strip())):
            i += 1

    if title_html and abstract_html:
        author_raw = meta_fields.get("Author", "Shashi Nath Kumar, Independent Researcher")
        am = re.match(r"^([^,]+),\s*(.+)$", author_raw)
        author_name_html = _inline_md_to_html(am.group(1).strip(), bib_entries) if am else _inline_md_to_html(author_raw, bib_entries)
        author_affil_html = _inline_md_to_html(am.group(2).strip(), bib_entries) if am else ""
        cover = [
            '<section class="title-page">',
            f'  <h1 class="paper-title">{title_html}</h1>',
            '  <div class="author-block">',
            f'    <div class="author-name">{author_name_html}</div>',
        ]
        if author_affil_html:
            cover.append(f'    <div class="author-affil">{author_affil_html}</div>')
        cover.append(f'    <div class="paper-date">{_inline_md_to_html(meta_fields.get("Date", "December 2, 2026"), bib_entries)}</div>')
        archive_badges: list[str] = []
        if ssrn_id:
            ssrn_esc = html.escape(ssrn_id, quote=True)
            archive_badges.append(
                f'SSRN Working Paper <a href="https://papers.ssrn.com/sol3/papers.cfm?abstract_id={ssrn_esc}"><code>{html.escape(ssrn_id)}</code></a>'
            )
        rep_key = next((k for k in meta_fields if "Replication" in k), "")
        wp_key = next((k for k in meta_fields if "Working Paper" in k), "")
        if rep_key:
            rep_html = _inline_md_to_html(meta_fields[rep_key], bib_entries)
            prefix_ssrn = f"{' · '.join(archive_badges)} · " if archive_badges else ""
            cover.append(f'    <div class="paper-doi-line"><strong>Replication Package &amp; Dataset:</strong> {prefix_ssrn}{rep_html}</div>')
        elif wp_key or archive_badges:
            if zenodo_doi:
                doi_esc = html.escape(zenodo_doi, quote=True)
                archive_badges.append(f'Zenodo DOI <a href="https://doi.org/{doi_esc}"><code>{html.escape(zenodo_doi)}</code></a>')
            extra_wp = _inline_md_to_html(meta_fields[wp_key], bib_entries) if wp_key else ""
            joined = " · ".join([x for x in [*archive_badges, extra_wp] if x])
            cover.append(f'    <div class="paper-doi-line"><strong>Preprint &amp; Replication Archive:</strong> {joined}</div>')
        cover.extend(
            [
                "  </div>",
                '  <div class="abstract-container">',
                '    <div class="abstract-title">Abstract</div>',
                f'    <p class="abstract-text">{abstract_html}</p>',
                '    <div class="front-meta">',
            ]
        )
        for lbl, key_sub in (
            ("Keywords", "Keywords"),
            ("JEL / Computing Classifications", "JEL"),
            ("Companion Studies", "Companion"),
        ):
            k_found = next((k for k in meta_fields if key_sub in k), "")
            if k_found:
                cover.append(f'      <p class="front-meta-row"><strong>{lbl}:</strong> {_inline_md_to_html(meta_fields[k_found], bib_entries)}</p>')
        ai_key = next((k for k in meta_fields if "Disclosure" in k or "AI" in k), "")
        if ai_key:
            cover.append(
                f'      <p class="front-meta-row ai-front-disclosure"><strong>Generative AI Disclosure:</strong> {_inline_md_to_html(meta_fields[ai_key], bib_entries)}</p>'
            )
        cover.extend(["    </div>", "  </div>", "</section>"])
        body_parts.append("\n".join(cover))

    current_section = ""
    injected_figs: set[str] = set()
    in_references_sec = False
    has_manual_ref_entries = False

    def _maybe_inject_section_fig(target_sec_prefix: str, fig_key: str, fig_idx: int) -> None:
        if fig_key in injected_figs or explicit_imgs[fig_idx]:
            return
        if current_section.startswith(target_sec_prefix):
            num, fname, cap = auto_fig_specs[fig_key]
            body_parts.append(_figure_html_tag(figures_dir, fname, num, cap, bib_entries))
            injected_figs.add(fig_key)

    while i < n:
        stripped = lines[i].strip()
        if not stripped or re.fullmatch(r"[-*_]{3,}", stripped):
            i += 1
            continue

        # Handle fenced blocks cleanly (Mermaid -> SVG architectural schematic; other code -> <pre><code>)
        if stripped.startswith("```"):
            lang_tag = stripped[3:].strip().lower()
            i += 1
            fence_lines: list[str] = []
            while i < n and not lines[i].strip().startswith("```"):
                fence_lines.append(lines[i])
                i += 1
            if i < n and lines[i].strip().startswith("```"):
                i += 1
            if lang_tag == "mermaid":
                svg_str = _render_mermaid_block_svg(fence_lines)
                if svg_str:
                    body_parts.append(
                        f'<figure class="academic-figure mermaid-figure">{svg_str}'
                        "<figcaption><strong>Architectural Overview.</strong> End-to-end empirical synthesis across "
                        "Managed OO (Java / C#) and Compiled Systems (Rust / Go) under autonomous coding-agent PR stressors.</figcaption>"
                        "</figure>"
                    )
            else:
                code_esc = html.escape("\n".join(fence_lines))
                body_parts.append(f'<pre class="code-block"><code>{code_esc}</code></pre>')
            continue

        hm = re.match(r"^(#{1,6})\s+(.*)$", stripped)
        if hm:
            lvl = len(hm.group(1))
            raw_h = hm.group(2).strip()
            # Before transitioning away from a section, ensure its auto-figure is embedded
            if lvl <= 2:
                _maybe_inject_section_fig("4", "fig1", 0)
                _maybe_inject_section_fig("5", "fig2", 1)
                _maybe_inject_section_fig("6", "fig3", 2)
                _maybe_inject_section_fig("7", "fig4", 3)
            elif lvl == 3 and raw_h.startswith("4.3"):
                _maybe_inject_section_fig("4", "fig1", 0)

            ch = _inline_md_to_html(raw_h, bib_entries)
            if lvl == 2:
                sec_m = re.match(r"^(\d+)\.", raw_h)
                current_section = sec_m.group(1) if sec_m else raw_h
                in_references_sec = bool(re.fullmatch(r"References", raw_h, flags=re.I))
            if lvl == 3 and re.match(r"^Table\s+\d+\.", raw_h):
                ch = re.sub(r"^(Table\s+\d+\.)", r"<strong>\1</strong>", ch)
                body_parts.append(f'<p class="table-caption">{ch}</p>')
            else:
                body_parts.append(f"<h{lvl}>{ch}</h{lvl}>")
            i += 1
            continue

        img_m = re.match(r"^!\[([^\]]*)\]\(([^)]+)\)\s*$", stripped)
        if img_m:
            alt, rel = img_m.group(1).strip(), img_m.group(2).strip()
            p_img = (figures_dir / Path(rel).name).resolve()
            if not p_img.exists():
                p_img = (base_dir / rel).resolve()
            src = f"data:image/png;base64,{base64.b64encode(p_img.read_bytes()).decode('ascii')}" if p_img.exists() else html.escape(rel, quote=True)
            cap = alt
            j = i + 1
            while j < n and not lines[j].strip():
                j += 1
            if j < n and re.match(r"^(\*{1,2}Figure\s+\d+|_Figure\s+\d+)", lines[j].strip()):
                cap = lines[j].strip()
                if len(cap) >= 2 and ((cap.startswith("*") and cap.endswith("*") and not cap.startswith("**")) or (cap.startswith("_") and cap.endswith("_"))):
                    cap = cap[1:-1].strip()
                elif len(cap) >= 4 and cap.startswith("**") and cap.endswith("**"):
                    cap = cap[2:-2].strip()
                i = j + 1
            else:
                i += 1
            cap_h = re.sub(r"^(Figure\s+\d+)[:.]", r"<strong>\1.</strong>", _inline_md_to_html(cap, bib_entries))
            body_parts.append(f'<figure class="academic-figure"><img src="{src}" alt="{html.escape(alt, quote=True)}"><figcaption>{cap_h}</figcaption></figure>')
            continue

        if "|" in stripped and i + 1 < n and _is_table_sep(lines[i + 1]) is not None:
            aligns = _is_table_sep(lines[i + 1]) or []
            headers = _parse_table_row(lines[i])
            i += 2
            rows: list[list[str]] = []
            while i < n and "|" in lines[i].strip() and lines[i].strip():
                rows.append(_parse_table_row(lines[i]))
                i += 1
            tbl = ['<div class="table-wrap"><table class="academic-table"><thead><tr>']
            for idx_c, hcell in enumerate(headers):
                al = aligns[idx_c] if idx_c < len(aligns) else "left"
                tbl.append(f'<th style="text-align:{al}">{_inline_md_to_html(hcell, bib_entries)}</th>')
            tbl.append("</tr></thead><tbody>")
            for row in rows:
                tbl.append("<tr>")
                for idx_c in range(len(headers)):
                    val = row[idx_c] if idx_c < len(row) else ""
                    al = aligns[idx_c] if idx_c < len(aligns) else "left"
                    tbl.append(f'<td style="text-align:{al}">{_inline_md_to_html(val, bib_entries)}</td>')
                tbl.append("</tr>")
            tbl.append("</tbody></table></div>")
            body_parts.append("".join(tbl))
            continue

        if re.match(r"^(?:[-*+]|\d+\.)\s+", stripped):
            is_ord = bool(re.match(r"^\d+\.\s+", stripped))
            tag = "ol" if is_ord else "ul"
            lis: list[str] = []
            while i < n and re.match(r"^(?:[-*+]|\d+\.)\s+", lines[i].strip()):
                item = re.sub(r"^(?:[-*+]|\d+\.)\s+", "", lines[i].strip())
                lis.append(f"<li>{_inline_md_to_html(item, bib_entries)}</li>")
                i += 1
            body_parts.append(f"<{tag}>{''.join(lis)}</{tag}>")
            continue

        p_lines: list[str] = []
        while i < n:
            cur = lines[i]
            cur_s = cur.strip()
            if (
                not cur_s
                or cur_s.startswith(("#", ">", "```"))
                or re.fullmatch(r"[-*_]{3,}", cur_s)
                or re.match(r"^!\[", cur_s)
                or re.match(r"^(?:[-*+]|\d+\.)\s+", cur_s)
                or ("|" in cur_s and i + 1 < n and _is_table_sep(lines[i + 1]) is not None)
            ):
                break
            p_lines.append(cur_s + ("<br>" if cur.rstrip("\r\n").endswith("  ") else " "))
            i += 1
        raw_para = "".join(p_lines).strip().removesuffix("<br>").strip()
        para_html = _inline_md_to_html(raw_para, bib_entries)
        if re.match(r"^\[\d+\]\s+", raw_para):
            has_manual_ref_entries = True
            body_parts.append(f'<p class="ref-entry">{para_html}</p>')
        else:
            body_parts.append(f"<p>{para_html}</p>")

    # Flush any pending auto-figures before concluding
    _maybe_inject_section_fig("4", "fig1", 0)
    _maybe_inject_section_fig("5", "fig2", 1)
    _maybe_inject_section_fig("6", "fig3", 2)
    _maybe_inject_section_fig("7", "fig4", 3)

    # Populate alphabetical bibliography from references.bib if References section had no static entries
    if bib_entries and not has_manual_ref_entries:
        if not in_references_sec:
            body_parts.append("<h2>References</h2>")
        for key in sorted(bib_entries.keys(), key=lambda k: bib_entries[k]["sort_key"]):
            body_parts.append(_format_reference_html(bib_entries[key]))

    css = _build_stix_font_css() + f"""
    @page {{
      size: letter; margin: 0.88in 0.90in 0.88in 0.90in;
      @top-left {{ content: "{html.escape(short_title)}"; font-family: "STIX Academic", serif; font-style: italic; font-size: 8.2pt; color: #4A4A4A; }}
      @top-right {{ content: "S. N. Kumar · Working Paper"; font-family: "STIX Academic", serif; font-size: 8.2pt; color: #4A4A4A; }}
      @bottom-left {{ content: "{html.escape(footer_doi)}"; font-family: "STIX Academic", serif; font-size: 7.8pt; color: #555555; }}
      @bottom-right {{ content: counter(page); font-family: "STIX Academic", serif; font-size: 8.8pt; color: #222222; }}
    }}
    @page :first {{
      margin: 0.65in 0.88in 0.68in 0.88in;
      @top-left {{ content: none; }} @top-right {{ content: none; }}
      @bottom-left {{ content: none; }} @bottom-right {{ content: none; }}
      @bottom-center {{ content: "1"; font-family: "STIX Academic", serif; font-size: 8.8pt; }}
    }}
    * {{ box-sizing: border-box; }}
    body {{ font-family: "STIX Academic", "Times New Roman", serif; font-size: 10.5pt; line-height: 1.40; color: #111111; margin: 0; padding: 0; }}
    section.title-page {{ break-after: page; page-break-after: always; padding-top: 0.04in; }}
    h1.paper-title {{ font-size: 15.4pt; font-weight: 700; line-height: 1.24; text-align: center; margin: 0 auto 0.14in auto; }}
    .author-block {{ text-align: center; margin-bottom: 0.14in; }}
    .author-name {{ font-size: 12.0pt; margin-bottom: 0.03in; }}
    .author-affil {{ font-size: 9.6pt; font-style: italic; color: #333333; margin-bottom: 0.03in; }}
    .paper-date {{ font-size: 9.6pt; color: #222222; margin-bottom: 0.07in; }}
    .paper-doi-line {{ font-size: 8.3pt; color: #333333; line-height: 1.35; }}
    .abstract-container {{ border-top: 0.75pt solid #222222; border-bottom: 0.75pt solid #222222; padding: 0.12in 0.16in; margin-top: 0.06in; }}
    .abstract-title {{ font-size: 10.4pt; font-weight: 700; text-align: center; margin-bottom: 0.06in; }}
    p.abstract-text {{ font-size: 9.1pt; line-height: 1.33; text-align: justify; margin: 0 0 0.09in 0; }}
    .front-meta {{ border-top: 0.45pt solid #CCCCCC; padding-top: 0.07in; }}
    p.front-meta-row {{ font-size: 8.2pt; line-height: 1.32; text-align: justify; margin: 0 0 0.045in 0; }}
    p.front-meta-row.ai-front-disclosure {{ margin-top: 0.05in; padding-top: 0.05in; border-top: 0.35pt solid #DDDDDD; color: #333333; }}
    h2, h3 {{ color: #000000; break-after: avoid; page-break-after: avoid; line-height: 1.24; }}
    h2 {{ font-size: 12.2pt; font-weight: 700; margin-top: 1.20em; margin-bottom: 0.38em; }}
    h3 {{ font-size: 10.8pt; font-weight: 700; margin-top: 1.00em; margin-bottom: 0.30em; }}
    p {{ margin: 0 0 0.55em 0; text-align: justify; orphans: 3; widows: 3; }}
    p.table-caption {{ font-size: 9.5pt; line-height: 1.30; text-align: left; margin: 1.00em 0 0.32em 0; break-after: avoid; }}
    p.ref-entry {{ font-size: 8.9pt; line-height: 1.32; text-align: left; padding-left: 1.8em; text-indent: -1.8em; margin: 0 0 0.32em 0; }}
    a {{ color: #1A365D; text-decoration: none; }}
    a.cite-link {{ color: #1A365D; }}
    span.stat-val {{ font-family: inherit; }}
    span.math-inline {{ font-family: "STIX Academic", serif; }}
    code.id-code {{ font-family: "DejaVu Sans Mono", monospace; font-size: 0.80em; color: #111111; }}
    pre.code-block {{ background: #F8FAFC; border: 0.5pt solid #CBD5E1; padding: 0.5em; font-family: "DejaVu Sans Mono", monospace; font-size: 8.0pt; white-space: pre-wrap; }}
    .table-wrap {{ margin: 0.15em 0 0.95em 0; break-inside: avoid; }}
    table.academic-table {{ width: 100%; border-collapse: collapse; font-size: 8.0pt; line-height: 1.25; }}
    table.academic-table thead tr {{ border-top: 1.25pt solid #111111; border-bottom: 0.65pt solid #111111; }}
    table.academic-table th {{ padding: 0.34em 0.34em; font-weight: 700; vertical-align: bottom; }}
    table.academic-table td {{ padding: 0.30em 0.34em; border-bottom: 0.35pt solid #D9DCE0; vertical-align: top; }}
    table.academic-table tbody tr:last-child td {{ border-bottom: 1.25pt solid #111111; }}
    figure.academic-figure {{ margin: 0.85em 0 0.95em 0; text-align: center; break-inside: avoid; }}
    figure.academic-figure img {{ max-width: 100%; height: auto; display: block; margin: 0 auto 0.40em auto; }}
    figure.academic-figure figcaption {{ font-size: 8.7pt; line-height: 1.33; text-align: justify; padding: 0 0.12in; }}
    ul, ol {{ margin: 0.25em 0 0.65em 0; padding-left: 1.45em; }}
    li {{ margin-bottom: 0.24em; text-align: justify; }}
    """
    return f"<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'><style>{css}</style></head><body>{''.join(body_parts)}</body></html>"


def _find_chrome_binary() -> str | None:
    patterns = [
        str(Path.home() / ".cache" / "puppeteer" / "**" / "chrome-headless-shell"),
        str(Path.home() / ".cache" / "puppeteer" / "**" / "chrome"),
        "/usr/bin/google-chrome",
        "/usr/bin/chromium",
        "/usr/bin/chromium-browser",
    ]
    for pat in patterns:
        hits = sorted(glob.glob(pat, recursive=True))
        if hits:
            return hits[-1]
    return None


def compile_pdf(
    md_path: Path,
    bib_path: Path,
    figures_dir: Path,
    out_pdf: Path,
    zenodo_doi: str,
    ssrn_id: str,
) -> None:
    chrome = _find_chrome_binary()
    if not chrome:
        raise FileNotFoundError("Headless Chromium / chrome-headless-shell not found on system.")
    md_text = md_path.read_text(encoding="utf-8")
    bib_entries = parse_bibtex_entries(bib_path)
    html_str = markdown_to_academic_html(md_text, md_path.parent, figures_dir, bib_entries, zenodo_doi, ssrn_id)

    # Zero raw Markdown, LaTeX math, or raw @citekey leakage check
    body_only = re.sub(r"<style>.*?</style>", "", html_str, flags=re.S)
    body_no_code = re.sub(r"<code\b[^>]*>.*?</code>", "", body_only, flags=re.S)
    plain = re.sub(r"<[^>]+>", "", body_only)
    plain_no_code = re.sub(r"<[^>]+>", "", body_no_code)
    if "**" in plain or "```" in plain:
        raise ValueError("Detected raw Markdown syntax leakage in HTML compilation output.")
    if "$" in plain_no_code:
        raise ValueError("Detected raw LaTeX math ($) leakage in HTML compilation output.")
    raw_cites = re.findall(r"(?<![A-Za-z0-9_.])@[A-Za-z0-9_:-]+", plain_no_code)
    if raw_cites:
        raise ValueError(f"Detected unresolved @citekey leakage in HTML compilation output: {raw_cites[:5]}")

    with tempfile.NamedTemporaryFile("w", suffix=".html", encoding="utf-8", delete=False) as tf:
        tf.write(html_str)
        tmp_html = Path(tf.name)
    try:
        out_pdf.parent.mkdir(parents=True, exist_ok=True)
        cmd_pages = [
            chrome,
            "--headless=new",
            "--disable-gpu",
            "--no-sandbox",
            f"--print-to-pdf={out_pdf}",
            tmp_html.as_uri(),
        ]
        proc = subprocess.run(cmd_pages, capture_output=True, text=True, check=False, timeout=90)
        if proc.returncode != 0 or not out_pdf.exists():
            raise RuntimeError(f"Chrome PDF build failed ({proc.returncode}): {proc.stderr[:200]}")
    finally:
        tmp_html.unlink(missing_ok=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate 300-DPI 181-repo figures & Classic Academic SSRN PDF.")
    parser.add_argument("--figures-only", action="store_true", help="Only render publication PNG figures.")
    parser.add_argument("--compile-pdf", action="store_true", help="Compile the Classic Academic Working-Paper PDF.")
    parser.add_argument("--zenodo-doi", default="", help="Published Zenodo DOI to stamp into SSRN PDF footer/cover.")
    parser.add_argument("--ssrn-id", default="", help="Optional SSRN Abstract ID for Gate 7E back-stamping.")
    parser.add_argument("--out-pdf", default="", help="Optional custom output PDF path.")
    parser.add_argument("--results-dir", default="", help="Optional override for replication/results directory.")
    parser.add_argument("--figures-dir", default="", help="Optional override for paper/figures output directory.")
    parser.add_argument("--md-source", default="", help="Optional override for paper/manuscript.md path.")
    parser.add_argument("--bib-source", default="", help="Optional override for paper/references.bib path.")
    args = parser.parse_args()

    results_dir = Path(args.results_dir) if args.results_dir else RESULTS_DIR
    figures_dir = Path(args.figures_dir) if args.figures_dir else FIGURES_DIR
    md_source = Path(args.md_source) if args.md_source else MD_SOURCE
    bib_source = Path(args.bib_source) if args.bib_source else BIB_SOURCE

    setup_pub_rc()
    figures_dir.mkdir(parents=True, exist_ok=True)
    builders: list[tuple[Path, Callable[[Path, Path], None]]] = [
        (figures_dir / FIGURE_FILENAMES[0], build_figure_1),
        (figures_dir / FIGURE_FILENAMES[1], build_figure_2),
        (figures_dir / FIGURE_FILENAMES[2], build_figure_3),
        (figures_dir / FIGURE_FILENAMES[3], build_figure_4),
    ]
    for fpath, fn in builders:
        fn(fpath, results_dir)
        print(f"[OK] Generated 300-DPI figure: {fpath}")

    if args.figures_only or (not args.compile_pdf and not args.zenodo_doi and not args.ssrn_id and not args.out_pdf):
        print(
            "[READY] All 4 publication figures ready; pass --compile-pdf or "
            "--zenodo-doi 10.5281/zenodo.<ID> [--ssrn-id <ID>] when ready to compile SSRN PDF."
        )
        return

    out_pdf = Path(args.out_pdf) if args.out_pdf else DEFAULT_PDF
    compile_pdf(md_source, bib_source, figures_dir, out_pdf, args.zenodo_doi.strip(), args.ssrn_id.strip())
    print(f"[OK] Compiled Classic Academic SSRN PDF ({out_pdf.stat().st_size:,} bytes): {out_pdf}")


if __name__ == "__main__":
    main()
