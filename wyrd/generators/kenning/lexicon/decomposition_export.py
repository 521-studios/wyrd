"""Canonical decompositions export (consumed by the bundle build).

``collect_canonical_decompositions`` builds the per-name lookup the
runtime ``KenningExplain`` uses to front-load the canonical
reading among the matcher's alternatives. The Norman manorial-
family token filter (``_load_norman_manorial_family_tokens``)
skips toponyms whose final whitespace-split token names a known
manorial family (``Castle Cary``, ``Stoke Mandeville``) — the
runtime's manorial-affix detector synthesizes a more specific
decomposition there than the build-time tiebreaker can.
"""

from __future__ import annotations

import json
from importlib import resources

from wyrd.generators.kenning.lexicon.db import LexiconDB
from wyrd.generators.kenning.lexicon.genitive_priors import scholar_endings


def _load_norman_manorial_family_tokens() -> frozenset[str]:
    """Return the surname-only tokens of Anglo-Norman manorial families
    (e.g. 'Cary', 'Lacy', 'Mandeville', 'Zouche'). Loaded from the
    canonical JSON at ``data/norman_manorial_families.json``.

    Used by :func:`collect_canonical_decompositions` to skip canonical
    picks for toponyms whose final whitespace-split token matches a
    known manorial family — those names get a runtime-synthesized
    decomposition by ``_norman_manorial_subjects`` in ``__init__.py``
    that the build-time tiebreaker shouldn't pre-empt.

    The token is the last whitespace-split word (matches the
    surname-only matching policy that ``_norman_manorial_subjects``
    documents).
    """
    data = resources.files("wyrd.generators.kenning.data").joinpath("norman_manorial_families.json")
    families = json.loads(data.read_text(encoding="utf-8"))
    return frozenset(family.split()[-1] for family in families)


def collect_canonical_decompositions(db: LexiconDB) -> dict[str, dict[str, str]]:
    """Project the lexicon's canonical decomposition picks into a
    bundle-shaped lookup keyed by toponym ``modern_name``.

    Used by ``lexicon export-meanings`` to emit a ``canonical_decompositions``
    field that ``KenningExplain`` (Lambda / SPA — no DB access) can read
    at runtime to mark and front-load the canonical reading among the
    matcher's alternatives (wyrd-h8k1).

    Output shape:
    ``{modern_name: {"signature": sha1_hex, "source": canonical_source}}``,
    plus ``"scholar_label"`` where :func:`_scholar_labels` has one and
    ``"scholar_endings"`` where :func:`scholar_endings` does. A name with no
    canonical pick carries only those.

    Multiple toponym rows sharing a ``modern_name`` (one per region)
    collapse to one canonical: a scholar pick if any row has one, then the
    lex-first ``(region, id)`` row's.
    The Lambda has no region context at decomposition time.

    Toponyms whose final whitespace-split token matches a known
    Anglo-Norman manorial family ('Castle Cary', 'Stoke Mandeville',
    'Newton Lacy') are SKIPPED — the runtime manorial-affix detector
    in ``_norman_manorial_subjects`` synthesizes a more specific
    decomposition (e.g. ``castle + Cary (Norman manorial family)``)
    than the build-time tiebreaker can produce against DB-only
    morphemes. Without this guard, an enrichment pass that adds
    short morphemes (``ca``, ``ry``) lets the matcher perfectly
    decompose these names at export time, the canonical pick wins
    the rank-0 sort at runtime, and the manorial UX silently
    regresses. wyrd-j43l deploy-gate caught this on 'Castle Cary'.

    Returns an empty dict when the ``toponym_decomposition`` table
    doesn't exist yet — older DBs predate the wyrd-08m Phase 1 migration
    and shouldn't crash the bundle export. Run ``lexicon migrate`` to
    create the table, then ``lexicon decompose --apply`` to populate
    canonical picks.
    """
    table_exists = db.conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='toponym_decomposition'"
    ).fetchone()
    if not table_exists:
        return {}
    manorial_tokens = _load_norman_manorial_family_tokens()
    rows = db.conn.execute(
        """
        SELECT t.modern_name,
               td.decomposition_signature,
               td.canonical_source
          FROM toponym t
          JOIN toponym_decomposition td ON td.toponym_id = t.id
         WHERE td.is_canonical = 1
         ORDER BY t.modern_name,
                  td.canonical_source LIKE 'scholar%' DESC,
                  COALESCE(t.region, ''),
                  t.id,
                  td.id
        """
    ).fetchall()
    out: dict[str, dict[str, str]] = {}
    for row in rows:
        name = row["modern_name"]
        if name in out:
            # Same-name multi-region collisions collapse to the
            # first row's canonical; later rows skipped.
            continue
        tokens = name.split()
        if len(tokens) >= 2 and tokens[-1] in manorial_tokens:
            # Skip — runtime manorial-affix detector wins for these.
            # Requires ≥2 tokens because the manorial-affix shape is
            # ``<base> <family>``; a solo "Lacy" toponym would still
            # legitimately need a build-time canonical pick.
            continue
        out[name] = {
            "signature": row["decomposition_signature"],
            "source": row["canonical_source"] or "",
        }
    for name, label in _scholar_labels(db).items():
        out.setdefault(name, {})["scholar_label"] = label
    for name, endings in scholar_endings(db).items():
        out.setdefault(name, {})["scholar_endings"] = endings
    return out


def _scholar_labels(db: LexiconDB) -> dict[str, str]:
    """``{modern_name: "Obscure element" | "River-name"}`` for names where that
    is all the Key to English Place-Names (KEPN) records, so no breakdown into
    words has a scholar behind it (wyrd-h28r).

    KEPN's other placeholders, such as "Place-name", are left out: those names
    often do break down, as in Woodgreen. So is a name whose entries disagree,
    or that has any real element in any region. An "Obscure element" with a
    known language (Bradeley, Old English) is a real word, only unidentified.
    """
    return dict(
        db.conn.execute(
            """
            SELECT t.modern_name, MIN(e.canonical_form)
              FROM toponym t
              JOIN toponym_etymology te ON te.toponym_id = t.id
              JOIN toponym_etymology_element tee ON tee.toponym_etymology_id = te.id
              JOIN etymon e ON e.id = tee.etymon_id
             GROUP BY t.modern_name
            HAVING COUNT(DISTINCT e.canonical_form) = 1
               AND MIN(e.canonical_form) IN ('Obscure element', 'River-name')
               AND SUM(e.language <> 'unknown') = 0
               AND SUM(te.source_id <> 'kepn') = 0
             ORDER BY t.modern_name
            """
        ).fetchall()
    )
