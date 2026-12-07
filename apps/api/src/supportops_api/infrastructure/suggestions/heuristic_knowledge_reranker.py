import re
from collections.abc import Sequence

from supportops_api.application.response_suggestions import (
    KnowledgeReranker,
    RetrievedKnowledgeSource,
)
from supportops_api.domain.tickets import Ticket


class HeuristicKnowledgeReranker(KnowledgeReranker):
    async def rerank(
        self, ticket: Ticket, candidates: Sequence[RetrievedKnowledgeSource]
    ) -> list[RetrievedKnowledgeSource]:
        ticket_words = _words(f"{ticket.subject} {ticket.description}")
        tier_words = _words(ticket.customer_tier)

        def ranking_score(source: RetrievedKnowledgeSource) -> float:
            source_words = _words(source.content)
            shared_terms = sum(len(word) >= 4 for word in ticket_words & source_words)
            topic_bonus = 0.02 * min(shared_terms, 3)
            tier_bonus = 0.04 if tier_words and tier_words <= source_words else 0.0
            return source.relevance_score + topic_bonus + tier_bonus

        return sorted(candidates, key=ranking_score, reverse=True)


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower()))
