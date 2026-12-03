---
title: "Empirical Study Design & Confounder Control Protocol: Scope A Final Freeze"
intent: "Specifies the frozen Gate 5A->5B final protocol for Scope A (181-repo SSRN Working-Paper Preprint), detailing multi-corpus MSR/SZZ triangulation, BareGit_SameWindow_Human pairing and validation, Lin-Wei clustered SEs and t_(G-1) inference across 169 BH-FDR hypotheses, strict separation of confirmatory m00-m05 from post-hoc m06 analyses, and explicit disclosure of the two minor Scope A caveats."
type: "study-protocol"
status: "frozen"
skills_applied:
  - "empirical-methodologist"
  - "skeptic-architect"
last_updated: "2026-12-02"
---

# Gate 5 Empirical Study Design & Protocol (`polyglot-modernization` — Scope A Final Freeze)

## Gate 5A -> 5B Final Freeze Lock (Scope A — `181`-Repo SSRN Preprint, `2026-12-02`)

All three **Mandatory Freeze Gate (`5A -> 5B`)** criteria (Gate 5A -> 5B Protocol) are verified and locked at `status: "frozen"` for **Scope A (`181`-repo SSRN Working-Paper Preprint + Zenodo Mode-B Replication Package, bifurcated from Scope B)**:
1. **Signal Stability (`>= 3` Independent Triangulation Axes — `Rule 7.1`):** Core mechanisms hold across `5` independent on-disk corpora (`AIDev`, local bare-git SZZ/diffs across `181 / 181` clones, `AgenticPRs`, `AgenticFlict` across `4,708` repos, and `CodAGE`/`SWE-PolyBench`), corroborated by `97 / 97` automated integrity checks (`test_polyglot_integrity.py`, `0` failed) and `verify_empirical_integrity.py` Checks 1 & 2 (`0` anti-fabrication violations; `13 / 13` conserved topic attrition stages).
2. **RQ, Cohort & Inference Closure:** `RQ1`–`RQ4`, Clean Primary Cohort hygiene (`20,914` clean PRs / `23,104` raw ledger rows: `1` censored excluded, `1,946` non-source `src_files_count == 0` excluded, `186` human-baseline bots excluded, `57` docs/tutorial repo PRs excluded), `BareGit_SameWindow_Human` pairing (`801` added Java human PRs across `23` repos with zero agent overlap and zero bot leaks), Lin–Wei (1989) repository-clustered sandwich SEs with $G/(G-1)$ finite-cluster scaling and $t_{G-1}$ inference, and Benjamini-Hochberg FDR across **`169`** hypotheses (`37` `q < 0.05`, `34` `q < 0.01`) are permanently locked.
3. **Strict Confirmatory (`m00`–`m05`) vs. Post-Hoc / Exploratory (`m06`) Separation (Protocol Separation):**
   - **Confirmatory Primary Execution (`m00`–`m05`):** Paired intra-repository Mantel-Haenszel (`min >= 1` and `min >= 3`), `repo_id` Fixed-Effects Logistic Regressions (`Java`, `C#`, `Go`, `Rust`, `Pooled_Target`, `ManagedOO_Shield_Interaction`), Repo-Stratified & Between-Within Mundlak Cox PH models, `m01` `HEAD` shield fingerprinting (`181/181`), `m03` bugfix mechanism classification (`4,719` unfiltered / `4,642` clean), `m03b` round-robin `N = 240` line-level `git blame` (`110` repos), `m04` `AgenticPRs` clean FE Logit (`n = 16,214, G = 60`), `AIDev` post-review force-push FE Logit (`n = 2,437, G = 88`), and global `AgenticFlict` clustered logit (`4,708` repos / `12,564` PRs).
   - **Explicitly Tagged Post-Hoc / Exploratory Findings (`m06`):** Leave-one-repo-out sensitivity (`hmislk/hmis`, `birdnet-go`, `mise`, `oxc`), expanded Java architectural stratification (`Enterprise_DI_Or_LargeMonorepo`, `Compact_Library_NoDI`, `Framework_DI_Only`, `No_Framework_DI_Only`), **Leave-Top-3-Monorepo-Out (`Excl_hmislk_Top3`: `StarRocks`, `DataHub`, `Camunda`)**, **`HumanOnly_BareGitShift` provenance validation (`11` dual-source repos, `Cox is_baregit_human HR = 0.978`)**, maturity-controlled shield-collapse component Cox models (`CoxPH_Java_ExclHmis_Enterprise_DI_Expanded`, `n = 3,360, cl = 44`; `CoxPH_ManagedOO_ExclHmis_ComponentFlags_Expanded`, `n = 5,054, cl = 71`), supplementary **`6`-switcher longitudinal DiD** (`within_switcher` and `twoway_did`), and the `N = 30` **`Other_Java`** non-`hmislk` line-blame sensitivity (`21` repos). Every `m06` result MUST be labeled **Post-Hoc / Exploratory** in the manuscript.

---

## 1. Multi-Corpus Triangulation Architecture (`Rule 7.1` — 5 Empirical Sources, Three Scales)

All measurements operate **100% locally (`0` GitHub API keys, `0` paid LLM APIs, `0` synthetic fabrication under `Rule 9`)** across five complementary corpora plus **`181 / 181`** Tier-2 anonymous bare-git clones (`git clone --bare --filter=blob:none`, SHA-verified in `tier2_polyglot_repo_roster.csv`):

| Source Corpus / Clone Pool | Verified Scope A Scale (`2026-12-02` Freeze) | Role in Track 2 Triangulation |
| :--- | :--- | :--- |
| **1. `AIDev` (`pull_request`, `human_pull_request`, `repository`, `aidev_all_repo`)** | Paired across `28` Java, `25` C#, `27` Go, and `28` Rust shared repos (`23,104` raw / `20,914` clean PRs / `8,783` target-language PRs across `181` clones; `57` cloned Java repos covering `48` AIDev curated merged-agent Java repos) | Paired intra-repository `Coding_Agent` vs. `Human_Engineer` 14d/30d SZZ parity (`RQ1`), post-review force-push rework (`n = 2,437, G = 88`), & Cox PH survival (`m02`/`m05`/`m06`). |
| **2. Local Bare-Git Clones (`181` Tier-2 `HEAD` Trees, `801` `BareGit_SameWindow_Human` PRs & `4,719` Diffs)** | `181 / 181` `HEAD` build configs fingerprinted (`m01`; `51` `Managed_OO` `High_Shield`, `10` Java `ArchUnit`); `801` same-window human Java PRs added across `23` repos (`m02`); `4,719` unfiltered (`4,642` clean) bugfix diffs (`m03`); `N = 240` (`110` repos) + `N = 30` (`21` repos) line-blame audits (`m03b`/`m06`) | Build-config compiler/ArchUnit shield taxonomy (`G-03`), longitudinal shield-adoption timeline (`248` rows, `6` target-4 switchers), failure mechanism mining (`G-04`), and `±5`-line co-churn calibration. |
| **3. `AgenticPRs` (`pr_test_quality.parquet`, `49,042` rows)** | **`16,236`** matched `AgenticPRs x SZZ` u30 PRs (**`16,214`** in clean FE Logit `G = 60`; `Cold_Clean n = 6,409, G = 58`; `Target4_Clean n = 5,334, G = 28`) | Tests `adapted` vs. substantive assertion density (`assert_ge6`) under repository FEs & hotspot controls (`RQ4` / `G-05`). |
| **4. `AgenticFlict` (Global Merge Conflicts)** | **`4,708` repositories / `12,564` PRs** (`6,195` `Managed_OO` vs. `6,369` `Compiled_Systems`) | Quantifies upfront `40.87%` vs. `22.13%` (`OR = 2.322, p = 1.06e-05`) concurrent cross-file conflict coordination cost (`RQ4`). |
| **5. `CodAGE` (`10,000` sample / `248,641` corpus) & `SWE-PolyBench` (`2,110` instances)** | Cross-ecosystem benchmark alignment (`m02`/`m04`/`m05`) | External validation of multi-language PR roster enrichment and cross-ecosystem difficulty. |

---

## 2. Cohort Hygiene, `BareGit_SameWindow_Human` Pairing & Blame Protocol (`Rules 7.2–7.3`)

1. **Clean Primary Cohort Hygiene (`m05` / `results/attrition_summary.json`):**
   - `23,104` raw ledger rows -> `-1` censored (`uncensored_30d == 0`) -> `23,103` u30 PRs (`0.0 < days_to_first_szz_fix <= 30.0`, `u14 >= u30 >= u60 >= u90`, `szz_14 <= szz_30`).
   - `-1,946` non-source / test-only PRs (`src_files_count == 0`) -> `21,157`.
   - `-186` automated bot accounts in the human baseline (`is_bot_baseline == 1`, `[bot]`, `maestro`, `dependabot`) -> `20,971`.
   - `-57` non-application docs/tutorial repo PRs (`dotnet-api-docs`, `generative-ai-for-beginners-dotnet`) -> **`20,914` Clean Primary PRs** -> **`8,783` Clean Target-Language PRs** (`8,677` inside paired shared repos evaluated by Stratified Cox PH).
2. **Validated `BareGit_SameWindow_Human` Pairing (`m02` & `m06`):** To achieve a near-complete Java curated census without GitHub API keys, `m02` scanned `5,023` non-agent, non-bot same-window first-parent human merge commits across `23` Java repositories lacking corpus human baselines and ingested **`801`** verified `BareGit_SameWindow_Human` PRs (enforcing zero PR-key overlap with `Coding_Agent` and zero bot author leaks). On `11` dual-source Java repositories hosting both `OriginalCorpus_Human` and `BareGit_SameWindow_Human` PRs (`CoxPH_Java_ExclHmis_HumanOnly_BareGitShift`, `n = 498, cl = 10`), `is_baregit_human` yields **`HR = 0.978 [0.881, 1.086], p = 0.677`** (`OR_MH = 0.924, p = 0.857`), confirming zero measurement shift.
3. **Revert-Safe Commit Linking (`m02`) & Round-Robin Bounded Line-Level `git blame` (`m03b` / `m06`):** Excludes self-reverted/backout false positives via `--diff-merges=first-parent`. `m03b` samples `240` PRs (`30` per `language x origin` cell) via SHA-256 round-robin repository balancing across **`110` unique repositories** (eliminating single-repo saturation in `Java::Coding_Agent`), plus `30` `Other_Java::Coding_Agent` PRs across `21` non-`hmislk` Java repos (`m06`), evaluated via `git blame --first-parent --since=<merged_dt - 14d> -p -L <q_lo>,<q_hi> <fix_sha>^ -- <filepath>`.

---

## 3. Confounder Models, Clustered Inference & Multiple-Testing Control

1. **Matched Intra-Repo Stratification (`mantel_haenszel_2x2`):** Robins-Breslow-Greenland `95%` CIs and CMH $\chi^2$ $p$-values within identical `repo_full_name` (`OR_MH`, `min >= 1` primary and `min >= 3` sensitivity).
2. **Lin–Wei Clustered Fixed-Effects Logistic & Cox PH Regressions (`stats_helpers.py`):**
   - Every FE Logit (`repo_id` fixed effects) and Cox PH model (both repo-stratified $h_{0,r}(t)$ and Between-Within Mundlak hybrid models) computes **Lin–Wei (1989) repository-clustered sandwich variance** with small-sample $G/(G-1)$ finite-cluster adjustment and reports both cluster $z$-test $p$-values and conservative **$t_{G-1}$ degrees-of-freedom $p$-values**.
   - Controls simultaneously for `log_churn`, `log1p_files_changed`, `log1p_pre_pr_30d_hotspot_fixes`, `has_test_files`, `log1p_cross_package_touch_count`, `log1p_pre_pr_90d_distinct_authors`, agent-family dummies (`is_codex`, `is_copilot`, `is_devin`, `is_cursor`, `is_claude_code`), calendar quarter dummies (`q_2025Q2`–`q_2026Q1`), and (in expanded cross-repo Cox models) **`log_repo_age_days`** alongside individual shield flags (`has_strict_warnings_i`, `has_arch_fitness_i`, `has_nullable_enable_i`, `has_static_analyzer_i`).
3. **Multiple-Testing Control (`bh_fdr`):** Benjamini-Hochberg FDR across **`169`** confirmatory hypotheses in `m05` (`37` `q < 0.05`, `34` `q < 0.01`), alongside separate FDR tracking across `m06` post-hoc contrasts.
4. **Automated Integrity Gate (`test_polyglot_integrity.py` & `verify_empirical_integrity.py`):**
   - `tests/test_polyglot_integrity.py`: **`97 / 97 PASS`** (`0` failed; verifies `40` conserved stages, zero agent/BareGit overlap, zero bot leaks, `G-01`–`G-05` closure, clean Markdown synthesis rendering, and static anti-fabrication compatibility).
   - `scripts/01_challenge_track2_replication.py` verifies `0` static anti-fabrication violations, `13 / 13` conserved attrition stages in `results/attrition_summary.json`, and 100% manuscript-to-ledger parity.

---

## 4. Threats to Validity, Mitigations & Explicitly Disclosed Scope A Caveats

| Threat Category | Concrete Risk | Scope A Engineered Control / Explicit Disclosure |
| :--- | :--- | :--- |
| **Construct Validity (File-Level SZZ Co-Churn)** | High-churn files attract unrelated bugfixes within 30 days. | Round-robin bounded `git blame` (`N = 240` across `110` repos: `30.83%` strict, `42.50%` ±5-line, `57.50%` file-only FP; plus `N = 30` `Other_Java` across `21` repos: `26.67%` ±5-line vs. `23.33%` Java Human, `p = 0.766`). |
| **Construct Validity — Disclosed Caveat #1 (Polyglot Submodule Shield Attribution)** | Multi-language monorepos may host strict build/analyzer configs in non-Java subtrees. | **Explicitly disclosed:** `microsoft/typespec` and `valkey-io/valkey-glide` receive repository-wide `Tier 3` strict/static-analyzer flags across TypeScript/Rust/Java subtrees in `m01`. Language-scoped submodule attribution is delegated to Scope B. |
| **Internal Validity (Outlier & Selection Confounding)** | Unpaired Tier-1 repositories (`hmislk/hmis`, `jdereg/java-util`, `jdereg/json-io`) and mature-team selection create naive cross-sectional illusions. | Mandatory LOO sensitivity (`hmislk/hmis`, Top-3 monorepos `StarRocks`/`DataHub`/`Camunda`), `BareGit_SameWindow_Human` validation (`HR = 0.978`), maturity controls (`log_repo_age_days`, `log_pre_pr_90d_authors`), and `6`-switcher longitudinal DiD (`HR = 0.943` / `1.110`). |
| **Statistical Conclusion Validity — Disclosed Caveat #2 (Non-Top-3 Java Paired Power)** | Excluding `hmislk/hmis` + Top-3 enterprise monorepos reduces paired Java agent volume. | **Explicitly disclosed:** `Java_Excl_hmislk_Top3` (`24` paired repos, `Cox n = 894, cl = 19`) contains `n_ag = 143` paired coding-agent PRs. Point estimates center cleanly on null parity (`Hu 34.98%` vs. `Ag 35.66%`, `FE OR = 0.980`, `Cox HR = 1.062 [0.820, 1.375]`), but `n_ag = 143` provides modest power against small (`< 20%`) hazard shifts. |
| **External Validity (Asymmetric Census Coverage Across Languages)** | Scope A covers `118.8%` of AIDev curated Java (`57` vs. `48` repos) vs. `20.5%`–`28.6%` of `C#`/`Go`/`Rust` (`30`/`31`/`30` cloned). | Explicitly framed as a **three-scale SSRN working-paper preprint** (`4,708` global repos + `181` bare clones + `110`-repo blame audit), with symmetric `~280`–`320`-repo `C#`/`Go`/`Rust` census expansion (`G >= 50`/language) handed off to **Scope B**. |
