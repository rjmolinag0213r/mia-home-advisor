"""Market Speed: will homes in this ZIP code sell in 75 days or less next quarter?

The forecasts are made offline by ml/market_speed/train.py (scikit-learn + PyTorch, GPU when
available) from the Redfin Housing Market Tracker, and saved to data/market_speed.json. This
module only reads that file, so the web app needs no machine-learning libraries.

Used by: the Market Speed tab (/api/market-speed), the chat tool get_market_speed, the offline
answers, and the Property Lookup answer (the picked lot's ZIP code becomes an extra source).
"""
import json
import re
import threading
from pathlib import Path

import config

SOURCE_ID = "redfin_market_speed"
SOURCE_NAMES = {SOURCE_ID: "Redfin market data + MIA Market Speed model (ZIP forecast)"}
FILE_NAME = "market_speed.json"
# South Florida ZIP codes in the data start with 330-334.
ZIP_RE = re.compile(r"\b(33[0-4]\d{2})\b")
# "How fast do homes sell in 33127?", "days on market in 33142", "is 33054 a slow market?"
QUESTION = re.compile(r"how (fast|quick(ly)?|long)|days on market|sell (fast|quick|slow)|market speed|"
                      r"fast market|slow market|liquid|time to sell|take to sell", re.I)

_lock = threading.Lock()
_cache: dict = {"key": None, "data": None}


def path() -> Path:
    return Path(config.DATA_DIR) / FILE_NAME


def load() -> dict | None:
    """The forecast file (cached until it changes on disk), or None when it hasn't been built."""
    p = path()
    try:
        stat = p.stat()
    except OSError:
        return None
    key = (str(p), stat.st_mtime_ns, stat.st_size)
    with _lock:
        if _cache["key"] != key:
            try:
                _cache["data"] = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                _cache["data"] = None
            _cache["key"] = key
        return _cache["data"]


def available() -> bool:
    return bool((load() or {}).get("zips"))


def find_zip(text: str) -> str | None:
    m = ZIP_RE.search(text or "")
    return m.group(1) if m else None


def _meta(data: dict) -> dict:
    return {k: data.get(k) for k in ("source_id", "source_name", "source_url", "as_of", "current_window",
                                     "forecast_window", "threshold_days", "model")}


def lookup(zip_code: str) -> dict:
    """Forecast for one ZIP code: {"found": True, probability_fast, outlook, current, history, ...}."""
    data = load()
    z = str(zip_code or "").strip()[:5]
    if not data:
        return {"found": False, "zip": z, "reason": "The Market Speed forecasts haven't been built yet."}
    entry = (data.get("zips") or {}).get(z)
    if not entry:
        return {"found": False, "zip": z, **_meta(data),
                "reason": "No recent Redfin data for this ZIP code (too few single-family sales), "
                          "or it's outside Miami-Dade, Broward and Palm Beach."}
    return {"found": True, **_meta(data), **entry, "sample": False,
            "source_name": SOURCE_NAMES[SOURCE_ID]}


def overview() -> dict:
    """Everything the Market Speed tab needs for its list and model card (no per-ZIP history)."""
    data = load()
    if not data:
        return {"available": False}
    zips = [{"zip": z, "county": e["county"], "probability_fast": e["probability_fast"], "outlook": e["outlook"],
             "median_days_on_market": e["current"].get("median_days_on_market"),
             "median_sale_price": e["current"].get("median_sale_price")}
            for z, e in sorted((data.get("zips") or {}).items())]
    return {"available": True, **_meta(data), "zip_count": len(zips), "zips": zips}


def _money(v) -> str:
    return f"${int(v):,}" if v is not None else "not reported"


def _n(v) -> str:
    """54.0 → "54", 4.7 → "4.7", None → "not reported"."""
    if v is None:
        return "not reported"
    return f"{int(v):,}" if float(v).is_integer() else f"{v:g}"


def source_text(entry: dict) -> str:
    """Cite-able text for the chat (every number the answer may use appears here)."""
    c = entry.get("current") or {}
    pct = round(entry["probability_fast"] * 100)
    dom = c.get("median_days_on_market")
    lines = [
        f"Market Speed forecast for ZIP {entry['zip']} ({entry['county']} County), single-family homes.",
        f"MIA's model estimates a {pct}% chance that the median days on market will be "
        f"{entry['threshold_days']} days or less in {entry['forecast_window']} ({entry['outlook']}).",
        f"Latest Redfin window {entry['current_window']}: median days on market "
        f"{_n(dom)}, median sale price {_money(c.get('median_sale_price'))}, homes sold {_n(c.get('homes_sold'))}, "
        f"average sale-to-list {_n(c.get('sale_to_list_pct'))}%, months of supply {_n(c.get('months_of_supply'))}.",
        f"Model: {entry['model']['name']} trained on Redfin ZIP data; test ROC-AUC "
        f"{entry['model']['test_roc_auc_mar_apr_2026']} on Mar–Apr 2026 (a ranking score, 1.0 is perfect).",
        "This is a ZIP-level market screen, not a prediction for one specific house.",
    ]
    return " ".join(lines)


def source(entry: dict) -> dict:
    return {
        "chunk_id": f"{SOURCE_ID}__{entry['zip']}",
        "source_id": SOURCE_ID,
        "section": f"ZIP {entry['zip']}",
        "title": f"{SOURCE_NAMES[SOURCE_ID]} · ZIP {entry['zip']}",
        "tier": 2,
        "category": "market",
        "as_of": entry.get("as_of") or "",
        "url": entry.get("source_url") or "",
        "text": source_text(entry),
    }


def source_for_zip(zip_code: str) -> dict | None:
    entry = lookup(zip_code)
    return source(entry) if entry.get("found") else None


def add_property_note(answer: str, entry: dict, ref: int, disclaimer: str) -> str:
    """Add one cited line about the lot's ZIP code to the offline Property Lookup answer."""
    pct = round(entry["probability_fast"] * 100)
    note = (f"**Market speed, ZIP {entry['zip']}:** {entry['outlook']}, a {pct}% chance that homes there sell in "
            f"{entry['threshold_days']} days or less in {entry['forecast_window']} [{ref}]. "
            "See the 📈 Market Speed tab for details.")
    if disclaimer in answer:
        head, _, tail = answer.rpartition(disclaimer)
        return "\n\n".join([head.rstrip(), note, disclaimer + tail])
    return answer.rstrip() + "\n\n" + note


def offline_answer(entry: dict, ref: int, disclaimer: str) -> str:
    """Grounded-rules reply (no LLM): only numbers from the forecast file, cited as [ref]."""
    c = entry.get("current") or {}
    pct = round(entry["probability_fast"] * 100)
    dom = c.get("median_days_on_market")
    now = (f"Right now ({entry['current_window']}) the median single-family home there sold in **{int(dom)} days** "
           f"for a median of {_money(c.get('median_sale_price'))} [{ref}]."
           if dom is not None else f"Redfin didn't report a median days on market for {entry['current_window']} [{ref}].")
    return (
        f"**ZIP {entry['zip']} ({entry['county']} County): {entry['outlook']}.** MIA's Market Speed model gives a "
        f"**{pct}% chance** that homes there will sell in {entry['threshold_days']} days or less (median) in "
        f"{entry['forecast_window']} [{ref}].\n\n{now}\n\n"
        "What it means for you: in a fast market expect competition and less room to negotiate; in a slow one you "
        "may have more leverage on price and repairs. This is a ZIP-level screen from Redfin data, not a prediction "
        f"for one specific house. {disclaimer}"
    )
