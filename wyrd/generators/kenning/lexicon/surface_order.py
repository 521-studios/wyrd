"""Derive the order a breakdown's elements have in the modern name (wyrd-z3me).

KEPN lists some breakdowns head-first (``Oxenhall`` = halh + oxa) and some in
name order, so its ``ordinal`` says nothing about position. This pass compares
each element's known spellings with the two ends of the name and writes
``toponym_etymology_element.surface_ordinal``. ``ordinal`` is evidence (D21) and
is never changed.

It must not use the decomposer: these breakdowns are what the decomposer is
graded against.
"""

from __future__ import annotations

from collections.abc import Collection
from itertools import groupby

from wyrd.generators.kenning.lexicon.db import LexiconDB
from wyrd.generators.kenning.lexicon.genitive_priors import fold_surface
from wyrd.generators.kenning.lexicon.period_form import _suffix_candidates_for_etymon
from wyrd.generators.kenning.lexicon.reflex_productivity import recompute_reflex_productivity
from wyrd.generators.kenning.lexicon.sql.queries.reflex import MIXED_ORDER_SOURCE

_MIN_PREFIX = 3
_MIN_SUFFIX = 2
_MIN_REST = 2


def _prefix_length(name: str, spellings: Collection[str]) -> int:
    """Longest run a spelling shares with the start of ``name``; 0 if too short to count."""
    best = 0
    for spelling in spellings:
        shared = 0
        for a, b in zip(spelling, name[:-_MIN_REST], strict=False):
            if a != b:
                break
            shared += 1
        best = max(best, shared)
    return best if best >= _MIN_PREFIX else 0


def _suffix_length(name: str, spellings: Collection[str]) -> int:
    """Longest whole spelling that ends ``name``, leaving room for the other element."""
    return max(
        (len(s) for s in spellings if name.endswith(s) and len(name) - len(s) >= _MIN_REST),
        default=0,
    )


def is_reversed(
    modern_name: str, first: Collection[str], second: Collection[str], *, trust_stored: bool
) -> bool | None:
    """Whether a two-element breakdown is stored in reverse of the name; ``None`` if unclear.

    ``first`` and ``second`` are the elements' folded spellings, in stored order.
    A suffix counts double: it must match a whole spelling, a prefix needn't.
    ``trust_stored`` asks for a match at both ends before calling it reversed.
    """
    name = fold_surface(modern_name)
    as_stored = _prefix_length(name, first), _suffix_length(name, second)
    swapped = _prefix_length(name, second), _suffix_length(name, first)
    stored_score = as_stored[0] + 2 * as_stored[1]
    swapped_score = swapped[0] + 2 * swapped[1]
    if stored_score == swapped_score:
        return None
    if swapped_score > stored_score:
        return True if all(swapped) or not trust_stored else None
    return False


def derive_surface_order(db: LexiconDB, *, apply: bool = False) -> dict:
    """Fill ``surface_ordinal`` for two-element breakdowns of one-word names.

    Everything else stays NULL. Recomputes the whole column, so re-running is
    safe. Returns counts; writes nothing unless ``apply``.
    """
    rows = db.conn.execute(
        """
        SELECT te.id AS te_id, te.source_id, t.modern_name, tee.ordinal, tee.etymon_id,
               e.canonical_form, e.cognate_id
          FROM toponym_etymology te
          JOIN toponym t ON t.id = te.toponym_id
          JOIN toponym_etymology_element tee ON tee.toponym_etymology_id = te.id
          JOIN etymon e ON e.id = tee.etymon_id
         ORDER BY te.id, tee.ordinal
        """
    )
    spellings: dict[int, set[str]] = {}

    def spellings_of(row) -> set[str]:
        if row["etymon_id"] not in spellings:
            forms = _suffix_candidates_for_etymon(
                db,
                row["etymon_id"],
                row["canonical_form"],
                row["cognate_id"],
                include_reflexes=True,
            )
            folded = map(fold_surface, forms)
            spellings[row["etymon_id"]] = {f for f in folded if len(f) >= _MIN_SUFFIX}
        return spellings[row["etymon_id"]]

    counts = {"scanned": 0, "in_order": 0, "reversed": 0, "unclear": 0}
    updates: list[tuple[int, int, int]] = []
    for te_id, group in groupby(rows.fetchall(), key=lambda r: r["te_id"]):
        elements = list(group)
        if len(elements) != 2 or " " in elements[0]["modern_name"].strip():
            continue
        counts["scanned"] += 1
        first, second = elements
        flipped = is_reversed(
            first["modern_name"],
            spellings_of(first),
            spellings_of(second),
            trust_stored=first["source_id"] != MIXED_ORDER_SOURCE,
        )
        if flipped is None:
            counts["unclear"] += 1
            continue
        counts["reversed" if flipped else "in_order"] += 1
        updates.append((int(flipped), te_id, first["ordinal"]))
        updates.append((int(not flipped), te_id, second["ordinal"]))

    if apply:
        db.conn.execute("UPDATE toponym_etymology_element SET surface_ordinal = NULL")
        db.conn.executemany(
            "UPDATE toponym_etymology_element SET surface_ordinal = ? "
            "WHERE toponym_etymology_id = ? AND ordinal = ?",
            updates,
        )
        recompute_reflex_productivity(db)  # counts by position; commits
    return counts
