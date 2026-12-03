#!/usr/bin/env python3
"""
Result Archive & Snapshot Manager
=================================
Snapshots canonical evaluation results from `replication/results/` into
gitignored timestamped folders under `replication/results/archive/<tag>/`,
preventing historical runs from being overwritten and enabling clean restores.

Usage:
  python3 replication/scripts/archive_results.py --tag ssrn_v1
  python3 replication/scripts/archive_results.py --list
  python3 replication/scripts/archive_results.py --restore <snapshot_id>
"""

from __future__ import annotations

import argparse
import datetime
import json
import re
import shutil
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
REPLICATION_ROOT = SCRIPT_DIR.parent
REPO_ROOT = REPLICATION_ROOT.parent
RESULTS_DIR = REPLICATION_ROOT / "results"
TABLES_DIR = RESULTS_DIR / "data_tables"
ARCHIVE_ROOT = RESULTS_DIR / "archive"


def _sanitize_tag(raw_tag: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "_", raw_tag.strip()).strip("._-")
    return cleaned or "unlabeled"


def list_snapshots() -> None:
    if not ARCHIVE_ROOT.is_dir():
        print("No archived snapshots found. Archive directory is empty.")
        return
    snapshots = sorted(d.name for d in ARCHIVE_ROOT.iterdir() if d.is_dir())
    if not snapshots:
        print("No archived snapshots found.")
        return
    print(f"Found {len(snapshots)} archived result snapshot(s):")
    print("-" * 80)
    for snap_name in snapshots:
        sp = ARCHIVE_ROOT / snap_name
        meta_file = sp / "snapshot_manifest.json"
        tag_str = ""
        created_str = ""
        if meta_file.is_file():
            try:
                meta = json.loads(meta_file.read_text(encoding="utf-8"))
                tag_str = f" [Tag: {meta.get('tag', 'unlabeled')}]"
                created_str = f" (Created: {meta.get('created_utc', '')})"
            except (OSError, json.JSONDecodeError) as exc:
                print(f"  [WARN] Unreadable metadata in {snap_name}: {exc}", file=sys.stderr)
        n_json = sum(1 for p in sp.glob("*.json") if p.name != "snapshot_manifest.json")
        n_csv = sum(1 for _ in (sp / "data_tables").glob("*.csv")) if (sp / "data_tables").is_dir() else 0
        has_rep = 1 if (sp / "POLYGLOT_MODERNIZATION_REPORT.md").is_file() else 0
        print(f"  - {snap_name}{tag_str}{created_str} - {n_json} JSONs, {n_csv} CSVs, {has_rep} report")
    print("-" * 80)


def create_snapshot(tag: str | None = None) -> None:
    if not RESULTS_DIR.is_dir():
        print(f"ERROR: Results directory does not exist: {RESULTS_DIR.relative_to(REPO_ROOT)}", file=sys.stderr)
        sys.exit(1)

    ts = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d_%H%M%S")
    safe_tag = _sanitize_tag(tag) if tag else None
    folder_name = f"{ts}_{safe_tag}" if safe_tag else ts
    target_dir = ARCHIVE_ROOT / folder_name
    target_tables = target_dir / "data_tables"
    target_tables.mkdir(parents=True, exist_ok=True)

    json_count = 0
    for jp in sorted(RESULTS_DIR.glob("*.json")):
        shutil.copy2(jp, target_dir / jp.name)
        json_count += 1

    report_copied = False
    rep_src = RESULTS_DIR / "POLYGLOT_MODERNIZATION_REPORT.md"
    if rep_src.is_file():
        shutil.copy2(rep_src, target_dir / rep_src.name)
        report_copied = True

    csv_count = 0
    if TABLES_DIR.is_dir():
        for cp in sorted(TABLES_DIR.glob("*.csv")):
            shutil.copy2(cp, target_tables / cp.name)
            csv_count += 1

    manifest = {
        "snapshot_id": folder_name,
        "tag": safe_tag or "unlabeled",
        "created_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "archived_jsons": json_count,
        "archived_csvs": csv_count,
        "archived_report": report_copied,
    }
    with (target_dir / "snapshot_manifest.json").open("w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)
        f.write("\n")

    print(f"Snapshot created successfully: {target_dir.relative_to(REPLICATION_ROOT).as_posix()}")
    print(f"Archived {json_count} JSON files, {csv_count} CSV data tables, report={report_copied}.")


def restore_snapshot(snapshot_id: str) -> None:
    clean_id = snapshot_id.strip()
    if not clean_id or "/" in clean_id or "\\" in clean_id or ".." in clean_id:
        print(f"ERROR: Invalid snapshot ID: {snapshot_id!r}", file=sys.stderr)
        sys.exit(1)

    source_dir = (ARCHIVE_ROOT / clean_id).resolve()
    if not source_dir.is_relative_to(ARCHIVE_ROOT.resolve()) or not source_dir.is_dir():
        print(f"ERROR: Snapshot '{clean_id}' does not exist under {ARCHIVE_ROOT.relative_to(REPO_ROOT).as_posix()}", file=sys.stderr)
        sys.exit(1)

    print(f"Restoring snapshot '{clean_id}' into canonical results directory...")
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    for jp in sorted(source_dir.glob("*.json")):
        if jp.name == "snapshot_manifest.json":
            continue
        shutil.copy2(jp, RESULTS_DIR / jp.name)

    rep_snap = source_dir / "POLYGLOT_MODERNIZATION_REPORT.md"
    if rep_snap.is_file():
        shutil.copy2(rep_snap, RESULTS_DIR / rep_snap.name)

    src_tables = source_dir / "data_tables"
    if src_tables.is_dir():
        TABLES_DIR.mkdir(parents=True, exist_ok=True)
        for cp in sorted(src_tables.glob("*.csv")):
            shutil.copy2(cp, TABLES_DIR / cp.name)

    print("Snapshot restored successfully. Canonical results have been updated.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Snapshot and archive canonical replication results.")
    parser.add_argument("--tag", "-t", type=str, help="Optional label for this snapshot (e.g., ssrn_v1)")
    parser.add_argument("--list", "-l", action="store_true", help="List all existing snapshots")
    parser.add_argument("--restore", "-r", type=str, help="Snapshot ID to restore into canonical results")
    args = parser.parse_args()

    if args.list:
        list_snapshots()
    elif args.restore:
        restore_snapshot(args.restore)
    else:
        create_snapshot(args.tag)


if __name__ == "__main__":
    main()
