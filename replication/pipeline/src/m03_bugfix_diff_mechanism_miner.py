"""G-04: Local bare-git unified-diff bugfix mechanism miner for paired polyglot SZZ PRs."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import logging
import math
import os
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Sequence

_POLYGLOT_ROOT = Path(__file__).resolve().parents[1]
if str(_POLYGLOT_ROOT) in sys.path:
    sys.path.remove(str(_POLYGLOT_ROOT))
sys.path.insert(0, str(_POLYGLOT_ROOT))

from config.guardrail_signatures import (  # noqa: E402
    LANGUAGE_TO_REGIME,
    MECHANISM_PATTERNS,
    TARGET_LANGUAGES,
    classify_bugfix_diff,
    extract_diff_changed_lines,
)
from config.paths import (  # noqa: E402
    PolyglotPathConfig,
    get_polyglot_paths,
    resolve_tier2_bare_dir,
)
from src.utils.attrition_utils import make_attrition_record  # noqa: E402
from src.utils.stats_helpers import (  # noqa: E402
    bh_fdr,
    compute_sha256,
    fisher_exact_2x2,
    setup_verbose_logger,
    two_prop_z_test,
    wilson_ci,
    write_csv_strict,
)

GIT_SHOW_CHUNK_SIZE = 30
GIT_SHOW_TIMEOUT_S = 120
VALIDATION_SAMPLE_PER_LANG = 40
DIFF_EXCERPT_MAX_CHARS = 1200

BOT_AGENT_EXACT: frozenset[str] = frozenset({"dotnet-bot"})
NON_APPLICATION_DOCS_REPOS: frozenset[str] = frozenset(
    {
        "dotnet/dotnet-api-docs",
        "microsoft/generative-ai-for-beginners-dotnet",
    }
)

# Refined bugfix diff mechanism patterns kept locally in m03 (zero overlap with
# config/guardrail_signatures.py) to eliminate plain-English/comment substring noise
# (`serialization`, `reflection`, `spring.`, `schema`, `deprecated`, `visibility`,
# case-insensitive `getType(`).
REFINED_MECHANISM_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "Framework_DI_ORM_Config",
        re.compile(
            r"(@Autowired\b|@Bean\b|@Service\b|@Component\b|@Repository\b|@Configuration\b|@Value\(|@Qualifier\b|"
            r"@Entity\b|@Table(?:\(|$|\s)|@Column(?:\(|$|\s)|@OneToMany\b|@ManyToOne\b|@Transactional\b|"
            r"@RequestMapping\b|@RestController\b|"
            r"@JsonProperty\b|@JsonIgnore\b|@JsonSerialize\b|@JsonDeserialize\b|"
            r"\bObjectMapper\b|\bJsonSerializer\b|System\.Text\.Json|\bserde::|\bSerializable\b|"
            r"\bEntityManager\b|\bJpaRepository\b|\bHibernate\b|"
            r"\bIServiceCollection\b|\bAddScoped\b|\bAddTransient\b|\bAddSingleton\b|\bAddDbContext\b|\bDbContext\b|DbSet<|"
            r"\[Inject\]|\[ApiController\]|\[FromBody\]|\[JsonPropertyName\b|"
            r"(?i:appsettings\.json|application\.(?:yml|yaml|properties))|"
            r"org\.springframework|springframework\.|"
            r"Class\.forName|\bPropertyInfo\b|\bMethodInfo\b|GetType\(\)\.|java\.lang\.reflect|System\.Reflection)"
        ),
    ),
    (
        "Concurrency_Async_Lifetime",
        re.compile(
            r"(\bsynchronized\b|\bvolatile\b|CompletableFuture|ExecutorService|ConcurrentHashMap|"
            r"\basync\b|\bawait\b|Task<|ValueTask|CancellationToken|ConfigureAwait|SemaphoreSlim|\block\s*\(|"
            r"\bMutex\b|\bRwLock\b|\bArc<|\bPin<|tokio::|\bSend\b\s*\+|\bSync\b\s*\+|'static|"
            r"\bgo\s+func\b|\bchan\b|sync\.Mutex|sync\.RWMutex|sync\.WaitGroup|context\.WithCancel|"
            r"deadlock|race condition|data race|thread-?safe|borrow checker)",
            re.I,
        ),
    ),
    (
        "Nullability_Option_Boundary",
        re.compile(
            r"(NullPointerException|NullReferenceException|Objects\.requireNonNull|ArgumentNullException|"
            r"@Nullable|@NonNull|@NotNull|Optional<|Optional\.ofNullable|\.orElse\(|"
            r"\?\?|\?\.|null\s*==|!=\s*null|==\s*null|is\s+null|is\s+not\s+null|"
            r"\bOption<|\.unwrap\(|\.expect\(|ok_or\(|if\s+err\s*!=\s*nil|\bnil\b|nil pointer)",
            re.I,
        ),
    ),
    (
        "Boundary_Import_Type_Contract",
        re.compile(
            r"(^\s*(?:import\s+(?:static\s+)?[a-zA-Z_][\w.*]*|using\s+(?:static\s+)?[A-Z][\w.]*\s*;|"
            r"use\s+(?:crate|super|self|[a-zA-Z_]\w*)::[^;\n]+;|package\s+[a-zA-Z_][\w.]*\s*;?|mod\s+[a-zA-Z_]\w*\s*(?:;|\{))|"
            r"\binterface\s+[A-Z]\w*|(?<!\[)\btrait\s+[A-Z]\w*|\bimplements\s+[A-Z]\w*|\bextends\s+[A-Z]\w*|"
            r"\bthrows\s+\w+Exception\b|@Override\b|\boverride\s+(?:public|protected|internal|private|async|virtual|void|[A-Z]\w*)|"
            r"@Deprecated\b|\[Obsolete(?:\(|\])|#\[\s*deprecated\b|incompatible types|"
            r"\bpub(?:\s*\(\s*(?:crate|super|in\s+[^)]+)\s*\))?\s+(?:async\s+)?(?:unsafe\s+)?(?:fn|struct|enum|trait|type|mod|const|static|use)\b|"
            r"\b(?:public|private|protected|internal)\s+(?:static\s+|final\s+|abstract\s+|sealed\s+|readonly\s+|async\s+|virtual\s+|override\s+)*(?:class|interface|struct|enum|record|trait|void|func|[A-Z]\w*(?:<[^>]+>)?)\s+\w+)",
            re.M,
        ),
    ),
]

MECHANISM_TO_FLAG_COL: dict[str, str] = {
    "Framework_DI_ORM_Config": "flag_framework_di_orm",
    "Concurrency_Async_Lifetime": "flag_concurrency_async",
    "Nullability_Option_Boundary": "flag_nullability",
    "Boundary_Import_Type_Contract": "flag_boundary_import",
    "Pure_Domain_Logic": "flag_pure_domain_only",
}

ALL_MECHANISMS: tuple[str, ...] = tuple(name for name, _ in REFINED_MECHANISM_PATTERNS) + (
    "Pure_Domain_Logic",
)

CONTRAST_MECHANISMS: tuple[str, ...] = (
    "Framework_DI_ORM_Config",
    "Nullability_Option_Boundary",
)

PRIORITY_DIFF_EXTS: tuple[str, ...] = (
    ".java",
    ".kt",
    ".cs",
    ".go",
    ".rs",
    ".xml",
    ".gradle",
    ".csproj",
    ".toml",
    ".mod",
    ".yml",
    ".yaml",
    ".properties",
    ".json",
)

EXCLUDED_LOCK_BASENAMES: frozenset[str] = frozenset(
    {"package-lock.json", "cargo.lock", "go.sum"}
)

FALLBACK_SKIP_EXTS: tuple[str, ...] = (
    ".md",
    ".rst",
    ".txt",
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".svg",
    ".ico",
    ".pdf",
    ".lock",
    ".min.js",
    ".min.css",
    ".map",
)

LEDGER_COLUMNS: list[str] = [
    "repo_full_name",
    "pr_number",
    "pr_url",
    "repo_language",
    "primary_build_language",
    "pr_touches_target_lang",
    "author_origin",
    "guardrail_tier",
    "merge_commit_sha",
    "fix_sha",
    "fix_subject",
    "mechanism_primary",
    "mechanism_tags",
    "matched_tokens",
    "classification_basis",
    "diff_lines_scanned",
    "flag_framework_di_orm",
    "flag_concurrency_async",
    "flag_nullability",
    "flag_boundary_import",
    "flag_pure_domain_only",
    "mechanism_tag_count",
    "legacy_mechanism_primary",
    "legacy_mechanism_tags",
    "agent_name",
    "src_files_count",
    "is_bot_or_non_prod",
]

VALIDATION_SAMPLE_COLUMNS: list[str] = [
    "sample_id",
    "repo_full_name",
    "pr_number",
    "pr_url",
    "repo_language",
    "language_regime",
    "author_origin",
    "agent_name",
    "guardrail_tier",
    "merge_commit_sha",
    "fix_sha",
    "src_files_count",
    "diff_lines_scanned",
    "fix_subject",
    "diff_excerpt",
    "refined_mechanism_primary",
    "refined_mechanism_tags",
    "refined_matched_tokens",
    "legacy_mechanism_primary",
    "legacy_mechanism_tags",
    "legacy_matched_tokens",
    "refined_vs_legacy_agree",
    "flag_framework_di_orm",
    "flag_concurrency_async",
    "flag_nullability",
    "flag_boundary_import",
    "flag_pure_domain_only",
    "mechanism_tag_count",
    "manual_label",
]

_COMMIT_HEADER_RE = re.compile(r"^__FIX__([0-9a-fA-F]{7,64})\x1f(.*)$")
_SHA_TOKEN_RE = re.compile(r"^[0-9a-fA-F]{7,64}$")


def _as_int_flag(value: Any) -> int:
    """Parse boolean/integer-like CSV flag fields deterministically into 0 or 1."""
    if value is None:
        return 0
    if isinstance(value, bool):
        return 1 if value else 0
    raw = str(value).strip().lower()
    if raw in {"1", "1.0", "true", "yes", "y"}:
        return 1
    try:
        return 1 if int(float(raw)) == 1 else 0
    except ValueError:
        return 0


def _as_int_count(value: Any, default: int = 0) -> int:
    """Parse non-negative integer count fields cleanly."""
    if value is None:
        return default
    raw = str(value).strip()
    if not raw:
        return default
    try:
        val = int(float(raw))
        return val if val >= 0 else default
    except ValueError:
        return default


def _is_bot_agent(agent_name: str, is_bot_baseline_val: Any = 0) -> bool:
    """Identify automated dependency/CI/maestro bot accounts while sparing human usernames."""
    if _as_int_flag(is_bot_baseline_val) == 1:
        return True
    low = (agent_name or "").strip().lower()
    if not low:
        return False
    return (
        "[bot]" in low
        or "maestro" in low
        or low in BOT_AGENT_EXACT
        or low.endswith("-bot")
    )


def _extract_refined_code_lines(diff_text: str) -> tuple[list[str], list[str]]:
    """
    Extract changed diff lines (`+`/`-`) and strip pure single-line/block comment lines
    so plain-English comments do not inflate structural mechanism matches.
    """
    changed_lines = extract_diff_changed_lines(diff_text)
    code_lines: list[str] = []
    for line in changed_lines:
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith(("//", "/*", "<!--")):
            continue
        if stripped.startswith("*") and not stripped.startswith("*/"):
            continue
        code_lines.append(line)
    return changed_lines, code_lines


def classify_bugfix_diff_refined(
    diff_text: str,
    commit_subject: str,
    language: str = "",
) -> dict[str, Any]:
    """
    Classify a bugfix commit using `REFINED_MECHANISM_PATTERNS` and emit primary label,
    all matched multi-label tags, individual binary flags, and mechanism tag count.
    """
    del language  # Classification is language-agnostic across compiled/managed syntax signatures
    changed_lines, code_lines = _extract_refined_code_lines(diff_text)
    diff_body = "\n".join(code_lines)
    basis = "diff_and_subject" if changed_lines else "subject_fallback"

    matched_categories: list[str] = []
    matched_tokens: list[str] = []

    for cat_name, pat in REFINED_MECHANISM_PATTERNS:
        hits_diff = [m.group(0).strip() for m in pat.finditer(diff_body)] if diff_body else []
        hits_subj = [m.group(0).strip() for m in pat.finditer(commit_subject or "")]
        hits = list(dict.fromkeys(h for h in (hits_diff + hits_subj) if h))
        if hits:
            matched_categories.append(cat_name)
            matched_tokens.extend(hits[:4])

    if not matched_categories:
        primary = "Pure_Domain_Logic"
        tags = ["Pure_Domain_Logic"]
    else:
        primary = matched_categories[0]
        tags = matched_categories

    matched_set = set(matched_categories)
    flag_di = 1 if "Framework_DI_ORM_Config" in matched_set else 0
    flag_conc = 1 if "Concurrency_Async_Lifetime" in matched_set else 0
    flag_null = 1 if "Nullability_Option_Boundary" in matched_set else 0
    flag_bound = 1 if "Boundary_Import_Type_Contract" in matched_set else 0
    flag_pure = 1 if not matched_set else 0
    tag_count = flag_di + flag_conc + flag_null + flag_bound

    return {
        "mechanism_primary": primary,
        "mechanism_tags": ";".join(tags),
        "matched_tokens": ";".join(list(dict.fromkeys(matched_tokens))[:10]),
        "classification_basis": basis,
        "diff_lines_scanned": len(changed_lines),
        "flag_framework_di_orm": flag_di,
        "flag_concurrency_async": flag_conc,
        "flag_nullability": flag_null,
        "flag_boundary_import": flag_bound,
        "flag_pure_domain_only": flag_pure,
        "mechanism_tag_count": tag_count,
    }


def _build_diff_excerpt(filtered_diff: str, max_chars: int = DIFF_EXCERPT_MAX_CHARS) -> str:
    """Build deterministic bounded <= 1200 char diff excerpt from changed lines or filtered diff."""
    changed = [ln for ln in extract_diff_changed_lines(filtered_diff) if ln.strip()]
    raw_text = "\n".join(changed) if changed else (filtered_diff or "")
    cleaned = raw_text.replace("\r", "").replace("\x00", "").strip()
    if len(cleaned) <= max_chars:
        return cleaned
    return cleaned[: max_chars - 3].rstrip() + "..."


def _resolve_fix_sha(row: dict[str, str]) -> str:
    """Extract target SZZ fixing commit SHA from `first_szz_fix_sha` or `fixing_commit_shas`."""
    primary = (row.get("first_szz_fix_sha") or "").strip()
    if primary:
        return primary
    raw_list = (row.get("fixing_commit_shas") or "").strip()
    if not raw_list:
        return ""
    cleaned = raw_list.strip("[](){}")
    tokens = [
        tok.strip().strip("'\"")
        for tok in re.split(r"[;,|\s]+", cleaned)
        if tok.strip().strip("'\"")
    ]
    for tok in tokens:
        if _SHA_TOKEN_RE.match(tok):
            return tok
    return tokens[0] if tokens else ""


def _anonymous_git_env() -> dict[str, str]:
    """Return environment dict enforcing non-interactive zero-credential and gc.auto=0 git execution."""
    return {
        **os.environ,
        "GIT_TERMINAL_PROMPT": "0",
        "GCM_INTERACTIVE": "never",
        "GIT_CONFIG_COUNT": "1",
        "GIT_CONFIG_KEY_0": "gc.auto",
        "GIT_CONFIG_VALUE_0": "0",
    }


def _unquote_git_path(raw_path: str) -> str:
    """Strip C-style git quoting if present and normalize path separators."""
    s = raw_path.strip()
    if len(s) >= 2 and s[0] == '"' and s[-1] == '"':
        s = s[1:-1].replace("\\\\", "\\").replace('\\"', '"')
    return s.replace("\\", "/")


def _extract_diff_file_path(section_lines: list[str]) -> str:
    """Determine repository-relative POSIX path for one `diff --git` section."""
    for line in section_lines[:8]:
        if line.startswith("+++ ") and not line.startswith("+++ /dev/null"):
            candidate = line[4:]
            unquoted = _unquote_git_path(candidate)
            if unquoted.startswith("b/"):
                return unquoted[2:]
            return unquoted
        if line.startswith("--- ") and not line.startswith("--- /dev/null"):
            candidate = line[4:]
            unquoted = _unquote_git_path(candidate)
            if unquoted.startswith("a/"):
                return unquoted[2:]
            return unquoted

    if section_lines:
        header = section_lines[0]
        if header.startswith("diff --git "):
            rest = header[len("diff --git ") :].strip()
            quoted_match = re.match(r'^"a/(.+?)"\s+"b/(.+?)"$', rest)
            if quoted_match:
                return _unquote_git_path(quoted_match.group(2))
            if rest.startswith("a/"):
                parts = rest.split(" b/", 1)
                if len(parts) == 2:
                    return parts[1].replace("\\", "/")
    return ""


def _is_excluded_diff_path(rel_path: str) -> bool:
    """Return True for lockfiles (`package-lock.json`, `Cargo.lock`, `go.sum`) and `vendor/`."""
    norm = rel_path.strip().lstrip("./").replace("\\", "/").lower()
    if not norm:
        return False
    basename = norm.rsplit("/", 1)[-1]
    if basename in EXCLUDED_LOCK_BASENAMES:
        return True
    if norm.startswith("vendor/") or "/vendor/" in norm:
        return True
    return False


def filter_commit_diff(raw_diff: str) -> str:
    """
    Filter unified diff text per commit to exclude lockfiles and `vendor/` while
    prioritizing source and build/config extensions.
    """
    if not raw_diff:
        return ""

    sections: list[list[str]] = []
    current: list[str] = []
    for line in raw_diff.splitlines():
        if line.startswith("diff --git "):
            if current:
                sections.append(current)
            current = [line]
        elif current:
            current.append(line)
    if current:
        sections.append(current)

    priority_sections: list[str] = []
    fallback_sections: list[str] = []

    for sec_lines in sections:
        rel_path = _extract_diff_file_path(sec_lines)
        if _is_excluded_diff_path(rel_path):
            continue
        low = rel_path.lower()
        sec_text = "\n".join(sec_lines)
        if low.endswith(PRIORITY_DIFF_EXTS):
            priority_sections.append(sec_text)
        elif not low.endswith(FALLBACK_SKIP_EXTS):
            fallback_sections.append(sec_text)

    if priority_sections:
        return "\n".join(priority_sections)
    return "\n".join(fallback_sections)


def parse_batched_git_show(stdout_text: str) -> dict[str, tuple[str, str]]:
    """Parse batched `git show --format=__FIX__%H%x1f%s` output into `{sha_lower: (subject, raw_diff)}`."""
    parsed: dict[str, tuple[str, str]] = {}
    current_sha: str | None = None
    current_subject = ""
    diff_lines: list[str] = []

    for line in stdout_text.splitlines():
        m = _COMMIT_HEADER_RE.match(line)
        if m:
            if current_sha is not None:
                parsed[current_sha] = (current_subject, "\n".join(diff_lines))
            current_sha = m.group(1).lower()
            current_subject = m.group(2).strip()
            diff_lines = []
        elif current_sha is not None:
            diff_lines.append(line)

    if current_sha is not None:
        parsed[current_sha] = (current_subject, "\n".join(diff_lines))

    return parsed


def _run_git_show_chunk(
    bare_dir: Path,
    shas: list[str],
    timeout_s: int,
) -> tuple[int, str, str]:
    """Execute one local non-interactive `git show` batch against a bare repository."""
    cmd = [
        "git",
        "-c",
        "credential.helper=",
        "-C",
        str(bare_dir),
        "show",
        "-m",
        "--first-parent",
        "--unified=3",
        "--no-renames",
        "--format=__FIX__%H%x1f%s",
        *shas,
    ]
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=False,
        timeout=timeout_s,
        env=_anonymous_git_env(),
        check=False,
    )
    stdout = proc.stdout.decode("utf-8", errors="replace")
    stderr = proc.stderr.decode("utf-8", errors="replace").strip()
    return proc.returncode, stdout, stderr


def _match_requested_shas(
    requested_shas: list[str],
    parsed: dict[str, tuple[str, str]],
) -> dict[str, tuple[str, str]]:
    """Map requested commit SHAs (full or abbreviated) to parsed `git show` results."""
    matched: dict[str, tuple[str, str]] = {}
    full_shas = list(parsed.keys())
    for req in requested_shas:
        req_low = req.lower()
        if req_low in parsed:
            matched[req] = parsed[req_low]
            continue
        pref_hits = [full for full in full_shas if full.startswith(req_low)]
        if len(pref_hits) == 1:
            matched[req] = parsed[pref_hits[0]]
    return matched


def fetch_commit_diffs_for_repo(
    repo_full_name: str,
    bare_dir: Path,
    shas: list[str],
    logger: logging.Logger,
    chunk_size: int = GIT_SHOW_CHUNK_SIZE,
    timeout_s: int = GIT_SHOW_TIMEOUT_S,
) -> dict[str, tuple[str, str]]:
    """Batch-fetch commit subjects and raw unified diffs from a local bare git clone."""
    unique_shas = sorted(set(shas))
    results: dict[str, tuple[str, str]] = {}

    for start in range(0, len(unique_shas), chunk_size):
        chunk = unique_shas[start : start + chunk_size]
        try:
            rc, stdout, stderr = _run_git_show_chunk(bare_dir, chunk, timeout_s)
        except subprocess.TimeoutExpired:
            logger.warning(
                "git show timed out after %ds for %s chunk (%d SHAs); falling back to per-SHA queries.",
                timeout_s,
                repo_full_name,
                len(chunk),
            )
            rc, stdout, stderr = -1, "", "timeout"

        if rc == 0:
            parsed = parse_batched_git_show(stdout)
            results.update(_match_requested_shas(chunk, parsed))
            continue

        if len(chunk) > 1:
            logger.warning(
                "git show batch failed for %s (rc=%d, err=%s); retrying %d SHAs individually.",
                repo_full_name,
                rc,
                stderr[:200],
                len(chunk),
            )
            for single_sha in chunk:
                try:
                    s_rc, s_out, s_err = _run_git_show_chunk(
                        bare_dir, [single_sha], timeout_s
                    )
                    if s_rc == 0:
                        parsed_one = parse_batched_git_show(s_out)
                        results.update(_match_requested_shas([single_sha], parsed_one))
                    else:
                        logger.warning(
                            "Single git show failed for %s@%s (rc=%d): %s",
                            repo_full_name,
                            single_sha[:12],
                            s_rc,
                            s_err[:200],
                        )
                except subprocess.TimeoutExpired:
                    logger.warning(
                        "Single git show timed out after %ds for %s@%s",
                        timeout_s,
                        repo_full_name,
                        single_sha[:12],
                    )
        else:
            logger.warning(
                "Single git show failed for %s@%s (rc=%d): %s",
                repo_full_name,
                chunk[0][:12],
                rc,
                stderr[:200],
            )

    return results


def _row_has_mechanism_flag(row: dict[str, Any], mech: str) -> bool:
    """Check multi-label presence for a mechanism using explicit binary flags with tag fallback."""
    fcol = MECHANISM_TO_FLAG_COL.get(mech)
    if fcol and fcol in row:
        return int(row.get(fcol) or 0) == 1
    tags = {t.strip() for t in str(row.get("mechanism_tags", "")).split(";") if t.strip()}
    return mech in tags


def _summarize_mechanism_group(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """
    Compute BOTH primary winner-take-all shares AND multi-label prevalence shares
    with Wilson 95% CIs over a list of classified PR rows.
    """
    n = len(rows)
    counts: dict[str, int] = {m: 0 for m in ALL_MECHANISMS}
    tag_counts: dict[str, int] = {m: 0 for m in ALL_MECHANISMS}
    basis_counts: dict[str, int] = {"diff_and_subject": 0, "subject_fallback": 0}
    tag_count_sum = 0
    ge2_tags = 0

    for row in rows:
        prim = row["mechanism_primary"]
        counts[prim] = counts.get(prim, 0) + 1
        for mech in ALL_MECHANISMS:
            if _row_has_mechanism_flag(row, mech):
                tag_counts[mech] = tag_counts.get(mech, 0) + 1
        tc = int(row.get("mechanism_tag_count") or 0)
        tag_count_sum += tc
        if tc >= 2:
            ge2_tags += 1
        basis = row.get("classification_basis", "")
        if basis in basis_counts:
            basis_counts[basis] += 1

    pcts: dict[str, float] = {}
    wilson_95: dict[str, list[float]] = {}
    tag_pcts: dict[str, float] = {}
    tag_wilson_95: dict[str, list[float]] = {}
    for mech in ALL_MECHANISMS:
        k = counts.get(mech, 0)
        pcts[mech] = round(100.0 * k / n, 2) if n > 0 else 0.0
        lo, hi = wilson_ci(k, n)
        wilson_95[mech] = [round(100.0 * lo, 2), round(100.0 * hi, 2)]

        tk = tag_counts.get(mech, 0)
        tag_pcts[mech] = round(100.0 * tk / n, 2) if n > 0 else 0.0
        t_lo, t_hi = wilson_ci(tk, n)
        tag_wilson_95[mech] = [round(100.0 * t_lo, 2), round(100.0 * t_hi, 2)]

    return {
        "n_prs": n,
        "mechanism_counts": counts,
        "mechanism_pcts": pcts,
        "mechanism_wilson_95_pct": wilson_95,
        "tag_presence_counts": tag_counts,
        "tag_presence_pcts": tag_pcts,
        "multilabel_prevalence_counts": dict(tag_counts),
        "multilabel_prevalence_pcts": dict(tag_pcts),
        "multilabel_wilson_95_pct": tag_wilson_95,
        "mean_mechanism_tag_count": round(tag_count_sum / n, 3) if n > 0 else 0.0,
        "multilabel_ge2_count": ge2_tags,
        "multilabel_ge2_pct": round(100.0 * ge2_tags / n, 2) if n > 0 else 0.0,
        "classification_basis_counts": basis_counts,
    }


def _compute_regime_contrast_family(
    rows: list[dict[str, Any]],
    scope_label: str,
    *,
    mode: str = "primary",
) -> list[dict[str, Any]]:
    """
    Compute Managed_OO (Java+C#) vs Compiled_Systems (Rust+Go) statistical contrasts
    for `Framework_DI_ORM_Config` and `Nullability_Option_Boundary` with BH-FDR,
    supporting `mode='primary'` (winner-take-all) or `mode='multilabel'` (prevalence).
    """
    managed_rows = [
        r for r in rows if LANGUAGE_TO_REGIME.get(r["repo_language"]) == "Managed_OO"
    ]
    compiled_rows = [
        r
        for r in rows
        if LANGUAGE_TO_REGIME.get(r["repo_language"]) == "Compiled_Systems"
    ]

    n1 = len(managed_rows)
    n2 = len(compiled_rows)
    entries: list[dict[str, Any]] = []
    z_pvals: list[float] = []
    fisher_pvals: list[float] = []

    for mech in CONTRAST_MECHANISMS:
        if mode == "multilabel":
            k1 = sum(1 for r in managed_rows if _row_has_mechanism_flag(r, mech))
            k2 = sum(1 for r in compiled_rows if _row_has_mechanism_flag(r, mech))
        else:
            k1 = sum(1 for r in managed_rows if r["mechanism_primary"] == mech)
            k2 = sum(1 for r in compiled_rows if r["mechanism_primary"] == mech)
        z_res = two_prop_z_test(k1, n1, k2, n2)
        f_p = fisher_exact_2x2(k1, n1, k2, n2)
        z_pvals.append(float(z_res["p_value"]))
        fisher_pvals.append(float(f_p))

        entries.append(
            {
                "scope": scope_label,
                "label_mode": mode,
                "mechanism": mech,
                "arm_1_regime": "Managed_OO",
                "arm_1_languages": ["Java", "C#"],
                "arm_2_regime": "Compiled_Systems",
                "arm_2_languages": ["Rust", "Go"],
                "two_prop_z_test": z_res,
                "fisher_exact_p_value": f_p,
            }
        )

    q_z = bh_fdr(z_pvals)
    q_fisher = bh_fdr(fisher_pvals)
    for idx, entry in enumerate(entries):
        entry["bh_fdr_q_z"] = q_z[idx]
        entry["bh_fdr_q_fisher"] = q_fisher[idx]

    return entries


def _compute_cohens_kappa_and_agreement(
    labels_a: Sequence[str],
    labels_b: Sequence[str],
    categories: Sequence[str],
) -> dict[str, Any]:
    """Compute exact multi-class observed agreement, expected chance agreement, and Cohen's kappa."""
    n = len(labels_a)
    if n == 0 or n != len(labels_b):
        return {
            "n_obs": 0,
            "n_agree": 0,
            "agreement_pct": 0.0,
            "expected_agreement_pct": 0.0,
            "cohens_kappa": 0.0,
            "confusion_matrix": {},
        }

    cats = list(categories)
    counts_a: dict[str, int] = {c: 0 for c in cats}
    counts_b: dict[str, int] = {c: 0 for c in cats}
    matrix: dict[str, dict[str, int]] = {c: {c2: 0 for c2 in cats} for c in cats}
    n_agree = 0

    for la, lb in zip(labels_a, labels_b):
        counts_a[la] = counts_a.get(la, 0) + 1
        counts_b[lb] = counts_b.get(lb, 0) + 1
        matrix.setdefault(la, {})[lb] = matrix.setdefault(la, {}).get(lb, 0) + 1
        if la == lb:
            n_agree += 1

    po = n_agree / n
    pe = sum((counts_a.get(c, 0) / n) * (counts_b.get(c, 0) / n) for c in cats)
    if 1.0 - pe > 1e-12:
        kappa = (po - pe) / (1.0 - pe)
    else:
        kappa = 1.0 if po >= 1.0 - 1e-12 else 0.0

    return {
        "n_obs": n,
        "n_agree": n_agree,
        "agreement_pct": round(100.0 * po, 2),
        "expected_agreement_pct": round(100.0 * pe, 2),
        "cohens_kappa": round(float(kappa), 4),
        "confusion_matrix": matrix,
    }


def _compute_rule_ablation_comparison(ledger_rows: list[dict[str, Any]]) -> dict[str, Any]:
    """
    Compare strict refined code patterns vs legacy broad baseline patterns across all diffs
    using multi-class Cohen's kappa, % agreement, and per-mechanism binary kappas.
    """
    ref_primary = [str(r["mechanism_primary"]) for r in ledger_rows]
    leg_primary = [str(r["legacy_mechanism_primary"]) for r in ledger_rows]
    overall_primary = _compute_cohens_kappa_and_agreement(
        leg_primary, ref_primary, ALL_MECHANISMS
    )

    per_mechanism_multilabel: dict[str, dict[str, Any]] = {}
    for mech in ALL_MECHANISMS:
        leg_bin = [
            "1" if mech in {t.strip() for t in str(r.get("legacy_mechanism_tags", "")).split(";") if t.strip()} else "0"
            for r in ledger_rows
        ]
        ref_bin = [
            "1" if _row_has_mechanism_flag(r, mech) else "0"
            for r in ledger_rows
        ]
        k_res = _compute_cohens_kappa_and_agreement(leg_bin, ref_bin, ("0", "1"))
        leg_k = sum(1 for v in leg_bin if v == "1")
        ref_k = sum(1 for v in ref_bin if v == "1")
        n = len(ledger_rows)
        per_mechanism_multilabel[mech] = {
            "legacy_presence_count": leg_k,
            "legacy_presence_pct": round(100.0 * leg_k / n, 2) if n else 0.0,
            "refined_presence_count": ref_k,
            "refined_presence_pct": round(100.0 * ref_k / n, 2) if n else 0.0,
            "delta_pp": round(100.0 * (ref_k - leg_k) / n, 2) if n else 0.0,
            "agreement_pct": k_res["agreement_pct"],
            "cohens_kappa": k_res["cohens_kappa"],
        }

    by_language: dict[str, Any] = {}
    for lang in sorted({str(r["repo_language"]) for r in ledger_rows}):
        sub = [r for r in ledger_rows if r["repo_language"] == lang]
        by_language[lang] = _compute_cohens_kappa_and_agreement(
            [str(r["legacy_mechanism_primary"]) for r in sub],
            [str(r["mechanism_primary"]) for r in sub],
            ALL_MECHANISMS,
        )

    return {
        "n_diffs_compared": len(ledger_rows),
        "primary_winner_take_all_agreement": overall_primary,
        "multilabel_per_mechanism_agreement": per_mechanism_multilabel,
        "primary_agreement_by_language": by_language,
    }


def _build_slice_summary(slice_rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate primary and multi-label summaries plus regime contrasts for one cohort slice."""
    lang_author_groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    lang_tier_author_groups: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    regime_author_groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    author_origins_seen: set[str] = set()

    for row in slice_rows:
        lang = row["repo_language"]
        regime = LANGUAGE_TO_REGIME.get(lang, "Other")
        tier = row["guardrail_tier"] or "Unknown"
        origin = row["author_origin"] or "unknown"
        author_origins_seen.add(origin)
        lang_author_groups[(lang, origin)].append(row)
        lang_tier_author_groups[(lang, tier, origin)].append(row)
        regime_author_groups[(regime, origin)].append(row)

    by_language_author_origin = [
        {
            "repo_language": lang,
            "regime": LANGUAGE_TO_REGIME.get(lang, "Other"),
            "author_origin": origin,
            **_summarize_mechanism_group(grp_rows),
        }
        for (lang, origin), grp_rows in sorted(lang_author_groups.items())
    ]

    by_regime_author_origin = [
        {
            "regime": regime,
            "author_origin": origin,
            **_summarize_mechanism_group(grp_rows),
        }
        for (regime, origin), grp_rows in sorted(regime_author_groups.items())
    ]

    by_language_guardrail_tier_author_origin = [
        {
            "repo_language": lang,
            "regime": LANGUAGE_TO_REGIME.get(lang, "Other"),
            "guardrail_tier": tier,
            "author_origin": origin,
            **_summarize_mechanism_group(grp_rows),
        }
        for (lang, tier, origin), grp_rows in sorted(lang_tier_author_groups.items())
    ]

    def _run_contrasts(mode: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        ov = _compute_regime_contrast_family(slice_rows, "all_authors", mode=mode)
        by_orig: list[dict[str, Any]] = []
        for origin in sorted(author_origins_seen):
            sub = [r for r in slice_rows if (r["author_origin"] or "unknown") == origin]
            by_orig.extend(
                _compute_regime_contrast_family(sub, f"author_origin={origin}", mode=mode)
            )
        if by_orig:
            joint_q_z = bh_fdr([float(e["two_prop_z_test"]["p_value"]) for e in by_orig])
            joint_q_fisher = bh_fdr([float(e["fisher_exact_p_value"]) for e in by_orig])
            for idx, entry in enumerate(by_orig):
                entry["bh_fdr_joint_by_origin_q_z"] = joint_q_z[idx]
                entry["bh_fdr_joint_by_origin_q_fisher"] = joint_q_fisher[idx]
        return ov, by_orig

    overall_contrasts, by_origin_contrasts = _run_contrasts("primary")
    overall_ml_contrasts, by_origin_ml_contrasts = _run_contrasts("multilabel")

    return {
        "overall_summary": _summarize_mechanism_group(slice_rows),
        "by_language_author_origin": by_language_author_origin,
        "by_regime_author_origin": by_regime_author_origin,
        "by_language_guardrail_tier_author_origin": by_language_guardrail_tier_author_origin,
        "regime_contrasts": {
            "overall": overall_contrasts,
            "by_author_origin": by_origin_contrasts,
            "overall_multilabel": overall_ml_contrasts,
            "by_author_origin_multilabel": by_origin_ml_contrasts,
        },
    }


def _build_summary_payload(
    ledger_rows: list[dict[str, Any]],
    metadata: dict[str, Any],
) -> dict[str, Any]:
    """Aggregate classified PR rows across All, Excl hmislk/hmis, and Clean src>0_NoBot slices."""
    all_slice = _build_slice_summary(ledger_rows)
    excl_hmis_rows = [
        r for r in ledger_rows if r["repo_full_name"].strip().lower() != "hmislk/hmis"
    ]
    clean_nobot_rows = [
        r for r in ledger_rows if int(r.get("is_bot_or_non_prod") or 0) == 0
    ]
    clean_nobot_excl_hmis_rows = [
        r for r in clean_nobot_rows if r["repo_full_name"].strip().lower() != "hmislk/hmis"
    ]

    return {
        "metadata": metadata,
        "overall_summary": all_slice["overall_summary"],
        "by_language_author_origin": all_slice["by_language_author_origin"],
        "by_regime_author_origin": all_slice["by_regime_author_origin"],
        "by_language_guardrail_tier_author_origin": all_slice["by_language_guardrail_tier_author_origin"],
        "regime_contrasts": all_slice["regime_contrasts"],
        "slices": {
            "all": all_slice,
            "excl_hmislk_hmis": _build_slice_summary(excl_hmis_rows),
            "clean_src_gt0_nobot": _build_slice_summary(clean_nobot_rows),
            "clean_src_gt0_nobot_excl_hmis": _build_slice_summary(clean_nobot_excl_hmis_rows),
        },
        "rule_ablation_comparison": _compute_rule_ablation_comparison(ledger_rows),
    }


def _select_validation_audit_sample(
    audit_candidates: list[dict[str, Any]],
    per_lang: int = VALIDATION_SAMPLE_PER_LANG,
) -> list[dict[str, Any]]:
    """
    Build a SHA-256 deterministic repo-balanced stratified validation sample
    (`per_lang = 40` per target language, `N = 160` total) with empty `manual_label`
    ready for human annotation (zero synthetic labels per Rule 9).
    """
    sampled: list[dict[str, Any]] = []
    sample_idx = 0

    for lang in TARGET_LANGUAGES:
        clean_pool = [
            r
            for r in audit_candidates
            if r["repo_language"] == lang
            and int(r.get("is_bot_or_non_prod") or 0) == 0
            and int(r.get("diff_lines_scanned") or 0) > 0
        ]
        fallback_pool = [
            r
            for r in audit_candidates
            if r["repo_language"] == lang
            and not (
                int(r.get("is_bot_or_non_prod") or 0) == 0
                and int(r.get("diff_lines_scanned") or 0) > 0
            )
        ]

        def _round_robin_pick(pool: list[dict[str, Any]], cap: int) -> list[dict[str, Any]]:
            by_repo: dict[str, list[dict[str, Any]]] = defaultdict(list)
            for item in pool:
                rlow = item["repo_full_name"].strip().lower()
                by_repo[rlow].append(item)

            for rlow in by_repo:
                by_repo[rlow].sort(
                    key=lambda it: (
                        hashlib.sha256(
                            f"m03_audit_pr|{rlow}|{it['pr_number']}|{it['fix_sha']}".encode("utf-8")
                        ).hexdigest(),
                        int(float(it.get("pr_number") or 0)),
                    )
                )

            ordered_repos = sorted(
                by_repo.keys(),
                key=lambda rlow: (
                    hashlib.sha256(f"m03_audit_repo|{lang}|{rlow}".encode("utf-8")).hexdigest(),
                    rlow,
                ),
            )
            picked: list[dict[str, Any]] = []
            round_i = 0
            while len(picked) < cap:
                added = False
                for rlow in ordered_repos:
                    bucket = by_repo[rlow]
                    if round_i < len(bucket):
                        picked.append(bucket[round_i])
                        added = True
                        if len(picked) >= cap:
                            break
                if not added:
                    break
                round_i += 1
            return picked

        chosen = _round_robin_pick(clean_pool, per_lang)
        if len(chosen) < per_lang and fallback_pool:
            chosen.extend(_round_robin_pick(fallback_pool, per_lang - len(chosen)))

        chosen.sort(key=lambda r: (r["repo_full_name"].lower(), int(float(r.get("pr_number") or 0))))
        for item in chosen:
            sample_idx += 1
            sampled.append(
                {
                    "sample_id": f"M03-VAL-{sample_idx:03d}",
                    "repo_full_name": item["repo_full_name"],
                    "pr_number": item["pr_number"],
                    "pr_url": item["pr_url"],
                    "repo_language": item["repo_language"],
                    "language_regime": LANGUAGE_TO_REGIME.get(item["repo_language"], "Other"),
                    "author_origin": item["author_origin"],
                    "agent_name": item["agent_name"],
                    "guardrail_tier": item["guardrail_tier"],
                    "merge_commit_sha": item["merge_commit_sha"],
                    "fix_sha": item["fix_sha"],
                    "src_files_count": item["src_files_count"],
                    "diff_lines_scanned": item["diff_lines_scanned"],
                    "fix_subject": item["fix_subject"],
                    "diff_excerpt": item["diff_excerpt"],
                    "refined_mechanism_primary": item["mechanism_primary"],
                    "refined_mechanism_tags": item["mechanism_tags"],
                    "refined_matched_tokens": item["matched_tokens"],
                    "legacy_mechanism_primary": item["legacy_mechanism_primary"],
                    "legacy_mechanism_tags": item["legacy_mechanism_tags"],
                    "legacy_matched_tokens": item["legacy_matched_tokens"],
                    "refined_vs_legacy_agree": 1
                    if item["mechanism_primary"] == item["legacy_mechanism_primary"]
                    else 0,
                    "flag_framework_di_orm": item["flag_framework_di_orm"],
                    "flag_concurrency_async": item["flag_concurrency_async"],
                    "flag_nullability": item["flag_nullability"],
                    "flag_boundary_import": item["flag_boundary_import"],
                    "flag_pure_domain_only": item["flag_pure_domain_only"],
                    "mechanism_tag_count": item["mechanism_tag_count"],
                    "manual_label": "",
                }
            )

    return sampled


def run_m03(
    paths: PolyglotPathConfig | None = None,
    chunk_size: int = GIT_SHOW_CHUNK_SIZE,
    timeout_s: int = GIT_SHOW_TIMEOUT_S,
) -> dict[str, Any]:
    """Run G-04 bugfix unified-diff mechanism mining and export ledger, audit sample, and summary artifacts."""
    cfg = paths or get_polyglot_paths()
    cfg.ensure_dirs()

    logger, ts_log_path = setup_verbose_logger(
        "m03_bugfix_diff_mechanism_miner",
        cfg.logs_dir,
        cumulative_filename="polyglot_execution.log",
    )
    logger.info("Starting m03_bugfix_diff_mechanism_miner (polyglot_root=%s)", cfg.polyglot_root)

    input_csv = cfg.tables_dir / "polyglot_szz_pr_ledger.csv"
    if not input_csv.exists():
        logger.error("Required SZZ input ledger missing: %s", input_csv)
        raise FileNotFoundError(f"Required SZZ input ledger not found: {input_csv}")

    input_sha256 = compute_sha256(input_csv)
    input_size = input_csv.stat().st_size
    logger.info(
        "Reading input ledger %s (size=%d bytes, sha256=%s)",
        input_csv,
        input_size,
        input_sha256,
    )

    total_rows = 0
    skipped_empty_fix_sha = 0
    target_rows: list[dict[str, str]] = []

    with input_csv.open("r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            total_rows += 1
            if _as_int_flag(row.get("uncensored_30d")) != 1:
                continue
            if _as_int_flag(row.get("szz_bugfix_30d")) != 1:
                continue
            lang = (row.get("repo_language") or "").strip()
            if lang not in TARGET_LANGUAGES:
                continue
            fix_sha = _resolve_fix_sha(row)
            if not fix_sha:
                skipped_empty_fix_sha += 1
                continue
            row_copy = dict(row)
            row_copy["_resolved_fix_sha"] = fix_sha
            target_rows.append(row_copy)

    logger.info(
        "Input rows=%d | Filtered target SZZ bugfix rows (uncensored_30d=1, szz_bugfix_30d=1, target_lang, non-empty fix_sha)=%d | Skipped empty fix_sha=%d",
        total_rows,
        len(target_rows),
        skipped_empty_fix_sha,
    )

    repo_to_shas: dict[str, set[str]] = defaultdict(set)
    for row in target_rows:
        repo_to_shas[(row.get("repo_full_name") or "").strip()].add(
            row["_resolved_fix_sha"]
        )

    logger.info(
        "Grouped %d unique fix SHAs across %d target repositories.",
        sum(len(s) for s in repo_to_shas.values()),
        len(repo_to_shas),
    )

    commit_classifications: dict[tuple[str, str], dict[str, Any]] = {}
    missing_bare_repos: list[str] = []
    commits_resolved = 0
    commits_unresolved = 0

    repo_lang_map: dict[str, str] = {}
    for row in target_rows:
        rname = (row.get("repo_full_name") or "").strip()
        if rname and rname not in repo_lang_map:
            repo_lang_map[rname] = (row.get("repo_language") or "").strip()

    for repo_full_name in sorted(repo_to_shas):
        shas = sorted(repo_to_shas[repo_full_name])
        bare_dir = resolve_tier2_bare_dir(repo_full_name, cfg)
        if bare_dir is None:
            logger.warning(
                "Missing Tier-2 bare git clone for %s (%d fix SHAs skipped).",
                repo_full_name,
                len(shas),
            )
            missing_bare_repos.append(repo_full_name)
            commits_unresolved += len(shas)
            continue

        logger.info(
            "Inspecting %d unique fix commits in %s (%s)",
            len(shas),
            repo_full_name,
            bare_dir,
        )
        raw_commits = fetch_commit_diffs_for_repo(
            repo_full_name=repo_full_name,
            bare_dir=bare_dir,
            shas=shas,
            logger=logger,
            chunk_size=chunk_size,
            timeout_s=timeout_s,
        )

        repo_lang = repo_lang_map.get(repo_full_name, "")
        for sha in shas:
            if sha not in raw_commits:
                commits_unresolved += 1
                continue
            subject, raw_diff = raw_commits[sha]
            filtered_diff = filter_commit_diff(raw_diff)
            cls_refined = classify_bugfix_diff_refined(filtered_diff, subject, repo_lang)
            cls_legacy = classify_bugfix_diff(filtered_diff, subject, repo_lang)
            clean_subject = re.sub(r"[\r\n\t]+", " ", subject).strip()
            commit_classifications[(repo_full_name, sha)] = {
                "fix_subject": clean_subject,
                **cls_refined,
                "legacy_mechanism_primary": cls_legacy["mechanism_primary"],
                "legacy_mechanism_tags": cls_legacy["mechanism_tags"],
                "legacy_matched_tokens": cls_legacy["matched_tokens"],
                "diff_excerpt": _build_diff_excerpt(filtered_diff),
            }
            commits_resolved += 1

    logger.info(
        "Commit diff extraction complete: resolved=%d, unresolved=%d, missing_bare_repos=%d",
        commits_resolved,
        commits_unresolved,
        len(missing_bare_repos),
    )

    ledger_rows: list[dict[str, Any]] = []
    audit_candidates: list[dict[str, Any]] = []
    pr_rows_unresolved = 0
    bot_rows_count = 0
    src0_rows_count = 0
    non_prod_diff0_count = 0

    for row in target_rows:
        repo_full_name = (row.get("repo_full_name") or "").strip()
        fix_sha = row["_resolved_fix_sha"]
        cls = commit_classifications.get((repo_full_name, fix_sha))
        if cls is None:
            pr_rows_unresolved += 1
            continue

        pr_num = (row.get("pr_number") or "").strip()
        pr_url = (row.get("pr_url") or "").strip()
        if not pr_url and repo_full_name and pr_num:
            pr_url = f"https://github.com/{repo_full_name}/pull/{pr_num}"

        agent_name = (row.get("agent_name") or "").strip()
        src_files_cnt = _as_int_count(row.get("src_files_count"), 0)
        diff_lines = int(cls["diff_lines_scanned"])
        is_bot = _is_bot_agent(agent_name, row.get("is_bot_baseline"))
        is_non_app_docs = repo_full_name.lower() in NON_APPLICATION_DOCS_REPOS
        if is_bot:
            bot_rows_count += 1
        if src_files_cnt <= 0:
            src0_rows_count += 1
        if diff_lines <= 0 or is_non_app_docs:
            non_prod_diff0_count += 1
        is_bot_or_non_prod = (
            1
            if (is_bot or is_non_app_docs or src_files_cnt <= 0 or diff_lines <= 0)
            else 0
        )

        ledger_row = {
            "repo_full_name": repo_full_name,
            "pr_number": pr_num,
            "pr_url": pr_url,
            "repo_language": (row.get("repo_language") or "").strip(),
            "primary_build_language": (row.get("primary_build_language") or "").strip(),
            "pr_touches_target_lang": (row.get("pr_touches_target_lang") or "").strip(),
            "author_origin": (row.get("author_origin") or "").strip(),
            "guardrail_tier": (row.get("guardrail_tier") or "").strip(),
            "merge_commit_sha": (row.get("merge_commit_sha") or "").strip(),
            "fix_sha": fix_sha,
            "fix_subject": cls["fix_subject"],
            "mechanism_primary": cls["mechanism_primary"],
            "mechanism_tags": cls["mechanism_tags"],
            "matched_tokens": cls["matched_tokens"],
            "classification_basis": cls["classification_basis"],
            "diff_lines_scanned": diff_lines,
            "flag_framework_di_orm": cls["flag_framework_di_orm"],
            "flag_concurrency_async": cls["flag_concurrency_async"],
            "flag_nullability": cls["flag_nullability"],
            "flag_boundary_import": cls["flag_boundary_import"],
            "flag_pure_domain_only": cls["flag_pure_domain_only"],
            "mechanism_tag_count": cls["mechanism_tag_count"],
            "legacy_mechanism_primary": cls["legacy_mechanism_primary"],
            "legacy_mechanism_tags": cls["legacy_mechanism_tags"],
            "agent_name": agent_name,
            "src_files_count": src_files_cnt,
            "is_bot_or_non_prod": is_bot_or_non_prod,
        }
        ledger_rows.append(ledger_row)
        audit_candidates.append(
            {
                **ledger_row,
                "legacy_matched_tokens": cls["legacy_matched_tokens"],
                "diff_excerpt": cls["diff_excerpt"],
            }
        )

    for sample_idx, sample_row in enumerate(ledger_rows[:5], start=1):
        logger.info(
            "Sample classified PR #%d: %s#%s lang=%s origin=%s fix=%s -> refined=%s (legacy=%s, tags=%d, clean_flag=%d) tokens=[%s]",
            sample_idx,
            sample_row["repo_full_name"],
            sample_row["pr_number"],
            sample_row["repo_language"],
            sample_row["author_origin"],
            sample_row["fix_sha"][:10],
            sample_row["mechanism_primary"],
            sample_row["legacy_mechanism_primary"],
            sample_row["mechanism_tag_count"],
            1 - sample_row["is_bot_or_non_prod"],
            sample_row["matched_tokens"],
        )

    out_csv = cfg.tables_dir / "polyglot_bugfix_mechanisms_ledger.csv"
    write_csv_strict(out_csv, LEDGER_COLUMNS, ledger_rows)
    out_csv_sha256 = compute_sha256(out_csv)

    audit_sample_rows = _select_validation_audit_sample(
        audit_candidates, per_lang=VALIDATION_SAMPLE_PER_LANG
    )
    out_audit_csv = cfg.tables_dir / "polyglot_m03_validation_audit_sample.csv"
    write_csv_strict(out_audit_csv, VALIDATION_SAMPLE_COLUMNS, audit_sample_rows)
    out_audit_sha256 = compute_sha256(out_audit_csv)

    clean_rows_count = sum(1 for r in ledger_rows if int(r["is_bot_or_non_prod"]) == 0)
    excl_hmis_count = sum(
        1 for r in ledger_rows if r["repo_full_name"].strip().lower() != "hmislk/hmis"
    )

    metadata = {
        "input_ledger_path": str(input_csv),
        "input_ledger_sha256": input_sha256,
        "total_input_rows": total_rows,
        "filtered_szz_bugfix_rows": len(target_rows),
        "skipped_empty_fix_sha": skipped_empty_fix_sha,
        "unique_repos_targeted": len(repo_to_shas),
        "unique_fix_commits_targeted": sum(len(s) for s in repo_to_shas.values()),
        "missing_bare_repos": missing_bare_repos,
        "commits_resolved": commits_resolved,
        "commits_unresolved": commits_unresolved,
        "classified_pr_rows": len(ledger_rows),
        "pr_rows_unresolved": pr_rows_unresolved,
        "bot_agent_rows": bot_rows_count,
        "src_files_zero_rows": src0_rows_count,
        "non_prod_diff_zero_rows": non_prod_diff0_count,
        "clean_src_gt0_nobot_rows": clean_rows_count,
        "excl_hmislk_hmis_rows": excl_hmis_count,
        "validation_audit_sample_rows": len(audit_sample_rows),
        "mechanisms": list(ALL_MECHANISMS),
        "contrast_mechanisms": list(CONTRAST_MECHANISMS),
        "output_ledger_csv": str(out_csv),
        "output_ledger_sha256": out_csv_sha256,
        "output_validation_audit_csv": str(out_audit_csv),
        "output_validation_audit_sha256": out_audit_sha256,
        "log_path": str(ts_log_path),
    }

    summary = _build_summary_payload(ledger_rows, metadata)
    summary["attrition_conservation"] = {
        "szz_pr_to_target_bugfix_cohort": make_attrition_record(
            "m03_szz_bugfix_cohort",
            metadata["total_input_rows"],
            metadata["filtered_szz_bugfix_rows"],
            "Uncensored-30d SZZ PRs filtered to target-language 30-day bugfix-positive PRs with valid SHA.",
        ),
        "bugfix_diff_classification": make_attrition_record(
            "m03_bugfix_diff_classification",
            metadata["filtered_szz_bugfix_rows"],
            metadata["classified_pr_rows"],
            "Filtered target-language 30-day bugfix PRs resolved into classified failure mechanisms (100% G-04 coverage).",
        ),
        "clean_src_gt0_nobot_slice": make_attrition_record(
            "m03_clean_src_gt0_nobot_slice",
            metadata["classified_pr_rows"],
            clean_rows_count,
            "Classified target bugfix PRs excluding [bot] accounts, src_files_count==0, and non-prod diff_lines_scanned==0.",
        ),
        "validation_audit_sample": make_attrition_record(
            "m03_validation_audit_sample",
            metadata["classified_pr_rows"],
            len(audit_sample_rows),
            "Deterministic SHA-256 repo-balanced stratified validation sample (40 per target language, empty manual_label).",
        ),
    }

    out_json = cfg.results_dir / "polyglot_bugfix_mechanisms_summary.json"
    out_json.parent.mkdir(parents=True, exist_ok=True)
    with out_json.open("w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, allow_nan=False)
    out_json_sha256 = compute_sha256(out_json)

    ablation = summary["rule_ablation_comparison"]["primary_winner_take_all_agreement"]
    logger.info(
        "Rule-ablation agreement (Legacy vs Refined, N=%d): agreement=%.2f%% (%d/%d), Cohen's kappa=%.4f",
        ablation["n_obs"],
        ablation["agreement_pct"],
        ablation["n_agree"],
        ablation["n_obs"],
        ablation["cohens_kappa"],
    )
    logger.info(
        "Mechanism counts (Refined All) by (repo_language, author_origin): %s",
        json.dumps(
            [
                {
                    "lang": r["repo_language"],
                    "origin": r["author_origin"],
                    "n": r["n_prs"],
                    "primary_pcts": r["mechanism_pcts"],
                    "multilabel_pcts": r["multilabel_prevalence_pcts"],
                }
                for r in summary["by_language_author_origin"]
            ]
        ),
    )
    logger.info(
        "Clean src>0_NoBot slice: N=%d/%d (bots=%d, src0=%d, diff0=%d)",
        clean_rows_count,
        len(ledger_rows),
        bot_rows_count,
        src0_rows_count,
        non_prod_diff0_count,
    )
    logger.info(
        "Regime contrasts (Managed_OO vs Compiled_Systems, Primary & Multilabel): primary=%s | multilabel=%s",
        json.dumps(summary["regime_contrasts"]["overall"]),
        json.dumps(summary["regime_contrasts"]["overall_multilabel"]),
    )
    logger.info(
        "Exported ledger CSV: %s (rows=%d, bytes=%d, sha256=%s)",
        out_csv,
        len(ledger_rows),
        out_csv.stat().st_size,
        out_csv_sha256,
    )
    logger.info(
        "Exported validation audit sample CSV: %s (rows=%d, bytes=%d, sha256=%s)",
        out_audit_csv,
        len(audit_sample_rows),
        out_audit_csv.stat().st_size,
        out_audit_sha256,
    )
    logger.info(
        "Exported summary JSON: %s (bytes=%d, sha256=%s)",
        out_json,
        out_json.stat().st_size,
        out_json_sha256,
    )

    return summary


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for G-04 bugfix unified-diff mechanism mining."""
    parser = argparse.ArgumentParser(
        description="G-04: Mine and classify unified-diff bugfix mechanisms for paired polyglot SZZ PRs."
    )
    parser.add_argument(
        "--chunk-size",
        type=int,
        default=GIT_SHOW_CHUNK_SIZE,
        help="Commit SHAs per local `git show` invocation (default: 30).",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=GIT_SHOW_TIMEOUT_S,
        help="Timeout in seconds per `git show` invocation (default: 120).",
    )
    args = parser.parse_args(argv)
    run_m03(chunk_size=max(1, args.chunk_size), timeout_s=max(10, args.timeout))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
