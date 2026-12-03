#!/usr/bin/env python3
"""
Step 0A: Zero-API Mode B Corpus Downloader, Verifier & Bare-Git Hydration (181-Repo Track 2)
===========================================================================================
Reads `replication/datasets_manifest.toml` and `tier2_polyglot_repo_roster.csv`
to validate local public corpora (exact byte sizes and 64-char SHA-256 digests),
optionally download missing DS-01..DS-06 corpus files from persistent Zenodo and
HuggingFace sources (`--download-corpora`), and anonymously hydrate bare-git
clones (`git clone --bare --filter=blob:none`, zero GitHub API keys).

Usage:
  python3 replication/scripts/00_fetch_datasets.py --verify-only
  python3 replication/scripts/00_fetch_datasets.py --download-corpora
  python3 replication/scripts/00_fetch_datasets.py --only-clones --max-repos 181
  python3 replication/scripts/00_fetch_datasets.py --all
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import tomllib
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
REPLICATION_DIR = SCRIPT_DIR.parent
REPO_ROOT = REPLICATION_DIR.parent
MANIFEST_PATH = REPLICATION_DIR / "datasets_manifest.toml"
ROSTER_CSV = REPLICATION_DIR / "results" / "data_tables" / "tier2_polyglot_repo_roster.csv"

_USER_AGENT = "polyglot-modernization-replication/1.0"
_HF_SLUG_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_ZENODO_DOI_PREFIX = "10.5281/zenodo."


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(1048576):
            h.update(chunk)
    return h.hexdigest()


def _resolve_target_dir(raw_target_dir: str, scratch_dir: Path) -> Path:
    rel = raw_target_dir.strip().lstrip("/")
    if rel == "scratch":
        return scratch_dir
    if rel.startswith("scratch/"):
        return scratch_dir / rel[len("scratch/") :]
    return REPO_ROOT / rel


def _verify_pinned_file(fp: Path, meta: Any, check_hashes: bool = True) -> tuple[bool, str]:
    """Verify a single pinned file's byte size and SHA-256 digest."""
    if not fp.is_file():
        return False, "missing"
    if isinstance(meta, dict):
        exp_bytes = meta.get("size_bytes")
        exp_sha = meta.get("sha256")
        actual_bytes = fp.stat().st_size
        if exp_bytes is not None and actual_bytes != int(exp_bytes):
            return False, f"size_mismatch:{actual_bytes}!={exp_bytes}"
        if check_hashes and exp_sha:
            actual_sha = _sha256_file(fp)
            if actual_sha != str(exp_sha):
                return False, f"sha256_mismatch:actual={actual_sha}!=manifest={exp_sha}"
    return True, "ok"


def _http_get_json(url: str, timeout: int = 60) -> Any:
    req = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _stream_download(url: str, dest_path: Path, expected_bytes: int | None = None, timeout: int = 120) -> None:
    """Stream an HTTP(S) resource atomically via a `.part` sibling file."""
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    part_path = dest_path.with_name(dest_path.name + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp, part_path.open("wb") as out_f:
            total_hdr = resp.headers.get("Content-Length")
            total_bytes = int(total_hdr) if (total_hdr and total_hdr.isdigit()) else expected_bytes
            downloaded = 0
            next_report = 10 * 1024 * 1024
            while chunk := resp.read(1048576):
                out_f.write(chunk)
                downloaded += len(chunk)
                if downloaded >= next_report:
                    if total_bytes and total_bytes > 0:
                        pct = min(100.0, 100.0 * downloaded / total_bytes)
                        print(f"      ... {downloaded / 1048576:.1f} / {total_bytes / 1048576:.1f} MiB ({pct:.0f}%)")
                    else:
                        print(f"      ... {downloaded / 1048576:.1f} MiB")
                    next_report += 10 * 1024 * 1024
        part_path.replace(dest_path)
    except (urllib.error.URLError, urllib.error.HTTPError, OSError, TimeoutError):
        part_path.unlink(missing_ok=True)
        raise


def _is_safe_archive_member(member_name: str, dest_root: Path) -> bool:
    """Reject empty, absolute, or `..` traversal archive paths."""
    raw = member_name.replace("\\", "/").strip()
    if not raw or raw.startswith("/"):
        return False
    parts = [p for p in raw.split("/") if p not in {"", "."}]
    if not parts or any(p == ".." for p in parts):
        return False
    resolved = (dest_root / Path(*parts)).resolve()
    return resolved.is_relative_to(dest_root.resolve())


def _match_needed_relpath(member_name: str, needed_rels: list[str]) -> str | None:
    norm = member_name.replace("\\", "/").lstrip("./")
    for rel in needed_rels:
        rel_norm = rel.replace("\\", "/").lstrip("./")
        if norm == rel_norm or norm.endswith(f"/{rel_norm}"):
            return rel
    base_matches = [rel for rel in needed_rels if Path(norm).name == Path(rel).name]
    if len(base_matches) == 1:
        return base_matches[0]
    return None


def _extract_needed_from_archive(archive_path: Path, tdir: Path, needed_rels: list[str]) -> int:
    """Safely extract only needed pinned files from a `.tar.gz`/`.tgz`/`.zip` archive."""
    extracted = 0
    remaining = set(needed_rels)
    low = archive_path.name.lower()
    if low.endswith((".tar.gz", ".tgz", ".tar")):
        mode = "r:gz" if low.endswith((".tar.gz", ".tgz")) else "r:"
        with tarfile.open(archive_path, mode) as tf:
            for member in tf.getmembers():
                if not member.isfile() or member.issym() or member.islnk():
                    continue
                if not _is_safe_archive_member(member.name, tdir):
                    continue
                matched_rel = _match_needed_relpath(member.name, sorted(remaining))
                if matched_rel is None:
                    continue
                src_stream = tf.extractfile(member)
                if src_stream is None:
                    continue
                dest_fp = tdir / matched_rel
                dest_fp.parent.mkdir(parents=True, exist_ok=True)
                part_fp = dest_fp.with_name(dest_fp.name + ".part")
                try:
                    with src_stream, part_fp.open("wb") as out_f:
                        shutil.copyfileobj(src_stream, out_f, length=1048576)
                    part_fp.replace(dest_fp)
                    remaining.discard(matched_rel)
                    extracted += 1
                except OSError:
                    part_fp.unlink(missing_ok=True)
                    raise
    elif low.endswith(".zip"):
        with zipfile.ZipFile(archive_path, "r") as zf:
            for info in zf.infolist():
                if info.is_dir():
                    continue
                if stat.S_ISLNK(info.external_attr >> 16):
                    continue
                if not _is_safe_archive_member(info.filename, tdir):
                    continue
                matched_rel = _match_needed_relpath(info.filename, sorted(remaining))
                if matched_rel is None:
                    continue
                dest_fp = tdir / matched_rel
                dest_fp.parent.mkdir(parents=True, exist_ok=True)
                part_fp = dest_fp.with_name(dest_fp.name + ".part")
                try:
                    with zf.open(info, "r") as src_stream, part_fp.open("wb") as out_f:
                        shutil.copyfileobj(src_stream, out_f, length=1048576)
                    part_fp.replace(dest_fp)
                    remaining.discard(matched_rel)
                    extracted += 1
                except OSError:
                    part_fp.unlink(missing_ok=True)
                    raise
    return extracted


def _resolve_zenodo_api_url(ds: dict[str, Any]) -> str | None:
    explicit = str(ds.get("zenodo_record_api", "")).strip()
    if explicit:
        return explicit
    doi = str(ds.get("doi", "")).strip()
    if _ZENODO_DOI_PREFIX in doi:
        rec_id = doi.split(_ZENODO_DOI_PREFIX, 1)[1].strip().split("/")[0]
        if rec_id.isdigit():
            return f"https://zenodo.org/api/records/{rec_id}"
    return None


def _try_zenodo_download(ds: dict[str, Any], tdir: Path, missing_items: dict[str, dict[str, Any]]) -> None:
    """Attempt downloading missing pinned files from Zenodo record API or archive URL."""
    api_url = _resolve_zenodo_api_url(ds)
    archive_url = str(ds.get("zenodo_archive_url", "")).strip() or None
    file_entries: list[dict[str, Any]] = []

    if api_url:
        try:
            rec = _http_get_json(api_url, timeout=60)
            if isinstance(rec, dict) and isinstance(rec.get("files"), list):
                file_entries = [f for f in rec["files"] if isinstance(f, dict)]
        except (urllib.error.URLError, urllib.error.HTTPError, json.JSONDecodeError, OSError, TimeoutError) as exc:
            print(f"    [WARN] Zenodo record API query failed for {ds['id']} ({api_url}): {exc}")

    by_key = {str(f.get("key", "")).strip(): f for f in file_entries if f.get("key")}
    remaining_rels = list(missing_items.keys())

    # 1. Direct file matches in Zenodo record
    for rel_name in list(remaining_rels):
        meta = missing_items[rel_name]
        entry = by_key.get(rel_name) or by_key.get(Path(rel_name).name)
        if not entry:
            continue
        dl_url = str(
            (entry.get("links") or {}).get("content")
            or (entry.get("links") or {}).get("download")
            or (entry.get("links") or {}).get("self")
            or ""
        ).strip()
        if not dl_url:
            continue
        exp_bytes = int(meta["size_bytes"]) if isinstance(meta, dict) and "size_bytes" in meta else None
        if exp_bytes is not None and isinstance(entry.get("size"), int) and int(entry["size"]) != exp_bytes:
            print(f"    [SKIP MISMATCHED REMOTE] {ds['id']}/{rel_name}: remote_size={entry['size']} != {exp_bytes}")
            continue
        print(f"    [FETCH ZENODO] {ds['id']} -> {rel_name}")
        try:
            _stream_download(dl_url, tdir / rel_name, expected_bytes=exp_bytes)
            remaining_rels.remove(rel_name)
        except (urllib.error.URLError, urllib.error.HTTPError, OSError, TimeoutError) as exc:
            print(f"    [WARN] Direct Zenodo download failed for {rel_name}: {exc}")

    if not remaining_rels:
        return

    # 2. Archive fallback (.tar.gz / .tgz / .zip)
    archive_candidates: list[tuple[str, int | None]] = []
    if archive_url:
        archive_candidates.append((archive_url, None))
    for f in file_entries:
        key = str(f.get("key", "")).strip()
        if key.lower().endswith((".tar.gz", ".tgz", ".zip")):
            dl_url = str(
                (f.get("links") or {}).get("content")
                or (f.get("links") or {}).get("download")
                or (f.get("links") or {}).get("self")
                or ""
            ).strip()
            if dl_url and all(dl_url != existing_u for existing_u, _ in archive_candidates):
                sz = f.get("size")
                archive_candidates.append((dl_url, int(sz) if isinstance(sz, int) else None))

    for arch_url, arch_bytes in archive_candidates:
        if not remaining_rels:
            break
        arch_name = Path(urllib.parse.urlparse(arch_url).path).name or "dataset_archive.tar.gz"
        tmp_archive = tdir / f".tmp_{arch_name}"
        print(f"    [FETCH ZENODO ARCHIVE] {ds['id']} <- {arch_url}")
        try:
            _stream_download(arch_url, tmp_archive, expected_bytes=arch_bytes, timeout=300)
            extracted = _extract_needed_from_archive(tmp_archive, tdir, remaining_rels)
            print(f"    [EXTRACT] Extracted {extracted} file(s) from {arch_name}")
            remaining_rels = [r for r in remaining_rels if not (tdir / r).is_file()]
        except (urllib.error.URLError, urllib.error.HTTPError, OSError, TimeoutError, tarfile.TarError, zipfile.BadZipFile) as exc:
            print(f"    [WARN] Zenodo archive fetch/extract failed ({arch_url}): {exc}")
        finally:
            tmp_archive.unlink(missing_ok=True)


def _list_hf_repo_files(hf_repo_id: str) -> list[str]:
    """Query HuggingFace Hub dataset tree API recursively for available file paths."""
    api_url = f"https://huggingface.co/api/datasets/{hf_repo_id}/tree/main?recursive=1"
    payload = _http_get_json(api_url, timeout=60)
    if not isinstance(payload, list):
        return []
    return [
        str(item["path"]).strip()
        for item in payload
        if isinstance(item, dict) and item.get("type") == "file" and item.get("path")
    ]


def _try_hf_download(ds: dict[str, Any], tdir: Path, missing_items: dict[str, dict[str, Any]]) -> bool:
    """Attempt downloading missing pinned files from HuggingFace Hub dataset repo."""
    hf_repo_id = str(ds.get("hf_repo_id", "")).strip()
    if not _HF_SLUG_RE.match(hf_repo_id):
        return False

    repo_files: list[str] = []
    try:
        repo_files = _list_hf_repo_files(hf_repo_id)
    except (urllib.error.URLError, urllib.error.HTTPError, json.JSONDecodeError, OSError, TimeoutError) as exc:
        print(f"    [WARN] HuggingFace tree API query failed for {hf_repo_id}: {exc}")

    for rel_name, meta in missing_items.items():
        if (tdir / rel_name).is_file():
            continue
        rel_norm = rel_name.replace("\\", "/").lstrip("./")
        candidate_repo_path: str | None = None
        if rel_norm in repo_files:
            candidate_repo_path = rel_norm
        else:
            suffix_hits = [p for p in repo_files if p.endswith(f"/{rel_norm}")]
            if len(suffix_hits) == 1:
                candidate_repo_path = suffix_hits[0]
            else:
                base_hits = [p for p in repo_files if Path(p).name == Path(rel_norm).name]
                if len(base_hits) == 1:
                    candidate_repo_path = base_hits[0]
                elif not repo_files:
                    candidate_repo_path = rel_norm
        if not candidate_repo_path:
            continue

        quoted = "/".join(urllib.parse.quote(seg) for seg in candidate_repo_path.split("/"))
        dl_url = f"https://huggingface.co/datasets/{hf_repo_id}/resolve/main/{quoted}"
        exp_bytes = int(meta["size_bytes"]) if isinstance(meta, dict) and "size_bytes" in meta else None
        print(f"    [FETCH HF] {ds['id']} ({hf_repo_id}) -> {rel_name}")
        try:
            _stream_download(dl_url, tdir / rel_name, expected_bytes=exp_bytes, timeout=300)
        except (urllib.error.URLError, urllib.error.HTTPError, OSError, TimeoutError) as exc:
            print(f"    [WARN] HuggingFace download failed for {rel_name}: {exc}")
    return True


def download_corpora(manifest: dict, scratch_dir: Path) -> tuple[int, int, int, int]:
    """Download missing DS-01..DS-06 corpora from upstream sources and verify SHA-256 digests."""
    datasets = manifest.get("datasets", [])
    skipped_verified = 0
    downloaded_verified = 0
    manual_or_missing = 0
    digest_mismatches = 0

    print(f"\nMode B Corpus Downloader | Scratch: {scratch_dir}")
    for ds in datasets:
        if str(ds.get("fetch_method", "")) == "git_bare_clone":
            continue
        tdir = _resolve_target_dir(str(ds["target_dir"]), scratch_dir)
        req = ds.get("required_files", {})
        missing_items: dict[str, dict[str, Any]] = {}

        for rel_name, meta in req.items():
            fp = tdir / rel_name
            if fp.is_file():
                ok, reason = _verify_pinned_file(fp, meta, check_hashes=True)
                if ok:
                    skipped_verified += 1
                else:
                    digest_mismatches += 1
                    print(f"    [EXISTING CORRUPT FILE] {ds['id']}/{rel_name}: {reason}")
            else:
                missing_items[rel_name] = meta if isinstance(meta, dict) else {}

        if not missing_items:
            print(f"  - [SKIP] {ds['id']}: all {len(req)}/{len(req)} files already verified (0 downloads)")
            continue

        tdir.mkdir(parents=True, exist_ok=True)
        fetch_method = str(ds.get("fetch_method", "")).strip()
        hf_attempted = False

        if fetch_method in {"zenodo", "zenodo_or_hf"}:
            _try_zenodo_download(ds, tdir, missing_items)

        still_missing = {r: m for r, m in missing_items.items() if not (tdir / r).is_file()}
        if still_missing and fetch_method in {"huggingface", "zenodo_or_hf"}:
            hf_attempted = _try_hf_download(ds, tdir, still_missing)

        for rel_name, meta in missing_items.items():
            fp = tdir / rel_name
            if not fp.is_file():
                manual_or_missing += 1
                hint = (
                    f"no automated direct public URL configured (fetch_method={fetch_method})"
                    if (fetch_method == "huggingface" and not hf_attempted) or (
                        fetch_method == "zenodo" and not _resolve_zenodo_api_url(ds) and not ds.get("zenodo_archive_url")
                    )
                    else "upstream HTTP fetch did not materialize file"
                )
                print(
                    f"    [MANUAL FETCH REQUIRED] {ds['id']}/{rel_name}: {hint}; "
                    f"consult replication/DATASETS.md and place at {fp}"
                )
                continue
            ok, reason = _verify_pinned_file(fp, meta, check_hashes=True)
            if ok:
                downloaded_verified += 1
                print(f"    [VERIFIED] {ds['id']}/{rel_name}")
            else:
                digest_mismatches += 1
                print(f"    [POST-DOWNLOAD MISMATCH] {ds['id']}/{rel_name}: {reason}")

    print(
        f"Corpus download summary: skipped_verified={skipped_verified}, "
        f"downloaded_verified={downloaded_verified}, manual_or_missing={manual_or_missing}, "
        f"digest_mismatches={digest_mismatches}"
    )
    return skipped_verified, downloaded_verified, manual_or_missing, digest_mismatches


def verify_local(
    manifest: dict,
    scratch_dir: Path,
    check_hashes: bool = True,
) -> tuple[int, int, int]:
    """Verify local corpus presence and exact SHA-256/byte parity declared in Mode B manifest."""
    datasets = manifest.get("datasets", [])
    print(
        f"Manifest Version: {manifest.get('version')} | "
        f"Mode: {manifest.get('mode', 'mode_b')} | "
        f"Datasets: {len(datasets)} | Scratch: {scratch_dir}"
    )
    missing_dirs = 0
    missing_files = 0
    digest_mismatches = 0

    for ds in datasets:
        tdir = _resolve_target_dir(str(ds["target_dir"]), scratch_dir)
        fetch_method = str(ds.get("fetch_method", ""))
        if not tdir.exists() or not any(tdir.iterdir()):
            missing_dirs += 1
            print(f"  - {ds['id']} ({ds['name']}): NOT_HYDRATED_LOCAL [{ds['target_dir']}]")
            continue

        if fetch_method == "git_bare_clone":
            clones = sum(
                1
                for cand in tdir.iterdir()
                if cand.is_dir() and cand.name.endswith(".git") and (cand / "HEAD").is_file()
            )
            print(f"  - {ds['id']}: PRESENT ({clones} bare-git clone(s) hydrated locally)")
            continue

        req = ds.get("required_files", {})
        verified_files = 0
        for rel_name, meta in req.items():
            fp = tdir / rel_name
            if not fp.is_file():
                missing_files += 1
                print(f"    [MISSING FILE] {ds['id']} -> {rel_name}")
                continue
            ok, reason = _verify_pinned_file(fp, meta, check_hashes=check_hashes)
            if not ok:
                digest_mismatches += 1
                if reason.startswith("size_mismatch:"):
                    print(f"    [SIZE MISMATCH] {ds['id']}/{rel_name}: {reason.split(':', 1)[1]}")
                else:
                    print(f"    [SHA256 MISMATCH] {ds['id']}/{rel_name}: {reason.split(':', 1)[1]}")
                continue
            verified_files += 1
        print(f"  - {ds['id']}: PRESENT ({verified_files}/{len(req)} pinned files verified)")

    print(f"Roster CSV Exists: {ROSTER_CSV.exists()} ({ROSTER_CSV.name})")
    return missing_dirs, missing_files, digest_mismatches


def clone_one(repo_full_name: str, target_dir: Path) -> tuple[str, bool, str]:
    """Anonymously bare-clone a single GitHub repository without credentials or blobs."""
    slug = repo_full_name.strip().replace("/", "__")
    dest = target_dir / f"{slug}.git"
    if (dest / "HEAD").is_file():
        return repo_full_name, True, "cached"
    if dest.exists():
        shutil.rmtree(dest, ignore_errors=True)

    url = f"https://github.com/{repo_full_name.strip()}.git"
    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GCM_INTERACTIVE"] = "never"
    proc = subprocess.run(
        [
            "git",
            "-c",
            "credential.helper=",
            "clone",
            "--bare",
            "--filter=blob:none",
            "--quiet",
            url,
            str(dest),
        ],
        env=env,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    if proc.returncode == 0 and (dest / "HEAD").is_file():
        return repo_full_name, True, "cloned"
    if dest.exists() and not (dest / "HEAD").is_file():
        shutil.rmtree(dest, ignore_errors=True)
    return repo_full_name, False, proc.stderr.strip()[:200]


def main() -> None:
    parser = argparse.ArgumentParser(description="Zero-API Mode B corpus downloader, verifier & bare-git cloner (181 repos).")
    parser.add_argument("--verify-only", action="store_true", help="Inspect local paths & SHA-256 digests without downloading or cloning.")
    parser.add_argument("--download-corpora", action="store_true", help="Download missing DS-01..DS-06 corpus files from Zenodo/HuggingFace and verify SHA-256 digests.")
    parser.add_argument("--only-clones", action="store_true", help="Clone Tier-2 repositories listed in roster CSV.")
    parser.add_argument("--all", action="store_true", help="Download missing Mode B corpora, verify SHA-256 digests, and hydrate bare-git clones.")
    parser.add_argument("--max-repos", type=int, default=181, help="Maximum repositories to clone (default: 181).")
    parser.add_argument("--workers", type=int, default=6, help="Parallel anonymous git clone workers (default: 6).")
    parser.add_argument(
        "--scratch-dir",
        type=Path,
        default=REPO_ROOT / "scratch",
        help="Optional scratch directory override (default: <repo_root>/scratch).",
    )
    args = parser.parse_args()

    if not MANIFEST_PATH.is_file():
        print(f"[ERROR] Missing Mode B manifest: {MANIFEST_PATH}", file=sys.stderr)
        sys.exit(1)

    scratch_dir = args.scratch_dir.expanduser().resolve()
    with MANIFEST_PATH.open("rb") as f:
        manifest = tomllib.load(f)

    missing_dirs, missing_files, bad_digests = verify_local(manifest, scratch_dir=scratch_dir, check_hashes=True)
    if bad_digests > 0:
        print(f"[ERROR] {bad_digests} SHA-256/byte-size mismatch(es) detected in local corpora.", file=sys.stderr)
        sys.exit(1)

    do_corpora = (args.download_corpora or args.all) and not args.verify_only
    do_clones = (args.only_clones or args.all) and not args.verify_only

    if not do_corpora and not do_clones:
        if missing_dirs > 0 or missing_files > 0:
            print(
                f"[INFO] {missing_dirs} dataset dir(s) unhydrated ({missing_files} missing file(s)); "
                "offline verification uses checked-in SHA-256 ledgers."
            )
        return

    if do_corpora:
        _, _, manual_or_missing, dl_bad = download_corpora(manifest, scratch_dir=scratch_dir)
        if dl_bad > 0 or manual_or_missing > 0:
            print(
                f"[ERROR] Corpus download incomplete: mismatches={dl_bad}, manual_or_missing={manual_or_missing}.",
                file=sys.stderr,
            )
            sys.exit(1)

    if do_clones:
        if not ROSTER_CSV.is_file():
            print(f"[ERROR] Missing roster CSV: {ROSTER_CSV}", file=sys.stderr)
            sys.exit(1)

        clones_dir = scratch_dir / "git_clones_tier2"
        clones_dir.mkdir(parents=True, exist_ok=True)
        with ROSTER_CSV.open("r", encoding="utf-8", newline="") as f:
            repos = [
                r["repo_full_name"].strip()
                for r in csv.DictReader(f)
                if (r.get("repo_full_name") or "").strip()
            ][: max(0, args.max_repos)]

        ok = cached = cloned = err = 0
        with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
            futs = [pool.submit(clone_one, r, clones_dir) for r in repos]
            for fut in as_completed(futs):
                rname, success, msg = fut.result()
                if success:
                    ok += 1
                    if msg == "cached":
                        cached += 1
                    else:
                        cloned += 1
                else:
                    err += 1
                    print(f"[WARN] Failed {rname}: {msg}")

        rel_clones = (
            clones_dir.relative_to(REPO_ROOT).as_posix()
            if clones_dir.is_relative_to(REPO_ROOT)
            else str(clones_dir)
        )
        print(f"Bare clone hydration complete: ok={ok}/{len(repos)} (cached={cached}, newly_cloned={cloned}, err={err}, dir={rel_clones})")
        if err > 0:
            sys.exit(1)


if __name__ == "__main__":
    main()
