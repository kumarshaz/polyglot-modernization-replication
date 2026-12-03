---
title: "Dataset Inventory, Upstream Provenance & Derived Enrichment Schemas"
intent: "Documents upstream persistent identifiers, zero-redistribution legal hygiene, exact sample boundaries (23,104 raw / 20,914 clean primary u30 PRs across 181 bare clones, 4,708 global AgenticFlict repos, and 110-repo N=240 line-blame audits), and checked-in CSV ledger schemas."
type: "reference"
status: "active"
skills_applied:
  - "empirical-methodologist"
last_updated: "2026-12-02"
---

# Dataset Inventory, Upstream Provenance & Enrichment Schemas

All findings in this archive derive from real public GitHub telemetry across three empirical scales—**`4,708` global `AgenticFlict` repositories (`12,564` PRs)**, **`181 / 181` cloned & `HEAD`-fingerprinted bare-git repositories** (**`23,104` raw / `20,914` clean primary calendar-uncensored-30d PRs**; **`8,783` clean target-language PRs**; **`8,677` paired Cox PRs**; **`+801` validated `BareGit_SameWindow_Human` Java PRs across `23` repos**; **`4,719` locally classified target-language bugfix diffs** [`4,642` clean]; **`16,236` clean matched `AgenticPRs` test-quality evaluations** [`16,214` in `G = 60` FE Logit]; **`2,437` clean reviewed `AIDev` rework PRs** [`G = 88`]), and **`240` bounded line-level `git blame` audits across `110` unique repos** (plus **`30` non-`hmislk/hmis` Java agent audits across `21` repos**) — with zero synthetic data and zero GitHub/LLM API keys.

## 1. Zero Upstream Redistribution

Raw upstream Parquet/CSV bundles and `.git` bare repositories are **never redistributed**. Instead, [`results/data_tables/`](results/data_tables/) exports derived enrichment ledgers keyed cleanly by `(repo_full_name, pr_number, merge_commit_sha, first_szz_fix_sha)` alongside [`datasets_manifest.toml`](datasets_manifest.toml) and [`scripts/00_fetch_datasets.py`](scripts/00_fetch_datasets.py):

| Upstream Public Corpus | Persistent Source / DOI | Analytical Role in Scope A (`181`-Repo Freeze) |
| :--- | :--- | :--- |
| **`AIDev`** (Li, Zhang, & Hassan, MSR '26) | Zenodo [`10.5281/zenodo.16899501`](https://doi.org/10.5281/zenodo.16899501) · HF `hao-li/AIDev` | Paired `Coding_Agent` vs. `Human_Engineer` PR cohorts across `Java` (`57` clones / `28` paired), `C#` (`30` / `25` paired), `Go` (`31` / `27` paired), and `Rust` (`30` / `28` paired) shared repos, plus post-review force-push rework (`2,437` PRs, `G = 88`). |
| **`BareGit_SameWindow_Human`** (`m02` local git extraction) | Anonymous GitHub HTTPS bare clones (`--bare --filter=blob:none`) | Mined `5,023` non-agent non-bot merge candidates across `23` Java repos lacking corpus human baselines, ingesting **`801`** verified human PRs (`0` agent overlap, `0` bot leaks; validated via `HumanOnly_BareGitShift` `Cox HR = 0.978, p = 0.677`). |
| **`GitHub-Agentic-PR-Dataset`** (Abujadallah et al., 2026) | HF `mabujadallah/GitHub-Agentic-PR-Dataset` (`pr_test_quality.parquet`, `49,042` rows) | Clean matched `AgenticPRs x SZZ` cohort (**`16,236` PRs** after excluding `1,798` `src_files_count == 0` artifacts; `n = 16,214, G = 60` FE Logit) evaluating AST `adapted` tests vs. `assert_ge6`. |
| **`AgenticFlict`** (Ogenrwot & Businge, AIware '26) | Zenodo [`10.5281/zenodo.15783294`](https://doi.org/10.5281/zenodo.15783294) · `arXiv:2604.03551` | Quantifies **`12,564`** language-classified conflict rates across **`4,708` repositories** (`22.13%` `Managed_OO` vs. `40.87%` `Compiled_Systems`, `OR = 2.322`). |
| **`SWE-PolyBench`** (Rashid et al., 2025) & **`CodAGE`** | HF `AmazonScience/SWE-PolyBench` (`arXiv:2504.08703`) | Cross-ecosystem benchmark alignment (`2,110` + `10,000` sample / `248,641` corpus) confirming pre-merge complexity and rework variance. |
