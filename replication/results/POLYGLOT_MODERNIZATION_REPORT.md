---
title: "Track 2 Polyglot Modernization & Compiler Shields Statistical Synthesis Report"
intent: "Synthesizes paired intra-repository bare-git SZZ, compensatory deterministic compiler/fitness-function shields, bugfix diff mechanism decomposition, AgenticPRs test adaptedness/force-push hazards, fixed-effects logistic regressions, and G-01 through G-05 gap-closure audits for Scope A."
type: "study-protocol"
status: "active"
skills_applied:
  - "empirical-methodologist"
  - "skeptic-architect"
last_updated: "2026-12-03"
---

# Track 2 Polyglot Modernization & Compiler Shields: Statistical Synthesis Report

- **Generated (UTC):** `2026-12-03T04:08:51Z`
- **Primary Cohort Hygiene (`uncensored_30d == 1` + Clean Source Cohort):** `20,914` clean retained / `23,104` raw ledger rows (`1` censored excluded; `1,946` non-source `src_files_count==0` excluded; `186` human-baseline bots excluded; `57` docs/tutorial repo PRs excluded)
- **Multiple-Testing Control:** Benjamini-Hochberg FDR across `169` hypotheses (`37` with `q < 0.05`, `34` with `q < 0.01`)

## 1. Input Provenance & Reproducibility

| Artifact | Exists | Size (bytes) | SHA-256 Prefix |
| :--- | :---: | :---: | :--- |
| `polyglot_szz_pr_ledger` (`polyglot_szz_pr_ledger.csv`) | True | 20,723,320 | `88528df70a9e7b27...` |
| `tier2_clone_summary` (`tier2_clone_summary.json`) | True | 9,965 | `8be0cb59c74d5c6e...` |
| `polyglot_compiler_shields_summary` (`polyglot_compiler_shields_summary.json`) | True | 40,606 | `fe2126a81e07ee84...` |
| `polyglot_bugfix_mechanisms_summary` (`polyglot_bugfix_mechanisms_summary.json`) | True | 682,833 | `71f17423e298b7f2...` |
| `polyglot_line_blame_calibration_summary` (`polyglot_line_blame_calibration_summary.json`) | True | 28,936 | `7dbd73c42defc966...` |
| `polyglot_test_adaptedness_and_forcepush_summary` (`polyglot_test_adaptedness_and_forcepush_summary.json`) | True | 460,789 | `51711abe69db236a...` |

## 2. Gap Closure Audit (`G-01`–`G-05`)

| Gap ID | Prior Baseline | Target Threshold | Observed (Track 2) | Status |
| :---: | :--- | :--- | :--- | :---: |
| **G-01** (Missing Paired Java Human Baseline) | Java Human N=0, Java Agent N=241 | >=15 shared repos, >=250 human & >=250 agent PRs | shared_repos_min1=28, paired_human_prs=2908, paired_agent_prs=635, shared_repos_min3=17 | **CLOSED** |
| **G-02** (Underpowered C# (.NET) & Go Human Baselines) | C# Human N=56, Go Human N=48 | >=15 shared repos & >=250 paired human PRs each in C# and Go | csharp_shared_repos_min1=25, csharp_paired_human_prs=1043, csharp_paired_agent_prs=649, go_shared_repos_min1=27, go_paired_human_prs=535, go_paired_agent_prs=483 | **CLOSED** |
| **G-03** (Zero Measurement of Compensatory Architectural Guardrails) | 0% language-specific fitness/compiler shield fingerprinting | 100% cloned target repos fingerprinted at HEAD + Java/.NET High vs Low Shield stratification | fingerprinted_repos=181, total_cloned_repos=181, coverage_pct=100.0, managed_oo_high_shield_repos=51 | **CLOSED** |
| **G-04** (Missing Mechanism Decomposition (Framework Magic vs Type Safety)) | 0% diff-level mechanism classification | 100% of SZZ bugfix diffs classified across Java/C#/Go/Rust | classified_bugfix_diffs=4719, total_szz_bugfix_diffs=4719, coverage_pct=100.0 | **CLOSED** |
| **G-05** (Underpowered Agent::adapted_true & Force-Push Coupling) | AgenticPRs x SZZ N=189 (adapted_true N=27, Power 29%) | N>=400 matched AgenticPRs TQ x SZZ (>=85% power) | matched_agentic_tq_szz_n=16236, all_matched_adapted_power_pct=100.0, coding_agent_adapted_power_pct=99.67, cold_files_adapted_power_pct=58.48, compiled_systems_adapted_power_pct=49.24, max_stratum_power_pct=100.0, sample_target_met=True, power_target_met=True | **CLOSED** |

## 3. RQ1: Paired Intra-Repository Mantel-Haenszel (`Java`, `C#`, `Go`, `Rust`)

Strictly restricted to shared repositories hosting both `Coding_Agent` and `Human_Engineer` PRs within each stratum (`>= 1` per arm primary; `>= 3` per arm sensitivity).

| Language / Regime | Stratum | Window | Min/Arm | Shared Repos | Human SZZ (k/n, %, 95% CI) | Agent SZZ (k/n, %, 95% CI) | Diff (pp) | OR_MH (95% CI) | CMH / Z p | BH-FDR q | Power |
| :--- | :--- | :---: | :---: | :---: | :--- | :--- | :---: | :--- | :---: | :---: | :---: |
| Java | All_Paired | szz_bugfix_30d | 1 | 28 | 1388/2908 (47.73%, [45.9, 49.5]) | 495/635 (77.95%, [74.6, 81.0]) | +30.22 | 1.315 (0.985–1.756) | 0.0728 | 0.2675 | 100.0% |
| Java | All_Paired | szz_bugfix_14d | 1 | 28 | 1041/2908 (35.80%, [34.1, 37.6]) | 407/635 (64.09%, [60.3, 67.7]) | +28.30 | 1.008 (0.772–1.316) | 0.9551 | 0.9972 | 100.0% |
| Java | All_Paired_Min3 | szz_bugfix_30d | 3 | 17 | 1326/2708 (48.97%, [47.1, 50.9]) | 475/591 (80.37%, [77.0, 83.4]) | +31.41 | 1.316 (0.979–1.770) | 0.0797 | 0.2806 | 100.0% |
| Java | Cold_Files_Only | szz_bugfix_30d | 1 | 26 | 348/1283 (27.12%, [24.8, 29.6]) | 139/244 (56.97%, [50.7, 63.0]) | +29.84 | 1.281 (0.849–1.932) | 0.2797 | 0.5312 | 100.0% |
| Java | Cold_Files_Only | szz_bugfix_14d | 1 | 26 | 222/1283 (17.30%, [15.3, 19.5]) | 106/244 (43.44%, [37.4, 49.7]) | +26.14 | 1.040 (0.658–1.643) | 0.9598 | 0.9972 | 100.0% |
| Java | Cold_Files_Only_Min3 | szz_bugfix_30d | 3 | 13 | 312/1107 (28.18%, [25.6, 30.9]) | 118/204 (57.84%, [51.0, 64.4]) | +29.66 | 1.134 (0.729–1.766) | 0.6554 | 0.8391 | 100.0% |
| Java | Target_Ext_Verified | szz_bugfix_30d | 1 | 17 | 826/1592 (51.88%, [49.4, 54.3]) | 346/405 (85.43%, [81.7, 88.5]) | +33.55 | 1.428 (0.941–2.167) | 0.1062 | 0.3323 | 100.0% |
| Java | Target_Ext_Verified | szz_bugfix_14d | 1 | 17 | 631/1592 (39.64%, [37.3, 42.1]) | 285/405 (70.37%, [65.8, 74.6]) | +30.73 | 0.817 (0.561–1.190) | 0.3384 | 0.6061 | 100.0% |
| Java | Target_Ext_Verified_Min3 | szz_bugfix_30d | 3 | 9 | 782/1432 (54.61%, [52.0, 57.2]) | 341/393 (86.77%, [83.1, 89.8]) | +32.16 | 1.335 (0.861–2.072) | 0.2265 | 0.4567 | 100.0% |
| C# | All_Paired | szz_bugfix_30d | 1 | 25 | 378/1043 (36.24%, [33.4, 39.2]) | 216/649 (33.28%, [29.8, 37.0]) | -2.96 | 0.855 (0.680–1.075) | 0.2011 | 0.4416 | 23.8% |
| C# | All_Paired | szz_bugfix_14d | 1 | 25 | 266/1043 (25.50%, [22.9, 28.2]) | 157/649 (24.19%, [21.1, 27.6]) | -1.31 | 0.868 (0.675–1.116) | 0.2981 | 0.5476 | 9.3% |
| C# | All_Paired_Min3 | szz_bugfix_30d | 3 | 18 | 372/1026 (36.26%, [33.4, 39.2]) | 203/619 (32.79%, [29.2, 36.6]) | -3.46 | 0.855 (0.678–1.076) | 0.2012 | 0.4416 | 29.9% |
| C# | Cold_Files_Only | szz_bugfix_30d | 1 | 23 | 180/702 (25.64%, [22.6, 29.0]) | 109/447 (24.38%, [20.6, 28.6]) | -1.26 | 0.889 (0.655–1.205) | 0.4919 | 0.7351 | 7.7% |
| C# | Cold_Files_Only | szz_bugfix_14d | 1 | 23 | 125/702 (17.81%, [15.2, 20.8]) | 72/447 (16.11%, [13.0, 19.8]) | -1.70 | 0.748 (0.523–1.070) | 0.1315 | 0.3939 | 11.6% |
| C# | Cold_Files_Only_Min3 | szz_bugfix_30d | 3 | 15 | 175/688 (25.44%, [22.3, 28.8]) | 97/419 (23.15%, [19.4, 27.4]) | -2.29 | 0.893 (0.655–1.219) | 0.5232 | 0.7578 | 13.8% |
| C# | Target_Ext_Verified | szz_bugfix_30d | 1 | 22 | 283/798 (35.46%, [32.2, 38.9]) | 166/483 (34.37%, [30.3, 38.7]) | -1.10 | 0.877 (0.673–1.143) | 0.3676 | 0.6266 | 6.8% |
| C# | Target_Ext_Verified | szz_bugfix_14d | 1 | 22 | 201/798 (25.19%, [22.3, 28.3]) | 126/483 (26.09%, [22.4, 30.2]) | +0.90 | 0.951 (0.713–1.270) | 0.7904 | 0.9407 | 6.5% |
| C# | Target_Ext_Verified_Min3 | szz_bugfix_30d | 3 | 13 | 274/781 (35.08%, [31.8, 38.5]) | 160/460 (34.78%, [30.6, 39.2]) | -0.30 | 0.896 (0.685–1.172) | 0.4631 | 0.7169 | 5.1% |
| Go | All_Paired | szz_bugfix_30d | 1 | 27 | 155/535 (28.97%, [25.3, 33.0]) | 304/483 (62.94%, [58.5, 67.1]) | +33.97 | 1.179 (0.808–1.719) | 0.4323 | 0.6811 | 100.0% |
| Go | All_Paired | szz_bugfix_14d | 1 | 27 | 102/535 (19.07%, [16.0, 22.6]) | 234/483 (48.45%, [44.0, 52.9]) | +29.38 | 1.198 (0.803–1.790) | 0.4275 | 0.6811 | 100.0% |
| Go | All_Paired_Min3 | szz_bugfix_30d | 3 | 17 | 146/507 (28.80%, [25.0, 32.9]) | 297/464 (64.01%, [59.5, 68.2]) | +35.21 | 1.095 (0.740–1.620) | 0.7146 | 0.8946 | 100.0% |
| Go | Cold_Files_Only | szz_bugfix_30d | 1 | 21 | 65/364 (17.86%, [14.3, 22.1]) | 68/171 (39.77%, [32.7, 47.2]) | +21.91 | 1.069 (0.612–1.868) | 0.9258 | 0.9972 | 100.0% |
| Go | Cold_Files_Only | szz_bugfix_14d | 1 | 21 | 35/364 (9.62%, [7.0, 13.1]) | 46/171 (26.90%, [20.8, 34.0]) | +17.29 | 1.237 (0.646–2.369) | 0.6318 | 0.8277 | 99.9% |
| Go | Cold_Files_Only_Min3 | szz_bugfix_30d | 3 | 12 | 60/347 (17.29%, [13.7, 21.6]) | 37/107 (34.58%, [26.2, 44.0]) | +17.29 | 1.102 (0.609–1.992) | 0.8607 | 0.9786 | 95.1% |
| Go | Target_Ext_Verified | szz_bugfix_30d | 1 | 22 | 140/465 (30.11%, [26.1, 34.4]) | 212/313 (67.73%, [62.4, 72.7]) | +37.62 | 1.413 (0.897–2.225) | 0.1506 | 0.4241 | 100.0% |
| Go | Target_Ext_Verified | szz_bugfix_14d | 1 | 22 | 92/465 (19.78%, [16.4, 23.6]) | 167/313 (53.35%, [47.8, 58.8]) | +33.57 | 1.434 (0.892–2.304) | 0.1654 | 0.4366 | 100.0% |
| Go | Target_Ext_Verified_Min3 | szz_bugfix_30d | 3 | 13 | 129/440 (29.32%, [25.3, 33.7]) | 201/290 (69.31%, [63.8, 74.3]) | +39.99 | 1.358 (0.838–2.199) | 0.2378 | 0.4728 | 100.0% |
| Rust | All_Paired | szz_bugfix_30d | 1 | 28 | 914/1292 (70.74%, [68.2, 73.2]) | 494/808 (61.14%, [57.7, 64.4]) | -9.60 | 0.832 (0.641–1.081) | 0.1824 | 0.4382 | 99.5% |
| Rust | All_Paired | szz_bugfix_14d | 1 | 28 | 782/1292 (60.53%, [57.8, 63.2]) | 430/808 (53.22%, [49.8, 56.6]) | -7.31 | 0.832 (0.649–1.067) | 0.1613 | 0.4366 | 90.9% |
| Rust | All_Paired_Min3 | szz_bugfix_30d | 3 | 24 | 911/1281 (71.12%, [68.6, 73.5]) | 490/791 (61.95%, [58.5, 65.3]) | -9.17 | 0.827 (0.636–1.076) | 0.1705 | 0.4382 | 99.0% |
| Rust | Cold_Files_Only | szz_bugfix_30d | 1 | 25 | 147/375 (39.20%, [34.4, 44.2]) | 83/295 (28.14%, [23.3, 33.5]) | -11.06 | 0.959 (0.640–1.438) | 0.9193 | 0.9972 | 85.5% |
| Rust | Cold_Files_Only | szz_bugfix_14d | 1 | 25 | 108/375 (28.80%, [24.4, 33.6]) | 61/295 (20.68%, [16.4, 25.7]) | -8.12 | 0.870 (0.567–1.336) | 0.5851 | 0.8095 | 67.9% |
| Rust | Cold_Files_Only_Min3 | szz_bugfix_30d | 3 | 14 | 121/329 (36.78%, [31.8, 42.1]) | 62/246 (25.20%, [20.2, 31.0]) | -11.57 | 0.931 (0.600–1.443) | 0.8280 | 0.9610 | 84.7% |
| Rust | Target_Ext_Verified | szz_bugfix_30d | 1 | 26 | 843/1138 (74.08%, [71.5, 76.5]) | 447/649 (68.88%, [65.2, 72.3]) | -5.20 | 0.822 (0.607–1.113) | 0.2265 | 0.4567 | 65.0% |
| Rust | Target_Ext_Verified | szz_bugfix_14d | 1 | 26 | 725/1138 (63.71%, [60.9, 66.5]) | 389/649 (59.94%, [56.1, 63.6]) | -3.77 | 0.798 (0.601–1.060) | 0.1328 | 0.3939 | 35.1% |
| Rust | Target_Ext_Verified_Min3 | szz_bugfix_30d | 3 | 19 | 837/1123 (74.53%, [71.9, 77.0]) | 437/626 (69.81%, [66.1, 73.3]) | -4.72 | 0.828 (0.610–1.124) | 0.2486 | 0.4834 | 56.2% |
| Managed_OO | All_Paired | szz_bugfix_30d | 1 | 53 | 1766/3951 (44.70%, [43.1, 46.2]) | 711/1284 (55.37%, [52.6, 58.1]) | +10.68 | 1.008 (0.843–1.206) | 0.9639 | 0.9972 | 100.0% |
| Managed_OO | All_Paired | szz_bugfix_14d | 1 | 53 | 1307/3951 (33.08%, [31.6, 34.6]) | 564/1284 (43.93%, [41.2, 46.6]) | +10.85 | 0.931 (0.775–1.118) | 0.4709 | 0.7169 | 100.0% |
| Managed_OO | All_Paired_Min3 | szz_bugfix_30d | 3 | 35 | 1698/3734 (45.47%, [43.9, 47.1]) | 678/1210 (56.03%, [53.2, 58.8]) | +10.56 | 1.005 (0.838–1.205) | 0.9946 | 0.9972 | 100.0% |
| Managed_OO | Cold_Files_Only | szz_bugfix_30d | 1 | 49 | 528/1985 (26.60%, [24.7, 28.6]) | 248/691 (35.89%, [32.4, 39.5]) | +9.29 | 1.008 (0.789–1.289) | 0.9972 | 0.9972 | 99.5% |
| Managed_OO | Cold_Files_Only | szz_bugfix_14d | 1 | 49 | 347/1985 (17.48%, [15.9, 19.2]) | 178/691 (25.76%, [22.6, 29.1]) | +8.28 | 0.846 (0.637–1.122) | 0.2714 | 0.5211 | 99.5% |
| Managed_OO | Cold_Files_Only_Min3 | szz_bugfix_30d | 3 | 28 | 487/1795 (27.13%, [25.1, 29.2]) | 215/623 (34.51%, [30.9, 38.3]) | +7.38 | 0.965 (0.748–1.246) | 0.8346 | 0.9610 | 93.1% |
| Managed_OO | Target_Ext_Verified | szz_bugfix_30d | 1 | 39 | 1109/2390 (46.40%, [44.4, 48.4]) | 512/888 (57.66%, [54.4, 60.9]) | +11.26 | 1.009 (0.808–1.261) | 0.9796 | 0.9972 | 100.0% |
| Managed_OO | Target_Ext_Verified | szz_bugfix_14d | 1 | 39 | 832/2390 (34.81%, [32.9, 36.7]) | 411/888 (46.28%, [43.0, 49.6]) | +11.47 | 0.898 (0.715–1.129) | 0.3904 | 0.6344 | 100.0% |
| Managed_OO | Target_Ext_Verified_Min3 | szz_bugfix_30d | 3 | 22 | 1056/2213 (47.72%, [45.6, 49.8]) | 501/853 (58.73%, [55.4, 62.0]) | +11.02 | 0.999 (0.795–1.255) | 0.9926 | 0.9972 | 100.0% |
| Compiled_Systems | All_Paired | szz_bugfix_30d | 1 | 55 | 1069/1827 (58.51%, [56.2, 60.8]) | 798/1291 (61.81%, [59.1, 64.4]) | +3.30 | 0.931 (0.751–1.154) | 0.5406 | 0.7743 | 45.8% |
| Compiled_Systems | All_Paired | szz_bugfix_14d | 1 | 55 | 884/1827 (48.39%, [46.1, 50.7]) | 664/1291 (51.43%, [48.7, 54.1]) | +3.05 | 0.920 (0.745–1.137) | 0.4675 | 0.7169 | 38.9% |
| Compiled_Systems | All_Paired_Min3 | szz_bugfix_30d | 3 | 41 | 1057/1788 (59.12%, [56.8, 61.4]) | 787/1255 (62.71%, [60.0, 65.3]) | +3.59 | 0.902 (0.725–1.122) | 0.3735 | 0.6266 | 51.6% |
| Compiled_Systems | Cold_Files_Only | szz_bugfix_30d | 1 | 46 | 212/739 (28.69%, [25.5, 32.0]) | 151/466 (32.40%, [28.3, 36.8]) | +3.72 | 0.996 (0.717–1.382) | 0.9786 | 0.9972 | 27.6% |
| Compiled_Systems | Cold_Files_Only | szz_bugfix_14d | 1 | 46 | 143/739 (19.35%, [16.7, 22.4]) | 107/466 (22.96%, [19.4, 27.0]) | +3.61 | 0.968 (0.677–1.383) | 0.9266 | 0.9972 | 32.2% |
| Compiled_Systems | Cold_Files_Only_Min3 | szz_bugfix_30d | 3 | 26 | 181/676 (26.78%, [23.6, 30.2]) | 99/353 (28.05%, [23.6, 33.0]) | +1.27 | 0.988 (0.695–1.405) | 0.9438 | 0.9972 | 7.2% |
| Compiled_Systems | Target_Ext_Verified | szz_bugfix_30d | 1 | 48 | 983/1603 (61.32%, [58.9, 63.7]) | 659/962 (68.50%, [65.5, 71.4]) | +7.18 | 0.971 (0.756–1.249) | 0.8673 | 0.9786 | 95.8% |
| Compiled_Systems | Target_Ext_Verified | szz_bugfix_14d | 1 | 48 | 817/1603 (50.97%, [48.5, 53.4]) | 556/962 (57.80%, [54.6, 60.9]) | +6.83 | 0.930 (0.730–1.185) | 0.5940 | 0.8095 | 92.0% |
| Compiled_Systems | Target_Ext_Verified_Min3 | szz_bugfix_30d | 3 | 32 | 966/1563 (61.80%, [59.4, 64.2]) | 638/916 (69.65%, [66.6, 72.5]) | +7.85 | 0.954 (0.738–1.235) | 0.7657 | 0.9310 | 97.8% |

### 3.1 RQ1 Auxiliary All-Commit File Turnover & Hard Revert Rates (`All_Paired`, `min >= 1`)

All-commit churn (`100 - file_survival_30d_all_commits_pct`); see `m06` `nq07_file_survival_summary` for bugfix-only 30d survival.

| Language / Regime | Human 14d All-Commit Turnover | Agent 14d All-Commit Turnover | Human 30d All-Commit Turnover | Agent 30d All-Commit Turnover | Human Revert % | Agent Revert % |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| Java | 47.14% | 78.55% | 58.89% | 83.70% | 0.10% | 0.16% |
| C# | 55.95% | 55.51% | 64.53% | 64.22% | 1.53% | 0.77% |
| Go | 48.45% | 54.13% | 59.49% | 66.20% | 0.00% | 0.41% |
| Rust | 66.40% | 57.98% | 77.33% | 66.52% | 0.31% | 0.50% |
| Managed_OO | 49.47% | 66.90% | 60.38% | 73.85% | 0.48% | 0.47% |
| Compiled_Systems | 61.14% | 56.54% | 72.11% | 66.40% | 0.22% | 0.46% |

## 4. RQ2: Bugfix Diff Mechanism Decomposition (`G-04`)

Reported on the Clean Target-Language SZZ+ Bugfix Cohort (`clean_src_gt0_nobot`: `N = 4,642`; unfiltered SZZ+ target diffs `N = 4,719`). For Leave-One-Out `hmislk/hmis` exclusion contrasts, see `m06` `rq2_mechanism_invariance`.

| Language | Author Origin | N Bugfix PRs | Framework/DI/ORM % | Nullability/Option % | Concurrency/Async % | Boundary/Import % | Pure Domain Logic % |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| C# | Coding_Agent | 210 | 13.81% | 23.81% | 28.57% | 11.90% | 21.90% |
| C# | Human_Engineer | 375 | 14.40% | 21.87% | 23.20% | 15.20% | 25.33% |
| Go | Coding_Agent | 302 | 0.00% | 37.75% | 21.19% | 2.32% | 38.74% |
| Go | Human_Engineer | 158 | 0.63% | 44.30% | 13.29% | 0.63% | 41.14% |
| Java | Coding_Agent | 808 | 26.73% | 22.65% | 5.45% | 13.12% | 32.05% |
| Java | Human_Engineer | 1387 | 14.06% | 27.18% | 11.03% | 16.73% | 31.00% |
| Rust | Coding_Agent | 490 | 5.92% | 15.71% | 35.51% | 11.43% | 31.43% |
| Rust | Human_Engineer | 912 | 4.82% | 21.27% | 22.92% | 12.17% | 38.82% |

### 4.1 `Managed_OO` (`Java`/`C#`) vs. `Compiled_Systems` (`Rust`/`Go`) Mechanism Contrasts (Clean Slice)

| Mechanism | Managed_OO (k/n, %) | Compiled_Systems (k/n, %) | Diff (pp) | Z p-value | Fisher p | BH-FDR q | Power |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| `Framework_DI_ORM_Config` | 494/2780 (17.77%) | 74/1862 (3.97%) | -13.80 | 0.00e+00 | 7.88e-51 | 0.00e+00 | 100.0% |
| `Nullability_Option_Boundary` | 692/2780 (24.89%) | 455/1862 (24.44%) | -0.46 | 0.7241 | 0.7286 | 0.7241 | 6.4% |


## 5. RQ3: Compensatory Deterministic Shields (`G-03`) & Rust Parity

`High_Shield` defined as `guardrail_tier >= 2` OR `has_arch_fitness_function == 1` OR `has_strict_compiler_warnings == 1`; `Low_Shield` otherwise (`guardrail_tier <= 1`).

| Scope | Contrast | Arm 1 (Control) | Arm 2 (Treatment) | Diff (pp) | Z p-value | Fisher p | BH-FDR q | Power |
| :--- | :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| Java | Agent_All_High_vs_Low_Shield | Java_Low_Shield_Agent: 729/831 (87.73%) | Java_High_Shield_Agent: 81/191 (42.41%) | -45.32 | 0.00e+00 | 1.85e-37 | 0.00e+00 | 100.0% |
| Java | Agent_Cold_Files_High_vs_Low_Shield | Java_Low_Shield_Cold_Agent: 142/228 (62.28%) | Java_High_Shield_Cold_Agent: 33/116 (28.45%) | -33.83 | 2.96e-09 | 3.85e-09 | 0.00e+00 | 100.0% |
| Java | Agent_High_Shield_Cold_Test_vs_Low_Shield | Java_Low_Shield_Agent: 729/831 (87.73%) | Java_High_Shield_Has_Cold_Test_Agent: 22/71 (30.99%) | -56.74 | 0.00e+00 | 4.11e-25 | 0.00e+00 | 100.0% |
| Java | High_Shield_Cold_Test_vs_Rust_All_Agent | Rust_All_Agent: 494/808 (61.14%) | Java_High_Shield_Has_Cold_Test_Agent: 22/71 (30.99%) | -30.15 | 7.52e-07 | 1.08e-06 | 6.00e-06 | 99.9% |
| Java | High_Shield_Cold_Test_vs_Rust_Cold_Agent | Rust_Cold_Agent: 86/307 (28.01%) | Java_High_Shield_Has_Cold_Test_Agent: 22/71 (30.99%) | +2.97 | 0.6173 | 0.6624 | 0.8277 | 7.8% |
| C# | Agent_All_High_vs_Low_Shield | C#_Low_Shield_Agent: 18/51 (35.29%) | C#_High_Shield_Agent: 198/599 (33.06%) | -2.24 | 0.7445 | 0.7580 | 0.9203 | 6.2% |
| C# | Agent_Cold_Files_High_vs_Low_Shield | C#_Low_Shield_Cold_Agent: 10/31 (32.26%) | C#_High_Shield_Cold_Agent: 99/417 (23.74%) | -8.52 | 0.2863 | 0.2835 | 0.5376 | 17.6% |
| C# | Agent_High_Shield_Cold_Test_vs_Low_Shield | C#_Low_Shield_Agent: 18/51 (35.29%) | C#_High_Shield_Has_Cold_Test_Agent: 68/262 (25.95%) | -9.34 | 0.1716 | 0.1744 | 0.4382 | 26.4% |
| C# | High_Shield_Cold_Test_vs_Rust_All_Agent | Rust_All_Agent: 494/808 (61.14%) | C#_High_Shield_Has_Cold_Test_Agent: 68/262 (25.95%) | -35.18 | 0.00e+00 | 1.40e-23 | 0.00e+00 | 100.0% |
| C# | High_Shield_Cold_Test_vs_Rust_Cold_Agent | Rust_Cold_Agent: 86/307 (28.01%) | C#_High_Shield_Has_Cold_Test_Agent: 68/262 (25.95%) | -2.06 | 0.5817 | 0.6362 | 0.8095 | 8.6% |
| Managed_OO | Agent_All_High_vs_Low_Shield | Managed_OO_Low_Shield_Agent: 747/882 (84.69%) | Managed_OO_High_Shield_Agent: 279/790 (35.32%) | -49.38 | 0.00e+00 | 1.53e-99 | 0.00e+00 | 100.0% |
| Managed_OO | Agent_Cold_Files_High_vs_Low_Shield | Managed_OO_Low_Shield_Cold_Agent: 152/259 (58.69%) | Managed_OO_High_Shield_Cold_Agent: 132/533 (24.77%) | -33.92 | 0.00e+00 | 2.62e-20 | 0.00e+00 | 100.0% |
| Managed_OO | Agent_High_Shield_Cold_Test_vs_Low_Shield | Managed_OO_Low_Shield_Agent: 747/882 (84.69%) | Managed_OO_High_Shield_Has_Cold_Test_Agent: 90/333 (27.03%) | -57.67 | 0.00e+00 | 1.20e-80 | 0.00e+00 | 100.0% |
| Managed_OO | High_Shield_Cold_Test_vs_Rust_All_Agent | Rust_All_Agent: 494/808 (61.14%) | Managed_OO_High_Shield_Has_Cold_Test_Agent: 90/333 (27.03%) | -34.11 | 0.00e+00 | 3.67e-26 | 0.00e+00 | 100.0% |
| Managed_OO | High_Shield_Cold_Test_vs_Rust_Cold_Agent | Rust_Cold_Agent: 86/307 (28.01%) | Managed_OO_High_Shield_Has_Cold_Test_Agent: 90/333 (27.03%) | -0.99 | 0.7802 | 0.7910 | 0.9351 | 5.9% |

### 5.1 Repository Shield Fingerprinting Summary (`m01`)

| Build Language | Repos | Arch Fitness % | Strict Compiler Warnings % | Nullable Enable % | Static Analyzer % |
| :--- | :---: | :---: | :---: | :---: | :---: |
| C# | 30 | 0.0% | 56.7% | 70.0% | 66.7% |
| Go | 33 | 0.0% | 6.1% | 0.0% | 84.8% |
| Java | 61 | 16.4% | 26.2% | 6.6% | 41.0% |
| Multi_Lang | 5 | 0.0% | 40.0% | 20.0% | 60.0% |
| Python | 1 | 0.0% | 0.0% | 0.0% | 0.0% |
| Ruby | 1 | 0.0% | 0.0% | 0.0% | 0.0% |
| Rust | 31 | 0.0% | 87.1% | 6.5% | 87.1% |
| Swift | 1 | 0.0% | 0.0% | 0.0% | 0.0% |
| TypeScript | 18 | 0.0% | 0.0% | 0.0% | 0.0% |

## 6. RQ4: Test Adaptedness (`AgenticPRs`), Post-Review Force-Push & `AgenticFlict` (`G-05`)

| Contrast | Arm 1 | Arm 2 | Diff (pp) | Z p-value | BH-FDR q | Power |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: |
| RQ4_AgenticPRs_All_Adapted_vs_Unadapted | adapted=false: 4854/8870 (54.72%) | adapted=true: 4624/7366 (62.77%) | +8.05 | 0.00e+00 | 0.00e+00 | 100.0% |
| RQ4_AgenticPRs_Agent_Adapted_vs_Unadapted | adapted=false: 1158/1917 (60.41%) | adapted=true: 1010/1482 (68.15%) | +7.74 | 3.19e-06 | 2.40e-05 | 99.7% |
| RQ4_AgenticPRs_Human_Adapted_vs_Unadapted | adapted=false: 3696/6953 (53.16%) | adapted=true: 3614/5884 (61.42%) | +8.26 | 0.00e+00 | 0.00e+00 | 100.0% |
| RQ4_AgenticPRs_ColdFiles_Adapted_vs_Unadapted | adapted=false: 1241/3828 (32.42%) | adapted=true: 906/2586 (35.03%) | +2.62 | 0.0294 | 0.1213 | 58.5% |
| RQ4_AgenticPRs_ManagedOO_Adapted_vs_Unadapted | adapted=false: 697/1762 (39.56%) | adapted=true: 736/1489 (49.43%) | +9.87 | 1.62e-08 | 0.00e+00 | 100.0% |
| RQ4_AgenticPRs_Compiled_Adapted_vs_Unadapted | adapted=false: 697/1028 (67.80%) | adapted=true: 687/1077 (63.79%) | -4.01 | 0.0524 | 0.2061 | 49.2% |
| RQ4_AgenticPRs_Assertions_0_vs_6plus | assertions=0: 2743/4737 (57.91%) | assertions=6+: 3955/6309 (62.69%) | +4.78 | 3.55e-07 | 3.00e-06 | 99.9% |
| RQ4_PostReview_ForcePush_All | 0_no_post_review_fp: 1556/2602 (59.80%) | 1_post_review_fp: 39/86 (45.35%) | -14.45 | 0.0073 | 0.0332 | 75.5% |
| RQ4_PostReview_ForcePush_ColdFiles | 0_no_post_review_fp: 421/1230 (34.23%) | 1_post_review_fp: 12/48 (25.00%) | -9.23 | 0.1851 | 0.4382 | 28.1% |
| RQ4_PostReview_ForcePush_ManagedOO | 0_no_post_review_fp: 872/1299 (67.13%) | 1_post_review_fp: 12/30 (40.00%) | -27.13 | 0.0019 | 0.0092 | 84.7% |
| RQ4_PostReview_ForcePush_Compiled | 0_no_post_review_fp: 286/618 (46.28%) | 1_post_review_fp: 11/24 (45.83%) | -0.44 | 0.9658 | 0.9972 | 5.0% |
| RQ4_Inline_Rework_All | 0_no_rework: 1229/1947 (63.12%) | 1_rework: 366/741 (49.39%) | -13.73 | 9.44e-11 | 0.00e+00 | 100.0% |
| RQ4_Global_AgenticFlict_ManagedOO_vs_Compiled | Managed_OO: 1371/6195 (22.13%) | Compiled_Systems: 2603/6369 (40.87%) | +18.74 | 0.00e+00 | 0.00e+00 | 100.0% |

### 6.1 Clean `AgenticPRs` Test-Quality FE Logistic Regressions (`m04` Part A)

- **All_Clean** (`n_obs=16214`, `n_events=9462`, `clusters G=60`, `converged=True`)

| Feature | Coef | Cluster SE (Naive SE) | OR (95% CI) | Cluster p (t-df p) |
| :--- | :---: | :---: | :--- | :---: |
| `intercept` | -1.8278 | 0.1668 (0.6433) | 0.161 (0.116–0.223) | 5.89e-28 (7.40e-16) |
| `is_agent` | +0.0204 | 0.0794 (0.0565) | 1.021 (0.873–1.192) | 0.7977 (0.7986) |
| `adapted` | -0.0184 | 0.0495 (0.0442) | 0.982 (0.891–1.082) | 0.7106 (0.7119) |
| `trivial` | +0.0236 | 0.0594 (0.0530) | 1.024 (0.911–1.150) | 0.6909 (0.6923) |
| `assert_ge6` | -0.1375 | 0.0607 (0.0510) | 0.872 (0.774–0.982) | 0.0236 (0.0273) |
| `log_churn` | +0.1333 | 0.0228 (0.0214) | 1.143 (1.093–1.195) | 5.07e-09 (2.33e-07) |
| `log_files` | +0.5909 | 0.0816 (0.0446) | 1.806 (1.539–2.119) | 4.38e-13 (1.05e-09) |
| `log_hs` | +1.2469 | 0.0462 (0.0316) | 3.479 (3.179–3.809) | 1.15e-160 (6.54e-35) |

- **Cold_Clean** (`n_obs=6409`, `n_events=2147`, `clusters G=58`, `converged=True`)

| Feature | Coef | Cluster SE (Naive SE) | OR (95% CI) | Cluster p (t-df p) |
| :--- | :---: | :---: | :--- | :---: |
| `intercept` | -2.9000 | 0.1978 (1.1628) | 0.055 (0.037–0.081) | 1.10e-48 (5.34e-21) |
| `is_agent` | -0.0638 | 0.1079 (0.0802) | 0.938 (0.759–1.159) | 0.5543 (0.5566) |
| `adapted` | +0.0099 | 0.0811 (0.0651) | 1.010 (0.862–1.184) | 0.9027 (0.9031) |
| `trivial` | +0.0845 | 0.0851 (0.0770) | 1.088 (0.921–1.286) | 0.3209 (0.3251) |
| `assert_ge6` | -0.1435 | 0.0777 (0.0746) | 0.866 (0.744–1.009) | 0.0647 (0.0699) |
| `log_churn` | +0.1707 | 0.0323 (0.0307) | 1.186 (1.113–1.264) | 1.26e-07 (2.06e-06) |
| `log_files` | +0.5350 | 0.0994 (0.0651) | 1.707 (1.405–2.075) | 7.42e-08 (1.45e-06) |

- **Target4_Clean** (`n_obs=5334`, `n_events=2801`, `clusters G=28`, `converged=True`)

| Feature | Coef | Cluster SE (Naive SE) | OR (95% CI) | Cluster p (t-df p) |
| :--- | :---: | :---: | :--- | :---: |
| `intercept` | -1.6109 | 0.2207 (0.6531) | 0.200 (0.130–0.308) | 2.92e-13 (7.53e-08) |
| `is_agent` | +0.0333 | 0.1291 (0.1099) | 1.034 (0.803–1.332) | 0.7967 (0.7987) |
| `adapted` | -0.1143 | 0.0807 (0.0744) | 0.892 (0.762–1.045) | 0.1567 (0.1681) |
| `trivial` | +0.0825 | 0.1003 (0.0860) | 1.086 (0.892–1.322) | 0.4109 (0.4181) |
| `assert_ge6` | -0.1077 | 0.0864 (0.0935) | 0.898 (0.758–1.063) | 0.2122 (0.2230) |
| `log_churn` | +0.1415 | 0.0397 (0.0367) | 1.152 (1.066–1.245) | 0.0004 (0.0014) |
| `log_files` | +0.4655 | 0.1255 (0.0698) | 1.593 (1.245–2.037) | 0.0002 (0.0010) |
| `log_hs` | +1.2782 | 0.0843 (0.0582) | 3.590 (3.043–4.235) | 5.99e-52 (9.87e-15) |

- **Target4_Cold_Clean** (`n_obs=2337`, `n_events=680`, `clusters G=27`, `converged=True`)

| Feature | Coef | Cluster SE (Naive SE) | OR (95% CI) | Cluster p (t-df p) |
| :--- | :---: | :---: | :--- | :---: |
| `intercept` | -2.9194 | 0.3198 (1.2047) | 0.054 (0.029–0.101) | 6.97e-20 (1.37e-09) |
| `is_agent` | +0.1030 | 0.1922 (0.1512) | 1.109 (0.760–1.616) | 0.5920 (0.5966) |
| `adapted` | -0.1111 | 0.1409 (0.1108) | 0.895 (0.679–1.179) | 0.4303 (0.4374) |
| `trivial` | +0.0813 | 0.1437 (0.1241) | 1.085 (0.819–1.438) | 0.5714 (0.5762) |
| `assert_ge6` | -0.1689 | 0.1204 (0.1417) | 0.845 (0.667–1.069) | 0.1605 (0.1723) |
| `log_churn` | +0.2001 | 0.0517 (0.0525) | 1.222 (1.104–1.352) | 0.0001 (0.0007) |
| `log_files` | +0.4412 | 0.1360 (0.0999) | 1.554 (1.191–2.030) | 0.0012 (0.0032) |

### 6.2 Clean `AIDev` Post-Review Force-Push & Inline-Rework FE Logistic Regressions (`m04` Part B)

- **All_Clean** (`n_obs=2437`, `n_events=1456`, `clusters G=88`, `converged=True`)

| Feature | Coef | Cluster SE (Naive SE) | OR (95% CI) | Cluster p (t-df p) |
| :--- | :---: | :---: | :--- | :---: |
| `intercept` | -0.7824 | 0.1935 (0.7016) | 0.457 (0.313–0.668) | 5.29e-05 (0.0001) |
| `post_review_force_pushed` | -0.5890 | 0.2703 (0.3634) | 0.555 (0.327–0.943) | 0.0293 (0.0321) |
| `rework_after_inline_comment` | +0.1622 | 0.1228 (0.1461) | 1.176 (0.925–1.496) | 0.1865 (0.1899) |
| `log_churn` | +0.0076 | 0.0520 (0.0470) | 1.008 (0.910–1.116) | 0.8841 (0.8844) |
| `log_files` | +0.6289 | 0.1258 (0.1098) | 1.875 (1.466–2.400) | 5.77e-07 (2.96e-06) |
| `log_hs` | +1.1443 | 0.1308 (0.0998) | 3.140 (2.430–4.058) | 2.09e-18 (1.44e-13) |

- **Excl_hmislk_hmis** (`n_obs=2049`, `n_events=1075`, `clusters G=87`, `converged=True`)

| Feature | Coef | Cluster SE (Naive SE) | OR (95% CI) | Cluster p (t-df p) |
| :--- | :---: | :---: | :--- | :---: |
| `intercept` | -0.7629 | 0.1913 (0.7007) | 0.466 (0.321–0.678) | 6.66e-05 (0.0001) |
| `post_review_force_pushed` | -0.5799 | 0.2671 (0.3621) | 0.560 (0.332–0.945) | 0.0299 (0.0327) |
| `rework_after_inline_comment` | +0.1625 | 0.1222 (0.1461) | 1.176 (0.926–1.495) | 0.1837 (0.1872) |
| `log_churn` | -0.0002 | 0.0520 (0.0474) | 1.000 (0.903–1.107) | 0.9966 (0.9966) |
| `log_files` | +0.6362 | 0.1265 (0.1101) | 1.889 (1.475–2.421) | 4.87e-07 (2.64e-06) |
| `log_hs` | +1.1147 | 0.1291 (0.1003) | 3.049 (2.367–3.926) | 5.87e-18 (2.72e-13) |

- **Cold_Files_Only** (`n_obs=1103`, `n_events=413`, `clusters G=69`, `converged=True`)

| Feature | Coef | Cluster SE (Naive SE) | OR (95% CI) | Cluster p (t-df p) |
| :--- | :---: | :---: | :--- | :---: |
| `intercept` | -0.8808 | 0.2970 (0.7861) | 0.414 (0.232–0.742) | 0.0030 (0.0042) |
| `post_review_force_pushed` | -1.2343 | 0.4101 (0.5435) | 0.291 (0.130–0.650) | 0.0026 (0.0037) |
| `rework_after_inline_comment` | +0.2724 | 0.1831 (0.1890) | 1.313 (0.917–1.880) | 0.1369 (0.1415) |
| `log_churn` | +0.0394 | 0.0746 (0.0599) | 1.040 (0.899–1.204) | 0.5977 (0.5994) |
| `log_files` | +0.6715 | 0.1946 (0.1429) | 1.957 (1.337–2.866) | 0.0006 (0.0010) |

- **Managed_OO** (`n_obs=1147`, `n_events=767`, `clusters G=34`, `converged=True`)

| Feature | Coef | Cluster SE (Naive SE) | OR (95% CI) | Cluster p (t-df p) |
| :--- | :---: | :---: | :--- | :---: |
| `intercept` | -1.7178 | 0.5755 (1.3317) | 0.179 (0.058–0.554) | 0.0028 (0.0053) |
| `post_review_force_pushed` | -0.5047 | 0.6280 (0.7256) | 0.604 (0.176–2.067) | 0.4216 (0.4273) |
| `rework_after_inline_comment` | +0.2245 | 0.2404 (0.2846) | 1.252 (0.781–2.005) | 0.3504 (0.3572) |
| `log_churn` | +0.0357 | 0.0905 (0.0904) | 1.036 (0.868–1.237) | 0.6935 (0.6961) |
| `log_files` | +0.6620 | 0.1498 (0.1820) | 1.939 (1.445–2.600) | 9.95e-06 (0.0001) |
| `log_hs` | +0.8110 | 0.2807 (0.1675) | 2.250 (1.298–3.901) | 0.0039 (0.0068) |

- **Compiled_Systems** (`n_obs=583`, `n_events=280`, `clusters G=31`, `converged=True`)

| Feature | Coef | Cluster SE (Naive SE) | OR (95% CI) | Cluster p (t-df p) |
| :--- | :---: | :---: | :--- | :---: |
| `intercept` | -0.2827 | 0.2708 (0.8258) | 0.754 (0.443–1.282) | 0.2965 (0.3049) |
| `post_review_force_pushed` | -1.4066 | 0.6112 (0.7782) | 0.245 (0.074–0.812) | 0.0214 (0.0285) |
| `rework_after_inline_comment` | -0.1616 | 0.2745 (0.3021) | 0.851 (0.497–1.457) | 0.5562 (0.5606) |
| `log_churn` | -0.0255 | 0.1216 (0.1008) | 0.975 (0.768–1.237) | 0.8339 (0.8353) |
| `log_files` | +0.6660 | 0.2712 (0.2119) | 1.946 (1.144–3.312) | 0.0141 (0.0201) |
| `log_hs` | +1.1740 | 0.2143 (0.1851) | 3.235 (2.125–4.924) | 4.30e-08 (6.04e-06) |

- **Excl_hmislk_hmis_AnyForcePush_Sensitivity** (`n_obs=2049`, `n_events=1075`, `clusters G=87`, `converged=True`)

| Feature | Coef | Cluster SE (Naive SE) | OR (95% CI) | Cluster p (t-df p) |
| :--- | :---: | :---: | :--- | :---: |
| `intercept` | -0.8191 | 0.2118 (0.7061) | 0.441 (0.291–0.668) | 0.0001 (0.0002) |
| `any_force_pushed` | -0.1971 | 0.2096 (0.2704) | 0.821 (0.544–1.238) | 0.3470 (0.3496) |
| `rework_after_inline_comment` | +0.1458 | 0.1221 (0.1455) | 1.157 (0.911–1.470) | 0.2324 (0.2357) |
| `log_churn` | -0.0013 | 0.0520 (0.0474) | 0.999 (0.902–1.106) | 0.9794 (0.9795) |
| `log_files` | +0.6363 | 0.1273 (0.1099) | 1.889 (1.472–2.425) | 5.76e-07 (3.00e-06) |
| `log_hs` | +1.1124 | 0.1287 (0.1003) | 3.042 (2.364–3.915) | 5.53e-18 (2.64e-13) |

### 6.3 Global `AgenticFlict x aidev_all_repo` Merge-Conflict Regressions

| Language | Regime | Evaluated PRs | Conflicts | Conflict Rate (95% CI) | Median Conflict Lines |
| :--- | :--- | ---: | ---: | :---: | ---: |
| `Go` | `Compiled_Systems` | 3,529 | 1,415 | 40.10% [38.5, 41.7] | 54.0 |
| `C#` | `Managed_OO` | 3,429 | 798 | 23.27% [21.9, 24.7] | 53.0 |
| `Rust` | `Compiled_Systems` | 2,840 | 1,188 | 41.83% [40.0, 43.7] | 61.0 |
| `Java` | `Managed_OO` | 2,766 | 573 | 20.72% [19.2, 22.3] | 44.0 |

#### Clustered Logistic Regressions (`has_conflict`)

- **primary_regime_model** (`n_obs=12564`, `n_events=3974`, `clusters G=4708`, `converged=True`)

| Feature | Coef | Cluster SE (Naive SE) | OR (95% CI) | Cluster p (t-df p) |
| :--- | :---: | :---: | :--- | :---: |
| `intercept` | -1.8433 | 0.1089 (0.0613) | 0.158 (0.128–0.196) | 2.99e-64 (2.03e-62) |
| `is_compiled_systems` | +0.8424 | 0.1913 (0.0409) | 2.322 (1.596–3.378) | 1.06e-05 (1.09e-05) |
| `log_churn` | +0.1737 | 0.0203 (0.0155) | 1.190 (1.143–1.238) | 1.12e-17 (1.50e-17) |
| `log_files` | +0.2075 | 0.0635 (0.0296) | 1.231 (1.087–1.394) | 0.0011 (0.0011) |
| `log_commits` | -0.5353 | 0.1553 (0.0398) | 0.586 (0.432–0.794) | 0.0006 (0.0006) |

- **language_dummy_model** (`n_obs=12564`, `n_events=3974`, `clusters G=4708`, `converged=True`)

| Feature | Coef | Cluster SE (Naive SE) | OR (95% CI) | Cluster p (t-df p) |
| :--- | :---: | :---: | :--- | :---: |
| `intercept` | -1.9429 | 0.1189 (0.0701) | 0.143 (0.114–0.181) | 4.90e-60 (1.94e-58) |
| `is_csharp` | +0.2016 | 0.1150 (0.0637) | 1.223 (0.976–1.533) | 0.0797 (0.0798) |
| `is_go` | +0.8724 | 0.3577 (0.0598) | 2.393 (1.187–4.824) | 0.0147 (0.0148) |
| `is_rust` | +1.0552 | 0.1603 (0.0621) | 2.873 (2.098–3.933) | 4.64e-11 (5.14e-11) |
| `log_churn` | +0.1714 | 0.0206 (0.0155) | 1.187 (1.140–1.236) | 8.04e-17 (1.04e-16) |
| `log_files` | +0.2192 | 0.0523 (0.0298) | 1.245 (1.124–1.379) | 2.77e-05 (2.82e-05) |
| `log_commits` | -0.5577 | 0.1498 (0.0402) | 0.573 (0.427–0.768) | 0.0002 (0.0002) |


## 7. Repository Fixed-Effects Logistic Regressions (`szz_bugfix_30d`)

Estimated via regularized Newton-Raphson/IRLS MLE on informative repository strata (`repo_id` fixed effects) with Lin–Wei (1989) repository-clustered sandwich standard errors, small-sample $G/(G-1)$ & $t_{G-1}$ inference, calendar quarter controls, and agent-family indicators. Repo-invariant covariates (`regime_Managed_OO`, static `has_strict_shield`) are omitted from FE models to prevent repository-FE collinearity and evaluated instead via Between-Within Cox (`CoxPH_Pooled_Regime_Shield`).

### FE_Logit_Java (`scope=Java`)

- `n_obs=3778`, `n_events=2098` (`55.53%`), `repo_FEs=29`, `clusters G=29`, `converged=True`, `McFadden R2=0.3316`, `LR chi2=1721.236` (`p=0.00e+00`)

| Feature | Coef | Cluster SE (Naive SE) | z-stat | OR (95% CI) | Cluster p (t-df p) | BH-FDR q |
| :--- | :---: | :---: | :---: | :--- | :---: | :---: |
| `intercept` | +1.6620 | 2.2193 (1.9970) | +0.749 | 5.270 (0.068–408.174) | 0.4539 (0.4602) | — |
| `is_coding_agent` | +0.3514 | 0.1245 (0.2124) | +2.822 | 1.421 (1.113–1.814) | 0.0048 (0.0087) | 0.0224 |
| `log_churn` | +0.0440 | 0.0338 (0.0400) | +1.300 | 1.045 (0.978–1.117) | 0.1936 (0.2042) | 0.4406 |
| `log1p_files_changed` | +0.5833 | 0.1684 (0.0929) | +3.464 | 1.792 (1.288–2.493) | 0.0005 (0.0017) | 0.0029 |
| `log1p_pre_pr_30d_hotspot_fixes` | +1.1549 | 0.1090 (0.0739) | +10.596 | 3.174 (2.563–3.930) | 3.11e-26 (2.64e-11) | 0.00e+00 |
| `has_test_files` | -0.0384 | 0.1853 (0.1940) | -0.207 | 0.962 (0.669–1.384) | 0.8359 (0.8374) | 0.9610 |
| `log1p_cross_package_touch_count` | +0.2863 | 0.2178 (0.1560) | +1.314 | 1.331 (0.869–2.041) | 0.1887 (0.1994) | 0.4382 |
| `log1p_pre_pr_90d_distinct_authors` | -1.1149 | 0.5683 (0.4942) | -1.962 | 0.328 (0.108–0.999) | 0.0498 (0.0598) | 0.2004 |
| `is_codex` | +0.8720 | 0.7038 (0.4104) | +1.239 | 2.392 (0.602–9.501) | 0.2154 (0.2256) | 0.4549 |
| `is_copilot` | -0.1471 | 0.3028 (0.4127) | -0.486 | 0.863 (0.477–1.563) | 0.6271 (0.6309) | 0.8277 |
| `q_2025Q2` | -0.3428 | 0.2571 (0.1323) | -1.333 | 0.710 (0.429–1.175) | 0.1825 (0.1932) | 0.4382 |
| `q_2025Q3` | -0.1243 | 0.1893 (0.1321) | -0.656 | 0.883 (0.609–1.280) | 0.5116 (0.5169) | 0.7518 |
| `q_2025Q4` | -0.4297 | 0.3217 (0.1440) | -1.336 | 0.651 (0.346–1.222) | 0.1816 (0.1924) | 0.4382 |
| `q_2026Q1` | +0.1924 | 0.2825 (0.1995) | +0.681 | 1.212 (0.697–2.109) | 0.4958 (0.5014) | 0.7351 |

### FE_Logit_CSharp (`scope=C#`)

- `n_obs=1674`, `n_events=584` (`34.89%`), `repo_FEs=23`, `clusters G=23`, `converged=True`, `McFadden R2=0.1550`, `LR chi2=335.631` (`p=8.72e-51`)

| Feature | Coef | Cluster SE (Naive SE) | z-stat | OR (95% CI) | Cluster p (t-df p) | BH-FDR q |
| :--- | :---: | :---: | :---: | :--- | :---: | :---: |
| `intercept` | -5.1654 | 1.7725 (1.7234) | -2.914 | 0.006 (0.000–0.184) | 0.0036 (0.0080) | — |
| `is_coding_agent` | -0.1311 | 0.1500 (0.1866) | -0.874 | 0.877 (0.654–1.177) | 0.3819 (0.3914) | 0.6266 |
| `log_churn` | +0.1583 | 0.0343 (0.0541) | +4.618 | 1.171 (1.095–1.253) | 3.87e-06 (0.0001) | 2.70e-05 |
| `log1p_files_changed` | +0.2563 | 0.1165 (0.1024) | +2.201 | 1.292 (1.028–1.623) | 0.0278 (0.0386) | 0.1173 |
| `log1p_pre_pr_30d_hotspot_fixes` | +1.2225 | 0.2504 (0.1123) | +4.883 | 3.396 (2.079–5.546) | 1.05e-06 (7.00e-05) | 8.00e-06 |
| `has_test_files` | -0.6891 | 0.1553 (0.1997) | -4.438 | 0.502 (0.370–0.681) | 9.08e-06 (0.0002) | 6.10e-05 |
| `log1p_cross_package_touch_count` | +0.0711 | 0.1506 (0.1822) | +0.472 | 1.074 (0.799–1.442) | 0.6368 (0.6415) | 0.8279 |
| `log1p_pre_pr_90d_distinct_authors` | +0.8817 | 0.7646 (0.5300) | +1.153 | 2.415 (0.540–10.808) | 0.2489 (0.2613) | 0.4834 |
| `is_codex` | -1.0060 | 0.7664 (0.8954) | -1.313 | 0.366 (0.081–1.642) | 0.1893 (0.2028) | 0.4382 |
| `is_copilot` | -0.2284 | 0.2472 (0.2512) | -0.924 | 0.796 (0.490–1.292) | 0.3555 (0.3656) | 0.6131 |
| `q_2025Q2` | +0.0797 | 0.1623 (0.1884) | +0.491 | 1.083 (0.788–1.489) | 0.6233 (0.6281) | 0.8277 |
| `q_2025Q3` | +0.1781 | 0.1010 (0.1994) | +1.763 | 1.195 (0.980–1.456) | 0.0778 (0.0917) | 0.2798 |
| `q_2025Q4` | -0.1824 | 0.2866 (0.2187) | -0.636 | 0.833 (0.475–1.462) | 0.5246 (0.5312) | 0.7578 |
| `q_2026Q1` | +0.6840 | 0.1476 (0.2188) | +4.635 | 1.982 (1.484–2.647) | 3.57e-06 (0.0001) | 2.60e-05 |

### FE_Logit_Go (`scope=Go`)

- `n_obs=1012`, `n_events=460` (`45.45%`), `repo_FEs=26`, `clusters G=26`, `converged=True`, `McFadden R2=0.3077`, `LR chi2=429.078` (`p=1.06e-67`)

| Feature | Coef | Cluster SE (Naive SE) | z-stat | OR (95% CI) | Cluster p (t-df p) | BH-FDR q |
| :--- | :---: | :---: | :---: | :--- | :---: | :---: |
| `intercept` | -4.1758 | 1.2470 (1.6632) | -3.349 | 0.015 (0.001–0.177) | 0.0008 (0.0026) | — |
| `is_coding_agent` | +0.0375 | 0.3575 (0.3258) | +0.105 | 1.038 (0.515–2.092) | 0.9164 (0.9172) | 0.9972 |
| `log_churn` | -0.0342 | 0.0742 (0.0756) | -0.461 | 0.966 (0.836–1.118) | 0.6446 (0.6486) | 0.8316 |
| `log1p_files_changed` | +0.4519 | 0.2028 (0.1871) | +2.228 | 1.571 (1.056–2.338) | 0.0259 (0.0351) | 0.1121 |
| `log1p_pre_pr_30d_hotspot_fixes` | +0.9718 | 0.1515 (0.1416) | +6.413 | 2.643 (1.964–3.556) | 1.43e-10 (1.03e-06) | 0.00e+00 |
| `has_test_files` | +0.0709 | 0.2189 (0.2817) | +0.324 | 1.073 (0.699–1.649) | 0.7460 (0.7487) | 0.9203 |
| `log1p_cross_package_touch_count` | +0.4505 | 0.2820 (0.2423) | +1.597 | 1.569 (0.903–2.727) | 0.1102 (0.1227) | 0.3386 |
| `log1p_pre_pr_90d_distinct_authors` | +0.4517 | 0.3739 (0.5002) | +1.208 | 1.571 (0.755–3.269) | 0.2270 (0.2383) | 0.4567 |
| `is_codex` | +0.0586 | 0.6641 (0.4929) | +0.088 | 1.060 (0.288–3.897) | 0.9297 (0.9304) | 0.9972 |
| `is_copilot` | +0.8690 | 0.5356 (0.5358) | +1.622 | 2.384 (0.835–6.812) | 0.1047 (0.1173) | 0.3323 |
| `q_2025Q2` | +0.3703 | 0.3048 (0.3043) | +1.215 | 1.448 (0.797–2.632) | 0.2245 (0.2358) | 0.4567 |
| `q_2025Q3` | -0.1024 | 0.3298 (0.3454) | -0.310 | 0.903 (0.473–1.723) | 0.7563 (0.7589) | 0.9262 |
| `q_2025Q4` | +0.4557 | 0.3637 (0.3721) | +1.253 | 1.577 (0.773–3.217) | 0.2102 (0.2218) | 0.4497 |
| `q_2026Q1` | +0.6252 | 0.4620 (0.4061) | +1.353 | 1.869 (0.756–4.621) | 0.1759 (0.1881) | 0.4382 |

### FE_Logit_Rust (`scope=Rust`)

- `n_obs=2096`, `n_events=1408` (`67.18%`), `repo_FEs=27`, `clusters G=27`, `converged=True`, `McFadden R2=0.3644`, `LR chi2=966.776` (`p=2.43e-175`)

| Feature | Coef | Cluster SE (Naive SE) | z-stat | OR (95% CI) | Cluster p (t-df p) | BH-FDR q |
| :--- | :---: | :---: | :---: | :--- | :---: | :---: |
| `intercept` | -0.9690 | 1.0432 (1.2350) | -0.929 | 0.379 (0.049–2.932) | 0.3529 (0.3615) | — |
| `is_coding_agent` | +0.1422 | 0.1531 (0.2194) | +0.929 | 1.153 (0.854–1.556) | 0.3530 (0.3616) | 0.6131 |
| `log_churn` | +0.1703 | 0.0476 (0.0613) | +3.581 | 1.186 (1.080–1.301) | 0.0003 (0.0014) | 0.0020 |
| `log1p_files_changed` | +0.1971 | 0.1523 (0.1424) | +1.294 | 1.218 (0.904–1.641) | 0.1955 (0.2069) | 0.4406 |
| `log1p_pre_pr_30d_hotspot_fixes` | +1.1510 | 0.1047 (0.0927) | +10.994 | 3.162 (2.575–3.882) | 4.09e-28 (2.84e-11) | 0.00e+00 |
| `has_test_files` | +0.0650 | 0.2308 (0.2356) | +0.282 | 1.067 (0.679–1.678) | 0.7782 (0.7804) | 0.9351 |
| `log1p_cross_package_touch_count` | +0.6924 | 0.2156 (0.2141) | +3.212 | 1.999 (1.310–3.049) | 0.0013 (0.0035) | 0.0068 |
| `log1p_pre_pr_90d_distinct_authors` | -0.2918 | 0.3740 (0.3764) | -0.780 | 0.747 (0.359–1.555) | 0.4353 (0.4423) | 0.6811 |
| `is_codex` | +0.2326 | 0.4740 (0.4169) | +0.491 | 1.262 (0.498–3.195) | 0.6237 (0.6278) | 0.8277 |
| `is_copilot` | -0.0050 | 0.5523 (0.7385) | -0.009 | 0.995 (0.337–2.937) | 0.9928 (0.9929) | 0.9972 |
| `is_devin` | -0.8495 | 0.2383 (0.4005) | -3.565 | 0.428 (0.268–0.682) | 0.0004 (0.0014) | 0.0021 |
| `is_cursor` | -0.0183 | 0.6262 (0.5688) | -0.029 | 0.982 (0.288–3.350) | 0.9766 (0.9769) | 0.9972 |
| `is_claude_code` | -0.2234 | 0.8995 (0.7200) | -0.248 | 0.800 (0.137–4.663) | 0.8038 (0.8058) | 0.9481 |
| `q_2025Q2` | +0.2392 | 0.2695 (0.2080) | +0.887 | 1.270 (0.749–2.154) | 0.3749 (0.3830) | 0.6266 |
| `q_2025Q3` | -0.4144 | 0.2377 (0.2277) | -1.743 | 0.661 (0.415–1.053) | 0.0814 (0.0932) | 0.2806 |
| `q_2025Q4` | -0.1972 | 0.1863 (0.2238) | -1.058 | 0.821 (0.570–1.183) | 0.2900 (0.2997) | 0.5385 |
| `q_2026Q1` | +0.1617 | 0.2343 (0.2645) | +0.690 | 1.175 (0.743–1.861) | 0.4902 (0.4963) | 0.7351 |

### FE_Logit_Pooled_Polyglot_Regime (`scope=Pooled_Target`)

- `n_obs=8560`, `n_events=4550` (`53.15%`), `repo_FEs=105`, `clusters G=105`, `converged=True`, `McFadden R2=0.3209`, `LR chi2=3797.279` (`p=0.00e+00`)

| Feature | Coef | Cluster SE (Naive SE) | z-stat | OR (95% CI) | Cluster p (t-df p) | BH-FDR q |
| :--- | :---: | :---: | :---: | :--- | :---: | :---: |
| `intercept` | -0.9423 | 0.7431 (0.8159) | -1.268 | 0.390 (0.091–1.672) | 0.2048 (0.2076) | — |
| `is_coding_agent` | +0.1067 | 0.1811 (0.1590) | +0.589 | 1.113 (0.780–1.587) | 0.5557 (0.5569) | 0.7891 |
| `agent_x_Managed_OO` | -0.0228 | 0.2380 (0.1786) | -0.096 | 0.977 (0.613–1.558) | 0.9236 (0.9238) | 0.9972 |
| `log_churn` | +0.0924 | 0.0249 (0.0263) | +3.720 | 1.097 (1.045–1.152) | 0.0002 (0.0003) | 0.0012 |
| `log1p_files_changed` | +0.4046 | 0.0972 (0.0576) | +4.163 | 1.499 (1.239–1.813) | 3.14e-05 (6.49e-05) | 0.0002 |
| `log1p_pre_pr_30d_hotspot_fixes` | +1.1531 | 0.0742 (0.0477) | +15.529 | 3.168 (2.739–3.664) | 2.19e-54 (7.53e-29) | 0.00e+00 |
| `has_test_files` | -0.2051 | 0.1184 (0.1096) | -1.732 | 0.815 (0.646–1.027) | 0.0833 (0.0862) | 0.2815 |
| `pit_has_strict_shield` | -0.6345 | 0.4384 (0.3087) | -1.447 | 0.530 (0.225–1.252) | 0.1479 (0.1509) | 0.4241 |
| `log1p_cross_package_touch_count` | +0.3361 | 0.1158 (0.0925) | +2.901 | 1.399 (1.115–1.756) | 0.0037 (0.0045) | 0.0179 |
| `log1p_pre_pr_90d_distinct_authors` | +0.1143 | 0.2776 (0.2130) | +0.412 | 1.121 (0.651–1.932) | 0.6804 (0.6813) | 0.8582 |
| `is_codex` | +0.3848 | 0.4151 (0.2336) | +0.927 | 1.469 (0.651–3.315) | 0.3540 (0.3561) | 0.6131 |
| `is_copilot` | -0.0019 | 0.2051 (0.1781) | -0.010 | 0.998 (0.668–1.492) | 0.9924 (0.9924) | 0.9972 |
| `is_devin` | -0.5977 | 0.3553 (0.3475) | -1.682 | 0.550 (0.274–1.104) | 0.0926 (0.0956) | 0.3009 |
| `is_cursor` | -0.1683 | 0.4051 (0.4340) | -0.416 | 0.845 (0.382–1.869) | 0.6777 (0.6786) | 0.8582 |
| `is_claude_code` | -0.0858 | 0.5185 (0.4824) | -0.165 | 0.918 (0.332–2.536) | 0.8686 (0.8689) | 0.9786 |
| `q_2025Q2` | -0.0705 | 0.1309 (0.0890) | -0.539 | 0.932 (0.721–1.204) | 0.5901 (0.5912) | 0.8095 |
| `q_2025Q3` | -0.1386 | 0.1099 (0.0924) | -1.261 | 0.871 (0.702–1.080) | 0.2072 (0.2100) | 0.4489 |
| `q_2025Q4` | -0.2756 | 0.1617 (0.0989) | -1.704 | 0.759 (0.553–1.042) | 0.0883 (0.0913) | 0.2927 |
| `q_2026Q1` | +0.2734 | 0.1435 (0.1168) | +1.905 | 1.314 (0.992–1.741) | 0.0568 (0.0596) | 0.2133 |

### FE_Logit_ManagedOO_Shield_Interaction (`scope=Managed_OO`)

- `n_obs=5452`, `n_events=2682` (`49.19%`), `repo_FEs=52`, `clusters G=52`, `converged=True`, `McFadden R2=0.2934`, `LR chi2=2217.321` (`p=0.00e+00`)

| Feature | Coef | Cluster SE (Naive SE) | z-stat | OR (95% CI) | Cluster p (t-df p) | BH-FDR q |
| :--- | :---: | :---: | :---: | :--- | :---: | :---: |
| `intercept` | -2.9289 | 1.1966 (1.4179) | -2.448 | 0.053 (0.005–0.558) | 0.0144 (0.0179) | — |
| `is_coding_agent` | +0.4466 | 0.4402 (0.3761) | +1.015 | 1.563 (0.660–3.704) | 0.3103 (0.3151) | 0.5638 |
| `agent_x_strict_shield` | -0.3754 | 0.4274 (0.3696) | -0.878 | 0.687 (0.297–1.588) | 0.3798 (0.3839) | 0.6266 |
| `has_test_files` | -0.3548 | 0.1549 (0.1389) | -2.291 | 0.701 (0.518–0.950) | 0.0220 (0.0261) | 0.0976 |
| `log_churn` | +0.0923 | 0.0282 (0.0319) | +3.268 | 1.097 (1.038–1.159) | 0.0011 (0.0019) | 0.0057 |
| `log1p_files_changed` | +0.4396 | 0.1209 (0.0680) | +3.636 | 1.552 (1.225–1.967) | 0.0003 (0.0006) | 0.0017 |
| `log1p_pre_pr_30d_hotspot_fixes` | +1.1801 | 0.1033 (0.0612) | +11.418 | 3.255 (2.658–3.985) | 3.41e-30 (1.16e-15) | 0.00e+00 |
| `log1p_cross_package_touch_count` | +0.2087 | 0.1449 (0.1178) | +1.440 | 1.232 (0.927–1.637) | 0.1498 (0.1559) | 0.4241 |
| `log1p_pre_pr_90d_distinct_authors` | -0.1298 | 0.5336 (0.3390) | -0.243 | 0.878 (0.309–2.500) | 0.8079 (0.8089) | 0.9481 |
| `is_codex` | +0.4638 | 0.5907 (0.4205) | +0.785 | 1.590 (0.500–5.061) | 0.4324 (0.4360) | 0.6811 |
| `is_copilot` | -0.1210 | 0.2184 (0.2029) | -0.554 | 0.886 (0.578–1.359) | 0.5797 (0.5821) | 0.8095 |
| `q_2025Q2` | -0.2213 | 0.1553 (0.1070) | -1.425 | 0.801 (0.591–1.087) | 0.1542 (0.1603) | 0.4272 |
| `q_2025Q3` | -0.1113 | 0.1168 (0.1079) | -0.953 | 0.895 (0.712–1.125) | 0.3407 (0.3452) | 0.6061 |
| `q_2025Q4` | -0.4348 | 0.2279 (0.1178) | -1.908 | 0.647 (0.414–1.012) | 0.0564 (0.0621) | 0.2133 |
| `q_2026Q1` | +0.2509 | 0.1804 (0.1387) | +1.391 | 1.285 (0.902–1.830) | 0.1643 (0.1703) | 0.4366 |

---

## 8. Multivariable Cox Proportional Hazards Models (`30d` Time-to-SZZ-Fix)

Each per-language and within-repo interaction Cox model stratifies baseline hazards $h_{0,r}(t)$ strictly by `repo_full_name`; `CoxPH_Pooled_Regime_Shield` estimates Between-Within (Mundlak) regime and shield hazard ratios across repositories. All standard errors and p-values use Lin–Wei (1989) repository-clustered sandwich variance with $G/(G-1)$ finite-cluster adjustment.

| Model | Stratification | N Obs | Events | Strata | Clusters | Converged | `is_coding_agent` HR | Agent 95% CI | `hotspot` HR | `has_test_files` HR | Interaction / Shield HR |
| :--- | :--- | ---: | ---: | ---: | ---: | :---: | ---: | :---: | ---: | ---: | ---: |
| `CoxPH_Java` | `repo_full_name` | 3883 | 2203 | 31 | 31 | Yes | 1.230 (`0.0010`) | [1.088, 1.390] | 1.516 (`0.0003`) | 1.257 (`0.0081`) | — |
| `CoxPH_CSharp` | `repo_full_name` | 1684 | 594 | 24 | 24 | Yes | 0.950 (`0.7233`) | [0.713, 1.264] | 2.231 (`7.98e-07`) | 0.672 (`0.0008`) | — |
| `CoxPH_Go` | `repo_full_name` | 1014 | 462 | 27 | 27 | Yes | 0.955 (`0.8168`) | [0.649, 1.406] | 1.699 (`2.79e-15`) | 1.010 (`0.9418`) | — |
| `CoxPH_Rust` | `repo_full_name` | 2096 | 1408 | 27 | 27 | Yes | 0.998 (`0.9806`) | [0.844, 1.180] | 1.872 (`2.61e-63`) | 1.064 (`0.5397`) | — |
| `CoxPH_Pooled_WithinRepo_Interaction` | `repo_full_name` | 8677 | 4667 | 109 | 109 | Yes | 0.938 (`0.4801`) | [0.784, 1.121] | 1.694 (`7.24e-12`) | 1.071 (`0.3383`) | `agent_x_Managed_OO` 1.196 (`0.1345`) |
| `CoxPH_Pooled_Regime_Shield` | `none_pooled_hybrid` | 8783 | 4670 | 1 | 131 | Yes | 1.015 (`0.8788`) | [0.839, 1.227] | 1.659 (`3.54e-13`) | 1.122 (`0.2468`) | `agent_x_Managed_OO` 1.253 (`0.1332`) |
| `CoxPH_ManagedOO_Shield_Interaction` | `none_pooled_hybrid` | 5650 | 2800 | 1 | 72 | Yes | 0.959 (`0.8425`) | [0.633, 1.452] | 1.942 (`4.84e-13`) | 1.383 (`0.0150`) | `agent_x_strict_shield` 1.081 (`0.7170`) |

## 9. Bounded Line-Level `git blame` SZZ Calibration (`--first-parent --since=<merged_dt - 14d>`)

Overall audited non-revert SZZ+ PRs across 8 `language x author_origin` cells: **N = 240** | Strict Line Hit = **30.83%** (`74/240`) | Strict + +/-5-Line Proximity = **42.50%** (`102/240`) | File-Only False Positive = **57.50%**.

| Language | N Audited | Strict Line Hit | Strict 95% CI | +/-5-Line Proximity | Prox 95% CI | File-Only FP Rate | Agent vs. Human Prox5 (`diff pp`, `p`) |
| :--- | ---: | ---: | :---: | ---: | :---: | ---: | :---: |
| `Java` | 60 | 25.00% | [15.8, 37.2]% | 33.33% | [22.7, 45.9]% | 66.67% | 43.3% vs 23.3% (`+20.00 pp`, `p=0.1003`) |
| `C#` | 60 | 30.00% | [19.9, 42.5]% | 45.00% | [33.1, 57.5]% | 55.00% | 50.0% vs 40.0% (`+10.00 pp`, `p=0.4363`) |
| `Go` | 60 | 26.67% | [17.1, 39.0]% | 38.33% | [27.1, 51.0]% | 61.67% | 40.0% vs 36.7% (`+3.33 pp`, `p=0.7906`) |
| `Rust` | 60 | 41.67% | [30.1, 54.3]% | 53.33% | [40.9, 65.4]% | 46.67% | 63.3% vs 43.3% (`+20.00 pp`, `p=0.1205`) |

---

## 10. Methodological Limitations & Threats to Validity

1. **Construct Validity:** SZZ 14d/30d bugfix linkage relies on commit-message heuristics and blame/file attribution across bare-git clones; Clean Primary Cohort hygiene excludes non-source PRs (`src_files_count == 0`), automated bot baselines, and non-application docs/tutorial repositories, while cold-file stratification (`pre_pr_30d_hotspot_fixes == 0`) and `pr_touches_target_lang == 1` isolate true language-specific defect escape.
2. **Internal Validity:** Paired intra-repository Mantel-Haenszel (`min >= 1` and `min >= 3` sensitivity), explicit `repo_id` fixed-effects logistic regressions, and repo-stratified / Between-Within Mundlak Cox PH models hold project architecture, calendar quarter, agent family, and hotspot history constant, with Lin–Wei (1989) repository-clustered sandwich variance preventing within-repo residual correlation inflation.
3. **External Validity:** Sampled repositories represent active open-source Java, C#, Go, and Rust systems (>= 100 stars curated or manifest-pinned); closed-source enterprise monoliths with stricter internal CI gates may exhibit lower baseline defect escape.
4. **Conclusion Validity:** Every primary and secondary hypothesis p-value uses repository-clustered inference alongside small-sample $t_{G-1}$ p-values, Benjamini-Hochberg FDR (`bh_fdr_q`), and achieved statistical power (`two_prop_z_test`) to prevent over-claiming underpowered cells.
