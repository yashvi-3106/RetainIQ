"""Explainable rule-based churn risk scoring and recalculation service."""

from dataclasses import dataclass
from datetime import datetime, timezone
import logging
from typing import Any
from bson import ObjectId
from pymongo import DESCENDING
from pymongo.database import Database

from app.core.config import Settings, get_settings
from app.core.exceptions import ResourceNotFoundError
from app.db.collections import (
    ANALYSES_COLLECTION,
    CONVERSATIONS_COLLECTION,
    CUSTOMERS_COLLECTION,
)
from app.schemas.analysis import MessageAnalysisRequest, MessageAnalysisResult
from app.schemas.common import parse_object_id
from app.schemas.risk import (
    ContributingFactor,
    ConversationRiskAssessment,
    CustomerRiskAssessmentResponse,
    CustomerRiskSummary,
    HEURISTIC_METHODOLOGY_NOTE,
    RiskAssessmentListResponse,
    RiskCategoryLevel,
)
from app.services.analysis_service import AnalysisService

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class IndicatorRule:
    """Maps a set of keyword signals to an explainable churn risk rule."""

    key: str
    label: str
    keywords: tuple[str, ...]
    weight: int
    reason_template: str


@dataclass(frozen=True)
class ChurnRiskWeights:
    """Configurable weights and category boundaries for heuristic churn scoring."""

    cancellation: int = 30
    competitor: int = 25
    billing_friction: int = 15
    reliability: int = 15
    support_dissatisfaction: int = 12
    default_indicator: int = 10
    sentiment_negative: int = 15
    sentiment_neutral: int = 5
    sentiment_positive: int = 0
    urgency_critical: int = 20
    urgency_high: int = 12
    urgency_medium: int = 5
    urgency_low: int = 0
    repeat_negative_trend: int = 10
    low_max: int = 30
    medium_max: int = 60
    max_unmatched_indicators: int = 2
    recency_decay: float = 0.6

    @classmethod
    def from_settings(cls, settings: Settings | None = None) -> "ChurnRiskWeights":
        """Build weights from application Settings."""
        cfg = settings or get_settings()
        return cls(
            cancellation=cfg.churn_weight_cancellation,
            competitor=cfg.churn_weight_competitor,
            billing_friction=cfg.churn_weight_billing_friction,
            reliability=cfg.churn_weight_reliability,
            support_dissatisfaction=cfg.churn_weight_support_dissatisfaction,
            default_indicator=cfg.churn_weight_default_indicator,
            sentiment_negative=cfg.churn_weight_sentiment_negative,
            sentiment_neutral=cfg.churn_weight_sentiment_neutral,
            urgency_critical=cfg.churn_weight_urgency_critical,
            urgency_high=cfg.churn_weight_urgency_high,
            urgency_medium=cfg.churn_weight_urgency_medium,
            repeat_negative_trend=cfg.churn_weight_repeat_negative_trend,
            low_max=cfg.churn_low_max,
            medium_max=cfg.churn_medium_max,
        )

    def build_indicator_rules(self) -> tuple[IndicatorRule, ...]:
        """Return ordered indicator matching rules using configured weights."""
        return (
            IndicatorRule(
                key="indicator:explicit_cancellation",
                label="Explicit Cancellation Signal",
                keywords=(
                    "cancel",
                    "terminate",
                    "close account",
                    "end subscription",
                    "not renewing",
                    "non-renewal",
                    "stop using",
                    "leaving",
                ),
                weight=self.cancellation,
                reason_template="Customer expressed cancellation or non-renewal intent ('{signal}').",
            ),
            IndicatorRule(
                key="indicator:competitor_evaluation",
                label="Competitor / Alternative Evaluation",
                keywords=(
                    "competitor",
                    "alternative",
                    "switching",
                    "switch vendor",
                    "another vendor",
                    "another provider",
                    "migrate",
                    "moving to",
                    "evaluating other",
                ),
                weight=self.competitor,
                reason_template="Customer mentioned evaluating or switching to alternatives ('{signal}').",
            ),
            IndicatorRule(
                key="indicator:billing_or_pricing_friction",
                label="Billing or Pricing Friction",
                keywords=(
                    "overcharge",
                    "billing",
                    "refund",
                    "invoice",
                    "price",
                    "pricing",
                    "expensive",
                    "cost",
                    "charge",
                ),
                weight=self.billing_friction,
                reason_template="Billing or pricing dissatisfaction was detected ('{signal}').",
            ),
            IndicatorRule(
                key="indicator:reliability_or_outage",
                label="Product Reliability / Failure",
                keywords=(
                    "outage",
                    "down",
                    "broken",
                    "fail",
                    "bug",
                    "crash",
                    "unusable",
                    "data loss",
                    "error",
                ),
                weight=self.reliability,
                reason_template="Recurring reliability or product failure was reported ('{signal}').",
            ),
            IndicatorRule(
                key="indicator:support_dissatisfaction",
                label="Support Experience Dissatisfaction",
                keywords=(
                    "unresponsive",
                    "no reply",
                    "ignored",
                    "slow support",
                    "escalat",
                    "frustrat",
                    "disappoint",
                    "unacceptable",
                ),
                weight=self.support_dissatisfaction,
                reason_template="Support responsiveness frustration was detected ('{signal}').",
            ),
        )


class ChurnRiskService:
    """Evaluates Gemini signals using configurable rules and updates MongoDB."""

    def __init__(
        self,
        db: Database,
        analysis_service: AnalysisService | None = None,
        weights: ChurnRiskWeights | None = None,
    ) -> None:
        self.db = db
        self.customers = db[CUSTOMERS_COLLECTION]
        self.conversations = db[CONVERSATIONS_COLLECTION]
        self.analyses = db[ANALYSES_COLLECTION]
        self.analysis_service = analysis_service
        self.weights = weights or ChurnRiskWeights.from_settings()

    def categorize_score(self, score: int) -> RiskCategoryLevel:
        """Map a 0-100 heuristic score to low (0-30), medium (31-60), or high (61-100)."""
        if score <= self.weights.low_max:
            return "low"
        if score <= self.weights.medium_max:
            return "medium"
        return "high"

    def score_analysis(
        self,
        analysis: MessageAnalysisResult,
    ) -> tuple[int, RiskCategoryLevel, list[ContributingFactor], str]:
        """Compute an explainable 0-100 score and contributing factors for one analysis."""
        factors: list[ContributingFactor] = []
        rules = self.weights.build_indicator_rules()
        matched_rule_keys: set[str] = set()
        unmatched_count = 0

        for raw_indicator in analysis.churn_indicators:
            signal = raw_indicator.strip()
            if not signal:
                continue
            normalized = signal.lower()

            matched_rule = next(
                (rule for rule in rules if any(kw in normalized for kw in rule.keywords)),
                None,
            )
            if matched_rule is not None:
                if matched_rule.key in matched_rule_keys:
                    # Deduplicate same rule category within a single conversation
                    continue
                matched_rule_keys.add(matched_rule.key)
                if matched_rule.weight > 0:
                    factors.append(
                        ContributingFactor(
                            factor_key=matched_rule.key,
                            category="churn_indicator",
                            label=matched_rule.label,
                            matched_signal=signal,
                            weight=matched_rule.weight,
                            explanation=matched_rule.reason_template.format(signal=signal),
                        )
                    )
            else:
                if unmatched_count >= self.weights.max_unmatched_indicators:
                    continue
                unmatched_count += 1
                if self.weights.default_indicator > 0:
                    factors.append(
                        ContributingFactor(
                            factor_key=f"indicator:other_{unmatched_count}",
                            category="churn_indicator",
                            label="General Churn Signal",
                            matched_signal=signal,
                            weight=self.weights.default_indicator,
                            explanation=f"Gemini flagged churn indicator '{signal}'.",
                        )
                    )

        sentiment_weight_map = {
            "negative": self.weights.sentiment_negative,
            "neutral": self.weights.sentiment_neutral,
            "positive": self.weights.sentiment_positive,
        }
        sentiment_weight = sentiment_weight_map[analysis.sentiment]
        if sentiment_weight > 0:
            factors.append(
                ContributingFactor(
                    factor_key=f"sentiment:{analysis.sentiment}",
                    category="sentiment",
                    label=f"{analysis.sentiment.capitalize()} Sentiment",
                    matched_signal=analysis.sentiment,
                    weight=sentiment_weight,
                    explanation=(
                        f"Conversation sentiment was classified as '{analysis.sentiment}' "
                        f"(+{sentiment_weight} pts)."
                    ),
                )
            )

        urgency_weight_map = {
            "critical": self.weights.urgency_critical,
            "high": self.weights.urgency_high,
            "medium": self.weights.urgency_medium,
            "low": self.weights.urgency_low,
        }
        urgency_weight = urgency_weight_map[analysis.urgency]
        if urgency_weight > 0:
            factors.append(
                ContributingFactor(
                    factor_key=f"urgency:{analysis.urgency}",
                    category="urgency",
                    label=f"{analysis.urgency.capitalize()} Urgency",
                    matched_signal=analysis.urgency,
                    weight=urgency_weight,
                    explanation=(
                        f"Message urgency was assessed as '{analysis.urgency}' "
                        f"(+{urgency_weight} pts)."
                    ),
                )
            )

        raw_total = sum(factor.weight for factor in factors)
        clamped_score = max(0, min(100, int(raw_total)))
        risk_level = self.categorize_score(clamped_score)
        explanation = self._build_conversation_explanation(
            score=clamped_score,
            raw_total=raw_total,
            risk_level=risk_level,
            factors=factors,
        )
        return clamped_score, risk_level, factors, explanation

    @staticmethod
    def _build_conversation_explanation(
        *,
        score: int,
        raw_total: int,
        risk_level: RiskCategoryLevel,
        factors: list[ContributingFactor],
    ) -> str:
        """Create a human-readable explanation of a single conversation's score."""
        if not factors:
            return (
                f"Heuristic risk score is {score}/100 ({risk_level} risk). "
                "No churn indicators, negative sentiment, or elevated urgency were detected."
            )

        breakdown = "; ".join(f"{f.label} (+{f.weight})" for f in factors)
        cap_note = f" (capped at 100 from {raw_total} raw points)" if raw_total > 100 else ""
        return (
            f"Heuristic risk score is {score}/100{cap_note} ({risk_level} risk) "
            f"based on: {breakdown}."
        )

    @staticmethod
    def _format_conversation_transcript(conversation_doc: dict[str, Any]) -> str:
        """Flatten conversation messages into a readable prompt input for Gemini."""
        lines = [f"Subject: {conversation_doc.get('subject', 'N/A')}"]
        for msg in conversation_doc.get("messages", []):
            sender = str(msg.get("sender", "unknown")).upper()
            content = str(msg.get("content", "")).strip()
            if content:
                lines.append(f"[{sender}]: {content}")
        return "\n".join(lines)

    def assess_conversation_doc(
        self,
        customer_doc: dict[str, Any],
        conversation_doc: dict[str, Any],
    ) -> ConversationRiskAssessment:
        """Analyze a conversation with Gemini, score its risk, and persist to `analyses`."""
        if self.analysis_service is None:
            raise RuntimeError("AnalysisService is required to analyze a conversation.")

        transcript = self._format_conversation_transcript(conversation_doc)
        analysis = self.analysis_service.analyze_message(
            MessageAnalysisRequest(
                message=transcript,
                customer_name=customer_doc.get("name"),
                channel=conversation_doc.get("channel"),
                context=(
                    f"Plan tier: {customer_doc.get('plan_tier', 'unknown')}, "
                    f"Account status: {customer_doc.get('status', 'unknown')}"
                ),
            )
        )

        score, risk_level, factors, explanation = self.score_analysis(analysis)
        now = datetime.now(timezone.utc)
        conv_oid = conversation_doc["_id"]
        cust_oid = customer_doc["_id"]

        analysis_record = {
            "conversation_id": conv_oid,
            "customer_id": cust_oid,
            "sentiment": analysis.sentiment,
            "intent": analysis.intent,
            "main_issue": analysis.main_issue,
            "issues": [analysis.main_issue],
            "churn_indicators": analysis.churn_indicators,
            "urgency": analysis.urgency,
            "recommended_actions": analysis.recommended_actions,
            "summary": analysis.summary,
            "churn_risk_score": score,
            "churn_risk_level": risk_level,
            "risk_factors": [factor.label for factor in factors],
            "contributing_factors": [factor.model_dump() for factor in factors],
            "explanation": explanation,
            "methodology_note": HEURISTIC_METHODOLOGY_NOTE,
            "model": analysis.model,
            "created_at": conversation_doc.get("created_at", now),
            "updated_at": now,
        }

        existing = self.analyses.find_one({"conversation_id": conv_oid}, {"_id": 1})
        if existing is not None:
            self.analyses.update_one({"_id": existing["_id"]}, {"$set": analysis_record})
        else:
            self.analyses.insert_one(analysis_record)

        logger.info(
            "Stored churn analysis for conversation_id=%s customer_id=%s score=%d level=%s",
            conv_oid,
            cust_oid,
            score,
            risk_level,
        )

        return ConversationRiskAssessment(
            conversation_id=str(conv_oid),
            score=score,
            risk_level=risk_level,
            sentiment=analysis.sentiment,
            intent=analysis.intent,
            urgency=analysis.urgency,
            main_issue=analysis.main_issue,
            contributing_factors=factors,
            recommended_actions=analysis.recommended_actions,
            explanation=explanation,
            analyzed_at=now,
        )

    def recalculate_customer_risk(self, customer_id: str) -> CustomerRiskAssessmentResponse:
        """Recalculate and persist a customer's overall churn risk from stored analyses."""
        cust_oid = parse_object_id(customer_id, field_name="customer_id")
        customer_doc = self.customers.find_one({"_id": cust_oid})
        if customer_doc is None:
            raise ResourceNotFoundError("Customer", customer_id)

        recent_docs = list(
            self.analyses.find({"customer_id": cust_oid})
            .sort("created_at", DESCENDING)
            .limit(10)
        )

        now = datetime.now(timezone.utc)
        if not recent_docs:
            summary = CustomerRiskSummary(
                score=0,
                risk_level="low",
                contributing_factors=[],
                explanation=(
                    "Heuristic risk score is 0/100 (low risk) because no analyzed "
                    "conversations exist for this customer yet. "
                    f"{HEURISTIC_METHODOLOGY_NOTE}"
                ),
                analyzed_conversations_count=0,
                last_conversation_id=None,
                updated_at=now,
            )
            self.customers.update_one(
                {"_id": cust_oid},
                {"$set": {"churn_risk": summary.model_dump(), "updated_at": now}},
            )
            return self._build_customer_response(customer_doc, summary, [])

        recent_assessments = [self._doc_to_conversation_assessment(doc) for doc in recent_docs]
        weighted_sum = 0.0
        total_weight = 0.0
        for index, assessment in enumerate(recent_assessments):
            recency_weight = self.weights.recency_decay**index
            weighted_sum += assessment.score * recency_weight
            total_weight += recency_weight

        base_score = weighted_sum / total_weight if total_weight > 0 else 0.0

        # Combine latest conversation factors and check multi-conversation negative trend
        aggregated_factors = list(recent_assessments[0].contributing_factors)
        negative_or_indicator_count = sum(
            1
            for doc in recent_docs
            if doc.get("sentiment") == "negative" or len(doc.get("churn_indicators", [])) > 0
        )

        trend_bonus = 0
        if negative_or_indicator_count >= 2 and self.weights.repeat_negative_trend > 0:
            trend_bonus = self.weights.repeat_negative_trend
            aggregated_factors.append(
                ContributingFactor(
                    factor_key="history:repeated_negative_trend",
                    category="history_trend",
                    label="Repeated Negative / Risk Pattern",
                    matched_signal=(
                        f"{negative_or_indicator_count} of {len(recent_docs)} recent "
                        "conversations had negative sentiment or churn indicators"
                    ),
                    weight=trend_bonus,
                    explanation=(
                        f"Added +{trend_bonus} pts because {negative_or_indicator_count} recent "
                        "conversations showed ongoing dissatisfaction or churn signals."
                    ),
                )
            )

        final_score = max(0, min(100, int(round(base_score + trend_bonus))))
        risk_level = self.categorize_score(final_score)
        explanation = self._build_customer_explanation(
            customer_name=customer_doc["name"],
            final_score=final_score,
            risk_level=risk_level,
            recent_assessments=recent_assessments,
            factors=aggregated_factors,
            trend_bonus=trend_bonus,
        )

        summary = CustomerRiskSummary(
            score=final_score,
            risk_level=risk_level,
            contributing_factors=aggregated_factors,
            explanation=explanation,
            analyzed_conversations_count=self.analyses.count_documents({"customer_id": cust_oid}),
            last_conversation_id=str(recent_docs[0]["conversation_id"]),
            updated_at=now,
        )

        self.customers.update_one(
            {"_id": cust_oid},
            {"$set": {"churn_risk": summary.model_dump(), "updated_at": now}},
        )

        logger.info(
            "Recalculated customer churn risk customer_id=%s score=%d level=%s",
            customer_id,
            final_score,
            risk_level,
        )
        return self._build_customer_response(customer_doc, summary, recent_assessments)

    def process_new_conversation(self, conversation_id: str) -> CustomerRiskAssessmentResponse:
        """Analyze a newly created conversation and recalculate its customer's risk score."""
        conv_oid = parse_object_id(conversation_id, field_name="conversation_id")
        conversation_doc = self.conversations.find_one({"_id": conv_oid})
        if conversation_doc is None:
            raise ResourceNotFoundError("Conversation", conversation_id)

        cust_oid = conversation_doc["customer_id"]
        customer_doc = self.customers.find_one({"_id": cust_oid})
        if customer_doc is None:
            raise ResourceNotFoundError("Customer", str(cust_oid))

        self.assess_conversation_doc(customer_doc, conversation_doc)
        return self.recalculate_customer_risk(str(cust_oid))

    def recalculate_with_pending_conversations(
        self,
        customer_id: str,
        *,
        reanalyze_all: bool = False,
    ) -> CustomerRiskAssessmentResponse:
        """Analyze unanalyzed (or all) customer conversations, then recalculate risk."""
        cust_oid = parse_object_id(customer_id, field_name="customer_id")
        customer_doc = self.customers.find_one({"_id": cust_oid})
        if customer_doc is None:
            raise ResourceNotFoundError("Customer", customer_id)

        conversations = list(
            self.conversations.find({"customer_id": cust_oid}).sort("created_at", DESCENDING)
        )
        if conversations and self.analysis_service is not None:
            existing_analyzed_ids = {
                doc["conversation_id"]
                for doc in self.analyses.find({"customer_id": cust_oid}, {"conversation_id": 1})
            }
            for conv in conversations:
                if reanalyze_all or conv["_id"] not in existing_analyzed_ids:
                    self.assess_conversation_doc(customer_doc, conv)

        return self.recalculate_customer_risk(customer_id)

    def get_customer_risk(self, customer_id: str) -> CustomerRiskAssessmentResponse:
        """Retrieve a customer's stored risk assessment (or baseline 0 if unassessed)."""
        cust_oid = parse_object_id(customer_id, field_name="customer_id")
        customer_doc = self.customers.find_one({"_id": cust_oid})
        if customer_doc is None:
            raise ResourceNotFoundError("Customer", customer_id)

        recent_docs = list(
            self.analyses.find({"customer_id": cust_oid})
            .sort("created_at", DESCENDING)
            .limit(10)
        )
        recent_assessments = [self._doc_to_conversation_assessment(doc) for doc in recent_docs]

        stored_risk = customer_doc.get("churn_risk")
        if stored_risk is None:
            return self.recalculate_customer_risk(customer_id)

        summary = CustomerRiskSummary.model_validate(stored_risk)
        return self._build_customer_response(customer_doc, summary, recent_assessments)

    def list_risk_assessments(
        self,
        risk_level: RiskCategoryLevel | None = None,
        min_score: int | None = None,
        skip: int = 0,
        limit: int = 20,
    ) -> RiskAssessmentListResponse:
        """List customer risk assessments sorted by highest score first."""
        query: dict[str, Any] = {}
        if risk_level is not None:
            query["churn_risk.risk_level"] = risk_level
        if min_score is not None:
            query["churn_risk.score"] = {"$gte": min_score}

        total = self.customers.count_documents(query)
        cursor = (
            self.customers.find(query)
            .sort([("churn_risk.score", DESCENDING), ("created_at", DESCENDING)])
            .skip(skip)
            .limit(limit)
        )

        items: list[CustomerRiskAssessmentResponse] = []
        for customer_doc in cursor:
            stored = customer_doc.get("churn_risk")
            if stored is not None:
                summary = CustomerRiskSummary.model_validate(stored)
            else:
                summary = CustomerRiskSummary(
                    score=0,
                    risk_level="low",
                    contributing_factors=[],
                    explanation=(
                        "Heuristic risk score is 0/100 (low risk) because no analyzed "
                        "conversations exist for this customer yet."
                    ),
                    analyzed_conversations_count=0,
                    last_conversation_id=None,
                    updated_at=customer_doc.get("updated_at", datetime.now(timezone.utc)),
                )
            items.append(self._build_customer_response(customer_doc, summary, []))

        return RiskAssessmentListResponse(items=items, total=total, skip=skip, limit=limit)

    @staticmethod
    def _doc_to_conversation_assessment(doc: dict[str, Any]) -> ConversationRiskAssessment:
        """Convert a stored MongoDB `analyses` document into ConversationRiskAssessment."""
        raw_factors = doc.get("contributing_factors") or []
        factors = [ContributingFactor.model_validate(f) for f in raw_factors]
        raw_score = int(round(doc.get("churn_risk_score", 0)))
        raw_level = doc.get("churn_risk_level", "low")
        level: RiskCategoryLevel = raw_level if raw_level in ("low", "medium", "high") else "high"
        sentiment = doc.get("sentiment", "neutral")
        if sentiment not in ("positive", "neutral", "negative"):
            sentiment = "neutral"

        return ConversationRiskAssessment(
            conversation_id=str(doc["conversation_id"]),
            score=max(0, min(100, raw_score)),
            risk_level=level,
            sentiment=sentiment,
            intent=doc.get("intent", "unknown"),
            urgency=doc.get("urgency", "low"),
            main_issue=doc.get("main_issue") or (doc.get("issues") or ["Not recorded"])[0],
            contributing_factors=factors,
            recommended_actions=doc.get("recommended_actions", []),
            explanation=doc.get("explanation", ""),
            analyzed_at=doc.get("updated_at") or doc.get("created_at") or datetime.now(timezone.utc),
        )

    @staticmethod
    def _build_customer_explanation(
        *,
        customer_name: str,
        final_score: int,
        risk_level: RiskCategoryLevel,
        recent_assessments: list[ConversationRiskAssessment],
        factors: list[ContributingFactor],
        trend_bonus: int,
    ) -> str:
        """Generate a clear explanation of why the customer received their risk score."""
        latest = recent_assessments[0]
        factor_summary = (
            ", ".join(f"{f.label} (+{f.weight} pts)" for f in factors)
            if factors
            else "no active risk signals"
        )
        history_note = (
            f" Across {len(recent_assessments)} recent conversation(s) (recency-weighted), "
            f"the latest scored {latest.score}/100"
            + (f" with a +{trend_bonus} pt repeated-risk trend adjustment." if trend_bonus else ".")
        )
        return (
            f"{customer_name} received a heuristic churn risk score of {final_score}/100 "
            f"({risk_level} risk). Primary drivers: {factor_summary}.{history_note} "
            f"{HEURISTIC_METHODOLOGY_NOTE}"
        )

    @staticmethod
    def _build_customer_response(
        customer_doc: dict[str, Any],
        summary: CustomerRiskSummary,
        recent_conversations: list[ConversationRiskAssessment],
    ) -> CustomerRiskAssessmentResponse:
        return CustomerRiskAssessmentResponse(
            customer_id=str(customer_doc["_id"]),
            customer_name=customer_doc["name"],
            customer_email=customer_doc["email"],
            company=customer_doc.get("company"),
            score=summary.score,
            risk_level=summary.risk_level,
            contributing_factors=summary.contributing_factors,
            explanation=summary.explanation,
            methodology_note=summary.methodology_note,
            is_calibrated_probability=False,
            analyzed_conversations_count=summary.analyzed_conversations_count,
            recent_conversations=recent_conversations,
            updated_at=summary.updated_at,
        )
