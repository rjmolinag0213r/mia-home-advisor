"""Knowledge & Citation Graph (plan v2 §8).

Nodes: Source, Section, Entity (defined term, metric, area).
Edges: cites, supersedes, defines, reports_metric_for, contains.
Provides citation expansion for retrieval and JSON/HTML export for the UI and presentation.
"""
import json
import re
from pathlib import Path

import config
from manifest.validate import load_sources
from storage import db

CITE_REF = re.compile(
    r"(?:s\.|ss\.|section|sections|rule)\s*(\d{3}\.\d{2,4}(?:\(\d{1,2}\)(?:\([a-z]\))?)?|\d{1,2}[A-Z]\d?-\d{1,2}\.\d{3,4})",
    re.I,
)
DEFINED_TERMS = [
    ("transaction broker", "475.01"),
    ("single agent", "475.01"),
    ("broker", "475.01"),
    ("fiduciary", "475.01"),
    ("structural integrity reserve study", "718.103(28)"),
    ("condominium", "718.103"),
    ("milestone inspection", "553.899"),
    ("official records", "720.303"),
    ("flood disclosure", "689.302"),
    ("escrow dispute", "61J2-10.032"),
    ("homestead exemption", "196.031"),
]

GRAPH_SCHEMA = """
CREATE TABLE IF NOT EXISTS graph_nodes (
  id TEXT PRIMARY KEY,
  kind TEXT NOT NULL,
  label TEXT NOT NULL,
  source_id TEXT DEFAULT '',
  section TEXT DEFAULT '',
  tier INTEGER DEFAULT 1,
  meta_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS graph_edges (
  source TEXT NOT NULL,
  target TEXT NOT NULL,
  relation TEXT NOT NULL,
  meta_json TEXT NOT NULL,
  PRIMARY KEY (source, target, relation)
);
"""


def extract_cited_sections(text: str, self_section: str = "") -> list[str]:
    """Extract statute or rule section numbers cited inside a chunk's text."""
    seen, out = set(), []
    base_self = self_section.split("(")[0] if self_section else ""
    for m in CITE_REF.finditer(text):
        sec = m.group(1)
        if sec == self_section or (base_self and sec == base_self):
            continue
        if sec not in seen:
            seen.add(sec)
            out.append(sec)
    return out


def expand_citations(chunks: list[dict], index, max_extra: int = 2) -> list[dict]:
    """When law chunks are retrieved, add up to max_extra chunks they cite (plan v2 §8)."""
    existing = {c["chunk_id"] for c in chunks}
    extra: list[dict] = []
    for c in chunks:
        if c.get("category") != "law":
            continue
        for sec in extract_cited_sections(c.get("text", ""), c.get("section", "")):
            for target in index.by_section(sec)[:1]:
                if target["chunk_id"] not in existing:
                    existing.add(target["chunk_id"])
                    extra.append(target | {"cited_by": c.get("section") or c["chunk_id"]})
                    if len(extra) >= max_extra:
                        return extra
    return extra


def build_graph(root=None, max_sections: int = 160) -> dict:
    """Build the knowledge graph (nodes + edges + stats) from promoted chunks and market_stats."""
    root = Path(root or config.DATA_DIR)
    chunks = db.latest_chunks(root)
    all_versions = db.all_chunk_versions(root)
    stats = db.all_stats(root)
    sources_map = {s["id"]: s for s in load_sources()}

    nodes: dict[str, dict] = {}
    edges: list[dict] = []
    edge_keys: set[tuple[str, str, str]] = set()

    def add_node(nid: str, kind: str, label: str, **meta) -> None:
        if nid not in nodes:
            nodes[nid] = {"id": nid, "kind": kind, "type": kind, "label": label, **meta}

    def add_edge(src: str, dst: str, rel: str, **meta) -> None:
        key = (src, dst, rel)
        if src != dst and key not in edge_keys and src in nodes and dst in nodes:
            edge_keys.add(key)
            edges.append({"source": src, "target": dst, "relation": rel, **meta})

    # 1. Source & Area nodes
    by_source: dict[str, list[dict]] = {}
    for c in chunks:
        by_source.setdefault(c["source_id"], []).append(c)

    for sid, s_chunks in by_source.items():
        s_info = sources_map.get(sid, {})
        src_node = f"source:{sid}"
        add_node(src_node, "source", s_info.get("name", sid), source_id=sid,
                 tier=s_chunks[0].get("tier", 1), category=s_chunks[0].get("category", ""),
                 chunks=len(s_chunks))
        raw_geo = s_chunks[0].get("geo", "florida")
        geo = raw_geo[0] if isinstance(raw_geo, list) and raw_geo else str(raw_geo or "florida")
        area_node = f"area:{geo}"
        add_node(area_node, "area", geo.replace("_", "-").title())

    # 2. Section nodes & citation edges (prioritize sections that cite or are cited)
    sec_chunks: dict[str, dict] = {}
    cite_pairs: list[tuple[str, str]] = []
    for c in chunks:
        sec = c.get("section")
        if not sec:
            continue
        base_sec = sec.split("#")[0]
        sec_chunks.setdefault(base_sec, c)
        for target_sec in extract_cited_sections(c.get("text", ""), base_sec):
            cite_pairs.append((base_sec, target_sec))

    active_secs = {a for a, _ in cite_pairs} | {b for _, b in cite_pairs} | {sec for _, sec in DEFINED_TERMS}
    for sec in list(sec_chunks.keys()):
        if len(active_secs) >= max_sections:
            break
        active_secs.add(sec)

    for sec, c in sec_chunks.items():
        if sec not in active_secs:
            continue
        snode = f"section:{sec}"
        add_node(snode, "section", f"§ {sec}", section=sec, title=c.get("title", "")[:80],
                 source_id=c["source_id"], chunk_id=c["chunk_id"], tier=c.get("tier", 1))
        add_edge(f"source:{c['source_id']}", snode, "contains")

    for src_sec, dst_sec in cite_pairs:
        s_id = f"section:{src_sec}"
        # Match exact section or parent section
        d_id = f"section:{dst_sec}" if f"section:{dst_sec}" in nodes else f"section:{dst_sec.split('(')[0]}"
        if s_id in nodes and d_id in nodes:
            add_edge(s_id, d_id, "cites")

    # 3. Defined entities -> defines edges
    for term, sec in DEFINED_TERMS:
        sec_id = f"section:{sec}" if f"section:{sec}" in nodes else f"section:{sec.split('(')[0]}"
        if sec_id in nodes:
            t_id = f"entity:{term}"
            add_node(t_id, "entity", term.title())
            add_edge(sec_id, t_id, "defines")

    # 4. Version supersession edges
    for ver in all_versions:
        if ver.get("superseded_by"):
            old_id = f"version:{ver['doc_id']}"
            new_id = f"version:{ver['superseded_by']}"
            add_node(old_id, "version", ver["doc_id"], latest=False)
            add_node(new_id, "version", ver["superseded_by"], latest=True)
            add_edge(new_id, old_id, "supersedes")

    # 5. Market stats -> reports_metric_for edges
    for st in stats:
        src_node = f"source:{st['source_id']}"
        if src_node not in nodes:
            add_node(src_node, "source", st["source_id"], tier=st.get("tier", 1), category="market")
        m_node = f"metric:{st['metric']}:{st['property_type']}"
        label = f"{st['metric'].replace('_', ' ')} ({st['property_type']}): {st['value']} {st['unit']}"
        add_node(m_node, "metric", label, metric=st["metric"], value=st["value"], unit=st["unit"], period=st["period"])
        area_node = f"area:{st['geo']}"
        add_node(area_node, "area", st["geo"].replace("_", "-").title())
        add_edge(src_node, m_node, "reports_metric_for")
        add_edge(m_node, area_node, "reports_metric_for")

    summary = {
        "total_nodes": len(nodes),
        "total_edges": len(edges),
        "source_nodes": sum(1 for n in nodes.values() if n["kind"] == "source"),
        "section_nodes": sum(1 for n in nodes.values() if n["kind"] == "section"),
        "cites_edges": sum(1 for e in edges if e["relation"] == "cites"),
        "cross_reference_edges": sum(1 for e in edges if e["relation"] == "cites"),
        "defines_edges": sum(1 for e in edges if e["relation"] == "defines"),
        "supersedes_edges": sum(1 for e in edges if e["relation"] == "supersedes"),
        "metric_edges": sum(1 for e in edges if e["relation"] == "reports_metric_for"),
    }
    try:
        with db.session(root) as conn:
            conn.executescript(GRAPH_SCHEMA)
            conn.execute("DELETE FROM graph_nodes")
            conn.execute("DELETE FROM graph_edges")
            conn.executemany(
                "INSERT OR REPLACE INTO graph_nodes VALUES (?,?,?,?,?,?,?)",
                [
                    (
                        n["id"],
                        n["kind"],
                        n["label"],
                        str(n.get("source_id") or ""),
                        str(n.get("section") or ""),
                        int(n.get("tier") or 1),
                        json.dumps(n, ensure_ascii=False),
                    )
                    for n in nodes.values()
                ],
            )
            conn.executemany(
                "INSERT OR REPLACE INTO graph_edges VALUES (?,?,?,?)",
                [(e["source"], e["target"], e["relation"], json.dumps(e, ensure_ascii=False)) for e in edges],
            )
    except Exception:
        pass
    return {
        "nodes": list(nodes.values()),
        "edges": edges,
        "summary": summary,
        "metrics": summary,
    }


def subgraph_for_chunks(chunks: list[dict], root=None) -> dict:
    """Build an interactive citation subgraph (nodes + edges) for the chunks cited in one chat response."""
    sources_map = {s["id"]: s for s in load_sources()}
    nodes: dict[str, dict] = {}
    edges: list[dict] = []
    seen_edges: set[tuple[str, str, str]] = set()

    def add_node(nid: str, kind: str, label: str, **meta) -> None:
        if nid not in nodes:
            nodes[nid] = {"id": nid, "kind": kind, "label": label, **meta}

    def add_edge(src: str, dst: str, rel: str) -> None:
        key = (src, dst, rel)
        if src != dst and key not in seen_edges and src in nodes and dst in nodes:
            seen_edges.add(key)
            edges.append({"source": src, "target": dst, "relation": rel})

    add_node(
        "answer:mia",
        "answer",
        "MIA's answer",
        title="Your answer",
        text="Tap any connected source to read the exact official text and open the original page.",
    )

    for idx, c in enumerate(chunks, 1):
        sid = c.get("source_id", "source")
        s_info = sources_map.get(sid, {})
        # Sources outside the manifest (e.g. the property lookup's county record) carry their name as "title".
        s_name = s_info.get("name") or c.get("title") or sid
        src_nid = f"source:{sid}"
        add_node(
            src_nid,
            "source",
            s_name[:42],
            source_id=sid,
            sample=bool(s_info.get("sample") or c.get("sample")),
            tier=c.get("tier", 1),
            category=c.get("category", "law"),
            url=c.get("url", ""),
            as_of=c.get("as_of", ""),
            text=f"{s_name}. Open the original page for the full, current text.",
        )

        sec = c.get("section") or c.get("title") or f"Chunk {idx}"
        cite_nid = f"cite:{idx}"
        short_label = (f"[{idx}] §{c['section']}" if c.get("section")
                       else f"[{idx}] {(s_info.get('name') or c.get('title') or sid)[:22]}")
        add_node(
            cite_nid,
            "citation",
            short_label,
            ref=idx,
            chunk_id=c.get("chunk_id", ""),
            source_id=sid,
            sample=bool(s_info.get("sample")),
            section=c.get("section", ""),
            title=c.get("title", ""),
            tier=c.get("tier", 1),
            as_of=c.get("as_of", ""),
            url=c.get("url", ""),
            text=c.get("text", "")[:900],
        )
        add_edge("answer:mia", cite_nid, "cites")
        add_edge(src_nid, cite_nid, "contains")

        # Cross-referenced sections inside this chunk
        for ref_sec in extract_cited_sections(c.get("text", ""), c.get("section", ""))[:3]:
            xr_nid = f"xref:{ref_sec}"
            add_node(
                xr_nid,
                "xref",
                f"§ {ref_sec}",
                section=ref_sec,
                source_id="fl_statutes",
                tier=1,
                text=f"Cross-referenced statutory section § {ref_sec}, cited directly by [{idx}] ({sid} {sec}).",
            )
            add_edge(cite_nid, xr_nid, "references")

        # Legal entities / concepts mentioned in this chunk
        low_text = c.get("text", "").lower()
        for term, term_sec in DEFINED_TERMS:
            if term in low_text:
                ent_nid = f"entity:{term}"
                add_node(
                    ent_nid,
                    "entity",
                    term.title(),
                    section=term_sec,
                    tier=1,
                    text=f"Defined Legal Concept: '{term.title()}' (canonical statutory definition in § {term_sec}).",
                )
                add_edge(cite_nid, ent_nid, "defines")

    return {"nodes": list(nodes.values()), "edges": edges}


def export_graph_html(root=None, out_path: Path | None = None) -> Path:
    """Export standalone interactive HTML graph visualization (plan v2 §8)."""
    root = Path(root or config.DATA_DIR)
    graph = build_graph(root)
    dest = Path(out_path or (root / "graph.html"))
    dest.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(graph, ensure_ascii=False).replace("</", "<\\/")
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Miami Real Estate Advisor — Knowledge & Citation Graph</title>
<style>
  body {{ margin: 0; background: #09080E; color: #F4F2FA; font-family: system-ui, sans-serif; overflow: hidden; }}
  #hud {{ position: fixed; top: 16px; left: 16px; background: #181526; padding: 14px 18px; border-radius: 12px;
          border: 1px solid rgba(139,92,246,0.28); box-shadow: 0 10px 28px rgba(0,0,0,0.65); z-index: 10; }}
  h1 {{ margin: 0 0 6px; font-size: 16px; color: #B49BF8; }}
  p {{ margin: 0; font-size: 12px; color: #B6B0CB; }}
  canvas {{ display: block; width: 100vw; height: 100vh; }}
</style>
</head>
<body>
<div id="hud">
  <h1>Miami Real Estate Knowledge Graph</h1>
  <p>Nodes: {graph['summary']['total_nodes']} · Edges: {graph['summary']['total_edges']} (Cites: {graph['summary']['cites_edges']}, Defines: {graph['summary']['defines_edges']})</p>
</div>
<canvas id="c"></canvas>
<script>
const DATA = {payload};
const canvas = document.getElementById('c');
const ctx = canvas.getContext('2d');
let W = canvas.width = window.innerWidth, H = canvas.height = window.innerHeight;
window.addEventListener('resize', () => {{ W = canvas.width = window.innerWidth; H = canvas.height = window.innerHeight; }});
const COLORS = {{ source: '#8B5CF6', section: '#2DD4BF', entity: '#FBBF24', metric: '#38BDF8', area: '#FB7185', version: '#A78BFA' }};
const nodes = DATA.nodes.map((n, i) => ({{
  ...n,
  x: W/2 + Math.cos(i * 2.39996) * Math.min(W, H) * 0.35 * Math.sqrt((i+1)/DATA.nodes.length),
  y: H/2 + Math.sin(i * 2.39996) * Math.min(W, H) * 0.35 * Math.sqrt((i+1)/DATA.nodes.length),
  vx: 0, vy: 0
}}));
const byId = Object.fromEntries(nodes.map(n => [n.id, n]));
function step() {{
  ctx.clearRect(0, 0, W, H);
  for (const e of DATA.edges) {{
    const a = byId[e.source], b = byId[e.target];
    if (!a || !b) continue;
    ctx.strokeStyle = e.relation === 'cites' ? 'rgba(45,212,191,0.45)' : 'rgba(139,92,246,0.22)';
    ctx.lineWidth = e.relation === 'cites' ? 1.5 : 1;
    ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.stroke();
  }}
  for (const n of nodes) {{
    ctx.fillStyle = COLORS[n.kind] || '#B49BF8';
    ctx.beginPath();
    ctx.arc(n.x, n.y, n.kind === 'source' ? 7 : 4.5, 0, Math.PI * 2);
    ctx.fill();
  }}
}}
step();
</script>
</body>
</html>"""
    dest.write_text(html, encoding="utf-8")
    return dest
