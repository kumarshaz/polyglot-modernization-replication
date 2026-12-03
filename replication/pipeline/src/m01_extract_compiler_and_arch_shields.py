"""M01: Extract deterministic compiler-shield, static-analyzer, architecture-fitness,
structural complexity, and point-in-time historical shield timeline signals from Tier-2
cloned bare repositories via zero-blob `git ls-tree`, `--first-parent` `git log`, and
batched `git cat-file --batch` (G-03).
"""

from __future__ import annotations

import bisect
import csv
import datetime
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

_POLYGLOT_ROOT = Path(__file__).resolve().parents[1]
if str(_POLYGLOT_ROOT) in sys.path:
    sys.path.remove(str(_POLYGLOT_ROOT))
sys.path.insert(0, str(_POLYGLOT_ROOT))

from config.guardrail_signatures import BUILD_SIGNATURES, EXT_TO_SOURCE_LANG  # noqa: E402
from config.paths import PolyglotPathConfig, get_polyglot_paths, resolve_tier2_bare_dir  # noqa: E402
from src.utils.attrition_utils import make_attrition_record  # noqa: E402
from src.utils.stats_helpers import compute_sha256, setup_verbose_logger, write_csv_strict  # noqa: E402

TIER_LABELS = {
    0: "Tier0_Unshielded",
    1: "Tier1_Basic_CI_Lint",
    2: "Tier2_Strict_Compiler_Or_Analyzer",
    3: "Tier3_Full_Shield_Plus_ArchFitness",
}

LEDGER_FIELDNAMES = [
    "repo_full_name",
    "manifest_language",
    "primary_build_language",
    "has_java_build",
    "has_dotnet_build",
    "has_rust_build",
    "has_go_build",
    "has_arch_fitness_function",
    "arch_fitness_tools",
    "has_strict_compiler_warnings",
    "has_nullable_enable",
    "has_static_analyzer",
    "static_analyzers_detected",
    "has_framework_di_orm",
    "has_clippy_deny",
    "has_rust_unsafe_forbid",
    "has_golangci_lint",
    "has_go_vet",
    "has_race_detector",
    "has_codeowners",
    "has_agent_boundary_contract",
    "workflow_files_count",
    "guardrail_tier",
    "guardrail_tier_label",
    "scanned_config_files_count",
    "matched_config_paths",
    "codeowners_owner_count",
    "repo_source_files_count",
    "repo_module_dirs_count",
]

TIMELINE_FIELDNAMES = [
    "repo_full_name",
    "effective_from_utc",
    "guardrail_tier",
    "has_arch_fitness_function",
    "has_strict_compiler_warnings",
    "has_nullable_enable",
    "has_static_analyzer",
    "source_commit_sha",
    "config_path",
]

_TIMELINE_SINCE_DATE = "2024-11-01T00:00:00Z"
_MAX_COMMITS_PER_SHIELD_FILE = 30
_MAX_TIMELINE_FILES_PER_REPO = 25
_MAX_HISTORICAL_BLOBS_PER_REPO = 60
_MAX_ARCH_FILES_IN_CANDIDATES = 10

_IGNORED_SEGMENTS = frozenset({"node_modules", "vendor", "testdata", "test-fixtures", ".git"})
_DOC_SAMPLE_SEGMENTS = frozenset(
    {
        "docs",
        "doc",
        "documentation",
        "samples",
        "sample",
        "examples",
        "example",
        "demos",
        "demo",
        "tutorials",
        "tutorial",
        "snippets",
        "testassets",
        "fixtures",
        "test_crates",
        "test-crates",
        "benchmark",
        "benchmarks",
    }
)

_JAVA_BUILD_FILES = frozenset({"pom.xml", "build.gradle", "build.gradle.kts"})
_RUST_BUILD_FILES = frozenset({"cargo.toml"})
_GO_BUILD_FILES = frozenset({"go.mod"})

_JAVA_CONFIG_NAMES = frozenset(
    {
        "pom.xml",
        "build.gradle",
        "build.gradle.kts",
        "settings.gradle",
        "settings.gradle.kts",
        "gradle.properties",
        "checkstyle.xml",
        "checkstyle-suppressions.xml",
        "spotbugs-exclude.xml",
        "pmd.xml",
        "ruleset.xml",
        "archunit.properties",
    }
)
_DOTNET_CONFIG_NAMES = frozenset(
    {
        "directory.build.props",
        "directory.packages.props",
        "global.json",
        "nuget.config",
        ".editorconfig",
    }
)
_RUST_CONFIG_NAMES = frozenset(
    {
        "cargo.toml",
        "rust-toolchain.toml",
        "clippy.toml",
        ".clippy.toml",
        "deny.toml",
    }
)
_GO_CONFIG_NAMES = frozenset({"go.mod", ".golangci.yml", ".golangci.yaml"})

_RELEVANT_EXACT_NAMES = _JAVA_CONFIG_NAMES | _DOTNET_CONFIG_NAMES | _RUST_CONFIG_NAMES | _GO_CONFIG_NAMES

_ROOT_SHIELD_FILE_NAMES = frozenset(
    {
        "pom.xml",
        "build.gradle",
        "build.gradle.kts",
        "directory.build.props",
        "directory.packages.props",
        "cargo.toml",
        "clippy.toml",
        ".clippy.toml",
        "deny.toml",
        "go.mod",
        ".golangci.yml",
        ".golangci.yaml",
        "checkstyle.xml",
        "pmd.xml",
    }
)

_AGENT_CONTRACT_FILENAMES = frozenset({"AGENTS.md", "CLAUDE.md", ".cursorrules", "ARCHITECTURE.md"})
_CODEOWNERS_PATHS = frozenset({"codeowners", ".github/codeowners", "docs/codeowners"})
_MAX_CONFIG_FILES_PER_REPO = 90
_MAX_WORKFLOWS_IN_CANDIDATES = 25
_MAX_RUST_CRATE_ROOTS = 10
_MAX_LINTER_XML_IN_CANDIDATES = 8
_MAX_MATCHED_PATHS = 15
_MAX_BLOB_BYTES = 2_000_000

_ARCH_FITNESS_ALLOWED_EXTS = (".java", ".kt", ".cs", ".fs", ".scala", ".groovy")
_ARCH_DISALLOWED_NAME_RE = re.compile(
    r"(?:(?:re)?search[_-]?test|dotnetarchitecture|processorarchitecture|checkarchitecture)",
    re.I,
)
_ARCH_LIB_NAME_RE = re.compile(r"(?:archunitnet|netarchtest|archunit)", re.I)
_ARCH_BOUNDARY_RE = re.compile(r"(?:^|[^a-z])arch[_-]?test(?:s)?(?:util)?(?:\.[^.]+)?$", re.I)
_ARCH_CAMEL_RE = re.compile(
    r"(?<![Ss]e)(?<![Rr]ese)Arch[_-]?Test(?:s)?(?:Util)?\.(?:java|kt|cs|fs|scala|groovy)$"
)
_ARCH_JVM_FULLWORD_RE = re.compile(r"(?:^|[^a-z])architecture[_-]?test(?:s)?\.(?:java|kt)$", re.I)

_CODEOWNERS_MENTION_RE = re.compile(r"(?:^|\s)@([A-Za-z0-9_-]+(?:/[A-Za-z0-9_.-]+)?)")
_SHORT_TZ_RE = re.compile(r"([+-]\d{2})$")


def _git_env() -> dict[str, str]:
    env = os.environ.copy()
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GIT_ASKPASS"] = "echo"
    env["GCM_INTERACTIVE"] = "never"
    return env


def _to_int(val: Any, default: int = 0) -> int:
    try:
        s = str(val if val is not None else "").strip()
        return int(float(s)) if s else default
    except ValueError:
        return default


def _parse_iso_utc(ts_str: str | datetime.datetime | None) -> datetime.datetime | None:
    """Parse an ISO-8601 timestamp string (or datetime) into timezone-aware UTC datetime."""
    if ts_str is None:
        return None
    if isinstance(ts_str, datetime.datetime):
        if ts_str.tzinfo is None:
            return ts_str.replace(tzinfo=datetime.timezone.utc)
        return ts_str.astimezone(datetime.timezone.utc)
    raw = str(ts_str).strip()
    if not raw or raw.lower() in {"none", "null", "nat"}:
        return None
    try:
        clean = raw.replace("Z", "+00:00")
        clean = _SHORT_TZ_RE.sub(r"\1:00", clean)
        dt = datetime.datetime.fromisoformat(clean)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=datetime.timezone.utc)
        return dt.astimezone(datetime.timezone.utc)
    except ValueError:
        return None


def _to_utc_iso(ts_str: str | datetime.datetime | None) -> str:
    dt = _parse_iso_utc(ts_str)
    if dt is None:
        return ""
    return dt.isoformat()


def _basename_lower(rel_path: str) -> str:
    idx = rel_path.rfind("/")
    return (rel_path[idx + 1 :] if idx != -1 else rel_path).lower()


def _is_ignored_path(rel_path: str) -> bool:
    idx = rel_path.rfind("/")
    if idx == -1:
        return False
    return any(part.lower() in _IGNORED_SEGMENTS for part in rel_path[:idx].split("/"))


def _is_doc_or_sample_noise(rel_path: str) -> bool:
    idx = rel_path.rfind("/")
    if idx == -1:
        return False
    return any(part.lower() in _DOC_SAMPLE_SEGMENTS for part in rel_path[:idx].split("/"))


def _is_workflow_file(rel_path: str) -> bool:
    low = rel_path.lower()
    return low.startswith(".github/workflows/") and (low.endswith(".yml") or low.endswith(".yaml"))


def _is_codeowners_file(rel_path: str) -> bool:
    path_low = rel_path.lower()
    return path_low in _CODEOWNERS_PATHS or _basename_lower(rel_path) == "codeowners"


def _is_arch_fitness_filename(rel_path: str) -> bool:
    """Return True strictly for genuine architecture fitness test filenames (never *SearchTest* or CPU arch tests)."""
    if _is_ignored_path(rel_path) or _is_doc_or_sample_noise(rel_path):
        return False
    idx = rel_path.rfind("/")
    name = rel_path[idx + 1 :] if idx != -1 else rel_path
    name_low = name.lower()
    if _ARCH_DISALLOWED_NAME_RE.search(name_low):
        return False

    ext_ok = name_low.endswith(_ARCH_FITNESS_ALLOWED_EXTS)
    if "archunit" in name_low and (ext_ok or name_low.endswith(".properties")):
        return True
    if not ext_ok:
        return False

    if _ARCH_LIB_NAME_RE.search(name_low):
        return True
    if _ARCH_BOUNDARY_RE.search(name_low):
        return True
    if _ARCH_CAMEL_RE.search(name):
        return True
    if _ARCH_JVM_FULLWORD_RE.search(name_low):
        return True
    return False


def _is_rust_crate_root(rel_path: str) -> bool:
    if _is_ignored_path(rel_path) or _is_doc_or_sample_noise(rel_path):
        return False
    if _basename_lower(rel_path) not in {"lib.rs", "main.rs"}:
        return False
    idx = rel_path.rfind("/")
    if idx == -1:
        return True
    return not any(
        seg.lower() in {"tests", "test", "benches", "bench", "xtask"}
        for seg in rel_path[:idx].split("/")
    )


def _is_relevant_config_file(rel_path: str) -> bool:
    """Generic config-path filter preserving backward-compatible helper contract while excluding unit-test/doc noise."""
    if _is_ignored_path(rel_path) or _is_doc_or_sample_noise(rel_path):
        return False
    name_low = Path(rel_path).name.lower()
    if name_low in _RELEVANT_EXACT_NAMES:
        return True
    if name_low.endswith((".csproj", ".sln", ".props", ".targets", ".ruleset", ".gradle", ".gradle.kts")):
        return True
    if _is_workflow_file(rel_path):
        return True
    if _is_arch_fitness_filename(rel_path):
        return True
    return False


def _classify_file_ecosystems(
    rel_path: str,
    has_java_build: int,
    has_dotnet_build: int,
    has_rust_build: int,
    has_go_build: int,
) -> set[str]:
    """Scope BUILD_SIGNATURES regex ecosystems strictly by file extension/type AND repo build presence."""
    ecosystems: set[str] = set()
    name_low = Path(rel_path).name.lower()
    is_ci = _is_workflow_file(rel_path)

    if has_java_build == 1 and (
        name_low.endswith((".xml", ".gradle", ".gradle.kts", ".properties", ".java", ".kt", ".scala", ".groovy"))
        or is_ci
    ):
        ecosystems.add("Java")

    if has_dotnet_build == 1 and (
        name_low.endswith((".csproj", ".sln", ".props", ".targets", ".ruleset", ".cs", ".fs"))
        or name_low in _DOTNET_CONFIG_NAMES
        or is_ci
    ):
        ecosystems.add("C#")

    if has_rust_build == 1 and (
        name_low in _RUST_CONFIG_NAMES
        or name_low.endswith(".rs")
        or is_ci
    ):
        ecosystems.add("Rust")

    if has_go_build == 1 and (
        name_low in _GO_CONFIG_NAMES
        or is_ci
    ):
        ecosystems.add("Go")

    return ecosystems


def _git_ls_tree_head(bare_dir: Path, git_env: dict[str, str]) -> list[str]:
    proc = subprocess.run(
        [
            "git",
            "-c",
            "credential.helper=",
            "-c",
            "gc.auto=0",
            "-C",
            str(bare_dir),
            "ls-tree",
            "-r",
            "HEAD",
            "--name-only",
        ],
        capture_output=True,
        timeout=90,
        check=False,
        env=git_env,
    )
    if proc.returncode != 0:
        return []
    text = proc.stdout.decode("utf-8", errors="replace")
    return [line.strip() for line in text.splitlines() if line.strip()]


def _run_cat_file_batch_chunk(
    bare_dir: Path,
    chunk_specs: list[str],
    git_env: dict[str, str],
    timeout_s: int,
) -> dict[str, str]:
    """Execute one `git cat-file --batch` chunk; returns parsed `{spec: text}`."""
    if not chunk_specs:
        return {}
    stdin_bytes = "".join(f"{spec}\n" for spec in chunk_specs).encode("utf-8")
    proc = subprocess.run(
        ["git", "-c", "credential.helper=", "-c", "gc.auto=0", "-C", str(bare_dir), "cat-file", "--batch"],
        input=stdin_bytes,
        capture_output=True,
        timeout=timeout_s,
        check=False,
        env=git_env,
    )
    if proc.returncode != 0 or not proc.stdout:
        return {}

    raw = proc.stdout
    total_len = len(raw)
    pos = 0
    idx = 0
    out: dict[str, str] = {}

    while pos < total_len and idx < len(chunk_specs):
        nl = raw.find(b"\n", pos)
        if nl == -1:
            break
        header = raw[pos:nl].decode("utf-8", errors="replace")
        pos = nl + 1
        spec = chunk_specs[idx]
        idx += 1

        if header.endswith(" missing") or header.endswith(" ambiguous"):
            continue
        parts = header.rsplit(" ", 2)
        if len(parts) != 3:
            break
        _oid, obj_type, size_str = parts
        try:
            size = int(size_str)
        except ValueError:
            break
        if pos + size > total_len:
            break
        payload = raw[pos : pos + size]
        pos += size
        if pos < total_len and raw[pos : pos + 1] == b"\n":
            pos += 1
        if obj_type == "blob":
            out[spec] = payload[:_MAX_BLOB_BYTES].decode("utf-8", errors="replace")
    return out


def _git_cat_file_batch_specs(
    bare_dir: Path,
    object_specs: list[str],
    git_env: dict[str, str],
    timeout_s: int = 60,
) -> dict[str, str]:
    """Batch-fetch `<ref_or_sha>:<path>` blobs in timeout-resilient chunks."""
    if not object_specs:
        return {}
    out: dict[str, str] = {}
    chunk_size = 30
    for start in range(0, len(object_specs), chunk_size):
        chunk = object_specs[start : start + chunk_size]
        try:
            out.update(_run_cat_file_batch_chunk(bare_dir, chunk, git_env, timeout_s=timeout_s))
        except (subprocess.TimeoutExpired, OSError):
            # Sub-chunk fallback so one slow remote promisor blob never drops/crashes the repo
            for sub_start in range(0, len(chunk), 5):
                sub = chunk[sub_start : sub_start + 5]
                try:
                    out.update(_run_cat_file_batch_chunk(bare_dir, sub, git_env, timeout_s=25))
                except (subprocess.TimeoutExpired, OSError):
                    continue
    return out


def _git_cat_file_batch(
    bare_dir: Path,
    rel_paths: list[str],
    git_env: dict[str, str],
) -> dict[str, str]:
    """Fetch HEAD blobs for `rel_paths` keyed by relative path."""
    if not rel_paths:
        return {}
    specs = [f"HEAD:{p}" for p in rel_paths]
    raw = _git_cat_file_batch_specs(bare_dir, specs, git_env)
    return {p: raw[f"HEAD:{p}"] for p in rel_paths if f"HEAD:{p}" in raw}


def _normalize_manifest_language(raw_lang: str) -> str:
    val = (raw_lang or "").strip()
    low = val.lower()
    mapping = {
        "java": "Java",
        "c#": "C#",
        "csharp": "C#",
        "cs": "C#",
        "go": "Go",
        "golang": "Go",
        "rust": "Rust",
        "typescript": "TypeScript",
        "ts": "TypeScript",
        "javascript": "JavaScript",
        "js": "JavaScript",
        "python": "Python",
        "py": "Python",
        "c++": "C++",
        "cpp": "C++",
        "c": "C",
        "ruby": "Ruby",
        "php": "PHP",
        "kotlin": "Kotlin",
    }
    return mapping.get(low, val if val else "Other")


def _infer_primary_build_language(
    manifest_language: str,
    has_java_build: int,
    has_dotnet_build: int,
    has_rust_build: int,
    has_go_build: int,
    tree_files: list[str],
) -> str:
    detected = [
        lang
        for lang, present in (
            ("Java", has_java_build),
            ("C#", has_dotnet_build),
            ("Go", has_go_build),
            ("Rust", has_rust_build),
        )
        if present
    ]
    norm_manifest = _normalize_manifest_language(manifest_language)

    if len(detected) == 1:
        return detected[0]
    if len(detected) > 1:
        if norm_manifest in detected:
            return norm_manifest
        return "Multi_Lang"

    non_ignored_names = {Path(p).name.lower() for p in tree_files if not _is_ignored_path(p)}
    if "tsconfig.json" in non_ignored_names:
        return "TypeScript"
    if "pyproject.toml" in non_ignored_names or "setup.py" in non_ignored_names:
        return "Python"

    if norm_manifest and norm_manifest != "Other":
        return norm_manifest

    ext_counts: dict[str, int] = {}
    for p in tree_files:
        if _is_ignored_path(p):
            continue
        ext_lang = EXT_TO_SOURCE_LANG.get(Path(p).suffix.lower())
        if ext_lang:
            ext_counts[ext_lang] = ext_counts.get(ext_lang, 0) + 1
    if ext_counts:
        return max(ext_counts.items(), key=lambda kv: (kv[1], kv[0]))[0]
    return "Other"


def _parse_codeowners_owners(texts: list[str]) -> int:
    """Count unique `@owner` or `@org/team` mentions in non-comment lines of CODEOWNERS blobs."""
    owners: set[str] = set()
    for text in texts:
        if not text:
            continue
        for line in text.splitlines():
            active = line.split("#", 1)[0].strip()
            if not active:
                continue
            for m in _CODEOWNERS_MENTION_RE.finditer(active):
                owners.add(m.group(1).lower())
    return len(owners)


def _compute_structural_complexity(tree_files: list[str]) -> tuple[int, int]:
    """Compute `(repo_source_files_count, repo_module_dirs_count)` from `ls-tree` with zero blob fetch."""
    src_count = 0
    mod_dirs: set[str] = set()
    for rel_path in tree_files:
        if _is_ignored_path(rel_path):
            continue
        base_idx = rel_path.rfind("/")
        name = rel_path[base_idx + 1 :] if base_idx != -1 else rel_path
        dot_idx = name.rfind(".")
        if dot_idx == -1:
            continue
        suffix = name[dot_idx:].lower()
        if suffix not in EXT_TO_SOURCE_LANG:
            continue
        src_count += 1
        if base_idx == -1:
            mod_dirs.add(".")
        else:
            dir_part = rel_path[:base_idx]
            second_slash = dir_part.find("/", dir_part.find("/") + 1) if "/" in dir_part else -1
            mod_dirs.add(dir_part[:second_slash] if second_slash != -1 else dir_part)
    return src_count, len(mod_dirs)


def _compute_guardrail_tier(
    *,
    has_arch_fitness_function: int,
    has_strict_compiler_warnings: int,
    has_static_analyzer: int,
    has_nullable_enable: int,
    has_rust_unsafe_forbid: int,
    has_race_detector: int,
    workflow_files_count: int,
    has_go_vet: int,
    has_codeowners: int,
) -> int:
    """Deterministic tier assignment decoupled from CODEOWNERS at Tier 3."""
    if has_arch_fitness_function or (
        has_strict_compiler_warnings
        and has_static_analyzer
        and (has_nullable_enable or has_rust_unsafe_forbid or has_race_detector)
    ):
        return 3
    if has_strict_compiler_warnings or (
        has_static_analyzer and (has_nullable_enable or workflow_files_count > 0)
    ):
        return 2
    if workflow_files_count > 0 or has_static_analyzer or has_go_vet or has_codeowners:
        return 1
    return 0


def _empty_file_signals() -> dict[str, Any]:
    return {
        "arch_tools": set(),
        "static_analyzers": set(),
        "has_golangci_lint": 0,
        "has_clippy_deny": 0,
        "has_rust_unsafe_forbid": 0,
        "has_go_vet": 0,
        "has_race_detector": 0,
        "has_strict_compiler_warnings": 0,
        "has_nullable_enable": 0,
        "has_framework_di_orm": 0,
        "shield_hit": False,
        "any_hit": False,
    }


def _evaluate_single_file_shields(
    rel_path: str,
    text: str,
    blob_exists: bool,
    has_java_build: int,
    has_dotnet_build: int,
    has_rust_build: int,
    has_go_build: int,
) -> dict[str, Any]:
    """Evaluate filename and ecosystem-scoped BUILD_SIGNATURES on a single file blob."""
    sig = _empty_file_signals()
    if not blob_exists:
        return sig

    name_low = Path(rel_path).name.lower()
    arch_tools: set[str] = sig["arch_tools"]
    static_analyzers: set[str] = sig["static_analyzers"]

    # Filename-level signals (only when file actually exists in this tree)
    filename_arch = False
    if _is_arch_fitness_filename(rel_path):
        filename_arch = True
        if "archunitnet" in name_low or "netarchtest" in name_low:
            arch_tools.add("netarchtest")
        elif "archunit" in name_low:
            arch_tools.add("archunit")

    if has_go_build == 1 and name_low in {".golangci.yml", ".golangci.yaml"}:
        sig["has_golangci_lint"] = 1
        static_analyzers.add("golangci_lint")
        sig["shield_hit"] = True
        sig["any_hit"] = True
    if has_rust_build == 1 and name_low == "deny.toml":
        static_analyzers.add("cargo_deny")
        sig["shield_hit"] = True
        sig["any_hit"] = True
    if has_rust_build == 1 and name_low in {"clippy.toml", ".clippy.toml"}:
        static_analyzers.add("clippy")
        sig["shield_hit"] = True
        sig["any_hit"] = True
    if has_java_build == 1 and name_low in {"checkstyle.xml", "checkstyle-suppressions.xml"}:
        static_analyzers.add("checkstyle")
        sig["shield_hit"] = True
        sig["any_hit"] = True
    if has_java_build == 1 and name_low == "pmd.xml":
        static_analyzers.add("pmd")
        sig["shield_hit"] = True
        sig["any_hit"] = True
    if has_java_build == 1 and name_low == "spotbugs-exclude.xml":
        static_analyzers.add("spotbugs")
        sig["shield_hit"] = True
        sig["any_hit"] = True

    if text:
        ecosystems = _classify_file_ecosystems(
            rel_path,
            has_java_build=has_java_build,
            has_dotnet_build=has_dotnet_build,
            has_rust_build=has_rust_build,
            has_go_build=has_go_build,
        )

        if "Java" in ecosystems:
            java_sigs = BUILD_SIGNATURES["Java"]
            if java_sigs["archunit"].search(text):
                arch_tools.add("archunit")
                sig["shield_hit"] = True
                sig["any_hit"] = True
            for key in ("errorprone", "nullaway", "spotbugs", "checkstyle", "pmd"):
                if java_sigs[key].search(text):
                    static_analyzers.add(key)
                    sig["shield_hit"] = True
                    sig["any_hit"] = True
                    if key == "nullaway":
                        sig["has_nullable_enable"] = 1
            if java_sigs["strict_compiler_warnings"].search(text):
                sig["has_strict_compiler_warnings"] = 1
                sig["shield_hit"] = True
                sig["any_hit"] = True
            if java_sigs["framework_di_orm"].search(text):
                sig["has_framework_di_orm"] = 1
                sig["any_hit"] = True

        if "C#" in ecosystems:
            cs_sigs = BUILD_SIGNATURES["C#"]
            if cs_sigs["netarchtest"].search(text):
                arch_tools.add("netarchtest")
                sig["shield_hit"] = True
                sig["any_hit"] = True
            if cs_sigs["nullable_enable"].search(text):
                sig["has_nullable_enable"] = 1
                sig["shield_hit"] = True
                sig["any_hit"] = True
            if cs_sigs["treat_warnings_as_errors"].search(text):
                sig["has_strict_compiler_warnings"] = 1
                sig["shield_hit"] = True
                sig["any_hit"] = True
            if cs_sigs["roslyn_analyzers"].search(text):
                static_analyzers.add("roslyn_analyzers")
                sig["shield_hit"] = True
                sig["any_hit"] = True
            if cs_sigs["framework_di_orm"].search(text):
                sig["has_framework_di_orm"] = 1
                sig["any_hit"] = True

        if "Rust" in ecosystems:
            rust_sigs = BUILD_SIGNATURES["Rust"]
            if rust_sigs["cargo_clippy_deny"].search(text):
                sig["has_clippy_deny"] = 1
                sig["has_strict_compiler_warnings"] = 1
                static_analyzers.add("clippy")
                sig["shield_hit"] = True
                sig["any_hit"] = True
            if rust_sigs["rust_unsafe_forbid"].search(text):
                sig["has_rust_unsafe_forbid"] = 1
                sig["shield_hit"] = True
                sig["any_hit"] = True
            if rust_sigs["cargo_deny_audit"].search(text):
                static_analyzers.add("cargo_deny")
                sig["shield_hit"] = True
                sig["any_hit"] = True
            if rust_sigs["miri_sanitizers"].search(text):
                sig["any_hit"] = True

        if "Go" in ecosystems:
            go_sigs = BUILD_SIGNATURES["Go"]
            if go_sigs["golangci_lint"].search(text):
                sig["has_golangci_lint"] = 1
                static_analyzers.add("golangci_lint")
                sig["shield_hit"] = True
                sig["any_hit"] = True
            if go_sigs["go_vet"].search(text):
                sig["has_go_vet"] = 1
                sig["shield_hit"] = True
                sig["any_hit"] = True
            for m_go_tool in go_sigs["staticcheck_vuln"].finditer(text):
                static_analyzers.add(m_go_tool.group(1).lower())
                sig["shield_hit"] = True
                sig["any_hit"] = True
            if go_sigs["race_detector"].search(text):
                sig["has_race_detector"] = 1
                sig["shield_hit"] = True
                sig["any_hit"] = True

    if filename_arch:
        if not arch_tools:
            arch_tools.add("archtest")
        sig["shield_hit"] = True
        sig["any_hit"] = True

    return sig


def _aggregate_repo_shields(
    per_file_sigs: dict[str, dict[str, Any]],
    workflow_files_count: int,
    has_codeowners: int,
) -> dict[str, Any]:
    arch_tools: set[str] = set()
    static_analyzers: set[str] = set()
    has_golangci_lint = 0
    has_clippy_deny = 0
    has_rust_unsafe_forbid = 0
    has_go_vet = 0
    has_race_detector = 0
    has_strict_compiler_warnings = 0
    has_nullable_enable = 0
    has_framework_di_orm = 0

    for sig in per_file_sigs.values():
        arch_tools |= sig["arch_tools"]
        static_analyzers |= sig["static_analyzers"]
        has_golangci_lint |= sig["has_golangci_lint"]
        has_clippy_deny |= sig["has_clippy_deny"]
        has_rust_unsafe_forbid |= sig["has_rust_unsafe_forbid"]
        has_go_vet |= sig["has_go_vet"]
        has_race_detector |= sig["has_race_detector"]
        has_strict_compiler_warnings |= sig["has_strict_compiler_warnings"]
        has_nullable_enable |= sig["has_nullable_enable"]
        has_framework_di_orm |= sig["has_framework_di_orm"]

    if has_golangci_lint and has_go_vet:
        has_strict_compiler_warnings = 1

    has_arch_fitness_function = 1 if arch_tools else 0
    has_static_analyzer = 1 if static_analyzers else 0

    guardrail_tier = _compute_guardrail_tier(
        has_arch_fitness_function=has_arch_fitness_function,
        has_strict_compiler_warnings=has_strict_compiler_warnings,
        has_static_analyzer=has_static_analyzer,
        has_nullable_enable=has_nullable_enable,
        has_rust_unsafe_forbid=has_rust_unsafe_forbid,
        has_race_detector=has_race_detector,
        workflow_files_count=workflow_files_count,
        has_go_vet=has_go_vet,
        has_codeowners=has_codeowners,
    )

    return {
        "arch_tools": arch_tools,
        "static_analyzers": static_analyzers,
        "has_arch_fitness_function": has_arch_fitness_function,
        "has_strict_compiler_warnings": has_strict_compiler_warnings,
        "has_nullable_enable": has_nullable_enable,
        "has_static_analyzer": has_static_analyzer,
        "has_framework_di_orm": has_framework_di_orm,
        "has_clippy_deny": has_clippy_deny,
        "has_rust_unsafe_forbid": has_rust_unsafe_forbid,
        "has_golangci_lint": has_golangci_lint,
        "has_go_vet": has_go_vet,
        "has_race_detector": has_race_detector,
        "guardrail_tier": guardrail_tier,
    }


def _select_candidate_config_paths(
    tree_files: list[str],
    has_java_build: int,
    has_dotnet_build: int,
    has_rust_build: int,
    has_go_build: int,
) -> list[str]:
    """Select up to `_MAX_CONFIG_FILES_PER_REPO` prioritized ecosystem-relevant config/workflow/arch paths."""
    any_target_build = bool(has_java_build or has_dotnet_build or has_rust_build or has_go_build)
    prioritized: list[tuple[int, int, int, str]] = []
    arch_cands: list[tuple[int, int, str]] = []
    linter_xml_cands: list[tuple[int, int, str]] = []
    workflow_cands: list[tuple[int, int, int, str]] = []
    rust_roots: list[tuple[int, int, str]] = []

    _linter_xml_names = frozenset(
        {"checkstyle.xml", "checkstyle-suppressions.xml", "pmd.xml", "ruleset.xml", "spotbugs-exclude.xml"}
    )
    _ci_priority_tokens = ("ci", "build", "lint", "test", "check", "pr", "verify")

    for rel_path in tree_files:
        if _is_ignored_path(rel_path) or _is_doc_or_sample_noise(rel_path):
            continue
        name_low = _basename_lower(rel_path)
        depth = rel_path.count("/")

        if _is_arch_fitness_filename(rel_path):
            arch_cands.append((depth, len(rel_path), rel_path))
            continue

        if has_java_build == 1 and name_low in _linter_xml_names:
            linter_xml_cands.append((depth, len(rel_path), rel_path))
            continue

        if has_java_build == 1 and (
            name_low in _JAVA_CONFIG_NAMES or name_low.endswith((".gradle", ".gradle.kts"))
        ):
            path_low = rel_path.lower()
            is_parent = "parent" in path_low
            bucket = 0 if depth <= 1 else (1 if is_parent else 2)
            prioritized.append((bucket, depth, len(rel_path), rel_path))
            continue

        if has_dotnet_build == 1 and (
            name_low in _DOTNET_CONFIG_NAMES
            or name_low.endswith((".csproj", ".sln", ".props", ".targets", ".ruleset"))
        ):
            bucket = 0 if depth <= 1 else 2
            prioritized.append((bucket, depth, len(rel_path), rel_path))
            continue

        if has_rust_build == 1 and name_low in _RUST_CONFIG_NAMES:
            bucket = 0 if depth <= 1 else 2
            prioritized.append((bucket, depth, len(rel_path), rel_path))
            continue

        if has_go_build == 1 and name_low in _GO_CONFIG_NAMES:
            bucket = 0 if depth <= 1 else 2
            prioritized.append((bucket, depth, len(rel_path), rel_path))
            continue

        if any_target_build and _is_workflow_file(rel_path):
            ci_prio = 0 if any(tok in name_low for tok in _ci_priority_tokens) else 1
            workflow_cands.append((ci_prio, depth, len(rel_path), rel_path))
            continue

        if has_rust_build == 1 and _is_rust_crate_root(rel_path):
            rust_roots.append((depth, len(rel_path), rel_path))

    arch_cands.sort()
    for depth, plen, rel_path in arch_cands[:_MAX_ARCH_FILES_IN_CANDIDATES]:
        prioritized.append((0, depth, plen, rel_path))

    linter_xml_cands.sort()
    for depth, plen, rel_path in linter_xml_cands[:_MAX_LINTER_XML_IN_CANDIDATES]:
        prioritized.append((1, depth, plen, rel_path))

    workflow_cands.sort()
    for _ci_prio, depth, plen, rel_path in workflow_cands[:_MAX_WORKFLOWS_IN_CANDIDATES]:
        prioritized.append((1, depth, plen, rel_path))

    rust_roots.sort()
    for depth, plen, rel_path in rust_roots[:_MAX_RUST_CRATE_ROOTS]:
        prioritized.append((1, depth, plen, rel_path))

    prioritized.sort()
    return [item[3] for item in prioritized[:_MAX_CONFIG_FILES_PER_REPO]]


def _sample_indices_evenly(n: int, cap: int) -> list[int]:
    """Deterministically sample up to `cap` sorted indices preserving first (0) and last (n-1)."""
    if n <= cap:
        return list(range(n))
    if cap <= 1:
        return [n - 1] if n > 0 else []
    idxs = sorted({round(i * (n - 1) / (cap - 1)) for i in range(cap)})
    if 0 not in idxs:
        idxs.insert(0, 0)
    if (n - 1) not in idxs:
        idxs.append(n - 1)
    return idxs


def _git_log_single_commit(
    bare_dir: Path,
    args: list[str],
    git_env: dict[str, str],
) -> tuple[str, str] | None:
    proc = subprocess.run(
        ["git", "-c", "credential.helper=", "-c", "gc.auto=0", "-C", str(bare_dir), *args],
        capture_output=True,
        timeout=45,
        check=False,
        env=git_env,
    )
    if proc.returncode != 0:
        return None
    for line in proc.stdout.decode("utf-8", errors="replace").splitlines():
        line = line.strip()
        if "|" in line:
            sha, ts = line.split("|", 1)
            if len(sha) >= 7:
                return sha.strip(), ts.strip()
    return None


def _git_log_paths_since(
    bare_dir: Path,
    rel_paths: list[str],
    since_date: str,
    git_env: dict[str, str],
) -> list[tuple[str, str, list[str]]]:
    """Return chronological (oldest->newest) list of `(sha, ts_iso, touched_paths)` since `since_date`."""
    if not rel_paths:
        return []
    proc = subprocess.run(
        [
            "git",
            "-c",
            "credential.helper=",
            "-c",
            "gc.auto=0",
            "-C",
            str(bare_dir),
            "log",
            "--first-parent",
            f"--since={since_date}",
            "--format=%H|%cI",
            "--name-only",
            "--",
            *rel_paths,
        ],
        capture_output=True,
        timeout=60,
        check=False,
        env=git_env,
    )
    if proc.returncode != 0 or not proc.stdout:
        return []

    target_set = set(rel_paths)
    commits_desc: list[tuple[str, str, list[str]]] = []
    cur_sha: str | None = None
    cur_ts: str = ""
    cur_files: list[str] = []

    for raw_line in proc.stdout.decode("utf-8", errors="replace").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if "|" in line:
            parts = line.split("|", 1)
            if len(parts[0]) == 40 and all(c in "0123456789abcdefABCDEF" for c in parts[0]):
                if cur_sha is not None and cur_files:
                    commits_desc.append((cur_sha, cur_ts, cur_files))
                cur_sha = parts[0]
                cur_ts = parts[1].strip()
                cur_files = []
                continue
        if cur_sha is not None and line in target_set:
            cur_files.append(line)

    if cur_sha is not None and cur_files:
        commits_desc.append((cur_sha, cur_ts, cur_files))

    commits_desc.reverse()
    return commits_desc


def _timeline_state_key(agg: dict[str, Any]) -> tuple[int, int, int, int, int]:
    return (
        int(agg["guardrail_tier"]),
        int(agg["has_arch_fitness_function"]),
        int(agg["has_strict_compiler_warnings"]),
        int(agg["has_nullable_enable"]),
        int(agg["has_static_analyzer"]),
    )


def _select_timeline_shield_paths(
    selected_paths: list[str],
    per_file_head_sigs: dict[str, dict[str, Any]],
) -> list[str]:
    """Select prioritized shield-bearing + shallow root config paths for historical timeline replay."""
    shallow_hits: list[str] = []
    other_root_paths: list[str] = []
    arch_paths: list[str] = []
    deep_hits: list[str] = []

    for p in selected_paths:
        sig = per_file_head_sigs.get(p)
        name_low = _basename_lower(p)
        depth = p.count("/")
        if sig and sig["shield_hit"]:
            if _is_arch_fitness_filename(p):
                arch_paths.append(p)
            elif depth <= 1 or _is_workflow_file(p):
                shallow_hits.append(p)
            else:
                deep_hits.append(p)
        elif name_low in _ROOT_SHIELD_FILE_NAMES and depth <= 1:
            other_root_paths.append(p)

    shallow_hits.sort(key=lambda p: (p.count("/"), len(p), p))
    other_root_paths.sort(key=lambda p: (p.count("/"), len(p), p))
    arch_paths.sort(key=lambda p: (p.count("/"), len(p), p))
    deep_hits.sort(key=lambda p: (p.count("/"), len(p), p))

    ordered = shallow_hits + other_root_paths + arch_paths[:5] + deep_hits
    deduped = list(dict.fromkeys(ordered))
    return deduped[:_MAX_TIMELINE_FILES_PER_REPO]


def _build_repo_timeline_rows(
    repo_full_name: str,
    bare_dir: Path,
    git_env: dict[str, str],
    selected_paths: list[str],
    per_file_head_sigs: dict[str, dict[str, Any]],
    has_java_build: int,
    has_dotnet_build: int,
    has_rust_build: int,
    has_go_build: int,
    workflow_files_count: int,
    has_codeowners: int,
    head_agg: dict[str, Any],
) -> list[dict[str, Any]]:
    """Reconstruct chronological shield-adoption timeline rows for `2024-11-01..HEAD` plus pre-window baseline."""
    shield_paths = _select_timeline_shield_paths(selected_paths, per_file_head_sigs)

    pre_commit = _git_log_single_commit(
        bare_dir,
        ["log", "--first-parent", f"--before={_TIMELINE_SINCE_DATE}", "-n", "1", "--format=%H|%cI", "HEAD"],
        git_env,
    )
    head_commit = _git_log_single_commit(
        bare_dir,
        ["log", "--first-parent", "-n", "1", "--format=%H|%cI", "HEAD"],
        git_env,
    )

    commits_since = _git_log_paths_since(bare_dir, shield_paths, _TIMELINE_SINCE_DATE, git_env)
    if not commits_since:
        anchor = pre_commit or head_commit
        if anchor is None:
            return []
        eff_iso = _to_utc_iso(anchor[1])
        if not eff_iso:
            return []
        return [
            {
                "repo_full_name": repo_full_name,
                "effective_from_utc": eff_iso,
                "guardrail_tier": head_agg["guardrail_tier"],
                "has_arch_fitness_function": head_agg["has_arch_fitness_function"],
                "has_strict_compiler_warnings": head_agg["has_strict_compiler_warnings"],
                "has_nullable_enable": head_agg["has_nullable_enable"],
                "has_static_analyzer": head_agg["has_static_analyzer"],
                "source_commit_sha": anchor[0],
                "config_path": ";".join(shield_paths[:3]),
            }
        ]

    # Sample up to 30 commits per changed file chronologically, keeping total repo historical blob fetches bounded.
    per_file_commits: dict[str, list[tuple[str, str]]] = {}
    for sha, ts_iso, touched in commits_since:
        for fp in touched:
            per_file_commits.setdefault(fp, []).append((sha, ts_iso))

    changed_files = sorted(per_file_commits.keys())
    per_file_cap = _MAX_COMMITS_PER_SHIELD_FILE
    if len(changed_files) > 0 and len(changed_files) * per_file_cap > _MAX_HISTORICAL_BLOBS_PER_REPO:
        per_file_cap = max(4, _MAX_HISTORICAL_BLOBS_PER_REPO // len(changed_files))

    sampled_pairs_by_sha: dict[str, tuple[str, set[str]]] = {}
    for fp in changed_files:
        clist = per_file_commits[fp]
        for idx in _sample_indices_evenly(len(clist), per_file_cap):
            sha, ts_iso = clist[idx]
            if sha not in sampled_pairs_by_sha:
                sampled_pairs_by_sha[sha] = (ts_iso, set())
            sampled_pairs_by_sha[sha][1].add(fp)

    # Order sampled commits in strict chronological UTC order
    sha_order = {sha: i for i, (sha, _, _) in enumerate(commits_since)}
    ordered_sampled = sorted(
        ((sha, ts_iso, sorted(fps)) for sha, (ts_iso, fps) in sampled_pairs_by_sha.items()),
        key=lambda item: (_to_utc_iso(item[1]) or "", sha_order[item[0]]),
    )

    baseline_commit = pre_commit
    if baseline_commit is None:
        baseline_commit = _git_log_single_commit(
            bare_dir,
            ["log", "--first-parent", "--reverse", "-n", "1", "--format=%H|%cI", "HEAD"],
            git_env,
        )
        # Rebased/rewritten histories can have a root committer date newer than later commits;
        # anchor baseline to the earliest chronological UTC commit in that case.
        cand_bases: list[tuple[str, str]] = []
        if baseline_commit is not None:
            cand_bases.append(baseline_commit)
        for sha, ts_iso, _fps in ordered_sampled:
            cand_bases.append((sha, ts_iso))
        valid_bases = [(c[0], c[1], _to_utc_iso(c[1]) or "") for c in cand_bases if _to_utc_iso(c[1])]
        if valid_bases:
            earliest_c = min(valid_bases, key=lambda x: (x[2], x[0]))
            baseline_commit = (earliest_c[0], earliest_c[1])
    if baseline_commit is None:
        baseline_commit = head_commit
    if baseline_commit is None:
        return []

    base_sha, base_ts = baseline_commit
    base_eff = _to_utc_iso(base_ts)
    if not base_eff:
        return []
    ordered_sampled = [
        item for item in ordered_sampled if (_to_utc_iso(item[1]) or "") >= base_eff
    ]
    object_specs: list[str] = [f"{base_sha}:{fp}" for fp in changed_files]
    for sha, _, fps in ordered_sampled:
        if sha == base_sha:
            continue
        for fp in fps:
            object_specs.append(f"{sha}:{fp}")

    hist_blobs = _git_cat_file_batch_specs(bare_dir, list(dict.fromkeys(object_specs)), git_env)

    # Initialize per-file shield state at baseline (`pre_sha` or earliest commit)
    cur_file_sigs: dict[str, dict[str, Any]] = dict(per_file_head_sigs)
    for fp in changed_files:
        spec = f"{base_sha}:{fp}"
        exists = spec in hist_blobs
        cur_file_sigs[fp] = _evaluate_single_file_shields(
            fp,
            hist_blobs.get(spec, ""),
            blob_exists=exists,
            has_java_build=has_java_build,
            has_dotnet_build=has_dotnet_build,
            has_rust_build=has_rust_build,
            has_go_build=has_go_build,
        )

    base_agg = _aggregate_repo_shields(cur_file_sigs, workflow_files_count, has_codeowners)
    base_eff = _to_utc_iso(base_ts)
    if not base_eff:
        return []

    timeline_rows: list[dict[str, Any]] = [
        {
            "repo_full_name": repo_full_name,
            "effective_from_utc": base_eff,
            "guardrail_tier": base_agg["guardrail_tier"],
            "has_arch_fitness_function": base_agg["has_arch_fitness_function"],
            "has_strict_compiler_warnings": base_agg["has_strict_compiler_warnings"],
            "has_nullable_enable": base_agg["has_nullable_enable"],
            "has_static_analyzer": base_agg["has_static_analyzer"],
            "source_commit_sha": base_sha,
            "config_path": ";".join(shield_paths[:3]),
        }
    ]
    last_key = _timeline_state_key(base_agg)

    for sha, ts_iso, fps in ordered_sampled:
        if sha == base_sha:
            continue
        for fp in fps:
            spec = f"{sha}:{fp}"
            exists = spec in hist_blobs
            cur_file_sigs[fp] = _evaluate_single_file_shields(
                fp,
                hist_blobs.get(spec, ""),
                blob_exists=exists,
                has_java_build=has_java_build,
                has_dotnet_build=has_dotnet_build,
                has_rust_build=has_rust_build,
                has_go_build=has_go_build,
            )
        cur_agg = _aggregate_repo_shields(cur_file_sigs, workflow_files_count, has_codeowners)
        cur_key = _timeline_state_key(cur_agg)
        if cur_key != last_key:
            eff_iso = _to_utc_iso(ts_iso)
            if eff_iso:
                timeline_rows.append(
                    {
                        "repo_full_name": repo_full_name,
                        "effective_from_utc": eff_iso,
                        "guardrail_tier": cur_agg["guardrail_tier"],
                        "has_arch_fitness_function": cur_agg["has_arch_fitness_function"],
                        "has_strict_compiler_warnings": cur_agg["has_strict_compiler_warnings"],
                        "has_nullable_enable": cur_agg["has_nullable_enable"],
                        "has_static_analyzer": cur_agg["has_static_analyzer"],
                        "source_commit_sha": sha,
                        "config_path": ";".join(fps[:5]),
                    }
                )
                last_key = cur_key

    # Ensure terminal state at HEAD matches head_agg if any untracked file shifted state
    head_key = _timeline_state_key(head_agg)
    if head_key != last_key and head_commit is not None:
        eff_iso = _to_utc_iso(head_commit[1])
        if eff_iso:
            if timeline_rows and eff_iso < timeline_rows[-1]["effective_from_utc"]:
                eff_iso = timeline_rows[-1]["effective_from_utc"]
            timeline_rows.append(
                {
                    "repo_full_name": repo_full_name,
                    "effective_from_utc": eff_iso,
                    "guardrail_tier": head_agg["guardrail_tier"],
                    "has_arch_fitness_function": head_agg["has_arch_fitness_function"],
                    "has_strict_compiler_warnings": head_agg["has_strict_compiler_warnings"],
                    "has_nullable_enable": head_agg["has_nullable_enable"],
                    "has_static_analyzer": head_agg["has_static_analyzer"],
                    "source_commit_sha": head_commit[0],
                    "config_path": ";".join(shield_paths[:3]),
                }
            )

    return timeline_rows


def _scan_single_repo_with_timeline(
    repo_full_name: str,
    manifest_language: str,
    bare_dir: Path,
    *,
    include_timeline: bool,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Inspect HEAD tree, scoped build/config/CI blobs, structural complexity, and optional shield timeline."""
    git_env = _git_env()
    files = _git_ls_tree_head(bare_dir, git_env)

    has_java_build = 0
    has_dotnet_build = 0
    has_rust_build = 0
    has_go_build = 0
    has_codeowners = 0
    has_agent_boundary_contract = 0
    workflow_files_count = 0

    codeowners_paths: list[str] = []
    agent_matched_paths: list[str] = []

    for rel_path in files:
        if _is_ignored_path(rel_path):
            continue
        name = Path(rel_path).name
        name_low = name.lower()
        path_low = rel_path.lower()

        if name_low in _JAVA_BUILD_FILES:
            has_java_build = 1
        if name_low.endswith((".csproj", ".sln")) or name_low == "directory.build.props":
            has_dotnet_build = 1
        if name_low in _RUST_BUILD_FILES:
            has_rust_build = 1
        if name_low in _GO_BUILD_FILES:
            has_go_build = 1

        if _is_codeowners_file(rel_path):
            has_codeowners = 1
            codeowners_paths.append(rel_path)

        if (
            name in _AGENT_CONTRACT_FILENAMES
            or path_low.startswith("docs/adr/")
            or "/docs/adr/" in path_low
        ):
            has_agent_boundary_contract = 1
            agent_matched_paths.append(rel_path)

        if _is_workflow_file(rel_path):
            workflow_files_count += 1

    repo_source_files_count, repo_module_dirs_count = _compute_structural_complexity(files)

    selected_paths = _select_candidate_config_paths(
        files,
        has_java_build=has_java_build,
        has_dotnet_build=has_dotnet_build,
        has_rust_build=has_rust_build,
        has_go_build=has_go_build,
    )

    # Prioritize standard repo-level CODEOWNERS first, capped so massive monorepos stay fast
    codeowners_sorted = sorted(
        codeowners_paths,
        key=lambda p: (0 if p.lower() in _CODEOWNERS_PATHS else 1, p.count("/"), len(p), p),
    )[:10]

    fetch_paths = list(dict.fromkeys(selected_paths + codeowners_sorted))
    blobs = _git_cat_file_batch(bare_dir, fetch_paths, git_env)

    codeowners_owner_count = _parse_codeowners_owners([blobs.get(p, "") for p in codeowners_sorted])

    per_file_head_sigs: dict[str, dict[str, Any]] = {}
    content_matched_paths: list[str] = []
    for rel_path in selected_paths:
        blob_exists = rel_path in blobs
        sig = _evaluate_single_file_shields(
            rel_path,
            blobs.get(rel_path, ""),
            blob_exists=blob_exists,
            has_java_build=has_java_build,
            has_dotnet_build=has_dotnet_build,
            has_rust_build=has_rust_build,
            has_go_build=has_go_build,
        )
        per_file_head_sigs[rel_path] = sig
        if sig["any_hit"]:
            content_matched_paths.append(rel_path)

    agg = _aggregate_repo_shields(per_file_head_sigs, workflow_files_count, has_codeowners)
    primary_build_language = _infer_primary_build_language(
        manifest_language=manifest_language,
        has_java_build=has_java_build,
        has_dotnet_build=has_dotnet_build,
        has_rust_build=has_rust_build,
        has_go_build=has_go_build,
        tree_files=files,
    )

    ordered_matched = list(dict.fromkeys(content_matched_paths + codeowners_sorted + agent_matched_paths))
    guardrail_tier = int(agg["guardrail_tier"])

    ledger_row: dict[str, Any] = {
        "repo_full_name": repo_full_name,
        "manifest_language": manifest_language,
        "primary_build_language": primary_build_language,
        "has_java_build": has_java_build,
        "has_dotnet_build": has_dotnet_build,
        "has_rust_build": has_rust_build,
        "has_go_build": has_go_build,
        "has_arch_fitness_function": agg["has_arch_fitness_function"],
        "arch_fitness_tools": ";".join(sorted(agg["arch_tools"])),
        "has_strict_compiler_warnings": agg["has_strict_compiler_warnings"],
        "has_nullable_enable": agg["has_nullable_enable"],
        "has_static_analyzer": agg["has_static_analyzer"],
        "static_analyzers_detected": ";".join(sorted(agg["static_analyzers"])),
        "has_framework_di_orm": agg["has_framework_di_orm"],
        "has_clippy_deny": agg["has_clippy_deny"],
        "has_rust_unsafe_forbid": agg["has_rust_unsafe_forbid"],
        "has_golangci_lint": agg["has_golangci_lint"],
        "has_go_vet": agg["has_go_vet"],
        "has_race_detector": agg["has_race_detector"],
        "has_codeowners": has_codeowners,
        "has_agent_boundary_contract": has_agent_boundary_contract,
        "workflow_files_count": workflow_files_count,
        "guardrail_tier": guardrail_tier,
        "guardrail_tier_label": TIER_LABELS[guardrail_tier],
        "scanned_config_files_count": sum(1 for p in selected_paths if p in blobs),
        "matched_config_paths": ";".join(ordered_matched[:_MAX_MATCHED_PATHS]),
        "codeowners_owner_count": codeowners_owner_count,
        "repo_source_files_count": repo_source_files_count,
        "repo_module_dirs_count": repo_module_dirs_count,
    }

    timeline_rows: list[dict[str, Any]] = []
    if include_timeline:
        timeline_rows = _build_repo_timeline_rows(
            repo_full_name=repo_full_name,
            bare_dir=bare_dir,
            git_env=git_env,
            selected_paths=selected_paths,
            per_file_head_sigs=per_file_head_sigs,
            has_java_build=has_java_build,
            has_dotnet_build=has_dotnet_build,
            has_rust_build=has_rust_build,
            has_go_build=has_go_build,
            workflow_files_count=workflow_files_count,
            has_codeowners=has_codeowners,
            head_agg=agg,
        )

    return ledger_row, timeline_rows


def scan_single_repo(
    repo_full_name: str,
    manifest_language: str,
    bare_dir: Path,
) -> dict[str, Any]:
    """Inspect HEAD tree and up to 250 ecosystem-scoped build/config/CI files for a cloned bare repo."""
    ledger_row, _ = _scan_single_repo_with_timeline(
        repo_full_name=repo_full_name,
        manifest_language=manifest_language,
        bare_dir=bare_dir,
        include_timeline=False,
    )
    return ledger_row


def load_shield_timeline(
    timeline_path: Path | None = None,
    paths: PolyglotPathConfig | None = None,
) -> dict[str, list[dict[str, Any]]]:
    """Load `polyglot_shield_adoption_timeline.csv` indexed by `repo_lower`, sorted by UTC timestamp."""
    if timeline_path is None:
        resolved_paths = paths or get_polyglot_paths()
        timeline_path = resolved_paths.tables_dir / "polyglot_shield_adoption_timeline.csv"

    if not timeline_path.exists():
        return {}

    grouped: dict[str, list[dict[str, Any]]] = {}
    with timeline_path.open("r", newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            repo_name = (row.get("repo_full_name") or "").strip()
            repo_lower = repo_name.lower()
            if not repo_lower:
                continue
            dt = _parse_iso_utc(row.get("effective_from_utc"))
            if dt is None:
                continue
            tier_i = _to_int(row.get("guardrail_tier"), 0)
            entry = {
                "repo_full_name": repo_name,
                "repo_lower": repo_lower,
                "effective_dt": dt,
                "effective_ts": dt.timestamp(),
                "effective_from_utc": dt.isoformat(),
                "guardrail_tier": tier_i,
                "guardrail_tier_label": TIER_LABELS.get(tier_i, TIER_LABELS[0]),
                "has_arch_fitness_function": _to_int(row.get("has_arch_fitness_function"), 0),
                "has_strict_compiler_warnings": _to_int(row.get("has_strict_compiler_warnings"), 0),
                "has_nullable_enable": _to_int(row.get("has_nullable_enable"), 0),
                "has_static_analyzer": _to_int(row.get("has_static_analyzer"), 0),
                "source_commit_sha": (row.get("source_commit_sha") or "").strip(),
                "config_path": (row.get("config_path") or "").strip(),
            }
            grouped.setdefault(repo_lower, []).append(entry)

    for repo_lower in grouped:
        grouped[repo_lower].sort(key=lambda e: (e["effective_ts"], e["source_commit_sha"]))
    return grouped


def resolve_shields_at_timestamp(
    repo_lower: str,
    ts_iso: str | datetime.datetime | None,
    fallback_head_meta: dict[str, Any] | None,
    timeline: dict[str, list[dict[str, Any]]] | None,
) -> dict[str, Any]:
    """Resolve exact point-in-time `pit_*` shield state for `(repo_lower, ts_iso)`, falling back safely."""
    fb = fallback_head_meta or {}
    fb_tier = _to_int(fb.get("guardrail_tier"), 0)
    fb_out = {
        "pit_guardrail_tier": fb_tier,
        "pit_guardrail_tier_label": str(fb.get("guardrail_tier_label") or TIER_LABELS.get(fb_tier, TIER_LABELS[0])),
        "pit_has_arch_fitness_function": _to_int(fb.get("has_arch_fitness_function"), 0),
        "pit_has_strict_compiler_warnings": _to_int(fb.get("has_strict_compiler_warnings"), 0),
        "pit_has_nullable_enable": _to_int(fb.get("has_nullable_enable"), 0),
        "pit_has_static_analyzer": _to_int(fb.get("has_static_analyzer"), 0),
        "pit_effective_from_utc": "",
        "pit_source_commit_sha": "",
        "pit_resolution_source": "head_fallback",
    }

    r_low = (repo_lower or "").strip().lower()
    entries = (timeline or {}).get(r_low)
    if not entries:
        return fb_out

    dt = _parse_iso_utc(ts_iso)
    if dt is None:
        return fb_out

    ts_epoch = dt.timestamp()
    ts_list = [e["effective_ts"] for e in entries]
    pos = bisect.bisect_right(ts_list, ts_epoch)
    if pos > 0:
        chosen = entries[pos - 1]
        src = "timeline_pit"
    else:
        chosen = entries[0]
        src = "timeline_pre_baseline"

    tier_i = int(chosen["guardrail_tier"])
    return {
        "pit_guardrail_tier": tier_i,
        "pit_guardrail_tier_label": TIER_LABELS.get(tier_i, TIER_LABELS[0]),
        "pit_has_arch_fitness_function": int(chosen["has_arch_fitness_function"]),
        "pit_has_strict_compiler_warnings": int(chosen["has_strict_compiler_warnings"]),
        "pit_has_nullable_enable": int(chosen["has_nullable_enable"]),
        "pit_has_static_analyzer": int(chosen["has_static_analyzer"]),
        "pit_effective_from_utc": str(chosen["effective_from_utc"]),
        "pit_source_commit_sha": str(chosen["source_commit_sha"]),
        "pit_resolution_source": src,
    }


def _aggregate_group_stats(rows: list[dict[str, Any]], key: str) -> dict[str, Any]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        grouped.setdefault(str(row[key]), []).append(row)

    summary: dict[str, Any] = {}
    bool_metrics = [
        "has_arch_fitness_function",
        "has_strict_compiler_warnings",
        "has_nullable_enable",
        "has_static_analyzer",
        "has_framework_di_orm",
        "has_clippy_deny",
        "has_rust_unsafe_forbid",
        "has_golangci_lint",
        "has_go_vet",
        "has_race_detector",
        "has_codeowners",
        "has_agent_boundary_contract",
    ]
    for grp_name in sorted(grouped):
        grp_rows = grouped[grp_name]
        n = len(grp_rows)
        tier_counts = {TIER_LABELS[t]: sum(1 for r in grp_rows if r["guardrail_tier"] == t) for t in range(4)}
        metrics_block = {
            metric: {
                "count": sum(int(r[metric]) for r in grp_rows),
                "pct": round(100.0 * sum(int(r[metric]) for r in grp_rows) / n, 2) if n else 0.0,
            }
            for metric in bool_metrics
        }
        summary[grp_name] = {
            "repos_count": n,
            "tier_counts": tier_counts,
            "metrics": metrics_block,
            "structural_complexity": {
                "mean_codeowners_owner_count": round(
                    sum(int(r["codeowners_owner_count"]) for r in grp_rows) / n, 2
                )
                if n
                else 0.0,
                "mean_repo_source_files_count": round(
                    sum(int(r["repo_source_files_count"]) for r in grp_rows) / n, 2
                )
                if n
                else 0.0,
                "mean_repo_module_dirs_count": round(
                    sum(int(r["repo_module_dirs_count"]) for r in grp_rows) / n, 2
                )
                if n
                else 0.0,
            },
        }
    return summary


def run_m01(paths: PolyglotPathConfig | None = None) -> dict[str, Any]:
    """Run M01 compiler-shield, complexity, and historical timeline extraction over Tier-2 cloned repos."""
    paths = paths or get_polyglot_paths()
    paths.ensure_dirs()

    logger, ts_log_path = setup_verbose_logger(
        "m01_extract_compiler_and_arch_shields",
        paths.logs_dir,
        cumulative_filename="polyglot_execution.log",
    )

    roster_path = paths.tables_dir / "tier2_polyglot_repo_roster.csv"
    if not roster_path.exists():
        logger.error("Required roster file not found: %s", roster_path)
        raise FileNotFoundError(f"Missing roster CSV: {roster_path}")

    roster_sha256 = compute_sha256(roster_path)
    roster_bytes = roster_path.stat().st_size
    with roster_path.open("r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        roster_rows = list(reader)

    logger.info(
        "Loaded roster CSV: %s | bytes=%d | sha256=%s | row_count=%d | tier2_clones_dir=%s",
        roster_path,
        roster_bytes,
        roster_sha256,
        len(roster_rows),
        paths.tier2_clones_dir,
    )

    seen_repos: set[str] = set()
    scan_targets: list[tuple[int, str, str, Path]] = []
    missing_clones: list[str] = []

    for idx, row in enumerate(roster_rows):
        repo_full_name = (
            row.get("repo_full_name") or row.get("repo_name") or row.get("full_name") or ""
        ).strip()
        if not repo_full_name or repo_full_name in seen_repos:
            continue
        seen_repos.add(repo_full_name)
        manifest_language = (
            row.get("repo_language")
            or row.get("manifest_language")
            or row.get("language")
            or row.get("primary_language")
            or ""
        ).strip()
        bare_dir = resolve_tier2_bare_dir(repo_full_name, paths)
        if bare_dir is None:
            missing_clones.append(repo_full_name)
            continue
        scan_targets.append((idx, repo_full_name, manifest_language, bare_dir))

    logger.info(
        "Resolved %d cloned Tier-2 bare repos (%d missing/uncloned in %s)",
        len(scan_targets),
        len(missing_clones),
        paths.tier2_clones_dir,
    )
    if missing_clones:
        logger.info("Sample uncloned/skipped roster repos (up to 10): %s", missing_clones[:10])

    indexed_ledger: dict[int, dict[str, Any]] = {}
    indexed_timeline: dict[int, list[dict[str, Any]]] = {}
    with ThreadPoolExecutor(max_workers=6) as pool:
        future_map = {
            pool.submit(
                _scan_single_repo_with_timeline,
                repo_name,
                m_lang,
                b_dir,
                include_timeline=True,
            ): (idx, repo_name)
            for idx, repo_name, m_lang, b_dir in scan_targets
        }
        completed = 0
        for future in as_completed(future_map):
            idx, repo_name = future_map[future]
            completed += 1
            try:
                ledger_row, t_rows = future.result()
                indexed_ledger[idx] = ledger_row
                indexed_timeline[idx] = t_rows
            except Exception as exc:
                logger.exception("Failed scanning %s: %s", repo_name, exc)
                raise
            if completed % 25 == 0 or completed == len(scan_targets):
                logger.info("  M01 progress: %d/%d repos scanned", completed, len(scan_targets))

    ledger_rows = [indexed_ledger[idx] for idx in sorted(indexed_ledger)]
    timeline_rows: list[dict[str, Any]] = []
    repos_with_transitions = 0
    transition_events = 0
    repos_in_timeline = 0
    for idx in sorted(indexed_timeline):
        t_rows = indexed_timeline[idx]
        if t_rows:
            repos_in_timeline += 1
            timeline_rows.extend(t_rows)
            if len(t_rows) > 1:
                repos_with_transitions += 1
                transition_events += len(t_rows) - 1

    ledger_path = paths.tables_dir / "polyglot_compiler_shields_ledger.csv"
    write_csv_strict(ledger_path, LEDGER_FIELDNAMES, ledger_rows)
    ledger_sha256 = compute_sha256(ledger_path)

    timeline_path = paths.tables_dir / "polyglot_shield_adoption_timeline.csv"
    write_csv_strict(timeline_path, TIMELINE_FIELDNAMES, timeline_rows)
    timeline_sha256 = compute_sha256(timeline_path)

    overall_tiers = {
        TIER_LABELS[t]: sum(1 for r in ledger_rows if r["guardrail_tier"] == t) for t in range(4)
    }
    by_primary_lang = _aggregate_group_stats(ledger_rows, "primary_build_language")
    by_manifest_lang = _aggregate_group_stats(ledger_rows, "manifest_language")

    sample_records = ledger_rows[:5]
    sample_tier3 = [r for r in ledger_rows if r["guardrail_tier"] == 3][:10]

    logger.info("Overall guardrail tier distribution: %s", overall_tiers)
    logger.info(
        "Shield timeline: rows=%d | repos_covered=%d | repos_with_transitions=%d | transition_events=%d",
        len(timeline_rows),
        repos_in_timeline,
        repos_with_transitions,
        transition_events,
    )
    for lang, stats_block in by_primary_lang.items():
        m = stats_block["metrics"]
        logger.info(
            "Lang=%s (n=%d): tiers=%s | arch_fitness=%d (%.1f%%) | strict_warn=%d (%.1f%%) | nullable=%d (%.1f%%) | static_analyzer=%d (%.1f%%)",
            lang,
            stats_block["repos_count"],
            stats_block["tier_counts"],
            m["has_arch_fitness_function"]["count"],
            m["has_arch_fitness_function"]["pct"],
            m["has_strict_compiler_warnings"]["count"],
            m["has_strict_compiler_warnings"]["pct"],
            m["has_nullable_enable"]["count"],
            m["has_nullable_enable"]["pct"],
            m["has_static_analyzer"]["count"],
            m["has_static_analyzer"]["pct"],
        )
    for rec in sample_records:
        logger.info("Sample ledger record: %s", rec)
    for trec in timeline_rows[:5]:
        logger.info("Sample timeline record: %s", trec)

    summary_payload: dict[str, Any] = {
        "generated_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "timestamped_log_path": str(ts_log_path),
        "roster_csv_path": str(roster_path),
        "roster_csv_sha256": roster_sha256,
        "roster_rows_total": len(roster_rows),
        "unique_roster_repos": len(seen_repos),
        "cloned_repos_scanned": len(ledger_rows),
        "missing_clones_skipped": len(missing_clones),
        "attrition_conservation": {
            "roster_compiler_shield_scan": make_attrition_record(
                "m01_compiler_shield_roster_scan",
                len(seen_repos),
                len(ledger_rows),
                "Unique Tier-2 roster repositories to locally parsed HEAD compiler/fitness guardrails.",
            ),
            "shield_timeline_coverage": make_attrition_record(
                "m01_shield_timeline_coverage",
                len(ledger_rows),
                repos_in_timeline,
                "Scanned Tier-2 repositories with reconstructed point-in-time historical shield baseline/timeline.",
            ),
        },
        "ledger_csv_path": str(ledger_path),
        "ledger_csv_sha256": ledger_sha256,
        "timeline_csv_path": str(timeline_path),
        "timeline_csv_sha256": timeline_sha256,
        "timeline_rows_total": len(timeline_rows),
        "timeline_repos_with_transitions": repos_with_transitions,
        "timeline_transition_events_count": transition_events,
        "tier_distribution_overall": overall_tiers,
        "by_primary_build_language": by_primary_lang,
        "by_manifest_language": by_manifest_lang,
        "sample_tier3_repos": [
            {
                "repo_full_name": r["repo_full_name"],
                "primary_build_language": r["primary_build_language"],
                "guardrail_tier_label": r["guardrail_tier_label"],
                "arch_fitness_tools": r["arch_fitness_tools"],
                "static_analyzers_detected": r["static_analyzers_detected"],
                "matched_config_paths": r["matched_config_paths"],
            }
            for r in sample_tier3
        ],
    }

    summary_path = paths.results_dir / "polyglot_compiler_shields_summary.json"
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.write_text(json.dumps(summary_payload, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    summary_sha256 = compute_sha256(summary_path)

    logger.info("Exported ledger CSV: %s (sha256=%s, rows=%d)", ledger_path, ledger_sha256, len(ledger_rows))
    logger.info("Exported timeline CSV: %s (sha256=%s, rows=%d)", timeline_path, timeline_sha256, len(timeline_rows))
    logger.info("Exported summary JSON: %s (sha256=%s)", summary_path, summary_sha256)
    return summary_payload


def main() -> None:
    run_m01()


if __name__ == "__main__":
    main()
