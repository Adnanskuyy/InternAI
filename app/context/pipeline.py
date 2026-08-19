import logging
import time

from pydantic import BaseModel, Field

from app.context.classifier import Classification, LexiconClassifier
from app.context.resolver import ContextResolver
from app.context.rewriter import Rewriter, RuleBasedRewriter
from app.context.state import ConversationState, ConversationStore, TurnRecord
from app.rag.pipeline import AnswerPipeline, AnswerResult
from app.retrieval.retriever import RetrievalHit, fetch_by_source_id

logger = logging.getLogger(__name__)


class TurnResult(BaseModel):
    conversation_id: str
    turn_index: int
    resolution_kind: str
    detected_follow_up: bool
    standalone_question: str | None = None
    classification: Classification
    evidence_ids: list[str] = Field(default_factory=list)
    resolved_evidence_ids: list[str] = Field(default_factory=list)
    hits: list[RetrievalHit] = Field(default_factory=list)
    elapsed_ms: float | None = None
    answer: AnswerResult | None = None


class ConversationPipeline:
    def __init__(
        self,
        store: ConversationStore,
        retriever,
        *,
        classifier: LexiconClassifier | None = None,
        resolver: ContextResolver | None = None,
        rewriter: Rewriter | None = None,
        answerer: AnswerPipeline | None = None,
    ):
        self.store = store
        self.retriever = retriever
        self.classifier = classifier or LexiconClassifier()
        self.resolver = resolver or ContextResolver()
        self.rewriter = rewriter or RuleBasedRewriter()
        self.answerer = answerer

    def ask(self, conversation_id: str, question: str) -> TurnResult:
        started = time.perf_counter()
        state = self.store.load(conversation_id) or ConversationState(
            conversation_id=conversation_id
        )
        language = self.classifier.detect_language(question)
        classification = self.classifier.classify(
            question, language=language, previous_topic=state.active_topic
        )
        outcome = self.resolver.resolve(question, state, classification=classification)
        rewrite = self.rewriter.rewrite(question, outcome, classification, state)

        hits: list[RetrievalHit] = []
        if outcome.resolution_kind == "evidence_reference":
            for source_id in outcome.resolved_evidence_ids:
                hit = fetch_by_source_id(
                    self.retriever.client,
                    collection=self.retriever.collection,
                    source_id=source_id,
                )
                if hit is None:
                    logger.warning(
                        "conversation %s: resolved evidence id missing from index: %s",
                        conversation_id,
                        source_id,
                    )
                else:
                    hits.append(hit)
            evidence_ids = [h.source_id for h in hits]
        else:
            query = rewrite.standalone_question or question
            hits = self.retriever.search(query, top_k=10)
            evidence_ids = [h.source_id for h in hits]

        answer = None
        if self.answerer is not None:
            answer = self.answerer.answer(
                question, hits, language=language, conversation_id=conversation_id
            )

        turn = TurnRecord(
            turn_index=len(state.turns),
            raw_question=question,
            language=language,
            classification=classification.model_dump(),
            detected_follow_up=outcome.is_follow_up,
            standalone_question=rewrite.standalone_question,
            evidence_ids=evidence_ids,
        )
        state.turns.append(turn)
        if outcome.resolution_kind != "evidence_reference":
            state.last_evidence_ids = list(evidence_ids)
            state.active_sources = sorted({h.source_key for h in hits})
            if classification.topic is not None:
                state.active_topic = classification.topic
                state.active_issue = classification.issue
        self.store.save(state)
        return TurnResult(
            conversation_id=conversation_id,
            turn_index=turn.turn_index,
            resolution_kind=outcome.resolution_kind,
            detected_follow_up=outcome.is_follow_up,
            standalone_question=rewrite.standalone_question,
            classification=classification,
            evidence_ids=evidence_ids,
            resolved_evidence_ids=outcome.resolved_evidence_ids,
            hits=hits,
            elapsed_ms=(time.perf_counter() - started) * 1000,
            answer=answer,
        )
