---
title: "Local End-to-End Replication Recompute Run Proof"
intent: "Records the executed local end-to-end replication verification run against Commit #1 (8b71e38), proving bit-for-bit SHA-256 determinism across all 16 CSV tables and 4 publication PNG figures."
type: "reference"
status: "active"
skills_applied:
  - "empirical-methodologist"
  - "preprint-replication-packager"
last_updated: "2026-12-03"
---

# Local End-to-End Replication Recompute Run Proof

- **Base Initial Commit Verified:** `8b71e38` (`8b71e387c863e614893399a0e017cfaa607a456c`)
- **Execution Window (UTC):** `2026-12-03T04:50:25Z` to `2026-12-03T04:51:04Z`
- **Overall Verdict:** **PASS (`16/16` CSVs and `4/4` PNGs `100%` bit-for-bit SHA-256 identical; `99/99` Integrity Tests PASS; `21/21` Independent Challenge Checks PASS; `0` leakage hits)**

---

## 1. Executed Commands & Observed Outcomes

1. **`python replication/scripts/00_fetch_datasets.py --verify-only --scratch-dir <SCRATCH_DIR>`**
   - Verified `DS-01`–`DS-06` pinned raw corpora (`15/15` pinned files `PRESENT` and SHA-256 verified, `0` digest mismatches); `DS-07` bare-git clones recorded as optional unhydrated (`NOT_HYDRATED_LOCAL`), with offline checks served by checked-in SHA-256 ledgers (`exit 0`).
2. **`python replication/scripts/00_fetch_datasets.py --download-corpora --scratch-dir <SCRATCH_DIR>`**
   - Mode B corpus preflight/downloader verified all local raw corpus pins without re-downloading: `skipped_verified=15, downloaded_verified=0, manual_or_missing=0, digest_mismatches=0` (`exit 0`).
3. **`python replication/run_replication.py --recompute --write-report`**
   - Re-executed `replication/pipeline/src/m05_statistical_synthesis_and_report.py` (`exit 0`; `23,104` raw -> `20,914` clean primary -> `8,783` target-lang -> `8,677` paired Cox; `169` hypotheses BH-FDR; `G-01`–`G-05` all `CLOSED`).
   - Re-executed `replication/pipeline/src/m06_polyglot_sensitivity_and_tooling.py` (`exit 0`, `20.86s`; `sens_rows=53`, `cox_rows=229`, `other_java_blame=30`, `vignettes=7`).
   - Normalized output JSON path references (`6` fields in `polyglot_statistical_synthesis.json`, `7` fields in `polyglot_sensitivity_and_tooling_summary.json`, `1` update in `attrition_summary.json`).
   - Verified `100%` identical pre/post SHA-256 digests across all `6` canonical statistical CSVs produced by `m05`/`m06`.
   - Refreshed the `4` summary entries in `replication/results/export_checksum_manifest.json` (`POLYGLOT_MODERNIZATION_REPORT.md`, `attrition_summary.json`, `polyglot_sensitivity_and_tooling_summary.json`, `polyglot_statistical_synthesis.json`).
   - Ran `replication/pipeline/tests/test_polyglot_integrity.py`: **`99 / 99` PASSED, `0` Failed** (`exit 0`).
   - Ran `replication/scripts/01_challenge_track2_replication.py --write-report`: **`21 / 21` PASSED, `0` Failed** (`exit 0`; AST scan across `25` `.py` files = `0` violations; leakage scan = `0` hits; wrote `replication/VERIFICATION_REPORT.md` at `2026-12-03T04:51:01Z`).
4. **`python replication/scripts/02_generate_figures_and_pdf.py --figures-only`**
   - Re-generated all `4` 300-DPI publication figures cleanly (`exit 0`).

---

## 2. Deterministic Reproducibility Evidence (`20 / 20` Identical SHA-256)

Pre-run and post-run SHA-256 digests and exact byte sizes were recorded immediately before and immediately after `--recompute` and `--figures-only` across all `16` exported CSV tables and all `4` publication PNG figures (`DIFF_COUNT: 0`):

| Artifact Path | Exact Match | Bytes | Verified Pre & Post SHA-256 |
| :--- | :---: | ---: | :--- |
| `paper/figures/fig1_polyglot_parity_and_monorepo_scale.png` | **Yes** | 423,876 | `2dc8a263780b0bfbbd7e6afa4d583879af29c6fc3e32bc5b05b1d177fdd70087` |
| `paper/figures/fig2_bugfix_mechanisms_and_blame_calibration.png` | **Yes** | 504,520 | `2fef1282592718f28b3d4803c29291ba6b4cdf772ae8731d6ece954e48aaeade` |
| `paper/figures/fig3_compiler_shield_selection_mirage.png` | **Yes** | 380,143 | `17480dd7213cd00fcfabd905b19ac11014bb7081dfb905301ac8eb91cc0af218` |
| `paper/figures/fig4_agenticflict_and_review_rework.png` | **Yes** | 383,275 | `a9e13abe2f8ec1ee748731eb7ca0196668e7c8b7765ea64e913a2f58ff3251cd` |
| `replication/results/data_tables/polyglot_bugfix_mechanisms_ledger.csv` | **Yes** | 2,377,650 | `73eb4279306ee1fc2c7f495b4eaecda83b32541614220d04f35068cec43c1512` |
| `replication/results/data_tables/polyglot_compiler_shields_ledger.csv` | **Yes** | 62,084 | `9c8395f154d5f11892701d10b3bc7e7b32e2422ef501b26b53dd6e837c0af97c` |
| `replication/results/data_tables/polyglot_cox_ph_regression_log.csv` | **Yes** | 33,146 | `06d8188a5d11f5c4e966350f5cc71478074396c193f9ca368b31225fa43d05a5` |
| `replication/results/data_tables/polyglot_fixed_effects_regression_log.csv` | **Yes** | 23,961 | `c2d6784380b5efc975be37ce7cf7243035c346ba6190cc3671d1512ad5dc729a` |
| `replication/results/data_tables/polyglot_forcepush_agenticflict_ledger.csv` | **Yes** | 57,426 | `1da07751081d129af320df4430418d9e9e0dafc3154f84b09ad40186decc6c59` |
| `replication/results/data_tables/polyglot_line_blame_calibration_ledger.csv` | **Yes** | 72,723 | `3fb13465e778623fc9fb9dc300694b6390b6e4223a2200f6f89b302dccbaee9a` |
| `replication/results/data_tables/polyglot_m03_validation_audit_sample.csv` | **Yes** | 233,970 | `0ad9ab1fff604e97d9f84ea6eee204cd39db6bf0c9006a394f79d10a326a2c30` |
| `replication/results/data_tables/polyglot_mh_and_power_summary.csv` | **Yes** | 32,252 | `0c30c1f389f5b967e77c39c5ef619f0e9b853a33029dee3011aa22d16ac2d692` |
| `replication/results/data_tables/polyglot_other_java_blame_sensitivity_ledger.csv` | **Yes** | 9,443 | `59cb71ea8d94083e125b123c1fc0c387b65cf3d92f58272efd5fcaf23e9ee78b` |
| `replication/results/data_tables/polyglot_sensitivity_leave_one_out.csv` | **Yes** | 20,779 | `d720242bd986022b80e891d864760500cea1713f4eea4864e80610c137c7db66` |
| `replication/results/data_tables/polyglot_shield_adoption_timeline.csv` | **Yes** | 35,260 | `36a03e065c5b0b0888a3990252bfd45469866d94b0e65d2d11a5363a6f1f42f3` |
| `replication/results/data_tables/polyglot_shield_component_cox_log.csv` | **Yes** | 73,241 | `f3c9fc27a667392623935785bef95c87b5f8375784209f919cc2874e5c93b896` |
| `replication/results/data_tables/polyglot_szz_pr_ledger.csv` | **Yes** | 20,723,320 | `88528df70a9e7b276d31e0808d14fe4056b99052c0f692c6c6ba7dbdc4f8b7db` |
| `replication/results/data_tables/polyglot_test_quality_szz_ledger.csv` | **Yes** | 2,643,142 | `23047b4d7c7e6a83862e0db9c30b98e4bdd80ac0e3d1a89d905db1b985a1b348` |
| `replication/results/data_tables/polyglot_verified_case_studies.csv` | **Yes** | 2,902 | `ab98919e7e5180cc4de8024cfb041b712071db457edcbcf0382c6763ed702c31` |
| `replication/results/data_tables/tier2_polyglot_repo_roster.csv` | **Yes** | 33,512 | `0c3e1696733d4a9cfb2604c5288f916108b043c1548b72754702c6044d8521d8` |

---

## 3. Re-Run Diff Audit

`git diff --unified=0` against Commit #1 (`8b71e38`) confirmed **zero numerical or figure changes** anywhere in the repository. Outside of this proof certificate, the only tracked modifications are execution timestamps, log-path references, runtime (`21.62` -> `20.86` seconds), and SHA-256 manifest hashes for those `4` timestamped summary files across `6` files:

- `replication/results/POLYGLOT_MODERNIZATION_REPORT.md` (UTC timestamp updated)
- `replication/results/polyglot_statistical_synthesis.json` (`metadata.generated_utc` updated)
- `replication/results/attrition_summary.json` (`generated_utc` and `source_synthesis_sha256` updated)
- `replication/results/polyglot_sensitivity_and_tooling_summary.json` (`execution_timestamp_utc`, `ts_log_path`, and `elapsed_sec` updated)
- `replication/results/export_checksum_manifest.json` (`4` timestamped summary SHA-256s refreshed)
- `replication/VERIFICATION_REPORT.md` (verification UTC timestamp updated after re-validation with this certificate present)
