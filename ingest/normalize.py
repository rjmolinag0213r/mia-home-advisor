"""Text normalization, hashing and law (sub)section splitting — stdlib only (plan v2 §5–6)."""
import hashlib
import re
import unicodedata
from html.parser import HTMLParser

MAX_CHARS = 2800  # ≈ 700 tokens per chunk

BLOCK_TAGS = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article",
              "table", "ul", "ol", "dd", "dt", "blockquote", "pre"}
SKIP_TAGS = {"script", "style", "nav", "header", "footer", "noscript", "form", "svg", "button", "aside"}

NOISE_LINE = re.compile(
    r"^(last (updated|modified|reviewed)\b.*|page \d+( of \d+)?|printed on\b.*|copyright\b.*|©.*|"
    r"skip to (main )?content|(accept|reject)( all)? cookies.*|this (site|website) uses cookies.*)$",
    re.I,
)

STATUTE_HEAD = re.compile(r"^(\d{1,3}\.\d{2,4})\s+(.{3,300}?)\.?\s*(?:—|--)\s*(.*)$")
RULE_HEAD = re.compile(r"^(\d{1,2}[A-Z]\d?-\d{1,2}\.\d{3,4})\s+([A-Z][^\n]{2,200}?)\.\s*(.*)$")
TOP_SUB = re.compile(r"^\((\d{1,2})\)")
SECOND_SUB = re.compile(r"^\(([a-z]{1,2})\)")

MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september",
          "october", "november", "december"]
_MONTH = r"\b(" + "|".join(MONTHS) + ")"


class _TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in SKIP_TAGS:
            self._skip += 1
        elif tag in BLOCK_TAGS:
            self.parts.append("\n")
        elif tag in ("td", "th"):
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag in SKIP_TAGS:
            self._skip = max(0, self._skip - 1)
        elif tag in BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self._skip:
            self.parts.append(data)


def html_to_text(html: str) -> str:
    """Block-aware HTML → text: every block element starts a new line; nav/header/footer dropped."""
    parser = _TextExtractor()
    parser.feed(html)
    parser.close()
    return "".join(parser.parts)


_CHAR_MAP = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "−": "-"})


def normalize_text(text: str) -> str:
    """Canonical text for hashing and chunking: NFKC, plain quotes, no noise lines, tidy whitespace."""
    text = unicodedata.normalize("NFKC", text).translate(_CHAR_MAP)
    lines = (re.sub(r"\s+", " ", line).strip() for line in text.splitlines())
    return "\n".join(line for line in lines if line and not NOISE_LINE.match(line))


def text_hash(text: str) -> str:
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def split_law(text: str) -> list[dict]:
    """Statute/rule text → units [{"path", "title", "text"}]: one per section, or per subsection when long."""
    sections: list[dict] = []
    for line in text.splitlines():
        head = STATUTE_HEAD.match(line) or RULE_HEAD.match(line)
        if head:
            sections.append({"section": head.group(1), "title": head.group(2).strip(),
                             "lines": [head.group(3)] if head.group(3) else []})
        elif sections:
            sections[-1]["lines"].append(line)
    units, seen = [], {}
    for sec in sections:
        for unit in _split_section(sec["section"], sec["title"], "\n".join(sec["lines"]).strip()):
            count = seen.get(unit["path"], 0)
            seen[unit["path"]] = count + 1
            if count:  # same path twice (e.g. a repeated section number): keep ids unique
                unit["path"] = f"{unit['path']}#{count + 1}"
            units.append(unit)
    return units


def _split_on(pattern: re.Pattern, body: str) -> list[tuple[str | None, str]]:
    parts, label, buf = [], None, []
    for line in body.splitlines():
        match = pattern.match(line)
        if match and buf:
            parts.append((label, "\n".join(buf)))
            buf = []
        if match:
            label = match.group(1)
        buf.append(line)
    if buf:
        parts.append((label, "\n".join(buf)))
    return parts


def _split_section(section: str, title: str, body: str) -> list[dict]:
    if len(body) <= MAX_CHARS:
        return [{"path": section, "title": title, "text": body}]
    units = []
    for label, text in _split_on(TOP_SUB, body):
        path = f"{section}({label})" if label else section
        if label is None or len(text) <= MAX_CHARS:
            units.append({"path": path, "title": title, "text": text})
            continue
        for sub, subtext in _split_on(SECOND_SUB, text):
            units.append({"path": f"{path}({sub})" if sub else path, "title": title, "text": subtext})
    return units


def pack(text: str, max_chars: int = MAX_CHARS) -> list[str]:
    """Group lines into pieces of at most max_chars (a single over-long line stays whole)."""
    pieces, buf, size = [], [], 0
    for line in text.splitlines():
        if buf and size + len(line) > max_chars:
            pieces.append("\n".join(buf))
            buf, size = [], 0
        buf.append(line)
        size += len(line) + 1
    if buf:
        pieces.append("\n".join(buf))
    return pieces


def parse_as_of(text: str) -> str | None:
    """Best-effort content date: statute edition year, a full date, or a month + year (ISO 8601)."""
    if m := re.search(r"\bThe (\d{4}) Florida Statutes\b", text):
        return m.group(1)
    head = text[:3000]
    if m := re.search(_MONTH + r"\s+(\d{1,2}),\s+(\d{4})\b", head, re.I):
        return f"{m.group(3)}-{MONTHS.index(m.group(1).lower()) + 1:02d}-{int(m.group(2)):02d}"
    if m := re.search(_MONTH + r"\s+(\d{4})\b", head, re.I):
        return f"{m.group(2)}-{MONTHS.index(m.group(1).lower()) + 1:02d}"
    return None
