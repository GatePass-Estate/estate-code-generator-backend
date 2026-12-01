"""Persist feature vectors and prediction payloads in db-service."""

from __future__ import annotations

import logging
from typing import Any, Literal
from uuid import UUID

import httpx

from app.core.config import Settings
from app.core.exceptions import FeatureStoreError
from app.domain.anomaly_types import AnomalyType
from app.domain.log_feature_store import (
    FEATURE_JSON_COLUMN,
    anomalous_anchor_ids_from_status_items,
)
from app.domain.log_kind import LogKind
from app.integrations.db_service_logs import _db_url
from app.models.code_validation import CodeValidationPayload
from app.core.spatial_anomaly_trace import trace

logger = logging.getLogger(__name__)

_SCOPE_VALUE_TO_UPSERT_KEY: dict[str, str] = {
    scope.value: col for scope, col in FEATURE_JSON_COLUMN.items()
}
_PREDICTION_TYPE_BY_ANOMALY: dict[AnomalyType, str] = {
    # Keep these values aligned with db-service enum ``PredictionType``.
    AnomalyType.VISITOR: "VisitorAnomalyRealtime",
    AnomalyType.RESIDENT: "ResidentAnomalyRealtime",
}


def log_kind_from_slices_source(
    source: Literal["visitor_log", "resident_log"],
) -> LogKind:
    """
    Map log slice origin to the ``LogKind`` used for feature-store FK filters.

    Visitor log slices use visitor log ids; resident log slices use resident log ids.
    """
    return LogKind.VISITOR if source == "visitor_log" else LogKind.RESIDENT


async def batch_lookup_engineered_features(
    client: httpx.AsyncClient,
    settings: Settings,
    *,
    log_ids: list[UUID],
    anomaly_type: AnomalyType,
    log_kind: LogKind,
) -> list[dict[str, Any]]:
    """
    POST ``/logfeatureengineering/batch-lookup`` and return raw row dicts.

    Raises:
        FeatureStoreError: On transport failure or non-success HTTP status.
    """
    if not log_ids:
        trace(
            "feature-store-lookup",
            "no prior log ids — skipping batch lookup",
        )
        return []
    url = _db_url(
        settings, "api/v1/codeservice/logfeatureengineering/batch-lookup"
    )
    payload = {
        "log_ids": [str(x) for x in log_ids],
        "anomaly_type": anomaly_type.value,
        "log_kind": log_kind.value,
    }
    try:
        response = await client.post(url, json=payload)
        response.raise_for_status()
    except httpx.RequestError as exc:
        raise FeatureStoreError(
            f"db-service feature batch-lookup failed: {exc}",
        ) from exc
    except httpx.HTTPStatusError as exc:
        raise FeatureStoreError(
            f"db-service feature batch-lookup HTTP error: {exc}",
            status_code=502,
        ) from exc
    data = response.json()
    items = data.get("items") or []
    if not isinstance(items, list):
        return []
    rows = [x for x in items if isinstance(x, dict)]
    trace(
        "feature-store-lookup",
        "batch-lookup response",
        rows_returned=len(rows),
        row_log_ids=[
            r.get("visitor_log_id") or r.get("resident_log_id") for r in rows
        ],
    )
    return rows


async def batch_lookup_anomaly_status(
    client: httpx.AsyncClient,
    settings: Settings,
    *,
    log_ids: list[UUID],
    anomaly_type: AnomalyType,
    log_kind: LogKind,
) -> frozenset[UUID]:
    """
    POST ``/logfeatureengineering/batch-status-lookup``.

    Returns log ids with a feature-store row and ``is_anomalous=true``.
    """
    if not log_ids:
        return frozenset()
    url = _db_url(
        settings,
        "api/v1/codeservice/logfeatureengineering/batch-status-lookup",
    )
    payload = {
        "log_ids": [str(x) for x in log_ids],
        "anomaly_type": anomaly_type.value,
        "log_kind": log_kind.value,
    }
    try:
        response = await client.post(url, json=payload)
        response.raise_for_status()
    except httpx.RequestError as exc:
        raise FeatureStoreError(
            f"db-service feature batch-status-lookup failed: {exc}",
        ) from exc
    except httpx.HTTPStatusError as exc:
        raise FeatureStoreError(
            f"db-service feature batch-status-lookup HTTP error: {exc}",
            status_code=502,
        ) from exc
    data = response.json()
    items = data.get("items") or []
    if not isinstance(items, list):
        return frozenset()
    rows = [x for x in items if isinstance(x, dict)]
    anomalous = anomalous_anchor_ids_from_status_items(rows, log_kind)
    trace(
        "feature-store-status",
        "batch-status-lookup response",
        ids_requested=len(log_ids),
        rows_returned=len(rows),
        anomalous_count=len(anomalous),
    )
    return anomalous


async def upsert_focal_engineered_features(
    client: httpx.AsyncClient,
    settings: Settings,
    *,
    code_validation: CodeValidationPayload,
    anomaly_type: AnomalyType,
    features_by_scope_value: dict[str, dict[str, float]],
    log_kind: LogKind,
    is_anomalous: bool | None = False,
    prediction_result: dict[str, Any] | None = None,
    features_only: bool = False,
) -> str | None:
    """
    POST ``/logfeatureengineering/upsert`` for the focal log anchor.

    Updates the existing row when one already exists for
    ``(visitor_log_id|resident_log_id, anomaly_type)``; otherwise inserts.
    Feature JSON columns are replaced in full when supplied.

    When ``features_only=True``, only feature columns are sent so existing
    ``is_anomalous`` and prediction rows are left unchanged unless
    ``is_anomalous`` is explicitly set.

    Returns:
        The persisted ``prediction_result`` id as a string, or ``None`` if
        the upsert response did not include one.

    Raises:
        FeatureStoreError: On failure.
    """
    url = _db_url(settings, "api/v1/codeservice/logfeatureengineering/upsert")
    body: dict[str, Any] = {
        "anomaly_type": anomaly_type.value,
        "log_kind": log_kind.value,
    }
    if is_anomalous is not None:
        body["is_anomalous"] = is_anomalous
    if not features_only and prediction_result is not None:
        body["prediction_type"] = _PREDICTION_TYPE_BY_ANOMALY[anomaly_type]
        body["prediction_result"] = {"result": prediction_result}
    if code_validation.visitor_log_id is not None:
        body["visitor_log_id"] = str(code_validation.visitor_log_id)
    else:
        body["resident_log_id"] = str(code_validation.resident_log_id)
    for scope_val, feats in features_by_scope_value.items():
        key = _SCOPE_VALUE_TO_UPSERT_KEY.get(scope_val)
        if key is not None:
            body[key] = feats
    trace(
        "feature-store-upsert",
        "persist focal features"
        if features_only
        else "persist focal features + prediction",
        log_kind=log_kind.value,
        is_anomalous=is_anomalous,
        final_score=(
            prediction_result.get("final_score")
            if isinstance(prediction_result, dict)
            else None
        ),
        scopes=list(features_by_scope_value.keys()),
    )
    try:
        response = await client.post(url, json=body)
        response.raise_for_status()
    except httpx.RequestError as exc:
        raise FeatureStoreError(
            f"db-service feature upsert failed: {exc}",
        ) from exc
    except httpx.HTTPStatusError as exc:
        raise FeatureStoreError(
            f"db-service feature upsert HTTP error: {exc}",
            status_code=502,
        ) from exc
    data = response.json() if response.content else {}
    pred_id = (
        data.get("prediction_result_id") if isinstance(data, dict) else None
    )
    return str(pred_id) if pred_id else None
