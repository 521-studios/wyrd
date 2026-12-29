"""LLM IPA mining for the no-G2P-table generation languages (wyrd-vm8t Loop 3).

Goidelic (irish/gaelic), Romance (old/norman French, latin), and Middle English
have no clean grapheme→phoneme table, so a fast local LLM provides a broad IPA
transcription for the generation-reachable etymons that still lack one. Output
is the LOWER-CONFIDENCE ``data/mining/_pronunciation.jsonl`` — replayed
deterministically at enrichment (see
:func:`pronunciation_backfill.collect_pronunciation`) and operator-reviewable.

This module holds the pure, network-free pieces (target selection, prompt
construction, response parsing) so they are unit-testable; the Ollama loop lives
in the ``mine-pronunciation-llm`` CLI.
"""

from __future__ import annotations

import json
import re
import sqlite3
import unicodedata

# Etymon language → the human label the LLM is primed with. These are exactly
# the generation-reachable languages with no entry in phonology.PHONOLOGY and no
# Brittonic-via-Welsh fallback (those go through the deterministic G2P).
LLM_LANGUAGES: dict[str, str] = {
    "irish": "Irish (Gaeilge)",
    "old-irish": "Old Irish",
    "middle-irish": "Middle Irish",
    "scottish-gaelic": "Scottish Gaelic",
    "old-french": "Old French",
    "norman-french": "Norman French",
    "middle-english": "Middle English",
    "latin": "Latin",
    "breton": "Breton",
}

# v2 (wyrd-hgqf): v1 never named a period, so models gave modern pronunciations
# (old-french "chef" as /ʃɛf/).
METHOD = "llm-ipa-v2"

# Labels for languages that are mined only when re-doing existing ledger rows:
# branch tags covering several languages, and G2P languages whose table passes
# the form through unchanged.
_EXTRA_LABELS: dict[str, str] = {
    "celtic": "Celtic (Irish, Scottish Gaelic or Welsh; judge which by the spelling)",
    "goidelic": "Goidelic (Irish or Scottish Gaelic; judge which by the spelling)",
    "brittonic": "Brittonic (Welsh, Cornish or Breton; judge which by the spelling)",
    "old-english": "Old English",
    "old-norse": "Old Norse",
}

_GAELIC_GUIDE = (
    "traditional native pronunciation, with broad and slender consonants "
    "distinguished and lenited bh/mh as /v/ or /w/, dh/gh as /ɣ/ or /j/, th as /h/. "
    "Examples: baile /ˈbˠalʲə/, mór /mˠoːɾˠ/, sliabh /ʃlʲiəvˠ/"
)
_FRENCH_GUIDE = (
    "affricates /ts tʃ dʒ/ are kept, r is trilled /r/, written consonants are "
    "pronounced, diphthongs are kept, final -e is /ə/, and a vowel before n or m "
    "keeps the consonant. Examples: chastel /tʃasˈtɛl/, mont /mɔnt/, grange "
    "/ˈɡrandʒə/, bois /bois/"
)
_OLD_GAELIC_GUIDE = (
    "stress on the first syllable, th is /θ/, ch is /x/, and p t c after a vowel "
    "are /b d ɡ/. Examples: cath /kaθ/, dub /duv/, macc /mak/"
)
_PERIOD_GUIDE: dict[str, str] = {
    "irish": _GAELIC_GUIDE,
    "scottish-gaelic": _GAELIC_GUIDE,
    "goidelic": _GAELIC_GUIDE,
    "celtic": _GAELIC_GUIDE + "; Welsh: bedd /beːð/, llan /ɬan/",
    "brittonic": "Welsh values unless clearly Cornish or Breton. Examples: bedd /beːð/, llan /ɬan/",
    "old-irish": "c. 800: " + _OLD_GAELIC_GUIDE,
    "middle-irish": "c. 1100: " + _OLD_GAELIC_GUIDE,
    "old-french": "c. 1150: " + _FRENCH_GUIDE,
    "norman-french": "Anglo-Norman c. 1150: " + _FRENCH_GUIDE,
    "middle-english": (
        "c. 1350, before the Great Vowel Shift: long vowels are /aː ɛː eː iː ɔː oː uː/, "
        "short u is /u/, gh is /x/, initial k in kn is pronounced, r is trilled /r/, and "
        "final -e is /ə/. Examples: stone /ˈstɔːnə/, knight /knixt/, hous /huːs/"
    ),
    "latin": (
        # Models guess Latin vowel length, and stress depends on it, so
        # parse_response drops both.
        "Classical: c is /k/, g is /ɡ/, v is /w/, ae is /ae̯/, double consonants are "
        "written twice, and final consonants are pronounced. Leave out stress and "
        "length marks. Examples: villa /willa/, castra /kastra/, graciae /ɡrakiae̯/"
    ),
    "breton": "standard Breton, final consonants pronounced. Examples: ker /keːr/, penn /pɛnː/",
    "old-english": "c. 900. Examples: stān /stɑːn/, brycg /brydʒ/, niht /nixt/",
    "old-norse": "c. 1000. Examples: dalr /dalr/, þorp /θorp/, vík /wiːk/",
}

# One word of IPA between slashes: ASCII a-z, the IPA letters outside ASCII,
# stress/length/syllable marks and combining diacritics. No spaces, capitals or
# other scripts: models leak all three.
_IPA_WORD = re.compile("/[a-zæçðøħŋœβθχ\u0250-\u02ff\u0300-\u036f\u1d00-\u1dbf\u207f.()]+/")
# Spelling accents (grave, acute, macron, ogonek) copied into the IPA.
_SPELLING_ACCENT = re.compile("[\u0300\u0301\u0304\u0328]")
# Sounds none of the medieval or ancient languages had. A reply using one is the
# modern reading: uvular r, the STRUT vowel, English glide diphthongs, and a
# French nasal vowel with its consonant lost.
_MODERN = re.compile("[ʁʌ]|[oə]ʊ|eɪ|\u0303(?![nmŋɲ])")
# Old and Norman French had ʃ and ʒ only in the affricates /tʃ dʒ/, and "oi" was
# not yet /wa/.
_MODERN_FRENCH = re.compile("(?<!t)ʃ|(?<!d)ʒ|(?<![kɡ])wa")
_HISTORICAL = frozenset(
    {
        "old-irish",
        "middle-irish",
        "old-french",
        "norman-french",
        "middle-english",
        "latin",
        "old-english",
        "old-norse",
    }
)


def select_targets(db_path: str, languages: tuple[str, ...]) -> list[tuple[str, str]]:
    """Generation-reachable etymons (those with reflex links) in ``languages``
    that still lack ``pronunciation_ipa`` and have a clean single-word form.
    Read-only; returns ``[(language, canonical_form), …]``.

    Merged OCR-loser etymons (``merged_into_id`` set) are excluded: a reflex link
    can still point at a tombstone, but generation reroutes through its merge winner
    (``_family.py``), so mining an IPA onto the tombstone is unreachable (mirrors
    ``tag_mining.select_targets``)."""
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        placeholders = ",".join("?" for _ in languages)
        return conn.execute(
            f"SELECT DISTINCT e.language, e.canonical_form FROM etymon e "
            f"JOIN reflex_etymon re ON re.etymon_id = e.id "
            f"WHERE e.language IN ({placeholders}) "
            f"AND (e.pronunciation_ipa IS NULL OR e.pronunciation_ipa = '') "
            f"AND e.merged_into_id IS NULL "
            f"AND e.canonical_form NOT LIKE '%*%' AND e.canonical_form NOT LIKE '% %' "
            f"ORDER BY e.language, e.canonical_form",
            languages,
        ).fetchall()
    finally:
        conn.close()


def build_messages(language: str, form: str) -> list[dict[str, str]]:
    """The chat messages priming a broad IPA transcription for one element."""
    label = LLM_LANGUAGES.get(language) or _EXTRA_LABELS.get(language, language)
    guide = _PERIOD_GUIDE.get(language)
    system = (
        f"You are an expert in {label} historical phonology. Give a BROAD IPA "
        f"transcription of the place-name element as speakers of {label} said it, "
        f"never the pronunciation in a modern descendant language or in English."
        + (f" Conventions: {guide}." if guide else "")
        + ' Reply strict JSON: {"ipa":"/.../","confidence":"high|medium|low"}. The ipa '
        "value is one word between two slashes, with at most one stress mark, nothing else. Use low confidence if "
        "the form is ambiguous or you are unsure."
    )
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": f"Element: {form!r}"},
    ]


def parse_response(content: str, language: str) -> tuple[str, str] | None:
    """Extract ``(ipa, confidence)`` from a model reply, or None if unusable: not
    a clean slash-delimited IPA word, or a modern sound in a historical language.
    Confidence defaults to ``low``."""
    try:
        data = json.loads(content)
    except (json.JSONDecodeError, TypeError):
        return None
    if not isinstance(data, dict):
        return None
    ipa = unicodedata.normalize("NFD", str(data.get("ipa") or "").strip())
    # Models sometimes forget the slashes. Only a reply with a non-ASCII symbol is
    # safely IPA; a bare "unknown" is not.
    if "/" not in ipa and not ipa.isascii():
        ipa = f"/{ipa}/"
    ipa = ipa.replace("'", "ˈ").replace(":", "ː").replace("g", "ɡ")
    # NFD split ç; put it back, keep nasal tildes combining for _MODERN.
    ipa = ipa.replace("c\u0327", "ç")
    ipa = re.sub("[\u035c\u0361]", "", ipa)  # tie bars: t͡ʃ → tʃ, as the ledger writes it
    if language == "latin":
        ipa = re.sub("[ˈˌː\u0304]", "", ipa)
    if not _IPA_WORD.fullmatch(ipa) or ipa.count("ˈ") > 1 or _SPELLING_ACCENT.search(ipa):
        return None
    if language in _HISTORICAL and _MODERN.search(ipa):
        return None
    if language in ("old-french", "norman-french") and _MODERN_FRENCH.search(ipa):
        return None
    confidence = str(data.get("confidence") or "low").lower()
    if confidence not in ("high", "medium", "low"):
        confidence = "low"
    return ipa, confidence


def record(language: str, form: str, parsed: tuple[str, str] | None, model: str) -> dict:
    """Build the jsonl record for one mined element (with or without IPA)."""
    rec = {
        "_type": "pronunciation",
        "language": language,
        "form": form,
        "ref": f"{language}:{form}",
        "model": model,
        "method": METHOD,
    }
    if parsed is not None:
        rec["ipa"], rec["confidence"] = parsed
    else:
        rec["skipped"] = "no-ipa"
    return rec
