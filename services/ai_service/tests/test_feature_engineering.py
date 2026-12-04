import pytest

from app.core.feature_config import active_feature_set_for_scope
from app.domain.log_feature_store import (
    historical_vectors_for_scope,
    historical_vectors_for_scope_matching_active,
)
from app.domain.scopes import AnalysisScope
from app.pipeline.spatial_anomaly_pipeline import (
    ResidentAnomalyPipeline,
    VisitorAnomalyPipeline,
)


def _visitor_ctx_focal_second():
    return {
        "security_id": "sec-1",
        "valid_until": "2026-04-13T12:00:00+00:00",
        "history_window_days": 30.0,
        "focal_record": {
            "id": "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb",
            "user_id": "11111111-1111-1111-1111-111111111111",
            "hashed_code": "abc123hash",
            "visitor_fullname": "Ada Visitor",
            "relationship_with_resident": "friend",
            "visit_time": "2026-04-12T23:00:00+00:00",
        },
    }


@pytest.mark.asyncio
async def test_visitor_scope_focal_not_mean_of_all_rows():
    pipeline = VisitorAnomalyPipeline()
    records = [
        {
            "id": "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
            "user_id": "11111111-1111-1111-1111-111111111111",
            "visitor_fullname": "Ada Visitor",
            "relationship_with_resident": "friend",
            "visit_time": "2026-04-10T10:00:00+00:00",
            "hashed_code": "abc123hash",
            "security_id": "sec-1",
        },
        {
            "id": "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb",
            "user_id": "11111111-1111-1111-1111-111111111111",
            "visitor_fullname": "Ada Visitor",
            "relationship_with_resident": "friend",
            "visit_time": "2026-04-12T23:00:00+00:00",
            "hashed_code": "abc123hash",
            "security_id": "sec-1",
        },
    ]
    ctx = _visitor_ctx_focal_second()
    feats = await pipeline.engineer_scope_features(
        AnalysisScope.VISITOR,
        records,
        ctx,
    )
    assert "visitor_time_since_last_visit" not in feats
    assert feats["visit_interarrival_time"] == pytest.approx(61.0)
    assert "hour_of_day" not in feats
    assert feats["relationship_transition"] == 0.0
    assert "visitor_total_visits" not in feats
    assert "guard_total_validations" not in feats


@pytest.mark.asyncio
async def test_resident_scope_uses_focal_hour():
    pipeline = ResidentAnomalyPipeline()
    records = [
        {
            "id": "a",
            "user_id": "resident-1",
            "access_time": "2026-04-01T08:00:00+00:00",
            "security_id": "sec-1",
        },
        {
            "id": "b",
            "user_id": "resident-1",
            "access_time": "2026-04-03T22:00:00+00:00",
            "security_id": "sec-1",
        },
    ]
    ctx = {
        "security_id": "sec-1",
        "user_id": "resident-1",
        "valid_until": "2026-04-04T00:00:00+00:00",
        "history_window_days": 30.0,
        "focal_record": {
            "id": "b",
            "user_id": "resident-1",
            "access_time": "2026-04-03T22:00:00+00:00",
        },
    }
    feats = await pipeline.engineer_scope_features(
        AnalysisScope.RESIDENT,
        records,
        ctx,
    )
    assert "resident_time_since_last_visit" not in feats
    assert feats["resident_intervisit_time"] == pytest.approx(62.0)
    assert "visit_interarrival_time" not in feats
    assert "hour_of_day" not in feats
    assert "resident_visit_frequency" not in feats
    assert "visitor_total_visits" not in feats
    assert "time_since_last_visit" not in feats


@pytest.mark.asyncio
async def test_engineer_only_invokes_keys_for_scope():
    pipeline = VisitorAnomalyPipeline()
    records = [{"id": "1", "visit_time": "2026-01-01T12:00:00Z"}]
    ctx = {
        "focal_record": records[0],
        "history_window_days": 30.0,
    }
    feats = await pipeline.engineer_scope_features(
        AnalysisScope.SECURITY,
        records,
        ctx,
    )
    assert set(feats.keys()) == {
        "guard_intervalidation_time",
        "guard_night_validation_share",
    }
    assert feats["guard_night_validation_share"] == 0.0


@pytest.mark.asyncio
async def test_guard_night_validation_share_counts_night_rows():
    pipeline = VisitorAnomalyPipeline()
    records = [
        {
            "id": "1",
            "visit_time": "2026-01-01T12:00:00Z",
            "security_id": "sec-1",
        },
        {
            "id": "2",
            "visit_time": "2026-01-02T23:00:00Z",
            "security_id": "sec-1",
        },
    ]
    ctx = {
        "security_id": "sec-1",
        "focal_record": records[1],
        "history_window_days": 30.0,
    }
    feats = await pipeline.engineer_scope_features(
        AnalysisScope.SECURITY,
        records,
        ctx,
    )
    assert feats["guard_night_validation_share"] == pytest.approx(0.5)
    assert feats["guard_intervalidation_time"] == pytest.approx(35.0)


@pytest.mark.asyncio
async def test_temporal_scope_only_focal_clock_features():
    pipeline = VisitorAnomalyPipeline()
    records = [
        {
            "id": "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb",
            "user_id": "11111111-1111-1111-1111-111111111111",
            "visitor_fullname": "Ada Visitor",
            "visit_time": "2026-04-12T23:00:00+00:00",
            "security_id": "sec-1",
        },
    ]
    ctx = {
        "security_id": "sec-1",
        "focal_record": records[0],
        "history_window_days": 30.0,
    }
    feats = await pipeline.engineer_scope_features(
        AnalysisScope.TEMPORAL,
        records,
        ctx,
    )
    assert set(feats.keys()) == {
        "hour_of_day",
        "day_of_week",
        "is_weekend",
        "visit_hour_bucket",
        "night_visit_flag",
    }
    assert feats["hour_of_day"] == 23.0
    assert feats["night_visit_flag"] == 1.0


def test_cap_prior_log_ids_for_lookup():
    from uuid import uuid4

    from app.domain.log_feature_store import cap_prior_log_ids_for_lookup

    ids = [uuid4() for _ in range(60)]
    capped = cap_prior_log_ids_for_lookup(ids, 50)
    assert capped == ids[-50:]


def test_trim_log_rows_caps_priors_keeps_focal():
    from uuid import uuid4

    from app.domain.log_feature_store import trim_log_rows_to_prior_cap

    focal_id = uuid4()
    focal = {"id": str(focal_id), "visit_time": "2026-04-12T12:00:00+00:00"}
    rows = [
        {
            "id": str(uuid4()),
            "visit_time": "2026-04-01T10:00:00+00:00",
        }
        for _ in range(40)
    ]
    rows.append(focal)
    trimmed = trim_log_rows_to_prior_cap(
        rows, focal, frozenset(), prior_cap=30
    )
    assert len(trimmed) == 31
    assert trimmed[-1]["id"] == str(focal_id)


def test_filter_log_rows_excludes_anomalous_keeps_focal():
    from uuid import uuid4

    from app.domain.log_feature_store import (
        filter_log_rows_excluding_anomalous,
    )

    focal_id = uuid4()
    bad_id = uuid4()
    ok_id = uuid4()
    focal = {"id": str(focal_id)}
    rows = [
        {"id": str(ok_id)},
        {"id": str(bad_id)},
        {"id": str(focal_id)},
    ]
    filtered = filter_log_rows_excluding_anomalous(
        rows, focal, frozenset({bad_id})
    )
    ids = {r["id"] for r in filtered}
    assert str(bad_id) not in ids
    assert str(ok_id) in ids
    assert str(focal_id) in ids


def test_historical_vectors_skip_anomalous_rows():
    stored = [
        {
            "is_anomalous": False,
            "features_security_specific": {"a": 1.0},
        },
        {
            "is_anomalous": True,
            "features_security_specific": {"a": 99.0},
        },
        {"features_security_specific": {"a": 2.0}},
    ]
    vecs = historical_vectors_for_scope(stored, AnalysisScope.SECURITY)
    assert vecs == [{"a": 1.0}, {"a": 2.0}]


def test_historical_vectors_matching_active_excludes_legacy_schema():
    active = active_feature_set_for_scope(AnalysisScope.SECURITY)
    legacy = {k: float(i) for i, k in enumerate(sorted(active))}
    stored = [
        {
            "is_anomalous": False,
            "features_security_specific": legacy,
        },
        {
            "is_anomalous": False,
            "features_security_specific": {
                "guard_total_validations": 10.0,
                "hour_of_day": 8.0,
            },
        },
    ]
    matched, excluded = historical_vectors_for_scope_matching_active(
        stored, AnalysisScope.SECURITY
    )
    assert len(matched) == 1
    assert excluded == 1
    assert set(matched[0].keys()) == active
