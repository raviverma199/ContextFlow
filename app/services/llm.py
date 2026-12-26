import httpx

from app.core.config import settings

DEFAULT_LLM_MODELS = {
    "openai": "gpt-4o-mini",
    "gemini": "gemini-2.0-flash",
    "ollama": "llama3.2",
}


class LLMConfigError(RuntimeError):
    pass


def generate_answer(system_prompt: str, user_prompt: str) -> str:
    provider = settings.llm_provider.strip().lower()
    if not provider:
        raise LLMConfigError(
            "LLM_PROVIDER is not set in .env (choose: openai, gemini, or ollama)"
        )

    model = settings.llm_model.strip() or DEFAULT_LLM_MODELS.get(provider, "")
    if not model:
        raise LLMConfigError(f"Unsupported LLM_PROVIDER: {provider}")

    if provider == "openai":
        return _generate_openai(system_prompt, user_prompt, model)
    if provider == "gemini":
        return _generate_gemini(system_prompt, user_prompt, model)
    if provider == "ollama":
        return _generate_ollama(system_prompt, user_prompt, model)

    raise LLMConfigError(f"Unsupported LLM_PROVIDER: {provider}")


def _generate_openai(system_prompt: str, user_prompt: str, model: str) -> str:
    if not settings.openai_api_key:
        raise LLMConfigError("OPENAI_API_KEY is missing in .env")

    with httpx.Client(timeout=90.0) as client:
        response = client.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {settings.openai_api_key}"},
            json={
                "model": model,
                "temperature": 0.2,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            },
        )
        response.raise_for_status()
        return response.json()["choices"][0]["message"]["content"].strip()


def _generate_gemini(system_prompt: str, user_prompt: str, model: str) -> str:
    if not settings.gemini_api_key:
        raise LLMConfigError("GEMINI_API_KEY is missing in .env")

    endpoint = (
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    )
    with httpx.Client(timeout=90.0) as client:
        response = client.post(
            endpoint,
            params={"key": settings.gemini_api_key},
            json={
                "system_instruction": {"parts": [{"text": system_prompt}]},
                "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
                "generationConfig": {"temperature": 0.2},
            },
        )
        response.raise_for_status()
        data = response.json()
        return data["candidates"][0]["content"]["parts"][0]["text"].strip()


def _generate_ollama(system_prompt: str, user_prompt: str, model: str) -> str:
    base_url = settings.ollama_base_url.rstrip("/")
    with httpx.Client(timeout=180.0) as client:
        response = client.post(
            f"{base_url}/api/chat",
            json={
                "model": model,
                "stream": False,
                "options": {"temperature": 0.2},
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            },
        )
        response.raise_for_status()
        return response.json()["message"]["content"].strip()
