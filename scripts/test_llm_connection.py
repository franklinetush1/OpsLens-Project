import os

from dotenv import load_dotenv
from openai import OpenAI


def main() -> None:
    load_dotenv()

    api_key = os.getenv("LLM_API_KEY")
    base_url = os.getenv("LLM_BASE_URL")
    model = os.getenv("LLM_MODEL")

    if not api_key:
        raise RuntimeError("LLM_API_KEY is not configured")

    if not base_url:
        raise RuntimeError("LLM_BASE_URL is not configured")

    if not model:
        raise RuntimeError("LLM_MODEL is not configured")

    client = OpenAI(
        api_key=api_key,
        base_url=base_url,
    )

    response = client.chat.completions.create(
        model=model,
        messages=[
            {
                "role": "user",
                "content": (
                    "You are connecting to OpsLens. "
                    "Reply with: OpsLens LLM connection successful."
                ),
            }
        ],
    )

    if not response.choices:
        raise RuntimeError("The model returned no response choices")

    content = response.choices[0].message.content

    if content is None:
        raise RuntimeError("The model returned an empty response")

    print(f"Model: {response.model}")
    print(f"Response: {content}")


if __name__ == "__main__":
    main()
