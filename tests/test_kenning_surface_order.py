"""Element order in the modern name (wyrd-z3me, wyrd-lp96)."""

from __future__ import annotations

from pathlib import Path

import pytest

from wyrd.generators.kenning.lexicon import LexiconDB, init_schema
from wyrd.generators.kenning.lexicon.sql.queries.reflex import ELEMENT_SLOTS
from wyrd.generators.kenning.lexicon.surface_order import derive_surface_order, is_reversed
from wyrd.generators.kenning.runtime.decomposition import _scholar_form_sequences


@pytest.fixture
def db(tmp_path: Path):
    path = tmp_path / "lexicon.db"
    init_schema(path)
    with LexiconDB(path) as handle:
        handle.upsert_source(id="kepn", title="KEPN")
        handle.upsert_source(id="book", title="Book")
        yield handle


def _breakdown(db: LexiconDB, name: str, forms: list[str], *, source: str, start: int) -> int:
    toponym = db.conn.execute("INSERT INTO toponym (modern_name) VALUES (?)", (name,)).lastrowid
    etymology = db.conn.execute(
        "INSERT INTO toponym_etymology (toponym_id, source_id) VALUES (?, ?)", (toponym, source)
    ).lastrowid
    for i, form in enumerate(forms, start):
        db.conn.execute(
            "INSERT INTO toponym_etymology_element (toponym_etymology_id, ordinal, etymon_id) "
            "VALUES (?, ?, ?)",
            (etymology, i, db.upsert_etymon(form, "old-english")),
        )
    db.commit()
    return toponym


def _slots(db: LexiconDB) -> dict[str, int]:
    return {
        r["canonical_form"]: r["slot"]
        for r in db.conn.execute(
            f"SELECT e.canonical_form, s.slot FROM ({ELEMENT_SLOTS}) s "
            "JOIN etymon e ON e.id = s.etymon_id"
        )
    }


@pytest.mark.parametrize(
    "first, second, trust_stored, expected",
    [
        ({"brad"}, {"ford"}, False, False),
        ({"ford"}, {"brad"}, False, True),
        ({"ford"}, {"xyz"}, False, True),  # one end is enough for a mixed-order source
        ({"ford"}, {"xyz"}, True, None),  # but not to overrule a source we trust
        ({"ford"}, {"brad"}, True, True),
        ({"xyz"}, {"qqq"}, False, None),
        ({"bradford"}, {"xyz"}, False, False),  # a whole-name spelling is only a prefix
    ],
)
def test_is_reversed(first, second, trust_stored, expected) -> None:
    assert is_reversed("Bradford", first, second, trust_stored=trust_stored) is expected


def test_reversed_kepn_breakdown_is_read_in_name_order(db: LexiconDB) -> None:
    toponym = _breakdown(db, "Bradford", ["ford", "brad"], source="kepn", start=1)
    assert _slots(db) == {}  # unknown order: left out rather than guessed

    counts = derive_surface_order(db, apply=True)

    assert counts == {"scanned": 1, "in_order": 0, "reversed": 1, "unclear": 0}
    assert _slots(db) == {"brad": 0, "ford": 1}
    assert [form for _, form in _scholar_form_sequences(db, toponym)[0]] == ["brad", "ford"]
    stored = db.conn.execute(
        "SELECT e.canonical_form FROM toponym_etymology_element tee "
        "JOIN etymon e ON e.id = tee.etymon_id ORDER BY tee.ordinal"
    )
    assert [r[0] for r in stored] == ["ford", "brad"]  # the scholar's order is untouched


def test_dry_run_writes_nothing(db: LexiconDB) -> None:
    _breakdown(db, "Bradford", ["ford", "brad"], source="kepn", start=1)
    assert derive_surface_order(db)["reversed"] == 1
    assert _slots(db) == {}


def test_rerun_clears_a_stale_order(db: LexiconDB) -> None:
    toponym = _breakdown(db, "Bradford", ["ford", "brad"], source="kepn", start=1)
    derive_surface_order(db, apply=True)
    db.conn.execute("UPDATE toponym SET modern_name = 'Zzyzx' WHERE id = ?", (toponym,))
    assert derive_surface_order(db, apply=True)["unclear"] == 1
    assert _slots(db) == {}


@pytest.mark.parametrize("start", [0, 1])
def test_slots_do_not_depend_on_where_numbering_starts(db: LexiconDB, start: int) -> None:
    _breakdown(db, "Edwardington", ["edward", "ing", "ton"], source="book", start=start)
    assert _slots(db) == {"edward": 0, "ing": 1, "ton": 2}


def test_unordered_kepn_breakdowns_are_left_out_but_single_elements_stay(db: LexiconDB) -> None:
    _breakdown(db, "Edwardington", ["ton", "ing", "edward"], source="kepn", start=1)
    _breakdown(db, "Ash", ["ash"], source="kepn", start=1)
    derive_surface_order(db, apply=True)
    assert _slots(db) == {"ash": 0}
