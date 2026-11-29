"""In-memory hybrid index: BM25 + optional cosine, fused with reciprocal rank fusion (plan v2 §9.2).

Built from the promoted chunks in advisor.db; a few thousand chunks rebuild in about a second, so there is no
separate vector database to keep in sync (this replaces Chroma for the MVP — see AGENTS.md).
"""
import math
import re
from collections import Counter

from storage import db

# Multiplies the RRF score. RRF gaps between neighbouring ranks are ~1.6%, so 1.05 ≈ a 3-rank boost.
TIER_WEIGHT = {1: 1.05, 2: 1.0, 3: 0.95}
STOP = set("a an and are as at be by can do does for from has have how i in is it its of on or that the this to "
           "was what when where which who will with you your".split())
# Everyday words in buyers' questions that carry no topic ("Is now a GOOD TIME to buy?"). Statutes use them in
# unrelated senses ("in good standing", "at the time of"), so matching on them pulled in off-topic sections
# such as §455.02 (military license renewal) for market-timing questions (fix 2026-11-29).
STOP |= set("about again also am any anything but could did doing done good great get getting go going just "
            "know like me mine my much myself nice no not now our ours really right should so some still tell "
            "than then there these they think those time times too very wait want way we well were would yes "
            "yet".split())
TOKEN = re.compile(r"[a-z0-9]+(?:[.\-][a-z0-9]+)*")


def tokenize(text: str) -> list[str]:
    """Keeps identifiers like '475.278' or '61j2-10.032' whole and also adds their parts."""
    out = []
    for tok in TOKEN.findall(text.lower()):
        if tok in STOP:
            continue
        out.append(tok)
        if "." in tok or "-" in tok:
            out.extend(p for p in re.split(r"[.\-]", tok) if p and p not in STOP)
    return out


class HybridIndex:
    def __init__(self, chunks: list[dict], vectors: dict[str, list[float]] | None = None, k1=1.5, b=0.75):
        self.chunks = chunks
        self.tf = [Counter(tokenize(c["text"])) for c in chunks]
        self.len = [sum(tf.values()) for tf in self.tf]
        self.avgdl = sum(self.len) / max(1, len(self.len))
        df = Counter(t for tf in self.tf for t in tf)
        self.idf = {t: math.log(1 + (len(chunks) - f + 0.5) / (f + 0.5)) for t, f in df.items()}
        self.k1, self.b = k1, b
        self.matrix = None
        if vectors:
            import numpy as np
            dim = len(next(iter(vectors.values())))
            mat = np.array([vectors.get(c["text_hash"], [0.0] * dim) for c in chunks], dtype="float32")
            norms = np.linalg.norm(mat, axis=1, keepdims=True)
            self.matrix = mat / np.where(norms == 0, 1, norms)

    def bm25(self, query: str, allowed: set | None = None) -> list[tuple[float, int]]:
        terms = tokenize(query)
        scored = []
        for i, tf in enumerate(self.tf):
            if allowed is not None and i not in allowed:
                continue
            norm = self.k1 * (1 - self.b + self.b * self.len[i] / self.avgdl)
            score = sum(self.idf[t] * tf[t] * (self.k1 + 1) / (tf[t] + norm) for t in terms if t in tf)
            if score > 0:
                scored.append((score, i))
        return sorted(scored, reverse=True)

    def cosine(self, qvec, allowed: set | None = None) -> list[tuple[float, int]]:
        if self.matrix is None or qvec is None:
            return []
        import numpy as np
        q = np.asarray(qvec, dtype="float32")
        sims = self.matrix @ (q / (np.linalg.norm(q) or 1.0))
        return sorted(((float(s), i) for i, s in enumerate(sims) if allowed is None or i in allowed), reverse=True)

    def search(self, query: str, k: int = 5, qvec=None, where=None) -> list[dict]:
        allowed = None if where is None else {i for i, c in enumerate(self.chunks) if where(c)}
        fused: Counter = Counter()
        for ranked in (self.bm25(query, allowed)[:20], self.cosine(qvec, allowed)[:20]):
            for rank, (_, i) in enumerate(ranked):
                fused[i] += 1 / (60 + rank)
        ranked = sorted(((s * TIER_WEIGHT.get(self.chunks[i]["tier"], 1.0), i) for i, s in fused.items()), reverse=True)
        return [self.chunks[i] | {"score": round(s, 5)} for s, i in ranked[:k]]

    def by_section(self, section: str) -> list[dict]:
        return [c for c in self.chunks
                if c.get("section") == section or c.get("section", "").startswith(section + "(")]

    def similar(self, vec, k: int = 3) -> list[tuple[float, dict]]:
        return [(s, self.chunks[i]) for s, i in self.cosine(vec)[:k]]


def load(root=None, extra: list[dict] | None = None, as_of: str | None = None) -> HybridIndex:
    """Index of promoted latest chunks (or as-of a date), plus optional staged chunks (which replace the same chunk_id)."""
    from ingest import embed
    rows = db.chunks_as_of(as_of, root) if as_of else db.latest_chunks(root)
    by_id = {c["chunk_id"]: c for c in rows}
    for c in extra or []:
        by_id[c["chunk_id"]] = c
    chunks = list(by_id.values())
    return HybridIndex(chunks, embed.embed_chunks(chunks, root) if embed.enabled() else None)
