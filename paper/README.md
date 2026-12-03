---
title: "Working Paper & Publication Assets: Mirages of Language and Compiler Shields"
intent: "Registry of the 181-repo SSRN working paper source, 43-entry BibTeX bibliography, four 300-DPI Okabe-Ito publication figures, and Classic Academic SSRN PDF release checklist."
type: "reference"
status: "active"
last_updated: "2026-12-02"
---

# Mirages of Language and Compiler Shields: Working Paper & Assets

- **[`manuscript.md`](manuscript.md)** + **[`references.bib`](references.bib)** — Canonical Markdown manuscript paired 1:1 with `43`-entry BibTeX (*"Mirages of Language and Compiler Shields: Polyglot Failure Physics, Monorepo Scale, and AI Coding-Agent Reliability"*), formatted for Classic Academic Working-Paper Typesetting (STIX serif SSRN PDF compilation).
- **[`ssrn_and_zenodo_submission_guide.md`](ssrn_and_zenodo_submission_guide.md)** — Release workflow to reserve/publish the Zenodo DOI (`Pending Zenodo Deposit (to be stamped at Gate 7B)`), compile the final SSRN working-paper PDF (`python3 replication/scripts/02_generate_figures_and_pdf.py --zenodo-doi 10.5281/zenodo.<ZENODO_ID>`), verify clean-room Mode B reproducibility, and submit to SSRN.

## Publication Figures (`figures/`)

- [`figures/fig1_polyglot_parity_and_monorepo_scale.png`](figures/fig1_polyglot_parity_and_monorepo_scale.png) — *Figure 1: Within-Repo Polyglot Parity (`RQ1`) and Java Monorepo-Scale Concentration (`m06`)*
- [`figures/fig2_bugfix_mechanisms_and_blame_calibration.png`](figures/fig2_bugfix_mechanisms_and_blame_calibration.png) — *Figure 2: Bugfix Failure-Mode Divergence (`N = 4,719` / `4,642` Clean) and Bounded Line-Level `git blame` Calibration (`N = 240`, `110` Repos)*
- [`figures/fig3_compiler_shield_selection_mirage.png`](figures/fig3_compiler_shield_selection_mirage.png) — *Figure 3: The Compiler-Shield Selection Mirage (`G = 44` Expanded Java Clusters + `6`-Switcher DiD, `RQ3`)*
- [`figures/fig4_agenticflict_and_review_rework.png`](figures/fig4_agenticflict_and_review_rework.png) — *Figure 4: Global `AgenticFlict` Merge-Conflict Tax (`4,708` Repos / `12,564` PRs) and Actionable Verification Levers (`RQ4`)*
