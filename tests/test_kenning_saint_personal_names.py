"""Round-trip tests for the saint / personal-name sidecar (wyrd-z5s8).

Pre-fix, OE personal names that appear in English toponyms surfaced
with empty meaning + empty language attribution. Concretely: 'Gileston'
decomposed as 'Gil + e + ston' picking Welsh ``gil`` 'splendid' over
the actual Saint Giles, because the matcher had no Giles morpheme to
prefer.

wyrd-z5s8 fixes this by synthesizing Meaning entries from a curated
list of toponym-relevant saint / personal names (mirrors the
wyrd-8s71 Norman manorial sidecar). Each entry emits both pre-position
(``Giles-``, matches compound prefix in 'Gileston') and post-position
(``Giles``, matches dedication suffix in 'St Giles' / 'Bury St
Edmunds') variants so the saint surfaces at both ends of toponym
compounds. The synthesized subjects carry ``personal-name``, ``saint``,
``religious`` tags so the explainer can render the provenance, plus
``modifier_type='Religious'`` to fit the existing taxonomy.

These tests pin:
- the saint list loads from JSON;
- the synthesized subjects land in the runtime meaning_db keyed by
  both ``Giles-`` (pre) and ``Giles`` (post) for each entry;
- KenningExplain decomposes 'Gileston' picking the saint Giles
  morpheme (vs Welsh ``Gil`` pre-fix);
- the saint's gloss surfaces (the explainer no longer ships empty
  meaning for these morphemes).
"""

from __future__ import annotations

import copy
import random

import pytest

from wyrd.generators.kenning import (
    Kenning,
    KenningRegenerateMorpheme,
    _load_culture,
    _load_meanings,
    _load_saint_personal_names,
    _saint_personal_name_subjects,
    available_tags,
)
from wyrd.generators.kenning.errors import EmptyEligiblePool
from wyrd.generators.kenning.generators.kenning_regenerate import NoEligibleReplacementError
from wyrd.generators.kenning.runtime.meaning import Meaning
from wyrd.generators.kenning.runtime.proportions import NameGenerator, NewName, _with_saint_names
from wyrd.generators.kenning.runtime.trie_matcher import (
    build_morpheme_trie,
    canonical_decomposition,
)


def _clear_saint_caches() -> None:
    """Reset both LRU caches the saint sidecar feeds into so test
    order doesn't affect outcomes. The saint loader is independent of
    ``_coupled_cache_clear`` (which fans out across bundle siblings
    but not sidecars), so each saint-specific test needs its own
    clear."""
    _load_meanings.cache_clear()
    _load_saint_personal_names.cache_clear()


def test_saint_personal_names_list_loads_from_json() -> None:
    """The curated JSON sidecar at
    ``data/saint_personal_names.json`` loads as a tuple of entries
    each carrying name / language_field / gloss. Catches a regression
    that breaks the JSON shape or the package-resource lookup."""
    _clear_saint_caches()
    saints = _load_saint_personal_names()
    assert len(saints) > 0
    for entry in saints:
        assert "name" in entry
        assert "language_field" in entry
        assert "gloss" in entry
        # Language field must be a real bundle slot; the synthesis
        # uses it as a dict key in the word entry so a typo would
        # silently land forms in an unexpected sibling.
        assert entry["language_field"] in {"old_english", "old_french"}, (
            f"saint {entry['name']!r} has unsupported language_field "
            f"{entry['language_field']!r}; extend the test if a new bundle slot is intended"
        )


def test_saint_subjects_emit_pre_and_post_variants() -> None:
    """Each saint entry produces TWO synthesized subjects — pre-
    position (Giles-) for compound-prefix matches and post-position
    (Giles) for dedication-suffix matches. Total subjects = 2 ×
    number of entries."""
    _clear_saint_caches()
    saints = _load_saint_personal_names()
    subjects = _saint_personal_name_subjects()
    assert len(subjects) == 2 * len(saints), (
        f"expected 2 subjects per saint (pre + post); got {len(subjects)} for {len(saints)} saints"
    )
    # Spot-check the Giles pair shape:
    giles_subjects = [s for s in subjects if s["words"][0]["modern_usage"] in ("Giles-", "Giles")]
    assert len(giles_subjects) == 2
    pre = next(s for s in giles_subjects if s["words"][0]["modern_usage"] == "Giles-")
    post = next(s for s in giles_subjects if s["words"][0]["modern_usage"] == "Giles")
    assert pre["modifier_type"] == "Religious"
    assert "personal-name" in pre["modifier_tags"]
    assert "saint" in pre["modifier_tags"]
    assert "religious" in pre["modifier_tags"]
    assert pre["meaning"] == post["meaning"]  # same gloss, both variants


def test_saint_subjects_land_in_runtime_meaning_db() -> None:
    """Each saint surfaces in the runtime meaning_db at both its pre
    (``Giles-``) and post (``Giles``) keys. Catches a regression that
    breaks the synthesis or the _load_meanings extension call site."""
    _clear_saint_caches()
    word_db, tag_db = _load_meanings()
    saints = _load_saint_personal_names()
    for entry in saints:
        token = entry["name"]
        assert f"{token}-" in word_db, (
            f"saint {entry['name']!r} pre-key {token + '-'!r} missing from meaning_db"
        )
        assert token in word_db, (
            f"saint {entry['name']!r} post-key {token!r} missing from meaning_db"
        )
    # The personal-name / saint tags index the curated cohort so the
    # SPA can filter morphemes by tag.
    assert "saint" in tag_db
    assert "personal-name" in tag_db


def test_explainer_decomposes_gileston_picking_saint_giles() -> None:
    """The user-reported regression: 'Gileston' should decompose as
    Giles- + -ton with the saint Giles morpheme surfacing its gloss,
    not as Welsh 'Gil-' + 'e' + '-ston' which picked the wrong sense."""
    _clear_saint_caches()
    mdb, _ = _load_meanings()
    trie = build_morpheme_trie(mdb)
    decomp = canonical_decomposition("Gileston", trie)
    usages = [getattr(e, "usage", e) for e in decomp]
    # Best parse must surface Giles- as the first morpheme (5 chars
    # beats the pre-fix Welsh Gil- 3-char match).
    assert "Giles-" in usages, f"Gileston should decompose with Giles- morpheme; got {usages!r}"
    # And the Giles morpheme carries the saint provenance, not empty.
    giles_morpheme = next(e for e in decomp if getattr(e, "usage", None) == "Giles-")
    assert giles_morpheme.meanings, (
        f"Giles- morpheme must have non-empty meaning; got {giles_morpheme.meanings!r}"
    )
    assert "Saint Giles" in giles_morpheme.meanings[0]
    assert "saint" in giles_morpheme.tags
    assert "personal-name" in giles_morpheme.tags


def test_explainer_decomposes_dedication_suffix_picking_saint_giles() -> None:
    """wyrd-z5s8 round 1 (test-coverage P2): the post-position
    synthesis branch needs an end-to-end pin alongside Gileston's
    pre-position pin. Fixture: 'StokeGiles' (a single-token form
    mirroring 'Stoke St Giles' minus the particle) where 'Giles'
    surfaces at word-END via the post variant."""
    _clear_saint_caches()
    mdb, _ = _load_meanings()
    trie = build_morpheme_trie(mdb)
    decomp = canonical_decomposition("StokeGiles", trie)
    usages = [getattr(e, "usage", e) for e in decomp]
    # wyrd-eyjk/D40: the raw decomposition carries each morpheme's STORED
    # variant (here ``Giles-``); position is DERIVED from the span, never read
    # off the variant. StokeGiles → [stoke, giles] with giles word-FINAL, so
    # its derived position is post (it would be recorded/rendered as ``-giles``)
    # regardless of which dash-variant the matcher fetched. Assert the giles
    # morpheme is present by SURFACE and is the word-final element.
    surfaces = [u.replace("-", "").lower() if isinstance(u, str) else u for u in usages]
    assert "giles" in surfaces, f"StokeGiles should decompose with a giles morpheme; got {usages!r}"
    assert surfaces[-1] == "giles", (
        f"giles must be the word-final (post-position) morpheme; got {usages!r}"
    )
    giles_morpheme = decomp[-1]
    # A decomposition regression that left `giles` unmatched would make the
    # word-final element a raw string fragment — assert it's a matched Meaning
    # so that fails cleanly here rather than AttributeError-ing on `.meanings`.
    assert isinstance(giles_morpheme, Meaning), (
        f"word-final giles must be a matched morpheme, not an unmatched fragment; got {usages!r}"
    )
    assert giles_morpheme.meanings
    assert "Saint Giles" in giles_morpheme.meanings[0]


def test_personal_name_tag_excluded_from_user_facing_tag_dropdown() -> None:
    """wyrd-z5s8 round 1 (code-reviewer P2): the synthesized saint
    subjects carry ``personal-name``, ``saint``, ``religious`` tags.
    ``saint`` was already in ``_INTERNAL_TAGS`` from prior work, but
    ``personal-name`` is new and needs explicit exclusion from
    ``available_tags()`` so the SPA's tag-filter dropdown doesn't
    surface it as a user-pickable theme."""
    _clear_saint_caches()
    tags = available_tags()
    assert "personal-name" not in tags, (
        "'personal-name' is an internal cohort tag and must not leak into the user-facing dropdown"
    )
    assert "saint" not in tags, "'saint' must remain internal-tag (prior contract)"


def test_synthesized_saint_meaning_does_not_break_kenning_generate() -> None:
    """wyrd-z5s8 round 1 (test-coverage P3, but elevated because the
    leak risk is genuine): the bundle now contains entries tagged
    'saint' / 'personal-name' / 'religious' on English-culture
    morphemes via the synthesized subjects. High-frequency tokens
    like John / Mary / Peter / Thomas could plausibly leak into base
    name generation if a future refactor lets synthesized subjects
    flow into the standard pool. Pin so the leak surfaces as a test
    failure rather than user-visible output like 'John-tun' or
    'Mary-stead' as a base name.

    Three knob configurations mirror the parallel manorial leak test:
    default, novelty=1.0, cohesion=1.0."""
    gen = Kenning()
    _clear_saint_caches()
    saints = _load_saint_personal_names()
    saint_tokens = {entry["name"] for entry in saints}
    knob_configs = [
        {"culture": "english"},
        {"culture": "english", "novelty": 1.0},
        {"culture": "english", "cohesion": 1.0},
    ]
    for config in knob_configs:
        for s in range(20):
            result = gen.generate(config, seed=s)
            # Split on whitespace AND hyphen so a leak into a compound
            # ('John-tun' / 'Mary-stead') surfaces — splitting only on
            # whitespace would make 'John not in [\"John-tun\"]' pass
            # because the string-membership check compares whole tokens.
            words = result.result.replace("-", " ").split()
            usages = [c["usage"] for c in result.components]
            dedications = {
                b for a, b in zip(usages, usages[1:], strict=False) if a.lower() == "saint"
            }
            for token in saint_tokens - dedications:
                assert token not in words, (
                    f"config={config} seed={s}: base name {result.result!r} "
                    f"unexpectedly contains saint token {token!r}; synthesized "
                    f"subjects may be leaking into the standard generation pool"
                )


def test_saint_morphemes_use_correct_language_field() -> None:
    """Anglo-Saxon saints (Botolph, Cuthbert, Edmund) land in
    ``old_english``; Norman-introduced / Latin saints (Giles, John,
    Mary) land in ``old_french``. Pin the bucket so future curated
    additions can't silently land in the wrong language slot."""
    _clear_saint_caches()
    mdb, _ = _load_meanings()
    # Spot-check one OE and one OF.
    botolph_post = [m for m in mdb["Botolph"] if "saint" in m.tags]
    assert botolph_post, "Botolph saint Meaning missing"
    assert "old_english" in botolph_post[0].sources, (
        f"Botolph should source from old_english; got {list(botolph_post[0].sources)!r}"
    )
    giles_post = [m for m in mdb["Giles"] if "saint" in m.tags]
    assert giles_post, "Giles saint Meaning missing"
    assert "old_french" in giles_post[0].sources, (
        f"Giles should source from old_french; got {list(giles_post[0].sources)!r}"
    )


# --- wyrd-3vim: the name after ``Saint`` is a saint's ---

_S = (("bare", "saint", "single"),)
_N = (("bare", "name", "single"),)
_WORD = (("bare", "single"),)
_COMPOUND = (("pre",), ("post",))


@pytest.mark.parametrize(
    ("struct", "expected"),
    [
        ((_S, _WORD), (_S, _N)),
        ((_S, _COMPOUND, _WORD), (_S, _N, _WORD)),
        ((_COMPOUND, _S), (_COMPOUND, _S, _N)),
        ((_COMPOUND, _WORD), (_COMPOUND, _WORD)),
        ((((("pre", "saint"), ("post",))), _WORD), ((("pre", "saint"), ("post",)), _WORD)),
    ],
)
def test_one_lone_name_follows_each_saint(struct, expected) -> None:
    assert _with_saint_names(struct) == expected


@pytest.fixture
def saint_generator():
    """The english generator, cut down to ``Saint`` structures of a few shapes."""
    gen, _ = _load_culture("english")
    cut = copy.copy(gen)
    cut.structs = {
        _with_saint_names(s): 1 for s in ((_S, _COMPOUND), (_COMPOUND, _S), (_S, _WORD, _WORD))
    }
    return cut


def _names(generator, monkeypatch, seeds, **params):
    monkeypatch.setattr(
        "wyrd.generators.kenning.generators.kenning._load_culture", lambda _: (generator, None)
    )
    params = {"culture": "english", "era": "present-day", **params}
    return [Kenning().generate(params, seed=s).result.split() for s in range(seeds)]


def test_saint_is_followed_by_a_saints_name(saint_generator, monkeypatch) -> None:
    saints = {entry["name"] for entry in _load_saint_personal_names()}
    names = _names(saint_generator, monkeypatch, 30)
    after = [words[words.index("Saint") + 1] for words in names]
    assert set(after) <= saints
    assert len(set(after)) > 3


def test_a_required_tag_survives_the_saints_name() -> None:
    gen, _ = _load_culture("english")
    water = Meaning("mere", ["water"], [], {})
    kwargs = {"novelty": 0, "exclude_tags": frozenset(), "required_tags": frozenset({"water"})}
    rng = random.Random(0)
    assert gen._name_saints(rng, (_S, _N), [None, water], **kwargs) == []
    assert gen._name_saints(rng, (_S, _N, _WORD), [None, None, water], **kwargs)[2] is water


def test_no_saint_when_their_tag_is_excluded(monkeypatch) -> None:
    gen, _ = _load_culture("english")
    assert gen.saint_pool(novelty=0, exclude_tags=frozenset({"personal-name"})) == []
    rng = random.Random(0)
    picked = [None, None]
    kwargs = {"novelty": 0, "exclude_tags": frozenset({"saint"}), "required_tags": frozenset()}
    assert gen._name_saints(rng, (_S, _N), picked, **kwargs) == []
    assert gen._name_saints(rng, (_WORD, _N), picked, **kwargs) is picked
    assert gen._name_saints(rng, (_S, _N), [], **{**kwargs, "exclude_tags": frozenset()}) == []
    bare = copy.copy(gen)
    bare.saint_names = []
    assert bare._name_saints(rng, (_S, _N), picked, **kwargs) is picked


def test_a_requested_tag_is_never_lost_to_a_saint(saint_generator, monkeypatch) -> None:
    saint_generator.structs = {(_S, _N): 1}
    with pytest.raises(EmptyEligiblePool):
        _names(saint_generator, monkeypatch, 1, tags=["descriptive"])


def test_common_dedications_are_likelier() -> None:
    gen, _ = _load_culture("english")
    weights = {m.usage: w for m, w in gen.saint_pool(novelty=0, exclude_tags=frozenset())}
    assert weights["Mary"] > 5 * weights["Bede"]
    assert not any("-" in usage for usage in weights)
    flat = {w for _, w in gen.saint_pool(novelty=1, exclude_tags=frozenset())}
    assert max(flat) == pytest.approx(min(flat))


def test_rerolling_a_saints_name_gives_another_saint() -> None:
    saints = {entry["name"] for entry in _load_saint_personal_names()} - {"Mary"}
    words = [[{"usage": "Saint"}], [{"usage": "Mary"}]]
    for seed in range(10):
        params = {"culture": "english", "words": words, "word_index": 1, "morpheme_index": 0}
        [result] = KenningRegenerateMorpheme().generate_all(params, seed)
        assert result.morphemes_by_word[1][0]["usage"] in saints


@pytest.fixture
def saint_pool_calls(monkeypatch):
    calls = []
    real = NameGenerator.saint_pool

    def spy(self, **kwargs):
        calls.append(kwargs)
        return real(self, **kwargs)

    monkeypatch.setattr(NameGenerator, "saint_pool", spy)
    return calls


def _reroll(words, word_index, **params):
    words = [[{"usage": u} for u in word] for word in words]
    params = {"culture": "english", "words": words, "word_index": word_index, **params}
    return KenningRegenerateMorpheme().generate_all({"morpheme_index": 0, **params}, 0)


@pytest.mark.parametrize(
    ("words", "word_index"),
    [
        ([["Green"], ["Saint"]], 0),
        ([["Saint"], ["al-", "-ton"]], 1),
        ([["Saint", "-ton"], ["Green"]], 1),
    ],
)
def test_only_a_lone_word_after_saint_rerolls_to_a_saint(saint_pool_calls, words, word_index):
    assert _reroll(words, word_index)
    assert saint_pool_calls == []


def test_rerolling_a_saint_keeps_the_request(saint_pool_calls) -> None:
    with pytest.raises(NoEligibleReplacementError):
        _reroll([["Saint"], ["Mary"]], 1, tags=["descriptive"], novelty=0.5)
    [call] = saint_pool_calls
    assert (call["novelty"], call["require_tags"]) == (0.5, {"descriptive"})
    assert call["exclude_tags"]


def test_rerolling_works_where_no_saints_are_known(monkeypatch) -> None:
    gen, inflections = _load_culture("english")
    bare = copy.copy(gen)
    bare.saint_names = []
    monkeypatch.setattr(
        "wyrd.generators.kenning.generators.kenning_regenerate._load_culture",
        lambda _: (bare, inflections),
    )
    assert _reroll([["Saint"], ["Mary"]], 1)


def test_a_repeated_saint_is_not_swapped_for_an_ordinary_word() -> None:
    meaning_db = _load_culture("english")[0].meaning_db
    words = [["Thomas"], ["Saint"], ["Thomas"]]
    assert str(NewName((_WORD, _S, _N), meaning_db, words)) == "Thomas Saint Thomas"
    assert str(NewName((_WORD, _WORD, _WORD), meaning_db, words)) != "Thomas Saint Thomas"


def test_novelty_reaches_the_saints_name(saint_generator, monkeypatch, saint_pool_calls) -> None:
    _names(saint_generator, monkeypatch, 1, novelty=0.5)
    assert {call["novelty"] for call in saint_pool_calls} == {0.5}
