import os
from openai import OpenAI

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
        response = self._client.chat.completions.create(
            model=self._model,
            messages=[
                {
                    "role": "system",
                    "content": system_prompt,
                },
                {
                    "role": "user",
                    "content": user_prompt,
                },
            ],
            response_format={"type": "json_object"},
        )

        if not response.choices:
            raise RuntimeError("The LLM returned no response choices")

        content = response.choices[0].message.content

        if content is None:
            raise RuntimeError("The LLM returned an empty response")

        return content
