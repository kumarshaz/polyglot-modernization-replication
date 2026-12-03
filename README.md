---
title: "Mirages of Language and Compiler Shields: Replication Package & Empirical Dataset"
intent: "Top-level overview, three-scale executive findings (181 clones, 4,708 AgenticFlict repos, 110-repo N=240 blame audit), AIDev >=100-star universe coverage table, two-directory map (paper/ and replication/), offline/recompute/Mode-B commands, and companion study separation."
type: "index"
status: "active"
last_updated: "2026-12-02"
---

# Mirages of Language and Compiler Shields: Polyglot Failure Physics, Monorepo Scale, and AI Coding-Agent Reliability

**Author:** Shashi Nath Kumar · **ORCID:** [`0009-0001-2864-4241`](https://orcid.org/0009-0001-2864-4241) · **Repository:** [`kumarshaz/polyglot-modernization-replication`](https://github.com/kumarshaz/polyglot-modernization-replication) · **Zenodo DOI:** `Pending Zenodo Deposit (to be stamped at Gate 7B)` · **Licenses:** Code [Apache-2.0](LICENSE) · Derived Datasets & Manuscript [CC-BY-4.0](LICENSE)

This repository contains the complete, de-leaked open-science replication package, derived enrichment ledgers, standalone statistical pipelines (`m00`–`m06`), 300-DPI Okabe-Ito publication figures, and Classic Academic LaTeX/Elsevier SSRN PDF compiler backing ***"Mirages of Language and Compiler Shields: Polyglot Failure Physics, Monorepo Scale, and AI Coding-Agent Reliability"*** (`paper/`). Every statistic computes deterministically from genuine public GitHub telemetry across three empirical scales—**`4,708` global `AgenticFlict` repositories (`12,564` PRs)**, **`181 / 181` cloned & `HEAD`-fingerprinted bare-git repositories** (**`23,104` raw / `20,914` clean primary calendar-uncensored 30-day PRs**; **`8,783` clean target-language PRs**; **`8,677` paired Cox PRs**; **`4,719` classified bugfix diffs** [`4,642` clean]; **`16,236` clean matched `AgenticPRs` test-quality evaluations**; **`2,437` clean reviewed `AIDev` rework PRs**), and a **`110`-repository `N = 240` round-robin bounded line-level `git blame` audit** (plus **`30` non-`hmislk/hmis` Java agent audits across `21` repos**)—with zero synthetic or mocked data.

---

## 1. Three-Scale Executive Key Findings

| Empirical Question & Finding | Scale (`N`) | Verified Effect & Significance | Canonical Artifacts |
| :--- | :--- | :--- | :--- |
| **`RQ1` — Pooled Parity, Monorepo Scale & Line-Blame Calibration** | `G = 105` FE / `G = 109` Cox (`8,677` target-4 paired PRs); `110`-repo `N = 240` + `30` `Other_Java` blame audits | **No universal language immunity:** Pooled FE Logit **`OR = 1.113` (`p = 0.556`)**, `agent_x_Managed_OO OR = 0.977` (`p = 0.924`), Stratified Cox **`HR = 0.938` (`p = 0.480`)**. Hotspot history (`OR = 3.168`, `p = 2.19e-54`) and cross-package touch (`OR = 1.399`, `p = 0.0037`) dominate. Post-hoc `m06` shows Java's excess (`FE OR = 1.421`, `Cox HR = 1.230`) concentrates in `Enterprise_DI_Or_LargeMonorepo` (`Cox HR = 1.236`, `p = 0.0045`—`StarRocks`, `DataHub`, `Camunda`) and disappears across the remaining `24` paired Java repos (**`FE OR = 0.980`, `p = 0.927`; `Cox HR = 1.062`, `p = 0.649`**). Line blame: **`30.83%`** strict / **`42.50%`** ±5L / **`57.50%`** file-only FP (`p >= 0.100`). | [`polyglot_fixed_effects_regression_log.csv`](replication/results/data_tables/polyglot_fixed_effects_regression_log.csv) · [`polyglot_sensitivity_leave_one_out.csv`](replication/results/data_tables/polyglot_sensitivity_leave_one_out.csv) · [`polyglot_line_blame_calibration_ledger.csv`](replication/results/data_tables/polyglot_line_blame_calibration_ledger.csv) |
| **`RQ2` — Symmetric DI/ORM Wiring vs. Systems Concurrency Drift** | `4,719 / 4,719` (`100%`) bugfix diffs (`4,642` clean; `4,094` excl. `hmislk/hmis`) | Excl. `hmislk/hmis`, `Managed_OO` suffers `3.0x` more `Framework_DI_ORM_Config` fixes (`11.92%` vs. `3.96%`), yet inside Java this wiring share is **symmetric** between agents (`11.16%`) and humans (`11.18%`), while Java agents incur elevated `Pure_Domain_Logic` rework (`44.89%` vs. `31.62%`) and Rust agents shift **`35.51%`** into `Concurrency_Async_Lifetime` (vs. `22.92%` humans). | [`polyglot_bugfix_mechanisms_ledger.csv`](replication/results/data_tables/polyglot_bugfix_mechanisms_ledger.csv) · [`polyglot_bugfix_mechanisms_summary.json`](replication/results/polyglot_bugfix_mechanisms_summary.json) |
| **`RQ3` — The Compiler-Shield Selection Mirage** | `44` expanded Java clusters (`n = 3,360`, excl. `hmislk`); `71` `Managed_OO` clusters; `6`-switcher longitudinal DiD | Java's raw `-45.32 pp` shield gap (`87.73%` vs. `42.41%`) **collapses to null** under maturity controls: **`-Werror HR = 0.9946`**, **`ArchUnit HR = 1.1359`**, **`NullAway HR = 0.8616`**, **`StaticAnalyzer HR = 0.8671`** (all `p >= 0.233`), explained by **`log_repo_age_days` (`HR = 0.6531`, `p = 0.00037`)** and **`log_pre_pr_90d_authors` (`HR = 0.8071`, `p = 0.035`)**—corroborated by `6`-switcher DiD (`within_switcher HR = 0.943`, `twoway_did HR = 1.110`). | [`polyglot_shield_component_cox_log.csv`](replication/results/data_tables/polyglot_shield_component_cox_log.csv) · [`polyglot_compiler_shields_ledger.csv`](replication/results/data_tables/polyglot_compiler_shields_ledger.csv) |
| **`RQ4` — `AgenticFlict` Tax, Assertion Density & Post-Review Rework** | `4,708` `AgenticFlict` repos (`12,564` PRs); `16,214` `AgenticPRs` (`G = 60`); `2,437` `AIDev` (`G = 88`) | `Compiled_Systems` incur `2.32x` higher merge conflicts (`40.87%` vs. `22.13%`, **`OR = 2.322`, `p = 1.06e-05`**). In clean `AgenticPRs`, `adapted` alone is null (`OR = 0.982`), while **`assert_ge6`** cuts escape (`OR = 0.872`, `p = 0.0236`). **Post-review force-push rework** halves 30d SZZ (**`OR = 0.555`, `p = 0.0293`**; Cold Files **`OR = 0.291`, `p = 0.0026`**). | [`polyglot_test_quality_szz_ledger.csv`](replication/results/data_tables/polyglot_test_quality_szz_ledger.csv) · [`polyglot_forcepush_agenticflict_ledger.csv`](replication/results/data_tables/polyglot_forcepush_agenticflict_ledger.csv) |

---

## 2. `AIDev` Curated (`>= 100`-Star) Universe Census Coverage (`181`-Repo Scope A)

| Target Language | `AIDev` Curated (`>= 100`★) Merged-Agent Repos | `AIDev` Merged Agent PRs | Scope A Cloned Bare-Git Repos | Coverage & Archival Scope Partition |
| :--- | :---: | :---: | :---: | :--- |
| **Java** | `48` | `1,006` | **`57`** | **Near-complete census (`118.8%` incl. `hmislk/hmis` Linguist override + pinned enterprise/AgenticPRs Java)** — locked in Scope A (paired `28` shared repos via validated `BareGit_SameWindow_Human` pairing: `+801` human PRs across `23` repos, `HR = 0.978`, `p = 0.677`). |
| **C#** | `140` | `1,146` | **`30`** | Stratified high-volume sample (`21.4%`; `25` paired repos) — symmetric `G >= 50` census expansion partitioned into Scope B. |
| **Go** | `151` | `8,361` | **`31`** | Stratified high-volume sample (`20.5%`; `27` paired repos) — symmetric `G >= 50` census expansion partitioned into Scope B. |
| **Rust** | `105` | `692` | **`30`** | Stratified high-volume sample (`28.6%`; `28` paired repos) — symmetric `G >= 50` census expansion partitioned into Scope B. |
| *Other (`AgenticPRs` TQ)* | — | — | `33` | `19` TypeScript, `8` Python, `1` each Dart/Elixir/PHP/Ruby/Swift/Zig (`181 / 181` total bare clones). |

---

## 3. Repository Map (`paper/` and `replication/`)

```text
polyglot-modernization-replication/
├── paper/                                  # SSRN Working Paper, BibTeX & Publication Figures
│   ├── manuscript.md                       # Canonical Markdown manuscript paired 1:1 with references.bib
│   ├── references.bib                      # Complete BibTeX bibliography (43 entries)
│   ├── ssrn_and_zenodo_submission_guide.md # Gate 7B/7C/7E Zenodo & SSRN release runbook
│   └── figures/                            # Four 300-DPI Okabe-Ito publication PNG figures
└── replication/                            # Standalone Verification, Mode B Hydration & Empirical Pipeline
    ├── run_replication.py                  # 1-command offline & --recompute verification runner
    ├── DATASETS.md                         # Upstream persistent DOIs/HF links & schema dictionary
    ├── datasets_manifest.toml              # Declarative Mode B SHA-256 & byte-size manifest
    ├── study_protocol.md                   # Frozen Gate 5A->5B empirical study protocol & caveats
    ├── adhoc_exploratory_scripts_and_provenance.md # Rule 6 discovery & attrition provenance ledger
    ├── logs/                               # Sanitized 181-repo execution & 97/97 test transcript
    ├── scripts/                            # Mode B dataset cloner (00), challenge harness (01), PDF builder (02), archiver
    ├── pipeline/                           # Standalone m00–m06 pipeline + 97-check integrity test suite
    └── results/                            # 8 JSON summaries, attrition_summary.json, report, 16 CSVs & SHA-256 manifest
```

---

## 4. Quickstart: Offline Verification, Deterministic `--recompute`, Mode B & SSRN PDF

```bash
# 1. Create virtual environment & install requirements
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 2. Offline Verification (< 5s; verifies all canonical SHA-256 artifacts,
#    recomputes core RQ1-RQ4 effects, checks AST zero-fabrication & zero-leakage)
python3 replication/run_replication.py --write-report

# 3. Deterministic Statistical Recompute (re-runs m05, m06, 97/97 integrity suite & challenge harness;
#    asserts bit-for-bit SHA-256 identity across statistical CSV outputs)
python3 replication/run_replication.py --recompute --write-report

# 4. Optional Mode B Full Raw Hydration (downloads missing DS-01..DS-06 corpora from Zenodo/HF,
#    verifies exact 64-char SHA-256 digests, and clones all 181 bare git repos anonymously)
python3 replication/scripts/00_fetch_datasets.py --verify-only
python3 replication/scripts/00_fetch_datasets.py --download-corpora
python3 replication/scripts/00_fetch_datasets.py --only-clones --max-repos 181
python3 replication/scripts/00_fetch_datasets.py --all

# 5. Render 300-DPI figures (and compile Classic Academic SSRN PDF once Zenodo DOI is minted)
python3 replication/scripts/02_generate_figures_and_pdf.py --figures-only
python3 replication/scripts/02_generate_figures_and_pdf.py --zenodo-doi 10.5281/zenodo.<ZENODO_ID>
```

---

## 5. Companion Publications & Attribution

- **Companion Study 1 (Pull-Request Review Order & Advisory Bots):** S. N. Kumar, *"Reviewing After the Bot: How AI-First Pull-Request Feedback Suppresses Human Scrutiny Without Reducing Escaped Defects,"* SSRN Working Paper [`7766039`](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=7766039), Zenodo DOI [`10.5281/zenodo.24641064`](https://doi.org/10.5281/zenodo.24641064) (Nov. 2026).
- **Companion Study 2 (Practitioner Review Fatigue Myths):** S. N. Kumar, *"Five Viral Myths of AI Code Review Fatigue—Tested Against 130,000+ Production Pull Requests,"* SSRN Working Paper [`7742641`](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=7742641), Zenodo DOI [`10.5281/zenodo.24452362`](https://doi.org/10.5281/zenodo.24452362) (Nov. 2026).
- **Attribution & AI Disclosure:** Authored and verified by Shashi Nath Kumar (`ORCID: 0009-0001-2864-4241`). AI tooling assisted under human supervision strictly for script modularization, statistical audit cross-checking, figure formatting, and copy-editing; zero fabricated or synthetic data exist anywhere in this archive.
