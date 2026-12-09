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


async def compare(ticket_id: str) -> None:
    async with AsyncSessionFactory() as session:
        tickets = await PostgresTicketRepository(session).list_all()
        ticket = next((item for item in tickets if item.external_id == ticket_id), None)
        if ticket is None:
            raise SystemExit(f"Ticket not found: {ticket_id}")

        cutoff = float(os.getenv("KNOWLEDGE_MIN_RELEVANCE_SCORE", "0.45"))
        retriever = BasicTicketKnowledgeRetriever(
            PostgresDocumentChunkRepository(session),
            get_embedding_generator_from_env(),
            min_relevance_score=cutoff,
        )
        candidates = await retriever.retrieve(ticket, limit=50)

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


async def main(ticket_id: str) -> None:
    try:
        await compare(ticket_id)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Compare rerankers on the same retrieved chunks.")
    parser.add_argument("ticket_id", help="External ticket ID, e.g. RET-08")
    asyncio.run(main(parser.parse_args().ticket_id))
