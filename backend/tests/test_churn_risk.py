"""Unit and API tests for the explainable rule-based churn risk engine."""

from types import SimpleNamespace
from unittest.mock import MagicMock
from bson import ObjectId
from fastapi.testclient import TestClient
from pymongo.database import Database

from app.api.dependencies import get_gemini_service
from app.core.config import Settings
from app.db.collections import ANALYSES_COLLECTION, CUSTOMERS_COLLECTION
from app.main import app
from app.schemas.analysis import MessageAnalysisResult
from app.services.churn_risk_service import ChurnRiskService, ChurnRiskWeights
from app.services.gemini_service import GeminiService


def _make_analysis(
    *,
    sentiment: str = "neutral",
    intent: str = "general_inquiry",
    main_issue: str = "General question",
    churn_indicators: list[str] | None = None,
    urgency: str = "low",
) -> MessageAnalysisResult:
    return MessageAnalysisResult(
        sentiment=sentiment,
        intent=intent,
        main_issue=main_issue,
        churn_indicators=churn_indicators or [],
        urgency=urgency,
        recommended_actions=["Follow up with customer"],
        summary=f"Summary: {main_issue}",
    )


def _create_customer(api_client: TestClient, name: str, email: str) -> str:
    resp = api_client.post(
        "/api/v1/customers",
        json={"name": name, "email": email, "company": "TestCo", "plan_tier": "pro"},
    )
    assert resp.status_code == 201
    return resp.json()["id"]


def _override_gemini_sequence(results: list[MessageAnalysisResult]) -> None:
    mock_client = MagicMock()
    mock_client.models.generate_content.side_effect = [
        SimpleNamespace(parsed=item, text=None) for item in results
    ]
    service = GeminiService(
        settings=Settings(_env_file=None, gemini_api_key="test-key", gemini_model="gemini-3.5-flash-lite"),
        client=mock_client,
    )
    app.dependency_overrides[get_gemini_service] = lambda: service


def test_zero_risk_positive_message(mock_db: Database) -> None:
    """Positive message with low urgency and no indicators should score 0 (low risk)."""
    engine = ChurnRiskService(db=mock_db)
    score, level, factors, explanation = engine.score_analysis(
        _make_analysis(sentiment="positive", urgency="low", churn_indicators=[])
    )
    assert score == 0
    assert level == "low"
    assert factors == []
    assert "0/100" in explanation


def test_category_boundary_thresholds_and_clamping(mock_db: Database) -> None:
    """Verify exact boundaries (0-30 low, 31-60 medium, 61-100 high) and 100 cap."""
    engine = ChurnRiskService(db=mock_db)
    assert engine.categorize_score(0) == "low"
    assert engine.categorize_score(30) == "low"
    assert engine.categorize_score(31) == "medium"
    assert engine.categorize_score(60) == "medium"
    assert engine.categorize_score(61) == "high"
    assert engine.categorize_score(100) == "high"

    # Trigger > 100 raw points: cancellation (30) + competitor (25) + billing (15) +
    # reliability (15) + negative (15) + critical (20) = 120 -> clamped to 100
    score, level, factors, explanation = engine.score_analysis(
        _make_analysis(
            sentiment="negative",
            urgency="critical",
            churn_indicators=[
                "threatened to cancel subscription",
                "evaluating competitor platform",
                "duplicate billing charge",
                "repeated export failures",
            ],
        )
    )
    assert score == 100
    assert level == "high"
    assert len(factors) == 6
    assert "capped at 100 from 120 raw points" in explanation


def test_custom_configurable_weights_and_deduplication(mock_db: Database) -> None:
    """Custom weights, duplicate rule prevention, blank filtering, and unmatched capping."""
    custom_weights = ChurnRiskWeights(
        cancellation=40,
        sentiment_negative=10,
        urgency_high=10,
        default_indicator=5,
        max_unmatched_indicators=2,
    )
    engine = ChurnRiskService(db=mock_db, weights=custom_weights)

    score, level, factors, _ = engine.score_analysis(
        _make_analysis(
            sentiment="negative",
            urgency="high",
            churn_indicators=[
                "   ",
                "wants to cancel account",
                "threatening cancellation next week",  # duplicate category -> ignored
                "unusual workflow complaint",          # unmatched #1 (+5)
                "team onboarding stall",               # unmatched #2 (+5)
                "third minor remark",                  # capped beyond max_unmatched_indicators=2
            ],
        )
    )
    # 40 (cancellation) + 5 + 5 (2 unmatched) + 10 (negative) + 10 (high) = 70
    assert score == 70
    assert level == "high"
    assert sum(f.weight for f in factors) == 70


def test_auto_recalculation_on_new_conversations_and_recency_trend(
    api_client: TestClient,
    mock_db: Database,
) -> None:
    """New conversations trigger Gemini analysis, store factors, and recalculate customer risk."""
    customer_id = _create_customer(api_client, "Elena Rostova", "elena@cloudpulse.dev")

    # Baseline before any conversations
    baseline = api_client.get(f"/api/v1/customers/{customer_id}/risk")
    assert baseline.status_code == 200
    assert baseline.json()["score"] == 0
    assert baseline.json()["risk_level"] == "low"
    assert baseline.json()["is_calibrated_probability"] is False
    assert "not a statistically calibrated churn probability" in baseline.json()["methodology_note"].lower()

    _override_gemini_sequence(
        [
            # Conversation 1: high-risk cancellation threat -> 30 + 25 + 15 + 20 = 90
            _make_analysis(
                sentiment="negative",
                intent="cancellation_request",
                main_issue="Repeated outages before renewal",
                churn_indicators=["wants to cancel", "evaluating competitor"],
                urgency="critical",
            ),
            # Conversation 2: second negative billing complaint -> 15 + 15 + 12 = 42, plus +10 trend bonus!
            _make_analysis(
                sentiment="negative",
                intent="billing_dispute",
                main_issue="Disputed invoice fee",
                churn_indicators=["billing overcharge"],
                urgency="high",
            ),
        ]
    )

    conv_1 = api_client.post(
        "/api/v1/conversations",
        json={
            "customer_id": customer_id,
            "channel": "support_ticket",
            "subject": "Export outage",
            "messages": [{"sender": "customer", "content": "Fix this or we cancel and move to a competitor."}],
        },
    )
    assert conv_1.status_code == 201

    risk_after_1 = api_client.get(f"/api/v1/customers/{customer_id}/risk").json()
    assert risk_after_1["score"] == 90
    assert risk_after_1["risk_level"] == "high"
    assert risk_after_1["analyzed_conversations_count"] == 1
    assert len(risk_after_1["contributing_factors"]) == 4

    # Verify stored in both `analyses` and `customers`
    assert mock_db[ANALYSES_COLLECTION].count_documents({"customer_id": ObjectId(customer_id)}) == 1
    cust_doc = mock_db[CUSTOMERS_COLLECTION].find_one({"_id": ObjectId(customer_id)})
    assert cust_doc["churn_risk"]["score"] == 90

    # Second negative conversation arrives -> recalculates with recency weighting + trend bonus
    conv_2 = api_client.post(
        "/api/v1/conversations",
        json={
            "customer_id": customer_id,
            "channel": "email",
            "subject": "Invoice error",
            "messages": [{"sender": "customer", "content": "Why were we overcharged again?"}],
        },
    )
    assert conv_2.status_code == 201

    risk_after_2 = api_client.get(f"/api/v1/risk/customers/{customer_id}").json()
    assert risk_after_2["analyzed_conversations_count"] == 2
    # Weighted avg of latest (42 * 1.0) + older (90 * 0.6) = 96 / 1.6 = 60, +10 trend = 70
    assert risk_after_2["score"] == 70
    assert risk_after_2["risk_level"] == "high"
    assert any(
        f["factor_key"] == "history:repeated_negative_trend"
        for f in risk_after_2["contributing_factors"]
    )


def test_manual_recalculation_and_list_assessments(api_client: TestClient) -> None:
    """POST /recalculate processes pending conversations and GET /risk/assessments filters/sorts."""
    low_cust = _create_customer(api_client, "Liam Patel", "liam@acme.co")
    high_cust = _create_customer(api_client, "Maya Lin", "maya@northstar.io")

    # Create a conversation while Gemini is offline (api_client default)
    pending_conv = api_client.post(
        "/api/v1/conversations",
        json={
            "customer_id": high_cust,
            "subject": "Considering cancellation",
            "messages": [{"sender": "customer", "content": "We plan to cancel next month."}],
        },
    )
    assert pending_conv.status_code == 201

    # Now enable Gemini and trigger recalculation
    _override_gemini_sequence(
        [
            _make_analysis(
                sentiment="negative",
                urgency="high",
                churn_indicators=["plan to cancel"],
                main_issue="Cancellation notice",
            ),
            _make_analysis(sentiment="positive", urgency="low", churn_indicators=[]),
        ]
    )

    recalc_high = api_client.post(f"/api/v1/customers/{high_cust}/risk/recalculate")
    assert recalc_high.status_code == 200
    assert recalc_high.json()["score"] == 57  # 30 + 15 + 12
    assert recalc_high.json()["risk_level"] == "medium"

    api_client.post(
        "/api/v1/conversations",
        json={
            "customer_id": low_cust,
            "subject": "Great onboarding",
            "messages": [{"sender": "customer", "content": "Everything works smoothly!"}],
        },
    )

    listed = api_client.get("/api/v1/risk/assessments", params={"risk_level": "medium"})
    assert listed.status_code == 200
    assert listed.json()["total"] == 1
    assert listed.json()["items"][0]["customer_id"] == high_cust


def test_risk_endpoints_error_handling(api_client: TestClient) -> None:
    """Invalid ObjectId -> 400; nonexistent customer -> 404."""
    assert api_client.get("/api/v1/customers/bad-id/risk").status_code == 400
    assert api_client.get(f"/api/v1/customers/{ObjectId()}/risk").status_code == 404
    assert api_client.post(f"/api/v1/risk/customers/{ObjectId()}/recalculate").status_code == 404
