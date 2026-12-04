"""
Feature-store column mapping and historical-vector helpers (no HTTP).

Bridges db-service ``core.logfeatureengineering`` JSON columns to sklearn
detector inputs. Schema enforcement (exact active-key match) prevents legacy
rows from polluting reference matrices after finetuning migrations.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from app.core.feature_config import active_feature_set_for_scope
from app.domain.log_kind import LogKind
from app.domain.scopes import AnalysisScope
from app.core.spatial_anomaly_trace import trace

logger = logging.getLogger(__name__)


# ``AnalysisScope`` -> JSON column on ``core.logfeatureengineering``.
def parse_anchor_log_id(value: Any) -> UUID | None:
    """Parse a visitor/resident log row ``id`` field to UUID."""
    if value is None:
        return None
    try:
        return value if isinstance(value, UUID) else UUID(str(value))
    except ValueError:
        logger.warning("Skipping non-UUID log id %r", value)
        return None


def collect_slice_log_ids(
    log_slices: Any,
    scopes: Iterable[AnalysisScope],
) -> list[UUID]:
    """
    Unique log ids appearing in per-scope analysis and history lookup slices.

    Used to resolve ``is_anomalous`` before focal feature engineering.
    """
    seen: set[UUID] = set()
    out: list[UUID] = []
    for scope in scopes:
        for rows in (
            log_slices.rows_for_analysis_scope(scope),
            log_slices.rows_for_history_lookup(scope),
        ):
            for row in rows:
                lid = parse_anchor_log_id(row.get("id"))
                if lid is None or lid in seen:
                    continue
                seen.add(lid)
                out.append(lid)
    return out


def anomalous_anchor_ids_from_status_items(
    items: list[dict[str, Any]],
    log_kind: LogKind,
) -> frozenset[UUID]:
    """Log ids marked anomalous in a batch-status-lookup response."""
    key = (
        "visitor_log_id" if log_kind == LogKind.VISITOR else "resident_log_id"
    )
    out: set[UUID] = set()
    for row in items:
        if row.get("is_anomalous") is not True:
            continue
        lid = parse_anchor_log_id(row.get(key))
        if lid is not None:
            out.add(lid)
    return frozenset(out)


def _event_time_for_sort(rec: dict[str, Any]) -> datetime:
    """Primary event timestamp for ordering log rows (UTC)."""
    for key in ("visit_time", "access_time", "created_at"):
        raw = rec.get(key)
        if raw is None:
            continue
        if isinstance(raw, datetime):
            ts = raw if raw.tzinfo else raw.replace(tzinfo=timezone.utc)
            return ts
        if isinstance(raw, str):
            try:
                ts = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            except ValueError:
                continue
            return ts if ts.tzinfo else ts.replace(tzinfo=timezone.utc)
    return datetime.min.replace(tzinfo=timezone.utc)


def count_prior_log_rows(
    rows: list[dict[str, Any]],
    focal_record: dict[str, Any],
    anomalous_log_ids: frozenset[UUID],
) -> int:
    """Prior log count in a slice after excluding anomalous rows (not including focal)."""
    filtered = filter_log_rows_excluding_anomalous(
        rows, focal_record, anomalous_log_ids
    )
    return len(previous_anchor_log_ids(filtered, focal_record))


def trim_log_rows_to_prior_cap(
    rows: list[dict[str, Any]],
    focal_record: dict[str, Any],
    anomalous_log_ids: frozenset[UUID],
    *,
    prior_cap: int,
) -> list[dict[str, Any]]:
    """
    Keep the focal row and up to ``prior_cap`` chronologically prior rows.

    Applied after the anomaly filter so slices stay within the scoring budget.
    """
    filtered = filter_log_rows_excluding_anomalous(
        rows, focal_record, anomalous_log_ids
    )
    if prior_cap < 1 or not filtered:
        return filtered
    ordered = sorted(filtered, key=_event_time_for_sort)
    focal_id = parse_anchor_log_id(focal_record.get("id"))
    focal_s = None if focal_id is None else str(focal_id)
    focal_idx = len(ordered) - 1
    if focal_s is not None:
        for i, row in enumerate(ordered):
            rid = parse_anchor_log_id(row.get("id"))
            if rid is not None and str(rid) == focal_s:
                focal_idx = i
                break
    start = max(0, focal_idx - prior_cap)
    return ordered[start : focal_idx + 1]


def filter_log_rows_excluding_anomalous(
    rows: list[dict[str, Any]],
    focal_record: dict[str, Any],
    anomalous_log_ids: frozenset[UUID],
) -> list[dict[str, Any]]:
    """
    Drop prior log rows flagged anomalous in the feature store.

    The focal anchor row is always retained.
    """
    if not anomalous_log_ids:
        return list(rows)
    focal_id = parse_anchor_log_id(focal_record.get("id"))
    focal_s = None if focal_id is None else str(focal_id)
    kept: list[dict[str, Any]] = []
    for row in rows:
        rid = parse_anchor_log_id(row.get("id"))
        if focal_s is not None and rid is not None and str(rid) == focal_s:
            kept.append(row)
            continue
        if rid is not None and rid in anomalous_log_ids:
            continue
        kept.append(row)
    return kept


FEATURE_JSON_COLUMN: dict[AnalysisScope, str] = {
    AnalysisScope.TEMPORAL: "features_temporal",
    AnalysisScope.VISITOR: "features_visitor_specific",
    AnalysisScope.RESIDENT: "features_resident_specific",
    AnalysisScope.SECURITY: "features_security_specific",
    AnalysisScope.ESTATE_WIDE: "features_estate_wide",
}


def previous_anchor_log_ids(
    scope_rows: list[dict[str, Any]],
    focal_record: dict[str, Any],
) -> list[UUID]:
    """
    Collect ``id`` values from ``scope_rows`` except the focal anchor row.

    Non-UUID ids are skipped with a warning. Used to batch-load engineered
    features for the cohort preceding the current validation.
    """
    fid = focal_record.get("id")
    focal_s = None if fid is None else str(fid)
    out: list[UUID] = []
    for r in scope_rows:
        rid = r.get("id")
        if rid is None:
            continue
        if focal_s is not None and str(rid) == focal_s:
            continue
        try:
            out.append(rid if isinstance(rid, UUID) else UUID(str(rid)))
        except ValueError:
            logger.warning("Skipping non-UUID log id %r", rid)
    return out


def cap_prior_log_ids_for_lookup(
    log_ids: list[UUID], limit: int
) -> list[UUID]:
    """Keep the most recent ``limit`` prior anchors (list assumed chronological)."""
    if limit < 1 or len(log_ids) <= limit:
        return list(log_ids)
    return log_ids[-limit:]


def historical_vectors_for_scope(
    stored_items: list[dict[str, Any]],
    scope: AnalysisScope,
) -> list[dict[str, float]]:
    """
    Extract the JSON feature blob for ``scope`` from each db-service row.

    Rows marked ``is_anomalous`` (when present) are skipped so they are not
    used as reference vectors. Rows missing the column or with a non-dict
    value are skipped. Floats are coerced for downstream numpy / sklearn use.
    """
    col = FEATURE_JSON_COLUMN[scope]
    vectors: list[dict[str, float]] = []
    for row in stored_items:
        if row.get("is_anomalous") is True:
            continue
        blob = row.get(col)
        if not isinstance(blob, dict):
            continue
        vectors.append({str(k): float(v) for k, v in blob.items()})
    return vectors


def filter_vectors_by_active_keys(
    vectors: list[dict[str, float]],
    active_keys: frozenset[str],
) -> tuple[list[dict[str, float]], int]:
    """
    Keep only vectors whose keys **exactly** match ``active_keys``.

    Partial or legacy schemas (e.g. rows still carrying retired
    ``time_since_last_visit`` keys) are excluded rather than zero-imputed.
    sklearn preprocessing would otherwise union all keys and dilute distances.

    Returns:
        ``(matched_vectors, excluded_count)``
    """
    if not active_keys:
        return [], len(vectors)
    matched: list[dict[str, float]] = []
    excluded = 0
    for vector in vectors:
        if frozenset(vector.keys()) == active_keys:
            matched.append(vector)
        else:
            excluded += 1
    if excluded:
        logger.debug(
            "Excluded %s historical vector(s) with schema mismatch "
            "(expected keys=%s)",
            excluded,
            sorted(active_keys),
        )
    return matched, excluded


def historical_vectors_for_scope_matching_active(
    stored_items: list[dict[str, Any]],
    scope: AnalysisScope,
) -> tuple[list[dict[str, float]], int]:
    """
    Load scope vectors and retain only rows matching the active feature schema.
    """
    raw = historical_vectors_for_scope(stored_items, scope)
    active = active_feature_set_for_scope(scope)
    matched, excluded = filter_vectors_by_active_keys(raw, active)
    trace(
        f"history-filter:{scope.value}",
        "schema-matched historical vectors",
        raw_vectors_count=len(raw),
        matched_count=len(matched),
        excluded_schema_mismatch_count=excluded,
        expected_keys=sorted(active),
    )
    return matched, excluded
