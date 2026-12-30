"""End-to-end coverage for the wyrd-pfoo per-Meaning attestation
pipeline at the runtime side.

The matcher / splitter tests live in
``test_kenning_trie_matcher.py`` + ``test_kenning_pfoo_culture_tiebreaker.py``.
This file covers the downstream half: the L4 write/read round-trip
(``_insert_attested_languages`` / ``_read_proportions_attested_languages``),
the dev-subset narrowing of attested_languages, and the per-Meaning
filter branches in ``vector_name_select.build_non_position_eligible``.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from wyrd.generators.kenning.lexicon import init_schema
from wyrd.generators.kenning.lexicon.runtime_db_export import (
    _insert_attested_languages,
    _write_proportions,
    select_dev_subset,
)
from wyrd.generators.kenning.runtime.meaning import Meaning
from wyrd.generators.kenning.runtime.proportions import load_proportions
from wyrd.generators.kenning.runtime.runtime_db_adapter import (
    _read_proportions_attested_languages,
    proportions_dict_for_culture,
)
from wyrd.generators.kenning.runtime.vector_name_select import (
    build_non_position_eligible,
)
from wyrd.generators.kenning.vectors.schemas import EligibilityGate

# ---- L4 write/read round-trip ---------------------------------------------


@pytest.fixture
def attestation_schema_conn():
    """In-memory SQLite with just the proportions schema needed for
    these tests. Avoids the full runtime.sql to keep test setup focused
    on the wyrd-pfoo surface."""
    conn = sqlite3.connect(":memory:")
    conn.executescript(
        """
        CREATE TABLE proportions_usage (
            culture TEXT NOT NULL, usage_key TEXT NOT NULL,
            position TEXT NOT NULL,
            weight INTEGER NOT NULL, cumulative INTEGER NOT NULL,
            PRIMARY KEY (culture, cumulative)
        );
        CREATE TABLE proportions_single_usage (
            culture TEXT NOT NULL, usage_key TEXT NOT NULL,
            position TEXT NOT NULL,
            weight INTEGER NOT NULL, cumulative INTEGER NOT NULL,
            PRIMARY KEY (culture, cumulative)
        );
        CREATE TABLE proportions_structure (
            culture TEXT NOT NULL, template BLOB NOT NULL,
            weight INTEGER NOT NULL, cumulative INTEGER NOT NULL,
            PRIMARY KEY (culture, cumulative)
        );
        CREATE TABLE proportions_tag_marginal (
            culture TEXT NOT NULL, tag TEXT NOT NULL,
            weight INTEGER NOT NULL,
            PRIMARY KEY (culture, tag)
        );
        CREATE TABLE proportions_tag_cooccurrence (
            culture TEXT NOT NULL, tag1 TEXT NOT NULL, tag2 TEXT NOT NULL,
            weight INTEGER NOT NULL,
            PRIMARY KEY (culture, tag1, tag2)
        );
        CREATE TABLE proportions_bare_word_position (
            culture TEXT NOT NULL, position TEXT NOT NULL,
            usage_key TEXT NOT NULL, weight INTEGER NOT NULL,
            PRIMARY KEY (culture, position, usage_key)
        );
        CREATE TABLE proportions_attested_language (
            culture TEXT NOT NULL,
            usage_key TEXT NOT NULL,
            primary_language TEXT NOT NULL,
            PRIMARY KEY (culture, usage_key, primary_language)
        );
        """
    )
    yield conn
    conn.close()


def test_insert_attested_languages_writes_each_pair(attestation_schema_conn):
    """wyrd-pfoo: ``_insert_attested_languages`` writes one row per
    (culture, usage_key, primary_language) triple. Pin the actual
    table contents — without a direct test the row shape can drift
    silently."""
    conn = attestation_schema_conn
    n = _insert_attested_languages(
        conn,
        "welsh",
        {"pen-": ["celtic_mix"], "-bryn": ["celtic_mix", "old_english"]},
    )
    assert n == 3
    rows = conn.execute(
        "SELECT culture, usage_key, primary_language "
        "FROM proportions_attested_language ORDER BY usage_key, primary_language"
    ).fetchall()
    # D45: _insert_attested_languages folds keys to bare-lower surface.
    assert rows == [
        ("welsh", "bryn", "celtic_mix"),
        ("welsh", "bryn", "old_english"),
        ("welsh", "pen", "celtic_mix"),
    ]


def test_insert_attested_languages_empty_input_writes_nothing(attestation_schema_conn):
    """Empty attestation map → zero rows inserted. The early-return
    branch keeps re-emit cheap when a culture has no decompositions."""
    conn = attestation_schema_conn
    n = _insert_attested_languages(conn, "english", {})
    assert n == 0
    rows = conn.execute("SELECT COUNT(*) FROM proportions_attested_language").fetchone()
    assert rows == (0,)


def test_read_proportions_attested_languages_round_trips(attestation_schema_conn):
    """Round-trip: write attestation rows for two cultures, read each
    back via the adapter, confirm the per-culture grouping is correct
    (no cross-culture leakage). Values are sorted alphabetically by
    the adapter's ORDER BY clause for deterministic iteration."""
    conn = attestation_schema_conn
    _insert_attested_languages(conn, "welsh", {"pen-": ["celtic_mix"]})
    _insert_attested_languages(conn, "english", {"-ham": ["old_english"]})

    welsh = _read_proportions_attested_languages(conn, "welsh")
    english = _read_proportions_attested_languages(conn, "english")
    # D45: keys round-trip as bare-lower surfaces (folded at write time).
    assert welsh == {"pen": ["celtic_mix"]}
    assert english == {"ham": ["old_english"]}


def test_read_proportions_attested_languages_legacy_bundle_falls_back():
    """wyrd-pfoo back-compat: a runtime DB built before the
    ``proportions_attested_language`` table existed must still load.
    The adapter catches ``sqlite3.OperationalError`` and returns an
    empty dict so ``load_proportions`` falls back to per-usage
    filtering only (the pre-wyrd-pfoo behaviour)."""
    conn = sqlite3.connect(":memory:")
    try:
        # Schema with no attestation table at all → SELECT must error.
        result = _read_proportions_attested_languages(conn, "welsh")
        assert result == {}
    finally:
        conn.close()


def test_proportions_dict_for_culture_includes_attested_languages_when_populated(
    attestation_schema_conn,
):
    """The adapter's full ``proportions_dict_for_culture`` output
    surfaces the new key even when the other tables are sparse.
    Pinned because the runtime ``load_proportions`` reads this exact
    dict shape."""
    conn = attestation_schema_conn
    _insert_attested_languages(conn, "welsh", {"pen-": ["celtic_mix"]})
    out = proportions_dict_for_culture(conn, "welsh")
    # D45: attested_languages keyed by bare-lower surface.
    assert out["attested_languages"] == {"pen": ["celtic_mix"]}


# ---- select_dev_subset narrowing ------------------------------------------


def _nest_usages(usages: dict[str, int]) -> dict[str, dict[str, int]]:
    """D45: convert a flat ``{dashed_or_bare: weight}`` test input into the
    nested ``{bare_surface: {position: weight}}`` shape the proportions dict
    now carries. Position decoded from the dash-form (``-x-`` inner, ``x-``
    pre, ``-x`` post, bare); collisions on (surface, position) sum."""
    nested: dict[str, dict[str, int]] = {}
    for key, weight in (usages or {}).items():
        lead = key.startswith("-")
        trail = key.endswith("-")
        if lead and trail:
            position = "inner"
        elif trail:
            position = "pre"
        elif lead:
            position = "post"
        else:
            position = "bare"
        surface = key.replace("-", "")
        bucket = nested.setdefault(surface, {})
        bucket[position] = bucket.get(position, 0) + weight
    return nested


def _props(usages=None, single=None, attested=None, bare_positions=None):
    return {
        "usages": _nest_usages(usages),
        "single_usages": single or {},
        "structures": [],
        "tag_marginal": {},
        "tag_cooccurrence": {},
        "attested_languages": attested or {},
        "bare_word_positions": bare_positions or {},
    }


def test_select_dev_subset_narrows_attested_languages_to_kept_usages():
    """wyrd-pfoo: ``select_dev_subset`` drops attestation rows whose
    usage_key fell out of the top-N proportions. Without this the dev
    seed would carry orphan rows that the runtime filter can never
    reach (the per-usage filter rejects them first)."""
    # D45: usages nested by bare surface; attested keyed by bare surface.
    proportions = {
        "welsh": _props(
            usages={"keep": 100, "alsokeep": 50, "drop": 1},
            attested={
                "keep": ["celtic_mix"],
                "alsokeep": ["celtic_mix", "old_english"],
                "drop": ["celtic_mix"],
            },
        ),
    }
    _, _, _, trimmed = select_dev_subset(
        subjects=[],
        fantasy_morphemes={},
        canonical_decompositions={},
        proportions_by_culture=proportions,
        top_n_per_culture=2,
    )
    welsh = trimmed["welsh"]
    assert welsh["attested_languages"] == {
        "alsokeep": ["celtic_mix", "old_english"],
        "keep": ["celtic_mix"],
    }


def test_select_dev_subset_uses_per_culture_keep_set_no_cross_culture_leak():
    """The narrowing must use THIS culture's kept usages, not the
    cumulative cross-culture set. A usage attested only in culture A
    must NOT survive in culture B's attestation just because A kept
    it. Pin the per-culture isolation."""
    # D45: usages nested by bare surface; attested keyed by bare surface.
    proportions = {
        "english": _props(
            usages={"ton": 100},
            attested={"ton": ["old_english"]},
        ),
        "welsh": _props(
            usages={"pen": 100},
            attested={
                "pen": ["celtic_mix"],
                # ``ton`` decomposed against Welsh place names too,
                # but isn't in Welsh's top-N this run. Without
                # per-culture keep_set, the trim would leak it.
                "ton": ["old_english"],
            },
        ),
    }
    _, _, _, trimmed = select_dev_subset(
        subjects=[],
        fantasy_morphemes={},
        canonical_decompositions={},
        proportions_by_culture=proportions,
        top_n_per_culture=1,
    )
    assert trimmed["english"]["attested_languages"] == {"ton": ["old_english"]}
    assert trimmed["welsh"]["attested_languages"] == {"pen": ["celtic_mix"]}


def test_select_dev_subset_narrows_bare_positions_to_kept_surfaces():
    """wyrd-rogd.13: positional rows whose usage fell out of the kept
    single_usages are dropped; the comparison is by bare SURFACE, so a
    surface-keyed positional row survives via its kept case-twin form;
    a position whose dict empties out is pruned entirely."""
    proportions = {
        "english": _props(
            single={"Ghyll": 100, "Keep": 50, "Drop": 1},
            bare_positions={
                # surface-keyed row matches the kept stored-form 'Ghyll'
                "post": {"ghyll": 4, "drop": 2},
                # this position empties out entirely once 'drop' goes
                "inner": {"drop": 1},
                "pre": {"keep": 3},
            },
        ),
    }
    _, _, _, trimmed = select_dev_subset(
        subjects=[],
        fantasy_morphemes={},
        canonical_decompositions={},
        proportions_by_culture=proportions,
        top_n_per_culture=2,
    )
    assert trimmed["english"]["bare_word_positions"] == {
        "post": {"ghyll": 4},
        "pre": {"keep": 3},
    }


def test_select_dev_subset_bare_positions_no_cross_culture_leak():
    """The bare-position narrowing uses THIS culture's kept single
    surfaces, not the cumulative cross-culture set (same isolation
    contract as attested_languages)."""
    proportions = {
        "english": _props(
            single={"Green": 100},
            bare_positions={"post": {"green": 5}},
        ),
        "welsh": _props(
            single={"Fawr": 100},
            # 'green' shows up in Welsh positional stats but isn't in
            # Welsh's kept single_usages this run.
            bare_positions={"post": {"fawr": 4, "green": 2}},
        ),
    }
    _, _, _, trimmed = select_dev_subset(
        subjects=[],
        fantasy_morphemes={},
        canonical_decompositions={},
        proportions_by_culture=proportions,
        top_n_per_culture=1,
    )
    assert trimmed["english"]["bare_word_positions"] == {"post": {"green": 5}}
    assert trimmed["welsh"]["bare_word_positions"] == {"post": {"fawr": 4}}


# ---- vector_name_select.build_non_position_eligible per-Meaning filter ----


def _bare_gate(culture: str = "welsh") -> EligibilityGate:
    """An EligibilityGate with no era / stratum filters — isolates the
    per-Meaning filter from the other gate predicates so each branch
    can be exercised independently."""
    return EligibilityGate(culture=culture)


def _meaning(usage: str, language: str, tags=None) -> Meaning:
    return Meaning(usage, tags or [], [], {language: [usage.replace("-", "")]})


def test_build_eligible_none_per_meaning_means_no_filter():
    """``culture_attested_meanings=None`` (legacy bundle path) means
    no per-Meaning narrowing — every Meaning whose usage passes the
    per-usage filter is admitted, regardless of primary language."""
    oe = _meaning("-ton", "old_english", ["topography"])
    celtic = _meaning("-ton", "celtic_mix", ["topography"])
    meaning_db = {"-ton": [oe, celtic]}
    pool = build_non_position_eligible(
        meaning_db,
        gate=_bare_gate(),
        exclude_tags=frozenset(),
        pack_meaning_dbs=None,
        packs=(),
        culture_attested_usages=frozenset({"ton"}),
        culture_attested_meanings=None,
    )
    assert set(pool) == {oe, celtic}


def test_build_eligible_per_meaning_narrows_to_admitted_languages():
    """The new filter: when ``culture_attested_meanings[usage]`` is set,
    only Meanings whose ``primary_language()`` is in that set are
    admitted. Wrong-sense Celtic Meanings get dropped where the
    per-usage filter would have admitted them."""
    oe = _meaning("-ton", "old_english", ["topography"])
    celtic = _meaning("-ton", "celtic_mix", ["topography"])
    meaning_db = {"-ton": [oe, celtic]}
    pool = build_non_position_eligible(
        meaning_db,
        gate=_bare_gate(),
        exclude_tags=frozenset(),
        pack_meaning_dbs=None,
        packs=(),
        culture_attested_usages=frozenset({"ton"}),
        # Only OE Meanings were the attested sense for this usage.
        culture_attested_meanings={"ton": frozenset({"old_english"})},
    )
    assert pool == [oe]


def test_build_eligible_missing_usage_key_in_per_meaning_defensive_admit():
    """When ``culture_attested_meanings`` is set but the specific
    usage_key isn't in it (data drift between per-usage and per-Meaning
    emit), the per-Meaning filter is skipped defensively — all Meanings
    under that usage are admitted. Pin so a refactor that empties the
    pool on data drift gets caught."""
    oe = _meaning("-ton", "old_english", ["topography"])
    celtic = _meaning("-ton", "celtic_mix", ["topography"])
    meaning_db = {"-ton": [oe, celtic]}
    pool = build_non_position_eligible(
        meaning_db,
        gate=_bare_gate(),
        exclude_tags=frozenset(),
        pack_meaning_dbs=None,
        packs=(),
        culture_attested_usages=frozenset({"ton"}),
        # Some OTHER usage attested; -ton missing → defensive admit.
        culture_attested_meanings={"pen": frozenset({"celtic_mix"})},
    )
    assert set(pool) == {oe, celtic}


def test_build_eligible_empty_admitted_langs_drops_all_meanings():
    """The semantic split between None (skip filter) and empty
    frozenset (filter active, no languages admitted). Pin so a future
    refactor that flips the check from ``is not None`` to truthiness
    gets caught — that would silently make this case admit all
    Meanings instead of dropping them."""
    oe = _meaning("-ton", "old_english", ["topography"])
    celtic = _meaning("-ton", "celtic_mix", ["topography"])
    meaning_db = {"-ton": [oe, celtic]}
    pool = build_non_position_eligible(
        meaning_db,
        gate=_bare_gate(),
        exclude_tags=frozenset(),
        pack_meaning_dbs=None,
        packs=(),
        culture_attested_usages=frozenset({"ton"}),
        # Empty frozenset → filter active, nothing admits.
        culture_attested_meanings={"ton": frozenset()},
    )
    assert pool == []


def test_build_eligible_per_meaning_skips_meanings_with_no_primary_language():
    """A Meaning whose ``sources`` dict is empty has no primary
    language, so it can't satisfy any per-Meaning admission set.
    Filter drops it cleanly."""
    bare = Meaning("-orphan", ["topography"], [], {})
    meaning_db = {"-orphan": [bare]}
    pool = build_non_position_eligible(
        meaning_db,
        gate=_bare_gate(),
        exclude_tags=frozenset(),
        pack_meaning_dbs=None,
        packs=(),
        culture_attested_usages=frozenset({"orphan"}),
        culture_attested_meanings={"orphan": frozenset({"celtic_mix"})},
    )
    assert pool == []


# ---- _write_proportions integration ---------------------------------------


def test_write_proportions_inserts_attested_language_rows(attestation_schema_conn):
    """End-to-end: ``_write_proportions`` calls
    ``_insert_attested_languages`` and the rows land in the table.
    Pin so a regression that drops the call (or skips the field) is
    caught by the counts dict."""
    conn = attestation_schema_conn
    counts = _write_proportions(
        conn,
        {
            "welsh": _props(
                usages={"pen-": 5},
                attested={"pen-": ["celtic_mix"]},
            ),
        },
    )
    assert counts["proportions_attested_language"] == 1
    rows = conn.execute(
        "SELECT culture, usage_key, primary_language FROM proportions_attested_language"
    ).fetchall()
    # D45: attested usage_key folded to bare-lower surface.
    assert rows == [("welsh", "pen", "celtic_mix")]


# ---- Meaning.primary_language semantics ------------------------------------


def test_primary_language_skips_languages_with_only_empty_forms():
    """wyrd-pfoo: ``primary_language()`` must match
    ``_lemma_ref_for``'s semantics — a language whose forms array
    contains only empty strings doesn't count as attested. Without
    this alignment, the per-Meaning attestation key would surface a
    language that downstream lemma-ref derivation refuses, producing
    a key that scoring never reaches. Pinned because Gemini round 3
    caught the divergence as a HIGH-priority correctness issue."""
    m = Meaning(
        "-x",
        [],
        [],
        {"old_english": [""], "celtic_mix": ["bryn"]},
    )
    # The OE list is truthy as a Python list (len > 0), but its forms
    # are all empty strings. The strict check skips it and lands on
    # celtic_mix instead.
    assert m.primary_language() == "celtic_mix"


def test_primary_language_skips_languages_with_only_none_forms():
    """Same shape as the empty-string case but with None entries.
    Real bundle data ingestion can produce ``[None]`` from
    malformed inputs; the filter must drop them."""
    m = Meaning(
        "-x",
        [],
        [],
        {"old_english": [None], "celtic_mix": ["bryn"]},
    )
    assert m.primary_language() == "celtic_mix"


def test_primary_language_handles_dict_shape_forms_like_lemma_ref():
    """Some bundle schemas wrap forms as ``{"form": "..."}`` dicts.
    Both ``primary_language()`` and ``_lemma_ref_for`` consult
    ``form`` / ``canonical_form`` keys; pin the symmetric handling."""
    m = Meaning(
        "-x",
        [],
        [],
        {"old_english": [{"form": ""}], "celtic_mix": [{"form": "bryn"}]},
    )
    # OE has a dict with empty form → skip. Celtic has a dict with a
    # real form → admit.
    assert m.primary_language() == "celtic_mix"


def test_primary_language_returns_none_when_all_forms_empty():
    """A Meaning with no usable source-language form at all returns
    None — the same fallback ``_lemma_ref_for`` takes when it can't
    derive a lemma_ref."""
    m = Meaning(
        "-x",
        [],
        [],
        {"old_english": [""], "celtic_mix": [None], "modern_english": []},
    )
    assert m.primary_language() is None


def test_primary_language_caches_first_result():
    """Cached on first call. Second call shouldn't re-sort
    ``sources``. Pinned because the cache attribute name
    (``_primary_language_cache``) is referenced in the runtime test
    fixtures and any rename would break them silently."""
    m = Meaning("-x", [], [], {"old_english": ["x"]})
    first = m.primary_language()
    assert hasattr(m, "_primary_language_cache")
    second = m.primary_language()
    assert first == second == "old_english"
    # Cache reflects None for empty-sources case too.
    m_empty = Meaning("-y", [], [], {})
    assert m_empty.primary_language() is None
    assert hasattr(m_empty, "_primary_language_cache")
    assert m_empty._primary_language_cache is None


# ---- _compute_proportions_inline canonical-miss fallback ------------------


def test_inline_canonical_miss_fallback_uses_fresh_name_for_tiebreaker(tmp_path: Path):
    """wyrd-pfoo: when a recorded canonical signature misses the
    current word_db's cross-product, ``_compute_proportions_inline``
    must re-run ``find_meaning(reduce=True, culture_languages=...)``
    against a FRESH Name. Reusing the same Name after the
    ``reduce=False`` pre-populated ``self.words`` would let the
    seen_keys dedup block the new canonical-tiebroken decompositions
    from being appended — silently no-op'ing the culture tiebreaker.

    Pinned via a synthetic culture where the canonical signature
    points at a non-existent meaning, forcing the fallback, and a
    word_db where the matcher has ambiguous parses (one Celtic-tagged,
    one OE-tagged). Welsh culture_languages should narrow the result
    to the Celtic Meaning — if the dedup-collision bug regresses,
    the OE Meaning would survive instead because reduce() falls back
    to min(unaccounted)+min(complexity), no culture preference."""
    from wyrd.generators.kenning.lexicon.runtime_db_export import (
        _compute_proportions_inline,
    )

    # Synthetic 2-Meaning-per-usage subjects so the matcher's
    # canonical_decompositions has a tie to break. ``modifier_tags``
    # MUST be non-empty: the wyrd-pfoo tiebreaker's ≥1-tag gate
    # filters Meanings with empty tags down to alignment score 0,
    # which makes the tiebreaker fall through (returns the full
    # tied set unchanged) — defeating the test's purpose. With a
    # real tag the tiebreaker actively prefers the culture-aligned
    # parse over the OE one, which is what this test pins.
    subjects = [
        {
            "meaning": ["bryn"],
            "modifier_tags": ["topography"],
            "modifier_type": None,
            "words": [
                {
                    "modern_usage": "Pen-",
                    "old_english": ["penig"],
                    "celtic_mix": ["pen"],
                },
                {
                    "modern_usage": "-bryn",
                    "celtic_mix": ["bryn"],
                },
            ],
        },
    ]
    # Canonical decompositions map: name → {signature} that doesn't
    # match the current word_db cross-product. The synthetic name
    # "Penbryn" lives in the welsh corpus; a junk signature forces the
    # canonical-miss fallback path.
    canonical_decompositions = {
        "Penbryn": {
            "signature": "0000000000000000000000000000000000000000",
            "source": "scholar",
        },
    }
    # wyrd-bo01.3: the welsh corpus is now read from the DB toponym
    # table (country='Wales'), not the static welsh_place_names.json —
    # seed Penbryn there so the canonical-miss fallback has it.
    db_path = tmp_path / "lexicon.db"
    init_schema(db_path)
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute(
            "INSERT INTO toponym (modern_name, country, region) VALUES (?, ?, ?)",
            ("Penbryn", "Wales", None),
        )
        conn.commit()
    finally:
        conn.close()
    out = _compute_proportions_inline(subjects, canonical_decompositions, source_lexicon_db=db_path)
    # Welsh attestation should record Pen- under celtic_mix only
    # (not old_english). If the dedup-collision bug regressed, the
    # OE Meaning of Pen- would have been picked too and we'd see
    # both languages in the attestation.
    welsh_attested = out.get("welsh", {}).get("attested_languages", {})
    # "Penbryn" is in the bundled welsh_place_names.json, so Pen- must
    # attest. Assert presence loudly — without this, a regression in
    # the splitter wiring that drops Pen- from the welsh attestation
    # would silently no-op this test.
    # D45: attested_languages keyed by bare-lower surface (Pen- → pen).
    assert "pen" in welsh_attested, (
        f"pen missing from welsh attestation; splitter wiring may be broken. got: {welsh_attested}"
    )
    assert welsh_attested["pen"] == ["celtic_mix"], (
        f"culture tiebreaker no-op'd in canonical-miss fallback; got {welsh_attested['pen']}"
    )


def test_inline_proportions_ignore_automatic_picks(tmp_path: Path):
    """wyrd-n1g7: a stored tiebreaker pick must not bypass the culture
    tiebreaker — its signature matches, but it would pin the first homograph
    (OE) where welsh needs the Celtic one."""
    from wyrd.generators.kenning.lexicon.runtime_db_export import (
        _compute_proportions_inline,
    )
    from wyrd.generators.kenning.runtime.decomposition import _signature_for_payload

    subjects = [
        {
            "meaning": [gloss],
            "modifier_tags": ["topography"],
            "modifier_type": None,
            "words": [{"modern_usage": "pen", lang: [form]}],
        }
        for gloss, lang, form in (("penny", "old_english", "penig"), ("head", "celtic_mix", "pen"))
    ]
    db_path = tmp_path / "lexicon.db"
    init_schema(db_path)
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute("INSERT INTO toponym (modern_name, country) VALUES ('Pen', 'Wales')")
        conn.commit()
    finally:
        conn.close()
    signature = _signature_for_payload([["morpheme", "pen"]])
    for source, expected in (("tiebreaker", ["celtic_mix"]), ("scholar", ["old_english"])):
        out = _compute_proportions_inline(
            subjects,
            {"Pen": {"signature": signature, "source": source}},
            source_lexicon_db=db_path,
        )
        assert out["welsh"]["attested_languages"]["pen"] == expected, source


def test_insert_attested_languages_deduplicates_input_lists():
    """wyrd-pfoo: ``_insert_attested_languages`` must dedupe duplicate
    primary_language entries in the input list before INSERT. The
    proportions_from producer emits unique entries (sorted-list from
    a set), but operator-supplied --proportions-dir JSON can have
    hand-edited duplicates. Without dedup the duplicate row would
    trip the (culture, usage_key, primary_language) PK constraint."""
    conn = sqlite3.connect(":memory:")
    conn.executescript(
        """
        CREATE TABLE proportions_bare_word_position (
            culture TEXT NOT NULL, position TEXT NOT NULL,
            usage_key TEXT NOT NULL, weight INTEGER NOT NULL,
            PRIMARY KEY (culture, position, usage_key)
        );
        CREATE TABLE proportions_attested_language (
            culture TEXT NOT NULL,
            usage_key TEXT NOT NULL,
            primary_language TEXT NOT NULL,
            PRIMARY KEY (culture, usage_key, primary_language)
        );
        """
    )
    try:
        n = _insert_attested_languages(
            conn,
            "welsh",
            {"pen-": ["celtic_mix", "celtic_mix", "old_english"]},
        )
        # Two unique pairs after dedup.
        assert n == 2
        rows = conn.execute(
            "SELECT primary_language FROM proportions_attested_language "
            "WHERE culture = ? AND usage_key = ? ORDER BY primary_language",
            # D45: usage_key folded to bare-lower at write time (pen- → pen).
            ("welsh", "pen"),
        ).fetchall()
        assert rows == [("celtic_mix",), ("old_english",)]
    finally:
        conn.close()


# ---- wyrd-c6o1.3: surface-keyed per-Meaning narrowing ----------------------


def test_build_eligible_per_meaning_narrowing_covers_dash_variant_keys():
    """wyrd-c6o1.3: the per-Meaning map is bare-surface-keyed and the pool
    walk folds each meaning_db key's dashes before the lookup — so
    position-variant keys (``ton`` / ``Ton-``) get the SAME narrowing as
    the position-form the corpus attested (``-ton``). Pre-fix the
    exact-key lookup returned None for the variants, admitting the welsh
    'wave' homograph into english generation through them."""
    oe = _meaning("-ton", "old_english", ["topography"])
    welsh_bare = _meaning("ton", "celtic_mix", ["topography"])
    welsh_pre = _meaning("Ton-", "celtic_mix", ["topography"])
    meaning_db = {"-ton": [oe], "ton": [welsh_bare], "Ton-": [welsh_pre]}
    pool = build_non_position_eligible(
        meaning_db,
        gate=_bare_gate(),
        exclude_tags=frozenset(),
        pack_meaning_dbs=None,
        packs=(),
        culture_attested_usages=frozenset({"ton"}),
        culture_attested_meanings={"ton": frozenset({"old_english"})},
    )
    assert pool == [oe]


def _proportions_data(attested):
    return {
        "usages": {},
        "single_usages": {},
        "structures": [],
        "tag_marginal": {},
        "tag_cooccurrence": {},
        "attested_languages": attested,
    }


def test_load_proportions_frozensets_attested_languages():
    """wyrd-c6o1.3 + aicu: the bundle's ``attested_languages`` keys are bare
    surfaces now (the producer de-dashes identity — D45), so ``load_proportions``
    just frozensets each per-surface language set for the surface-keyed runtime
    filter. The retired dash-variant fold+union scenario can no longer be
    constructed in production (no dashed key reaches this map)."""
    gen = load_proportions(
        _proportions_data(
            {
                "ton": ["old_english", "modern_english"],
                "ham": ["celtic_mix"],
            }
        ),
        {},
        {},
    )
    assert gen.culture_attested_meanings == {
        "ton": frozenset({"old_english", "modern_english"}),
        "ham": frozenset({"celtic_mix"}),
    }


def test_load_proportions_empty_attested_languages_disables_filter():
    """The legacy-bundle fallback: an absent/empty ``attested_languages``
    map collapses to ``None`` (filter disabled), NOT to an empty dict —
    an empty dict would be treated as 'filter active, nothing admitted'
    by downstream ``is not None`` guards."""
    gen = load_proportions(_proportions_data({}), {}, {})
    assert gen.culture_attested_meanings is None
