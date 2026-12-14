import argparse
import asyncio
import json
from math import isfinite
from pathlib import Path
from uuid import UUID

from openai import AsyncOpenAI

from supportops_api.infrastructure.database import AsyncSessionFactory, engine
from supportops_api.infrastructure.persistence.models import DocumentChunkRecord


async def diagnose(report: Path, ticket_id: str) -> None:
    from ragas.llms import llm_factory
    from ragas.metrics.collections import Faithfulness

    results = json.loads(report.read_text(encoding="utf-8"))["results"]
    matches = [result for result in results if result["ticket_id"] == ticket_id]
    if len(matches) != 1:
        raise SystemExit(f"Expected exactly one result for {ticket_id}.")
    result = matches[0]
    sources = result["retrieval"]["sources"]
    if not sources:
        raise SystemExit(f"No retrieved chunks for {ticket_id}.")

    contexts = []
    try:
        async with AsyncSessionFactory() as session:
            for source in sources:
                chunk_id = UUID(source["chunk_id"])
                chunk = await session.get(DocumentChunkRecord, chunk_id)
                if chunk is None:
                    raise SystemExit(f"Chunk no longer exists: {chunk_id}")
                contexts.append(chunk.content)
    finally:
        await engine.dispose()

    original = result["draft"]["faithfulness"]
    model = original["model"]
    async with AsyncOpenAI() as client:
        scorer = Faithfulness(llm=llm_factory(model, client=client))
        # The public scoring method returns only the aggregate.
        statements = await scorer._create_statements(result["question"], result["draft"]["content"])
        verdicts = await scorer._create_verdicts(statements, "\n".join(contexts)) if statements else None
        score = scorer._compute_score(verdicts) if verdicts else float("nan")

    print(json.dumps({
        "ticket_id": ticket_id,
        "model": model,
        "context_origin": "current_database_by_report_chunk_id",
        "chunk_ids": [source["chunk_id"] for source in sources],
        "original_score": original["score"],
        "diagnostic_score": score if isfinite(score) else None,
        "statements": [item.model_dump() for item in verdicts.statements] if verdicts else [],
    }, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Inspect RAGAS verdicts for a saved draft.")
    parser.add_argument("report", type=Path)
    parser.add_argument("ticket_id")
    args = parser.parse_args()
    asyncio.run(diagnose(args.report, args.ticket_id))
