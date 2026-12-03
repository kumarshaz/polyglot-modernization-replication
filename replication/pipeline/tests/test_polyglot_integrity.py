#!/usr/bin/env python3
"""
Empirical Integrity, Rule 9 AST Zero-Fabrication, Rule 0 YAML Frontmatter,
SZZ Censoring Monotonicity, and G-01..G-05 Threshold Verifier for Track 2
(`polyglot-modernization`).

Usage:
  pytest tests/test_polyglot_integrity.py
  python tests/test_polyglot_integrity.py
"""

from __future__ import annotations

import ast
import csv
import json
import math
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Sequence

_POLYGLOT_ROOT = Path(__file__).resolve().parents[1]
if str(_POLYGLOT_ROOT) in sys.path:
    sys.path.remove(str(_POLYGLOT_ROOT))
sys.path.insert(0, str(_POLYGLOT_ROOT))

from config.paths import (  # noqa: E402
    PolyglotPathConfig,
    get_polyglot_paths,
    resolve_tier2_bare_dir,
)
from src.utils.stats_helpers import (  # noqa: E402
    compute_sha256,
    setup_verbose_logger,
)

# BEGIN_FORBIDDEN_MARKER_DEFS
_TOK_RAN = "ran" + "dom"
_TOK_NP = "num" + "py"
_TOK_NP_RAN = _TOK_NP + "." + _TOK_RAN
_TOK_FK = "fa" + "ker"
_TOK_MK = "mo" + "ck"
_TOK_UT = "unit" + "test"
_TOK_UT_MK = _TOK_UT + "." + _TOK_MK
_TOK_MM = "magic" + _TOK_MK
_TOK_AM = "async" + _TOK_MK
_BAD_CONST_A = 48.0 / 10.0
_BAD_CONST_B = 22.0 / 1000.0
# END_FORBIDDEN_MARKER_DEFS

_REQUIRED_YAML_KEYS = (
    "title:",
    "intent:",
    "type:",
    "status:",
    "skills_applied:",
    "last_updated:",
)

_EXPECTED_TABLES = (
    "tier2_polyglot_repo_roster.csv",
    "polyglot_compiler_shields_ledger.csv",
    "polyglot_szz_pr_ledger.csv",
    "polyglot_bugfix_mechanisms_ledger.csv",
    "polyglot_test_quality_szz_ledger.csv",
    "polyglot_forcepush_agenticflict_ledger.csv",
    "polyglot_mh_and_power_summary.csv",
    "polyglot_fixed_effects_regression_log.csv",
    "polyglot_sensitivity_leave_one_out.csv",
    "polyglot_shield_component_cox_log.csv",
    "polyglot_other_java_blame_sensitivity_ledger.csv",
    "polyglot_verified_case_studies.csv",
)

_HEX_SHA_RE = re.compile(r"^[0-9a-fA-F]{7,40}$")
_BAD_CSV_TOKENS = frozenset(
    {"nan", "inf", "-inf", "+inf", "infinity", "-infinity", "+infinity"}
)


def _to_int(val: Any, default: int | None = None) -> int | None:
    if val is None:
        return default
    s = str(val).strip()
    if s == "":
        return default
    try:
        return int(float(s))
    except ValueError:
        return default


def _to_float(val: Any) -> float | None:
    if val is None:
        return None
    s = str(val).strip()
    if s == "":
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _is_truthy(val: Any) -> bool:
    if isinstance(val, bool):
        return val
    return str(val or "").strip().lower() in {"1", "true", "yes", "y"}


def _pick_col(row: dict[str, Any], candidates: Sequence[str]) -> str:
    for col in candidates:
        if col in row and str(row[col]).strip() != "":
            return str(row[col]).strip()
    return ""


def _marker_def_line_bounds(self_file: Path) -> tuple[int, int]:
    """Return 1-based inclusive (start, end) lines of forbidden-marker definitions."""
    lines = self_file.read_text(encoding="utf-8", errors="ignore").splitlines()
    start_ln = 0
    end_ln = 0
    for idx, line in enumerate(lines, start=1):
        if "# BEGIN_FORBIDDEN_MARKER_DEFS" in line and start_ln == 0:
            start_ln = idx
        elif "# END_FORBIDDEN_MARKER_DEFS" in line and start_ln > 0:
            end_ln = idx
            break
    return start_ln, end_ln


class PolyglotIntegrityRunner:
    """Executes Rule 9, Rule 0, Rule 6, SZZ invariants, and G-01..G-05 checks."""

    def __init__(self, paths: PolyglotPathConfig | None = None) -> None:
        self.paths = paths or get_polyglot_paths()
        self.paths.ensure_dirs()
        self.logger, self.log_path = setup_verbose_logger(
            "test_polyglot_integrity",
            self.paths.logs_dir,
            cumulative_filename="polyglot_execution.log",
        )
        self.total_checks = 0
        self.passed_checks = 0
        self.failed_checks = 0
        self.discrepancies: list[tuple[str, str]] = []

    def record(self, name: str, condition: bool, details: str = "") -> None:
        self.total_checks += 1
        if condition:
            self.passed_checks += 1
            self.logger.info("[PASS] %s | %s", name, details)
        else:
            self.failed_checks += 1
            self.logger.error("[FAIL] %s | %s", name, details)
            self.discrepancies.append((name, details))

    @staticmethod
    def _find_nan_or_inf(obj: Any, trail: str = "root") -> str | None:
        if isinstance(obj, float):
            if math.isnan(obj) or math.isinf(obj):
                return f"{trail}={obj}"
        elif isinstance(obj, dict):
            for k, v in obj.items():
                bad = PolyglotIntegrityRunner._find_nan_or_inf(v, f"{trail}.{k}")
                if bad:
                    return bad
        elif isinstance(obj, list):
            for idx, v in enumerate(obj):
                bad = PolyglotIntegrityRunner._find_nan_or_inf(v, f"{trail}[{idx}]")
                if bad:
                    return bad
        return None

    @staticmethod
    def _load_json_strict(path: Path) -> tuple[Any | None, str | None]:
        if not path.exists():
            return None, "missing"
        bad_const: list[str] = []

        def _reject_const(token: str) -> float:
            bad_const.append(token)
            return float("nan")

        try:
            text = path.read_text(encoding="utf-8")
            obj = json.loads(text, parse_constant=_reject_const)
        except Exception as exc:
            return None, f"json_error={exc}"
        if bad_const:
            return obj, f"invalid_json_constants={bad_const[:3]}"
        bad_float = PolyglotIntegrityRunner._find_nan_or_inf(obj)
        return obj, bad_float

    @staticmethod
    def _read_csv_rows(path: Path) -> tuple[list[str], list[dict[str, str]]]:
        with path.open("r", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            fields = list(reader.fieldnames or [])
            rows = [dict(r) for r in reader]
        return fields, rows

    # ------------------------------------------------------------------
    # CHECK GROUP 1: RULE 9 STATIC AST ZERO-FABRICATION SCANNER
    # ------------------------------------------------------------------
    def run_group1_ast_zero_fabrication(self) -> None:
        self.logger.info("\n>>> CHECK GROUP 1: RULE 9 STATIC AST ZERO-FABRICATION SCANNER <<<")
        root = self.paths.polyglot_root
        self_file = Path(__file__).resolve()
        def_start, def_end = _marker_def_line_bounds(self_file)

        py_files: list[Path] = []
        for sub in ("config", "src", "tests"):
            sub_dir = root / sub
            if sub_dir.exists():
                py_files.extend(
                    p
                    for p in sorted(sub_dir.rglob("*.py"))
                    if "__pycache__" not in p.parts and ".venv" not in p.parts
                )

        self.record(
            "Group1 Python Source Inventory Non-Empty (config + src + tests)",
            len(py_files) > 0,
            f"Scanned {len(py_files)} Python files under {root}",
        )

        marker_keys = (
            _TOK_RAN,
            _TOK_NP_RAN,
            _TOK_FK,
            _TOK_MK,
            _TOK_UT_MK,
            f"hardcoded_{_BAD_CONST_A}",
            f"hardcoded_{_BAD_CONST_B}",
        )
        violations: dict[str, list[str]] = {k: [] for k in marker_keys}
        syntax_errors: list[str] = []

        for fp in py_files:
            rel = fp.relative_to(root).as_posix()
            text = fp.read_text(encoding="utf-8", errors="ignore")
            try:
                tree = ast.parse(text, filename=rel)
            except SyntaxError as exc:
                syntax_errors.append(f"{rel}: {exc}")
                continue

            is_self = fp.resolve() == self_file
            for node in ast.walk(tree):
                ln = getattr(node, "lineno", 0)
                if is_self and def_start <= ln <= def_end:
                    continue

                if isinstance(node, ast.Import):
                    for alias in node.names:
                        nm = alias.name.lower()
                        if nm == _TOK_RAN or nm.startswith(f"{_TOK_RAN}."):
                            violations[_TOK_RAN].append(f"{rel}:L{ln}")
                        if nm == _TOK_NP_RAN or nm.startswith(f"{_TOK_NP_RAN}."):
                            violations[_TOK_NP_RAN].append(f"{rel}:L{ln}")
                        if nm == _TOK_FK or nm.startswith(f"{_TOK_FK}."):
                            violations[_TOK_FK].append(f"{rel}:L{ln}")
                        if nm == _TOK_MK or nm.startswith(f"{_TOK_MK}."):
                            violations[_TOK_MK].append(f"{rel}:L{ln}")
                        if nm == _TOK_UT_MK or nm.startswith(f"{_TOK_UT_MK}."):
                            violations[_TOK_UT_MK].append(f"{rel}:L{ln}")

                elif isinstance(node, ast.ImportFrom):
                    mod = (node.module or "").lower()
                    imported = {a.name.lower() for a in node.names}
                    if mod == _TOK_RAN or mod.startswith(f"{_TOK_RAN}."):
                        violations[_TOK_RAN].append(f"{rel}:L{ln}")
                    if mod == _TOK_NP_RAN or mod.startswith(f"{_TOK_NP_RAN}."):
                        violations[_TOK_NP_RAN].append(f"{rel}:L{ln}")
                    if mod == _TOK_NP and _TOK_RAN in imported:
                        violations[_TOK_NP_RAN].append(f"{rel}:L{ln}")
                    if mod == _TOK_FK or mod.startswith(f"{_TOK_FK}."):
                        violations[_TOK_FK].append(f"{rel}:L{ln}")
                    if mod == _TOK_MK or mod.startswith(f"{_TOK_MK}."):
                        violations[_TOK_MK].append(f"{rel}:L{ln}")
                    if mod == _TOK_UT_MK or mod.startswith(f"{_TOK_UT_MK}."):
                        violations[_TOK_UT_MK].append(f"{rel}:L{ln}")
                    if mod == _TOK_UT and _TOK_MK in imported:
                        violations[_TOK_UT_MK].append(f"{rel}:L{ln}")

                elif isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
                    vid = node.value.id.lower()
                    attr = node.attr.lower()
                    if vid == _TOK_RAN:
                        violations[_TOK_RAN].append(f"{rel}:L{ln}")
                    elif vid in ("np", _TOK_NP) and attr == _TOK_RAN:
                        violations[_TOK_NP_RAN].append(f"{rel}:L{ln}")
                    elif vid == _TOK_FK:
                        violations[_TOK_FK].append(f"{rel}:L{ln}")
                    elif vid in (_TOK_MK, _TOK_MM, _TOK_AM):
                        violations[_TOK_MK].append(f"{rel}:L{ln}")

                elif isinstance(node, ast.Call):
                    if isinstance(node.func, ast.Name):
                        fid = node.func.id.lower()
                        if fid == _TOK_FK:
                            violations[_TOK_FK].append(f"{rel}:L{ln}")
                        elif fid in (_TOK_MK, _TOK_MM, _TOK_AM):
                            violations[_TOK_MK].append(f"{rel}:L{ln}")

                elif isinstance(node, ast.Constant) and isinstance(node.value, float):
                    if node.value == _BAD_CONST_A:
                        violations[f"hardcoded_{_BAD_CONST_A}"].append(f"{rel}:L{ln}")
                    elif node.value == _BAD_CONST_B:
                        violations[f"hardcoded_{_BAD_CONST_B}"].append(f"{rel}:L{ln}")

        self.record(
            "Group1 Static AST Syntax Parse Clean (config + src + tests)",
            len(syntax_errors) == 0,
            f"Files={len(py_files)} | Errors={syntax_errors}",
        )
        for m_key in marker_keys:
            hits = sorted(set(violations[m_key]))
            self.record(
                f"Group1 Zero Forbidden AST Marker [{m_key}]",
                len(hits) == 0,
                f"Violations={hits}",
            )

    # ------------------------------------------------------------------
    # CHECK GROUP 2: RULE 0 MANDATORY YAML FRONTMATTER
    # ------------------------------------------------------------------
    def run_group2_yaml_frontmatter(self) -> None:
        self.logger.info("\n>>> CHECK GROUP 2: RULE 0 MANDATORY YAML FRONTMATTER <<<")
        roots_to_scan = [
            ("polyglot_root", self.paths.polyglot_root),
            ("topic_dir", self.paths.topic_dir),
        ]
        all_md: list[tuple[str, Path, Path]] = []
        for label, base_dir in roots_to_scan:
            found = (
                sorted(
                    p
                    for p in base_dir.rglob("*.md")
                    if not any(
                        part in {".venv", "__pycache__", ".git", "scratch"}
                        for part in p.parts
                    )
                )
                if base_dir.exists()
                else []
            )
            self.record(
                f"Group2 Markdown Inventory Non-Empty ({label})",
                len(found) > 0,
                f"Dir={base_dir} | Found={len(found)} .md files",
            )
            for p in found:
                all_md.append((label, base_dir, p))

        bad_md: list[str] = []
        for label, base_dir, md_path in all_md:
            rel = f"{label}/{md_path.relative_to(base_dir).as_posix()}"
            lines = md_path.read_text(encoding="utf-8", errors="ignore").splitlines()
            if len(lines) < 4 or lines[0].strip() != "---":
                bad_md.append(f"{rel} (missing opening ---)")
                continue
            close_idx = None
            for idx in range(1, min(len(lines), 60)):
                if lines[idx].strip() == "---":
                    close_idx = idx
                    break
            if close_idx is None:
                bad_md.append(f"{rel} (missing closing ---)")
                continue
            fm_block = "\n".join(lines[1:close_idx])
            missing = [k for k in _REQUIRED_YAML_KEYS if k not in fm_block]
            if missing:
                bad_md.append(f"{rel} (missing {missing})")

        self.record(
            "Group2 Rule 0 Mandatory YAML Frontmatter on All Markdown Files",
            len(all_md) > 0 and len(bad_md) == 0,
            f"Checked={len(all_md)} .md files | Violations={bad_md}",
        )

    # ------------------------------------------------------------------
    # CHECK GROUP 3: RULE 6 TIMESTAMPED LOGGING & ZERO NaN/Inf
    # ------------------------------------------------------------------
    def run_group3_logs_and_nan_inf(self) -> None:
        self.logger.info("\n>>> CHECK GROUP 3: RULE 6 LOGGING & ZERO NaN/Inf <<<")
        logs_dir = self.paths.logs_dir
        ts_logs = sorted(logs_dir.glob("verbose_*.log")) if logs_dir.exists() else []
        ts_prefix_logs = [
            p
            for p in ts_logs
            if "[20" in p.read_text(encoding="utf-8", errors="ignore")
        ]
        self.record(
            "Group3 Rule 6 Timestamped verbose_*.log Exists With [20 Prefixes",
            len(ts_prefix_logs) >= 1,
            f"LogsDir={logs_dir} | TotalVerboseLogs={len(ts_logs)} | With[20={len(ts_prefix_logs)}",
        )

        cum_log = logs_dir / "polyglot_execution.log"
        self.record(
            "Group3 Cumulative polyglot_execution.log Exists & Non-Empty",
            cum_log.exists() and cum_log.stat().st_size > 0,
            f"Path={cum_log} | Size={cum_log.stat().st_size if cum_log.exists() else 0}",
        )

        json_files = (
            sorted(self.paths.results_dir.glob("*.json"))
            if self.paths.results_dir.exists()
            else []
        )
        self.record(
            "Group3 JSON Artifacts Present in results_dir",
            len(json_files) > 0,
            f"Count={len(json_files)} in {self.paths.results_dir}",
        )
        for jp in json_files:
            obj, bad = self._load_json_strict(jp)
            sha = compute_sha256(jp)
            self.record(
                f"Group3 JSON Valid & Zero NaN/Inf [{jp.name}]",
                obj is not None and bad is None,
                f"SHA256={sha[:12]} | Issue={bad}",
            )

        csv_files = (
            sorted(self.paths.tables_dir.glob("*.csv"))
            if self.paths.tables_dir.exists()
            else []
        )
        self.record(
            "Group3 CSV Tables Present in tables_dir",
            len(csv_files) > 0,
            f"Count={len(csv_files)} in {self.paths.tables_dir}",
        )
        for cp in csv_files:
            sha = compute_sha256(cp)
            bad_cells: list[str] = []
            row_count = 0
            with cp.open("r", encoding="utf-8", newline="") as f:
                reader = csv.reader(f)
                header = next(reader, None)
                for r_idx, row in enumerate(reader, start=1):
                    row_count += 1
                    for c_idx, cell in enumerate(row):
                        low = cell.strip().lower()
                        if low in _BAD_CSV_TOKENS:
                            bad_cells.append(f"R{r_idx}C{c_idx}={cell!r}")
                            continue
                        num = _to_float(cell)
                        if num is not None and (math.isnan(num) or math.isinf(num)):
                            bad_cells.append(f"R{r_idx}C{c_idx}={cell!r}")
            self.record(
                f"Group3 CSV Non-Empty & Zero NaN/Inf [{cp.name}]",
                header is not None and row_count > 0 and len(bad_cells) == 0,
                f"Rows={row_count} | SHA256={sha[:12]} | BadCells={bad_cells[:5]}",
            )

    # ------------------------------------------------------------------
    # CHECK GROUP 4: SZZ LEDGER & CENSORING MONOTONICITY INVARIANTS
    # ------------------------------------------------------------------
    def run_group4_szz_invariants(self) -> list[dict[str, str]]:
        self.logger.info("\n>>> CHECK GROUP 4: SZZ LEDGER & CENSORING MONOTONICITY <<<")
        szz_path = self.paths.tables_dir / "polyglot_szz_pr_ledger.csv"
        if not szz_path.exists():
            self.record("Group4 SZZ Ledger Exists & Non-Empty", False, str(szz_path))
            return []

        fields, rows = self._read_csv_rows(szz_path)
        sha = compute_sha256(szz_path)
        self.record(
            "Group4 SZZ Ledger Exists & Non-Empty",
            len(rows) > 0,
            f"Path={szz_path} | Rows={len(rows)} | SHA256={sha[:12]}",
        )
        if rows:
            sample = {
                k: rows[0].get(k)
                for k in (
                    "repo_full_name",
                    "pr_number",
                    "repo_language",
                    "author_origin",
                    "uncensored_30d",
                    "szz_bugfix_30d",
                )
            }
            self.logger.info("Sample SZZ ledger record[0]: %s", sample)

        req_cols = (
            "repo_full_name",
            "pr_number",
            "uncensored_14d",
            "uncensored_30d",
            "uncensored_60d",
            "uncensored_90d",
            "szz_bugfix_14d",
            "szz_bugfix_30d",
            "reverted_14d",
            "reverted_30d",
            "pre_pr_30d_hotspot_fixes",
            "days_to_first_szz_fix",
            "days_to_first_revert",
        )
        missing_cols = [c for c in req_cols if c not in fields]
        self.record(
            "Group4 SZZ Ledger Required Columns Present",
            len(missing_cols) == 0,
            f"Cols={len(fields)} | Missing={missing_cols}",
        )
        if missing_cols:
            return rows

        seen_keys: set[tuple[str, str]] = set()
        dup_keys: list[tuple[str, str]] = []
        censor_viol: list[str] = []
        szz_mono_viol: list[str] = []
        rev_mono_viol: list[str] = []
        hs_viol: list[str] = []
        neg_delta_viol: list[str] = []
        window_viol: list[str] = []

        for idx, row in enumerate(rows, start=1):
            repo_low = row["repo_full_name"].strip().lower()
            pr_num = str(row["pr_number"]).strip()
            key = (repo_low, pr_num)
            if key in seen_keys:
                dup_keys.append(key)
            seen_keys.add(key)

            u14 = _to_int(row.get("uncensored_14d"))
            u30 = _to_int(row.get("uncensored_30d"))
            u60 = _to_int(row.get("uncensored_60d"))
            u90 = _to_int(row.get("uncensored_90d"))
            if (
                u14 is None
                or u30 is None
                or u60 is None
                or u90 is None
                or not (u14 >= u30 >= u60 >= u90)
            ):
                censor_viol.append(f"R{idx}:{repo_low}#{pr_num} ({u14},{u30},{u60},{u90})")

            d_fix = _to_float(row.get("days_to_first_szz_fix"))
            d_rev = _to_float(row.get("days_to_first_revert"))
            if d_fix is not None and d_fix < 0.0:
                neg_delta_viol.append(f"R{idx}:{repo_low}#{pr_num} fix={d_fix}")
            if d_rev is not None and d_rev < 0.0:
                neg_delta_viol.append(f"R{idx}:{repo_low}#{pr_num} rev={d_rev}")

            if u30 == 1:
                s14 = _to_int(row.get("szz_bugfix_14d"))
                s30 = _to_int(row.get("szz_bugfix_30d"))
                r14 = _to_int(row.get("reverted_14d"))
                r30 = _to_int(row.get("reverted_30d"))
                hs = _to_int(row.get("pre_pr_30d_hotspot_fixes"))
                if s14 is None or s30 is None or s14 > s30:
                    szz_mono_viol.append(f"R{idx}:{repo_low}#{pr_num} ({s14}>{s30})")
                if r14 is None or r30 is None or r14 > r30:
                    rev_mono_viol.append(f"R{idx}:{repo_low}#{pr_num} ({r14}>{r30})")
                if hs is None or hs < 0:
                    hs_viol.append(f"R{idx}:{repo_low}#{pr_num} hs={hs}")

            s30_any = _to_int(row.get("szz_bugfix_30d"))
            if s30_any == 1:
                delta_chk = d_fix if d_fix is not None else d_rev
                if delta_chk is None or not (0.0 < delta_chk <= 30.0):
                    window_viol.append(
                        f"R{idx}:{repo_low}#{pr_num} d_fix={d_fix} d_rev={d_rev}"
                    )

        self.record(
            "Group4 Zero Duplicate (repo_full_name.lower(), pr_number) Pairs",
            len(dup_keys) == 0,
            f"Unique={len(seen_keys)} | Duplicates={dup_keys[:5]}",
        )
        self.record(
            "Group4 Censoring Monotonicity (u14 >= u30 >= u60 >= u90)",
            len(censor_viol) == 0,
            f"Violations={censor_viol[:5]}",
        )
        self.record(
            "Group4 u30 Bugfix Monotonicity (szz_bugfix_14d <= szz_bugfix_30d)",
            len(szz_mono_viol) == 0,
            f"Violations={szz_mono_viol[:5]}",
        )
        self.record(
            "Group4 u30 Revert Monotonicity (reverted_14d <= reverted_30d)",
            len(rev_mono_viol) == 0,
            f"Violations={rev_mono_viol[:5]}",
        )
        self.record(
            "Group4 u30 Pre-PR 30d Hotspot Fixes >= 0",
            len(hs_viol) == 0,
            f"Violations={hs_viol[:5]}",
        )
        self.record(
            "Group4 Zero Negative Delta Days (days_to_first_szz_fix / revert >= 0)",
            len(neg_delta_viol) == 0,
            f"Violations={neg_delta_viol[:5]}",
        )
        self.record(
            "Group4 szz_bugfix_30d == 1 Delta Days Strictly in (0.0, 30.0]",
            len(window_viol) == 0,
            f"Violations={window_viol[:5]}",
        )
        return rows

    # ------------------------------------------------------------------
    # CHECK GROUP 5: G-01..G-05 EMPIRICAL THRESHOLDS & ARTIFACTS
    # ------------------------------------------------------------------
    def run_group5_thresholds_and_artifacts(self, szz_rows: list[dict[str, str]]) -> None:
        self.logger.info("\n>>> CHECK GROUP 5: G-01..G-05 THRESHOLDS & OUTPUT ARTIFACTS <<<")
        tab_dir = self.paths.tables_dir
        res_dir = self.paths.results_dir

        for cname in _EXPECTED_TABLES:
            cp = tab_dir / cname
            if not cp.exists():
                self.record(f"Group5 Artifact CSV Exists & Non-Empty [{cname}]", False, f"Missing {cp}")
                continue
            _, crows = self._read_csv_rows(cp)
            sha = compute_sha256(cp)
            self.record(
                f"Group5 Artifact CSV Exists & Non-Empty [{cname}]",
                len(crows) > 0,
                f"Rows={len(crows)} | SHA256={sha[:12]}",
            )

        synth_path = res_dir / "polyglot_statistical_synthesis.json"
        synth_obj, synth_bad = self._load_json_strict(synth_path)
        self.record(
            "Group5 Artifact JSON Exists & Non-Empty [polyglot_statistical_synthesis.json]",
            isinstance(synth_obj, dict) and len(synth_obj) > 0 and synth_bad is None,
            f"Path={synth_path} | Issue={synth_bad}",
        )

        report_path = res_dir / "POLYGLOT_MODERNIZATION_REPORT.md"
        report_exists = report_path.exists() and report_path.stat().st_size > 0
        self.record(
            "Group5 Artifact Markdown Report Exists & Non-Empty [POLYGLOT_MODERNIZATION_REPORT.md]",
            report_exists,
            f"Path={report_path} | Bytes={report_path.stat().st_size if report_path.exists() else 0}",
        )

        # Cox PH regression table validation
        cox_csv_path = tab_dir / "polyglot_cox_ph_regression_log.csv"
        expected_cox_models = {
            "CoxPH_Java",
            "CoxPH_CSharp",
            "CoxPH_Go",
            "CoxPH_Rust",
            "CoxPH_Pooled_WithinRepo_Interaction",
            "CoxPH_Pooled_Regime_Shield",
            "CoxPH_ManagedOO_Shield_Interaction",
        }
        if cox_csv_path.exists():
            _, cox_rows = self._read_csv_rows(cox_csv_path)
            seen_cox = {r.get("model_name", "") for r in cox_rows}
            bad_cox = [
                r
                for r in cox_rows
                if r.get("converged", "").lower() != "true"
                or not math.isfinite(float(r.get("hazard_ratio") or "nan"))
                or float(r.get("hr_ci95_low") or 0.0) > float(r.get("hazard_ratio") or 0.0)
                or float(r.get("hazard_ratio") or 0.0) > float(r.get("hr_ci95_high") or 0.0)
            ]
            self.record(
                "Group5 Cox PH Regressions Present, Converged & CI-Consistent",
                expected_cox_models.issubset(seen_cox) and len(bad_cox) == 0,
                f"Models={len(seen_cox & expected_cox_models)}/{len(expected_cox_models)} | BadRows={len(bad_cox)}",
            )
        else:
            self.record(
                "Group5 Cox PH Regressions Present, Converged & CI-Consistent",
                False,
                f"Missing {cox_csv_path}",
            )

        # Bounded line-level git blame calibration table + summary validation
        blame_csv_path = tab_dir / "polyglot_line_blame_calibration_ledger.csv"
        blame_json_path = res_dir / "polyglot_line_blame_calibration_summary.json"
        blame_obj, blame_bad = self._load_json_strict(blame_json_path)
        self.record(
            "Group5 Bounded Line-Level git blame Summary JSON Valid & Finite",
            isinstance(blame_obj, dict) and blame_bad is None and isinstance(blame_obj.get("overall"), dict),
            f"Path={blame_json_path} | Issue={blame_bad}",
        )
        if blame_csv_path.exists():
            _, bl_rows = self._read_csv_rows(blame_csv_path)
            bl_cells = {
                (r.get("repo_language", ""), r.get("author_origin", ""))
                for r in bl_rows
                if r.get("repo_language") in ("Java", "C#", "Go", "Rust")
                and r.get("author_origin") in ("Coding_Agent", "Human_Engineer")
            }
            bl_bad = [
                r
                for r in bl_rows
                if _to_int(r.get("strict_line_hit"), default=-1) not in (0, 1)
                or _to_int(r.get("proximity_5_hit"), default=-1) not in (0, 1)
                or _to_int(r.get("file_only_fp"), default=-1) not in (0, 1)
                or _to_int(r.get("strict_line_hit"), default=-1) > _to_int(r.get("proximity_5_hit"), default=-1)
                or (_to_int(r.get("file_only_fp"), default=-1) + _to_int(r.get("proximity_5_hit"), default=-1) != 1)
                or not re.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$", r.get("blame_since_bound", ""))
                or r.get("blame_since_bound", "") >= r.get("merged_at", "")
            ]
            self.record(
                "Group5 Line-Blame Calibration Ledger Covers All 8 Language x Origin Strata Cleanly",
                len(bl_rows) > 0 and len(bl_cells) == 8 and len(bl_bad) == 0,
                f"Rows={len(bl_rows)} | Strata={len(bl_cells)}/8 | InvariantViolations={len(bl_bad)}",
            )
        else:
            self.record(
                "Group5 Line-Blame Calibration Ledger Covers All 8 Language x Origin Strata Cleanly",
                False,
                f"Missing {blame_csv_path}",
            )

        if report_exists:
            rep_txt = report_path.read_text(encoding="utf-8", errors="ignore")
            self.record(
                "Group5 Report Contains Cox PH & Line-Blame Calibration Sections",
                "## 8. Multivariable Cox Proportional Hazards" in rep_txt
                and "## 9. Bounded Line-Level `git blame` SZZ Calibration" in rep_txt,
                f"ReportPath={report_path}",
            )

        # G-01 & G-02: Paired uncensored_30d counts in shared repos
        by_lang_repo: dict[str, dict[str, dict[str, int]]] = defaultdict(
            lambda: defaultdict(lambda: {"Coding_Agent": 0, "Human_Engineer": 0})
        )
        for row in szz_rows:
            if _to_int(row.get("uncensored_30d")) != 1:
                continue
            lang = _pick_col(row, ("language", "repo_language", "target_language", "pr_language"))
            actor = _pick_col(row, ("author_origin", "cohort", "actor_type"))
            repo_low = row.get("repo_full_name", "").strip().lower()
            if not lang or not repo_low:
                continue
            if actor in ("Coding_Agent", "Human_Engineer"):
                by_lang_repo[lang][repo_low][actor] += 1

        def _paired_stats(lang_name: str) -> tuple[int, int, int]:
            repo_map = by_lang_repo.get(lang_name, {})
            shared = {
                r: cnts
                for r, cnts in repo_map.items()
                if cnts["Coding_Agent"] > 0 and cnts["Human_Engineer"] > 0
            }
            ag_n = sum(c["Coding_Agent"] for c in shared.values())
            hu_n = sum(c["Human_Engineer"] for c in shared.values())
            return len(shared), ag_n, hu_n

        java_repos, java_ag, java_hu = _paired_stats("Java")
        self.record(
            "Group5 G-01 Java Paired u30 (Shared Repos >= 15, Agent >= 250, Human >= 250)",
            java_repos >= 15 and java_ag >= 250 and java_hu >= 250,
            f"SharedRepos={java_repos} | Coding_Agent={java_ag} | Human_Engineer={java_hu}",
        )

        for lang_name in ("C#", "Go"):
            n_repos, n_ag, n_hu = _paired_stats(lang_name)
            self.record(
                f"Group5 G-02 {lang_name} Paired u30 (Shared Repos >= 15, Agent >= 250, Human >= 250)",
                n_repos >= 15 and n_ag >= 250 and n_hu >= 250,
                f"SharedRepos={n_repos} | Coding_Agent={n_ag} | Human_Engineer={n_hu}",
            )

        # G-03: 100% of successfully cloned Tier-2 repos appear in polyglot_compiler_shields_ledger.csv
        roster_path = tab_dir / "tier2_polyglot_repo_roster.csv"
        shields_path = tab_dir / "polyglot_compiler_shields_ledger.csv"
        if roster_path.exists() and shields_path.exists():
            _, roster_rows = self._read_csv_rows(roster_path)
            _, shield_rows = self._read_csv_rows(shields_path)
            shield_repos = {
                r.get("repo_full_name", "").strip().lower()
                for r in shield_rows
                if r.get("repo_full_name", "").strip()
            }

            slug_to_repo: dict[str, str] = {}
            cloned_tier2_repos: set[str] = set()
            for r in roster_rows:
                rname = r.get("repo_full_name", "").strip()
                if not rname:
                    continue
                rlow = rname.lower()
                slug_to_repo[f"{rname.replace('/', '__').lower()}.git"] = rlow
                c_stat = _pick_col(r, ("clone_status", "status", "tier2_clone_status")).lower()
                c_flag = r.get("cloned") or r.get("is_cloned") or r.get("clone_ok")
                has_tier2_dir = resolve_tier2_bare_dir(rname, self.paths) is not None
                if has_tier2_dir and (
                    c_stat in {"", "cloned", "fetched", "ok", "success", "reused", "exists", "cached", "true", "1"}
                    or _is_truthy(c_flag)
                ):
                    cloned_tier2_repos.add(rlow)

            if self.paths.tier2_clones_dir.exists():
                for cand in self.paths.tier2_clones_dir.iterdir():
                    if cand.is_dir() and cand.name.endswith(".git") and (cand / "HEAD").exists():
                        mapped = slug_to_repo.get(
                            cand.name.lower(),
                            cand.name[:-4].replace("__", "/", 1).lower(),
                        )
                        cloned_tier2_repos.add(mapped)

            roster_repos = {
                r.get("repo_full_name", "").strip().lower()
                for r in roster_rows
                if r.get("repo_full_name", "").strip()
            }
            if len(cloned_tier2_repos) > 0:
                missing_shields = sorted(cloned_tier2_repos - shield_repos)
                g03_ok = len(missing_shields) == 0
                g03_msg = f"ClonedTier2={len(cloned_tier2_repos)} | InShields={len(shield_repos)} | Missing={missing_shields[:10]}"
            else:
                missing_shields = sorted(roster_repos - shield_repos)
                g03_ok = len(roster_repos) >= 181 and len(missing_shields) == 0
                g03_msg = f"OfflineRoster={len(roster_repos)} | InShields={len(shield_repos)} | Missing={missing_shields[:10]}"
            self.record(
                "Group5 G-03 100% of Cloned/Roster Tier-2 Repos in Compiler Shields Ledger",
                g03_ok,
                g03_msg,
            )
        else:
            self.record(
                "Group5 G-03 100% of Cloned Tier-2 Repos in Compiler Shields Ledger",
                False,
                "Missing roster or compiler shields ledger",
            )

        # G-04: polyglot_bugfix_mechanisms_ledger.csv covers 100% of Java/C#/Go/Rust u30 SZZ-positive PRs with valid first_szz_fix_sha
        mech_path = tab_dir / "polyglot_bugfix_mechanisms_ledger.csv"
        if mech_path.exists() and szz_rows:
            _, mech_rows = self._read_csv_rows(mech_path)
            target_langs = {"Java", "C#", "Go", "Rust"}
            expected_szz_fix_prs: set[tuple[str, str]] = set()
            for r in szz_rows:
                lang = _pick_col(r, ("language", "repo_language", "target_language", "pr_language"))
                fix_sha = str(r.get("first_szz_fix_sha", "")).strip()
                if (
                    lang in target_langs
                    and _to_int(r.get("uncensored_30d")) == 1
                    and _to_int(r.get("szz_bugfix_30d")) == 1
                    and _HEX_SHA_RE.match(fix_sha)
                ):
                    expected_szz_fix_prs.add(
                        (r["repo_full_name"].strip().lower(), str(r["pr_number"]).strip())
                    )

            mech_prs = {
                (r.get("repo_full_name", "").strip().lower(), str(r.get("pr_number", "")).strip())
                for r in mech_rows
                if r.get("repo_full_name", "").strip() and str(r.get("pr_number", "")).strip()
            }
            missing_mech = sorted(expected_szz_fix_prs - mech_prs)
            self.record(
                "Group5 G-04 Bugfix Mechanisms Covers 100% of Target-Lang u30 SZZ+ PRs w/ Valid SHA",
                len(expected_szz_fix_prs) > 0 and len(missing_mech) == 0,
                f"Expected={len(expected_szz_fix_prs)} | MechRows={len(mech_rows)} | Missing={missing_mech[:10]}",
            )
        else:
            self.record(
                "Group5 G-04 Bugfix Mechanisms Covers 100% of Target-Lang u30 SZZ+ PRs w/ Valid SHA",
                False,
                "Missing polyglot_bugfix_mechanisms_ledger.csv or SZZ rows",
            )

        # G-05: polyglot_test_quality_szz_ledger.csv has N >= 400 matched AgenticPRs x SZZ u30 PRs
        tq_path = tab_dir / "polyglot_test_quality_szz_ledger.csv"
        if tq_path.exists():
            tq_fields, tq_rows = self._read_csv_rows(tq_path)
            has_u30 = "uncensored_30d" in tq_fields
            matched_keys: set[tuple[str, str]] = set()
            matched_count = 0
            for r in tq_rows:
                if has_u30 and _to_int(r.get("uncensored_30d")) != 1:
                    continue
                rname = r.get("repo_full_name", "").strip().lower()
                pnum = str(r.get("pr_number", "")).strip()
                if rname and pnum:
                    matched_keys.add((rname, pnum))
                else:
                    matched_count += 1
            n_tq_u30 = len(matched_keys) if matched_keys else matched_count
            self.record(
                "Group5 G-05 Test Quality x SZZ u30 Matched PRs >= 400",
                n_tq_u30 >= 400,
                f"Matched_u30={n_tq_u30} (TotalRows={len(tq_rows)})",
            )
        else:
            self.record(
                "Group5 G-05 Test Quality x SZZ u30 Matched PRs >= 400",
                False,
                f"Missing {tq_path}",
            )

        # Covariate variance check on u30 SZZ ledger (`test_files_count` > 0 & `diff_churn` > 0)
        u30_szz = [r for r in szz_rows if _to_int(r.get("uncensored_30d")) == 1]
        n_has_tests = sum(1 for r in u30_szz if (_to_int(r.get("test_files_count"), 0) or 0) > 0)
        n_has_churn = sum(1 for r in u30_szz if (_to_float(r.get("diff_churn")) or 0.0) > 0.0)
        self.record(
            "Group5 SZZ u30 Covariates Non-Zero Variance (test_files_count & diff_churn)",
            n_has_tests > 0 and n_has_churn > 0,
            f"u30_n={len(u30_szz)} | with_tests={n_has_tests} | with_churn={n_has_churn}",
        )

        # Fixed-effects logistic regression convergence across all 6 models
        reg_path = tab_dir / "polyglot_fixed_effects_regression_log.csv"
        expected_fe_models = {
            "FE_Logit_Java",
            "FE_Logit_CSharp",
            "FE_Logit_Go",
            "FE_Logit_Rust",
            "FE_Logit_Pooled_Polyglot_Regime",
            "FE_Logit_ManagedOO_Shield_Interaction",
        }
        if reg_path.exists():
            _, reg_rows = self._read_csv_rows(reg_path)
            by_model: dict[str, list[dict[str, str]]] = defaultdict(list)
            for r in reg_rows:
                mname = _pick_col(r, ("model_name", "model"))
                if mname:
                    by_model[mname].append(r)

            missing_models = sorted(expected_fe_models - set(by_model.keys()))
            unconverged = [
                m
                for m, mrows in by_model.items()
                if not mrows
                or not all(_is_truthy(r.get("converged")) and (_to_int(r.get("n_obs"), 0) or 0) > 0 for r in mrows)
            ]
            pooled_rows = by_model.get("FE_Logit_Pooled_Polyglot_Regime", [])
            pooled_ok = bool(pooled_rows) and all(
                _is_truthy(r.get("converged"))
                and (_to_int(r.get("n_repo_fixed_effects"), 0) or 0) >= 10
                for r in pooled_rows
            )
            sample_fe = [
                (m, mrows[0].get("n_obs"), mrows[0].get("converged"), mrows[0].get("n_repo_fixed_effects"))
                for m, mrows in sorted(by_model.items())
                if mrows
            ]
            self.record(
                "Group5 All 6 Fixed-Effects Logistic Regressions Present, Non-Empty & Converged",
                len(missing_models) == 0 and len(unconverged) == 0 and pooled_ok,
                f"Missing={missing_models} | Unconverged={unconverged} | Models={sample_fe}",
            )
        else:
            self.record(
                "Group5 All 6 Fixed-Effects Logistic Regressions Present, Non-Empty & Converged",
                False,
                f"Missing {reg_path}",
            )

        # Verify RQ4 contrasts present in polyglot_mh_and_power_summary.csv & G-01..G-05 CLOSED in synthesis JSON
        mh_path = tab_dir / "polyglot_mh_and_power_summary.csv"
        if mh_path.exists():
            _, mh_rows = self._read_csv_rows(mh_path)
            rq4_rows = [r for r in mh_rows if str(r.get("analysis_family", "")).startswith("RQ4_")]
            rq4_ids = {str(r.get("hypothesis_id", "")) for r in rq4_rows}
            req_rq4 = {
                "RQ4_AgenticPRs_All_Adapted_vs_Unadapted",
                "RQ4_PostReview_ForcePush_All",
                "RQ4_Global_AgenticFlict_ManagedOO_vs_Compiled",
            }
            missing_rq4 = sorted(req_rq4 - rq4_ids)
            self.record(
                "Group5 MH Summary Includes RQ4 Test-Adaptedness, Force-Push & AgenticFlict Contrasts",
                len(rq4_rows) >= 4 and len(missing_rq4) == 0,
                f"RQ4_rows={len(rq4_rows)} | Missing={missing_rq4} | TotalMH_rows={len(mh_rows)}",
            )
        else:
            self.record(
                "Group5 MH Summary Includes RQ4 Test-Adaptedness, Force-Push & AgenticFlict Contrasts",
                False,
                f"Missing {mh_path}",
            )

        if isinstance(synth_obj, dict):
            gap_audit = synth_obj.get("gap_closure_audit") or {}
            not_closed = [
                f"{gid}:{gap_audit.get(gid, {}).get('status', 'MISSING')}"
                for gid in ("G-01", "G-02", "G-03", "G-04", "G-05")
                if gap_audit.get(gid, {}).get("status") != "CLOSED"
            ]
            self.record(
                "Group5 Synthesis JSON Gap Audit G-01..G-05 All CLOSED",
                len(not_closed) == 0,
                f"Statuses={ {gid: gap_audit.get(gid, {}).get('status') for gid in ('G-01', 'G-02', 'G-03', 'G-04', 'G-05')} }",
            )

        # POLYGLOT_MODERNIZATION_REPORT.md non-empty sections for G-01..G-05 and RQ1..RQ4
        if report_exists:
            raw_md = report_path.read_text(encoding="utf-8", errors="ignore")
            lines = raw_md.splitlines()
            body = raw_md
            if len(lines) >= 4 and lines[0].strip() == "---":
                for idx in range(1, min(len(lines), 60)):
                    if lines[idx].strip() == "---":
                        body = "\n".join(lines[idx + 1 :])
                        break

            section_specs = (
                ("G-01", re.compile(r"\bG-01\b")),
                ("G-02", re.compile(r"\bG-02\b")),
                ("G-03", re.compile(r"\bG-03\b")),
                ("G-04", re.compile(r"\bG-04\b")),
                ("G-05", re.compile(r"\bG-05\b")),
                ("RQ1", re.compile(r"\bRQ-?1\b")),
                ("RQ2", re.compile(r"\bRQ-?2\b")),
                ("RQ3", re.compile(r"\bRQ-?3\b")),
                ("RQ4", re.compile(r"\bRQ-?4\b")),
            )
            missing_sections: list[str] = []
            for label, pat in section_specs:
                m = pat.search(body)
                if not m:
                    missing_sections.append(f"{label} (not found)")
                    continue
                trailing = body[m.end() :].strip()
                if len(trailing) < 30:
                    missing_sections.append(f"{label} (empty content)")

            self.record(
                "Group5 Report Non-Empty Sections for G-01..G-05 & RQ1..RQ4",
                len(missing_sections) == 0,
                f"MissingOrEmpty={missing_sections}",
            )
        else:
            self.record(
                "Group5 Report Non-Empty Sections for G-01..G-05 & RQ1..RQ4",
                False,
                "Missing POLYGLOT_MODERNIZATION_REPORT.md",
            )

        # M06 sensitivity & component Cox verification
        sens_path = tab_dir / "polyglot_sensitivity_leave_one_out.csv"
        if sens_path.exists():
            _, sens_rows = self._read_csv_rows(sens_path)
            sens_ids = {r.get("slice_id", "") for r in sens_rows}
            req_sens = {
                "Java_Excl_hmislk_hmis",
                "Go_Excl_tphakala_birdnet_go",
                "Rust_Excl_mise_and_oxc",
                "RQ3_ExclHmis_Tier2_vs_Tier1_Agent",
            }
            missing_sens = sorted(req_sens - sens_ids)
            self.record(
                "Group5 M06 Leave-One-Out & Tier Sensitivity Rows Present",
                len(sens_rows) >= 15 and len(missing_sens) == 0,
                f"Rows={len(sens_rows)} | Missing={missing_sens}",
            )
        else:
            self.record(
                "Group5 M06 Leave-One-Out & Tier Sensitivity Rows Present",
                False,
                f"Missing {sens_path}",
            )

        comp_cox_path = tab_dir / "polyglot_shield_component_cox_log.csv"
        if comp_cox_path.exists():
            _, comp_rows = self._read_csv_rows(comp_cox_path)
            by_cm: dict[str, list[dict[str, str]]] = defaultdict(list)
            for r in comp_rows:
                by_cm[r.get("model_name", "")].append(r)
            req_cm = {
                "CoxPH_ManagedOO_ExclHmis_TierDecomposition",
                "CoxPH_ManagedOO_ExclHmis_ComponentFlags",
                "CoxPH_ManagedOO_ExclHmis_TierInteraction",
                "CoxPH_Java_ExclHmis_Components",
                "CoxPH_CSharp_Components",
            }
            missing_cm = sorted(req_cm - set(by_cm.keys()))
            unconv_cm = [
                m
                for m, mr in by_cm.items()
                if not mr or not all(_is_truthy(r.get("converged")) for r in mr)
            ]
            bad_ci_cm = [
                f"{r.get('model_name')}:{r.get('feature')}"
                for r in comp_rows
                if (_to_float(r.get("se")) or 0.0) <= 0.0
                or (_to_float(r.get("hr_ci95_low")) or 0.0) > (_to_float(r.get("hazard_ratio")) or 0.0)
                or (_to_float(r.get("hazard_ratio")) or 0.0) > (_to_float(r.get("hr_ci95_high")) or 0.0)
            ]
            self.record(
                "Group5 M06 Component Cox Models Converged & Valid CIs",
                len(missing_cm) == 0 and len(unconv_cm) == 0 and len(bad_ci_cm) == 0,
                f"Models={len(by_cm)} | Missing={missing_cm} | Unconv={unconv_cm} | BadCI={bad_ci_cm[:5]}",
            )
        else:
            self.record(
                "Group5 M06 Component Cox Models Converged",
                False,
                f"Missing {comp_cox_path}",
            )

        oj_path = tab_dir / "polyglot_other_java_blame_sensitivity_ledger.csv"
        if oj_path.exists():
            _, oj_rows = self._read_csv_rows(oj_path)
            hmis_leak = [r for r in oj_rows if r.get("repo_full_name", "").strip().lower() == "hmislk/hmis"]
            ok_oj = sum(1 for r in oj_rows if r.get("audit_status", "").startswith("completed"))
            self.record(
                "Group5 M06 Other-Java Blame Sensitivity Ledger Excludes hmislk/hmis & Completed",
                len(oj_rows) >= 25 and ok_oj >= 25 and len(hmis_leak) == 0,
                f"Rows={len(oj_rows)} | Completed={ok_oj} | hmislkLeaks={len(hmis_leak)}",
            )
        else:
            self.record(
                "Group5 M06 Other-Java Blame Sensitivity Ledger Excludes hmislk/hmis & Completed",
                False,
                f"Missing {oj_path}",
            )

        vig_path = tab_dir / "polyglot_verified_case_studies.csv"
        if vig_path.exists():
            _, vig_rows = self._read_csv_rows(vig_path)
            bad_v = [
                r.get("vignette_id", "")
                for r in vig_rows
                if not _HEX_SHA_RE.match((r.get("merge_commit_sha") or "").strip())
                or not (r.get("pr_url") or "").startswith("https://github.com/")
                or (
                    r.get("vignette_id") == "VIG-04"
                    and (str(r.get("has_nullable_enable", "")).strip() != "0" or str(r.get("guardrail_tier", "")).strip() != "1")
                )
            ]
            self.record(
                "Group5 M06 Verified Real GitHub Case-Study Vignettes",
                len(vig_rows) >= 6 and len(bad_v) == 0,
                f"Count={len(vig_rows)} | Bad={bad_v}",
            )
        else:
            self.record(
                "Group5 M06 Verified Real GitHub Case-Study Vignettes",
                False,
                f"Missing {vig_path}",
            )

        # Hardened Phase 1-2 invariants: zero SearchTest FPs, PIT timeline, src>0 TQ, clustered SEs, audit CSV
        timeline_path = tab_dir / "polyglot_shield_adoption_timeline.csv"
        if timeline_path.exists():
            _, tl_rows = self._read_csv_rows(timeline_path)
            self.record(
                "Group5 M01 Point-in-Time Shield Adoption Timeline Exists & Non-Empty",
                len(tl_rows) >= 100,
                f"Rows={len(tl_rows)}",
            )
        else:
            self.record(
                "Group5 M01 Point-in-Time Shield Adoption Timeline Exists & Non-Empty",
                False,
                f"Missing {timeline_path}",
            )

        if shields_path.exists():
            _, sh_rows = self._read_csv_rows(shields_path)
            sh_by_repo = {r.get("repo_full_name", "").strip().lower(): r for r in sh_rows}
            fp_arch_repos = (
                "azure/azure-sdk-for-java",
                "azure/azure-sdk-for-net",
                "dotnet/aspnetcore",
                "dotnet/sdk",
                "apache/pinot",
                "sakaiproject/sakai",
                "valkey-io/valkey-glide",
                "simonhalvdansson/harmonic-hn",
                "microsoft/vstest",
                "dotnet/dotnet",
                "nethermindeth/nethermind",
                "microsoft/powertoys",
                "starrocks/starrocks",
            )
            bad_fp_arch = [
                rp
                for rp in fp_arch_repos
                if rp in sh_by_repo and _to_int(sh_by_repo[rp].get("has_arch_fitness_function"), 0) != 0
            ]
            bad_go_check = [
                r.get("repo_full_name", "")
                for r in sh_rows
                if r.get("primary_build_language") == "Go"
                and "checkstyle" in (r.get("static_analyzers_detected") or "").lower()
            ]
            self.record(
                "Group5 M01 Zero SearchTest/ArchitectureSwitch/Go-Checkstyle False Positives",
                len(bad_fp_arch) == 0 and len(bad_go_check) == 0,
                f"BadArchFP={bad_fp_arch} | BadGoCheckstyle={bad_go_check}",
            )

        if szz_rows:
            req_new_szz = (
                "pit_guardrail_tier",
                "pit_has_strict_shield",
                "cross_package_touch_count",
                "pre_pr_90d_distinct_authors",
                "repo_age_days",
                "is_bot_baseline",
                "agent_family",
                "merged_quarter",
            )
            missing_szz_cols = [c for c in req_new_szz if c not in szz_rows[0]]
            self.record(
                "Group5 M02 Ledger Emits PIT Shield & Conway/Lehman/Kauffman Covariates",
                len(missing_szz_cols) == 0,
                f"MissingCols={missing_szz_cols}",
            )

        if tq_path.exists():
            _, tq_rows_clean = self._read_csv_rows(tq_path)
            zero_src_tq = [
                r for r in tq_rows_clean if (_to_int(r.get("src_files_count"), 1) or 0) <= 0
            ]
            self.record(
                "Group5 M04 Test-Quality Ledger Enforces Clean src_files_count >= 1",
                len(tq_rows_clean) >= 400 and len(zero_src_tq) == 0,
                f"Rows={len(tq_rows_clean)} | ZeroSrcLeak={len(zero_src_tq)}",
            )

        if reg_path.exists():
            _, fe_rows_chk = self._read_csv_rows(reg_path)
            big_se_fe = [
                f"{r.get('model_name')}:{r.get('feature')}=se({r.get('se')})/naive({r.get('naive_se')})"
                for r in fe_rows_chk
                if max(abs(_to_float(r.get("se")) or 0.0), abs(_to_float(r.get("naive_se")) or 0.0)) >= 3.0
            ]
            missing_cl_fe = [
                f"{r.get('model_name')}:{r.get('feature')}"
                for r in fe_rows_chk
                if (_to_int(r.get("n_clusters"), 0) or 0) < 2
            ]
            self.record(
                "Group5 M05 FE Logit Repo-Clustered SEs Present & Collinear SE<3.0 Guard",
                len(fe_rows_chk) > 0 and len(big_se_fe) == 0 and len(missing_cl_fe) == 0,
                f"Rows={len(fe_rows_chk)} | BigSE={big_se_fe} | MissingClusters={missing_cl_fe[:5]}",
            )

        if comp_cox_path.exists():
            _, cm_rows_chk = self._read_csv_rows(comp_cox_path)
            missing_cl_cm = [
                f"{r.get('model_name')}:{r.get('feature')}"
                for r in cm_rows_chk
                if (_to_int(r.get("n_clusters"), 0) or 0) < 2 or (_to_float(r.get("naive_se")) or 0.0) <= 0.0
            ]
            self.record(
                "Group5 M06 Component Cox Has Lin-Wei Cluster Counts & Naive SE Baseline",
                len(cm_rows_chk) > 0 and len(missing_cl_cm) == 0,
                f"Rows={len(cm_rows_chk)} | MissingClusterNaive={missing_cl_cm[:5]}",
            )

        m03_audit_path = tab_dir / "polyglot_m03_validation_audit_sample.csv"
        if m03_audit_path.exists():
            _, m3_rows = self._read_csv_rows(m03_audit_path)
            non_empty_manual = [r for r in m3_rows if str(r.get("manual_label", "")).strip() != ""]
            self.record(
                "Group5 M03 Stratified Validation Audit Sample (N=160, Zero Fabricated Labels)",
                len(m3_rows) == 160 and len(non_empty_manual) == 0,
                f"Rows={len(m3_rows)} | NonEmptyManualLabels={len(non_empty_manual)}",
            )
        else:
            self.record(
                "Group5 M03 Stratified Validation Audit Sample (N=160, Zero Fabricated Labels)",
                False,
                f"Missing {m03_audit_path}",
            )

        # Auditor Regression Guards: Timeline monotonicity, DiD Target-4 scope, zero raw JSON in REPORT.md
        if timeline_path.exists():
            _, tl_rows = self._read_csv_rows(timeline_path)
            inv_repos: list[str] = []
            by_tl_repo: dict[str, list[str]] = defaultdict(list)
            for tr in tl_rows:
                rp = tr.get("repo_full_name", "").strip()
                ts = tr.get("effective_from_utc", "").strip()
                if rp and ts:
                    by_tl_repo[rp].append(ts)
            for rp, tlist in by_tl_repo.items():
                if any(tlist[i] < tlist[i - 1] for i in range(1, len(tlist))):
                    inv_repos.append(rp)
            self.record(
                "Group5 M01 Shield Adoption Timeline Chronological UTC Monotonicity",
                len(inv_repos) == 0 and len(tl_rows) > 0,
                f"Rows={len(tl_rows)} | InvertedRepos={inv_repos}",
            )

        m06_sum_path = self.paths.results_dir / "polyglot_sensitivity_and_tooling_summary.json"
        if m06_sum_path.exists():
            m06_obj = json.loads(m06_sum_path.read_text(encoding="utf-8"))
            did_blk = (m06_obj.get("shield_adoption_did") or {}).get("results_by_shield") or {}
            bad_did_langs: list[str] = []
            for sk, sv in did_blk.items():
                if isinstance(sv, dict):
                    for sw in sv.get("switcher_repos") or []:
                        if sw.get("repo_language") not in {"Java", "C#", "Go", "Rust"}:
                            bad_did_langs.append(f"{sk}:{sw.get('repo_full_name')}({sw.get('repo_language')})")
            self.record(
                "Group5 M06 Shield-Adoption DiD Restricted Strictly to Target-4 Languages",
                len(bad_did_langs) == 0,
                f"NonTargetSwitchers={bad_did_langs}",
            )

        if report_path.exists():
            rep_txt = report_path.read_text(encoding="utf-8")
            has_raw_json_fence = "```json" in rep_txt
            self.record(
                "Group5 M05 Report Renders Clean Markdown Tables (Zero Truncated JSON Fences)",
                not has_raw_json_fence and "### 6.1" in rep_txt and "### 6.3" in rep_txt,
                f"HasRawJsonFence={has_raw_json_fence} | Has61={'### 6.1' in rep_txt} | Has63={'### 6.3' in rep_txt}",
            )

        # ADR-07 / Rule 9 Row-Count Conservation (attrition_conservation across JSONs)
        attr_records: list[tuple[str, int, int, int]] = []
        attr_bad: list[str] = []
        for jp in sorted(self.paths.results_dir.glob("*.json")):
            obj = json.loads(jp.read_text(encoding="utf-8"))
            ac = obj.get("attrition_conservation")
            if isinstance(ac, dict):
                for k, rec in ac.items():
                    if isinstance(rec, dict) and {"n_raw", "n_excluded", "n_final"}.issubset(rec.keys()):
                        nr, ne, nf = rec["n_raw"], rec["n_excluded"], rec["n_final"]
                        if (
                            isinstance(nr, int)
                            and isinstance(ne, int)
                            and isinstance(nf, int)
                            and nr >= 0
                            and ne >= 0
                            and nf >= 0
                            and nr - ne == nf
                        ):
                            attr_records.append((f"{jp.name}::{k}", nr, ne, nf))
                        else:
                            attr_bad.append(f"{jp.name}::{k}={rec}")
        self.record(
            "Group5 Rule 9 Attrition Conservation Records Valid (n_raw - n_excluded == n_final)",
            len(attr_records) >= 12 and len(attr_bad) == 0,
            f"ConservedStages={len(attr_records)} | Bad={attr_bad}",
        )

        # Expanded Java Cohort, BareGit Human Provenance Hygiene, M06 Deep-Dive & Anti-Fabrication Compatibility
        def _corpus_tokens(row: dict[str, str]) -> set[str]:
            raw = str(row.get("source_corpus") or "").strip()
            return {t.strip() for t in raw.split(";") if t.strip()} if raw else set()

        def _is_clean_szz_u30(row: dict[str, str]) -> bool:
            if _to_int(row.get("uncensored_30d")) != 1:
                return False
            if (_to_int(row.get("src_files_count"), 0) or 0) < 1:
                return False
            rlow = (row.get("repo_lower") or row.get("repo_full_name") or "").strip().lower()
            if rlow in {"dotnet/dotnet-api-docs", "microsoft/generative-ai-for-beginners-dotnet"}:
                return False
            if (row.get("author_origin") or "").strip() == "Human_Engineer":
                if _is_truthy(row.get("is_bot_baseline")) or (_to_int(row.get("is_bot_baseline"), 0) or 0) == 1:
                    return False
                aname = (row.get("agent_name") or "").strip().lower()
                if "[bot]" in aname or "maestro" in aname or aname == "dotnet-bot" or aname.endswith("-bot"):
                    return False
            return True

        sh_rows_exp: list[dict[str, str]] = []
        if shields_path.exists():
            _, sh_rows_exp = self._read_csv_rows(shields_path)
        cloned_java_shields = {
            (r.get("repo_lower") or r.get("repo_full_name") or "").strip().lower()
            for r in sh_rows_exp
            if (r.get("manifest_language") or "").strip() == "Java"
        }
        has_baregit_human = any(
            "BareGit_SameWindow_Human" in _corpus_tokens(r)
            for r in szz_rows
        )
        clean_java_by_repo: dict[str, dict[str, int]] = defaultdict(
            lambda: {"Coding_Agent": 0, "Human_Engineer": 0}
        )
        java_non_hmis_agent_clean = 0
        for row in szz_rows:
            if not _is_clean_szz_u30(row):
                continue
            lang = _pick_col(row, ("language", "repo_language", "target_language", "pr_language"))
            if lang != "Java":
                continue
            rlow = (row.get("repo_lower") or row.get("repo_full_name") or "").strip().lower()
            actor = (row.get("author_origin") or "").strip()
            if actor in {"Coding_Agent", "Human_Engineer"}:
                clean_java_by_repo[rlow][actor] += 1
            if actor == "Coding_Agent" and rlow != "hmislk/hmis":
                java_non_hmis_agent_clean += 1
        java_paired_clean = sum(
            1
            for cnts in clean_java_by_repo.values()
            if cnts["Coding_Agent"] >= 1 and cnts["Human_Engineer"] >= 1
        )
        self.record(
            "Group5 Expanded Java Cohort Coverage",
            len(cloned_java_shields) >= 45
            and java_paired_clean >= 22
            and ((not has_baregit_human) or java_non_hmis_agent_clean >= 400),
            (
                f"ClonedJavaShields={len(cloned_java_shields)} | PairedCleanJava={java_paired_clean} | "
                f"HasBareGitHuman={has_baregit_human} | CleanNonHmisJavaAgent={java_non_hmis_agent_clean}"
            ),
        )

        # Zero Agent-vs-BareGit Human PR overlap & zero bot/agent leaks in BareGit_SameWindow_Human
        seen_pr_counts: dict[tuple[str, str], int] = defaultdict(int)
        ag_pr_keys: set[tuple[str, str]] = set()
        hu_pr_keys: set[tuple[str, str]] = set()
        baregit_pr_keys: set[tuple[str, str]] = set()
        baregit_bad_origin: list[str] = []
        baregit_bot_leaks: list[str] = []
        bot_suffix_re = re.compile(r"(?:^|[^a-z0-9])[\w.+-]+-bot(?=$|[^a-z0-9])")
        forbidden_bg_tokens = ("maestro", "copilot", "codex", "devin", "claude")
        for row in szz_rows:
            rlow = (row.get("repo_lower") or row.get("repo_full_name") or "").strip().lower()
            pnum = str(row.get("pr_number") or "").strip()
            key = (rlow, pnum)
            seen_pr_counts[key] += 1
            origin = (row.get("author_origin") or "").strip()
            if origin == "Coding_Agent":
                ag_pr_keys.add(key)
            elif origin == "Human_Engineer":
                hu_pr_keys.add(key)
            if "BareGit_SameWindow_Human" in _corpus_tokens(row):
                baregit_pr_keys.add(key)
                if origin != "Human_Engineer":
                    baregit_bad_origin.append(f"{rlow}#{pnum}:{origin}")
                aname_low = (row.get("agent_name") or "").strip().lower()
                is_bot_flag = _is_truthy(row.get("is_bot_baseline")) or (_to_int(row.get("is_bot_baseline"), 0) or 0) == 1
                if (
                    is_bot_flag
                    or "[bot]" in aname_low
                    or bool(bot_suffix_re.search(aname_low))
                    or any(tok in aname_low for tok in forbidden_bg_tokens)
                ):
                    baregit_bot_leaks.append(f"{rlow}#{pnum}:{row.get('agent_name')!r}")
        dup_pr_keys = [k for k, cnt in seen_pr_counts.items() if cnt > 1]
        ag_hu_overlap = sorted(ag_pr_keys & hu_pr_keys)
        ag_bg_overlap = sorted(ag_pr_keys & baregit_pr_keys)
        self.record(
            "Group5 Zero Agent-vs-BareGit Human PR Overlap & Zero Bot Leaks in BareGit_SameWindow_Human",
            len(dup_pr_keys) == 0
            and len(ag_hu_overlap) == 0
            and len(ag_bg_overlap) == 0
            and len(baregit_bad_origin) == 0
            and len(baregit_bot_leaks) == 0,
            (
                f"BareGitRows={len(baregit_pr_keys)} | DupKeys={len(dup_pr_keys)} | "
                f"AgHuOverlap={ag_hu_overlap[:5]} | AgBgOverlap={ag_bg_overlap[:5]} | "
                f"BadOrigin={baregit_bad_origin[:5]} | BotLeaks={baregit_bot_leaks[:5]}"
            ),
        )

        # M06 Java Architecture Deep-Dive Present & Converged
        deepdive_ok = False
        deepdive_issues: list[str] = []
        if not m06_sum_path.exists():
            deepdive_issues.append("missing_summary_json")
        else:
            m06_sum_obj, m06_sum_bad = self._load_json_strict(m06_sum_path)
            if m06_sum_bad is not None or not isinstance(m06_sum_obj, dict):
                deepdive_issues.append(f"invalid_summary_json={m06_sum_bad}")
            else:
                dd = m06_sum_obj.get("java_architecture_deepdive")
                if not isinstance(dd, dict) or not dd:
                    deepdive_issues.append("missing_java_architecture_deepdive")
                else:
                    strat_blk = dd.get("stratification") or {}
                    for skey in ("Java_Enterprise_DI_Or_LargeMonorepo", "Java_Compact_Library_NoDI"):
                        sb = strat_blk.get(skey)
                        if not isinstance(sb, dict):
                            deepdive_issues.append(f"missing_stratum:{skey}")
                            continue
                        pm = sb.get("paired_metrics") or {}
                        sc = sb.get("stratified_cox_model") or {}
                        hr_v = _to_float(pm.get("strat_cox_hr"))
                        fe_v = _to_float(pm.get("fe_logit_or"))
                        if (_to_int(pm.get("matched_strata"), 0) or 0) < 2:
                            deepdive_issues.append(f"low_strata:{skey}")
                        if hr_v is None or hr_v <= 0.0 or fe_v is None or fe_v <= 0.0:
                            deepdive_issues.append(f"invalid_estimates:{skey}")
                        if not sc.get("converged") or not sc.get("valid_for_table") or (_to_int(sc.get("n_clusters"), 0) or 0) < 2:
                            deepdive_issues.append(f"unconverged_cox:{skey}")

                    top3_blk = (dd.get("leave_top_enterprise_out") or {}).get("Java_Excl_hmislk_Top3")
                    if not isinstance(top3_blk, dict):
                        deepdive_issues.append("missing:Java_Excl_hmislk_Top3")
                    else:
                        tpm = top3_blk.get("paired_metrics") or {}
                        tsc = top3_blk.get("stratified_cox_model") or {}
                        if (_to_int(tpm.get("matched_strata"), 0) or 0) < 2 or _to_float(tpm.get("strat_cox_hr")) is None:
                            deepdive_issues.append("invalid_top3_metrics")
                        if not tsc.get("converged") or not tsc.get("valid_for_table"):
                            deepdive_issues.append("unconverged_top3_cox")

                    prov_blk = dd.get("human_baseline_provenance_sensitivity") or {}
                    for pkey in (
                        "Java_ExclHmis_HumanProv_OriginalCorpus",
                        "Java_ExclHmis_HumanProv_BareGit",
                        "Java_ExclHmis_HumanProv_Combined",
                        "within_repo_baregit_vs_original_human_shift",
                    ):
                        if pkey not in prov_blk or not isinstance(prov_blk.get(pkey), dict):
                            deepdive_issues.append(f"missing_provenance:{pkey}")
                    if has_baregit_human:
                        bg_blk = prov_blk.get("Java_ExclHmis_HumanProv_BareGit") or {}
                        bg_pm = bg_blk.get("paired_metrics") or {}
                        bg_sc = bg_blk.get("stratified_cox_model") or {}
                        if (_to_int(bg_pm.get("matched_strata"), 0) or 0) < 2 or _to_float(bg_pm.get("strat_cox_hr")) is None:
                            deepdive_issues.append("invalid_baregit_provenance_metrics")
                        if not bg_sc.get("converged") or not bg_sc.get("valid_for_table"):
                            deepdive_issues.append("unconverged_baregit_provenance_cox")

                    ent_cox = dd.get("expanded_enterprise_di_cox_model") or {}
                    if not ent_cox.get("converged") or not ent_cox.get("valid_for_table") or (_to_int(ent_cox.get("n_clusters"), 0) or 0) < 2:
                        deepdive_issues.append("unconverged_expanded_enterprise_di_cox")
                    if comp_cox_path.exists():
                        _, comp_rows_dd = self._read_csv_rows(comp_cox_path)
                        ent_rows_dd = [
                            r
                            for r in comp_rows_dd
                            if r.get("model_name") == "CoxPH_Java_ExclHmis_Enterprise_DI_Expanded"
                            and _is_truthy(r.get("converged"))
                        ]
                        if not ent_rows_dd:
                            deepdive_issues.append("missing_csv:CoxPH_Java_ExclHmis_Enterprise_DI_Expanded")
                    else:
                        deepdive_issues.append("missing_comp_cox_csv")
                    deepdive_ok = len(deepdive_issues) == 0

        self.record(
            "Group5 M06 Java Architecture Deep-Dive Present & Converged",
            deepdive_ok,
            f"Issues={deepdive_issues}",
        )

        # Static anti-fabrication compatibility across m06 & tests (zero RNG, zero silent except)
        self_file = Path(__file__).resolve()
        def_start, def_end = _marker_def_line_bounds(self_file)
        m06_file = self.paths.polyglot_root / "src" / "m06_polyglot_sensitivity_and_tooling.py"
        compat_violations: list[str] = []
        for target_fp in (m06_file, self_file):
            if not target_fp.exists():
                compat_violations.append(f"missing:{target_fp.name}")
                continue
            src_txt = target_fp.read_text(encoding="utf-8", errors="ignore")
            try:
                tree = ast.parse(src_txt, filename=target_fp.name)
            except SyntaxError as exc:
                compat_violations.append(f"{target_fp.name}:syntax_error:{exc}")
                continue
            is_self = target_fp.resolve() == self_file
            for node in ast.walk(tree):
                ln = getattr(node, "lineno", 0)
                if is_self and def_start <= ln <= def_end:
                    continue
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        nm = alias.name.lower()
                        if nm == _TOK_RAN or nm.startswith(f"{_TOK_RAN}.") or nm == _TOK_NP_RAN or nm.startswith(f"{_TOK_NP_RAN}."):
                            compat_violations.append(f"{target_fp.name}:L{ln}:import:{alias.name}")
                elif isinstance(node, ast.ImportFrom):
                    mod = (node.module or "").lower()
                    imported = {a.name.lower() for a in node.names}
                    if mod == _TOK_RAN or mod.startswith(f"{_TOK_RAN}.") or mod == _TOK_NP_RAN or (mod == _TOK_NP and _TOK_RAN in imported):
                        compat_violations.append(f"{target_fp.name}:L{ln}:importfrom:{node.module}")
                elif isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
                    vid = node.value.id.lower()
                    attr = node.attr.lower()
                    if vid == _TOK_RAN or (vid in ("np", _TOK_NP) and attr == _TOK_RAN):
                        compat_violations.append(f"{target_fp.name}:L{ln}:attr:{vid}.{attr}")
                elif isinstance(node, ast.ExceptHandler):
                    broad = node.type is None or (
                        isinstance(node.type, ast.Name) and node.type.id in {"Exception", "BaseException"}
                    ) or (
                        isinstance(node.type, ast.Tuple)
                        and any(isinstance(elt, ast.Name) and elt.id in {"Exception", "BaseException"} for elt in node.type.elts)
                    )
                    noop_only = bool(node.body) and all(
                        isinstance(st, (ast.Pass, ast.Continue))
                        or (isinstance(st, ast.Expr) and isinstance(st.value, ast.Constant) and (st.value.value is Ellipsis or isinstance(st.value.value, str)))
                        for st in node.body
                    )
                    if broad and noop_only:
                        compat_violations.append(f"{target_fp.name}:L{ln}:silent_except")

        self.record(
            "Group5 Verify Static Anti-Fabrication Compatibility",
            len(compat_violations) == 0,
            f"Violations={compat_violations}",
        )

    def run_all(self) -> int:
        self.run_group1_ast_zero_fabrication()
        self.run_group2_yaml_frontmatter()
        self.run_group3_logs_and_nan_inf()
        szz_rows = self.run_group4_szz_invariants()
        self.run_group5_thresholds_and_artifacts(szz_rows)

        self.logger.info("\n" + "=" * 80)
        self.logger.info("POLYGLOT INTEGRITY VERIFIER SUMMARY")
        self.logger.info("Total Checks Executed: %d", self.total_checks)
        self.logger.info("Total Checks Passed:   %d", self.passed_checks)
        self.logger.info("Total Checks Failed:   %d", self.failed_checks)
        self.logger.info("Log file:              %s", self.log_path)
        self.logger.info("=" * 80)
        return self.failed_checks


def test_polyglot_integrity_suite() -> None:
    """Pytest entrypoint verifying Rule 9, Rule 0, Rule 6, SZZ, and G-01..G-05 checks."""
    runner = PolyglotIntegrityRunner()
    failures = runner.run_all()
    assert failures == 0, (
        f"{failures} polyglot integrity check(s) failed: {runner.discrepancies[:10]}"
    )


def main() -> None:
    runner = PolyglotIntegrityRunner()
    failures = runner.run_all()
    sys.exit(0 if failures == 0 else 1)


if __name__ == "__main__":
    main()
