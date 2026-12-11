import argparse
import asyncio
import json
from pathlib import Path

from supportops_api.infrastructure.database import AsyncSessionFactory, engine
from supportops_api.infrastructure.embeddings.factory import get_embedding_generator_from_env
from supportops_api.infrastructure.persistence import (
    PostgresDocumentChunkRepository,
    PostgresTicketRepository,
)
from supportops_api.infrastructure.suggestions import (
    BasicTicketKnowledgeRetriever,
    get_response_suggestion_generator_from_env,
)

DATASET = Path(__file__).resolve().parents[2] / "docs" / "grounded-draft-evaluation.json"


async def evaluate(dataset: dict, ticket_id: str | None) -> list[dict]:
    cases = [case for case in dataset["cases"] if ticket_id in (None, case["ticket_id"])]
    if not cases:
        raise SystemExit(f"Case not found in dataset: {ticket_id}")

    async with AsyncSessionFactory() as session:
        tickets = {
            ticket.external_id: ticket for ticket in await PostgresTicketRepository(session).list_all()
        }
        missing = [case["ticket_id"] for case in cases if case["ticket_id"] not in tickets]
        if missing:
            raise SystemExit(f"Register the evaluation tickets first: {', '.join(missing)}")

        retriever = BasicTicketKnowledgeRetriever(
            PostgresDocumentChunkRepository(session),
            get_embedding_generator_from_env(),
            min_relevance_score=dataset["baseline"]["min_relevance_score"],
        )
        generator = get_response_suggestion_generator_from_env(retriever)
        results = []
        for case in cases:
            ticket = tickets[case["ticket_id"]]
            if (
                ticket.subject != case["subject"]
                or ticket.description != case["description"]
                or ticket.customer_tier.casefold() != case["plan"].casefold()
                or ticket.product_area.value != case["category"].lower()
            ):
                raise SystemExit(f"Ticket differs from the dataset: {ticket.external_id}")
            draft = await generator.generate(ticket)
            references = case["retrieval"]["reference_passages"]
            results.append(
                {
                    "ticket_id": ticket.external_id,
                    "retrieval": {
                        "expected_coverage": case["retrieval"]["coverage"],
                        "sources": draft.sources,
                        "reference_positions": [
                            {
                                **reference,
                                "positions": [
                                    position
                                    for position, source in enumerate(draft.sources, 1)
                                    if source.get("document_name") == reference["document"]
                                    and source.get("document_version") == reference["version"]
                                ],
                            }
                            for reference in references
                        ],
                    },
                    "draft": {
                        "content": draft.content,
                        "review_status": "pending",
                        "criteria": case["draft"],
                    },
                }
            )
        return results


async def main(ticket_id: str | None) -> None:
    dataset = json.loads(DATASET.read_text(encoding="utf-8"))
    try:
        results = await evaluate(dataset, ticket_id)
    finally:
        await engine.dispose()
    print(json.dumps({"baseline": dataset["baseline"], "results": results}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run the grounded draft evaluation cases.")
    parser.add_argument("--ticket", help="Run one dataset case, e.g. RET-03.")
    asyncio.run(main(parser.parse_args().ticket))
