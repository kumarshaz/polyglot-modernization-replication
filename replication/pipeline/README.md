---
title: "Standalone Empirical Pipeline: Mirages of Language and Compiler Shields"
intent: "Documents the self-contained modules (m00–m06), orchestrator, and 97-check empirical integrity verifier included in replication/pipeline/ for the 181-repo Scope A release."
type: "reference"
status: "active"
skills_applied:
  - "empirical-methodologist"
last_updated: "2026-12-02"
---

# Standalone Pipeline Engine (`replication/pipeline/`)

- `config/paths.py`, `config/guardrail_signatures.py`, `config/polyglot_manifest.toml` — Zero-API standalone configuration and deterministic `HEAD` build-shield & diff-mechanism signatures (`ArchUnit`, `NetArchTest`, `<Nullable>enable</Nullable>`, `NullAway`, `-Werror`, Roslyn, ErrorProne, SpotBugs, Checkstyle, `cargo clippy -D warnings`, `golangci-lint`, `go vet`).
- `src/m00_clone_polyglot_tier2.py` — Anonymous HTTPS `--bare --filter=blob:none` roster builder and cloner (`181` repos: `57` Java, `30` C#, `31` Go, `30` Rust, `33` `AgenticPRs` other-language repos).
- `src/m01_extract_compiler_and_arch_shields.py` — Pure-local `git ls-tree` / `git cat-file --batch` fingerprinter across build and CI configs (`181 / 181` repos + `248` longitudinal shield timeline rows).
- `src/m02_paired_polyglot_szz_engine.py` — Revert-safe bare-git SZZ tracer across `14d/30d/60d/90d` windows, cold-file hotspot histories, and validated `BareGit_SameWindow_Human` Java pairing (`+801` human PRs across `23` Java repos).
- `src/m03_bugfix_diff_mechanism_miner.py` — Local unified-diff bugfix mechanism classifier (`4,719` unfiltered / `4,642` clean target-language bugfix diffs).
- `src/m03b_polyglot_line_blame_calibration.py` — Stratified bounded line-level `git blame` SZZ false-positive calibrator (`N = 240` across `110` unique repos).
- `src/m04_test_adaptedness_and_forcepush.py` — `AgenticPRs` (`16,236` clean matched PRs) test adaptedness & assertion density, post-review `head_ref_force_pushed` rework (`2,437` clean PRs), and `AgenticFlict` (`12,564` PRs across `4,708` repos).
- `src/m05_statistical_synthesis_and_report.py` — Paired Mantel-Haenszel, repo fixed-effects logit with Lin–Wei clustered SEs, repo-stratified & Between-Within Cox PH, BH-FDR (`169` hypotheses), and `POLYGLOT_MODERNIZATION_REPORT.md`.
- `src/m06_polyglot_sensitivity_and_tooling.py` — Leave-one-repo-out invariance, Java architectural stratification (`Enterprise_DI_Or_LargeMonorepo` vs. `Java_Excl_hmislk_Top3`), `BareGit` provenance parity (`HumanOnly_BareGitShift`), maturity-controlled component Cox PH (`G = 44` Java clusters), `6`-switcher DiD, `Other_Java` line-blame sensitivity (`N = 30`), and traceable GitHub vignettes.
- `tests/test_polyglot_integrity.py` — `97`-assertion AST zero-fabrication, YAML frontmatter, censoring monotonicity, BareGit hygiene, and regression convergence test suite.
