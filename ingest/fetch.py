"""Fetch a manifest source and extract text units (plan v2 §5). Stdlib only; pymupdf/trafilatura optional."""
import hashlib
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

import config
from ingest import normalize

RSS_SUMMARY_MAX = 600
EXT = {"pdf": "pdf", "html": "html", "rss": "xml", "js": "md"}
LOCAL_TYPES = {".pdf": "application/pdf", ".html": "text/html", ".htm": "text/html", ".xml": "application/rss+xml",
               ".txt": "text/plain", ".md": "text/plain"}
_last_hit: dict[str, float] = {}
_robots: dict[str, urllib.robotparser.RobotFileParser] = {}


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def http_get(url: str, retries: int = 3, etag: str = "") -> dict:
    """GET with User-Agent, 30 s timeout, retries with backoff, conditional ETag, and ≤ 1 request/second per host."""
    host = urllib.parse.urlsplit(url).netloc
    wait = 1.0 - (time.time() - _last_hit.get(host, 0.0))
    if wait > 0:
        time.sleep(wait)
    headers = {"User-Agent": config.USER_AGENT}
    if etag:
        headers["If-None-Match"] = etag
    req = urllib.request.Request(url, headers=headers)
    error = ""
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                _last_hit[host] = time.time()
                return {"status": resp.status, "content_type": resp.headers.get_content_type(),
                        "charset": resp.headers.get_content_charset() or "utf-8", "body": resp.read(),
                        "etag": resp.headers.get("ETag", ""), "not_modified": False, "error": ""}
        except urllib.error.HTTPError as exc:
            _last_hit[host] = time.time()
            if exc.code == 304:
                return {"status": 304, "content_type": "", "charset": "utf-8", "body": b"",
                        "etag": etag, "not_modified": True, "error": ""}
            error = f"HTTP {exc.code}"
            if exc.code < 500:
                break
        except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
            error = str(exc)
        if attempt < retries - 1:
            time.sleep(2 ** attempt)
    status = int(error[5:]) if error.startswith("HTTP ") else 0
    return {"status": status, "content_type": "", "charset": "utf-8", "body": b"", "etag": "",
            "not_modified": False, "error": error}


def robots_allows(url: str) -> bool:
    parts = urllib.parse.urlsplit(url)
    base = f"{parts.scheme}://{parts.netloc}"
    if base not in _robots:
        parser = urllib.robotparser.RobotFileParser()
        resp = http_get(base + "/robots.txt", retries=1)
        if resp["status"] == 200:
            parser.parse(resp["body"].decode("utf-8", "replace").splitlines())
        elif resp["status"] in (401, 403):
            parser.disallow_all = True
        else:
            parser.allow_all = True  # no robots.txt
        _robots[base] = parser
    return _robots[base].can_fetch(config.USER_AGENT, url)


def html_text(html: str, generic: bool) -> str:
    """Law pages use the block-aware stdlib extractor (keeps one section/subsection per line)."""
    if generic:
        try:
            import trafilatura
            text = trafilatura.extract(html, include_tables=True)
            if text:
                return normalize.normalize_text(text)
        except ImportError:
            pass
    return normalize.normalize_text(normalize.html_to_text(html))


def _stdlib_pdf_pages(raw: bytes) -> list[str]:
    """Stdlib fallback for extracting text from PDF streams when PyMuPDF (fitz) is not installed."""
    import re as _re
    import zlib as _zlib

    pages = []
    for m in _re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", raw, _re.S):
        chunk = m.group(1)
        for candidate in (chunk,):
            try:
                data = _zlib.decompress(candidate)
            except Exception:
                data = candidate
            text_stream = data.decode("latin-1", errors="ignore")
            if "BT" not in text_stream and "Tj" not in text_stream:
                continue
            lines = []
            for lit in _re.finditer(r"\(((?:\\.|[^\\()])*)\)\s*Tj", text_stream):
                s = lit.group(1).replace(r"\(", "(").replace(r"\)", ")").replace(r"\\", "\\")
                lines.append(s)
            if lines:
                pages.append(normalize.normalize_text("\n".join(lines)))
    if not pages:
        # Fallback if raw text is UTF-8 plain text wrapped in a local test PDF
        decoded = raw.decode("utf-8", errors="ignore")
        if decoded.strip():
            pages = [normalize.normalize_text(decoded)]
    return pages


def pdf_pages(raw: bytes) -> list[str]:
    try:
        import fitz  # pip install pymupdf
        with fitz.open(stream=raw, filetype="pdf") as doc:
            pages = [normalize.normalize_text(page.get_text()) for page in doc]
    except ImportError:
        pages = _stdlib_pdf_pages(raw)
    # Drop running headers/footers: lines repeated on more than half the pages.
    counts = Counter(line for page in pages for line in set(page.splitlines()))
    repeated = {line for line, n in counts.items() if len(pages) > 3 and n > len(pages) / 2}
    return ["\n".join(l for l in page.splitlines() if l not in repeated) for page in pages]


def _child(node, *names):
    for child in node:
        if child.tag.rsplit("}", 1)[-1] in names:
            return child
    return None


def _text(node) -> str:
    return (node.text or "").strip() if node is not None else ""


def _parse_date(value: str) -> str:
    if not value:
        return ""
    try:
        return parsedate_to_datetime(value).date().isoformat()
    except (TypeError, ValueError):
        return value[:10] if value[:4].isdigit() else ""


def parse_rss(raw: bytes) -> list[dict]:
    """RSS 2.0 / Atom → items with title, summary (≤ 600 chars), link, published (YYYY-MM-DD)."""
    items = []
    for node in ET.fromstring(raw).iter():
        if node.tag.rsplit("}", 1)[-1] not in ("item", "entry"):
            continue
        link = _child(node, "link")
        summary = normalize.normalize_text(normalize.html_to_text(_text(_child(node, "description", "summary"))))
        items.append({
            "title": normalize.normalize_text(_text(_child(node, "title"))),
            "summary": summary[:RSS_SUMMARY_MAX],
            "link": _text(link) or (link.get("href", "") if link is not None else ""),
            "published": _parse_date(_text(_child(node, "pubDate", "published", "updated"))),
        })
    return items


def extract(source: dict, raw: bytes, charset: str = "utf-8") -> tuple[str, list[dict], int]:
    """Raw bytes → (full normalized text, units, page count). Units: {"path", "title", "text", ...}."""
    kind, pages, page_texts = source["type"], 0, []
    if kind == "rss":
        items = parse_rss(raw)
        units = [{"path": hashlib.sha1((i["link"] or i["title"]).encode()).hexdigest()[:12], "title": i["title"],
                  "text": i["summary"], "url": i["link"], "as_of": i["published"]} for i in items]
        return "\n".join(f"{i['title']}\n{i['summary']}" for i in items), units, 0
    if kind == "pdf":
        page_texts = pdf_pages(raw)
        pages, full = len(page_texts), "\n".join(page_texts)
    elif kind == "html":
        full = html_text(raw.decode(charset, "replace"), generic=source["chunking"] != "by_subsection")
    else:  # js via Jina Reader returns markdown/plain text
        full = normalize.normalize_text(raw.decode(charset, "replace"))
    if source["chunking"] == "by_subsection" and (units := normalize.split_law(full)):
        return full, units, pages
    if page_texts and source["chunking"] == "by_page":
        units = [{"path": f"p{n}", "title": f"page {n}", "text": t} for n, t in enumerate(page_texts, 1)]
    else:
        units = [{"path": f"part{n}", "title": piece.splitlines()[0][:80], "text": piece}
                 for n, piece in enumerate(normalize.pack(full), 1)]
    return full, units, pages


def _latest_archive_bytes(source: dict, root: Path) -> tuple[bytes, str]:
    archive = root / "archive" / source["id"]
    if not archive.exists():
        return b"", ""
    files = sorted(archive.glob(f"*.{EXT[source['type']]}"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not files:
        return b"", ""
    return files[0].read_bytes(), LOCAL_TYPES.get(files[0].suffix.lower(), "text/html")


def fetch_source(source: dict, root: Path | None = None, *, from_archive: bool = False,
                 prev_etag: str = "") -> tuple[dict, str, list[dict]]:
    """Download (or read the owned local/archived copy of) one source, archive the raw bytes, extract units."""
    root = Path(root or config.DATA_DIR)
    record = {"source_id": source["id"], "url": source["url"], "fetched_at": now_iso(), "fetcher": source["type"],
              "http_status": 0, "content_type": "", "bytes": 0, "raw_hash": "", "text_len": 0, "text_head": "",
              "pages": 0, "etag": "", "not_modified": False, "error": ""}
    if from_archive:
        body, ctype = _latest_archive_bytes(source, root)
        if not body:
            record["error"] = f"no archived file found for {source['id']}"
            return record, "", []
        resp = {"status": 200, "content_type": ctype, "charset": "utf-8", "body": body,
                "etag": prev_etag, "not_modified": False, "error": ""}
    elif source.get("local_path") or source["license"] == "licensed":
        # Owned copies, and public documents from sites that block automated clients, are saved by hand.
        path = config.project_path(source.get("local_path") or "")
        if not source.get("local_path") or not path.is_file():
            record["error"] = f"local copy missing: save the document to {source.get('local_path') or 'local_path'}"
            return record, "", []
        resp = {"status": 200, "content_type": LOCAL_TYPES.get(path.suffix.lower(), ""), "charset": "utf-8",
                "body": path.read_bytes(), "etag": "", "not_modified": False, "error": ""}
    else:
        if not robots_allows(source["url"]):
            record["error"] = "robots.txt disallows this URL"
            return record, "", []
        url = "https://r.jina.ai/" + source["url"] if source["type"] == "js" else source["url"]
        resp = http_get(url, etag=prev_etag)
        if resp.get("not_modified"):
            body, ctype = _latest_archive_bytes(source, root)
            if body:
                resp = {"status": 200, "content_type": ctype, "charset": "utf-8", "body": body,
                        "etag": resp["etag"], "not_modified": True, "error": ""}
    record.update(http_status=resp["status"], content_type=resp["content_type"], bytes=len(resp["body"]),
                  etag=resp["etag"], not_modified=resp.get("not_modified", False), error=resp["error"])
    if resp["status"] != 200 or not resp["body"]:
        return record, "", []
    raw_hash = hashlib.sha256(resp["body"]).hexdigest()
    archive = root / "archive" / source["id"]
    archive.mkdir(parents=True, exist_ok=True)
    (archive / f"{raw_hash[:16]}.{EXT[source['type']]}").write_bytes(resp["body"])
    record["raw_hash"] = "sha256:" + raw_hash
    try:
        full, units, pages = extract(source, resp["body"], resp["charset"])
    except ImportError as exc:
        record["error"] = f"missing package: {exc.name} (see requirements.txt)"
        return record, "", []
    except (ET.ParseError, ValueError, RuntimeError) as exc:
        record["error"] = f"extract failed: {exc}"
        return record, "", []
    record.update(text_len=len(full), text_head=full[:3000], pages=pages)
    return record, full, units
