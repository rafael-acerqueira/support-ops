from types import SimpleNamespace
from uuid import UUID

from openai import APIConnectionError
import pytest

from supportops_api.application.response_suggestions import (
    ResponseGenerationProviderError,
    RetrievedKnowledgeSource,
)
from supportops_api.domain.documents import ProductArea
from supportops_api.domain.response_suggestions import SuggestedResponseConfidenceLevel
from supportops_api.domain.tickets import Ticket
from supportops_api.infrastructure.suggestions import OpenAIResponseSuggestionGenerator


class FakeResponsesClient:
    def __init__(self, output_text: str = "Hi Acme, here is a suggested response.") -> None:
        self.output_text = output_text
        self.requests: list[dict[str, object]] = []

    async def create(self, **kwargs: object) -> SimpleNamespace:
        self.requests.append(kwargs)
        return SimpleNamespace(output_text=self.output_text)


class FakeOpenAIClient:
    def __init__(self, responses: FakeResponsesClient | None = None) -> None:
        self.responses = responses or FakeResponsesClient()


class FailingResponsesClient:
    async def create(self, **kwargs: object) -> SimpleNamespace:
        raise APIConnectionError(request=None)


class FailingOpenAIClient:
    responses = FailingResponsesClient()


class FakeKnowledgeRetriever:
    async def retrieve(self, ticket: Ticket, *, limit: int = 3) -> list[RetrievedKnowledgeSource]:
        return [
            RetrievedKnowledgeSource(
                document_id=UUID("53585070-2a9b-4a59-b78e-e97daef49f1a"),
                document_name="billing-playbook.md",
                document_type="playbook",
                document_version_id=UUID("f3639010-dc32-4396-9b78-9c526d5f8ee9"),
                document_version="v2",
                chunk_id=UUID("fb27fd5f-3813-4977-97b5-e129439f7f6c"),
                chunk_index=0,
                content="Validate duplicate invoice charges before promising a refund.",
                relevance_score=0.91,
            )
        ]


def create_ticket() -> Ticket:
    return Ticket.create(
        external_id="TCK-1001",
        customer_name="Acme Corp",
        customer_tier="enterprise",
        subject="Billing export failed",
        description="Customer cannot export invoices.",
        product_area=ProductArea.BILLING,
    )


@pytest.mark.asyncio
async def test_openai_response_suggestion_generator_returns_suggestion() -> None:
    responses = FakeResponsesClient("Hi Acme Corp,\n\nWe can help with this billing issue.")
    client = FakeOpenAIClient(responses)
    generator = OpenAIResponseSuggestionGenerator(
        FakeKnowledgeRetriever(),
        model="gpt-4o-mini",
        client=client,
    )

    generated = await generator.generate(create_ticket())

    assert generated.content == "Hi Acme Corp,\n\nWe can help with this billing issue."
    assert generated.sources == [
        {
            "document_id": "53585070-2a9b-4a59-b78e-e97daef49f1a",
            "document_version_id": "f3639010-dc32-4396-9b78-9c526d5f8ee9",
            "document_version": "v2",
            "chunk_id": "fb27fd5f-3813-4977-97b5-e129439f7f6c",
            "chunk_index": 0,
            "document_name": "billing-playbook.md",
            "document_type": "playbook",
            "relevance_score": 0.91,
            "excerpt": "Validate duplicate invoice charges before promising a refund.",
        }
    ]
    assert generated.confidence_score == 0.91
    assert generated.confidence_level == SuggestedResponseConfidenceLevel.HIGH
    assert (
        generated.confidence_reason
        == "Best retrieved source matched this ticket with 91% relevance from billing-playbook.md."
    )
    assert generated.requires_additional_review is False
    assert responses.requests[0]["model"] == "gpt-4o-mini"
    instructions = str(responses.requests[0]["instructions"])
    input_text = str(responses.requests[0]["input"])
    assert "# Hard constraints" in instructions
    assert "Do not invent policies" in instructions
    assert "offer a specific verification step in the customer reply" in instructions
    assert "I can check your refund status and confirm the expected timing." in instructions
    assert "# Ticket" in input_text
    assert "Billing export failed" in input_text
    assert "# Retrieved internal knowledge sources" in input_text
    assert "billing-playbook.md v2" in input_text
    assert "Validate duplicate invoice charges" in input_text
    assert "# Task" in input_text


@pytest.mark.asyncio
async def test_openai_response_suggestion_generator_rejects_empty_output() -> None:
    client = FakeOpenAIClient(FakeResponsesClient("   "))
    generator = OpenAIResponseSuggestionGenerator(FakeKnowledgeRetriever(), client=client)

    with pytest.raises(ResponseGenerationProviderError, match="empty content"):
        await generator.generate(create_ticket())


@pytest.mark.asyncio
async def test_openai_response_suggestion_generator_wraps_provider_errors() -> None:
    generator = OpenAIResponseSuggestionGenerator(
        FakeKnowledgeRetriever(),
        client=FailingOpenAIClient(),
    )

    with pytest.raises(ResponseGenerationProviderError, match="connection failed"):
        await generator.generate(create_ticket())
