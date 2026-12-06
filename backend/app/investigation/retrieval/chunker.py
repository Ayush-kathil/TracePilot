"""Configurable text chunking with overlap for technical documentation."""


def chunk_text(
    text: str, *, chunk_size: int = 600, chunk_overlap: int = 100
) -> list[str]:
    """Split text into overlapping chunks without breaking mid-word when avoidable."""
    cleaned = "\n".join(line.rstrip() for line in text.splitlines()).strip()
    if not cleaned:
        return []
    if len(cleaned) <= chunk_size:
        return [cleaned]

    step = max(1, chunk_size - chunk_overlap)
    chunks: list[str] = []
    start = 0
    length = len(cleaned)

    while start < length:
        end = min(length, start + chunk_size)
        if end < length:
            split_at = cleaned.rfind(" ", start + step // 2, end)
            if split_at > start:
                end = split_at
        piece = cleaned[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= length:
            break
        start = max(start + 1, end - chunk_overlap)

    return chunks
