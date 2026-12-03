---
title: "SSRN Working Paper & Zenodo Release Runbook"
intent: "Step-by-step publication checklist for reserving/depositing the Zenodo archive, stamping the Zenodo DOI into the Classic Academic SSRN PDF, running clean-room Mode B verification, and submitting to SSRN."
type: "reference"
status: "active"
last_updated: "2026-12-02"
---

# SSRN Working Paper & Zenodo Release Guide

## Step 1: Reserve / Deposit Zenodo DOI (`Gate 7B`)

1. Reserve a Zenodo DOI (or prepare the clean release archive without a GitHub commit-hash wrapper folder) via [Zenodo](https://zenodo.org) (creator: `Kumar, Shashi Nath`, ORCID `0009-0001-2864-4241`, metadata pre-filled in `.zenodo.json`) and record the assigned DOI (`10.5281/zenodo.<ZENODO_ID>`).
2. Stamp the assigned DOI into `CITATION.cff`, `.zenodo.json`, `README.md`, `paper/README.md`, and `paper/manuscript.md` frontmatter (replacing `Pending Zenodo Deposit (to be stamped at Gate 7B)`), then build the clean Zenodo `.zip` archive.

## Step 2: Compile the Final Classic Academic SSRN PDF (`Gate 7B`)

Note: The working-paper PDF is intentionally left un-stamped until the live Zenodo DOI is minted. Run this single command after receiving the DOI:

```bash
python3 replication/scripts/02_generate_figures_and_pdf.py --zenodo-doi 10.5281/zenodo.<ZENODO_ID>
```

That regenerates `paper/Mirages_of_Language_and_Compiler_Shields_SSRN_Working_Paper.pdf` from canonical `paper/manuscript.md` + `paper/references.bib` using STIX Academic serif typography, booktabs tables, 300-DPI figures, Cover-page metadata, and clickable Zenodo DOI citations.

## Step 3: Synchronized Release (`Gate 7C`), Clean-Room Mode B Verification (`Gate 7D`) & SSRN Back-Stamp (`Gate 7E`)

- **Title:** `Mirages of Language and Compiler Shields: Polyglot Failure Physics, Monorepo Scale, and AI Coding-Agent Reliability`
- **Author & ORCID:** `Shashi Nath Kumar` (`Independent Researcher`, `0009-0001-2864-4241`)
- **Keywords:** `polyglot software modernization; AI coding agents; compiler shields; selection bias; architectural fitness functions; SZZ defect attribution; monorepo scale; dependency injection drift; Rust concurrency`
- **JEL Classifications:** `C81`, `L86`, `O33`
- **Release & Post-Release Verification (`Gate 7C–7E`):** Push `main --tags` (`v1.0.0`) on `kumarshaz/polyglot-modernization-replication`, complete the Zenodo `.zip` deposit publication, execute clean-room Mode B verification on `verify/v1.0.0-replication-evidence`, upload the stamped PDF to SSRN, and back-stamp the SSRN Abstract ID (`--ssrn-id <SSRN_ID>`, `docs(citation): add SSRN Abstract ID <SSRN_ID>`) into both this repository and the upstream private research hub.
