"""Units → chunks with the metadata required by plan v2 §6."""
import re

from ingest import normalize


def breadcrumb(source: dict, unit: dict) -> str:
    """Header line embedded with every chunk, e.g. 'F.S. 475.278(3) — Authorized brokerage relationships'."""
    if source["chunking"] == "by_subsection":
        code = "F.A.C." if re.match(r"\d{1,2}[A-Z]", unit["path"]) else "F.S."
        return f"{code} {unit['path']} — {unit['title']}"
    return f"{source['name']} — {unit.get('title') or unit['path']}"


def make_chunks(source: dict, units: list[dict], record: dict, full_text: str, embed_model: str) -> list[dict]:
    doc_as_of = normalize.parse_as_of(full_text)
    fetched = record["fetched_at"]
    chunks, seen = [], set()
    for unit in units:
        for n, piece in enumerate(normalize.pack(unit["text"])):
            chunk_id = f"{source['id']}::{unit['path']}::{n}"
            if chunk_id in seen:  # identical RSS items, etc.
                continue
            seen.add(chunk_id)
            as_of = unit.get("as_of") or doc_as_of
            chunks.append({
                "chunk_id": chunk_id, "source_id": source["id"], "url": unit.get("url") or source["url"],
                "tier": source["tier"], "category": source["category"], "geo": source["geo"],
                "section": unit["path"] if source["chunking"] == "by_subsection" else "",
                "title": unit.get("title", ""), "as_of": as_of or fetched[:4],
                "as_of_source": "parsed" if as_of else "inferred",
                "fetched_at": fetched, "last_verified_at": fetched, "version": 1,
                "text_hash": normalize.text_hash(piece), "embed_model": embed_model,
                "license": source["license"], "numeric": source["numeric"],
                "tags": "", "latest": True, "superseded_by": "",
                "text": f"{breadcrumb(source, unit)}\n{piece}",
            })
    return chunks
