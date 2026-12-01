"""Trim per-scope log slices after anomaly exclusion."""

from __future__ import annotations

from dataclasses import replace
from uuid import UUID

from app.core.spatial_anomaly_trace import trace
from app.domain.log_feature_store import trim_log_rows_to_prior_cap
from app.integrations.db_service_logs import LogHistorySlices

_SLICE_FIELDS = (
    "estate_wide",
    "visitor_specific",
    "resident_specific",
    "security_specific",
)


def trim_log_slices_after_anomaly_filter(
    log_slices: LogHistorySlices,
    anomalous_log_ids: frozenset[UUID],
    *,
    prior_cap: int,
) -> LogHistorySlices:
    """
    Filter anomalous rows and keep at most ``prior_cap`` priors plus the focal.

    Call after ``batch_lookup_anomaly_status`` on slices already fetched at
    ``SPATIAL_SCOPE_HISTORY_LIMIT``.
    """
    focal = log_slices.focal_record
    trim_updates: dict[str, list] = {}
    for field in _SLICE_FIELDS:
        rows = getattr(log_slices, field, []) or []
        if not rows:
            continue
        trim_updates[field] = trim_log_rows_to_prior_cap(
            rows,
            focal,
            anomalous_log_ids,
            prior_cap=prior_cap,
        )
    if not trim_updates:
        return log_slices
    if "estate_wide" in trim_updates:
        trim_updates["merged_full"] = trim_updates["estate_wide"]
    trace(
        "log-fetch-trim",
        "capped scope slices after anomaly filter",
        prior_cap=prior_cap,
        fields=sorted(trim_updates.keys()),
    )
    return replace(log_slices, **trim_updates)
