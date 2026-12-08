
import os
from typing import TypeVar

from openai import OpenAI
from pydantic import BaseModel


ResponseModel = TypeVar("ResponseModel", bound=BaseModel)


def _prepare_strict_schema(
    schema: dict[str, object],
) -> dict[str, object]:
    """Prepare a Pydantic JSON Schema for Groq strict mode."""

    properties = schema.get("properties")

    if isinstance(properties, dict):
        schema["required"] = list(properties.keys())
        schema["additionalProperties"] = False

        for property_schema in properties.values():
            if isinstance(property_schema, dict):
                _prepare_strict_schema(property_schema)

    items = schema.get("items")

    if isinstance(items, dict):
        _prepare_strict_schema(items)

    definitions = schema.get("$defs")

    if isinstance(definitions, dict):
        for definition in definitions.values():
            if isinstance(definition, dict):
                _prepare_strict_schema(definition)

    schema.pop("default", None)

    return schema


class LLMService:
    def __init__(
        self,
        api_key: str,
        base_url: str,
        model: str,
    ) -> None:
        self._client = OpenAI(
            api_key=api_key,
            base_url=base_url,
        )
        self._model = model

    @classmethod
    def from_environment(cls) -> "LLMService":
        api_key = os.getenv("LLM_API_KEY")
        base_url = os.getenv("LLM_BASE_URL")
        model = os.getenv("LLM_MODEL")

        if not api_key:
            raise RuntimeError("LLM_API_KEY is not configured")

        if not base_url:
            raise RuntimeError("LLM_BASE_URL is not configured")

        if not model:
            raise RuntimeError("LLM_MODEL is not configured")

        return cls(
            api_key=api_key,
            base_url=base_url,
            model=model,
        )

    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
    ) -> str:
        """Generate a JSON object without schema enforcement."""

        response = self._client.chat.completions.create(
            model=self._model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            response_format={"type": "json_object"},
        )

        if not response.choices:
            raise RuntimeError("The LLM returned no response choices")

        content = response.choices[0].message.content

        if content is None:
            raise RuntimeError("The LLM returned an empty response")

        return content

    def generate_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        response_model: type[ResponseModel],
    ) -> ResponseModel:
        """Generate and validate a response using a Pydantic schema."""

        schema = _prepare_strict_schema(
            response_model.model_json_schema()
        )

        response = self._client.chat.completions.create(
            model=self._model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            response_format={
                "type": "json_schema",
                "json_schema": {
                    "name": response_model.__name__.lower(),
                    "strict": True,
                    "schema": schema,
                },
            },
        )

        if not response.choices:
            raise RuntimeError("The LLM returned no response choices")

        content = response.choices[0].message.content

        if content is None:
            raise RuntimeError("The LLM returned an empty response")

        return response_model.model_validate_json(content)
