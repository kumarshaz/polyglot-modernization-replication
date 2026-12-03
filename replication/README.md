---
title: "Replication Suite Guide: Mirages of Language and Compiler Shields"
intent: "Explains directory layout, 1-command offline verification, deterministic --recompute verification, Mode B dataset re-hydration, and standalone pipeline execution inside replication/."
type: "reference"
status: "active"
skills_applied:
  - "preprint-replication-packager"
last_updated: "2026-12-02"
---

# Replication Suite (`replication/`)

- `run_replication.py` — 1-command offline & deterministic `--recompute` auditor verifying all `26` SHA-256 checksummed CSV/JSON/MD artifacts, independent `RQ1`–`RQ4` statistical recomputations, `AST` zero-fabrication checks, and zero-leakage guarantees (`python3 replication/run_replication.py --write-report` / `--recompute`).
- `scripts/00_fetch_datasets.py` — Zero-API public corpus downloader (`--download-corpora` via Zenodo/HuggingFace with atomic streaming and post-download SHA-256 checks), local verifier (`--verify-only`), and anonymous bare-git repository cloner (`--only-clones --max-repos 181`, or combined `--all`).
- `scripts/01_challenge_track2_replication.py` — Independent `181`-repo verification harness backing `run_replication.py`.
- `scripts/02_generate_figures_and_pdf.py` — Generates all four 300-DPI Okabe-Ito publication figures in `paper/figures/` and compiles the Classic Academic STIX Serif SSRN working-paper PDF (`--zenodo-doi <DOI>`, `--ssrn-id <ID>`).
- `scripts/archive_results.py` — Clean standalone snapshot/restore utility saving timestamped snapshots of `replication/results/` under `replication/results/archive/`.
- `study_protocol.md` & `adhoc_exploratory_scripts_and_provenance.md` — Frozen Gate 5A→5B empirical protocol, Scope A caveats, and full Rule 6 discovery provenance ledger.
- `DATASETS.md` & `datasets_manifest.toml` — Upstream persistent DOIs/HF identifiers, SHA-256 checksums, and derived schema dictionary.
- `logs/verbose_analysis_execution.log` — Sanitized end-to-end execution log covering `m00`–`m06` and the `97 / 97` integrity test pass across the `181`-repo corpus.
- `results/` — Canonical `16` CSV enrichment ledgers (`results/data_tables/*.csv`), `8` sanitized JSON summaries, `attrition_summary.json`, `POLYGLOT_MODERNIZATION_REPORT.md`, and `export_checksum_manifest.json`.
- `pipeline/` — Full standalone empirical pipeline modules (`m00`–`m06`) and `97`-assertion integrity test suite.
