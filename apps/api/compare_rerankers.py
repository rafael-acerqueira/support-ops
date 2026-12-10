import argparse
import asyncio
import os
from time import perf_counter

from supportops_api.infrastructure.database import AsyncSessionFactory, engine
from supportops_api.infrastructure.embeddings.factory import get_embedding_generator_from_env
from supportops_api.infrastructure.persistence import (
    PostgresDocumentChunkRepository,
    PostgresTicketRepository,
)
from supportops_api.infrastructure.suggestions import BasicTicketKnowledgeRetriever
from supportops_api.infrastructure.suggestions.cross_encoder_knowledge_reranker import (
    DEFAULT_CROSS_ENCODER_MODEL,
    create_cross_encoder_reranker,
)


CUTOFFS = (0.50, 0.45, 0.40)


async def compare(ticket_id: str, *, compare_cutoffs: bool = False) -> None:
    async with AsyncSessionFactory() as session:
        tickets = await PostgresTicketRepository(session).list_all()
        ticket = next((item for item in tickets if item.external_id == ticket_id), None)
        if ticket is None:
            raise SystemExit(f"Ticket not found: {ticket_id}")

        cutoff = (
            min(CUTOFFS)
            if compare_cutoffs
            else float(os.getenv("KNOWLEDGE_MIN_RELEVANCE_SCORE", "0.45"))
        )
        retriever = BasicTicketKnowledgeRetriever(
            PostgresDocumentChunkRepository(session),
            get_embedding_generator_from_env(),
            min_relevance_score=cutoff,
        )
        candidates = await retriever.retrieve(ticket, limit=50)

    if compare_cutoffs:
        print(f"{ticket.external_id}: {ticket.subject}")
        for threshold in CUTOFFS:
            eligible = [source for source in candidates if source.relevance_score >= threshold]
            print(f"Cutoff {threshold:.2f}: {len(eligible)} eligible")
            for position, source in enumerate(eligible[:3], 1):
                print(
                    f"  {position}. {source.document_name} / {source.document_version or '-'} "
                    f"chunk {source.chunk_index + 1} ({source.relevance_score:.0%})"
                )
        return

    print(f"{ticket.external_id}: {ticket.subject} | cutoff={cutoff} | {len(candidates)} candidates")
    if not candidates:
        return

    positions = []
    for label, model in (
        ("MiniLM", DEFAULT_CROSS_ENCODER_MODEL),
        ("BGE", "BAAI/bge-reranker-base"),
    ):
        started = perf_counter()
        reranker = await asyncio.to_thread(create_cross_encoder_reranker, model)
        load_ms = (perf_counter() - started) * 1000
        started = perf_counter()
        ranked = await reranker.rerank(ticket, candidates)
        rank_ms = (perf_counter() - started) * 1000
        positions.append({source.chunk_id: index for index, source in enumerate(ranked, 1)})
        print(f"{label}: load {load_ms:.0f} ms | rerank {rank_ms:.0f} ms")

    print("Vector | MiniLM | BGE | Match | Source (* in top 3)")
    for position, source in enumerate(candidates, 1):
        ranks = [position, *(mapping[source.chunk_id] for mapping in positions)]
        columns = " | ".join(f"{rank}{'*' if rank <= 3 else ''}" for rank in ranks)
        print(
            f"{columns} | {source.relevance_score:.0%} | "
            f"{source.document_name} / {source.document_version or '-'} "
            f"chunk {source.chunk_index + 1} ({source.chunk_id})"
        )


async def main(ticket_id: str, *, compare_cutoffs: bool) -> None:
    try:
        await compare(ticket_id, compare_cutoffs=compare_cutoffs)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Compare rerankers on the same retrieved chunks.")
    parser.add_argument("ticket_id", help="External ticket ID, e.g. RET-08")
    parser.add_argument(
        "--compare-cutoffs", action="store_true", help="Compare vector cutoffs 0.50, 0.45, and 0.40."
    )
    args = parser.parse_args()
    asyncio.run(main(args.ticket_id, compare_cutoffs=args.compare_cutoffs))
