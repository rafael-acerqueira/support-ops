import asyncio
from collections.abc import Callable, Iterable, Sequence

from supportops_api.application.response_suggestions import (
    KnowledgeReranker,
    RetrievedKnowledgeSource,
)
from supportops_api.domain.tickets import Ticket

DEFAULT_CROSS_ENCODER_MODEL = "cross-encoder/ms-marco-MiniLM-L6-v2"


class CrossEncoderKnowledgeReranker(KnowledgeReranker):
    def __init__(self, predict: Callable[[list[tuple[str, str]]], Iterable[float]]) -> None:
        self._predict = predict

    async def rerank(
        self, ticket: Ticket, candidates: Sequence[RetrievedKnowledgeSource]
    ) -> list[RetrievedKnowledgeSource]:
        if len(candidates) < 2:
            return list(candidates)

        query = f"Plan: {ticket.customer_tier}\n{ticket.subject}\n{ticket.description}"
        pairs = [(query, source.content) for source in candidates]
        scores = await asyncio.to_thread(self._predict, pairs)
        scored_sources = sorted(
            zip(scores, candidates, strict=True), key=lambda item: item[0], reverse=True
        )
        return [source for _, source in scored_sources]


def create_cross_encoder_reranker(
    model_name: str = DEFAULT_CROSS_ENCODER_MODEL,
) -> CrossEncoderKnowledgeReranker:
    try:
        from sentence_transformers import CrossEncoder
    except ModuleNotFoundError as error:
        if error.name != "sentence_transformers":
            raise
        raise RuntimeError(
            "Cross-encoder reranking requires sentence-transformers."
        ) from error

    model = CrossEncoder(model_name, device="cpu")
    return CrossEncoderKnowledgeReranker(model.predict)
