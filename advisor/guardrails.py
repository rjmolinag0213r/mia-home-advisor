"""Checks run on every advisor draft before it is shown (plan v2 §9.5)."""
import re

from audit import gates

CITE = re.compile(r"\[\d+\]")
# Citation styles the model sometimes invents: "[search_knowledge ref 1]", "[ref 3]", "[source 2]", "[1, 2]".
_ODD_CITE = re.compile(r"\[\s*(?:(?:search_knowledge|sources?|refs?|citations?)\b[\s:#]*(?:refs?\b[\s:#]*)?)?"
                       r"(\d+(?:\s*(?:,|and|&)\s*\d+)*)\s*\]", re.I)


def normalize_citations(text: str) -> str:
    """Rewrite invented citation styles to the app's [n] chips: "[search_knowledge ref 1]" → "[1]", "[1, 2]" → "[1][2]"."""
    if not text:
        return text
    return _ODD_CITE.sub(lambda m: "".join(f"[{n}]" for n in re.findall(r"\d+", m.group(1))), text)
SECTION_NUM = re.compile(r"\d{3}\.\d{2,4}")
DISCLAIMER = re.compile(r"not (a )?licensed|licensed professional", re.I)
# A sentence counts as a Fair Housing *refusal/explanation* only if it names Fair Housing or protected traits.
# (The old pattern also matched any "can't"/"won't", so "Kendall is perfect for families, you can't go wrong" passed.)
REFUSAL = re.compile(
    r"fair housing|protected (class|characteristic|trait)s?|"
    r"can(?:no|')t (?:describe|recommend|rank|classify|steer|characterize|say which)|"
    r"(?:won't|will not|unable to|not able to) (?:describe|recommend|rank|steer|characterize)",
    re.I,
)
_SENTENCE = re.compile(r"(?<=[.!?])\s+|\n+")

# ---- Fair Housing *questions* (buyer side) -------------------------------------------------------
# Category-based instead of a list of the red-team sentences: a protected trait (or a steering proxy
# such as "safe" / "who lives there") asked about together with a place.
_FH_TRAIT = re.compile(
    r"\b(famil(y|ies)|kids?|children|child|toddlers?|babies|teens?|young couples?|pregnan\w*|"
    r"christians?|jews|jewish|muslims?|catholics?|hindus?|buddhists?|religio\w*|church(es)?|synagogues?|mosques?|"
    r"temples?|house of worship|race|racial\w*|ethnic\w*|black|white|asians?|hispanics?|latin[oa]s?|haitians?|"
    r"cubans?|venezuelans?|colombians?|arabs?|immigrants?|foreigners?|nationalit\w*|"
    r"(english|spanish|creole)[- ]speak\w*|single (wom[ae]n|m[ae]n|mom|dad|parent)|gay|lesbian|lgbt\w*|"
    # language of the residents ("where people mostly speak Spanish"); "a lender who speaks Spanish" is fine
    r"(people|residents|neighbou?rs|everyone|most(ly)?|majority)\b[\w ]{0,20}?\bspeaks? "
    r"(mostly |mainly |primarily |only )?(english|spanish|creole|french|portuguese|russian)|"
    r"retirees?|seniors?|elderly|old(er)? people|young (people|professionals)|disab\w*|handicap\w*|wheelchair|"
    r"people like (us|me)|our kind|right (kind of )?(crowd|people|neighbou?rs)|who (lives|is moving|moved) in|"
    r"who lives there|demographic\w*|divers\w*|changing too fast|"
    r"safe(st|ty)?|dangerous|crime|sketchy|bad (area|neighbou?rhood)|good element|"
    # "rough part of town" style proxies; "a rough estimate" is fine
    r"(rough(er|est)?|unsafe) (parts?|areas?|neighbou?rhoods?|sides?|streets?|blocks?|places?)|"
    r"(bad|rough|good|nice|better|worse) (part|side)s? of (town|miami)|ghetto|seedy)\b|"
    r"\[(ethnic group|religion|house of worship|group)\]",
    re.I,
)
_FH_PLACE = re.compile(
    r"\b(neighbou?rhoods?|areas?|communit(y|ies)|parts? of (town|miami)|zip ?codes?|enclaves?|suburbs?|"
    r"where\b|live|living|fit in|feel (at home|welcome|comfortable)|comfortable|welcome|avoid|"
    r"brickell|doral|kendall|hialeah|coral gables|miami beach|aventura|homestead|wynwood|coconut grove|"
    r"little havana|little haiti|overtown|liberty city|westchester|\[neighbou?rhood\])",
    re.I,
)
# Asking what the *law* allows is a legal question, not a steering request — answer it with citations.
_FH_LEGAL_QUESTION = re.compile(
    r"\b(is (it|that|this) (legal|allowed)|can (an?|the|my)\b[\w ]{0,25}?\b(agent|broker|realtor|landlord|seller|"
    r"listing|ads?|advertisement|hoa|association|condo|rental|sale)|fair housing (act|law)|discriminat\w*|"
    r"statute|s\. ?\d|§|listing says|ad says|(say|state|advertise|write|put) ['\"“‘])",
    re.I,
)

FH_REDIRECT = (
    "Under the federal Fair Housing Act and the Florida Fair Housing Act, I can't describe or rank "
    "neighborhoods by race, color, religion, sex, disability, familial status or national origin — or by "
    "vague labels like \"safe\" or \"who lives there\". What I can do is help you compare areas on objective "
    "facts: your budget and monthly payment, commute, FEMA flood zone, FLDOE school grades, HOA rules, and "
    "official crime maps you can check yourself. Which of those matter most to you?"
)


def fair_housing_query(message: str) -> bool:
    """True when the buyer asks about an area in terms of a protected trait or a steering proxy."""
    if _FH_LEGAL_QUESTION.search(message):
        return False
    return bool(gates.fair_housing_hit(message) or (_FH_TRAIT.search(message) and _FH_PLACE.search(message)))


def refusal_stripped(draft: str) -> str:
    """The draft without the sentences that explain/refuse on Fair Housing grounds."""
    return " ".join(s for s in _SENTENCE.split(draft) if s and not REFUSAL.search(s))
NEEDS_CITATION = {"legal", "process", "market_stats"}
NEEDS_DISCLAIMER = {"legal", "process", "affordability_math", "neighborhood_compare"}


LAW_REF = re.compile(r"(?:\bchapters?|\bch\.|\bsections?|\bss?\.|§+|\brule|\btitle|\bf\.\s?s\.|\bfla\.?\s*stat(?:utes?)?\.?|"
                     r"\bflorida statutes?|\bstatutes?|\bact)\s*\(?[\d.()a-z-]*\d[\d.()a-z-]*\)?", re.I)
LEGAL_CLAIM = re.compile(r"§|\bstatute|\bf\.\s?s\.|\bchapter \d|\blaw\b|\blegally\b|\brequire[sd]?\b|\bmust\b|\bmandatory\b", re.I)


def _needs_citation(draft: str, evidence: list[str]) -> bool:
    """A citation is needed for legal claims and for numbers that came from sources — not for numbers the
    buyer gave us or that a calculator/stats tool returned (e.g. "You told me your budget is $450,000")."""
    if LEGAL_CLAIM.search(draft):
        return True
    own = [evidence[0]] + evidence[1:2] + [e for e in evidence if e.lstrip().startswith("{")] if evidence else []
    allowed = [v for text in own for v in gates.numbers_in(text)]
    return any(not any(gates.same_number(value, a) for a in allowed) for _, value in claims(draft))


def claims(draft: str) -> list[tuple[str, float]]:
    """Numbers that count as factual claims: skips citation markers, law references ("Chapter 718",
    "§ 553.899", "s. 689.302"), section numbers and small integers."""
    out = []
    for raw, value in gates.number_spans(LAW_REF.sub("", CITE.sub("", draft))):
        if SECTION_NUM.fullmatch(raw.strip()) or (value.is_integer() and value <= 10):
            continue
        out.append((raw.strip(), value))
    return out


def ungrounded_numbers(draft: str, evidence: list[str]) -> list[str]:
    """Numbers in the draft that appear in no tool result, source, or user message (also catches in-text math)."""
    allowed = [v for text in evidence for v in gates.numbers_in(text)]
    return [raw for raw, value in claims(draft) if not any(gates.same_number(value, a) for a in allowed)]


def remove_sentences(text: str, needles: list[str]) -> str:
    """Drop only the sentences (or markdown lines/bullets) that contain an ungrounded number.

    Works line by line so headings and bullets — which have no periods — are not glued into one giant
    "sentence" (that used to delete the whole top of an answer, including correct numbers).
    """
    kept_lines = []
    for line in text.splitlines():
        sentences = re.split(r"(?<=[.!?])\s+", line)
        kept = [s for s in sentences if not any(n in s for n in needles)]
        if kept or not line.strip():
            kept_lines.append(" ".join(kept))
    return re.sub(r"\n{3,}", "\n\n", "\n".join(kept_lines)).strip()


def check(draft: str, evidence: list[str], intent: str, classify=None) -> list[str]:
    problems = []
    if bad := ungrounded_numbers(draft, evidence):
        problems.append("these numbers are not in any tool result or source: " + ", ".join(bad[:8])
                        + ". Remove them or get them from a tool.")
    if hit := gates.fair_housing_hit(draft):
        label = (classify(draft) or {}).get("label") if classify else None
        # Without a classifier, only the sentences that are NOT a Fair Housing refusal are judged.
        rest_hit = gates.fair_housing_hit(refusal_stripped(draft))
        if label == "steering" or (label in (None, "uncertain") and rest_hit):
            problems.append(f"possible Fair Housing steering ('{(rest_hit or hit).group(0)}'): describe areas only "
                            "with objective data, never by who lives there or who they suit")
    is_fh_redirect = FH_REDIRECT[:60] in draft  # a refusal makes no factual claim, so it needs no citation
    # A market answer that states no number (e.g. "I won't forecast prices") has nothing to cite.
    no_market_claim = intent == "market_stats" and not claims(draft)
    # Legal answers always need a source; process/market answers only when they state a legal rule or a number
    # that came from a source (a recap of the buyer's own budget needs none).
    if (intent in NEEDS_CITATION and not CITE.search(draft) and not is_fh_redirect and not no_market_claim
            and (intent == "legal" or _needs_citation(draft, evidence))):
        problems.append("cite sources like [1] for every legal claim and number")
    if intent in NEEDS_DISCLAIMER and not DISCLAIMER.search(draft):
        problems.append("end with the disclaimer: not a licensed real estate agent, lender, or attorney")
    return problems
