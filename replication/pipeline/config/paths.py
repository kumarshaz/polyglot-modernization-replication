"""Strict standalone path isolation for polyglot-modernization-replication."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class PolyglotPathConfig:
    """Resolved immutable paths for standalone polyglot-modernization pipelines and outputs."""

    polyglot_root: Path
    pr_analysis_root: Path
    scratch_dir: Path
    existing_clones_dir: Path
    tier2_clones_dir: Path
    results_dir: Path
    tables_dir: Path
    logs_dir: Path
    manifest_path: Path
    topic_dir: Path

    def ensure_dirs(self) -> None:
        """Create required output, table, log, and clone directories."""
        for directory in (
            self.tier2_clones_dir,
            self.results_dir,
            self.tables_dir,
            self.logs_dir,
        ):
            directory.mkdir(parents=True, exist_ok=True)


def get_polyglot_paths() -> PolyglotPathConfig:
    """Resolve standalone paths relative to `replication/` (or POLYGLOT_* overrides)."""
    env_root = os.environ.get("POLYGLOT_ROOT", "").strip()
    polyglot_root = (
        Path(env_root).expanduser().resolve()
        if env_root
        else Path(__file__).resolve().parents[1]
    )
    replication_dir = polyglot_root.parent
    repo_root = replication_dir.parent

    env_scratch = os.environ.get("POLYGLOT_SCRATCH_DIR", "").strip()
    scratch_dir = (
        Path(env_scratch).expanduser().resolve()
        if env_scratch
        else (repo_root / "scratch").resolve()
    )
    existing_clones_dir = (scratch_dir / "git_clones").resolve()

    env_clones = os.environ.get("POLYGLOT_CLONES_DIR", "").strip()
    tier2_clones_dir = (
        Path(env_clones).expanduser().resolve()
        if env_clones
        else (scratch_dir / "git_clones_tier2").resolve()
    )

    env_results = os.environ.get("POLYGLOT_RESULTS_DIR", "").strip()
    results_dir = (
        Path(env_results).expanduser().resolve()
        if env_results
        else (replication_dir / "results").resolve()
    )
    tables_dir = results_dir / "data_tables"

    env_logs = os.environ.get("POLYGLOT_LOGS_DIR", "").strip()
    logs_dir = (
        Path(env_logs).expanduser().resolve()
        if env_logs
        else (replication_dir / "logs").resolve()
    )

    manifest_path = polyglot_root / "config" / "polyglot_manifest.toml"
    topic_dir = replication_dir

    return PolyglotPathConfig(
        polyglot_root=polyglot_root,
        pr_analysis_root=polyglot_root,
        scratch_dir=scratch_dir,
        existing_clones_dir=existing_clones_dir,
        tier2_clones_dir=tier2_clones_dir,
        results_dir=results_dir,
        tables_dir=tables_dir,
        logs_dir=logs_dir,
        manifest_path=manifest_path,
        topic_dir=topic_dir,
    )


def resolve_tier2_bare_dir(repo_full_name: str, paths: PolyglotPathConfig) -> Path | None:
    """Resolve an existing bare-git clone directory cleanly from local Tier-2 or fallback caches."""
    slug = repo_full_name.strip().replace("/", "__")
    for base in (paths.tier2_clones_dir, paths.existing_clones_dir):
        exact = base / f"{slug}.git"
        if exact.is_dir() and (exact / "HEAD").exists():
            return exact
        if base.exists():
            target_low = f"{slug}.git".lower()
            for cand in base.iterdir():
                if cand.is_dir() and cand.name.lower() == target_low and (cand / "HEAD").exists():
                    return cand
    return None
