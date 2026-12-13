"""Deterministic fact checks for N17 / N18 re-evaluation.

N17 is the same model family grading its own copy, so these validators give an
independent, reproducible signal. Each finding becomes a ``DraftIssue`` (stable
``fact_*`` code, severity, suggested fix) and the whole report is persisted as
``fact_checks`` in the N17 / N18 evaluation payload.

Checks (rule -> severity):

1. URL / domain   every host in the localized texts must be on record.
   - exact host in the product record: ok;
   - same registrable domain as a product-record host but another host (e.g.
     ``beach-please.ro`` while the record sells on ``tickets.beach-please.ro``):
     warning ``fact_url_host_mismatch`` - the organization record outranks the
     source copy, the parent domain most likely redirects but the CTA should use
     the exact ticket host;
   - host found only in the source copy (no record host on that domain): ok;
   - unrelated domain: critical ``fact_url_unknown_domain``.
   Registrable domain = last two labels (``.co.uk``-style suffixes: known gap).
2. Numbers        every number must appear in product facts, source copy or N10
   research text (URLs / UUIDs / hex ids stripped first). Date ranges ``a-b``
   also support their day counts. A number next to a currency must match a
   price in the facts with the same currency: otherwise critical
   ``fact_unsupported_price``; other numbers: warning ``fact_unsupported_number``.
   Number words ("five", "cinci") are not parsed.
3. Language       segments of 4+ words that read as another language (stopword
   score) or are in the wrong script: critical ``fact_wrong_language``.
4. Mixed script   a word mixing Latin/Cyrillic/Hebrew/... letters: critical
   ``fact_mixed_script_word``; a word in a script that is neither the target's
   nor Latin: critical ``fact_foreign_script_word``.
5. Line-up        when the strategy/product record says the line-up is not
   announced, a proper-name sequence (2+ capitalized tokens or an all-caps word)
   in NEW text that is not in the product record/source copy/strategy:
   critical ``fact_unannounced_lineup_name``. Names that stay visible in the
   SOURCE footage (N03 OCR): warning ``fact_source_artist_visible``.
6. Minimal change the video should only change country-specific text in place.
   Trim/reorder/end card/mask/crop/caption/overlay scenes or mute/voiceover
   audio without a recorded reason (scene evidence ids or an N15 strategy
   conflict over that range): warning ``fact_unjustified_edit``. Cutting,
   reordering or replacing audio over music/singing: critical
   ``fact_music_edit``. A text replacement whose source text is a brand/logo
   or artist-like name: warning ``fact_replaced_brand_text``.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any, Literal

from app.infrastructure.workflows.campaign_generation.nodes.evaluate_draft import (
    DraftIssue,
)

Severity = Literal["critical", "warning", "info"]
FACT_CHECKS_VERSION = "fact-checks-v1"
_MAX_ISSUES = 60
# Findings for the human reviewer only: not revisable by N18, not sent to the model.
REVIEWER_ONLY_CODES = frozenset({"fact_source_artist_visible"})


@dataclass
class FactCheckInputs:
    """Everything the validators need; built from copy/strategy/state."""

    target_language_code: str
    fields: list[tuple[str, str]] = field(default_factory=list)
    product_facts: list[str] = field(default_factory=list)
    source_texts: list[str] = field(default_factory=list)
    research_texts: list[str] = field(default_factory=list)
    strategy_texts: list[str] = field(default_factory=list)
    target_country: str = ""
    lineup_unannounced: bool = False
    # Video (from the EDL / N02 / N03); empty when unavailable.
    scenes: list[dict[str, Any]] = field(default_factory=list)
    strategy_conflicts: list[dict[str, Any]] = field(default_factory=list)
    source_duration_ms: int | None = None
    music_ranges: list[tuple[int, int]] = field(default_factory=list)
    source_ocr: list[str] = field(default_factory=list)
    media_available: bool = False  # N03 present (music / OCR known)


@dataclass
class FactCheckReport:
    issues: list[DraftIssue]
    checks: dict[str, dict[str, Any]]
    inputs_summary: dict[str, Any]

    def payload(self) -> dict[str, Any]:
        return {
            "version": FACT_CHECKS_VERSION,
            "status": (
                "blocked"
                if any(i.severity == "critical" for i in self.issues)
                else "warnings"
                if self.issues
                else "passed"
            ),
            "checks": self.checks,
            "issues": [i.model_dump(mode="json") for i in self.issues],
            "inputs": self.inputs_summary,
        }


# --------------------------------------------------------------------- helpers
_HOST_RE = re.compile(
    r"(?<![\w@.-])(?:https?://)?((?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,24})"
    r"(?![\w-])(?:/[^\s,;)]*)?",
    re.IGNORECASE,
)
_UUID_RE = re.compile(
    r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.I
)
_HEX_RE = re.compile(r"\b[0-9a-f]*\d[0-9a-f]*[a-f][0-9a-f]*\b|\b[0-9a-f]{16,}\b", re.I)
_NUM_RE = re.compile(r"(?<![\w.,])\d+(?:[.,]\d+)*")
_RANGE_RE = re.compile(r"(\d{1,2})\s*(?:[-–—]|și|si|and|und|bis|до|и|to)\s*(\d{1,2})\b")
_CURRENCY_RE = (
    r"(?:eur(?:o|os)?|€|lei|ron|leu|лв\.?|лева|bgn|usd|\$|£|gbp|chf|huf|ft|pln|zł)"
)
_PRICE_RE = re.compile(
    rf"(?:{_CURRENCY_RE})\s*(\d+(?:[.,]\d+)?)|(\d+(?:[.,]\d+)?)\s*(?:{_CURRENCY_RE})(?![a-zа-я])",
    re.IGNORECASE,
)
_CURRENCY_NORM = {
    "€": "eur",
    "euro": "eur",
    "euros": "eur",
    "eur": "eur",
    "lei": "ron",
    "leu": "ron",
    "ron": "ron",
    "лв": "bgn",
    "лв.": "bgn",
    "лева": "bgn",
    "bgn": "bgn",
    "$": "usd",
    "usd": "usd",
    "£": "gbp",
    "gbp": "gbp",
}
_TICKET_WORDS = re.compile(
    r"ticket|bilet|билет|karten|abonament|pass|entry|intrare", re.IGNORECASE
)
_LINEUP_WORDS = re.compile(
    r"line[\s-]?up|artist|артист|изпълнител|künstler|headliner", re.IGNORECASE
)
_NOT_ANNOUNCED = re.compile(
    r"not\s+(?:yet\s+)?announced|to be announced|\btba\b|announced soon|soon|"
    r"neanun[țţt]|nu\s+(?:este|e)\s+(?:înc[ăa]\s+)?anun[țţt]|urmeaz[ăa]|în\s+cur[âa]nd|"
    r"se\s+anun[țţ][ăa]\s+în\s+cur[âa]nd|не\s+е\s+обявен|предстои|скоро|"
    r"noch\s+nicht|bald|wird\s+bekannt",
    re.IGNORECASE,
)

_STOPWORDS: dict[str, frozenset[str]] = {
    "en": frozenset(
        "the and is are of to for with your you this that from will be get now our we "
        "they have has was were there what just all more it's don't here only".split()
    ),
    "ro": frozenset(
        "și si să sa de la pe cu din este sunt care pentru mai nu un una ale ai ce cel "
        "cea își iar dar către între după până acum te îți vă ne noi tu".split()
    ),
    "de": frozenset(
        "und der die das ist mit für nicht ein eine auf den dem zu von im sich auch "
        "sind bei jetzt dein deine wir ihr dich dir".split()
    ),
    "bg": frozenset(
        "и на за от с в е са се да не по до със това като ще вече или но тук".split()
    ),
}
_DIACRITICS = {"ro": "ăâîșțşţ", "de": "äöüß"}
_CYRILLIC_LANGS = {"bg", "ru", "uk", "sr", "mk"}
_MONTHS = frozenset(
    "january february march april may june july august september october november "
    "december ianuarie februarie martie aprilie mai iunie iulie august septembrie "
    "octombrie noiembrie decembrie januar februar märz juni juli oktober dezember "
    "януари февруари март април май юни юли август септември октомври ноември декември "
    "monday tuesday wednesday thursday friday saturday sunday".split()
)
_OCR_GENERIC = frozenset(
    "official announcement announcing get your ticket tickets now new live stage "
    "festival pov coming soon buy join out".split()
)
_GENERIC_CAPS = frozenset(
    "eur ron bgn usd pov cta vip dj mc tba faq ok tv hip hop".split()
    # Geographic generics ("Marea Neagră", "Black Sea", "Черно море") are
    # places, not performers.
    + "marea marii mare neagra negre black sea coast shore beach litoral "
    "litoralul plaja черно черното море морето черноморие schwarzes meer "
    "schwarzmeer kuste".split()
)


def _fold(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.casefold())
    return "".join(c for c in text if not unicodedata.combining(c))


def _script(ch: str) -> str | None:
    if not ch.isalpha():
        return None
    try:
        return unicodedata.name(ch).split()[0]
    except ValueError:
        return None


def _words(text: str) -> list[str]:
    return re.findall(r"[^\W\d_]+(?:['’-][^\W\d_]+)*", text)


def registrable(host: str) -> str:
    labels = host.lower().removeprefix("www.").split(".")
    return ".".join(labels[-2:])


def hosts_in(text: str) -> list[str]:
    found = []
    for m in _HOST_RE.finditer(text):
        host = m.group(1).lower().removeprefix("www.")
        tld = host.rsplit(".", 1)[-1]
        if tld.isalpha() and not re.fullmatch(r"(?:[a-z]\.)+[a-z]", host):
            found.append(host)
    return found


def _strip_ids(text: str) -> str:
    text = _HOST_RE.sub(" ", text)
    text = _UUID_RE.sub(" ", text)
    return _HEX_RE.sub(" ", text)


def _norm_num(raw: str) -> str:
    value = raw.replace(",", ".")
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", value):  # 1.500 / 1,500 thousands
        value = value.replace(".", "")
    if "." in value:
        value = value.rstrip("0").rstrip(".")
    return value.lstrip("0") or "0"


def _numbers(text: str) -> list[str]:
    return [_norm_num(m.group(0)) for m in _NUM_RE.finditer(_strip_ids(text))]


def _prices(text: str) -> list[tuple[str, str]]:
    out = []
    for m in _PRICE_RE.finditer(_strip_ids(text)):
        amount = m.group(1) or m.group(2)
        token = m.group(0).replace(amount, "").strip().casefold()
        out.append((_norm_num(amount), _CURRENCY_NORM.get(token, token)))
    return out


def _segments(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"[.!?\n:;•|]+", text) if s.strip()]


def _flatten_strings(value: Any, limit: int = 2000) -> list[str]:
    out: list[str] = []

    def walk(v: Any) -> None:
        if len(out) >= limit:
            return
        if isinstance(v, str):
            out.append(v)
        elif isinstance(v, dict):
            for item in v.values():
                walk(item)
        elif isinstance(v, list | tuple):
            for item in v:
                walk(item)

    walk(value)
    return out


def lineup_unannounced(texts: list[str]) -> bool:
    for text in texts:
        for seg in _segments(text) or [text]:
            if _LINEUP_WORDS.search(seg) and _NOT_ANNOUNCED.search(seg):
                return True
    return False


def _issue(code: str, severity: Severity, message: str, fix: str) -> DraftIssue:
    return DraftIssue(
        code=code, severity=severity, message=message[:2000], suggested_fix=fix[:2000]
    )


# ---------------------------------------------------------------- 1. URL check
def _ticket_hosts(facts: list[str]) -> set[str]:
    hosts: set[str] = set()
    for fact in facts:
        for seg in re.split(r"[.;\n]\s", fact):
            kws = [m.start() for m in _TICKET_WORDS.finditer(seg)]
            found = [
                (m.start(), m.group(1).lower().removeprefix("www."))
                for m in _HOST_RE.finditer(seg)
            ]
            if not kws or not found:
                continue
            for k in kws:
                hosts.add(min(found, key=lambda f: abs(f[0] - k))[1])
    return hosts


def check_urls(inp: FactCheckInputs) -> tuple[list[DraftIssue], dict[str, Any]]:
    record = {h for f in inp.product_facts for h in hosts_in(f)}
    source = {h for f in inp.source_texts for h in hosts_in(f)}
    tickets = _ticket_hosts(inp.product_facts)
    record_domains = {registrable(h) for h in record}
    issues: list[DraftIssue] = []
    seen: dict[str, list[str]] = {}
    for name, text in inp.fields:
        for host in hosts_in(text):
            seen.setdefault(host, []).append(name)
    for host, where in seen.items():
        fields = ", ".join(sorted(set(where)))
        domain = registrable(host)
        if domain in record_domains:
            expected = sorted(
                h for h in (tickets or record) if registrable(h) == domain
            ) or sorted(h for h in record if registrable(h) == domain)
            if host in expected:
                continue
            if host in record and not tickets:
                continue
            issues.append(
                _issue(
                    "fact_url_host_mismatch",
                    "warning",
                    f"'{host}' ({fields}) is on the organization's domain but the "
                    f"product record sends buyers to {', '.join(expected)}.",
                    f"Use the exact on-record host {expected[0]} in the CTA, captions "
                    "and end card.",
                )
            )
        elif host in source:
            continue
        else:
            known = sorted(record | source)
            issues.append(
                _issue(
                    "fact_url_unknown_domain",
                    "critical",
                    f"'{host}' ({fields}) does not match any URL in the product record "
                    f"or source copy (known: {', '.join(known) or 'none'}).",
                    f"Replace it with an on-record URL ({known[0]})"
                    if known
                    else "Remove the URL; no URL is on record.",
                )
            )
    return issues, {
        "found_hosts": sorted(seen),
        "record_hosts": sorted(record),
        "record_ticket_hosts": sorted(tickets),
        "source_hosts": sorted(source),
    }


# ------------------------------------------------------------ 2. numbers check
def _support_numbers(texts: list[str]) -> set[str]:
    support: set[str] = set()
    for text in texts:
        support.update(_numbers(text))
        for m in _RANGE_RE.finditer(_strip_ids(text)):
            a, b = int(m.group(1)), int(m.group(2))
            if 1 <= a < b <= 31:
                support.update({str(b - a + 1), str(b - a)})
    return support


def check_numbers(inp: FactCheckInputs) -> tuple[list[DraftIssue], dict[str, Any]]:
    support_texts = [*inp.product_facts, *inp.source_texts, *inp.research_texts]
    supported = _support_numbers(support_texts)
    prices = {p for t in support_texts for p in _prices(t)}
    issues: list[DraftIssue] = []
    unsupported: list[str] = []
    for name, text in inp.fields:
        price_amounts = set()
        for amount, currency in _prices(text):
            price_amounts.add(amount)
            if (amount, currency) in prices:
                continue
            on_record = sorted(f"{a} {c.upper()}" for a, c in prices) or ["none"]
            issues.append(
                _issue(
                    "fact_unsupported_price",
                    "critical",
                    f"{name}: price '{amount} {currency.upper()}' is not in the product "
                    f"record or source copy (on record: {', '.join(on_record)}).",
                    "Use only the on-record price and currency, or remove the price.",
                )
            )
            unsupported.append(f"{name}:{amount} {currency}")
        for num in _numbers(text):
            if num in price_amounts or num in supported:
                continue
            unsupported.append(f"{name}:{num}")
            issues.append(
                _issue(
                    "fact_unsupported_number",
                    "warning",
                    f"{name}: the number '{num}' is not supported by the product "
                    "record, the source copy or cited research.",
                    f"Remove '{num}' or replace it with an on-record value.",
                )
            )
    return issues, {
        "supported_numbers": sorted(supported, key=lambda s: (len(s), s))[:80],
        "supported_prices": sorted(f"{a} {c}" for a, c in prices),
        "unsupported": unsupported,
    }


# ----------------------------------------------------------- 3. language check
def _protected_vocab(inp: FactCheckInputs) -> set[str]:
    vocab: set[str] = set()
    for text in [*inp.product_facts, *inp.source_texts, inp.target_country]:
        vocab.update(_fold(w) for w in _words(_HOST_RE.sub(" ", text)))
    return vocab


def _language_scores(words: list[str]) -> dict[str, int]:
    folded = [w.casefold() for w in words]
    return {lang: sum(w in sw for w in folded) for lang, sw in _STOPWORDS.items()}


def check_language(inp: FactCheckInputs) -> tuple[list[DraftIssue], dict[str, Any]]:
    target = inp.target_language_code.lower()[:2]
    protected = _protected_vocab(inp)
    cyrillic_target = target in _CYRILLIC_LANGS
    issues: list[DraftIssue] = []
    flagged: list[str] = []
    for name, text in inp.fields:
        for seg in _segments(_HOST_RE.sub(" ", text)):
            words = [w for w in _words(seg) if _fold(w) not in protected]
            if len(words) < 3:
                continue
            letters = [s for w in words for c in w if (s := _script(c))]
            cyr = sum(s == "CYRILLIC" for s in letters) / max(len(letters), 1)
            wrong_script = (cyrillic_target and cyr < 0.5) or (
                not cyrillic_target and cyr > 0.5
            )
            reason = ""
            if wrong_script:
                reason = "wrong script"
            elif target in _STOPWORDS and len(words) >= 4:
                scores = _language_scores(words)
                own = scores[target] + sum(
                    c in _DIACRITICS.get(target, "") for w in words for c in w.lower()
                )
                other, count = max(
                    ((lang, n) for lang, n in scores.items() if lang != target),
                    key=lambda item: item[1],
                )
                if count >= 2 and own == 0:
                    reason = f"reads as '{other}'"
            if reason:
                flagged.append(f"{name}: {seg[:80]}")
                issues.append(
                    _issue(
                        "fact_wrong_language",
                        "critical",
                        f"{name}: '{seg[:200]}' is not in the target language "
                        f"'{target}' ({reason}).",
                        f"Rewrite this text in the target language ({target}).",
                    )
                )
    return issues, {"target_language": target, "flagged_segments": flagged}


# ------------------------------------------------------- 4. mixed-script words
def check_scripts(inp: FactCheckInputs) -> tuple[list[DraftIssue], dict[str, Any]]:
    target = inp.target_language_code.lower()[:2]
    own = "CYRILLIC" if target in _CYRILLIC_LANGS else "LATIN"
    issues: list[DraftIssue] = []
    flagged: list[str] = []
    for name, text in inp.fields:
        for token in re.findall(r"[^\W\d_]+", text):
            scripts = {s for c in token if (s := _script(c))}
            if len(scripts) > 1:
                code, why = (
                    "fact_mixed_script_word",
                    "mixes " + "/".join(sorted(scripts)),
                )
            elif scripts and not scripts <= {own, "LATIN"}:
                code, why = "fact_foreign_script_word", f"is in {next(iter(scripts))}"
            else:
                continue
            flagged.append(f"{name}:{token}")
            issues.append(
                _issue(
                    code,
                    "critical",
                    f"{name}: the word '{token}' {why} script.",
                    f"Retype '{token}' entirely in the target-language script.",
                )
            )
    return issues, {"flagged_tokens": flagged}


# --------------------------------------------------------- 5. line-up names
def _name_candidates(text: str, target: str) -> list[str]:
    candidates: list[str] = []
    clauses = re.split(r"[,()\[\]\"“”„«»]+", _HOST_RE.sub(" ", text))
    for seg in (s for clause in clauses for s in _segments(clause)):
        tokens = re.findall(r"[^\W_]+(?:['’-][^\W_]+)*", seg)
        run: list[str] = []
        for i, tok in enumerate([*tokens, ""]):
            is_cap = bool(tok) and tok[0].isupper() and not tok.isdigit()
            if is_cap and i > 0:
                run.append(tok)
                continue
            if is_cap and i == 0:
                # Sentence-initial word: only part of a name if the next is capitalized.
                nxt = tokens[1] if len(tokens) > 1 else ""
                if nxt and nxt[0].isupper():
                    run.append(tok)
                continue
            while run and any(_fold(run[0]) in sw for sw in _STOPWORDS.values()):
                run = run[1:]  # "Cu Travis Scott" -> "Travis Scott"
            if len(run) >= 2 or (
                len(run) == 1 and run[0].isupper() and len(run[0]) >= 4
            ):
                candidates.append(" ".join(run))
            run = []
    if target == "de":  # German capitalizes nouns: only multi-token names.
        candidates = [c for c in candidates if " " in c]
    return candidates


def _is_known_name(
    candidate: str, vocab: set[str], common: set[str], target: str = ""
) -> bool:
    tokens = [_fold(t) for t in candidate.split()]
    unknown = []
    for tok in tokens:
        if tok in vocab or tok in _MONTHS or tok in _GENERIC_CAPS:
            continue
        stem = tok[:4]
        if len(tok) >= 4 and any(c.startswith(stem) for c in common):
            continue
        unknown.append(tok)
    if target == "de":
        # German capitalizes every noun, so one unknown capitalized word next to
        # a known name ("Ken Carson Frühpreis") is a noun, not a new name.
        return len(unknown) < 2
    return not unknown


def check_lineup(inp: FactCheckInputs) -> tuple[list[DraftIssue], dict[str, Any]]:
    if not inp.lineup_unannounced:
        return [], {"lineup_unannounced": False}
    target = inp.target_language_code.lower()[:2]
    vocab = _protected_vocab(inp)
    for text in inp.strategy_texts:
        vocab.update(_fold(w) for w in _words(text))
    # Lower-case words of all texts: a capitalized common word is not a name.
    common = {_fold(w) for _, text in inp.fields for w in _words(text) if w.islower()}
    issues: list[DraftIssue] = []
    new_names: list[str] = []
    carried_names: list[str] = []
    source_ocr_folded = {_fold(w) for t in inp.source_ocr for w in _words(t)}
    for name, text in inp.fields:
        # In-place replacements mirror the source styling: an ALL-CAPS label
        # ("ANUNȚ OFICIAL ARTIST") gives no capitalization signal, so only
        # names carried over verbatim from the source OCR are reported there.
        caps_replacement = name.startswith("replacement[") and text == text.upper()
        for cand in _name_candidates(text, target):
            if _is_known_name(cand, vocab, common, target):
                continue
            if caps_replacement and not all(
                _fold(tok) in source_ocr_folded for tok in cand.split()
            ):
                continue
            # An in-place replacement faithfully translates source on-screen
            # text: a name carried over from that text is source content
            # (minimal-change rule) -> reviewer warning, not a new claim.
            if name.startswith("replacement[") and all(
                _fold(tok) in source_ocr_folded for tok in cand.split()
            ):
                carried_names.append(cand)
                continue
            new_names.append(f"{name}:{cand}")
            issues.append(
                _issue(
                    "fact_unannounced_lineup_name",
                    "critical",
                    f"{name}: '{cand}' looks like an artist/proper name that is not in "
                    "the product record while the line-up is not announced.",
                    f"Remove '{cand}'; do not name artists before the line-up is "
                    "announced.",
                )
            )
    source_names: list[str] = list(dict.fromkeys(carried_names))
    skipped = None if inp.media_available else "no N03 input: source names not checked"
    for text in inp.source_ocr:
        for cand in _name_candidates(text, target):
            tokens = [_fold(t) for t in cand.split()]
            if (
                _is_known_name(cand, vocab, set())
                or any(_LINEUP_WORDS.search(t) or t in _OCR_GENERIC for t in tokens)
                or any(_fold(n) == _fold(cand) for n in source_names)
            ):
                continue
            source_names.append(cand)
    if source_names:
        issues.append(
            _issue(
                "fact_source_artist_visible",
                "warning",
                "Source footage shows name(s) not in the product record while the "
                f"line-up is unannounced: {', '.join(source_names[:10])}. Source "
                "footage stays unchanged; a reviewer must confirm these are allowed.",
                "Keep the footage; confirm with the organization that showing these "
                "names is acceptable. Do not repeat them in new copy.",
            )
        )
    return issues, {
        "lineup_unannounced": True,
        "new_text_names": new_names,
        "source_footage_names": source_names,
        "source_names_skipped": skipped,
    }


# --------------------------------------------------------- 6. minimal change
def _overlaps(a: tuple[int, int], b: tuple[int, int]) -> bool:
    return a[0] < b[1] and b[0] < a[1]


def _scene_range(scene: dict[str, Any]) -> tuple[int, int] | None:
    try:
        return int(scene["source_in_ms"]), int(scene["source_out_ms"])
    except KeyError, TypeError, ValueError:
        return None


def check_minimal_change(
    inp: FactCheckInputs,
) -> tuple[list[DraftIssue], dict[str, Any]]:
    if not inp.scenes:
        return [], {"available": False, "skipped": "no EDL scenes"}
    issues: list[DraftIssue] = []
    music = inp.music_ranges
    conflicts = [
        (int(c["start_ms"]), int(c["end_ms"]))
        for c in inp.strategy_conflicts
        if isinstance(c.get("start_ms"), int) and isinstance(c.get("end_ms"), int)
    ]
    changes: list[str] = []

    def justified(rng: tuple[int, int] | None, scene: dict[str, Any] | None) -> bool:
        if scene and scene.get("evidence_ids"):
            return True
        return rng is not None and any(_overlaps(rng, c) for c in conflicts)

    def on_music(rng: tuple[int, int] | None) -> bool:
        return rng is not None and any(_overlaps(rng, m) for m in music)

    # Footage cut: gaps in source coverage.
    ranges = [r for s in inp.scenes if (r := _scene_range(s))]
    if inp.source_duration_ms and ranges:
        covered = sorted(ranges)
        gaps, cursor = [], 0
        for start, end in covered:
            if start - cursor > 500:
                gaps.append((cursor, start))
            cursor = max(cursor, end)
        if inp.source_duration_ms - cursor > 500:
            gaps.append((cursor, inp.source_duration_ms))
        for gap in gaps:
            changes.append(f"cut {gap[0]}-{gap[1]}ms")
            if on_music(gap):
                issues.append(
                    _issue(
                        "fact_music_edit",
                        "critical",
                        f"Source {gap[0]}-{gap[1]} ms is cut although it carries "
                        "music/singing; music must stay untouched.",
                        "Keep the full source footage and audio; localize text in place "
                        "with text_replacements instead of cutting.",
                    )
                )
            elif not justified(gap, None):
                issues.append(
                    _issue(
                        "fact_unjustified_edit",
                        "warning",
                        f"Source {gap[0]}-{gap[1]} ms is cut without a recorded "
                        "country-specific reason.",
                        "Keep the footage unless a country-specific reason is recorded.",
                    )
                )
    # Reorder.
    starts = [
        r[0]
        for s in inp.scenes
        if s.get("operation") != "end_card" and (r := _scene_range(s))
    ]
    if starts != sorted(starts):
        changes.append("reorder")
        reordered_music = any(on_music(r) for r in ranges)
        issues.append(
            _issue(
                "fact_music_edit" if reordered_music else "fact_unjustified_edit",
                "critical" if reordered_music else "warning",
                "Scenes are not in the original order"
                + (
                    " and the footage carries music/singing."
                    if reordered_music
                    else "."
                ),
                "Keep the original scene order.",
            )
        )
    for idx, scene in enumerate(inp.scenes):
        rng = _scene_range(scene)
        op = str(scene.get("operation") or "")
        audio = str(scene.get("audio_action") or "")
        if audio in {"mute", "replace_voiceover"}:
            changes.append(f"scene {idx} audio {audio}")
            if on_music(rng):
                issues.append(
                    _issue(
                        "fact_music_edit",
                        "critical",
                        f"Scene {idx} sets audio to '{audio}' over music/singing.",
                        "Keep the original audio on this scene.",
                    )
                )
            elif not justified(rng, scene):
                issues.append(
                    _issue(
                        "fact_unjustified_edit",
                        "warning",
                        f"Scene {idx} sets audio to '{audio}' without a recorded "
                        "country-specific reason.",
                        "Keep the original audio unless a reason is recorded.",
                    )
                )
        if op not in {"keep", ""}:
            changes.append(f"scene {idx} {op}")
            if not justified(rng, scene):
                issues.append(
                    _issue(
                        "fact_unjustified_edit",
                        "warning",
                        f"Scene {idx} uses operation '{op}' beyond in-place text "
                        "replacement without a recorded country-specific reason.",
                        "Use a 'keep' scene with text_replacements for country-specific "
                        "text only.",
                    )
                )
        for rep in scene.get("text_replacements") or []:
            if not isinstance(rep, dict):
                continue
            src = str(rep.get("source_text") or "").strip()
            if not src:
                continue
            brand = _is_brand_text(src, inp)
            if brand:
                issues.append(
                    _issue(
                        "fact_replaced_brand_text",
                        "warning",
                        f"Scene {idx} replaces '{src[:120]}', which looks like a "
                        f"{brand}; logos, brand and artist names stay as in the source.",
                        "Drop this text replacement and leave the original text visible.",
                    )
                )
    skipped = [
        reason
        for reason, missing in (
            ("no N02 duration: footage cuts not checked", not inp.source_duration_ms),
            ("no N03 input: music edits not checked", not inp.media_available),
        )
        if missing
    ]
    return issues, {"available": True, "changes": changes[:40], "skipped": skipped}


def _is_brand_text(src: str, inp: FactCheckInputs) -> str:
    folded = re.sub(r"[^\w]+", " ", _fold(src)).strip()
    if not folded or any(ch.isdigit() for ch in folded) or hosts_in(src):
        return ""
    fact_text = " ".join(re.sub(r"[^\w]+", " ", _fold(f)) for f in inp.product_facts)
    product_names = [
        re.sub(r"[^\w]+", " ", _fold(f.split(":")[0])).strip()
        for f in inp.product_facts
        if ":" in f
    ]
    if any(folded and folded in n for n in product_names) or (
        len(folded.split()) <= 3
        and f" {folded} " in f" {fact_text} "
        and src[:1].isupper()
    ):
        return "brand/logo name"
    words = src.split()
    if 1 <= len(words) <= 3 and all(w[:1].isupper() for w in words):
        if not any(_fold(w) in sw for w in words for sw in _STOPWORDS.values()):
            return "proper (artist/brand) name"
    return ""


# ---------------------------------------------------------------------- runner
def run_fact_checks(inp: FactCheckInputs) -> FactCheckReport:
    checks: dict[str, dict[str, Any]] = {}
    issues: list[DraftIssue] = []
    for name, fn in (
        ("urls", check_urls),
        ("numbers", check_numbers),
        ("language", check_language),
        ("scripts", check_scripts),
        ("lineup", check_lineup),
        ("minimal_change", check_minimal_change),
    ):
        found, details = fn(inp)
        issues.extend(found)
        checks[name] = {
            **details,
            "critical": sum(i.severity == "critical" for i in found),
            "warning": sum(i.severity == "warning" for i in found),
        }
    # Critical first so caps never drop them; dedupe identical messages.
    unique: dict[tuple[str, str], DraftIssue] = {}
    for issue in sorted(issues, key=lambda i: i.severity != "critical"):
        unique.setdefault((issue.code, issue.message), issue)
    return FactCheckReport(
        issues=list(unique.values())[:_MAX_ISSUES],
        checks=checks,
        inputs_summary={
            "fields": [name for name, _ in inp.fields],
            "product_facts": len(inp.product_facts),
            "source_texts": len(inp.source_texts),
            "research_texts": len(inp.research_texts),
            "target_language": inp.target_language_code,
            "lineup_unannounced": inp.lineup_unannounced,
            "scenes": len(inp.scenes),
            "music_ranges": inp.music_ranges[:20],
        },
    )


# ------------------------------------------------------------- input builders
def copy_fields(copy: dict[str, Any]) -> list[tuple[str, str]]:
    fields: list[tuple[str, str]] = []
    for key, label in (
        ("headline", "headline"),
        ("primary_text", "body"),
        ("call_to_action", "cta"),
        ("on_screen_hook", "hook"),
        ("voiceover_text", "voiceover"),
    ):
        value = copy.get(key)
        if isinstance(value, str) and value.strip():
            fields.append((label, value))
    for i, line in enumerate(copy.get("caption_lines") or []):
        if isinstance(line, str) and line.strip():
            fields.append((f"caption_line[{i}]", line))
    return fields


def video_fields(video: dict[str, Any]) -> list[tuple[str, str]]:
    fields: list[tuple[str, str]] = []
    for i, scene in enumerate(video.get("scenes") or []):
        if not isinstance(scene, dict):
            continue
        text = scene.get("overlay_text")
        if isinstance(text, str) and text.strip():
            label = "end_card" if scene.get("operation") == "end_card" else "overlay"
            fields.append((f"{label}[{i}]", text))
        for j, rep in enumerate(scene.get("text_replacements") or []):
            if isinstance(rep, dict) and str(rep.get("text") or "").strip():
                fields.append((f"replacement[{i}.{j}]", str(rep["text"])))
    handling = video.get("source_text_handling") or {}
    for i, cap in enumerate(handling.get("captions") or []):
        if isinstance(cap, dict) and str(cap.get("text") or "").strip():
            fields.append((f"edit_caption[{i}]", str(cap["text"])))
    return fields


def media_inputs(
    n02: dict[str, Any] | None, n03: dict[str, Any] | None
) -> dict[str, Any]:
    """Source duration, music/singing ranges and OCR text from N02/N03."""
    n02, n03 = n02 or {}, n03 or {}
    duration = n02.get("duration_ms")
    music: list[tuple[int, int]] = []
    music_present = bool(n03.get("music_present"))
    # N03 v1.1 marks each segment with speech_kind; a missing/unknown kind counts
    # as singing only when N03 reports music (same rule as creative.minimal_edit).
    for s in n03.get("speech_segments") or []:
        if not (
            isinstance(s, dict)
            and isinstance(s.get("start_ms"), int)
            and isinstance(s.get("end_ms"), int)
        ):
            continue
        kind = s.get("speech_kind")
        known = kind in ("singing", "dialogue", "direct_address")
        if kind == "singing" or (not known and music_present):
            music.append((int(s["start_ms"]), int(s["end_ms"])))
    return {
        "source_duration_ms": duration if isinstance(duration, int) else None,
        "music_ranges": music,
        "media_available": bool(n03),
        "source_ocr": [
            str(t.get("text"))
            for t in n03.get("on_screen_text") or []
            if isinstance(t, dict) and t.get("text")
        ],
    }


def research_texts(n10: dict[str, Any] | None) -> list[str]:
    return _flatten_strings(n10 or {})
