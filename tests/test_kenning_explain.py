"""Tests for the KenningExplain generator and the multi_result dispatch path.

Behaviour-pin tests use ``swap_bundle`` (conftest.py) to run against
the small ``EXPLAIN_TEST_BUNDLE`` fixture rather than the live
meanings.json. The live bundle's morpheme inventory shifts every
mining session — pinning to a fixture keeps these tests stable
across bundle churn (audit follow-up wyrd-p8ve era).
"""

from __future__ import annotations

import itertools
import math

import pytest

from wyrd.app import create_app
from wyrd.generators.kenning import (
    _MAX_NAME_LENGTH,
    KenningExplain,
    _build_decomposition_result,
    _bundle_era_form,
    _bundle_era_reflex,
    _decomposition_signature,
    _load_meanings,
    _required_name,
    _supplied_words,
)
from wyrd.generators.kenning.generators.kenning_explain import (
    _best_readings,
    _glossless_usages,
)
from wyrd.generators.kenning.generators.kenning_rewind import _apply_meaning
from wyrd.generators.kenning.runtime.decomposition import (
    _decomposition_payload,
    _option_rank,
    _signature_for_payload,
    find_all_splits,
    find_canonical_words,
)
from wyrd.generators.kenning.runtime.meaning import Meaning, load_meanings
from wyrd.generators.kenning.runtime.name import Name


@pytest.fixture
def client():
    return create_app().test_client()


def _stored_signature(words) -> str:
    """The signature the populator would store for this reading."""
    return _signature_for_payload(_decomposition_payload([c for w in words for c in w.word]))


def test_known_compound_decomposes_cleanly(bundle_swapper, explain_test_bundle):
    with bundle_swapper(explain_test_bundle):
        rs = KenningExplain().generate_all({"name": "Bridgewater"}, 0)
    # Cleanest reading should appear first thanks to the unaccounted-first sort.
    assert "Bridge" in rs[0].explanation
    assert "water" in rs[0].explanation
    assert "[" not in rs[0].explanation, "best reading should have no unaccounted"


def test_multi_word_name_decomposes_per_word(bundle_swapper, explain_test_bundle):
    with bundle_swapper(explain_test_bundle):
        rs = KenningExplain().generate_all({"name": "Saint Albans"}, 0)
    # Best reading: "Saint" (saint) + "Albans" (auto-pluralized name).
    top = rs[0]
    assert "Saint" in top.explanation
    assert "Albans" in top.explanation
    assert "[" not in top.explanation


def test_unrecognized_input_still_returns_results():
    # Not all readings will be perfect; explainer still surfaces the partial
    # decompositions with [bracketed] unaccounted fragments.
    rs = KenningExplain().generate_all({"name": "Zzqxk"}, 0)
    assert len(rs) >= 1
    assert "[" in rs[0].explanation


def test_empty_name_raises():
    with pytest.raises(ValueError):
        KenningExplain().generate_all({"name": ""}, 0)


def test_non_string_name_raises_value_error_not_attribute_error():
    """A non-string ``name`` (number, list, object) is as invalid as an empty
    one: it must raise ValueError ("name is required") — which the dispatcher
    maps to 400 — not AttributeError from ``.strip()`` on a non-string, which
    escapes as a 500. Covers the shared ``_required_name`` helper used by every
    name-taking generator (explain, render, creature, rewind)."""
    for bad in (5, ["a", "b"], {"x": 1}, None):
        with pytest.raises(ValueError, match="name is required"):
            KenningExplain().generate_all({"name": bad}, 0)


def test_required_name_strips_valid_and_rejects_non_string():
    assert _required_name({"name": "  Ton By  "}) == "Ton By"
    for bad in (5, ["a"], {"x": 1}, None, "", "   "):
        with pytest.raises(ValueError, match="name is required"):
            _required_name({"name": bad})


@pytest.mark.parametrize("generator", ["kenning-explain", "kenning-rewind"])
@pytest.mark.parametrize("gap", ["\t", "\n", "\u00a0", "  "])
def test_any_internal_whitespace_reads_as_one_space(client, generator, gap):
    """wyrd-btdn: a pasted tab, newline or nbsp raised KeyError in explain and left
    rewind's output unrendered, because Name splits words on " " only."""

    def results(name):
        response = client.post(f"/api/{generator}", json={"name": name, "seed": 1})
        assert response.status_code == 200
        return response.get_json()["results"]

    assert results(f"Saint{gap}Albans") == results("Saint Albans")


def test_components_carry_structured_parts(bundle_swapper, explain_test_bundle):
    with bundle_swapper(explain_test_bundle):
        r = KenningExplain().generate_all({"name": "Bridgewater"}, 0)[0]
    parts = r.components[0]["parts"]
    matched = [p for p in parts if p["type"] == "matched"]
    assert any(p["fragment"].lower() == "bridge" for p in matched)
    bridge = next(p for p in matched if p["fragment"].lower() == "bridge")
    assert "EN" in bridge["roots"]


def test_unaccounted_chunks_are_flagged_in_components(bundle_swapper, explain_test_bundle):
    # 'Aberystwyth' has no entries in the fixture — every char is
    # unaccounted. The test only asserts the unaccounted-flagging
    # codepath, not specific morpheme picks.
    with bundle_swapper(explain_test_bundle):
        r = KenningExplain().generate_all({"name": "Aberystwyth"}, 0)[0]
    flat = [p for word in r.components for p in word["parts"]]
    assert any(p["type"] == "unaccounted" for p in flat)


def test_decompositions_are_sorted_best_first():
    rs = KenningExplain().generate_all({"name": "Westminster"}, 0)
    # First reading should have at most as many [unaccounted] chunks as the last.
    first_unaccounted = rs[0].explanation.count("[")
    last_unaccounted = rs[-1].explanation.count("[")
    assert first_unaccounted <= last_unaccounted


def test_dispatcher_returns_all_decompositions(client):
    """multi_result generators ignore count and return their natural N."""
    resp = client.post("/api/kenning-explain", json={"name": "Bridgewater"})
    assert resp.status_code == 200
    body = resp.get_json()
    # Bridgewater currently produces 3 distinct structural decompositions.
    assert len(body["results"]) >= 2
    assert all(r["result"] == "Bridgewater" for r in body["results"])


def test_dispatcher_ignores_count_for_multi_result(client, bundle_swapper, explain_test_bundle):
    """Even if a client passes count=10, multi_result generators decide.
    Pinned against the fixture so the per-name decomposition count
    stays stable across bundle churn — the live bundle now produces
    25+ Bridgewater readings due to morpheme inventory growth, which
    is correct behaviour but defeats the 'count<10' assertion's
    intent (which is about dispatcher contract, not bundle scale)."""
    with bundle_swapper(explain_test_bundle):
        resp = client.post("/api/kenning-explain", json={"name": "Bridgewater", "count": 10})
    assert resp.status_code == 200
    body = resp.get_json()
    # Output count is determined by the input, not the count param.
    assert len(body["results"]) < 10


def test_empty_name_returns_400(client):
    resp = client.post("/api/kenning-explain", json={"name": ""})
    assert resp.status_code == 400


def test_non_string_name_returns_400_across_name_generators(client):
    """A non-string ``name`` is a 400 bad_params, not a 500, for EVERY
    name-taking generator — the shared ``_required_name`` guard. Pre-fix each
    `(params.get("name") or "").strip()` AttributeError'd into an uncaught 500."""
    for path in ("kenning-explain", "kenning-render", "kenning-creature", "kenning-rewind"):
        for bad in (5, ["a"], {"x": 1}):
            resp = client.post(f"/api/{path}", json={"name": bad})
            assert resp.status_code == 400, (path, bad, resp.status_code)
            assert resp.get_json()["error"] == "bad_params"


def test_manifest_lists_explainer_with_multi_result(client):
    body = client.get("/api/manifest").get_json()
    names = [g["name"] for g in body["generators"]]
    assert "kenning-explain" in names


def test_explainer_combines_senses_for_one_usage(bundle_swapper):
    """When a usage has multiple sense entries, the explanation joins
    them with ' / ' instead of producing N near-duplicate
    decompositions. Uses a 2-subject fixture (``York-`` + multi-sense
    ``-shire``) so the assertion runs against the seed-runtime.db
    default in CI — the top-N-per-culture seed doesn't necessarily
    carry the live bundle's full ``-shire`` polysemy, and we want this
    rendering contract pinned regardless of which L4 is mounted."""
    fixture = {
        "subjects": [
            {
                "meaning": ["York"],
                "modifier_tags": ["name"],
                "modifier_type": None,
                "words": [{"modern_usage": "York-", "old_english": ["eofor"]}],
            },
            {
                "meaning": ["District", "Market shire"],
                "modifier_tags": ["administrative"],
                "modifier_type": "Administrative",
                "words": [{"modern_usage": "-shire", "old_english": ["scīr"]}],
            },
        ],
    }
    with bundle_swapper(fixture):
        rs = KenningExplain().generate_all({"name": "Yorkshire"}, 0)
    text = " ".join(r.explanation for r in rs)
    # Both senses of -shire must appear together inside one slot rather
    # than each spawning its own reading.
    assert "District" in text
    assert "Market" in text


def test_explain_names_the_top_meanings_and_carries_the_rest(bundle_swapper):
    """wyrd-6hbv: three meanings from each of two source words in the text,
    all of them in ``meaning_groups``."""

    def subject(meanings, language, form):
        return {
            "meaning": meanings,
            "modifier_tags": ["habitation"],
            "modifier_type": None,
            "words": [{"modern_usage": "ton", language: [form]}],
        }

    fixture = {
        "subjects": [
            subject(["town", "settlement", "village", "farm"], "old_english", "tūn"),
            subject(["hill"], "old_scandinavian", "tun"),
            subject(["wave"], "celtic_mix", "ton"),
        ],
    }
    with bundle_swapper(fixture):
        first = KenningExplain().generate_all({"name": "Ton"}, 0)[0]
    groups = first.components[0]["parts"][0]["meaning_groups"]
    assert sorted(groups) == [["hill"], ["town", "settlement", "village", "farm"], ["wave"]]
    shown = first.explanation.split('"')[1]
    assert shown == "; ".join(" / ".join(g[:3]) for g in groups[:2])


def test_explain_groups_fall_back_to_derivative_pointers(bundle_swapper):
    """A piece with only pointers still says what its text left out."""
    pointers = [f"plural of {x}" for x in ("a", "b", "c", "d")]
    fixture = {
        "subjects": [
            {
                "meaning": pointers,
                "modifier_tags": [],
                "modifier_type": None,
                "words": [{"modern_usage": "ton", "old_english": ["tun"]}],
            }
        ],
    }
    with bundle_swapper(fixture):
        first = KenningExplain().generate_all({"name": "Ton"}, 0)[0]
    assert first.components[0]["parts"][0]["meaning_groups"] == [pointers]
    assert first.explanation.count("plural of") == 3


# --- wyrd-h8k1: canonical surfacing via bundle projection -----------------


def test_explain_marks_canonical_when_bundle_carries_signature(monkeypatch):
    """When the bundle's canonical_decompositions map carries a
    signature for the input name AND that signature matches one of
    the matcher's emitted readings, the matching reading is flagged
    canonical AND sorted to the top of the results list.

    wyrd-lqlw: stays against the live bundle because the test is
    self-stabilizing — it grabs WHATEVER signature the matcher emits
    for Bridgewater (no specific decomposition pinned) and injects
    that into a monkey-patched canonical map. Drift-resistant by
    construction."""
    # First, decompose without canonical info to find the signature
    # that the bundle would need to carry to mark the 'best' reading.
    rs_baseline = KenningExplain().generate_all({"name": "Bridgewater"}, 0)
    assert len(rs_baseline) >= 1
    # Cleanest reading (rs[0]) has zero unaccounted; pull its
    # signature shape to inject as canonical.
    from wyrd.generators.kenning import _load_canonical_decompositions

    name_obj = Name("Bridgewater")
    meaning_db, _ = _load_meanings()
    name_obj.find_meaning(meaning_db, reduce=False)
    per_word = [name_obj.words[w] for w in ["Bridgewater"]]
    # Find an emitted reading and use its signature.
    target_words = next(itertools.product(*per_word))
    target_sig = _stored_signature(target_words)

    fake_map = {"Bridgewater": {"signature": target_sig, "source": "scholar"}}
    _load_canonical_decompositions.cache_clear()
    monkeypatch.setattr(
        "wyrd.generators.kenning.generators.kenning_explain._load_canonical_decompositions",
        lambda: fake_map,
    )

    rs = KenningExplain().generate_all({"name": "Bridgewater"}, 0)
    canonical_results = [r for r in rs if r.canonical]
    assert len(canonical_results) == 1
    assert canonical_results[0].canonical_source == "scholar"
    # Canonical sorts to the top.
    assert rs[0].canonical is True


def test_explain_marks_canonical_among_homographs(bundle_swapper):
    """With homographs in the matcher, repeats of bal+ly+money fill its cap
    before bally+money appears, so the stored pick could not be marked."""
    subjects = [
        {
            "meaning": [f"{usage} sense {i}"],
            "modifier_tags": ["topography"],
            "modifier_type": "Topographical",
            "words": [{"modern_usage": usage, "old_english": [f"{usage}{i}"]}],
        }
        for usage in ("bal", "ly", "bally", "money")
        for i in range(30)
    ]
    pick = _signature_for_payload([["morpheme", "bally"], ["morpheme", "money"]])
    bundle = {
        "subjects": subjects,
        "canonical_decompositions": {"Ballymoney": {"signature": pick, "source": "scholar"}},
    }
    with bundle_swapper(bundle):
        rs = KenningExplain().generate_all({"name": "Ballymoney"}, 0)
    assert [r.canonical for r in rs].count(True) == 1
    assert rs[0].canonical is True
    # Every sense is still listed, not just the one in the trie.
    assert "bally sense 29" in str(rs[0].components)


@pytest.mark.parametrize(
    ("glossed", "source", "first"),
    [
        ("goon bell", None, ["goon", "bell"]),
        # Half an explanation still beats an unrecognized whole name.
        ("bell", None, ["goon", "bell"]),
        ("goon bell", "tiebreaker", ["goon", "bell"]),
        ("goon bell", "scholar", ["goonbell"]),
        ("goon bell", "scholar-disagreement", ["goonbell"]),
        # No reading says more than the automatic pick, so it keeps the lead.
        ("", "tiebreaker", ["goonbell"]),
    ],
)
def test_explain_leads_with_the_reading_that_has_meanings(bundle_swapper, glossed, source, first):
    usages = ["goon", "bell"] + (["goonbell"] if source or glossed != "bell" else [])
    subjects = [
        {
            "meaning": [f"{usage} sense"] if usage in glossed.split() else [],
            "modifier_tags": [],
            "modifier_type": None,
            "words": [{"modern_usage": usage, "old_english": [usage]}],
        }
        for usage in usages
    ]
    pick = _signature_for_payload([["morpheme", "goonbell"]])
    stored = {"Goonbell": {"signature": pick, "source": source}} if source else {}
    with bundle_swapper({"subjects": subjects, "canonical_decompositions": stored}):
        rs = KenningExplain().generate_all({"name": "Goonbell"}, 0)
    assert [p["fragment"] for p in rs[0].components[0]["parts"]] == first
    assert rs[0].canonical is (source is not None and first == ["goonbell"])


def test_automatic_pick_with_an_unaccounted_piece_loses_the_lead(bundle_swapper):
    subjects = [
        {
            "meaning": [],
            "modifier_tags": [],
            "modifier_type": None,
            "words": [{"modern_usage": usage, "old_english": [usage]}],
        }
        for usage in ("goon", "bell")
    ]
    pick = _signature_for_payload([["morpheme", "goon"], ["unaccounted", "bell"]])
    stored = {"Goonbell": {"signature": pick, "source": "tiebreaker"}}
    with bundle_swapper({"subjects": subjects, "canonical_decompositions": stored}):
        rs = KenningExplain().generate_all({"name": "Goonbell"}, 0)
    assert [p["type"] for p in rs[0].components[0]["parts"]] == ["matched", "matched"]
    assert not any(r.canonical for r in rs)


@pytest.mark.parametrize(
    ("homographs", "blank"),
    [
        # (sense, has a historical root). Any sense that is shown counts...
        ([(None, True), ("marsh", True), (None, True)], False),
        # ...but a modern-only homograph is not shown beside a rooted one.
        ([("thug", False), (None, True)], True),
    ],
)
def test_glossless_usages_match_what_explain_shows(bundle_swapper, homographs, blank):
    subjects = [
        {
            "meaning": [sense] if sense else [],
            "modifier_tags": [],
            "modifier_type": None,
            "words": [
                {"modern_usage": "goon", **({"old_english": [f"goon{i}"]} if rooted else {})}
            ],
        }
        for i, (sense, rooted) in enumerate(homographs)
    ]
    db, _ = load_meanings({"subjects": subjects})
    name = Name("goon")
    find_all_splits(name, db)
    assert _glossless_usages([name.words["goon"]], db) == ({"goon"} if blank else set())
    with bundle_swapper({"subjects": subjects}):
        shown = KenningExplain().generate_all({"name": "goon"}, 0)[0].components[0]["parts"][0]
    assert (shown["meanings"] == []) is blank


def test_explain_no_canonical_when_bundle_lacks_map(monkeypatch):
    """Legacy bundles (list-shape, no canonical_decompositions field)
    should leave every reading with ``canonical=False`` and sort by
    the original heuristic. The full suite already runs on a legacy
    bundle, so this test mirrors the production path while making the
    no-canonical contract explicit."""
    from wyrd.generators.kenning import _load_canonical_decompositions

    _load_canonical_decompositions.cache_clear()
    monkeypatch.setattr(
        "wyrd.generators.kenning.generators.kenning_explain._load_canonical_decompositions",
        lambda: {},
    )

    rs = KenningExplain().generate_all({"name": "Bridgewater"}, 0)
    assert len(rs) >= 1
    assert all(not r.canonical for r in rs)
    assert all(r.canonical_source is None for r in rs)


def test_explain_falls_back_when_canonical_signature_no_match(monkeypatch):
    """When the bundle carries a canonical signature for the input but
    NO matcher reading produces that signature (word_db drift or stale
    bundle), every reading stays uncanonical and the heuristic sort
    applies — graceful no-op rather than promoting the wrong reading."""
    from wyrd.generators.kenning import _load_canonical_decompositions

    fake_map = {
        "Bridgewater": {"signature": "0" * 40, "source": "scholar"},
    }
    _load_canonical_decompositions.cache_clear()
    monkeypatch.setattr(
        "wyrd.generators.kenning.generators.kenning_explain._load_canonical_decompositions",
        lambda: fake_map,
    )

    rs = KenningExplain().generate_all({"name": "Bridgewater"}, 0)
    assert len(rs) >= 1
    assert all(not r.canonical for r in rs)


def test_explain_canonical_surfaces_in_envelope(client, monkeypatch):
    """The API envelope carries the canonical + canonical_source fields
    so the SPA can render the canonical reading distinctly."""
    from wyrd.generators.kenning import _load_canonical_decompositions

    meaning_db, _ = _load_meanings()
    name_obj = Name("Bridgewater")
    name_obj.find_meaning(meaning_db, reduce=False)
    per_word = [name_obj.words[w] for w in ["Bridgewater"]]
    target_words = next(itertools.product(*per_word))
    target_sig = _stored_signature(target_words)

    fake_map = {"Bridgewater": {"signature": target_sig, "source": "scholar"}}
    _load_canonical_decompositions.cache_clear()
    monkeypatch.setattr(
        "wyrd.generators.kenning.generators.kenning_explain._load_canonical_decompositions",
        lambda: fake_map,
    )

    resp = client.post("/api/kenning-explain", json={"name": "Bridgewater"})
    assert resp.status_code == 200
    body = resp.get_json()
    canonical_entries = [r for r in body["results"] if r.get("canonical")]
    assert len(canonical_entries) == 1
    assert canonical_entries[0]["canonical_source"] == "scholar"
    # Non-canonical results carry the field too, defaulting to False/null.
    for r in body["results"]:
        assert "canonical" in r
        assert "canonical_source" in r


def _splits_of(text):
    name = Name(text)
    find_all_splits(name, _load_meanings()[0])
    return [name.words[w] for w in text.split()]


@pytest.mark.parametrize("name", ["Bridgewater", "Saint Mary Bourne", "Ham on Ham"])
def test_best_readings_match_ranking_every_combination(name):
    """wyrd-ctvl: building the list word by word must not change the answer."""
    per_word = _splits_of(name)
    glossless = _glossless_usages(per_word, _load_meanings()[0])
    assert glossless
    ranked = {}
    for words in itertools.product(*per_word):
        chunks = [c for w in words for c in w.word if c != ""]
        sig = _decomposition_signature(words)
        unaccounted = sum(isinstance(c, str) for c in chunks)
        blank = sum(getattr(c, "usage", None) in glossless for c in chunks)
        ranked.setdefault(sig, (unaccounted, blank, len(chunks), sig))
    for limit in (1, 7, 25):
        got = [sig for sig, _ in _best_readings(per_word, glossless, limit, {})]
        assert got == [sig for *_, sig in sorted(ranked.values())[:limit]]


def test_many_words_do_not_multiply_the_work():
    """wyrd-ctvl: ten copies of one word are far too many combinations to list,
    so this only finishes if the readings are never multiplied out."""
    name = " ".join(["Weston"] * 10)
    assert math.prod(len(options) for options in _splits_of(name)) > 10**9
    rs = KenningExplain().generate_all({"name": name}, 0)
    assert len(rs) == 25


@pytest.mark.parametrize("place", [3, -1])
def test_canonical_leads_once_wherever_it_ranks(monkeypatch, place):
    """The stored scholar reading leads, whether it is among the best 25 or
    below them, and is not listed a second time."""
    per_word = _splits_of("Saint Mary")
    db = _load_meanings()[0]
    glossless = _glossless_usages(per_word, db)
    ranked = [words for _, words in _best_readings(per_word, glossless, 10**6, {})]
    assert len(ranked) > 25
    pick = ranked.pop(place)
    monkeypatch.setattr(
        "wyrd.generators.kenning.generators.kenning_explain.find_canonical_words",
        lambda *args: pick,
    )
    monkeypatch.setattr(
        "wyrd.generators.kenning.generators.kenning_explain._load_canonical_decompositions",
        lambda: {"Saint Mary": {"signature": "stored", "source": "scholar"}},
    )
    rs = KenningExplain().generate_all({"name": "Saint Mary"}, 0)
    assert [r.canonical for r in rs] == [True] + [False] * 24
    expected = [_build_decomposition_result("Saint Mary", w, db) for w in [pick, *ranked[:24]]]
    assert [r.components for r in rs] == [r.components for r in expected]


def test_canonical_outside_the_populators_cap_is_still_marked(monkeypatch):
    """The bundle orders tied splits differently from the DB that stored the
    pick, so the pick can fall outside the populator's 64 combinations."""
    name = Name("Saint Mary Bourne")
    per_word = _splits_of(name.name)
    find_all_splits(name, _load_meanings()[0])
    signature = _stored_signature([max(options, key=_option_rank) for options in per_word])
    assert find_canonical_words(name, signature) is None
    monkeypatch.setattr(
        "wyrd.generators.kenning.generators.kenning_explain._load_canonical_decompositions",
        lambda: {name.name: {"signature": signature, "source": "scholar"}},
    )
    rs = KenningExplain().generate_all({"name": name.name}, 0)
    assert [r.canonical for r in rs] == [True] + [False] * 24


@pytest.mark.parametrize(
    ("label", "says"), [("Obscure element", "obscure"), ("River-name", "river name")]
)
@pytest.mark.parametrize("stored_pick", [False, True])
def test_scholar_label_leads_and_the_readings_follow(monkeypatch, label, says, stored_pick):
    """wyrd-h28r: London led with lon + don, though scholars call it obscure."""
    entry = {}
    if stored_pick:
        per_word = _splits_of("Saint Mary")
        glossless = _glossless_usages(per_word, _load_meanings()[0])
        [(_, best)] = _best_readings(per_word, glossless, 1, {})
        entry = {"signature": _stored_signature(best), "source": "tiebreaker"}
    target = "wyrd.generators.kenning.generators.kenning_explain._load_canonical_decompositions"
    monkeypatch.setattr(target, lambda: {"Saint Mary": entry})
    plain = KenningExplain().generate_all({"name": "Saint Mary"}, 0)
    monkeypatch.setattr(target, lambda: {"Saint Mary": {**entry, "scholar_label": label}})
    note, *readings = KenningExplain().generate_all({"name": "Saint Mary"}, 0)
    assert says in note.explanation
    assert (note.result, note.components, note.canonical) == ("Saint Mary", [], False)
    assert readings == plain
    assert plain[0].canonical is stored_pick


def _endings_bundle(**endings):
    pieces = {
        "al": "old",
        "als": "a personal name",
        "bishop": "bishop",
        "west": "west",
        "ton": "town",
        "ston": "stone",
        "ster": "steer",
        "minster": "monastery",
        "baston": "stick",
        "ba": "boar",
        "green": "green",
        "greens": "greens",
        "slade": "valley",
        "lade": "path",
        "quxlade": "",
    }
    return {
        "subjects": [
            {
                "meaning": [gloss] if gloss else [],
                "modifier_tags": [],
                "words": [{"modern_usage": usage}],
            }
            for usage, gloss in pieces.items()
        ],
        "canonical_decompositions": {n: {"scholar_endings": e} for n, e in endings.items()},
    }


def _pieces(result) -> list[str]:
    return [p["fragment"] for w in result.components for p in w["parts"]]


@pytest.mark.parametrize(
    ("name", "endings", "leads"),
    [
        ("Alston", None, ["al", "s", "ton"]),
        ("Alston", ["ston"], ["al", "ston"]),
        ("Bishopston", None, ["bishop", "s", "ton"]),
        ("Bishopston", ["ston"], ["bishop", "ston"]),
        ("Bishopston Green", ["green"], ["bishop", "s", "ton", "green"]),
        ("West Alston", None, ["west", "al", "s", "ton"]),
        ("Alwestton", None, ["al", "west", "ton"]),
        ("Ston", None, ["ston"]),
        ("Baston", None, ["baston"]),
        ("Baston", ["ton"], ["ba", "s", "ton"]),
        ("Westminster", ["ster"], ["west", "minster"]),
        ("Greenslade", None, ["green", "slade"]),
        ("Greenslade", ["lade"], ["green", "s", "lade"]),
        ("Quxlade", ["lade"], ["Qux", "lade"]),
    ],
)
def test_the_end_of_a_name_follows_the_scholars(monkeypatch, bundle_swapper, name, endings, leads):
    """wyrd-lk7s: Alston led with "stone". What scholars say of the name decides;
    failing that, how they nearly always read its ending."""
    monkeypatch.setattr(
        "wyrd.generators.kenning.generators.kenning_explain._load_genitive_prior",
        lambda: {("ston", "ton"): 0.93, ("slade", "lade"): 0.61},
    )
    with bundle_swapper(_endings_bundle(**({name: endings} if endings else {}))):
        rs = KenningExplain().generate_all({"name": name}, 0)
    assumed = not endings and name.endswith("ston") and leads[-1] == "ton"
    assert ("is an assumption" in rs[0].explanation) is assumed
    rs = [r for r in rs if r.components]
    assert _pieces(rs[0]) == leads
    if "s" in leads:
        assert 's "possessive ’s"' in rs[0].explanation


_EXPLAIN = "wyrd.generators.kenning.generators.kenning_explain"


def _explain_with(monkeypatch, bundle_swapper, name, entry=None, prior=None):
    """``name`` explained with one stored entry and the ``ston`` prior."""
    monkeypatch.setattr(
        f"{_EXPLAIN}._load_genitive_prior", lambda: prior or {("ston", "ton"): 0.93}
    )
    with bundle_swapper(_endings_bundle()):
        monkeypatch.setattr(
            f"{_EXPLAIN}._load_canonical_decompositions", lambda: {name: entry} if entry else {}
        )
        rs = KenningExplain().generate_all({"name": name}, 0)
    return [r for r in rs if "is an assumption" not in r.explanation]


def _stored_split(name, *pieces):
    """The signature stored for ``name`` split into each word's ``pieces``."""
    split = Name(name)
    find_all_splits(split, load_meanings(_endings_bundle())[0])
    return _stored_signature(
        next(
            w
            for w in split.words[word]
            if [getattr(c, "usage", c) for c in w.word if c != ""] == list(parts)
        )
        for word, parts in zip(name.split(), pieces, strict=True)
    )


def test_a_name_read_two_ways_gets_a_note_and_both_readings(monkeypatch, bundle_swapper):
    entry = {"scholar_endings": ["ston", "ton"]}
    note, *readings = _explain_with(monkeypatch, bundle_swapper, "Alston", entry)
    assert "in two ways, “ston” (stone) and “ton” (town), often" in note.explanation
    assert [_pieces(r)[-1] for r in readings[:2]] == ["ton", "ston"]


def test_the_long_spellings_are_glossed_too(monkeypatch, bundle_swapper):
    entry = {"scholar_endings": ["stone", "tone"]}
    note, *_ = _explain_with(monkeypatch, bundle_swapper, "Alston", entry)
    assert "“stone” (stone) and “tone” (town)" in note.explanation


def test_an_obscure_name_in_ston_keeps_its_own_note(monkeypatch, bundle_swapper):
    entry = {"scholar_label": "Obscure element"}
    note, reading, *_ = _explain_with(monkeypatch, bundle_swapper, "Alston", entry)
    assert "obscure" in note.explanation
    assert _pieces(reading) == ["al", "s", "ton"]


def test_an_ending_no_reading_has_changes_nothing(monkeypatch, bundle_swapper):
    entry = {"scholar_endings": ["ton", "zton"]}
    note, *readings = _explain_with(monkeypatch, bundle_swapper, "Alston", entry)
    assert "“ton” (town) and “zton”, often" in note.explanation
    assert readings == _explain_with(monkeypatch, bundle_swapper, "Alston")


def test_every_word_of_a_name_counts_its_unlikely_ending(monkeypatch, bundle_swapper):
    lead = _explain_with(monkeypatch, bundle_swapper, "Alston Bishopston")[0]
    assert _pieces(lead) == ["al", "s", "ton", "bishop", "s", "ton"]


def test_the_scholars_ending_is_only_for_the_last_word(monkeypatch, bundle_swapper):
    entry = {"scholar_endings": ["ston"]}
    lead = _explain_with(monkeypatch, bundle_swapper, "Alston Bishopston", entry)[0]
    assert _pieces(lead) == ["al", "s", "ton", "bishop", "ston"]


def test_an_s_that_starts_a_word_is_not_a_possessive(monkeypatch, bundle_swapper):
    readings = _explain_with(monkeypatch, bundle_swapper, "ston")
    assert ["s", "ton"] in [_pieces(r) for r in readings]
    assert not any("possessive" in r.explanation for r in readings)


def test_an_automatic_pick_yields_to_the_likelier_ending(monkeypatch, bundle_swapper):
    signature = _stored_split("Alston", ["al", "ston"])
    for source, leads in (("tiebreaker", "ton"), ("scholar", "ston")):
        entry = {"signature": signature, "source": source}
        lead = _explain_with(monkeypatch, bundle_swapper, "Alston", entry)[0]
        assert (_pieces(lead)[-1], lead.canonical) == (leads, source == "scholar")


def test_an_unlikely_ending_inside_a_stored_pick_counts(monkeypatch, bundle_swapper):
    signature = _stored_split("Alston Green", ["al", "ston"], ["green"])
    entry = {"signature": signature, "source": "tiebreaker"}
    lead = _explain_with(monkeypatch, bundle_swapper, "Alston Green", entry)[0]
    assert (_pieces(lead), lead.canonical) == (["al", "s", "ton", "green"], False)


def test_a_scholars_pick_leads_whatever_its_namesakes_are(monkeypatch, bundle_swapper):
    entry = {
        "signature": _stored_split("Alston", ["al", "ston"]),
        "source": "scholar",
        "scholar_endings": ["ston", "ton"],
    }
    _, first, second, *_ = _explain_with(monkeypatch, bundle_swapper, "Alston", entry)
    assert (_pieces(first)[-1], first.canonical) == ("ston", True)
    assert _pieces(second)[-1] == "ton"


def test_a_stored_pick_with_a_possessive_shows_once(monkeypatch, bundle_swapper):
    entry = {"signature": _stored_split("Alston", ["al", "s", "ton"]), "source": "scholar"}
    rs = _explain_with(monkeypatch, bundle_swapper, "Alston", entry)
    assert (_pieces(rs[0]), rs[0].canonical) == (["al", "s", "ton"], True)
    assert [_pieces(r) for r in rs].count(["al", "s", "ton"]) == 1


@pytest.mark.parametrize(
    "generator", ["kenning-explain", "kenning-render", "kenning-creature", "kenning-rewind"]
)
def test_overlong_name_is_a_400(client, generator):
    """wyrd-ctvl: one very long word exhausts the matcher's memory."""
    resp = client.post(f"/api/{generator}", json={"name": "a" * (_MAX_NAME_LENGTH + 1)})
    assert resp.status_code == 400
    assert "too long" in resp.get_json()["detail"]


_AT_LIMIT = [[{"usage": "-ton"}] * _MAX_NAME_LENGTH]


@pytest.mark.parametrize("generator", ["kenning-rewind", "kenning-regenerate-morpheme"])
@pytest.mark.parametrize(
    ("words", "says"),
    [
        ([*_AT_LIMIT, [{"usage": "-ton"}]], "too many"),
        ([[]] * (_MAX_NAME_LENGTH + 1), "too many"),
        ([[{"usage": "a" * (_MAX_NAME_LENGTH + 1)}]], "too long"),
        ([[{"usage": 5}]], "must be a string"),
        ([5], "list of morpheme lists"),
        (5, "list of morpheme lists"),
    ],
)
def test_bad_words_are_a_400(client, generator, words, says):
    """wyrd-ycge: 20,000 morphemes took regenerate 24 s and 1.2 GB."""
    target = {"name": "Stanton", "word_index": 0, "morpheme_index": 0}
    resp = client.post(f"/api/{generator}", json={**target, "words": words})
    assert resp.status_code == 400
    assert says in resp.get_json()["detail"]


def test_words_at_the_limit_are_accepted():
    assert _supplied_words({"words": _AT_LIMIT}) == _AT_LIMIT
    longest = [[{"usage": "a" * _MAX_NAME_LENGTH}]]
    assert _supplied_words({"words": longest}) == longest


def test_rewind_skips_words_entries_without_a_usage(client):
    words = [[{"usage": "-ton"}, {"usage": None}, {}, None]]
    resp = client.post("/api/kenning-rewind", json={"name": "Stanton", "words": words})
    assert resp.status_code == 200


def test_name_limit_counts_collapsed_whitespace():
    at_limit = "a " * (_MAX_NAME_LENGTH // 2 - 1) + "aa"
    assert len(at_limit) == _MAX_NAME_LENGTH
    assert _required_name({"name": at_limit.replace(" ", " \t ")}) == at_limit
    with pytest.raises(ValueError, match="too long"):
        _required_name({"name": at_limit + "a"})


def test_longest_real_name_is_accepted(client):
    name = "Llanfairpwllgwyngyllgogerychwyrndrobwyllllantysiliogogogoch"
    resp = client.post("/api/kenning-explain", json={"name": name})
    assert resp.status_code == 200


@pytest.mark.parametrize(
    ("usage", "forms", "expected"),
    [
        ("green", {"ghrēēhn": "phonology-rule:v1", "grēne": "cluster"}, "grēne"),
        ("lea", {"leagum": "phonology-rule:v1"}, "leagum"),
        ("north", {"*norþ": "cluster", "norþ": "cluster"}, "norþ"),
        ("wold", {"*cēlweald": "cluster"}, "cēlweald"),
        ("wold", {"*wold": "cluster", "weald": "cluster"}, "weald"),
        ("wold", {"*wold": "cluster", "weald": "phonology-rule:v1"}, "wold"),
        ("green", {"grœ\u0304ne": "cluster"}, "grœ\u0304ne"),
        ("holm", {"ḥolm": "cluster"}, "ḥolm"),
        ("hay", {"o' Hæg-tūn wīc": "cluster"}, "o' Hæg-tūn wīc"),
        ("ton", {"misteltān": "cluster", "tān": "cluster"}, "tān"),
        ("-Dún", {"dan": "cluster", "dūn": "cluster"}, "dūn"),
        ("haw", {"(ge)hæg": "cluster"}, "hæg"),
        ("flood", {"ᚠᛚᚩᛞᚢ": "cluster", "del, dele": "cluster"}, "flood"),
        ("ville", {}, "ville"),
    ],
)
def test_rewind_picks_a_readable_recorded_form(usage, forms, expected):
    """wyrd-k2gn: rewind took the alphabetically first form, marks and all."""
    meaning = Meaning(usage, [], [], {}, era_reflexes={"old-english": sorted(forms.items())})
    assert _bundle_era_form(meaning, _bundle_era_reflex(meaning, "old-english")) == expected
    assert _bundle_era_reflex(meaning, None) is None
    assert _bundle_era_form(meaning, None) == usage.replace("-", "")


def test_rewind_names_the_grid_cell_it_chose():
    """The cell keeps the marks the shown form leaves out."""
    reflexes = {
        "old-english": [("(ge)hæg", "cluster")],
        "modern-english": [("hawe", "cluster")],
    }
    meaning = Meaning("haw", [], [], {}, era_reflexes=reflexes)
    for language, form, cell in (
        ("old-english", "hæg", "old-english:(ge)hæg"),
        ("middle-english", "haw", None),
        ("modern-english", "haw", None),
    ):
        shown = []
        _apply_meaning(meaning, language, shown)
        assert (shown[0]["form"], shown[0].get("cell_id")) == (form, cell)
