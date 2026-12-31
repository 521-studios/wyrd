"""The `kenning-explain` Generator — decompose a name into morphemes."""

from __future__ import annotations

import heapq
from typing import Any

from wyrd.generators.kenning import (
    _LEGEND,
    _MAX_DECOMPOSITIONS,
    _all_senses,
    _build_decomposition_result,
    _decomposition_signature,
    _load_canonical_decompositions,
    _load_meanings,
    _rank_siblings,
    _required_name,
)
from wyrd.generators.kenning.runtime.decomposition import (
    SCHOLAR_SOURCES,
    find_all_splits,
    find_canonical_words,
)
from wyrd.generators.kenning.runtime.meaning import Meaning
from wyrd.generators.kenning.runtime.name import Name, Word
from wyrd.registry import GenerationResult, Generator

# Of the 10,547 multi-word names with a stored reading (2026-12-30 bundle), a
# search of 64 combinations misses 275, 1,000 misses 8 and 10,000 misses 3.
_CANONICAL_SEARCH_COMBOS = 10_000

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
        # Not the pickled matcher: it holds every homograph, and the repeats
        # would crowd the canonical split out of the matcher's cap. This
        # smaller trie also builds faster than the pickle loads.
        find_all_splits(name_obj, meaning_db)
        per_word = [name_obj.words[word] for word in text.split()]
        if not per_word:
            return [GenerationResult(result=text, explanation="no morphemes recognized")]

        # wyrd-h8k1: when the bundle carries a canonical signature for
        # this toponym, the matching reading floats to the top of the
        # candidates list and gets marked ``canonical=True`` so the SPA
        # can render it distinctly. Bundle map is empty for legacy
        # list-shape bundles + dict-shape bundles missing the
        # ``canonical_decompositions`` field — this codepath is
        # transparent to legacy data.
        canonical_map = _load_canonical_decompositions()
        canonical_entry = canonical_map.get(text) or {}
        canonical_signature = canonical_entry.get("signature")
        canonical_source = canonical_entry.get("source")

        # A usage's other senses (-y as both "district" and "island") are
        # combined inside _build_explanation_part.
        glossless = _glossless_usages(per_word, meaning_db)
        readings = _best_readings(per_word, glossless, _MAX_DECOMPOSITIONS)
        canonical_words = (
            find_canonical_words(name_obj, canonical_signature, _CANONICAL_SEARCH_COMBOS)
            if canonical_signature
            else None
        )
        # An automatic pick never looked at meanings, so it leads only when no
        # reading explains more of the name. A scholar's pick always leads.
        if (
            canonical_words
            and canonical_source not in SCHOLAR_SOURCES
            and _gaps(canonical_words, glossless) > _gaps(readings[0][1], glossless)
        ):
            canonical_words = None
        canonical_sig = _decomposition_signature(canonical_words) if canonical_words else None
        if canonical_words:
            others = [words for sig, words in readings if sig != canonical_sig]
            ordered = [canonical_words, *others][:_MAX_DECOMPOSITIONS]
        else:
            ordered = [words for _, words in readings]
        note = _SCHOLAR_NOTES.get(canonical_entry.get("scholar_label", ""))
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
    per_word: list[list[Word]], glossless: set[str], limit: int
) -> list[tuple[tuple, tuple[Word, ...]]]:
    """The ``limit`` best readings of a name as ``(signature, words)``, best first:
    fewest unaccounted fragments, then fewest pieces without a meaning, then
    fewest parts, then signature order.

    The counts add up across words, so a reading outside the best ``limit`` of
    its own word, or of the words so far, can't be in the final list. Dropping
    those at each word gives the same answer as ranking every combination,
    whose number multiplies with each word (wyrd-ctvl).
    """

    def rank(reading: tuple) -> tuple:
        return reading[:4]

    best: list[tuple[int, int, int, tuple, tuple[Word, ...]]] = [(0, 0, 0, (), ())]
    for options in per_word:
        distinct: dict[tuple, Word] = {}
        for word in options:
            distinct.setdefault(_decomposition_signature((word,)), word)
        scored = heapq.nsmallest(
            limit,
            (
                (
                    *_gaps((word,), glossless),
                    sum(1 for c in word.word if c != ""),
                    sig,
                    (word,),
                )
                for sig, word in distinct.items()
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
