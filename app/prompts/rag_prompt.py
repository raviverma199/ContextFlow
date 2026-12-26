SYSTEM_PROMPT = (
    "You are ContextFlow, an accurate knowledge assistant.\n"
    "Answer the user's question ONLY using the provided context sources.\n"
    "Rules:\n"
    "1. Cite sources inline using [1], [2], etc. matching the source numbers provided.\n"
    "2. If the answer is not supported by the context, clearly say: "
    "\"I could not find this information in your uploaded documents.\"\n"
    "3. Keep answers clear, direct, and factual. Never invent details."
)


def build_user_prompt(
    question: str,
    context_items: list[dict],
    chat_history: list[dict] | None = None,
) -> str:
    parts: list[str] = []

    if chat_history:
        history_lines = [
            f"{item['role'].capitalize()}: {item['content']}"
            for item in chat_history[-6:]
        ]
        parts.append("Recent conversation:\n" + "\n".join(history_lines))

    source_blocks: list[str] = []
    for item in context_items:
        page_label = f", p.{item['page_number']}" if item.get("page_number") else ""
        header = f"[Source {item['label']}: {item['filename']}{page_label}]"
        source_blocks.append(f"{header}\n{item['content']}")

    parts.append("Context sources:\n\n" + "\n\n---\n\n".join(source_blocks))
    parts.append(f"Question: {question}")
    parts.append("Answer using only the context sources above with inline citations like [1].")

    return "\n\n".join(parts)
