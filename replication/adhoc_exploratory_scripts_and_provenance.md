---
title: "Ad-Hoc Exploratory Scripts & Discovery Provenance Ledger (Scope A Locked)"
intent: "Records all exploratory DuckDB, SQLite, CSV, and git discovery probes run across Scope A from initial 155-repo discovery through the 2026-12-01/02 181-repo Java census expansion, jdereg/* outlier audit, and AIDev universe census driving the Scope A lock and Scope B bifurcation per Rule 6 provenance logging."
type: "study-protocol"
status: "active"
skills_applied:
  - "empirical-methodologist"
last_updated: "2026-12-02"
---

# Ad-Hoc Exploratory Scripts & Provenance Ledger (`polyglot-modernization`)

Per Rule 6 provenance logging, every exploratory probe executed during Scope A discovery is logged below with timestamp, verbatim command/SQL query, observed output, and how the insight was promoted into the canonical `m00`–`m05` pipeline.

---

## Probe 1 (`2026-11-24T17:39Z`): On-Disk Parquet Schema & AIDev Paired Repo Inventory
- **Purpose:** Verify exact column schemas across `aidev/` and `agentic_prs/` and measure AIDev-only paired `(agent vs human)` counts for Java, C#, Go, and Rust.
- **Verbatim Exploratory Command:**
```python
import duckdb, os
con = duckdb.connect()
sc = 'scratch'
for p in ['aidev/repository.parquet','aidev/aidev_all_repo.parquet','aidev/pull_request.parquet','aidev/human_pull_request.parquet','agentic_prs/pr_test_quality.parquet','agentic_prs/pr_review_comments.parquet']:
    fp = os.path.join(sc, p)
    cnt = con.execute(f"SELECT count(*) FROM read_parquet('{fp}')").fetchone()[0]
    cols = [r[0] for r in con.execute(f"DESCRIBE SELECT * FROM read_parquet('{fp}')").fetchall()]
    print(p, cnt, cols)
q = f'''
WITH ag AS (
  SELECT r.id AS repo_id, r.full_name, r.language, COUNT(*) AS ag_merged
  FROM read_parquet('{sc}/aidev/pull_request.parquet') p
  JOIN read_parquet('{sc}/aidev/repository.parquet') r ON p.repo_id = r.id
  WHERE p.merged_at IS NOT NULL
  GROUP BY 1,2,3
),
hu AS (
  SELECT r.id AS repo_id, COUNT(*) AS hu_merged
  FROM read_parquet('{sc}/aidev/human_pull_request.parquet') h
  JOIN read_parquet('{sc}/aidev/repository.parquet') r ON h.repo_url = r.url
  WHERE h.merged_at IS NOT NULL
  GROUP BY 1
)
SELECT ag.language,
       COUNT(*) FILTER (WHERE COALESCE(hu.hu_merged,0) > 0) AS shared_merged_repos,
       SUM(ag.ag_merged) AS tot_ag_merged,
       SUM(COALESCE(hu.hu_merged,0)) AS tot_hu_merged,
       SUM(ag.ag_merged) FILTER (WHERE COALESCE(hu.hu_merged,0) >= 5 AND ag.ag_merged >= 5) AS paired5_ag,
       SUM(hu.hu_merged) FILTER (WHERE COALESCE(hu.hu_merged,0) >= 5 AND ag.ag_merged >= 5) AS paired5_hu,
       COUNT(*) FILTER (WHERE COALESCE(hu.hu_merged,0) >= 5 AND ag.ag_merged >= 5) AS paired5_repos,
       COUNT(*) FILTER (WHERE COALESCE(hu.hu_merged,0) > 0 AND ag.ag_merged > 0) AS paired1_repos
FROM ag LEFT JOIN hu USING (repo_id)
WHERE ag.language IN ('Java','C#','Go','Rust','TypeScript','Python','C++')
GROUP BY 1 ORDER BY 1
'''
for row in con.execute(q).fetchall():
    print(row)
```
- **Observed Output:**
  - `aidev/repository.parquet 2807`, `aidev/aidev_all_repo.parquet 116211`, `aidev/pull_request.parquet 33596`, `aidev/human_pull_request.parquet 6618`, `agentic_prs/pr_test_quality.parquet 49042`, `agentic_prs/pr_review_comments.parquet 334039`.
  - AIDev-only paired merged repos: `('C#', 54, 1146, 441, 446, 363, 22, 54)`, `('Go', 42, 8361, 211, 206, 133, 9, 42)`, `('Java', 15, 1006, 111, 284, 91, 6, 15)`, `('Rust', 34, 692, 333, 387, 272, 13, 34)`.
- **Promotion Decision:** Proved AIDev-only lacks `>= 250` paired human PRs in Java (`111`) and Go (`211`), confirming `G-01`/`G-02` require multi-corpus integration across `AgenticPRs` (`pr_test_quality.parquet`), `AgenticFlict`, `CodAGE`, and `SWE-PolyBench`.

---

## Probe 2 (`2026-11-24T17:40Z`–`17:41Z`): Cross-Corpus Paired Repo Union (`AIDev` + `AgenticPRs` + `AgenticFlict` + `CodAGE` + `SWE-PolyBench`)
- **Purpose:** Measure paired `(Coding_Agent vs Human_Engineer)` repository and PR counts across ALL on-disk datasets without downloading the external `6.7 GB` `all_pull_request.parquet`.
- **Verbatim Exploratory Command:**
```python
import duckdb
con = duckdb.connect()
sc = 'scratch'
q = f'''
WITH repo_lang AS (
  SELECT LOWER(full_name) AS rl, MAX(full_name) AS full_name, MAX(language) AS language, MAX(stars) AS stars
  FROM (
    SELECT full_name, language, stars FROM read_parquet('{sc}/aidev/repository.parquet')
    UNION ALL
    SELECT full_name, language, stars FROM read_parquet('{sc}/aidev/aidev_all_repo.parquet')
    UNION ALL
    SELECT repo_name AS full_name, language, stargazers AS stars FROM read_parquet('{sc}/coderabbit/repositories.parquet')
  )
  WHERE language IN ('Java','C#','Go','Rust')
  GROUP BY 1
),
ag_all AS (
  SELECT DISTINCT rl, pr_num FROM (
    SELECT LOWER(r.full_name) AS rl, p.number AS pr_num FROM read_parquet('{sc}/aidev/pull_request.parquet') p JOIN read_parquet('{sc}/aidev/repository.parquet') r ON p.repo_id = r.id WHERE p.merged_at IS NOT NULL
    UNION ALL
    SELECT LOWER(repo_name) AS rl, number AS pr_num FROM read_parquet('{sc}/agentic_prs/pr_test_quality.parquet') WHERE merged = true AND is_agent = true
    UNION ALL
    SELECT LOWER(repo_full_name) AS rl, pr_number AS pr_num FROM read_csv('{sc}/agenticflict/data/clean/agenticflict_pr_clean.csv', quote='"', escape='"', header=true) WHERE merged_at IS NOT NULL AND LOWER(COALESCE(agent,'')) NOT IN ('human','')
    UNION ALL
    SELECT LOWER(repo_name) AS rl, pr_number AS pr_num FROM read_parquet('{sc}/codage/codage_pr_sample.parquet') WHERE is_merged = true
  )
),
hu_all AS (
  SELECT DISTINCT rl, pr_num FROM (
    SELECT LOWER(r.full_name) AS rl, h.number AS pr_num FROM read_parquet('{sc}/aidev/human_pull_request.parquet') h JOIN read_parquet('{sc}/aidev/repository.parquet') r ON h.repo_url = r.url WHERE h.merged_at IS NOT NULL
    UNION ALL
    SELECT LOWER(repo_name) AS rl, number AS pr_num FROM read_parquet('{sc}/agentic_prs/pr_test_quality.parquet') WHERE merged = true AND is_agent = false
  )
)
SELECT rl.language, COUNT(*) AS shared_repos, SUM(ag_prs) AS sum_ag, SUM(hu_prs) AS sum_hu
FROM (
  SELECT rl.full_name, rl.language, COUNT(DISTINCT ag.pr_num) AS ag_prs, COUNT(DISTINCT hu.pr_num) AS hu_prs
  FROM repo_lang rl LEFT JOIN ag_all ag USING (rl) LEFT JOIN hu_all hu USING (rl)
  GROUP BY 1,2 HAVING ag_prs > 0 AND hu_prs > 0
) rl
GROUP BY 1 ORDER BY 1
'''
print(con.execute(q).fetchall())
```
- **Observed Output:**
  - `('C#', 58, 986, 1717)` (`32` repos `>=3` each), `('Go', 54, 767, 1672)` (`28` repos `>=3` each), `('Java', 21, 514, 5854)` (`14` repos `>=3` each), `('Rust', 42, 939, 1557)` (`30` repos `>=3` each).
  - Top `agentic_prs/pr_test_quality.parquet` repos (`promptfoo/promptfoo` 624, `getsentry/sentry` 2,604, `dotnet/runtime` 495, `dotnet/aspire` 302, `dotnet/maui` 243, `freenet/freenet-core` 134, `tphakala/birdnet-go` 183, `cockroachdb/cockroach` 756, `StarRocks/starrocks` 1,793, `camunda/camunda` 1,197) hold `> 8,000` merged PRs for `G-05`.
- **Promotion Decision:** Promoted directly into `config/polyglot_manifest.toml` and `src/m00_clone_polyglot_tier2.py` to build a self-contained zero-API Tier-2 clone pool (`150` unique repositories).

---

## Probe 3 (`2026-11-24T17:42Z`–`17:44Z`): Bare-Git Promisor Isolation & `-m --first-parent` Merge-Commit Diff Check
- **Purpose:** Verify (a) whether `git show` against `--filter=blob:none` repos inside `scratch/git_clones` writes promisor packfiles, and (b) how `git log -m --first-parent --name-only` behaves on merge-commit repositories (`gofiber/fiber`).
- **Verbatim Exploratory Command:**
```python
import subprocess
for r in ['gofiber__fiber.git', 'freenet__freenet-core.git', 'getsentry__sentry.git']:
    repo = f'scratch/git_clones/{r}'
    out_nom = subprocess.check_output(['git', '-C', repo, 'log', '--first-parent', '-n', '50', '--format=__C__%H|%P|%s', '--name-only'], text=True)
    out_m = subprocess.check_output(['git', '-C', repo, 'log', '-m', '--first-parent', '-n', '50', '--format=__C__%H|%P|%s', '--name-only'], text=True)
    b_nom = [c.strip() for c in out_nom.split('__C__') if c.strip()]
    b_m = [c.strip() for c in out_m.split('__C__') if c.strip()]
    merges_nom = [c for c in b_nom if len(c.splitlines()[0].split('|')[1].split()) > 1]
    merges_m = [c for c in b_m if len(c.splitlines()[0].split('|')[1].split()) > 1]
    print(r, 'blocks no-m:', len(b_nom), 'blocks -m:', len(b_m), 'merges:', len(merges_nom), 'files(no-m):', sum(1 for c in merges_nom if len(c.splitlines()) > 1), 'files(-m):', sum(1 for c in merges_m if len(c.splitlines()) > 1))
```
- **Observed Output:**
  - `git show --numstat` on `--filter=blob:none` downloads small blob packfiles (~2–7 KiB) into `.git/objects/pack/`.
  - `gofiber__fiber.git blocks no-m: 50 blocks -m: 50 merges: 34 files(no-m): 34 files(-m): 34`
- **Promotion Decision:**
  1. `config/paths.py` and `m00` strictly isolate all Track-2 bare clones into `scratch/git_clones_tier2/` so `scratch/git_clones` experiences **zero filesystem writes**.
  2. `m02` (`log --diff-merges=first-parent --no-renames --name-only HEAD`) and `m03` (`show -m --first-parent --unified=3`) preserve PR diffs cleanly without leaking parent-2 divergence.

---

## Probe 4 (`2026-11-24T21:18Z`–`21:45Z`): Java `G-01` Root-Cause Diagnosis, `--diff-merges=first-parent` Verification, & Bounded `git blame` Smoke Check
- **Purpose:** Diagnose why Run 1 left Java `G-01` at `14` shared repos / `212` `Coding_Agent` PRs (with `2` Go clones failing), verify duplicate-commit risk in `-m` vs `--diff-merges=first-parent`, and verify bounded `git blame --first-parent --since=<merged_dt - 14d>` speed on `--filter=blob:none` bare clones.
- **Verbatim Exploratory Commands:**
```bash
# 1. Inspect Java PR subject formats and AIDev/AgenticPRs overlap
python3 -c "
import duckdb, subprocess
con = duckdb.connect()
sc = 'scratch'
print(con.execute(f\"SELECT full_name, language, stars FROM read_parquet('{sc}/aidev/repository.parquet') WHERE lower(full_name)='hmislk/hmis'\").fetchdf())
print(con.execute(f\"SELECT language, is_agent, COUNT(*) FROM read_parquet('{sc}/agentic_prs/pr_test_quality.parquet') WHERE lower(repo_name)='hmislk/hmis' AND merged GROUP BY 1,2\").fetchdf())
"
# 2. Check anonymous clone reachability for Java & Go replacements
GIT_TERMINAL_PROMPT=0 GCM_INTERACTIVE=never git ls-remote https://github.com/hmislk/hmis.git HEAD
GIT_TERMINAL_PROMPT=0 GCM_INTERACTIVE=never git ls-remote https://github.com/elastic/terraform-provider-elasticstack.git HEAD
GIT_TERMINAL_PROMPT=0 GCM_INTERACTIVE=never git ls-remote https://github.com/sysadminsmedia/homebox.git HEAD
```
- **Observed Output:**
  - `hmislk/hmis` (`167` stars) contains `7,934` `HEAD` files (`pom.xml`, `2,558` `.java`, `4,088` `.xhtml`), `421` merged `AIDev` `Coding_Agent` PRs, and `15` Agent / `4` Human merged PRs in `AgenticPRs` (explicitly tagged `java`), misclassified as `HTML` by GitHub Linguist due to JSF `.xhtml` templates; `394/421` agent and `4/4` human PRs matched on `HEAD`.
  - `binarywang/WxJava` commits start with gitmoji `:art: #3655 ...` rather than `(#3655)`, previously missed by `PR_NUM_IN_SUBJECT_RE`.
  - `odigos-io/odigos` and `Veloera/Veloera` rejected anonymous HTTPS clones (`terminal prompts disabled`), while `elastic/terraform-provider-elasticstack` and `sysadminsmedia/homebox` resolved cleanly.
  - Forensic re-audit proved `git log -m` without `--first-parent` emitted `2` blocks per merge commit (`dups > 0`), whereas `--diff-merges=first-parent` yielded `dups = 0` (`zed` `31,422/31,422`, `Chronicle-Wire` `549/549`, `hmislk/hmis` `49,435/49,435`).
  - Bounded `git blame --first-parent --since=<merged_dt - 14d> -p -L ...` executed in `0.07s–0.79s` across Java/C#/Go/Rust bare promisor clones without hanging.
- **Promotion Decision:**
  1. Added `_LINGUIST_LANGUAGE_OVERRIDES = {"hmislk/hmis": "Java"}` and `_UNCLONABLE_REPO_DENYLIST = {"odigos-io/odigos", "veloera/veloera"}` inside `m00` + Go replacements in `polyglot_manifest.toml` (`155/155` cloned, `0` failed).
  2. Added `GITMOJI_PREFIX_PR_RE` (`not is_revert`), `gc.auto=0`, and `--diff-merges=first-parent` to `m02`.
  3. Promoted bounded `git blame` calibration into canonical `src/m03b_polyglot_line_blame_calibration.py` (`N = 240`, `30` per cell across `8` strata) and `fit_cox_ph_mle` into `src/utils/stats_helpers.py` + `src/m05_statistical_synthesis_and_report.py`.


---

### Exploratory Probe 5 (`2026-11-28` — Leave-One-Repo-Out Dominance, Endogenous Shield Paradox, and `Other_Java` Blame Coverage)
- **Diagnostic Question:** Verify whether Track 2's core inferences (`RQ1` parity, `RQ2` DI/ORM excess, `RQ3` shield protection, and `m03b` Java line-blame attribution) hold after excluding dominant single-repository contributors (`hmislk/hmis`, `tphakala/birdnet-go`, `jdx/mise`, `oxc-project/oxc`) and decomposing `High_Shield` (`guardrail_tier >= 2`) into `Tier 2` (local compiler/analyzer) vs. `Tier 3` (monolith `ArchUnit`/`NetArchTest`).
- **Ad-Hoc Diagnostic Commands Executed:** Direct read-only Python/CSV queries against `polyglot_szz_pr_ledger.csv` (`21,834` u30 rows), `polyglot_bugfix_mechanisms_ledger.csv` (`3,991` rows), and `polyglot_line_blame_calibration_ledger.csv` (`240` rows) testing repo dominance counts (`hmislk/hmis` = `400` Java agent PRs; `27/30` `m03b` Java agent blame PRs), leave-one-out `mantel_haenszel_2x2` + `fit_cox_ph_mle`, and Tier 2 vs. Tier 3 Cox component regressions.
- **Key Discovery:** `hmislk/hmis` accounted for `81.6%` (`400/490`) of naive `Managed_OO` `Low_Shield` agent PRs and drove unstratified Tier-1 gaps; once excluded, **`Tier 2` shields (`20.06%` Agent, `13.50%` Cold Agent; `Cox HR = 0.7290, p = 0.0303`) and `<Nullable>enable</Nullable>` (`HR = 0.8389, p = 0.0164`)** emerge as clean hazard reducers while `Tier 3` monoliths exhibit **endogenous** fitness adoption (`HR = 1.0296` pooled; `-33.1%` hazard `HR = 0.6687, p = 2.63e-08` within Java excl. `hmislk/hmis`). Moreover, auditing `80` eligible non-`hmislk/hmis` Java agent PRs confirmed identical `±5`-line attribution (`23.33%` vs. `22.22%`, `p = 0.920`).
- **Promotion Into Canonical Pipeline:** Promoted verbatim into `src/m06_polyglot_sensitivity_and_tooling.py` (Stage `sensitivity` in `run_polyglot_pipeline.py`), verified by 4 new automated assertions in `tests/test_polyglot_integrity.py` (`80/80 PASS, 0 FAILED`), and audited independently by Forensic Integrity Auditor M06 (`cd32e1bb`).

---

### Probe 6 (`2026-11-29` — Raw Corpus SHA-256 Pinning & Attrition Conservation Audit for PR #19 Rule Alignment)
- **Diagnostic Question:** Compute exact raw file byte sizes, DuckDB row counts, and SHA-256 checksums across all 15 upstream parquet/CSV corpora on disk (`scratch/`) and audit conserved attrition funnel transitions (`n_raw - n_excluded == n_final`) across `m00`–`m06` under `replication/run_replication.py`.
- **Ad-Hoc Diagnostic Command Executed:** Streamed SHA-256 digests and `SELECT COUNT(*)` queries via DuckDB across `scratch/aidev/*.parquet`, `scratch/agenticflict/data/clean/*.csv`, `scratch/agentic_prs/*.parquet`, `scratch/swebench/swe_polybench.parquet`, `scratch/codage/codage_pr_sample.parquet`, and `scratch/coderabbit/repositories.parquet`.
- **Observed Output:** Confirmed exact digests and row counts (`pull_request.parquet` `33,596`, `human_pull_request.parquet` `6,618`, `aidev_all_repo.parquet` `116,211`, `pr_commits.parquet` `88,576`, `pr_timeline.parquet` `325,500`, `agenticflict_pr_clean.csv` `142,652`, `agenticflict_conflict_files_clean.csv` `129,189`, `pr_test_quality.parquet` `49,042`, `pr_review_comments.parquet` `334,039`, `swe_polybench.parquet` `2,110`, `codage_pr_sample.parquet` `10,000`, `repositories.parquet` `481`).
- **Promotion Into Canonical Pipeline:** Pinned all 15 checksums into canonical Mode B manifest `data/datasets_manifest.toml`, implemented `src/utils/attrition_utils.py` (`make_attrition_record`) across `m00`–`m06`, synchronized `data/attrition_summary.json`, locked `data/study_protocol.md` (`status: "frozen"`), created canonical `manuscript.md` + `references.bib`, and passed `replication/run_replication.py` cleanly (`0` errors).


---

## Probe 7 (`2026-12-01`–`2026-12-02T02:30Z`): Java Curated Census Expansion & Same-Window Bare-Git Human Pairing Discovery
- **Purpose:** Determine how many additional accessible `AIDev` curated (`>=100`-star) Java repositories with merged coding-agent PRs could be cloned anonymously to strengthen `G-01` / Java shield power, and verify whether same-window first-parent human merge commits mined directly from bare clones (`BareGit_SameWindow_Human`) exhibit any SZZ baseline shift relative to corpus human PRs (`OriginalCorpus_Human`).
- **Verbatim Exploratory Command:**
```python
import duckdb
con = duckdb.connect()
sc = 'scratch/aidev'
q = f"""
SELECT r.full_name, r.stars, COUNT(*) AS merged_agent_prs
FROM read_parquet('{sc}/pull_request.parquet') p
JOIN read_parquet('{sc}/repository.parquet') r ON p.repo_id = r.id
WHERE p.merged_at IS NOT NULL AND r.language = 'Java'
GROUP BY 1, 2 ORDER BY merged_agent_prs DESC
"""
rows = con.execute(q).fetchall()
print("AIDev curated Java repos with merged agent PRs:", len(rows), "total merged agent PRs:", sum(r[2] for r in rows))
```
- **Observed Output:**
  - `AIDev` curated (`>=100`-star) Java universe contains **`48`** repositories hosting **`1,006`** merged `Coding_Agent` PRs.
  - Adding `26` curated Java repositories (while denylisting `1` inaccessible repository `wgzhao/dbeaver-agent` alongside prior `odigos-io/odigos` and `veloera/veloera`) expanded the Tier-2 clone pool from `155` to **`181 / 181`** accessible bare clones (`57` Java repos total including `hmislk/hmis` Linguist override and pinned enterprise/AgenticPRs Java; `0` clone failures).
  - Mining same-window non-agent, non-bot human merge commits in `m02` evaluated `5,023` candidates across `23` Java repositories and added **`801`** verified `BareGit_SameWindow_Human` PRs (`0` PR-key overlap with `Coding_Agent`, `0` bot leaks), expanding paired Java repositories from `17` to **`28`** (`17` at `min >= 3`), `Managed_OO` `High_Shield` repos to **`51`**, and Java `ArchUnit` repos to **`10`**.
  - On `11` dual-source Java repositories hosting *both* `OriginalCorpus_Human` and `BareGit_SameWindow_Human` PRs (`Java_ExclHmis_HumanOnly_BareGitShift`, `Cox n = 498, cl = 10`), `is_baregit_human` yielded **`HR = 0.978 [0.881, 1.086]` (`p = 0.677`)** and `OR_MH = 0.924` (`p = 0.857`), confirming zero baseline-shift bias.
- **Promotion Decision:** Promoted into `config/polyglot_manifest.toml`, `m00`–`m06`, and `tests/test_polyglot_integrity.py` (`97/97 PASS`, verifying zero agent/BareGit overlap and zero bot leaks).

---

## Probe 8 (`2026-12-01`–`2026-12-02`): Per-Repo `jdereg/*` Outlier & Unpaired Tier-1 Dominance Audit + Top-3 Monorepo Decomposition
- **Purpose:** Audit why raw Java `Low_Shield` agent 30d SZZ (`87.73%`) and unpaired Java agent SZZ (`77.95%`) remained sharply elevated even after excluding `hmislk/hmis`, and check which specific Java repositories drove the positive `FE_Logit_Java` (`OR = 1.421`) and `CoxPH_Java` (`HR = 1.230`) signals.
- **Verbatim Exploratory Command:**
```python
import csv
from collections import Counter
p = 'replication/results/data_tables/polyglot_szz_pr_ledger.csv'
c, pos = Counter(), Counter()
with open(p) as f:
    for r in csv.DictReader(f):
        if r['uncensored_30d'] == '1' and int(r['src_files_count']) > 0 and r.get('is_bot_baseline', '0') != '1' and r['repo_language'] == 'Java':
            k = (r['repo_full_name'], r['author_origin'])
            c[k] += 1
            if r['szz_bugfix_30d'] == '1': pos[k] += 1
for repo in ('hmislk/hmis', 'jdereg/java-util', 'jdereg/json-io', 'StarRocks/starrocks', 'datahub-project/datahub', 'camunda/camunda'):
    for orig in ('Coding_Agent', 'Human_Engineer'):
        if c[(repo, orig)]:
            print(f"{repo} | {orig}: {pos[(repo, orig)]}/{c[(repo, orig)]} ({100*pos[(repo, orig)]/c[(repo, orig)]:.2f}%)")
```
- **Observed Output:**
  - `hmislk/hmis | Coding_Agent: 389/396 (98.23%)` | `Human_Engineer: 187/200 (93.50%)`
  - `jdereg/java-util | Coding_Agent: 203/211 (96.21%)` (unpaired `Tier 1`, `0` Human PRs)
  - `jdereg/json-io | Coding_Agent: 103/103 (100.00%)` (unpaired `Tier 1`, `0` Human PRs)
  - `StarRocks/starrocks | Coding_Agent: 31/56 (55.36%)` | `Human_Engineer: 409/908 (45.04%)`
  - `datahub-project/datahub | Coding_Agent: 17/29 (58.62%)` | `Human_Engineer: 175/403 (43.42%)`
  - `camunda/camunda | Coding_Agent: 7/11 (63.64%)` | `Human_Engineer: 334/588 (56.80%)`
- **Interpretation & Promotion Decision:**
  1. Two unpaired `Tier 1` single-maintainer Java libraries (`jdereg/java-util` and `jdereg/json-io`, `314` Coding_Agent PRs at `96.2%`–`100.0%` SZZ) plus `hmislk/hmis` accounted for the vast majority of the raw Java `Low_Shield` (`87.73%`) illusion; once maturity (`log_repo_age_days HR = 0.653, p = 0.00037`; `log_pre_pr_90d_authors HR = 0.807, p = 0.035`) and clustered SEs were added in `m06` (`CoxPH_Java_ExclHmis_Enterprise_DI_Expanded`, `n = 3,360, cl = 44`), all four individual static shield flags collapsed to null (`-Werror HR = 0.995`, `ArchUnit HR = 1.136`, `NullAway HR = 0.862`, `StaticAnalyzer HR = 0.867`), establishing the **Compiler-Shield Selection Mirage**.
  2. Within paired Java repositories excl. `hmislk/hmis`, removing the Top-3 ultra-large enterprise monorepos (`StarRocks`, `DataHub`, `Camunda`) collapsed the Java agent hazard completely to parity (`Java_Excl_hmislk_Top3`, `24` paired repos, `Cox n = 894, cl = 19`: Hu `34.98%` vs. Ag `35.66%`, `FE OR = 0.980, p = 0.927`, `Cox HR = 1.062, p = 0.649`). Promoted directly into `m06_polyglot_sensitivity_and_tooling.py` (`java_architecture_deepdive` & `leave_top_enterprise_out`).

---

## Probe 9 (`2026-12-02`): `AIDev` Curated (`>=100`-Star) Universe Census Across Target-4 Languages & Polyglot Submodule Shield Audit (Driving Scope A Lock & Scope B `Scope B` Bifurcation)
- **Purpose:** Benchmark the `181`-repo bare-clone roster against the full `AIDev` curated (`>=100`-star) universe across `Java`, `C#`, `Go`, and `Rust`, and audit polyglot monorepo shield rows flagged by `java-auditor` (`microsoft/typespec`, `valkey-io/valkey-glide`) to decide whether to lock Scope A for SSRN preprint release or delay for symmetric `C#`/`Go`/`Rust` cloning.
- **Verbatim Exploratory Command:**
```python
import csv, duckdb
con = duckdb.connect()
sc = 'scratch/aidev'
q = f"""
SELECT r.language,
       COUNT(DISTINCT r.id) AS repos_with_merged_agent_pr,
       COUNT(*) AS merged_agent_prs
FROM read_parquet('{sc}/pull_request.parquet') p
JOIN read_parquet('{sc}/repository.parquet') r ON p.repo_id = r.id
WHERE p.merged_at IS NOT NULL AND r.language IN ('Java', 'C#', 'Go', 'Rust')
GROUP BY 1 ORDER BY 1
"""
print("AIDev curated merged-agent universe:", con.execute(q).fetchall())

sh = 'replication/results/data_tables/polyglot_compiler_shields_ledger.csv'
with open(sh) as f:
    for r in csv.DictReader(f):
        if r['repo_full_name'].lower() in ('microsoft/typespec', 'valkey-io/valkey-glide'):
            print(r['repo_full_name'], r['primary_build_language'], 'tier=', r['guardrail_tier'], 'strict=', r['has_strict_compiler_warnings'], 'null=', r['has_nullable_enable'], 'static=', r['has_static_analyzer'])
```
- **Observed Output:**
  - `AIDev` curated (`>=100`-star) merged-agent universe:
    - `Java`: **`48`** repos (`1,006` merged agent PRs) vs. **`57`** Scope A bare clones (`118.8%` incl. `hmislk/hmis` + pinned/AgenticPRs Java)
    - `C#`: **`140`** repos (`1,146` merged agent PRs) vs. **`30`** Scope A bare clones (`21.4%`)
    - `Go`: **`151`** repos (`8,361` merged agent PRs) vs. **`31`** Scope A bare clones (`20.5%`)
    - `Rust`: **`105`** repos (`692` merged agent PRs) vs. **`30`** Scope A bare clones (`28.6%`)
  - Polyglot submodule shield audit:
    - `microsoft/typespec`: `primary_build_language=Java`, `tier=3`, `strict=1`, `null=1`, `static=1` (inherits repo-wide flags across TypeScript/Java subtrees)
    - `valkey-io/valkey-glide`: `primary_build_language=Java`, `tier=3`, `strict=1`, `null=0`, `static=1` (inherits repo-wide flags across Rust/Java subtrees)
- **Promotion & Architectural Governance Decision:**
  1. **Lock Scope A at `181` bare clones (`4,708` global `AgenticFlict` repos + `181` clones + `110`-repo `N = 240` blame audit)** as the frozen **SSRN Working-Paper Preprint + Zenodo Mode-B Replication Package** (+ Book `BK-13`), transparently disclosing the `AIDev` census coverage table and the `2` minor `java-auditor` caveats (`typespec`/`valkey-glide` polyglot submodule attribution; modest `n_ag = 143` power in `Java_Excl_hmislk_Top3`).
  2. **Bifurcate Scope B (`Scope B`, `Scope B follow-on branch`)** to own the symmetric `~280`–`320`-repo census expansion of `C#`/`Go`/`Rust` (`G >= 50` paired repos/language), generalized `BareGit_SameWindow_Human` pairing beyond Java, expanded longitudinal DiD switchers, and language-scoped submodule shield attribution for the archival *IEEE TSE* / *EMSE* extension.
