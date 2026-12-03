---
title: "Offline Replication Verification Certificate (181-Repo Scope A)"
intent: "Cryptographic SHA-256, 181-repo independent statistical recomputation, static AST zero-fabrication, and exhaustive zero-leakage verification certificate for polyglot-modernization-replication."
type: "reference"
status: "active"
skills_applied:
  - "preprint-replication-packager"
last_updated: "2026-12-03"
---

# Open-Science Verification Certificate (181-Repo Package)

- **Verified Timestamp (UTC):** `2026-12-03T04:51:50Z`
- **Result:** **`21 / 21` PASSED (`0` Failed)**
- **Mode:** Strict Offline Audit (Zero Network Calls, Zero API Keys, Zero Synthetic Data)

| Check | Status | Verification Evidence |
| :--- | :---: | :--- |
| `Part1 Manifest Exists` | **PASS** | `replication/results/export_checksum_manifest.json` |
| `Part1 Manifest Valid Finite JSON` | **PASS** | `err=None` |
| `Part1 Manifest Lists >= 24 Artifacts Including Report & All 16 CSV Tables` | **PASS** | `count=26 missing_tables=[]` |
| `Part1 Cryptographic SHA-256 & Byte-Size Parity (All Manifest Artifacts)` | **PASS** | `mismatches=[]` |
| `Part1 Zero NaN/Inf/Parse Errors Across All Manifest CSVs & JSONs` | **PASS** | `errors=[]` |
| `Part1 Tier-2 Roster == 181 Cloned Repos (57 Java, 30 C#, 31 Go, 30 Rust)` | **PASS** | `total=181 java=57 csharp=30 go=31 rust=30` |
| `Part1 Compiler Shields Ledger == 181 Repos (57 Java, 30 C#, 31 Go, 30 Rust; 10 Java ArchUnit)` | **PASS** | `total=181 java=57 csharp=30 go=31 rust=30 java_archunit=10` |
| `Part1 Shield Adoption Timeline Covers 181/181 Repos (248 Rows, 0 UTC Inversions)` | **PASS** | `rows=248 repos=181 inversions=[]` |
| `Part2 Recomputed Attrition Conservation (23,104 Raw -> 20,914 Clean -> 8,783 Target -> 8,677 Paired Cox)` | **PASS** | `raw=23104 u30=23103 src=21157 clean=20914 target=8783 cox_paired=8677` |
| `Part2 JSON Attrition Conservation Valid Across All Stages (n_raw - n_excl == n_final)` | **PASS** | `stages=53 bad=[]` |
| `Part2 BareGit_SameWindow_Human Integrity (801 Rows, 23 Java Repos, 0 Overlap, 0 Bots, Cox HR~0.9781)` | **PASS** | `rows=801 repos=23 overlap=0 bots=0 shift_HR=0.9781 p=0.677193830745517` |
| `Part2 G-01..G-05 All CLOSED & Recomputed Counts Match (G-01 Java 28/2908/635; G-04 4719; G-05 16236)` | **PASS** | `closed=True Java=(28,2908,495/635) G04=4719 G05=16236` |
| `Part2 RQ1 Recomputed Paired MH (Java 1.3151, C# 0.8553, Go 1.1785, Rust 0.8323)` | **PASS** | `Java_MH=1.3151 C#_MH=0.8553 Go_MH=1.1785 Rust_MH=0.8323` |
| `Part2 RQ1 FE Logit (Java OR~1.421 p<0.01; Pooled G=105 OR~1.113 p>0.05, Interaction~0.977, Hotspot~3.168)` | **PASS** | `Java_OR=1.4211 Pooled_OR=1.1126 Inter=0.9774 HS=3.1681` |
| `Part2 m06 Java Architectural Deep-Dive (Enterprise DI 20 paired HR~1.236 p<0.01 vs Top3-Out 24 paired HR~1.062 p>0.50)` | **PASS** | `Ent_DI=(20,HR=1.2361,p=0.00448724) Top3Out=(24,HR=1.0618,FE=0.9802)` |
| `Part2 RQ2 Mechanism Decomposition Excl. hmislk/hmis (Managed_OO DI 11.92% vs Compiled 3.96%; Java Ag DI 11.16% vs Hu 11.18%, Domain 44.89%)` | **PASS** | `MOO_DI=265/2224 (11.92%) vs Comp=74/1870 (3.96%) / Java_Ag_DI=47/421 Dom=189/421` |
| `Part2 RQ3 Selection Mirage (Raw Java Low 87.73% vs High 42.41%; Maturity-Controlled Cox n=3,360/cl=44 All Shields Null & Age HR~0.653; 6-Switcher DiD Null)` | **PASS** | `Raw_Java=(729/831 vs 81/191) Cox_Shields=(-Werror:0.9946, Arch:1.1359, Null:0.8616, Stat:0.8671, Age:0.6531) DiD=(0.9429/1.1102)` |
| `Part2 RQ4 AgenticFlict (4,708 Repos, 12,564 PRs: 40.87% vs 22.13%, OR~2.322), AgenticPRs FE (n=16,214, G=60), & Force-Push FE (OR~0.555, Cold~0.291)` | **PASS** | `AgenticFlict_OR=2.322 TQ_adapted=0.9818 assert6=0.8715 FP_All=0.5549 FP_Cold=0.291` |
| `Part2 m03b Line-Blame Calibration (N=240, 110 Repos: 30.83% Strict, 42.50% +-5L, 57.50% FP) & m06 Other-Java (30/30 Excl. hmislk/hmis)` | **PASS** | `m03b=(74/240 [25.33,36.94]%, prox5=102, fp=138, repos=110) OtherJava=30` |
| `Part3 Static AST Zero-Fabrication Scan Across replication/**/*.py` | **PASS** | `scanned=25 violations=[]` |
| `Part4 Exhaustive Zero-Leakage Scan (Private Paths, Workspace Refs & Zone Identifiers)` | **PASS** | `scanned=71 agents_md=False hits=[]` |
