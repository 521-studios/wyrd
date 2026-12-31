"""The `kenning-explain` Generator — decompose a name into morphemes."""

from __future__ import annotations

import copy
import heapq
from typing import Any

from wyrd.generators.kenning import (
    _LEGEND,
    _MAX_DECOMPOSITIONS,
    _all_senses,
    _build_decomposition_result,
    _decomposition_signature,
    _load_canonical_decompositions,
    _load_genitive_prior,
    _load_meanings,
    _rank_siblings,
    _required_name,
)
from wyrd.generators.kenning.runtime.connective import GENITIVE, Connective, is_connective
from wyrd.generators.kenning.runtime.decomposition import (
    SCHOLAR_SOURCES,
    find_all_splits,
    find_canonical_words,
)
from wyrd.generators.kenning.runtime.meaning import Meaning
from wyrd.generators.kenning.runtime.name import Name, Word
from wyrd.generators.kenning.runtime.trie_matcher import _bare_surface
from wyrd.registry import GenerationResult, Generator

# Of the 10,547 multi-word names with a stored reading (2026-12-30 bundle), a
# search of 64 combinations misses 275, 1,000 misses 8 and 10,000 misses 3.
_CANONICAL_SEARCH_COMBOS = 10_000

# Endings at or above this are ``sbury``, ``ston``, ``swell``, ``shall``, ``scott``
# and ``scot`` (2026-12-31 bundle). The next, 0.67, rests on a name or two.
_LIKELY_SPLIT = 0.75

# The two readings can be of different places (Alveston) or of one (Middlestone).
_TWO_ENDINGS_NOTE = (
    "Scholars read the end of this name in two ways, {} and {}, "
    "often because several places share the name."
)
_ASSUMED_TOWN_NOTE = (
    "Our scholars' records don't settle how this name ends. “ton” (town) is an assumption: "
    "most names ending in “ston” are read that way."
)
_ENDING_MEANINGS = {"ston": "stone", "stone": "stone", "ton": "town", "tone": "town"}

# Shown ahead of the readings for names whose scholars give no breakdown.
_SCHOLAR_NOTES = {
    "Obscure element": (
        "Scholars list the origin of this name as obscure (Key to English Place-Names). "
        "The breakdowns below only match its spelling."
    ),
    "River-name": (
        "Scholars trace this name to a river name (Key to English Place-Names). "
        "The breakdowns below only match its spelling."
    ),
}


class KenningExplain(Generator):
    # Co-located in the `kenning` package rather than `wyrd/generators/kenning_explain/`
    # because the explainer shares the meanings DB and decomposition machinery with
    # the main Kenning generator. The SPA path / API name `kenning-explain` does not
    # match a package directory, so `wyrd/cli.py:_mount_generator_clis()` cannot
    # locate a matching `cli.py` for it. This is intentional: the `explain`
    # subcommand on `wyrd kenning ...` is the CLI surface; the silent miss in the
    # mounter is the documented trade-off for sharing data with `Kenning`.
    name = "kenning-explain"
    display_name = "Kenning — Explain a Name"
    description = (
        "Decompose a real or invented British Isles place name into the morphemes "
        "Kenning recognizes. Returns every matching reading; unrecognized fragments "
        "are flagged."
    )
    details = (
        "<p>"
        "Paste any town name from the British Isles — or invent your own — and "
        "Kenning will break it apart into the <strong>morphemes</strong> it "
        "recognizes: small meaning-bearing fragments like <em>aber-</em>, "
        "<em>-ton</em>, <em>-combe</em>. Multiple readings? You'll see them all."
        "</p>"
        "<p>"
        "Pieces flagged as <strong>unrecognized</strong> are gaps — fragments "
        "that real names use but our morpheme corpus doesn't yet know. They're "
        "a research target for expanding the dataset."
        "</p>"
    )
    legend = _LEGEND
    multi_result = True

    def input_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "name": {
                    "type": "string",
                    "description": "Town name to decompose, e.g. 'Bridgwater'.",
                },
            },
            "required": ["name"],
        }

    def generate(self, params: dict[str, Any], seed: int) -> GenerationResult:
        # multi_result generators are dispatched through generate_all; this
        # exists only to satisfy the abstract method.
        results = self.generate_all(params, seed)
        return results[0]

    def generate_all(self, params: dict[str, Any], seed: int) -> list[GenerationResult]:
        text = _required_name(params)
        meaning_db, _ = _load_meanings()
        name_obj = Name(text)
        find_all_splits(name_obj, meaning_db)
        canonical_entry = _load_canonical_decompositions().get(text) or {}
        endings = canonical_entry.get("scholar_endings", [])
        ending = endings[0] if len(endings) == 1 else None
        prior = _load_genitive_prior()
        per_word = [
            [_mark_possessive(option, prior, endings) for option in name_obj.words[word]]
            for word in text.split()
        ]
        if not per_word:
            return [GenerationResult(result=text, explanation="no morphemes recognized")]

        # wyrd-h8k1: when the bundle carries a canonical signature for
        # this toponym, the matching reading floats to the top of the
        # candidates list and gets marked ``canonical=True`` so the SPA
        # can render it distinctly. Bundle map is empty for legacy
        # list-shape bundles + dict-shape bundles missing the
        # ``canonical_decompositions`` field — this codepath is
        # transparent to legacy data.
        canonical_signature = canonical_entry.get("signature")
        canonical_source = canonical_entry.get("source")

        # A usage's other senses (-y as both "district" and "island") are
        # combined inside _build_explanation_part.
        glossless = _glossless_usages(per_word, meaning_db)
        readings = _best_readings(per_word, glossless, _MAX_DECOMPOSITIONS, prior, ending)
        canonical_words = (
            find_canonical_words(name_obj, canonical_signature, _CANONICAL_SEARCH_COMBOS)
            if canonical_signature
            else None
        )
        if canonical_words:
            canonical_words = tuple(
                _mark_possessive(word, prior, endings) for word in canonical_words
            )
        # An automatic pick never looked at meanings or at how names end, so it
        # leads only when no reading does better there. A scholar's pick always leads.
        if (
            canonical_words
            and canonical_source not in SCHOLAR_SOURCES
            and _doubts(canonical_words, glossless, prior, ending)
            > _doubts(readings[0][1], glossless, prior, ending)
        ):
            canonical_words = None
        canonical_sig = _decomposition_signature(canonical_words) if canonical_words else None
        if canonical_words:
            others = [words for sig, words in readings if sig != canonical_sig]
            ordered = [canonical_words, *others][:_MAX_DECOMPOSITIONS]
        else:
            ordered = [words for _, words in readings]
        note = _SCHOLAR_NOTES.get(canonical_entry.get("scholar_label", ""))
        if len(endings) > 1:
            ordered = _one_of_each_ending_first(ordered, endings, glossless)
            note = _TWO_ENDINGS_NOTE.format(
                *(
                    f"“{e}” ({_ENDING_MEANINGS[e]})" if e in _ENDING_MEANINGS else f"“{e}”"
                    for e in endings
                )
            )
        elif not (note or endings) and _assumes_town(text, ordered[0][-1], glossless, prior):
            note = _ASSUMED_TOWN_NOTE
        notes = [GenerationResult(result=text, explanation=note)] if note else []
        return notes + [
            _build_decomposition_result(
                text,
                words,
                meaning_db,
                canonical=words is canonical_words,
                canonical_source=canonical_source if words is canonical_words else None,
            )
            for words in ordered
        ]


def _likely_split(long: str, prior: dict[tuple[str, str], float]) -> bool:
    """Whether scholars nearly always read ``long`` as a possessive ``s`` plus
    the rest, as they do ``ston``."""
    return prior.get((long, long[1:]), 0) >= _LIKELY_SPLIT


def _assumes_town(
    text: str, last: Word, glossless: set[str], prior: dict[tuple[str, str], float]
) -> bool:
    """Whether the leading reading takes a name in ``ston`` as ``ton`` only
    because most such names are."""
    return (
        text.lower().endswith("ston")
        and _likely_split("ston", prior)
        and _ends_in(last, "ton", glossless)
    )


def _mark_possessive(word: Word, prior: dict[tuple[str, str], float], endings: list[str]) -> Word:
    """``word`` with the unmatched ``s`` of ``Bishop·s·ton`` read as a possessive,
    where scholars read this name that way or nearly always do its ending."""
    chunks = [c for c in word.word if c != ""]
    if len(chunks) < 3 or chunks[-2] != "s":
        return word
    head = _bare_surface(chunks[-1])
    if head is None or not (head in endings or _likely_split("s" + head, prior)):
        return word
    marked = copy.copy(word)
    marked.word = [*chunks[:-2], Connective("s", GENITIVE), chunks[-1]]
    return marked


def _ends_in(word: Word, ending: str, glossless: set[str]) -> bool:
    """Whether the last piece is ``ending``, or a longer word that holds it, as
    ``minster`` holds ``ster``. ``baston`` doesn't hold ``ton``: its ``s``
    belongs to it."""
    last = next(c for c in reversed(word.word) if c != "")
    surface = _bare_surface(last)
    if surface is None or surface == ending:
        return surface == ending
    return (
        surface.endswith(ending)
        and not surface.endswith("s" + ending)
        and last.usage not in glossless
    )


def _doubts(
    words: tuple[Word, ...],
    glossless: set[str],
    prior: dict[tuple[str, str], float],
    ending: str | None,
) -> tuple[int, int, int, int]:
    """What counts against a reading, worst first: an ending the scholars don't
    give (``ending``, when they give only one), its gaps, then how many of its
    words end in a way scholars' names rarely do."""
    wrong = ending is not None and not _ends_in(words[-1], ending, glossless)
    lasts = (_bare_surface(next(c for c in reversed(w.word) if c != "")) for w in words)
    return (
        int(wrong),
        *_gaps(words, glossless),
        sum(1 for last in lasts if last and _likely_split(last, prior)),
    )


def _one_of_each_ending_first(
    readings: list[tuple[Word, ...]], endings: list[str], glossless: set[str]
) -> list[tuple[Word, ...]]:
    """The best reading for each ending, then the rest, both in the order given."""
    first = {
        next((i for i, r in enumerate(readings) if _ends_in(r[-1], e, glossless)), 0)
        for e in endings
    }
    return [readings[i] for i in sorted(first)] + [
        r for i, r in enumerate(readings) if i not in first
    ]


def _glossless_usages(per_word: list[list[Word]], meaning_db: dict[str, list[Meaning]]) -> set[str]:
    """The matched usages that explain would show with no meaning."""
    chunks = {
        c.usage: c
        for options in per_word
        for w in options
        for c in w.word
        if isinstance(c, Meaning)
    }
    return {
        usage
        for usage, chunk in chunks.items()
        if not _all_senses(_rank_siblings(meaning_db.get(usage, [chunk])))
    }


def _gaps(words: tuple[Word, ...], glossless: set[str]) -> tuple[int, int]:
    """How many pieces are unaccounted, and how many matched but have no meaning."""
    chunks = [c for word in words for c in word.word]
    return (
        sum(1 for c in chunks if isinstance(c, str) and c),
        sum(1 for c in chunks if isinstance(c, Meaning) and c.usage in glossless),
    )


def _best_readings(
    per_word: list[list[Word]],
    glossless: set[str],
    limit: int,
    prior: dict[tuple[str, str], float],
    ending: str | None = None,
) -> list[tuple[tuple, tuple[Word, ...]]]:
    """The ``limit`` best readings of a name as ``(signature, words)``, best first:
    the ending scholars give (``ending``, when known), then fewest unaccounted
    fragments, then fewest pieces without a meaning, then fewest parts, then the
    likelier ending, then signature order.

    The counts add up across words, so a reading outside the best ``limit`` of
    its own word, or of the words so far, can't be in the final list. Dropping
    those at each word gives the same answer as ranking every combination,
    whose number multiplies with each word (wyrd-ctvl).
    """

    def rank(reading: tuple) -> tuple:
        return reading[:6]

    best: list[tuple] = [(0, 0, 0, 0, 0, (), ())]
    for i, options in enumerate(per_word, 1):
        distinct: dict[tuple, Word] = {}
        for word in options:
            distinct.setdefault(_decomposition_signature((word,)), word)
        scored = heapq.nsmallest(
            limit,
            (
                (
                    *doubts,
                    sum(1 for c in word.word if c != "" and not is_connective(c)),
                    unlikely,
                    sig,
                    (word,),
                )
                for sig, word in distinct.items()
                for *doubts, unlikely in [
                    _doubts((word,), glossless, prior, ending if i == len(per_word) else None)
                ]
            ),
            key=rank,
        )
        best = heapq.nsmallest(
            limit,
            (
                tuple(a + b for a, b in zip(left, right, strict=True))
                for left in best
                for right in scored
            ),
            key=rank,
        )
    return [(sig, words) for *_, sig, words in best]
