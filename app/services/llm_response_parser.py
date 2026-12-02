
from pydantic import ValidationError

from app.schemas.llm import LLMInvestigationResponse


def parse_investigation_response(
    response_text: str,
) -> LLMInvestigationResponse:
    try:
        return LLMInvestigationResponse.model_validate_json(
            response_text
        )
    except ValidationError as error:
        raise ValueError(
            "The LLM returned an invalid investigation response"
        ) from error
