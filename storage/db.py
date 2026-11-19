"""SQLite storage in DATA_DIR/advisor.db: promoted-chunk registry (versioned), market stats, embedding cache.

The registry is the source of truth for what passed the audit; storage/index.py builds the search index from it.
"""
import json
import sqlite3
import struct
from contextlib import contextmanager
from pathlib import Path

import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS chunks (
  doc_id TEXT PRIMARY KEY,            -- <chunk_id>@v<version>
  chunk_id TEXT NOT NULL, version INTEGER NOT NULL, source_id TEXT NOT NULL,
  text_hash TEXT NOT NULL, latest INTEGER NOT NULL, meta TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS chunks_by_id ON chunks(chunk_id, latest);
CREATE INDEX IF NOT EXISTS chunks_by_hash ON chunks(text_hash, latest);
CREATE TABLE IF NOT EXISTS market_stats (
  source_id TEXT, tier INTEGER, geo TEXT, property_type TEXT, metric TEXT, period TEXT,
  value REAL, unit TEXT, as_of TEXT, quote TEXT, chunk_id TEXT, tags TEXT,
  PRIMARY KEY (source_id, geo, property_type, metric, period)
);
CREATE TABLE IF NOT EXISTS embeddings (
  text_hash TEXT, model TEXT, vector BLOB, PRIMARY KEY (text_hash, model)
);
"""
STAT_FIELDS = ["source_id", "tier", "geo", "property_type", "metric", "period", "value", "unit", "as_of",
               "quote", "chunk_id", "tags"]


@contextmanager
def session(root=None):
    root = Path(root or config.DATA_DIR)
    root.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(root / "advisor.db")
    conn.row_factory = sqlite3.Row
    try:
        conn.executescript(SCHEMA)
        yield conn
        conn.commit()
    finally:
        conn.close()


def _batches(items: list, size: int = 500):
    for start in range(0, len(items), size):
        yield items[start:start + size]


# --- chunk registry ---------------------------------------------------------

def latest_chunks(root=None, source_id: str | None = None) -> list[dict]:
    sql, args = "SELECT meta FROM chunks WHERE latest=1", ()
    if source_id:
        sql, args = sql + " AND source_id=?", (source_id,)
    with session(root) as conn:
        return [json.loads(r["meta"]) for r in conn.execute(sql, args)]


def chunks_as_of(as_of_date: str, root=None, source_id: str | None = None) -> list[dict]:
    """Return the version of each chunk_id that was active as of as_of_date ('YYYY', 'YYYY-MM', or 'YYYY-MM-DD')."""
    sql, args = "SELECT chunk_id, version, meta FROM chunks", ()
    if source_id:
        sql, args = sql + " WHERE source_id=?", (source_id,)
    sql += " ORDER BY version ASC"
    chosen: dict[str, dict] = {}
    with session(root) as conn:
        for r in conn.execute(sql, args):
            meta = json.loads(r["meta"])
            doc_date = str(meta.get("as_of") or "")
            fetched_date = str(meta.get("fetched_at") or "")[: len(as_of_date)]
            if (doc_date and doc_date[: len(as_of_date)] <= as_of_date) or (fetched_date and fetched_date <= as_of_date):
                chosen[r["chunk_id"]] = meta
    return list(chosen.values())


def chunk_history(chunk_id: str, root=None) -> list[dict]:
    """Return all versions (@v1, @v2, ...) of a chunk_id ordered newest first."""
    with session(root) as conn:
        rows = conn.execute("SELECT doc_id, version, latest, meta FROM chunks WHERE chunk_id=? ORDER BY version DESC",
                            (chunk_id,)).fetchall()
    return [json.loads(r["meta"]) | {"doc_id": r["doc_id"], "version": r["version"], "latest": bool(r["latest"])}
            for r in rows]


def all_chunk_versions(root=None) -> list[dict]:
    with session(root) as conn:
        rows = conn.execute("SELECT doc_id, chunk_id, version, latest, meta FROM chunks ORDER BY chunk_id, version").fetchall()
    return [json.loads(r["meta"]) | {"doc_id": r["doc_id"]} for r in rows]


def chunks_by_hash(hashes: list[str], root=None) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    with session(root) as conn:
        for part in _batches(list(set(hashes))):
            sql = f"SELECT text_hash, meta FROM chunks WHERE latest=1 AND text_hash IN ({','.join('?' * len(part))})"
            for r in conn.execute(sql, part):
                out.setdefault(r["text_hash"], []).append(json.loads(r["meta"]))
    return out


def promote_chunk(chunk: dict, root=None) -> dict:
    """Store chunk as the latest version; the previous latest gets latest=False and superseded_by=<new doc id>."""
    with session(root) as conn:
        prev = conn.execute("SELECT doc_id, version, meta FROM chunks WHERE chunk_id=? AND latest=1",
                            (chunk["chunk_id"],)).fetchone()
        version = prev["version"] + 1 if prev else 1
        doc_id = f"{chunk['chunk_id']}@v{version}"
        if prev:
            old = json.loads(prev["meta"]) | {"latest": False, "superseded_by": doc_id}
            conn.execute("UPDATE chunks SET latest=0, meta=? WHERE doc_id=?", (json.dumps(old), prev["doc_id"]))
        stored = chunk | {"version": version, "latest": True, "superseded_by": ""}
        conn.execute("INSERT INTO chunks VALUES (?,?,?,?,?,1,?)",
                     (doc_id, chunk["chunk_id"], version, chunk["source_id"], chunk["text_hash"], json.dumps(stored)))
    return stored


def touch_verified(chunk_id: str, when: str, root=None) -> None:
    with session(root) as conn:
        row = conn.execute("SELECT doc_id, meta FROM chunks WHERE chunk_id=? AND latest=1", (chunk_id,)).fetchone()
        if row:
            meta = json.loads(row["meta"]) | {"last_verified_at": when}
            conn.execute("UPDATE chunks SET meta=? WHERE doc_id=?", (json.dumps(meta), row["doc_id"]))


# --- market stats -------------------------------------------------------------

def upsert_stats(rows: list[dict], root=None) -> None:
    if not rows:
        return
    with session(root) as conn:
        conn.executemany(f"INSERT OR REPLACE INTO market_stats VALUES ({','.join('?' * len(STAT_FIELDS))})",
                         [tuple(r.get(f, "") for f in STAT_FIELDS) for r in rows])


def replace_stats(source_id: str, rows: list[dict], root=None) -> None:
    """Replace all market_stats rows of one source in a single transaction (used by pipeline.recheck_stats)."""
    with session(root) as conn:
        conn.execute("DELETE FROM market_stats WHERE source_id=?", (source_id,))
        if rows:
            conn.executemany(f"INSERT OR REPLACE INTO market_stats VALUES ({','.join('?' * len(STAT_FIELDS))})",
                             [tuple(r.get(f, "") for f in STAT_FIELDS) for r in rows])


def previous_value(source_id, geo, property_type, metric, period, root=None) -> float | None:
    """Value of the same key for the latest earlier period (used by the Gate 5 jump check)."""
    with session(root) as conn:
        row = conn.execute(
            "SELECT value FROM market_stats WHERE source_id=? AND geo=? AND property_type=? AND metric=? "
            "AND period<? ORDER BY period DESC LIMIT 1", (source_id, geo, property_type, metric, period)).fetchone()
    return row["value"] if row else None


def query_stat(geo, property_type, metric, period="latest", root=None) -> dict | None:
    sql, args = "SELECT * FROM market_stats WHERE geo=? AND property_type=? AND metric=?", [geo, property_type, metric]
    if period != "latest":
        sql, args = sql + " AND period=?", args + [period]
    with session(root) as conn:
        row = conn.execute(sql + " ORDER BY period DESC, tier ASC LIMIT 1", args).fetchone()
    return dict(row) if row else None


def tier1_stats(root=None) -> dict[tuple, float]:
    """{(geo, property_type, metric, period): value} for all Tier 1 market stats (used by Gate 5 cross-source check)."""
    with session(root) as conn:
        rows = conn.execute("SELECT geo, property_type, metric, period, value FROM market_stats WHERE tier=1").fetchall()
    return {(r["geo"], r["property_type"], r["metric"], r["period"]): float(r["value"]) for r in rows}


def all_stats(root=None) -> list[dict]:
    with session(root) as conn:
        rows = conn.execute("SELECT * FROM market_stats ORDER BY period DESC, metric ASC, property_type ASC").fetchall()
    return [dict(r) for r in rows]


# --- embedding cache ------------------------------------------------------------

def get_embeddings(hashes: list[str], model: str, root=None) -> dict[str, list[float]]:
    out = {}
    with session(root) as conn:
        for part in _batches(list(set(hashes))):
            sql = f"SELECT text_hash, vector FROM embeddings WHERE model=? AND text_hash IN ({','.join('?' * len(part))})"
            for r in conn.execute(sql, (model, *part)):
                blob = r["vector"]
                out[r["text_hash"]] = list(struct.unpack(f"{len(blob) // 4}f", blob))
    return out


def put_embeddings(vectors: dict[str, list[float]], model: str, root=None) -> None:
    with session(root) as conn:
        conn.executemany("INSERT OR REPLACE INTO embeddings VALUES (?,?,?)",
                         [(h, model, struct.pack(f"{len(v)}f", *v)) for h, v in vectors.items()])
