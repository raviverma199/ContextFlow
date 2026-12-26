import httpx

from app.core.config import settings

DEFAULT_EMBEDDING_MODELS = {
    "openai": "text-embedding-3-small",
    "gemini": "text-embedding-004",
    "ollama": "nomic-embed-text",
}


class EmbeddingConfigError(RuntimeError):
    pass


def embed_texts(texts: list[str]) -> list[list[float]]:
    if not texts:
        return []

    provider = settings.embedding_provider.strip().lower()
    if not provider:
        raise EmbeddingConfigError(
            "EMBEDDING_PROVIDER is not set in .env (choose: openai, gemini, or ollama)"
        )

    model = settings.embedding_model.strip() or DEFAULT_EMBEDDING_MODELS.get(provider, "")
    if not model:
        raise EmbeddingConfigError(f"Unsupported EMBEDDING_PROVIDER: {provider}")

    if provider == "openai":
        vectors = _embed_openai(texts, model)
    elif provider == "gemini":
        vectors = _embed_gemini(texts, model)
    elif provider == "ollama":
        vectors = _embed_ollama(texts, model)
    else:
        raise EmbeddingConfigError(f"Unsupported EMBEDDING_PROVIDER: {provider}")

    for vector in vectors:
        if len(vector) != settings.embedding_dimension:
            raise EmbeddingConfigError(
                f"Embedding dimension mismatch: model returned {len(vector)}, "
                f"but EMBEDDING_DIMENSION in .env is {settings.embedding_dimension}"
            )

    return vectors


def embed_query(query: str) -> list[float]:
    return embed_texts([query])[0]


def _embed_openai(texts: list[str], model: str) -> list[list[float]]:
    if not settings.openai_api_key:
        raise EmbeddingConfigError("OPENAI_API_KEY is missing in .env")

    with httpx.Client(timeout=60.0) as client:
        response = client.post(
            "https://api.openai.com/v1/embeddings",
            headers={"Authorization": f"Bearer {settings.openai_api_key}"},
            json={"model": model, "input": texts},
        )
        response.raise_for_status()
        data = response.json()["data"]
        ordered = sorted(data, key=lambda item: item["index"])
        return [item["embedding"] for item in ordered]


def _embed_gemini(texts: list[str], model: str) -> list[list[float]]:
    if not settings.gemini_api_key:
        raise EmbeddingConfigError("GEMINI_API_KEY is missing in .env")

    endpoint = (
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:batchEmbedContents"
    )
    requests_body = [
        {
            "model": f"models/{model}",
            "content": {"parts": [{"text": text}]},
            "outputDimensionality": settings.embedding_dimension,
        }
        for text in texts
    ]

    with httpx.Client(timeout=60.0) as client:
        response = client.post(
            endpoint,
            params={"key": settings.gemini_api_key},
            json={"requests": requests_body},
        )
        response.raise_for_status()
        return [item["values"] for item in response.json()["embeddings"]]


def _embed_ollama(texts: list[str], model: str) -> list[list[float]]:
    base_url = settings.ollama_base_url.rstrip("/")
    with httpx.Client(timeout=120.0) as client:
        response = client.post(
            f"{base_url}/api/embed",
            json={"model": model, "input": texts},
        )
        response.raise_for_status()
        return response.json()["embeddings"]
