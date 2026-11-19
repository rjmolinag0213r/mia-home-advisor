"""Advisor retrieval (plan v2 §9.2): exact-citation lookup, hybrid search, intent filters."""
import re

from ingest import embed
from storage import index as hybrid

CITATION = re.compile(r"\b(\d{3}\.\d{2,4}(?:\(\w{1,3}\))*|\d{1,2}[A-Z]\d?-\d{1,2}\.\d{3,4})")
LEGAL = {"law", "ethics", "contract", "gov", "condo_hoa"}
PROCESS_CATS = {"law", "ethics", "contract", "gov", "condo_hoa", "textbook"}
# Buyers' words → the words statutes use. Query side only; documents are indexed as written.
SYNONYMS = {
    "hoa": "homeowners association",
    "condo": "condominium",
    "condos": "condominium",
    "ad": "advertisement",
    "ads": "advertisement",
    "advertise": "advertisement",
    "kids": "children familial",
    "children": "familial",
    "realtor": "licensee broker",
    "keep": "maintained retain years",
    "kept": "maintained retain years",
    "warrantable": "fannie mae condominium project",
    "portability": "save our homes tax",
    "licensed": "verify licenses license number",   # "Is my agent licensed?" → DBPR license lookup
    "cancel": "voidable cancel",                    # contracts say "voidable by buyer" (s. 718.503)
    "cancellation": "voidable cancel",
}
# Multi-word buyer phrases → the words the official pages use.
PHRASES = {
    r"down[- ]?payment (help|assistance|programs?|grants?)|first[- ]time (home ?)?buyers?": (
        "down payment assistance programs homebuyer loan florida housing finance corporation"),
    r"check (if|whether|that)\b.*\blicensed|license (lookup|check|search)|verify (a |the |my )?licen": (
        "verify licenses by name or license number dbpr myfloridalicense"),
    r"back out|get out of (the|my) contract": "voidable cancel",
}
_index = None


def expand(query: str) -> str:
    low = query.lower()
    extra = [SYNONYMS[w] for w in re.findall(r"[a-z]+", low) if w in SYNONYMS]
    extra += [words for pattern, words in PHRASES.items() if re.search(pattern, low)]
    return " ".join([query, *extra])


def get_index(refresh: bool = False, as_of: str | None = None) -> hybrid.HybridIndex:
    global _index
    if as_of:
        return hybrid.load(as_of=as_of)
    if _index is None or refresh:
        _index = hybrid.load()
    return _index


def search_knowledge(query: str, intent: str = "", k: int = 5, index: hybrid.HybridIndex | None = None,
                     as_of: str | None = None, expand_cites: bool = False) -> list[dict]:
    idx = index or get_index(as_of=as_of)
    hits: dict[str, dict] = {}
    for cite in CITATION.findall(query):  # "475.278" → that section first
        for chunk in idx.by_section(cite)[:2]:
            hits.setdefault(chunk["chunk_id"], chunk)
    where = None
    if intent == "legal":
        where = lambda c: c["category"] in LEGAL
    elif intent == "process":
        where = lambda c: c["category"] in PROCESS_CATS
    elif intent == "news":
        where = lambda c: c["category"] == "news"
    for chunk in idx.search(expand(query), k=k, qvec=embed.embed_query(query), where=where):
        hits.setdefault(chunk["chunk_id"], chunk)
    if not hits and intent == "process":
        # Fallback for greetings or broad buyer questions so process queries always have grounded Tier-1 context
        fallback_q = "structural integrity reserve study milestone inspection flood disclosure homestead exemption"
        for chunk in idx.search(fallback_q, k=k, where=where):
            hits.setdefault(chunk["chunk_id"], chunk)
    results = list(hits.values())[:k]
    if expand_cites and results:
        from storage import graph
        for extra in graph.expand_citations(results, idx, max_extra=2):
            hits.setdefault(extra["chunk_id"], extra)
        results = list(hits.values())[: k + 2]
    return results
