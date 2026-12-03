"""
Shared Row-Count Conservation (Attrition) Record Builders
=========================================================
Builds strict non-negative attrition conservation dictionaries satisfying the
Empirical Integrity Gate (`n_raw - n_excluded == n_final`).
"""

from __future__ import annotations

from typing import Any


def make_attrition_record(stage: str, n_raw: int, n_final: int, note: str = "") -> dict[str, Any]:
    """Return a validated attrition conservation record with exact integer conservation."""
    raw_i = int(n_raw)
    final_i = int(n_final)
    excl_i = raw_i - final_i
    if raw_i < 0 or final_i < 0 or excl_i < 0:
        raise ValueError(
            f"Invalid attrition conservation for stage='{stage}': "
            f"n_raw={raw_i}, n_final={final_i}, n_excluded={excl_i}"
        )
    return {
        "stage": str(stage),
        "n_raw": raw_i,
        "n_excluded": excl_i,
        "n_final": final_i,
        "note": note,
    }
