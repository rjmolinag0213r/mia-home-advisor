"""Advisor tools (plan v2 §9.3).

mortgage_payment / affordability / compare_neighborhoods are TEAM-OWNED. The versions here are temporary
stand-ins with the agreed signatures so the advisor runs end to end — replace them with the team's module.
"""
from advisor import retrieval
from storage import db

PROFILE_FIELDS = ["budget", "down_payment", "down_pct", "income", "monthly_debts", "timeline", "property_type",
                  "areas", "must_haves"]
METRICS = ["median_sale_price", "closed_sales", "active_inventory", "months_supply", "median_dom",
           "rate_30y_fixed", "rate_15y_fixed"]


def search_knowledge(query: str, intent: str = "") -> list[dict]:
    return [{"ref": i, "source_id": c["source_id"], "section": c["section"], "tier": c["tier"], "as_of": c["as_of"],
             "url": c["url"], "text": c["text"][:1500]}
            for i, c in enumerate(retrieval.search_knowledge(query, intent), 1)]


def get_market_speed(zip: str) -> dict:  # noqa: A002 - the tool's argument name the model sees
    """Market Speed tool: one ZIP code's forecast (see advisor/market_speed.py)."""
    from advisor import market_speed
    res = market_speed.lookup(zip)
    if res.get("found"):
        res.pop("history", None)  # keep the tool result short; the tab shows the history
    return res


def get_market_stats(metric: str, geo: str = "miami_dade", property_type: str = "all", period: str = "latest",
                     root=None) -> dict:
    row = db.query_stat(geo, property_type, metric, period, root)
    if not row:
        return {"found": False, "metric": metric, "geo": geo, "property_type": property_type, "period": period}
    from manifest.validate import load_sources  # lazy: readable name + sample flag for the answer
    info = next((s for s in load_sources() if s["id"] == row["source_id"]), {})
    return {"found": True, **{k: row[k] for k in ("value", "unit", "period", "source_id", "as_of", "quote")},
            "source_name": info.get("name", row["source_id"]), "sample": bool(info.get("sample"))}


def pct_change(old: float, new: float) -> dict:
    return {"pct_change": round((new - old) / old * 100, 2)}


def mortgage_payment(price, down_pct, rate, term_yrs=30, taxes=0.0, insurance=0.0, hoa=0.0) -> dict:
    """TEMPORARY stand-in. rate in percent; taxes and insurance annual; hoa monthly."""
    loan = price * (1 - down_pct / 100)
    r, n = rate / 100 / 12, term_yrs * 12
    principal_interest = loan / n if r == 0 else loan * r / (1 - (1 + r) ** -n)
    total = principal_interest + taxes / 12 + insurance / 12 + hoa
    return {"loan_amount": round(loan, 2), "down_payment": round(price - loan, 2),
            "principal_interest": round(principal_interest, 2), "monthly_total": round(total, 2)}


def affordability(income, debts, down, rate, dti_max=36, term_yrs=30, taxes_ins_pct=2.0) -> dict:
    """TEMPORARY stand-in. income annual gross, debts monthly, rate in percent, taxes+insurance as % of price/yr."""
    budget = income / 12 * dti_max / 100 - debts
    r, n = rate / 100 / 12, term_yrs * 12
    factor = r / (1 - (1 + r) ** -n) if r else 1 / n
    price = (budget + down * factor) / (factor + taxes_ins_pct / 100 / 12)  # (P - down)·factor + P·t/12 = budget
    return {"max_monthly_housing": round(budget, 2), "max_price": round(max(price, 0.0), 2)}


def max_offer(value, repairs, buy_closing_pct=2.0, sell_cost_pct=8.0, holding_months=6, monthly_holding=0.0,
              profit_pct=10.0) -> dict:
    """Highest purchase price that still leaves the target profit after repairs, costs and holding.

    value: expected resale value after repairs ($). repairs: repair estimate ($). buy_closing_pct: buyer's closing
    costs as % of the purchase price. sell_cost_pct: selling costs (agent fees, seller closing) as % of resale.
    holding_months x monthly_holding: taxes, insurance, utilities, loan interest while you own it ($/month).
    profit_pct: target profit as % of resale value.
        offer + offer*closing + repairs + holding + value*selling + value*profit = value
        => offer = (value*(1 - selling - profit) - repairs - holding) / (1 + closing)
    """
    value, repairs = float(value), float(repairs)
    c, sc, pr = float(buy_closing_pct) / 100, float(sell_cost_pct) / 100, float(profit_pct) / 100
    months, monthly = float(holding_months), float(monthly_holding)
    if value <= 0:
        raise ValueError("value must be more than 0")
    if repairs < 0 or monthly < 0 or not 0 <= months <= 60:
        raise ValueError("repairs and holding costs can't be negative; holding months must be 0-60")
    if not (0 <= c <= 0.2 and 0 <= sc <= 0.3 and 0 <= pr <= 0.5):
        raise ValueError("percentages out of range (closing 0-20, selling 0-30, profit 0-50)")
    holding = months * monthly
    selling, profit = value * sc, value * pr
    offer = (value - selling - profit - repairs - holding) / (1 + c)
    works = offer > 0
    offer = max(offer, 0.0)
    return {
        "max_offer": round(offer, 2), "deal_works": works,
        "buy_closing_costs": round(offer * c, 2), "repairs": round(repairs, 2), "holding_costs": round(holding, 2),
        "selling_costs": round(selling, 2), "target_profit": round(profit, 2),
        "total_cash_in": round(offer * (1 + c) + repairs + holding, 2),
        "rule_of_70": round(max(0.70 * value - repairs, 0.0), 2),  # common flipper rule of thumb, for reference
    }


def compare_neighborhoods(a: str, b: str, metrics: list[str] | None = None) -> dict:
    return {"found": False, "reason": "Neighborhood-level data source not decided yet (plan v2 §14)."}


def _fn(name: str, description: str, props: dict, required: list[str]) -> dict:
    return {"type": "function", "function": {"name": name, "description": description,
                                             "parameters": {"type": "object", "properties": props, "required": required}}}


NUM, STR = {"type": "number"}, {"type": "string"}
TOOLS = [
    _fn("search_knowledge", "Search the audited sources (laws, rules, official guides, news).", {"query": STR, "intent": STR}, ["query"]),
    _fn("get_market_stats", "Official market statistic with its source and as-of date.",
        {"metric": {"type": "string", "enum": METRICS}, "geo": {"type": "string", "enum": ["miami_dade", "us"]},
         "property_type": {"type": "string", "enum": ["condo", "single_family", "all"]},
         "period": {"type": "string", "description": "'latest', 'YYYY-MM' or 'YYYY-MM-DD'"}}, ["metric"]),
    _fn("mortgage_payment", "Monthly payment. rate in percent; taxes and insurance annual; hoa monthly.",
        {"price": NUM, "down_pct": NUM, "rate": NUM, "term_yrs": NUM, "taxes": NUM, "insurance": NUM, "hoa": NUM},
        ["price", "down_pct", "rate"]),
    _fn("affordability", "Maximum price. income annual gross, debts monthly, down in dollars, rate in percent.",
        {"income": NUM, "debts": NUM, "down": NUM, "rate": NUM, "dti_max": NUM}, ["income", "debts", "down", "rate"]),
    _fn("compare_neighborhoods", "Compare two neighborhoods on objective metrics.",
        {"a": STR, "b": STR, "metrics": {"type": "array", "items": STR}}, ["a", "b"]),
    _fn("pct_change", "Percent change from old to new.", {"old": NUM, "new": NUM}, ["old", "new"]),
    _fn("get_market_speed", "How fast homes sell in a South Florida ZIP code: the latest Redfin days on market "
        "and MIA's machine-learning forecast of whether the median will be 75 days or less next quarter.",
        {"zip": {"type": "string", "description": "5-digit ZIP code, e.g. 33127"}}, ["zip"]),
    _fn("max_offer", "Maximum purchase offer for a fix-and-resell: resale value after repairs, repair estimate, "
        "buyer closing %, selling costs %, months held, monthly holding cost, target profit % of resale.",
        {"value": NUM, "repairs": NUM, "buy_closing_pct": NUM, "sell_cost_pct": NUM, "holding_months": NUM,
         "monthly_holding": NUM, "profit_pct": NUM}, ["value", "repairs"]),
    _fn("update_profile", "Save buyer details the user shared.", {f: STR for f in PROFILE_FIELDS}, []),
]
FUNCTIONS = {"search_knowledge": search_knowledge, "get_market_stats": get_market_stats, "pct_change": pct_change,
             "mortgage_payment": mortgage_payment, "affordability": affordability,
             "compare_neighborhoods": compare_neighborhoods, "get_market_speed": get_market_speed, "max_offer": max_offer}


def call_tool(name: str, args: dict, profile: dict):
    if name == "update_profile":
        profile.update({k: v for k, v in args.items() if k in PROFILE_FIELDS and v not in ("", None)})
        return {"saved": sorted(profile)}
    if name not in FUNCTIONS:
        return {"error": f"unknown tool {name}"}
    try:
        return FUNCTIONS[name](**args)
    except (TypeError, ValueError, ZeroDivisionError) as exc:
        return {"error": str(exc)}
