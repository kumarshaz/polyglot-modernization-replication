---
title: "Mirages of Language and Compiler Shields: Polyglot Failure Physics, Monorepo Scale, and AI Coding-Agent Reliability"
intent: "Canonical Markdown manuscript paired 1:1 with references.bib for Scope A SSRN Working-Paper Preprint and Zenodo Mode-B Replication Package, synthesizing the locked 181-repo + 4,708-global-repo + 110-repo blame audit empirical findings across RQ1-RQ4 and post-hoc m06 Java stratification."
type: "manuscript-draft"
status: "active"
bibliography: "references.bib"
doi: ""
zenodo_doi: ""
skills_applied:
  - "manuscript-drafter"
  - "empirical-methodologist"
  - "skeptic-architect"
  - "plagiarism-auditor"
  - "write-like-shashi"
last_updated: "2026-12-02"
---

# Mirages of Language and Compiler Shields: Polyglot Failure Physics, Monorepo Scale, and AI Coding-Agent Reliability

**Author:** Shashi Nath Kumar, Independent Researcher ([ORCID: `0009-0001-2864-4241`](https://orcid.org/0009-0001-2864-4241))  
**Date:** December 2, 2026  
**Replication Package & Dataset:** {{ZENODO_ARCHIVE_LINE}} · GitHub [`kumarshaz/polyglot-modernization-replication`](https://github.com/kumarshaz/polyglot-modernization-replication) (`181`-Repo Scope A SSRN Working-Paper Preprint; paired 1:1 with `references.bib`)  
**Companion Studies:** (1) S. N. Kumar, *"Reviewing After the Bot: How AI-First Pull-Request Feedback Suppresses Human Scrutiny Without Reducing Escaped Defects,"* SSRN Working Paper [`7766039`](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=7766039), Zenodo DOI [`10.5281/zenodo.24641064`](https://doi.org/10.5281/zenodo.24641064) (Nov. 2026) [@Kumar2026Track1]; (2) S. N. Kumar, *"Five Viral Myths of AI Code Review Fatigue—Tested Against 130,000+ Production Pull Requests,"* SSRN Working Paper [`7742641`](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=7742641), Zenodo DOI [`10.5281/zenodo.24452362`](https://doi.org/10.5281/zenodo.24452362) (Nov. 2026) [@Kumar2026Track3]  
**Keywords:** polyglot software modernization, AI coding agents, compiler shields, selection bias, architectural fitness functions, SZZ defect attribution, monorepo scale, dependency injection drift, Rust concurrency  
**JEL / Computing Classifications:** `C81`, `L86`, `O33` · ACM CCS: *Software and its engineering → Software architectures; Software evolution; Empirical software validation; Compilers*  
**Generative AI Disclosure:** During the preparation of this manuscript, AI coding and research-assistant tooling was used under direct human direction for repository-mining orchestration, multivariable verification scripts, and structural copy-editing. All statistical outputs, commit SHAs, bugfix diffs, and tables were independently audited against raw bare-git telemetry with zero synthetic or fabricated data; I reviewed, verified, and take full responsibility for all content.

---

## Abstract

Software leaders scaling autonomous coding agents across brownfield portfolios face two pervasive claims: first, that rewriting legacy Java and `.NET` (`Managed_OO`) services into Rust or Go (`Compiled_Systems`) eliminates post-merge agent defect escape; second, that turning on strict compiler and architecture guardrails (`-Werror`, `ArchUnit`, `NullAway`, static analyzers) in place cuts escaped defects by `45+` percentage points. Testing both claims across three empirical scales—**`4,708`** global `AgenticFlict` repositories (`12,564` pull requests), **`181`** locally cloned and `HEAD`-fingerprinted bare-git repositories (**`20,914`** clean primary PRs; **`8,783`** clean target-language PRs; **`4,719`** locally classified bugfix diffs; **`16,236`** clean matched `AgenticPRs` test-quality evaluations), and a **`110`-repository `N = 240`** round-robin line-level `git blame` audit—I refute both claims and expose the structural forces actually governing agent reliability. First (`RQ1`), pooled within-repository fixed-effects logistic regression (`G = 105` clusters) and repo-stratified Cox proportional hazards modeling (`G = 109`) show **no universal language immunity or systematic agent defect penalty** (`FE OR = 1.113`, `p = 0.556`; `agent_x_Managed_OO OR = 0.977`, `p = 0.924`; `Cox HR = 0.938`, `p = 0.480`). Across all four languages, post-merge defect churn is overwhelmingly driven by 30-day file hotspot history (`OR = 3.168`, `p = 2.19e-54`) and cross-package blast radius (`OR = 1.399`, `p = 0.0037`). Post-hoc decomposition (`m06`) shows that Java's aggregate excess (`FE OR = 1.421`, `p = 0.0048`; `Cox HR = 1.230`, `p = 0.0010`) concentrates in `Enterprise_DI_Or_LargeMonorepo` systems (`Cox HR = 1.236`, `p = 0.0045`—led by `StarRocks`, `DataHub`, and `Camunda`) and collapses to statistical parity across the remaining `24` paired Java repositories (`34.98%` human vs. `35.66%` agent; `FE OR = 0.980`, `p = 0.927`; `Cox HR = 1.062`, `p = 0.649`). Second (`RQ2`), bugfix diff classification shows that excluding `hmislk/hmis`, `Managed_OO` exhibits `3.0x` more `Framework_DI_ORM_Config` fixes (`11.92%` vs. `3.96%`), yet inside Java this wiring burden is symmetric between agents (`11.16%`) and humans (`11.18%`), whereas Java agents carry elevated `Pure_Domain_Logic` rework (`44.89%` vs. `31.62%`) and Rust agents shift `35.51%` of fixes into `Concurrency_Async_Lifetime`. Third (`RQ3`), I uncover **the Compiler-Shield Selection Mirage**: Java's dramatic `-45.32 pp` raw cross-sectional shield drop (`87.73%` vs. `42.41%`) vanishes completely across `44` expanded Java clusters once repository age (`HR = 0.6531`, `p = 0.00037`) and contributor breadth (`HR = 0.8071`, `p = 0.035`) are controlled (`-Werror HR = 0.9946`, `ArchUnit HR = 1.1359`, `NullAway HR = 0.8616`, `StaticAnalyzer HR = 0.8671`, all `p >= 0.233`), corroborated by `Managed_OO` interaction models and a supplementary `6`-switcher longitudinal difference-in-differences check (`within_switcher HR = 0.943`, `twoway_did HR = 1.110`). Fourth (`RQ4`), `Compiled_Systems` PRs incur `2.32x` higher upfront merge-conflict odds (`40.87%` vs. `22.13%`, `OR = 2.322`, `p = 1.06e-05`); in clean `AgenticPRs` (`n = 16,214`, `G = 60`), `adapted` tests are null (`OR = 0.982`, `p = 0.711`) while high assertion density (`assert_ge6`) is modestly protective (`OR = 0.872`, `p = 0.0236`), and **post-review force-push rework** (`n = 2,437`, `G = 88`) halves post-merge escape (`OR = 0.555`, `p = 0.0293`; Cold Files `OR = 0.291`, `p = 0.0026`). Modernization budgets belong in hotspot modularization and tight human-review feedback loops, not speculative rewrites or cargo-cult compiler flags.

---

## 1. Introduction: Rewrites, Compiler-Shield Myths, and Three-Scale Evidence

Autonomous coding agents shift engineering bottlenecks from code emission to architectural preservation [@Li2026AIDev; @Canedo2026Equalizer; @Slater2025Debt; @vanHeesch2026HumanArch]. Across enterprise portfolios anchored in Java (`Spring`, `Hibernate`, `Jakarta EE`) and `.NET`/`C#` (`ASP.NET Core`, `Entity Framework Core`), this shift triggers two opposing prescriptions. Rewrite advocates point to raw open-source defect numbers—where paired Java coding-agent pull requests exhibit `77.95%` 30-day Śliwerski–Zimmermann–Zeller (SZZ) bugfix incidence versus `47.73%` for human engineers—and argue for migrating legacy services into Rust or Go (`Compiled_Systems`). Conversely, guardrail advocates urge teams to stay in place and enforce strict compiler flags (`-Werror`, `<Nullable>enable</Nullable>`, `NullAway`) and executable architecture fitness checks (`ArchUnit`, `NetArchTest`), citing steep cross-sectional SZZ gaps (`87.73%` vs. `42.41%` in Java) as proof that static shields neutralize agent error.

Both narratives fail under rigorous empirical scrutiny because they confuse **organizational selection and structural hotspot gravity** with **causal runtime or compiler physics** [@Parnas1972; @Lehman1980; @OReilly2023Residuality; @Yu2026Simpson]. Two confounding mechanisms distort naive cross-language and cross-repository comparisons:

1. **Hotspot Gravity, Monorepo Scale, and File-Level Co-Churn (`Simpson's Paradox`):** As @Yu2026Simpson and @Kumar2026Track1 show for merge outcomes and code-review sequencing, aggregate agent telemetry is heavily skewed by where bots operate. In my paired Java cohort, a single unshielded legacy Electronic Health Record (EHR) monolith (`hmislk/hmis`) contributes `396` of `635` paired coding-agent PRs with `98.23%` 30-day SZZ incidence and `4.62` mean prior 30-day hotspot fixes per PR. Even beyond `hmislk/hmis`, coarse file-level SZZ attribution can miscredit unrelated subsequent edits in multi-contributor Java classes [@Sliwerski2005SZZ; @Kondo2026SZZ; @Bludau2022PRSZZ].
2. **Endogenous Shield Selection and Failure-Mode Conservation (`Cardelli` Type Traps):** Static type systems do not annihilate defects—they relocate where errors surface [@Cardelli1996; @Ford2022Evolutionary; @Kumar2025IJCTT]. Moreover, engineering teams do not switch on `-Werror`, `NullAway`, or `ArchUnit` at random: older, deeply staffed organizations adopt strict static gates as part of broader engineering discipline. Cross-sectional comparisons that omit repository age and contributor breadth mistake organizational maturity for causal shield protection.

To keep scientific contributions cleanly partitioned across research programs, I keep this study strictly orthogonal to my two companion papers: *Reviewing After the Bot* (`Kumar2026Track1`, Zenodo `10.5281/zenodo.24641064`, SSRN `7766039` [@Kumar2026Track1]), which isolates AI-first review-arrival suppression (`Bot_First` vs. `Human_First`) and SAST actionability, and *Five Viral Myths of AI Code Review Fatigue* (`Kumar2026Track3`, Zenodo `10.5281/zenodo.24452362`, SSRN `7742641` [@Kumar2026Track3]), which evaluates PR-description bloat, CodeRabbit fatigue, and reviewer Gini concentration. **Scope A exclusively owns polyglot language-regime failure physics (`Java`/`C#` vs. `Rust`/`Go`), local `HEAD` compiler and architecture shields, SZZ bugfix diff mechanisms, test quality and post-review force-push rework, and the rewrite-versus-shield modernization decision framework.**

I investigate four research questions across three empirical scales (`4,708` global `AgenticFlict` repositories, `181` cloned bare-git repositories, and a `110`-repository line-level `git blame` audit):

- **`RQ1` (Within-Repo Defect Parity, Monorepo Scale & Bounded Line-Blame Calibration):** Once conditioned within the same repository (`OR_MH`, repo fixed-effects logit, repo-stratified Cox PH) with hotspot controls and Lin–Wei repository-clustered inference, do coding agents exhibit higher 30-day SZZ defect escape across `Java`, `C#`, `Go`, and `Rust`—does any residual Java penalty reflect monorepo scale (`m06` post-hoc) rather than language syntax—and how much does file-level co-churn inflate Java SZZ relative to Rust under bounded `git blame`?
- **`RQ2` (Mechanistic Failure Physics Across Language Regimes):** When classifying `100%` of target-language 30-day SZZ bugfix commit diffs locally (`N = 4,719` unfiltered; `N = 4,642` clean), how do defect mechanisms diverge between `Managed_OO` (`Java`, `C#`) and `Compiled_Systems` (`Rust`, `Go`), and are `Framework_DI_ORM_Config` defects agent-specific or symmetric within Java?
- **`RQ3` (The Compiler-Shield Selection Mirage):** Does the dramatic cross-sectional SZZ reduction associated with `-Werror`, `ArchUnit`, `NullAway`/`<Nullable>enable</Nullable>`, and static analyzers survive multivariable controls for repository age and contributor breadth (`G = 44` Java clusters; `G = 52`/`72` `Managed_OO`) and a supplementary `6`-switcher longitudinal difference-in-differences check?
- **`RQ4` (Test Adaptedness, Assertion Density, Post-Review Rework & `AgenticFlict` Conflict Tax):** Across `16,236` clean matched `AgenticPRs` PRs (`16,214` in FE Logit `G = 60`), `2,437` reviewed `AIDev` PRs (`G = 88`), and `12,564` global `AgenticFlict` PRs (`4,708` repos), what separates substantive behavioral testing and review-driven rework from non-source test artifacts, and what upfront merge-conflict penalty accompanies `Compiled_Systems`?

```mermaid
flowchart TB
    subgraph Stress["Stressor: Autonomous Coding Agent PRs"]
        Agent["Agent PR Diff<br/>30d Hotspot Gravity OR=3.168<br/>Cross-Package Touch OR=1.399"]
    end

    subgraph ManagedOO["Regime A: Managed OO (Java / C# .NET)"]
        M_Parity["Pooled Within-Repo Parity (G=105/109)<br/>FE OR=1.113 (p=0.556) | Cox HR=0.938 (p=0.480)<br/>C# OR=0.877 (p=0.382) | Java Excl. Top-3 OR=0.980"]
        M_Scale["Java Monorepo Scale Concentration (m06)<br/>Enterprise_DI_Or_LargeMonorepo HR=1.236 (p=0.0045)<br/>Symmetric DI/ORM Drift (Ag 11.16% vs Hu 11.18%)"]
        M_Mirage["Compiler-Shield Selection Mirage (G=44 Java)<br/>Raw -45.32 pp collapses to Null under Maturity<br/>Repo Age HR=0.653 (p=0.00037) | Shields p>=0.233<br/>6-Switcher DiD: HR=0.943 / 1.110"]
    end

    subgraph Compiled["Regime B: Compiled Systems (Rust / Go)"]
        C_Parity["No Universal Immunity<br/>Go OR=1.038 (p=0.916) | Rust OR=1.153 (p=0.353)<br/>Rust 35.51% Concurrency/Async/Lifetime"]
        C_Conflict["Upfront Conflict Externality (AgenticFlict)<br/>4,708 Repos / 12,564 PRs<br/>40.87% vs 22.13% (OR=2.322, p=1.06e-05)"]
    end

    subgraph Levers["Actionable Engineering Levers (RQ4)"]
        L_Rework["Substantive Assertions (assert_ge6 OR=0.872)<br/>Post-Review Force-Push (OR=0.555, Cold OR=0.291)<br/>Hotspot Modularization & Tight Review Loops"]
    end

    Agent --> M_Parity --> M_Scale --> M_Mirage
    Agent -.->|"Speculative Rewrite"| C_Parity --> C_Conflict
    M_Mirage --> L_Rework
```

---

## 2. Background and Related Work (`2014–2026`)

### 2.1 Modular Boundaries, Type Traps, and Evolutionary Erosion
Classical software architecture explains why autonomous code generators fail along structural fault lines rather than syntactic keywords. @Parnas1972 demonstrated that decomposing modules around execution sequence rather than hidden design secrets couples files into shared hotspots where unrelated changes collide. @Lehman1980 formalized rising structural entropy as systems age unless deliberate complexity-reducing refactoring offsets change accumulation. @Cardelli1996 distinguished static *trapped* type errors (rejected before execution) from *untrapped* runtime failures; in reflection-driven enterprise stacks (`Spring`, `Hibernate`, `Entity Framework Core`), dependency graphs and object-relational mappings resolve dynamically beyond standard compiler checks [@Kumar2025IJCTT; @Ford2022Evolutionary; @Lilienthal2019]. @OReilly2023Residuality argues via Residuality Theory that socio-technical software survives stochastic stressors—such as autonomous agent edits—through modular invariant boundaries and Conway-aligned ownership [@Conway1968] rather than speculative full-system rewrites.

### 2.2 Polyglot Quality, Static Analysis, and Systems-Language Trade-offs
In pre-AI open-source history, @Ray2014FSE analyzed `729` GitHub projects across `17` languages and showed that static typing correlates only weakly with lower defect rates once project age, size, and domain are controlled. Industrial static-analysis deployments at Google [@Sadowski2018CACM] and Uber (`NullAway` [@Banerjee2019NullAway]) demonstrated that build-integrated checks outperform passive warning dashboards when preventing null-dereference leaks. Conversely, empirical Rust research by @Qin2020PLDI and @Evans2020ICSE established that borrow-checker guarantees trade null and reflection bugs for steep concurrency, lifetime, and `unsafe` complexity, while Go concurrency studies [@Tsimpourlas2024GoOracle; @Hapuarachchi2026Go] showed data races and channel deadlocks routinely bypassing `go build`. @Li2021ArchitectureErosion further observed through practitioner interviews that teams often bolt on architecture conformance checkers *reactively* after structural erosion accumulates—a classic selection mechanism capable of distorting cross-sectional observational studies.

### 2.3 2025–2026 Agentic Benchmarks, Guardrail Pilots, and SZZ Attribution
Large open-source datasets—led by `AIDev` [@Li2026AIDev] and `AgenticFlict` [@Ogenrwot2026AgenticFlict]—enabled empirical evaluation of coding agents in production repositories. @Kraishan2026Agents compared five commercial agents on reverts and security smells; @Xia2026PostMerge examined project-level unreviewed PR shares across `182` repositories; @Ferdous2026Breaking analyzed breaking API changes; @Ghammam2026Builds inspected AI-authored build scripts; and @Yu2026Simpson proved that `AIDev` co-authorship merge rates reverse under Simpson's paradox [@Simpson1951]. On multi-language benchmarks and testing, `SWE-PolyBench` [@Rashid2025PolyBench] evaluated `2,110` tasks across Python, JavaScript, TypeScript, and Java (omitting `C#`, `Go`, and `Rust`), while @Haque2026Tests, @Dipongkor2026Cov, and @Milanese2026Tests measured agent test inclusion and coverage without separating non-source PR artifacts from post-merge source-file SZZ survival.

Closer to my architectural guardrail question, @Slater2025Debt audited one synthesized Hexagonal Java microservice and urged `ArchUnit` rules; @Canedo2026Equalizer ran `90` controlled trials comparing specification formats; @vanHeesch2026HumanArch reported EuroPLoP focus-group consensus (`22` architects) advocating automated fitness functions; @Zech2025Fitness applied fitness functions to research software; and @Karimipour2025NullRepair studied LLM repair of Java nullability errors. Meanwhile, @Kondo2026SZZ benchmarked semantic versus AST SZZ on `79` Claude Code Java bugs, and @Zhou2025SACTOR and @Li2023ApacheMultiLang documented heavy verification overhead in C-to-Rust translation and multi-language bug resolution. **To date, no empirical study combines `4,708` global conflict-tracked repositories, `181` locally `HEAD`-fingerprinted bare-git repositories (`20,914` clean PRs) with validated same-window bare-git human pairing in Java, `4,719` classified bugfix diffs, `240` round-robin line-level `git blame` audits across `110` repositories, and maturity-controlled survival plus longitudinal difference-in-differences models to refute both rewrite hype and the Compiler-Shield Selection Mirage.**

---

## 3. Data Corpus, Zero-API Pipeline, and Statistical Protocol

### 3.1 Three-Scale Corpus Acquisition, Hygiene Attrition, and `BareGit_SameWindow_Human` Validation
All empirical analyses run **100% locally (`0` GitHub API keys, `0` paid LLM calls, `0` synthetic or simulated data)** across five on-disk corpora (`AIDev`, `AgenticPRs`, `AgenticFlict`, `CodAGE`, `SWE-PolyBench`) and **`181 / 181`** Tier-2 anonymous HTTPS bare-git clones (`git clone --bare --filter=blob:none`). Table 1 summarizes my corpus scales and strict row-count conservation ($N_{\text{raw}} - N_{\text{excluded}} = N_{\text{final}}$).

### Table 1. Verified Three-Scale Corpus, Bare-Git Clone Pool, and Hygiene Attrition Conservation

| Empirical Substrate / Stage | Verified Scope A Scale | Analytical Role | Methodological Safeguard |
| :--- | :--- | :--- | :--- |
| **1. Bare-Git Clones (`m00`, `m01`)** | **`181 / 181`** cloned & `HEAD`-fingerprinted repos (`57` Java, `30` C#, `31` Go, `30` Rust, `19` TS, `8` Python, `6` other) | Scans `HEAD` build/CI files (`pom.xml`, `build.gradle`, `.csproj`, `go.mod`, `Cargo.toml`, `ArchUnit`/`NetArchTest`) & extracts longitudinal shield transitions (`248` timeline rows across `49` transitioning repos) | `git ls-tree` + `git show` up to `45` config paths/repo; zero API limits |
| **2. Clean SZZ PR Ledger (`m02`, `m05`)** | **`23,104`** raw -> `-1` censored (`23,103`) -> `-1,946` `src_files_count==0` (`21,157`) -> `-186` baseline bots (`20,971`) -> `-57` docs/tutorial (`dotnet-api-docs`, `generative-ai-for-beginners-dotnet`) = **`20,914` Clean Primary PRs** (**`8,783`** Target-4 PRs: `2,969` Agent / `5,814` Human; **`8,677`** inside paired shared repos) | Evaluates paired intra-repo 14d/30d SZZ parity (`RQ1`) and multivariable survival (`m05`/`m06`) | Monotone censoring (`u14 >= u30 >= u60 >= u90`), `0 < days <= 30.0`, `--diff-merges=first-parent`, self-revert exclusion |
| **3. `BareGit_SameWindow_Human` (`m02`, `m06`)** | `5,023` non-agent non-bot merge candidates -> **`+801`** verified human PRs added across **`23` Java repos** | Closes `G-01` Java human baseline gap to achieve near-complete curated Java census coverage (`28` shared repos) | Zero `(repo, pr_number)` overlap with agents, zero bot leaks; validated via `HumanOnly_BareGitShift` (`11` dual-source repos, `Cox HR = 0.978`, `p = 0.677`) |
| **4. Bugfix Diff Mechanisms (`m03`)** | **`4,719 / 4,719` (`100.0%`)** target-lang SZZ+ diffs (`4,673` `diff_and_subject`, `46` `subject_fallback`); **`4,642`** clean `src>0` no-bot slice (`m05`) | Classifies `Framework_DI_ORM_Config`, `Concurrency_Async_Lifetime`, `Nullability_Option_Boundary`, `Boundary_Import_Type_Contract`, `Pure_Domain_Logic` (`RQ2`) | Pure local `git show <fix_sha>` regex/token scan on `+`/`-` diff lines |
| **5. Bounded Line-Blame Audit (`m03b`, `m06`)** | **`240` PRs** (`30` per `lang x origin` cell across **`110` unique repos**) + **`30` `Other_Java::Coding_Agent`** across `21` non-`hmislk` repos (`m06`) | Calibrates file-only SZZ co-churn bias (`strict_line_hit` & `±5L` `proximity_5_hit`) | SHA-256 round-robin repo balancing + `git blame --first-parent --since=<merged_dt - 14d> -p -L` |
| **6. `AgenticPRs` & `AgenticFlict` (`m04`)** | **`16,236`** clean matched `AgenticPRs x SZZ` PRs (`12,837` Human / `3,399` Agent; **`16,214`** in `G = 60` FE Logit); **`2,437`** clean reviewed `AIDev` PRs (`G = 88`); **`12,564`** global `AgenticFlict` PRs across **`4,708` repos** | Tests `adapted` vs. `assert_ge6` (`RQ4`), post-review force-push rework, & global merge-conflict tax (`CodAGE` `248,641` & `SWE-PolyBench` `2,110` cross-checked) | Excludes `1,798` `src_files_count == 0` non-source `AgenticPRs` rows (`0.22%` SZZ artifact) |

### 3.2 AIDev Curated (`>= 100`-Star) Universe Census Coverage and Scope Bifurcation
To benchmark external validity transparently against the underlying open-source universe, Table 2 compares my `181` cloned bare-git repositories against the full `AIDev` curated (`>= 100`-star) population hosting merged coding-agent PRs. Scope A (this paper) achieves a near-complete census of curated Java repositories (`57` cloned vs. `48` AIDev curated) alongside stratified high-volume samples of `C#` (`30`), `Go` (`31`), and `Rust` (`30`). Symmetric `G >= 50`-cluster census expansion across `C#`, `Go`, and `Rust` is explicitly partitioned into a follow-on Scope B archival extension.

### Table 2. AIDev Curated (`>= 100`-Star) Universe Coverage Across Target Languages

| Target Language | AIDev Curated (`>= 100`★) Merged-Agent Repos | AIDev Merged Agent PRs | Scope A Cloned Bare-Git Repos | Coverage & Bifurcation Disposition |
| :--- | :---: | :---: | :---: | :--- |
| **Java** | `48` | `1,006` | **`57`** | **Near-complete census (`118.8%` incl. `hmislk/hmis` Linguist override + pinned enterprise/AgenticPRs Java)** — locked in Scope A. |
| **C#** | `140` | `1,146` | **`30`** | Stratified high-volume sample (`21.4%`; `25` paired repos) — symmetric `G >= 50` census expansion deferred to Scope B. |
| **Go** | `151` | `8,361` | **`31`** | Stratified high-volume sample (`20.5%`; `27` paired repos) — symmetric `G >= 50` census expansion deferred to Scope B. |
| **Rust** | `105` | `692` | **`30`** | Stratified high-volume sample (`28.6%`; `28` paired repos) — symmetric `G >= 50` census expansion deferred to Scope B. |
| *Other (`AgenticPRs` TQ)* | — | — | `33` | `19` TypeScript, `8` Python, `1` each Dart/Elixir/PHP/Ruby/Swift/Zig (`181` total bare clones). |

### 3.3 Shield Fingerprinting (`G-03`), Statistical Inference, and Confirmatory vs. Post-Hoc Separation
Deterministic `HEAD` build-config scanners (`m01`) classify all `181` repositories across four individual flags (`has_strict_compiler_warnings`, `has_arch_fitness_function`, `has_nullable_enable`, `has_static_analyzer`) and aggregate governance tiers (`Tier 0`: `2`; `Tier 1 Basic/Lint`: `63`; `Tier 2 Strict Compiler/Analyzer`: `83`; `Tier 3 Full Shield + ArchFitness`: `33`; total `51` `Managed_OO` `High_Shield` repos and `10` Java `ArchUnit` repos). Longitudinal commit history (`m01`) extracts `248` point-in-time build-config rows across `49` transitioning repositories (`67` transition events).

Per my frozen study protocol (`replication/study_protocol.md`, `status: "frozen"`), exploratory hypothesis probing closed prior to confirmatory inference (`m00`–`m05`):
- **Confirmatory Models (`m05`):** Paired intra-repository Cochran–Mantel–Haenszel odds ratios (`OR_MH` [@Mantel1959], `min >= 1` primary and `min >= 3` sensitivity), regularized `repo_id` fixed-effects logistic regressions (`FE_Logit_*`), repo-stratified and Between-Within Mundlak Cox proportional hazards models [@Cox1972] (`CoxPH_*`), and Benjamini–Hochberg FDR correction across **`169`** confirmatory hypotheses (`37` with `q < 0.05`, `34` with `q < 0.01` [@Benjamini1995]). All FE Logit and Cox PH models use **Lin–Wei (1989) repository-clustered sandwich variance** with small-sample $G / (G - 1)$ adjustment and conservative $t_{G-1}$ inference, controlling simultaneously for `log_churn`, `log1p_files_changed`, `log1p_pre_pr_30d_hotspot_fixes`, `has_test_files`, `log1p_cross_package_touch_count`, `log1p_pre_pr_90d_distinct_authors`, agent-family indicators (`is_codex`, `is_copilot`, `is_devin`, `is_cursor`, `is_claude_code`), and calendar quarter dummies (`q_2025Q2`–`q_2026Q1`).
- **Post-Hoc / Exploratory Deep-Dives (`m06`):** Leave-one-repo-out checks (`hmislk/hmis`, `birdnet-go`, `mise`, `oxc`), expanded Java architectural stratification (`Enterprise_DI_Or_LargeMonorepo`, `Compact_Library_NoDI`, **Leave-Top-3-Monorepos-Out**), `HumanOnly_BareGitShift` provenance validation, maturity-controlled expanded shield Cox models (`log_repo_age_days`, `log_pre_pr_90d_authors`), supplementary `6`-switcher longitudinal difference-in-differences (`shield_adoption_did`), and the `N = 30` `Other_Java` line-blame sensitivity audit are explicitly tagged as **Post-Hoc / Exploratory** throughout.

---

## 4. `RQ1`: No Universal Language Immunity, Monorepo-Scale Concentration, and Line-Blame Calibration

### 4.1 Pooled Parity and Hotspot Gravity Across Four Languages
Unstratified percentages again appear to indict Java (`77.95%` agent vs. `47.73%` human 30d SZZ) and Go (`62.94%` vs. `28.97%`), while C# (`33.28%` vs. `36.24%`) and Rust (`61.14%` vs. `70.74%`) tilt slightly toward lower raw agent rates. **Conditioning within the same repository with multivariable hotspot controls eliminates any universal language-regime penalty** (Table 3). Across all `105`–`109` shared target-language repositories, pooled FE Logit yields **`is_coding_agent OR = 1.113 [0.780, 1.587]` (`p = 0.5557`)** with **`agent_x_Managed_OO OR = 0.977 [0.613, 1.558]` (`p = 0.9236`)**, and Stratified Cox PH yields **`HR = 0.938 [0.784, 1.121]` (`p = 0.4801`, `agent_x_Managed_OO HR = 1.196, p = 0.1345`)**. `C#` (`FE OR = 0.877, p = 0.3819`), `Go` (`FE OR = 1.038, p = 0.9164`), and `Rust` (`FE OR = 1.153, p = 0.3530`) individually sit squarely at statistical parity.

What universally predicts post-merge defect churn across every ecosystem is **structural hotspot gravity and cross-package blast radius**:
- **30-Day File Hotspot History (`log1p_pre_pr_30d_hotspot_fixes`):** Pooled FE Logit **`OR = 3.168 [2.739, 3.664]` (`p = 2.19e-54`, `q = 0.00e+00`)**; Stratified Cox **`HR = 1.694 [1.457, 1.969]` (`p = 7.24e-12`)**—consistent across Java (`OR = 3.174`), C# (`OR = 3.396`), Go (`OR = 2.643`), and Rust (`OR = 3.162`).
- **Cross-Package Blast Radius (`log1p_cross_package_touch_count`):** Pooled FE Logit **`OR = 1.399 [1.115, 1.756]` (`p = 0.0037`, `q = 0.0179`)**, peaking in Rust (`OR = 1.999, p = 0.0013`).
- **Files Changed (`log1p_files_changed`):** Pooled FE Logit **`OR = 1.499 [1.239, 1.813]` (`p = 3.14e-05`, `q = 0.0002`)**.

### Table 3. Paired Within-Repository `Coding_Agent` vs. `Human_Engineer` 30-Day SZZ Parity (`RQ1`, Confirmatory `m05` + Post-Hoc `m06` Java Stratification)

| Language / Architectural Stratum | Shared Repos (`min>=1`) | Human `k / N` (`%`) | Agent `k / N` (`%`) | `OR_MH` `[95% CI]` (CMH `p`) | FE Logit `OR` `[95% CI]` (`p`) | Stratified Cox `HR` `[95% CI]` (`p`) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Java (`All_Paired`, `m05`)** | `28` (`17` `min>=3`) | `1388/2908` (`47.73%`) | `495/635` (`77.95%`) | `1.315 [0.985, 1.756]` (`0.0728`) | **`1.421 [1.113, 1.814]`** (`0.0048`, `q=0.0224`) | **`1.230 [1.088, 1.390]`** (`0.0010`) |
| **C# (`All_Paired`, `m05`)** | `25` (`18` `min>=3`) | `378/1043` (`36.24%`) | `216/649` (`33.28%`) | `0.855 [0.680, 1.075]` (`0.2011`) | `0.877 [0.654, 1.177]` (`0.3819`, `q=0.6266`) | `0.950 [0.713, 1.264]` (`0.7233`) |
| **Go (`All_Paired`, `m05`)** | `27` (`17` `min>=3`) | `155/535` (`28.97%`) | `304/483` (`62.94%`) | `1.179 [0.808, 1.719]` (`0.4323`) | `1.038 [0.515, 2.092]` (`0.9164`, `q=0.9972`) | `0.955 [0.649, 1.406]` (`0.8168`) |
| **Rust (`All_Paired`, `m05`)** | `28` (`24` `min>=3`) | `914/1292` (`70.74%`) | `494/808` (`61.14%`) | `0.832 [0.641, 1.081]` (`0.1824`) | `1.153 [0.854, 1.556]` (`0.3530`, `q=0.6131`) | `0.998 [0.844, 1.180]` (`0.9806`) |
| **Pooled Target-4 (`m05`)** | `105` FE / `109` Cox | — | — | `Managed 1.008` / `Comp 0.931` | **`1.113 [0.780, 1.587]`** (`0.5557`) | **`0.938 [0.784, 1.121]`** (`0.4801`) |
| ↳ *Post-Hoc (`m06`):* `Java Excl. hmislk/hmis` | `27` | `1201/2708` (`44.35%`) | `106/239` (`44.35%`) | `1.166 [0.858, 1.585]` (`0.3681`) | `1.318` (`0.0385`) | `1.253 [1.095, 1.434]` (`0.00102`) |
| ↳ *Post-Hoc (`m06`):* `Java Enterprise_DI_Or_LargeMonorepo` | `20` | `1084/2485` (`43.62%`) | `90/193` (`46.63%`) | `1.285 [0.917, 1.801]` (`0.1735`) | **`1.362`** (`0.0224`) | **`1.236 [1.068, 1.431]`** (`0.00449`) |
| ↳ *Post-Hoc (`m06`):* `Java Excl. hmislk + Top-3 Monorepos` | `24` (`Cox cl=19`) | `283/809` (`34.98%`) | `51/143` (`35.66%`) | `0.796 [0.497, 1.275]` (`0.4039`) | **`0.980`** (`0.9267`) | **`1.062 [0.820, 1.375]`** (`0.6491`) |
| ↳ *Post-Hoc (`m06`):* `Java Compact_Library_NoDI` | `7` | `117/223` (`52.47%`) | `16/46` (`34.78%`) | `0.735 [0.349, 1.547]` (`0.5342`) | `1.095` (`0.8291`) | `1.219 [0.814, 1.825]` (`0.3357`) |

### 4.2 Post-Hoc (`m06`) Java Monorepo-Scale Decomposition and `BareGit` Provenance Check
The sole language-level deviation in Table 3—Java's positive `is_coding_agent` coefficient (`FE OR = 1.421`, `Cox HR = 1.230`)—warrants forensic decomposition (**Post-Hoc / Exploratory `m06`**):
1. **Ultra-Large Monorepo Scale Concentration, Not Language Syntax:** Removing `hmislk/hmis` (`27` paired Java repos) equalizes raw SZZ (`44.35%` vs. `44.35%`), though multivariable adjustment still detects excess hazard (`FE OR = 1.318`, `p = 0.0385`; `Cox HR = 1.253`, `p = 0.00102`). Stratifying by architecture proves this hazard concentrates inside `Java_Enterprise_DI_Or_LargeMonorepo` (`20` paired repos, `FE OR = 1.362`, `p = 0.0224`; `Cox HR = 1.236 [1.068, 1.431]`, `p = 0.00449`). Removing just the Top-3 massive distributed monorepos alongside `hmislk/hmis` (`StarRocks/starrocks`, `datahub-project/datahub`, and `camunda/camunda`) leaves **`24` paired Java repos** (`Java_Excl_hmislk_Top3`, `Cox n = 894, cl = 19`) where **coding agents achieve full parity with human engineers**: `34.98%` human vs. `35.66%` agent, **`FE OR = 0.980` (`p = 0.9267`)**, **`Cox HR = 1.062 [0.820, 1.375]` (`p = 0.6491`)**, and Cold-File `Cox HR = 1.016` (`p = 0.9517`). *(As disclosed in Section 9, `n_ag = 143` inside those `24` repos offers modest power against subtle `< 20%` shifts.)*
2. **Baseline Provenance Parity (`HumanOnly_BareGitShift`):** To confirm that ingesting `+801` `BareGit_SameWindow_Human` PRs across `23` Java repos did not depress or inflate the human baseline, I tested `is_baregit_human` directly against `OriginalCorpus_Human` inside the `11` dual-source Java repositories (`n = 498`, `events = 205`, `cl = 10`). Same-window bare-git human PRs match original-corpus human PRs (`Cox is_baregit_human HR = 0.978 [0.881, 1.086], p = 0.677`; `OR_MH = 0.924, p = 0.857`).

### 4.3 Round-Robin Bounded Line-Level `git blame` Calibration (`110` Repos, `N = 240`)
Because coarse file-level SZZ attribution can falsely indict clean PRs in multi-contributor files [@Kondo2026SZZ; @Parnas1972], `m03b` audited `N = 240` non-revert target-language SZZ+ PRs (`30` per `language x author_origin` cell) selected via SHA-256 round-robin balancing across **`110` unique repositories**, supplemented by `N = 30` `Other_Java::Coding_Agent` PRs across `21` non-`hmislk` Java repos (`m06`). Across all `240` PRs, **Strict Line Hit = `30.83%` (`74/240`)**, **`±5`-Line Proximity Hit = `42.50%` (`102/240`)**, and **File-Only False Positive Rate = `57.50%` (`138/240`)** (Table 4).

### Table 4. Round-Robin Bounded Line-Level `git blame` SZZ Calibration (`m03b` `N = 240` + Post-Hoc `m06` `Other_Java`)

| Language / Sensitivity Slice | Audited `N` (Repos) | Strict Line Hit (`%`) | `±5`-Line Proximity Hit (`%`) | `[95% Wilson CI]` | File-Only Co-Churn FP (`%`) | Agent vs. Human `±5L` Contrast |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **Java (`m03b`)** | `60` (`32` repos) | `25.00%` (`15/60`) | **`33.33%`** (`20/60`) | `[22.73%, 45.94%]` | **`66.67%`** | Agent `43.3%` vs. Human `23.3%` (`p = 0.1003`) |
| ↳ `hmislk_hmis_only` (`m03b` Agent) | `30` (`1` repo) | `10.00%` | `20.00%` | `[9.51%, 37.31%]` | `80.00%` | Extreme single-monolith co-churn |
| ↳ *Post-Hoc (`m06`):* `Other_Java::Coding_Agent` | `30` (`21` repos) | `23.33%` (`7/30`) | **`26.67%`** (`8/30`) | `[14.18%, 44.45%]` | **`73.33%`** | vs. Java Hu `23.33%` (`+3.34 pp`, `p = 0.7656`) |
| **C# (`m03b`)** | `60` (`24` repos) | `30.00%` (`18/60`) | **`45.00%`** (`27/60`) | `[33.09%, 57.51%]` | `55.00%` | Agent `50.0%` vs. Human `40.0%` (`p = 0.4363`) |
| **Go (`m03b`)** | `60` (`27` repos) | `26.67%` (`16/60`) | **`38.33%`** (`23/60`) | `[27.09%, 50.98%]` | `61.67%` | Agent `40.0%` vs. Human `36.7%` (`p = 0.7906`) |
| **Rust (`m03b`)** | `60` (`27` repos) | `41.67%` (`25/60`) | **`53.33%`** (`32/60`) | `[40.89%, 65.37%]` | **`46.67%`** | Agent `63.3%` vs. Human `43.3%` (`p = 0.1205`) |
| **Overall (`m03b`)** | `240` (`110` repos) | **`30.83%`** (`74/240`) | **`42.50%`** (`102/240`) | `[36.41%, 48.82%]` | **`57.50%`** | Agent `49.17%` vs. Human `35.83%` |

Consistent with @Parnas1972 and @Kondo2026SZZ, enterprise Java exhibits the highest file-only co-churn inflation (`66.67%` overall; `73.33%` across `21` non-`hmislk` Java repos; `80.00%` inside `hmislk/hmis`), whereas Rust exhibits the sharpest line-level localization (`53.33%` ±5L hit). Crucially, within every language, line-blame precision never penalizes coding agents relative to human engineers (all `p >= 0.100`).

![Figure 1](figures/fig1_polyglot_parity_and_monorepo_scale.png)
*Figure 1: Within-repo polyglot parity (`FE_Logit`, `G = 105`) and post-hoc Java architectural decomposition (`m06`: `Enterprise_DI_Or_LargeMonorepo HR = 1.236` vs. `Excl. hmislk + Top-3 HR = 1.062` and `HumanOnly BareGit Shift HR = 0.978`).*

---

## 5. `RQ2`: Mechanistic Failure Physics — Symmetric Runtime Wiring and Agent Domain-Logic Burden

Although within-repository defect *odds* equalize across languages, classifying `100.0%` (`4,719/4,719` total; **`N = 4,642`** in `m05` clean `src_files_count > 0` no-bot cohort; **`N = 4,094`** excl. `hmislk/hmis` in `m06`) of 30-day target-language SZZ bugfix diffs exposes sharp mechanistic divergence (Table 5).

### Table 5. Bugfix Diff Mechanism Breakdown (`m05` Clean `N = 4,642` + Post-Hoc `m06` Excl. `hmislk/hmis`)

| Cohort (`N` Bugfix Commits) | `Framework_DI_ORM_Config` | `Concurrency_Async_Lifetime` | `Nullability_Option_Boundary` | `Boundary_Import_Type_Contract` | `Pure_Domain_Logic` |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **`Managed_OO` Clean (`2,780`, `m05`)** | **`17.77%`** (`494`) | `14.14%` | `24.89%` | `15.40%` | `27.81%` |
| **`Compiled_Systems` Clean (`1,862`, `m05`)** | **`3.97%`** (`74`) | **`25.03%`** (`466`) | `24.44%` | `9.34%` | `37.22%` |
| ↳ *Post-Hoc (`m06`):* `Managed_OO Excl. hmislk` (`2,224`) | **`11.92%`** (`265`) | `15.33%` | `23.16%` | `17.13%` | `32.46%` |
| ↳ *Post-Hoc (`m06`):* `Compiled_Systems` (`1,870`) | **`3.96%`** (`74`) | `25.03%` | `24.33%` | `9.36%` | `37.33%` |
| ↳ *Post-Hoc (`m06`):* `Java Agent Excl. hmis` (`421`) | **`11.16%`** (`47`) | `9.98%` | `16.39%` | `17.58%` | **`44.89%`** (`189`) |
| ↳ *Post-Hoc (`m06`):* `Java Human Excl. hmis` (`1,208`) | **`11.18%`** (`135`) | `12.58%` | `25.99%` | `18.63%` | **`31.62%`** (`382`) |
| ↳ `C# Coding_Agent` (`210`) / `Human` (`375`) (`m05`) | `13.81%` / `14.40%` | `28.57%` / `23.20%` | `23.81%` / `21.87%` | `11.90%` / `15.20%` | `21.90%` / `25.33%` |
| ↳ `Rust Coding_Agent` (`490`) / `Human` (`912`) (`m05`) | `5.92%` / `4.82%` | **`35.51%`** / `22.92%` | `15.71%` / `21.27%` | `11.43%` / `12.17%` | `31.43%` / `38.82%` |
| ↳ `Go Coding_Agent` (`302`) / `Human` (`158`) (`m05`) | `0.00%` / `0.63%` | `21.19%` / `13.29%` | **`37.75%` / `44.30%`** | `2.32%` / `0.63%` | **`38.74%` / `41.14%`** |

Three engineering realities stand out:
1. **`Managed_OO` Runtime Wiring Is Structural—and Symmetric Inside Java:** Clean `Managed_OO` suffers `17.77%` (`494/2,780`) `Framework_DI_ORM_Config` rework versus `3.97%` (`74/1,862`) in `Compiled_Systems` (`-13.80 pp`, `Fisher p = 7.88e-51`, `Power = 100.0%`). Even after removing `hmislk/hmis` (`m06`), `Managed_OO` carries **`3.0x`** higher DI/ORM wiring share (**`11.92%`** vs. **`3.96%`**). Crucially, however, inside Java excluding `hmislk/hmis`, **`Framework_DI_ORM_Config` is completely symmetric between Java Agents (`11.16%`, `47/421`) and Java Humans (`11.18%`, `135/1,208`)** (`VIG-01B`: `camunda/camunda#35347`, failing at `27.2d` over Spring `RoleValidator` wiring in `7254dfca81`; `VIG-02B`: `hmislk/hmis#13164`, failing at `14.93d` at `@Transactional`/`@Column` persistence boundaries in `c2ebde3704`).
2. **Java Agents Carry Elevated `Pure_Domain_Logic` Rework (`44.89%` vs. `31.62%`):** Contrary to stereotypes that AI agents fail mainly on Spring annotations, Java coding agents excluding `hmislk/hmis` actually incur their largest surplus in **`Pure_Domain_Logic` (`44.89%` vs. `31.62%` for humans)**—capturing missed edge cases, state invariants, and business-rule regressions rather than DI syntax alone.
3. **Failure-Mode Relocation in Rust (`35.51%`) and Go (`37.75%` Null + `38.74%` Domain):** Compiling into Rust eliminates DI drift (`5.92%`) yet concentrates **`35.51%` of Rust agent bugfixes into `Concurrency_Async_Lifetime`** (`async`/`await`, `Arc`, `Send`/`Sync`, `tokio`), exceeding Rust humans (`22.92%`) (`VIG-05`: `jdx/mise#5629`, breaking in `2.09d` in `659f851bf6` on parallel `async`/`await` execution). Meanwhile Go splits heavily across `Nullability_Option_Boundary` (`37.75%` agent / `44.30%` human; `VIG-06`: `microsoft/retina#1649`, failing in `3.92d` over `nil` guards in `bdd0b28284`) and `Pure_Domain_Logic` (`38.74%` / `41.14%`), consistent with @Qin2020PLDI, @Evans2020ICSE, and @Tsimpourlas2024GoOracle.

![Figure 2](figures/fig2_bugfix_mechanisms_and_blame_calibration.png)
*Figure 2: Clean bugfix diff mechanism decomposition (`Managed_OO` excl. `hmislk/hmis` vs. `Compiled_Systems`, plus symmetric Java `Framework_DI_ORM_Config`) and bounded line-level `git blame` calibration (`N = 240` across `110` repos).*

---

## 6. `RQ3`: The Compiler-Shield Selection Mirage (`G = 44` Java + `Managed_OO` + `6`-Switcher DiD)

Fingerprinting all `181 / 181` repositories at `HEAD` (`m01`: `51` `Managed_OO` `High_Shield` repos; `10` Java `ArchUnit` repos) exposes Scope A's sharpest causal warning: **what looks like massive compiler-shield protection in cross-sectional cuts collapses to zero once repository maturity and contributor depth are controlled** (Table 6).

In unadjusted cross-sectional contrasts (`m05`), `Low_Shield` Java coding agents suffer **`87.73%`** (`729/831`) 30d SZZ versus **`42.41%`** (`81/191`) in `High_Shield` Java repositories (**`-45.32 pp`**, `Fisher p = 1.85e-37`), and pooled `Managed_OO` drops **`-49.38 pp`** (`84.69%` vs. `35.32%`, `Fisher p = 1.53e-99`). Even after excluding `hmislk/hmis` (`m06`), `Tier 2` local-shield `Managed_OO` repos (`25` repos) show lower raw agent SZZ (`28.04%`; `14.73%` cold) than `Tier 1` (`73.61%`, `19` repos) or `Tier 3` (`37.60%`, `26` repos).

**Yet every causal and maturity-controlled specification refutes direct shield attribution:**
1. **Interaction Nulls Inside Confirmatory `m05` Models:** Inside `FE_Logit_ManagedOO_Shield_Interaction` (`n = 5,452`, `G = 52`), `agent_x_strict_shield` yields **`OR = 0.687 [0.297, 1.588]` (`p = 0.3798`, `q = 0.6266`)**; in `CoxPH_ManagedOO_Shield_Interaction` (`n = 5,650`, `G = 72`), **`HR = 1.081 [0.709, 1.650]` (`p = 0.7170`)**.
2. **Complete Collapse Under Maturity Controls (`CoxPH_Java_ExclHmis_Enterprise_DI_Expanded`, `n = 3,360`, `events = 1,629`, `cl = 44`, `m06`):** Across `44` expanded Java clusters, adding repository age (`log_repo_age_days`) and recent active contributor breadth (`log_pre_pr_90d_authors`) **annihilates all four individual static shield flags**: `-Werror` (`HR = 0.9946 [0.688, 1.438]`, `p = 0.977`), `ArchUnit` (`HR = 1.1359 [0.783, 1.649]`, `p = 0.503`), `NullAway` / Nullable (`HR = 0.8616 [0.674, 1.101]`, `p = 0.233`), and Static Analyzers (`HR = 0.8671 [0.533, 1.412]`, `p = 0.566`). Instead, **organizational maturity drives lower defect hazard**: **`log_repo_age_days HR = 0.6531 [0.517, 0.826]` (`p = 0.00037`)** and **`log_pre_pr_90d_authors HR = 0.8071 [0.661, 0.985]` (`p = 0.035`)**, alongside hotspot gravity (`HR = 2.1603`, `p = 3.17e-09`). Likewise, in `CoxPH_ManagedOO_ExclHmis_ComponentFlags_Expanded` (`n = 5,054`, `cl = 71`), all four shield flags sit at null (`p >= 0.176`), while `log_repo_age_days` yields **`HR = 0.8015 [0.741, 0.867]` (`p = 2.67e-08`)**.
3. **Supplementary `6`-Switcher Longitudinal Difference-in-Differences (`m06` `shield_adoption_did`):** Tracking `6` repositories that adopted strict compiler warnings mid-window (`Azure/azure-mcp` `66.67% -> 50.00%`, `BoundaryML/baml` `58.82% -> 62.96%`, `dotnet/runtime` `28.32% -> 26.15%`, `evstack/ev-node` `44.00% -> 65.00%`, `GlareDB/glaredb` `25.45% -> 11.90%`, and `StarRocks/starrocks` `43.78% -> 48.75%`) yields zero post-adoption hazard reduction: pre `40.72%` (`371/911`) vs. post `41.21%` (`335/813`), **`within_switcher Cox HR = 0.943 [0.801, 1.110]` (`p = 0.479`)**, `within_switcher FE OR = 0.981` (`p = 0.883`), and two-way DiD against `99` control repositories (`7,000` control PRs, `cl = 98`) **`twoway_did Cox HR = 1.110 [0.905, 1.362]` (`p = 0.316`)** (with coding-agent subgroup pre `31.93%` vs. post `31.52%`, `p = 1.000`).

### Table 6. The Compiler-Shield Selection Mirage: Naive Cross-Section vs. Maturity-Controlled & Longitudinal Models (`RQ3`)

| Empirical Specification | Scope (`N` / Clusters) | Predictor / Shield Flag | Estimate (`pp` / `OR` / `HR`) `[95% CI]` | `p`-Value | Interpretation |
| :--- | :--- | :--- | :---: | :---: | :--- |
| **Naive Cross-Section (`m05`)** | Java (`1,022` Agent PRs) | `High_Shield` vs. `Low_Shield` | `42.41%` vs. `87.73%` (`-45.32 pp`) | `1.85e-37` | **Selection mirage** (unadjusted) |
| **Naive Cross-Section (`m05`)** | `Managed_OO` (`1,672` Agent PRs) | `High_Shield` vs. `Low_Shield` | `35.32%` vs. `84.69%` (`-49.38 pp`) | `1.53e-99` | **Selection mirage** (unadjusted) |
| **`FE_Logit_ManagedOO_Shield_Interaction`** (`m05`) | `Managed_OO` (`n=5,452`, `G=52`) | `agent_x_strict_shield` | `OR = 0.687 [0.297, 1.588]` | `0.3798` | Null within-repo shield interaction |
| **`CoxPH_ManagedOO_Shield_Interaction`** (`m05`) | `Managed_OO` (`n=5,650`, `G=72`) | `agent_x_strict_shield` | `HR = 1.081 [0.709, 1.650]` | `0.7170` | Null pooled shield interaction |
| **`CoxPH_Java_ExclHmis_Enterprise_DI_Expanded`** (`m06`) | Java excl. `hmis` (`n=3,360`, `cl=44`) | `-Werror` (`has_strict_warnings_i`) | **`HR = 0.9946 [0.688, 1.438]`** | `0.9770` | Collapses to null |
| ↳ Same Model (`m06` Expanded Java) | `n=3,360`, `cl=44` | `ArchUnit` (`has_arch_fitness_i`) | **`HR = 1.1359 [0.783, 1.649]`** | `0.5027` | Collapses to null |
| ↳ Same Model (`m06` Expanded Java) | `n=3,360`, `cl=44` | `NullAway` (`has_nullable_enable_i`) | **`HR = 0.8616 [0.674, 1.101]`** | `0.2332` | Collapses to null |
| ↳ Same Model (`m06` Expanded Java) | `n=3,360`, `cl=44` | `StaticAnalyzer` (`has_static_analyzer_i`) | **`HR = 0.8671 [0.533, 1.412]`** | `0.5664` | Collapses to null |
| ↳ Same Model (**Maturity Controls**) | `n=3,360`, `cl=44` | `log_repo_age_days` / `log_pre_pr_90d_authors` | **`HR = 0.6531`** / **`HR = 0.8071`** | `0.00037` / `0.035` | **Maturity & team depth explain raw gap** |
| **`CoxPH_ManagedOO_ExclHmis_ComponentFlags_Expanded`** | `Managed_OO` excl. `hmis` (`n=5,054`, `cl=71`) | `log_repo_age_days` (all 4 shields `p>=0.176`) | **`HR = 0.8015 [0.741, 0.867]`** | `2.67e-08` | Age dominates all 4 flags |
| **Supplementary `6`-Switcher Longitudinal DiD** (`m06`) | `6` switchers (`1,724` PRs) + `99` controls (`7,000` PRs) | `within_switcher` / `twoway_did` (`cl=98`) | **`HR = 0.943`** / **`HR = 1.110`** | `0.479` / `0.316` | Zero post-adoption hazard drop |

These results synthesize @Sadowski2018CACM, @Banerjee2019NullAway, and @Li2021ArchitectureErosion as follows: compiler warnings, nullability annotations (`VIG-03`: `Azure/azure-functions-core-tools#4443`, `C# Tier 2`, `0` bugfixes vs. `VIG-04`: `microsoft/perfview#2252`, `C# Tier 1`, `18.02d` null fix in `e7ea5b42c3`), and `ArchUnit` rules remain valuable local hygiene that catches localized type/boundary violations before merge—**yet mature engineering organizations adopt those shields alongside deeper review culture, architectural stability, and older codebases**. Treating `-Werror` or `ArchUnit` as a standalone silver bullet against 30-day post-merge defect escape mistakes that organizational selection correlation for causal protection.

![Figure 3](figures/fig3_compiler_shield_selection_mirage.png)
*Figure 3: The Compiler-Shield Selection Mirage — raw cross-sectional Java shield drop (`-45.32 pp`) collapsing to null across `G = 44` Java clusters under repository age (`HR = 0.653`) and contributor breadth (`HR = 0.807`) controls alongside the supplementary `6`-switcher DiD.*

---

## 7. `RQ4`: Test Quality, Post-Review Force-Push Rework, and `AgenticFlict` Conflict Tax

### 7.1 Clean `AgenticPRs` Evaluation: Resolving Non-Source Artifacts and Testing Assertion Density
In raw `AgenticPRs` matching, `1,798` pull requests touch **zero source files (`src_files_count == 0`)**—`78.0%` (`1,402/1,798`) of which carry `adapted=true` yet suffer only `0.22%` (`4/1,798`) source-file SZZ attribution simply because non-source/test-only PRs cannot trigger source-file co-churn. Removing those `1,798` `src_files_count == 0` artifacts leaves **`16,236` clean matched `AgenticPRs x SZZ` PRs** (`12,837` Human / `3,399` Agent; **`n = 16,214, G = 60`** in informative repository fixed-effects logit).

Under clean repository FEs and hotspot controls (`log_hs OR = 3.479, p = 1.15e-160`), **raw unadjusted `adapted=true` (`62.77%` vs. `54.72%`) and `assertions=6+` (`62.69%` vs. `57.91%`) flip or vanish**:
- **`adapted` Test Flag:** Collapses completely to null (**`OR = 0.982 [0.891, 1.082]`, `p = 0.7106`**; `Cold_Clean n = 6,409, G = 58`: **`OR = 1.010 [0.862, 1.184]`, `p = 0.9027`**).
- **Substantive Assertion Density (`assert_ge6`):** Becomes **modestly protective (`OR = 0.872 [0.774, 0.982]`, `p = 0.0236`)** (`Cold_Clean`: `OR = 0.866 [0.744, 1.009]`, `p = 0.0647`, exemplified cleanly by `VIG-07`: `binarywang/WxJava#3655`, cold file, `16` assertions, `0` post-merge bugfixes).

### 7.2 Post-Review Force-Push Rework Versus Blind History Rewriting
Across `2,688` clean reviewed `AIDev` PRs (**`n = 2,437, G = 88`** in informative repository FE Logit; `n = 2,049, G = 87` excl. `hmislk/hmis`), **reworking a pull request via force-push *after* receiving human review comments predicts sharply lower 30-day defect escape** (Table 7):
- **`post_review_force_pushed` (`All_Clean`, `G = 88`):** **`OR = 0.555 [0.327, 0.943]` (`p = 0.0293`)** (`Excl hmislk/hmis`: `OR = 0.560 [0.332, 0.945]`, `p = 0.0299`).
- **Cold Files & `Compiled_Systems`:** Protection intensifies inside **`Cold_Files_Only` (`n = 1,103, G = 69`: `OR = 0.291 [0.130, 0.650]`, `p = 0.0026`)** and **`Compiled_Systems` (`n = 583, G = 31`: `OR = 0.245 [0.074, 0.812]`, `p = 0.0214`)**.
- **Specificity Check (`any_force_pushed`):** By contrast, `any_force_pushed` regardless of review timing is **null (`OR = 0.821 [0.544, 1.238]`, `p = 0.3470`)**. Iterative rework *triggered by human review*, not pre-review squashing, drives the reliability gain.

### 7.3 The `AgenticFlict` Upfront Merge-Conflict Tax (`4,708` Repos / `12,564` PRs)
Evaluating `12,564` target-language PRs across `4,708` global repositories in `AgenticFlict` [@Ogenrwot2026AgenticFlict] (note: `99.8%` of conflicting PRs in `AgenticFlict` are open or closed unmerged, preventing direct SZZ pairing on merged PRs) exposes a major coordination externality for systems languages: **`Compiled_Systems` PRs suffer `40.87%` (`2,603/6,369`) merge conflicts (`Go` `40.10%`, `Rust` `41.83%`) versus `22.13%` (`1,371/6,195`) in `Managed_OO` (`Java` `20.72%`, `C#` `23.27%`)**—a **`+18.74 pp`** gap translating to **`OR = 2.322 [1.596, 3.378]` (`p = 1.06e-05`)** under repository-clustered logistic regression (`Rust OR = 2.873, p = 4.64e-11`; `Go OR = 2.393, p = 0.0147`).

### Table 7. Clean `AgenticPRs` Test Quality, Post-Review Force-Push Rework, and Global `AgenticFlict` Regressions (`RQ4`)

| Regression Model & Cohort | Clusters `G` / `N` | Focal Predictor | Adjusted `OR` `[95% CI]` | Cluster `p` (`t_{G-1}` `p`) | Empirical Takeaway |
| :--- | :---: | :--- | :---: | :---: | :--- |
| **`AgenticPRs` `All_Clean` FE Logit** (`m04`) | `G=60` / `16,214` | `adapted` / `trivial` | `0.982 [0.891, 1.082]` / `1.024` | `0.7106` / `0.6909` | Symbol-adapted test presence alone is null |
| ↳ Same Model (`All_Clean` FE Logit) | `G=60` / `16,214` | **`assert_ge6`** (`6+` assertions) | **`0.872 [0.774, 0.982]`** | **`0.0236`** (`0.0273`) | High assertion density modestly protective |
| ↳ Same Model (`Cold_Clean` FE Logit) | `G=58` / `6,409` | `assert_ge6` / `adapted` | `0.866 [0.744, 1.009]` / `1.010` | `0.0647` / `0.9027` | Hotspot `log_hs OR=3.479` (`p=1.15e-160`) |
| **`AIDev` Rework `All_Clean` FE Logit** (`m04`) | `G=88` / `2,437` | **`post_review_force_pushed`** | **`0.555 [0.327, 0.943]`** | **`0.0293`** (`0.0321`) | Post-review rework cuts 30d SZZ nearly in half |
| ↳ Same Model (`Excl_hmislk_hmis` FE Logit) | `G=87` / `2,049` | `post_review_force_pushed` / `any_fp` | `0.560 [0.332, 0.945]` / `0.821` | `0.0299` / `0.3470` | Timing matters: unprompted force-push is null |
| ↳ Same Model (`Cold_Files_Only` FE Logit) | `G=69` / `1,103` | **`post_review_force_pushed`** | **`0.291 [0.130, 0.650]`** | **`0.0026`** (`0.0037`) | Strongest in unperturbed cold modules |
| **`AgenticFlict` Global Regime Logit** (`m04`) | `G=4,708` / `12,564` | **`is_compiled_systems`** | **`2.322 [1.596, 3.378]`** | **`1.06e-05`** | `40.87%` vs. `22.13%` conflict rate |
| ↳ Language-Dummy Model (`m04`) | `G=4,708` / `12,564` | `is_rust` / `is_go` (vs. Java) | **`2.873`** / **`2.393`** | `4.64e-11` / `0.0147` | `Rust` & `Go` face sharp merge contention |

![Figure 4](figures/fig4_agenticflict_and_review_rework.png)
*Figure 4: Global `AgenticFlict` merge-conflict tax (`4,708` repos, `12,564` PRs: `40.87%` vs. `22.13%`, `OR = 2.322`) and actionable verification levers (`assert_ge6 OR = 0.872` in clean `AgenticPRs`, `post_review_force_pushed OR = 0.555` / Cold `OR = 0.291` in `AIDev`).*

---

## 8. Prescriptive Modernization Decision Framework (`Modularize Hotspots Before Rewriting`)

Synthesizing my three-scale refutation of both language-rewrite hype and compiler-shield silver bullets yields an operational **Modernization Decision Matrix** (also serving as the foundation for a companion practitioner volume):

| Enterprise Decision Scenario | Audited `181`-Repo + `4,708`-Repo Empirical Evidence (Scope A) | Prescriptive Architectural Guidance |
| :--- | :--- | :--- |
| **1. Brownfield Java / `.NET` Monolith Considering a Rust/Go Rewrite "For AI Safety"** | Pooled within-repo parity holds (`FE OR = 1.113, p = 0.556`; `Cox HR = 0.938, p = 0.480`; `agent_x_Managed_OO OR = 0.977, p = 0.924`), while `Compiled_Systems` pays **`2.32x`** higher upfront merge-conflict odds (`40.87%` vs. `22.13%`, `p = 1.06e-05`), Rust shifts `35.51%` of agent fixes into async/lifetime concurrency, and translation verification carries steep overhead [@Zhou2025SACTOR]. | **Reject hype-driven Rust/Go rewrites for AI reliability.** Language choice grants zero universal defect immunity and trades runtime wiring churn for nearly `2x` merge-conflict contention. |
| **2. Treating `-Werror`, `ArchUnit`, `NullAway`, or Analyzers as Defect-Escape Silver Bullets** | The raw `-45.32 pp` Java shield gap is a **Selection Mirage**: under maturity controls (`G = 44`), `-Werror` (`HR = 0.995`), `ArchUnit` (`HR = 1.136`), `NullAway` (`HR = 0.862`), and analyzers (`HR = 0.867`) all collapse to null (`p >= 0.233`), corroborated by `6`-switcher DiD (`HR = 0.943` / `1.110`). Instead, **`log_repo_age_days` (`HR = 0.653, p = 0.00037`)** and **`log_pre_pr_90d_authors` (`HR = 0.807, p = 0.035`)** drive stability. | **Deploy static shields as build hygiene, not defect-escape magic.** Compiler strictness and fitness rules encode mature engineering discipline, but they cannot substitute for codebase stability, ownership depth, and architectural modularity. |
| **3. Ultra-Large Enterprise Monorepos & Hotspot God Files (`pre_pr_30d_hotspot_fixes > 0`)** | Java's excess agent hazard (`FE OR = 1.421`, `Cox HR = 1.230`) concentrates inside `Enterprise_DI_Or_LargeMonorepo` (`Cox HR = 1.236, p = 0.0045`) and vanishes once `hmislk` + Top-3 monorepos (`StarRocks`, `DataHub`, `Camunda`) are excluded (`FE OR = 0.980, Cox HR = 1.062`). Globally, **hotspots multiply SZZ odds `3.17x`** (`p = 2.19e-54`) and **cross-package touches multiply odds `1.40x`** (`p = 0.0037`). | **Prioritize hotspot decomposition and modular boundary isolation.** Slice volatile god modules behind Hexagonal / Strangler ports [@Parnas1972; @OReilly2023Residuality], restrict autonomous cross-package blast radius, and gate hotspot edits behind veteran review. |
| **4. Test Suites & Review-Driven Refinement Loops** | Under clean FE Logit (`n = 16,214, G = 60`), `adapted` alone is null (`OR = 0.982`), while substantive assertion density (`assert_ge6`) reduces escape (`OR = 0.872, p = 0.0236`). Crucially, **post-review force-push rework** cuts 30d SZZ nearly in half (**`OR = 0.555, p = 0.0293`**; **Cold Files `OR = 0.291, p = 0.0026`**). | **Enforce substantive behavioral assertions and iterative review rework.** Optimize CI/review workflows for tight human-review feedback loops rather than raw PR throughput or shallow test-presence checkboxes. |

---

## 9. Threats to Validity and Scope B Archival Boundary

1. **Construct Validity — File-Only SZZ Co-Churn:** Shared multi-contributor enterprise classes inflate file-level SZZ counts (`66.67%`–`73.33%` file-only FP in Java vs. `46.67%` in Rust). I bound this threat via `240` round-robin `git blame` audits across `110` repos plus `30` `Other_Java` audits (`21` repos), proving zero anti-agent blame bias (`p >= 0.100`).
2. **Construct Validity — Explicitly Disclosed Caveat #1 (Polyglot Submodule Shield Attribution):** In two multi-language monorepos (`microsoft/typespec` and `valkey-io/valkey-glide`), repository-level `HEAD` build scanning (`m01`) assigns `Tier 3` strict/static-analyzer flags across shared TypeScript/Rust/Java subtrees rather than isolating Java-only build modules. Language-scoped submodule shield attribution is delegated to the follow-on Scope B journal extension.
3. **Internal Validity — Selection Confounding, `BareGit` Equivalence, and Supplementary DiD Framing:** Mature-team selection induces large naive cross-sectional shield gaps (`-45.32 pp` Java). Controlling for `log_repo_age_days` and `log_pre_pr_90d_authors`, validating `BareGit_SameWindow_Human` equivalence (`HR = 0.978, p = 0.677`), and running the supplementary `6`-switcher longitudinal DiD (`within_switcher HR = 0.943`, `twoway_did HR = 1.110`) eliminate baseline distortion. I frame the `6`-switcher DiD explicitly as a supplementary longitudinal falsification check rather than a standalone high-powered causal trial.
4. **Statistical Conclusion Validity — Explicitly Disclosed Caveat #2 (Non-Top-3 Java Paired Power):** Excluding `hmislk/hmis` plus the Top-3 enterprise monorepos (`StarRocks`, `DataHub`, `Camunda`) leaves `24` paired Java repositories (`809` human / `143` coding-agent PRs; `Cox n = 894, cl = 19`). While point estimates sit squarely at null parity (`Hu 34.98%` vs. `Ag 35.66%`, `FE OR = 0.980`, `Cox HR = 1.062 [0.820, 1.375]`), `n_ag = 143` cannot rule out modest (`< 20%`) hazard shifts without wider sampling.
5. **External Validity and Scope B Archival Extension:** Scope A covers `118.8%` of `AIDev` curated Java (`57` vs. `48` repos) alongside stratified samples of `C#` (`30/140`), `Go` (`31/151`), and `Rust` (`30/105`), plus `4,708` global `AgenticFlict` repos. Symmetric `~280`–`320`-repo census expansion (`G >= 50` paired repositories per language in `C#`, `Go`, and `Rust`), cross-language `BareGit_SameWindow_Human` extension, expanded DiD switchers, and submodule-scoped shield attribution remain cleanly partitioned into **Scope B** for archival *IEEE TSE* / *EMSE* submission.

---

## 10. Conclusion and Data Availability

Enterprise teams do not need to rewrite Java or `.NET` systems into Rust or Go to deploy coding agents safely—nor can they rely on `-Werror` or `ArchUnit` flags alone as causal defect-escape shields. Across `4,708` global `AgenticFlict` repositories, `181` locally cloned bare-git repositories (`20,914` clean PRs, `8,783` clean target-language PRs), and `240` line-level `git blame` audits across `110` repositories, coding agents match human engineers' post-merge defect rates inside every language regime (`Pooled FE OR = 1.113`, `p = 0.556`; `Pooled Cox HR = 0.938`, `p = 0.480`). Java's residual hazard concentrates inside ultra-large distributed monorepos (`Cox HR = 1.236`, `p = 0.0045`) and vanishes across `24` remaining paired Java projects (`FE OR = 0.980`, `p = 0.927`), while the dramatic `-45.32 pp` Java compiler-shield drop collapses completely once repository age (`HR = 0.6531`, `p = 0.00037`) and contributor breadth (`HR = 0.8071`, `p = 0.035`) enter the model. Real defect reduction comes from **decomposing hotspot god files (`OR = 3.168`), bounding cross-package blast radius (`OR = 1.399`), enforcing substantive test assertions (`assert_ge6 OR = 0.872`), and tightening post-review rework loops (`OR = 0.555`; Cold Files `OR = 0.291`)**.

All canonical Scope A statistical ledgers and attrition conservation counts (`181` clones, `23104` raw rows, `20914` clean PRs, `8783` target-language PRs, `8677` paired Cox PRs, `4719` classified bugfix diffs, `16236` clean `AgenticPRs` matches, `240` line-blame audits, `169` BH-FDR hypotheses, `97` passing integrity checks) are frozen in `replication/results/attrition_summary.json`, `replication/results/polyglot_statistical_synthesis.json`, and `replication/results/polyglot_sensitivity_and_tooling_summary.json`.

---

## References
