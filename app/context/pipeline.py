from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from app.context.resolver import (
    KIND_CONTEXT_SWITCH,
    KIND_EVIDENCE_REFERENCE,
    KIND_FIRST_TURN,
    ContextResolver,
)
from app.context.rewriter import Rewriter, RuleBasedRewriter
from app.context.state import ConversationState, ConversationStore, TurnRecord
from app.rag.answer_models import AnswerResult
from app.rag.evidence import Evidence, build_evidences
from app.rag.query_analyzer import QueryAnalysis, classify_query
from app.retrieval.base import RetrievalHit
from app.retrieval.language import detect_language

if TYPE_CHECKING:
    from app.rag.pipeline import AnswerPipeline

MAX_EVIDENCE_IDS = 10


@dataclass
class TurnResult:
    conversation_id: str
    turn_index: int
    resolution_kind: str
    detected_follow_up: bool
    standalone_question: str | None
    reference_type: str | None
    resolved_evidence_ids: list[str]
    evidence_ids: list[str]
    last_evidence_ids: list[str]
    classification: QueryAnalysis
    hits: list[RetrievalHit] = field(default_factory=list)
    evidences: list[Evidence] = field(default_factory=list)
    elapsed_ms: float = 0.0
    answer: AnswerResult | None = None


def _dedupe(source_ids: list[str]) -> list[str]:
    seen: set[str] = set()
    unique: list[str] = []
    for source_id in source_ids:
        if source_id not in seen:
            seen.add(source_id)
            unique.append(source_id)
    return unique


class ConversationPipeline:
    def __init__(
        self,
        retriever,
        store: ConversationStore,
        topics: dict[str, dict],
        *,
        rewriter: Rewriter | None = None,
        top_k: int = 10,
        answerer: AnswerPipeline | None = None,
    ) -> None:
        self._retriever = retriever
        self._store = store
        self._topics = topics
        self._resolver = ContextResolver()
        self._rewriter = rewriter or RuleBasedRewriter()
        self._top_k = top_k
        self._answerer = answerer

    def ask(
        self,
        conversation_id: str,
        question: str,
        *,
        lang: str | None = None,
        sources: list[str] | None = None,
    ) -> TurnResult:
        """Answer one turn.

        ``sources`` is an explicit per-request source preference (§25 / W8 D2):
        when not ``None`` it overrides the classification-derived
        ``state.active_sources`` on every turn and is recorded in
        ``TurnRecord.sources``. It is metadata only — retrieval is unchanged.
        ``sources=None`` keeps the pre-W8 behavior exactly.
        """
        started = time.perf_counter()
        state = self._store.load(conversation_id)
        if state is None:
            state = ConversationState(conversation_id=conversation_id)
        classification = classify_query(question, self._topics)
        language = lang or detect_language(question)
        resolution = self._resolver.resolve(question, state, classification)
        rewrite = self._rewriter.rewrite(question, resolution, state, language)
        standalone_question = rewrite.standalone_question

        if resolution.resolution_kind == KIND_EVIDENCE_REFERENCE:
            hits: list[RetrievalHit] = []
            for source_id in resolution.resolved_evidence_ids:
                hit = self._retriever.fetch_by_source_id(source_id)
                if hit is None:
                    print(f"[context] evidence id not found: {source_id}")
                    continue
                hits.append(hit)
        else:
            hits = self._retriever.search(standalone_question or question, top_k=self._top_k)

        evidence_ids = _dedupe([hit.source_id for hit in hits])[:MAX_EVIDENCE_IDS]
        evidences = build_evidences(hits, limit=MAX_EVIDENCE_IDS)

        if resolution.resolution_kind in (KIND_FIRST_TURN, KIND_CONTEXT_SWITCH):
            state.active_topic = classification.topic
            state.active_issue = classification.issue
            state.active_sources = list(classification.source_preference or [])
        if sources is not None:
            # Explicit request preference wins over classification on every turn.
            state.active_sources = list(sources)
        if resolution.resolution_kind != KIND_EVIDENCE_REFERENCE:
            state.last_evidence_ids = list(evidence_ids)
        state.turns.append(
            TurnRecord(
                turn_index=len(state.turns) + 1,
                question=question,
                standalone_question=standalone_question,
                resolution_kind=resolution.resolution_kind,
                reference_type=resolution.reference_type,
                evidence_ids=list(evidence_ids),
                topic=state.active_topic,
                issue=state.active_issue,
                sources=list(state.active_sources),
            )
        )
        self._store.save(state)
        answer = None
        if self._answerer is not None:
            answer = self._answerer.answer(
                question,
                list(evidences),
                language=language,
                conversation_id=conversation_id,
            )
        return TurnResult(
            conversation_id=conversation_id,
            turn_index=len(state.turns),
            resolution_kind=resolution.resolution_kind,
            detected_follow_up=resolution.is_follow_up,
            standalone_question=standalone_question,
            reference_type=resolution.reference_type,
            resolved_evidence_ids=list(resolution.resolved_evidence_ids),
            evidence_ids=list(evidence_ids),
            last_evidence_ids=list(state.last_evidence_ids),
            classification=classification,
            hits=list(hits),
            evidences=list(evidences),
            elapsed_ms=(time.perf_counter() - started) * 1000,
            answer=answer,
        )
