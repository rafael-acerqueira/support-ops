from __future__ import annotations

from typing import Any

from openai import (
    APIConnectionError,
    APIError,
    APITimeoutError,
    AsyncOpenAI,
    AuthenticationError,
    BadRequestError,
    OpenAIError,
    PermissionDeniedError,
    RateLimitError,
)

from supportops_api.application.response_suggestions import (
    GeneratedSuggestedResponse,
    ResponseGenerationProviderError,
    ResponseSuggestionGenerator,
    RetrievedKnowledgeSource,
    TicketKnowledgeRetriever,
    confidence_level_for_score,
    confidence_reason_from_sources,
    confidence_score_from_sources,
    requires_additional_review_for_confidence,
)
from supportops_api.domain.tickets import Ticket
from supportops_api.infrastructure.suggestions.basic_response_suggestion_generator import (
    _source_to_response,
)


class OpenAIResponseSuggestionGenerator(ResponseSuggestionGenerator):
    def __init__(
        self,
        knowledge_retriever: TicketKnowledgeRetriever,
        *,
        model: str = "gpt-4o-mini",
        source_limit: int = 3,
        client: Any | None = None,
    ) -> None:
        self._knowledge_retriever = knowledge_retriever
        self._model = model
        self._source_limit = source_limit
        self._client = client

    async def generate(self, ticket: Ticket) -> GeneratedSuggestedResponse:
        knowledge_sources = await self._knowledge_retriever.retrieve(
            ticket, limit=self._source_limit
        )
        response = await self._create_response(ticket, knowledge_sources)
        content = response.output_text.strip()

        if not content:
            raise ResponseGenerationProviderError(
                "OpenAI response generation returned empty content."
            )

        confidence_score = confidence_score_from_sources(knowledge_sources)
        confidence_level = confidence_level_for_score(confidence_score)
        return GeneratedSuggestedResponse(
            content=content,
            sources=[_source_to_response(source) for source in knowledge_sources],
            confidence_score=confidence_score,
            confidence_level=confidence_level,
            confidence_reason=confidence_reason_from_sources(knowledge_sources),
            requires_additional_review=requires_additional_review_for_confidence(confidence_level),
        )

    async def _create_response(
        self, ticket: Ticket, sources: list[RetrievedKnowledgeSource]
    ) -> Any:
        try:
            return await self._get_client().responses.create(
                model=self._model,
                instructions=_build_instructions(),
                input=_build_input(ticket, sources),
                temperature=0.2,
            )
        except AuthenticationError as exc:
            raise ResponseGenerationProviderError(
                "OpenAI response generation authentication failed. Check OPENAI_API_KEY."
            ) from exc
        except PermissionDeniedError as exc:
            raise ResponseGenerationProviderError(
                "OpenAI response generation was denied. Check project permissions."
            ) from exc
        except RateLimitError as exc:
            raise ResponseGenerationProviderError(
                "OpenAI response generation rate limit or quota was reached. Try again later or check billing."
            ) from exc
        except APITimeoutError as exc:
            raise ResponseGenerationProviderError(
                "OpenAI response generation timed out. Try generating the suggestion again."
            ) from exc
        except APIConnectionError as exc:
            raise ResponseGenerationProviderError(
                "OpenAI response generation connection failed. Check network access and try again."
            ) from exc
        except BadRequestError as exc:
            raise ResponseGenerationProviderError(
                f"OpenAI response generation request was invalid for model {self._model}."
            ) from exc
        except APIError as exc:
            raise ResponseGenerationProviderError(
                "OpenAI response generation service returned an error. Try generating the suggestion again."
            ) from exc
        except OpenAIError as exc:
            raise ResponseGenerationProviderError(
                "OpenAI response generation failed. Check provider configuration and try again."
            ) from exc

    def _get_client(self) -> Any:
        if self._client is not None:
            return self._client

        try:
            self._client = AsyncOpenAI()
        except OpenAIError as exc:
            raise ResponseGenerationProviderError(
                "OpenAI response generation is not configured. Set OPENAI_API_KEY or use "
                "RESPONSE_GENERATOR_PROVIDER=deterministic."
            ) from exc

        return self._client


def _build_instructions() -> str:
    return (
        "# Role\n"
        "You are SupportOps, a customer support operations assistant for B2B SaaS teams.\n\n"
        "# Objective\n"
        "Draft a concise customer-facing support reply for a human agent to review.\n\n"
        "# Hard constraints\n"
        "- Use only the provided ticket and retrieved internal knowledge sources.\n"
        "- Do not invent policies, refunds, credits, SLAs, timelines, security guarantees, "
        "or account actions.\n"
        "- Check each detail the customer asks about against the retrieved sources. "
        "A source on the same topic may cover only part of the question.\n"
        "- Use a refund request deadline only for eligibility. State settlement timing, "
        "bank processing times, or SLA weekend and holiday rules only when the sources "
        "explicitly support them.\n"
        "- Treat business hours as an undefined calendar unless the sources explicitly "
        "identify the applicable days. If a customer asks whether a specific day counts, "
        "state the published SLA target and offer to verify the schedule.\n"
        "- For a partially supported answer, state the confirmed policy detail and "
        "offer to verify the specific missing information instead of estimating it.\n"
        "- Omit policy details that do not answer the customer's question or help with "
        "the next step. For an already approved refund, skip request eligibility rules.\n"
        "- If the customer asks when an approved refund will reach their card and the "
        "sources give no settlement timeline, offer to check the refund status and "
        "confirm the expected timing. Do not suggest that timing depends on the bank "
        "unless the sources explicitly say so.\n"
        "- Do not expose internal document IDs, chunk IDs, retrieval scores, or implementation details.\n"
        "- If a requested detail is unsupported, offer a specific verification step in "
        "the customer reply. Avoid implying a typical timeframe or practice.\n\n"
        "# Tone\n"
        "Be professional, clear, empathetic, and direct. Avoid over-apologizing.\n\n"
        "In the customer reply, say what you can confirm and offer to check any missing "
        "detail. Avoid references to retrieved sources or what they contain. Present "
        "verification as a next step. Avoid asking the customer to hold or implying "
        "that a check is already underway.\n\n"
        "Example when refund timing is unavailable: "
        "'I can check your refund status and confirm the expected timing.'\n"
        "Example when the SLA calendar is unavailable: 'Our first-response target is "
        "four business hours. I can confirm whether Saturday counts toward that target.'\n\n"
        "# Output format\n"
        "Return only the suggested response text. Start with a greeting, explain the next step or "
        "policy-aware guidance, and close with SupportOps."
    )


def _build_input(ticket: Ticket, sources: list[RetrievedKnowledgeSource]) -> str:
    sources_text = "\n\n".join(
        (
            f"Source {index + 1}: {_source_label(source)} "
            f"({source.document_type}, chunk {source.chunk_index + 1}, "
            f"relevance {source.relevance_score})\n{source.content}"
        )
        for index, source in enumerate(sources)
    )
    if not sources_text:
        sources_text = "No indexed internal knowledge sources were retrieved."

    return (
        "# Ticket\n"
        f"- Customer: {ticket.customer_name}\n"
        f"- Plan: {ticket.customer_tier}\n"
        f"- Subject: {ticket.subject}\n"
        f"- Product area: {ticket.product_area.value}\n"
        f"- Priority: {ticket.priority.value}\n"
        f"- Status: {ticket.status.value}\n"
        f"- Description: {ticket.description}\n\n"
        "# Retrieved internal knowledge sources\n"
        f"{sources_text}\n\n"
        "# Task\n"
        "Write the suggested response in English. Ground every concrete policy statement in the "
        "retrieved sources. For any missing detail, offer a specific next step to verify it "
        "and end the customer reply without a waiting instruction."
    )


def _source_label(source: RetrievedKnowledgeSource) -> str:
    if source.document_version:
        return f"{source.document_name} {source.document_version}"

    return source.document_name
