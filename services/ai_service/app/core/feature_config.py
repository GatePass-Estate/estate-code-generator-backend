"""
Active feature sets per analysis scope and human-readable labels.

This module is the **single source of truth** for which features participate
in spatial anomaly scoring (Phase 0.5 schema refactor).

Design rules
------------
* **Active features** — engineered at ``/analyze`` time, persisted to the
  matching ``features_*`` JSON column, and required for exact-key historical
  vector matching.
* **Inactive features** — retired from scoring but kept in
  ``app.domain.features`` and pipeline helpers so legacy DB rows and future
  experiments remain readable. Inactive keys are filtered from result-page
  spider plots via :func:`is_active_feature`.
* **Temporal scope** — clock/calendar features live only under
  ``AnalysisScope.TEMPORAL`` (not duplicated in visitor/resident/security).

Retired feature rationale (finetuning session)
--------------------------------------------
* Cumulative window counts (``visitor_total_visits``, guard totals) — monotonic
  within a cohort; skew normals as history grows.
* Fixed-denominator ``*_frequency`` cadence proxies — same monotonic ceiling as
  raw counts (see inactive list).
* ``relationship_frequency`` — controlled by structured relationship input.
* Raw ``*_time_since_last_visit`` — penalised long gaps; product policy prefers
  rate/interarrival features instead (see inactive list).
"""

from __future__ import annotations

from app.domain import features as feat
from app.domain.scopes import AnalysisScope

# Retired from active scoring but preserved in code and stored JSON.
INACTIVE_FEATURES: frozenset[str] = frozenset(
    {
        feat.VISITOR_TOTAL_VISITS,
        feat.GUARD_TOTAL_VALIDATIONS,
        feat.GUARD_NIGHT_VALIDATIONS,
        feat.TIME_SINCE_LAST_VISIT,
        feat.RELATIONSHIP_FREQUENCY,
        feat.RESIDENT_TIME_SINCE_LAST_VISIT,
        feat.VISITOR_TIME_SINCE_LAST_VISIT,
        feat.VISITOR_WEEKLY_FREQUENCY,
        feat.RESIDENT_VISIT_FREQUENCY,
        feat.GUARD_NIGHT_VALIDATION_FREQUENCY,
    }
)

# Focal clock/calendar features — slice-invariant, scored once in TEMPORAL.
_TEMPORAL_FEATURES: tuple[str, ...] = (
    feat.HOUR_OF_DAY,
    feat.DAY_OF_WEEK,
    feat.IS_WEEKEND,
    feat.VISIT_HOUR_BUCKET,
    feat.NIGHT_VISIT_FLAG,
)

ACTIVE_FEATURES: dict[AnalysisScope, tuple[str, ...]] = {
    AnalysisScope.TEMPORAL: _TEMPORAL_FEATURES,
    AnalysisScope.VISITOR: (
        feat.VISIT_INTERARRIVAL_TIME,
        feat.RELATIONSHIP_TRANSITION,
    ),
    AnalysisScope.RESIDENT: (feat.RESIDENT_INTERVISIT_TIME,),
    AnalysisScope.SECURITY: (
        feat.GUARD_INTERVALIDATION_TIME,
        feat.GUARD_NIGHT_VALIDATION_SHARE,
    ),
    AnalysisScope.ESTATE_WIDE: (
        feat.VISIT_INTERARRIVAL_TIME,
        feat.GUARD_INTERVALIDATION_TIME,
        feat.GUARD_NIGHT_VALIDATION_SHARE,
    ),
}

FEATURE_LABELS: dict[str, str] = {
    feat.HOUR_OF_DAY: "Hour of the Day",
    feat.DAY_OF_WEEK: "Day of the Week",
    feat.IS_WEEKEND: "Weekend Visit",
    feat.VISIT_HOUR_BUCKET: "Visit Hour Bucket",
    feat.TIME_SINCE_LAST_VISIT: "Time Since Last Visit",
    feat.VISITOR_TIME_SINCE_LAST_VISIT: "Visitor Time Since Last Visit",
    feat.RESIDENT_TIME_SINCE_LAST_VISIT: "Resident Time Since Last Visit",
    feat.VISIT_INTERARRIVAL_TIME: "Visit Interarrival Time",
    feat.NIGHT_VISIT_FLAG: "Night Visit",
    feat.VISITOR_TOTAL_VISITS: "Visitor Total Visits",
    feat.VISITOR_WEEKLY_FREQUENCY: "Visitor Weekly Frequency",
    feat.RESIDENT_VISIT_FREQUENCY: "Resident Visit Frequency",
    feat.GUARD_TOTAL_VALIDATIONS: "Guard Total Validations",
    feat.GUARD_NIGHT_VALIDATIONS: "Guard Night Validations",
    feat.GUARD_NIGHT_VALIDATION_FREQUENCY: "Guard Night Validation Frequency",
    feat.GUARD_INTERVALIDATION_TIME: "Guard Intervalidation Time",
    feat.RESIDENT_INTERVISIT_TIME: "Resident Intervisit Time",
    feat.GUARD_NIGHT_VALIDATION_SHARE: "Guard Night Validation Share",
    feat.RELATIONSHIP_FREQUENCY: "Relationship Frequency",
    feat.RELATIONSHIP_TRANSITION: "Relationship Transition",
}


def active_features_for_scope(scope: AnalysisScope) -> tuple[str, ...]:
    """Ordered active feature keys for ``scope``."""
    return ACTIVE_FEATURES[scope]


def active_feature_set_for_scope(scope: AnalysisScope) -> frozenset[str]:
    """Active feature keys as a set (for historical-vector matching)."""
    return frozenset(ACTIVE_FEATURES[scope])


SCOPE_LABELS: dict[str, str] = {
    AnalysisScope.TEMPORAL.value: "Temporal",
    AnalysisScope.VISITOR.value: "Visitor",
    AnalysisScope.RESIDENT.value: "Resident",
    AnalysisScope.SECURITY.value: "Security",
    AnalysisScope.ESTATE_WIDE.value: "Estate Wide",
}


def feature_label(feature_name: str) -> str:
    """Human-readable label; falls back to title-cased key."""
    if feature_name in FEATURE_LABELS:
        return FEATURE_LABELS[feature_name]
    return feature_name.replace("_", " ").title()


def scope_label(scope_name: str) -> str:
    """Short human-readable scope label; falls back to title-cased key."""
    if scope_name in SCOPE_LABELS:
        return SCOPE_LABELS[scope_name]
    return scope_name.replace("_", " ").title()


def is_active_feature(feature_name: str) -> bool:
    """
    True when ``feature_name`` is active in at least one scope.

    Used by result-page builders to hide retired keys still present in
    historical prediction JSON (transparency payloads written before schema
    migration).
    """
    return feature_name not in INACTIVE_FEATURES and any(
        feature_name in keys for keys in ACTIVE_FEATURES.values()
    )
