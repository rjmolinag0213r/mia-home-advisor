"""Embeddings cached by (text_hash, model) — plan v2 §6. EMBED_MODEL: none | local:<name> | api:<name>."""
import config
from storage import db

_local = None


def enabled() -> bool:
    return config.EMBED_MODEL != "none"


def embed_texts(texts: list[str]) -> list[list[float]]:
    backend, _, name = config.EMBED_MODEL.partition(":")
    if backend == "local":
        global _local
        if _local is None:
            from sentence_transformers import SentenceTransformer  # pip install sentence-transformers
            _local = SentenceTransformer(name)
        return [vec.tolist() for vec in _local.encode(texts, normalize_embeddings=True)]
    if backend == "api":
        import llm
        return llm.embeddings(texts, name)
    raise RuntimeError(f"embeddings disabled (EMBED_MODEL={config.EMBED_MODEL})")


def embed_chunks(chunks: list[dict], root=None) -> dict[str, list[float]]:
    """{text_hash: vector} for the chunks, computing only what isn't cached yet."""
    if not enabled() or not chunks:
        return {}
    vectors = db.get_embeddings([c["text_hash"] for c in chunks], config.EMBED_MODEL, root)
    todo = {c["text_hash"]: c["text"] for c in chunks if c["text_hash"] not in vectors}
    hashes = list(todo)
    for start in range(0, len(hashes), 64):
        batch = hashes[start:start + 64]
        new = dict(zip(batch, embed_texts([todo[h] for h in batch])))
        db.put_embeddings(new, config.EMBED_MODEL, root)
        vectors.update(new)
    return vectors


def embed_query(text: str) -> list[float] | None:
    return embed_texts([text])[0] if enabled() else None
