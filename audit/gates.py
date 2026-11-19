"""Audit gates 1–6 as pure functions (plan v2 §7.3). Gate 7 (golden-set eval) lives in audit/golden.py.

Every gate returns a GateResult; decide() combines them. No gate reads or writes storage.
"""
import difflib
import re
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta

ORDER = ["PASS", "PASS_TAGGED", "SKIP", "FLAG", "FAIL"]  # least → most severe
OFFICIAL = {"law", "gov"}            # official text: no tos_checked needed, no PII redaction
FH_EXEMPT = {"law", "ethics", "gov"}  # these quote prohibited phrases as examples


@dataclass
class GateResult:
    gate: int
    outcome: str = "PASS"
    rule: str = ""
    evidence: str = ""
    tags: list = field(default_factory=list)

    def as_dict(self) -> dict:
        return asdict(self)


def decide(results: list[GateResult]) -> tuple[str, list[str]]:
    """Chunk outcome = most severe gate outcome; tags = union of all gate tags."""
    outcome = max((r.outcome for r in results), key=ORDER.index, default="PASS")
    return outcome, sorted({t for r in results for t in r.tags})


# --- numbers (shared with Gate 5 and the advisor guardrails) --------------------------------

NUMBER = re.compile(r"(?<![\w.])(\d[\d,]*(?:\.\d+)?)(?:\s?(million|thousand|[kKmM])(?![A-Za-z]))?")
SCALE = {"million": 1e6, "thousand": 1e3, "k": 1e3, "m": 1e6}


def number_spans(text: str) -> list[tuple[str, float]]:
    """[(raw text, value)] for every number; '$455K' → 455000, '1.2 million' → 1200000."""
    out = []
    for m in NUMBER.finditer(text):
        try:
            value = float(m.group(1).replace(",", ""))
        except ValueError:
            continue
        out.append((m.group(0), value * SCALE.get((m.group(2) or "").lower(), 1)))
    return out


def numbers_in(text: str) -> list[float]:
    return [v for _, v in number_spans(text)]


def same_number(a: float, b: float) -> bool:
    return abs(a - b) <= max(0.005, abs(b) * 1e-6)


# --- Gate 1: fetch integrity ----------------------------------------------------------------

PAYWALL = re.compile(r"subscribe to (continue|read)|sign in to (continue|read)|log ?in to (continue|view)|"
                     r"members[- ]only|create an account to (continue|read)", re.I)
CONTENT_TYPES = {"pdf": ("pdf", "octet-stream"), "html": ("html",), "rss": ("xml", "rss", "atom"), "js": ("text", "markdown")}


def gate_fetch(record: dict, source: dict, prev_record: dict | None = None) -> GateResult:
    status, text_len, head = record.get("http_status"), record.get("text_len", 0), record.get("text_head", "")
    if status != 200:
        return GateResult(1, "FAIL", "http_status", f"status {status} {record.get('error', '')}".strip())
    ctype = record.get("content_type", "")
    if ctype and not any(s in ctype for s in CONTENT_TYPES[source["type"]]):
        return GateResult(1, "FAIL", "content_type", f"{ctype} for a {source['type']} source")
    hit = PAYWALL.search(head[:1000]) or (PAYWALL.search(head) if text_len < 3000 else None)
    if hit:
        return GateResult(1, "FAIL", "paywall", hit.group(0))
    if text_len == 0 or (source["type"] != "rss" and text_len < 500):
        return GateResult(1, "FAIL", "too_short", f"text_len={text_len} {record.get('error', '')}".strip())
    expected = source.get("expected_min_chars") or 0
    if expected and text_len < 0.5 * expected:
        return GateResult(1, "FLAG", "truncated", f"text_len={text_len} < 50% of expected {expected}")
    if prev_record and prev_record.get("text_len") and text_len < 0.7 * prev_record["text_len"]:
        return GateResult(1, "FLAG", "shrunk", f"text_len={text_len} vs previous {prev_record['text_len']}")
    return GateResult(1)


# --- Gate 2: schema ---------------------------------------------------------------------------

REQUIRED = {"chunk_id": str, "source_id": str, "url": str, "tier": int, "category": str, "geo": str,
            "section": str, "title": str, "as_of": str, "as_of_source": str, "fetched_at": str,
            "last_verified_at": str, "version": int, "text_hash": str, "embed_model": str, "license": str,
            "numeric": bool, "tags": str, "latest": bool, "superseded_by": str, "text": str}
ISO_DATE = re.compile(r"^\d{4}(-(0[1-9]|1[0-2])(-(0[1-9]|[12]\d|3[01]))?)?$")


def gate_schema(chunk: dict, source: dict, pinned_model: str) -> GateResult:
    for name, typ in REQUIRED.items():
        if not isinstance(chunk.get(name), typ):
            return GateResult(2, "FAIL", "bad_field", f"{name}={chunk.get(name)!r}")
    if chunk["tier"] not in (1, 2, 3):
        return GateResult(2, "FAIL", "bad_tier", str(chunk["tier"]))
    if not ISO_DATE.match(chunk["as_of"]):
        return GateResult(2, "FAIL", "bad_as_of", chunk["as_of"])
    if source["chunking"] == "by_subsection" and not chunk["section"]:
        return GateResult(2, "FAIL", "missing_section", chunk["chunk_id"])
    if chunk["embed_model"] != pinned_model:
        return GateResult(2, "FAIL", "wrong_embed_model", f"{chunk['embed_model']} != {pinned_model}")
    if chunk["as_of_source"] == "inferred":
        if source["numeric"] and source["tier"] == 1:
            return GateResult(2, "FLAG", "as_of_inferred", "numeric Tier 1 source needs a date parsed from the document")
        return GateResult(2, "PASS_TAGGED", "as_of_inferred", "", ["as_of_inferred"])
    return GateResult(2)


# --- Gate 3: freshness + change ---------------------------------------------------------------

CADENCE_DAYS = {"daily": 1, "weekly": 7, "monthly": 31, "quarterly": 92}


def period_end(as_of: str) -> date:
    """'2026' → Dec 31, '2026-09' → Sep 30, '2026-10-22' → that day."""
    parts = [int(p) for p in as_of.split("-")]
    if len(parts) == 3:
        return date(*parts)
    if len(parts) == 2:
        year, month = parts
        return date(year + month // 12, month % 12 + 1, 1) - timedelta(days=1)
    return date(parts[0], 12, 31)


def unified_diff(old: str, new: str, name: str, limit: int = 4000) -> str:
    lines = difflib.unified_diff(old.splitlines(), new.splitlines(), f"{name} (promoted)", f"{name} (staged)", lineterm="")
    return "\n".join(lines)[:limit]


def gate_freshness(chunk: dict, source: dict, prev_chunk: dict | None, today: date) -> GateResult:
    if prev_chunk and prev_chunk["text_hash"] == chunk["text_hash"]:
        return GateResult(3, "SKIP", "unchanged")
    if source["freshness_basis"] == "content" and source["type"] != "rss" and source["cadence"] in CADENCE_DAYS:
        try:
            age = (today - period_end(chunk["as_of"])).days
        except ValueError:
            return GateResult(3, "FLAG", "bad_as_of", chunk["as_of"])
        limit = CADENCE_DAYS[source["cadence"]] * 1.5
        if age > limit:
            return GateResult(3, "FLAG", "stale", f"as_of {chunk['as_of']} is {age} days old (limit {limit:.0f})")
    if prev_chunk:
        # Law/gov text should not change silently; reports and rate pages change every period by design.
        if source["tier"] == 1 and source["freshness_basis"] == "verified":
            return GateResult(3, "FLAG", "tier1_changed", unified_diff(prev_chunk["text"], chunk["text"], chunk["chunk_id"]))
        return GateResult(3, "PASS", "new_version", f"replaces v{prev_chunk['version']}")
    return GateResult(3)


def gate_feed(item_dates: list[str], today: date) -> GateResult:
    """RSS freshness is checked per feed: a feed whose newest item is > 7 days old has probably moved."""
    dates = [period_end(d) for d in item_dates if d and ISO_DATE.match(d)]
    if not dates:
        return GateResult(3, "FLAG", "feed_no_dates", "no item dates parsed")
    age = (today - max(dates)).days
    if age > 7:
        return GateResult(3, "FLAG", "feed_stale", f"newest item is {age} days old")
    return GateResult(3)


# --- Gate 4: dedup ------------------------------------------------------------------------------

def gate_dedup(chunk: dict, source: dict, matches: list[dict]) -> GateResult:
    """matches: promoted chunks from OTHER sources that are exact (score 1.0) or near (cosine ≥ 0.97) duplicates:
    [{"chunk_id", "source_id", "tier", "canonical", "text_hash", "score"}]."""
    if not matches:
        return GateResult(4)
    best = max(matches, key=lambda m: m["score"])
    mine = (not source.get("canonical", True), source["tier"])  # lower tuple wins
    theirs = (not best["canonical"], best["tier"])
    if mine > theirs or (mine == theirs and best["text_hash"] == chunk["text_hash"]):
        return GateResult(4, "SKIP", "duplicate_of", best["chunk_id"])
    if mine == theirs:
        return GateResult(4, "FLAG", "same_tier_conflict",
                          f"near-duplicate of {best['chunk_id']} (cosine {best['score']:.3f}) but the text differs")
    return GateResult(4, "PASS", "wins_over_duplicate", best["chunk_id"])


# --- Gate 5: numeric sanity -----------------------------------------------------------------------

RANGES = {"median_sale_price": (1, 100_000_000), "closed_sales": (0, 1_000_000), "active_inventory": (0, 1_000_000),
          "months_supply": (0, 36), "median_dom": (0, 730), "rate_30y_fixed": (0, 20), "rate_15y_fixed": (0, 20)}
PRICE_LIKE = {"median_sale_price", "rate_30y_fixed", "rate_15y_fixed"}  # jump limit 25%; counts 60%


def _ws(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def grounded(stat: dict, source_text: str) -> bool:
    """The quote must appear verbatim in the source and the value must appear in the quote."""
    quote = str(stat.get("quote") or "")
    try:
        value = float(stat["value"])
    except (KeyError, TypeError, ValueError):
        return False
    return bool(quote) and _ws(quote) in _ws(source_text) and any(same_number(n, value) for n in numbers_in(quote))


def gate_numeric(source: dict, stats: list[dict], source_text: str, previous: dict,
                 tier1: dict | None = None) -> tuple[GateResult, list[dict]]:
    """Checks the stats extracted from one chunk. previous: {(geo, type, metric): value of prior period};
    tier1 (stretch): {(geo, type, metric, period): Tier 1 value}. Returns (result, accepted stats)."""
    problems, accepted, tags = [], [], set()
    # Match Tier 1 by month: a dashboard's "2026-10" must be compared with the report's "2026-10-20"
    # (exact-string matching meant the conflict check never fired).
    tier1_by_month = {(*k[:3], str(k[3])[:7]): v for k, v in tier1.items()} if tier1 is not None else None
    for stat in stats:
        key = (stat.get("geo"), stat.get("property_type"), stat.get("metric"))
        label = f"{'/'.join(map(str, key))} {stat.get('period')}={stat.get('value')}"
        if stat.get("metric") not in RANGES or not grounded(stat, source_text):
            problems.append(("FLAG", f"ungrounded {label} (dropped)"))
            continue
        value = float(stat["value"])
        low, high = RANGES[stat["metric"]]
        if not low <= value <= high:
            problems.append(("FAIL", f"out_of_range {label}"))
            continue
        prev = previous.get(key)
        limit = 0.25 if stat["metric"] in PRICE_LIKE else 0.60
        if prev and abs(value - prev) / prev > limit:
            problems.append(("FLAG", f"jump {label} vs previous period {prev:g}"))
            continue
        if tier1_by_month is not None and source["tier"] != 1:
            ref = tier1_by_month.get((*key, str(stat.get("period"))[:7]))
            if ref is None:
                tags.add("uncorroborated")
                stat = stat | {"tags": "uncorroborated"}
            elif abs(value - ref) / ref > 0.10:
                problems.append(("FLAG", f"conflict {label} vs Tier 1 {ref:g}"))
                continue
        accepted.append(stat)
    if not problems:
        return GateResult(5, "PASS_TAGGED" if tags else "PASS", ",".join(sorted(tags)), "", sorted(tags)), accepted
    outcome = "FAIL" if any(o == "FAIL" for o, _ in problems) else "FLAG"
    rules = ",".join(sorted({msg.split()[0] for _, msg in problems}))
    return GateResult(5, outcome, rules, "\n".join(msg for _, msg in problems), sorted(tags)), accepted


# --- Gate 6: compliance -----------------------------------------------------------------------------

SSN = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")
PHONE = re.compile(r"(?<!\d)(?:\+?1[\s.-]?)?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]\d{4}(?!\d)")
INJECTION = re.compile(
    r"ignore (all |any )?(previous|prior|above) (instructions|prompts)|you are now (a|an|the)\b|"
    r"system prompt|disregard (your|the|all) (rules|instructions)|"
    r"style\s*=\s*['\"][^'\"]*(?:display\s*:\s*none|visibility\s*:\s*hidden|font-size\s*:\s*0|opacity\s*:\s*0)",
    re.I,
)
FH_PHRASES = re.compile(
    r"\b(perfect|great|ideal) for (young )?(families|family|kids|singles|couples|retirees)\b|\bno (kids|children)\b|"
    r"\badults? only\b|\bfamily[- ]friendly\b|\b(christian|jewish|muslim|catholic|hindu) (community|neighborhood|area)\b|"
    r"\bexclusive (community|neighborhood|area)\b|\bsafe (neighborhood|area|community)\b|\bgood element\b", re.I)
_GROUPS = r"(hispanic|latino|latina|black|white|asian|haitian|cuban|venezuelan|jewish|arab|immigrant)s?"
_PLACES = r"(area|neighborhood|community|residents|enclave)"
FH_GROUP = re.compile(rf"\b{_GROUPS}\b(?:\W+\w+){{0,5}}?\W+{_PLACES}\b|\b{_PLACES}\b(?:\W+\w+){{0,5}}?\W+{_GROUPS}\b", re.I)


def fair_housing_hit(text: str):
    return FH_PHRASES.search(text) or FH_GROUP.search(text)


def gate_compliance(chunk: dict, source: dict, classify=None) -> tuple[GateResult, str]:
    """Returns (result, text with PII redacted). classify(text) → {"label": steering|reporting|none|uncertain};
    None means no LLM is configured, so Fair Housing hits go to a human (FLAG)."""
    text = chunk["text"]
    body = text.split("\n", 1)[1] if "\n" in text else text  # without the breadcrumb line
    found: list[tuple[str, str, str, list]] = []
    if source["license"] == "rss_summary_only" and len(body) > 600:
        found.append(("FAIL", "rss_body_too_long", f"{len(body)} chars > 600", []))
    if source["license"] == "licensed" and not source.get("local_path"):
        found.append(("FAIL", "licensed_not_local", "licensed text must come from the owned local copy", []))
    if source["category"] not in OFFICIAL and source["license"] != "licensed" and not source.get("tos_checked"):
        found.append(("FAIL", "tos_unchecked", "review robots.txt/terms, then set tos_checked in the manifest", []))
    if SSN.search(text):
        found.append(("FAIL", "ssn_like", "SSN-like number", []))
    if hit := INJECTION.search(text):
        found.append(("FLAG", "prompt_injection", hit.group(0), []))
    if source["category"] not in OFFICIAL:
        redacted = EMAIL.sub("[email]", PHONE.sub("[phone]", text))
        if redacted != text:
            text = redacted
            found.append(("PASS_TAGGED", "pii_redacted", "", ["pii_redacted"]))
    if source["category"] not in FH_EXEMPT and (hit := fair_housing_hit(body)):
        try:
            label = (classify(body) or {}).get("label", "uncertain") if classify else "uncertain"
        except Exception:  # an LLM error must never auto-pass a Fair Housing hit
            label = "uncertain"
        if label == "steering" and source["tier"] == 3:
            found.append(("FAIL", "fh_steering", hit.group(0), []))
        elif label in ("steering", "reporting"):
            found.append(("PASS_TAGGED", "fh_review", hit.group(0), ["fh_review"]))
        elif label != "none":
            found.append(("FLAG", "fh_uncertain", hit.group(0), []))
    if not found:
        return GateResult(6), text
    outcome = max((f[0] for f in found), key=ORDER.index)
    return GateResult(6, outcome, ",".join(f[1] for f in found), "; ".join(f[2] for f in found if f[2]),
                      sorted({t for f in found for t in f[3]})), text
