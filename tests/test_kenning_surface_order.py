"""Element order in the modern name (wyrd-z3me, wyrd-lp96)."""

from __future__ import annotations

from pathlib import Path

import pytest
from alembic.command import upgrade
from click.testing import CliRunner

from wyrd.generators.kenning.cli import cli as kenning_cli
from wyrd.generators.kenning.enrichment import format_enrichment_run, run_full_enrichment
from wyrd.generators.kenning.lexicon import LexiconDB, init_schema
from wyrd.generators.kenning.lexicon.empirical_priors import extract_priors
from wyrd.generators.kenning.lexicon.sql import alembic_config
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
        ({"xyz"}, {"ord", "bradfzz"}, False, False),  # a 3-letter suffix beats a 5-letter prefix
        ({"bxx"}, {"xyz"}, False, None),  # one shared letter is not a match
        ({"xyz"}, {"radford"}, False, None),  # leaves one letter for the other element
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


@pytest.mark.parametrize(
    "name, forms, source, expected",
    [
        ("Bradford", ["ford", "xyz"], "book", "unclear"),  # one end can't overrule a book
        ("Bradford", ["ford", "xyz"], "kepn", "reversed"),
        ("Bradford", ["d'", "xyz"], "kepn", "unclear"),  # folds to one letter: dropped
        ("Brâd-fôrd", ["fōrd", "brād"], "kepn", "reversed"),  # accents and hyphens fold
        ("Brad Ford", ["ford", "brad"], "kepn", None),  # multi-word names are skipped
    ],
)
def test_which_breakdowns_get_an_order(db: LexiconDB, name, forms, source, expected) -> None:
    _breakdown(db, name, forms, source=source, start=1)
    counts = derive_surface_order(db)
    assert {k for k, v in counts.items() if v} == ({"scanned", expected} if expected else set())


def _reflex(db: LexiconDB, form: str, surface: str, position: str) -> int:
    reflex = db.upsert_reflex(surface, position)
    etymon = db.upsert_etymon(form, "old-english")
    db.conn.execute("INSERT INTO reflex_etymon VALUES (?, ?)", (reflex, etymon))
    return reflex


def test_order_uses_modern_forms_and_recounts_productivity(db: LexiconDB) -> None:
    _breakdown(db, "Alton", ["tūn", "xyz"], source="kepn", start=1)
    post = _reflex(db, "tūn", "ton", "post")
    pre = _reflex(db, "tūn", "ton", "pre")

    assert derive_surface_order(db, apply=True)["reversed"] == 1  # only "ton" ends the name

    counts = dict(db.conn.execute("SELECT id, productivity FROM reflex").fetchall())
    assert (counts[post], counts[pre]) == (1, 0)


def test_priors_label_a_breakdown_numbered_from_one(db: LexiconDB) -> None:
    toponym = _breakdown(db, "Bradford", ["brad", "ford"], source="book", start=1)
    db.conn.execute("UPDATE toponym SET country = 'England' WHERE id = ?", (toponym,))
    db.conn.execute("UPDATE toponym_etymology SET attested_year = 950")
    db.conn.execute("INSERT INTO etymon_tag (etymon_id, tag) SELECT id, 'water' FROM etymon")
    native, _loan, _summary = extract_priors(db)
    assert {k.lemma_ref: k.position for k in native} == {
        "old-english:brad": "pre",
        "old-english:ford": "post",
    }


def test_element_left_alone_in_its_breakdown_takes_the_first_slot(db: LexiconDB) -> None:
    _breakdown(db, "Bradford", ["ford", "brad"], source="kepn", start=1)
    derive_surface_order(db, apply=True)
    db.conn.execute("DELETE FROM toponym_etymology_element WHERE surface_ordinal = 0")
    assert _slots(db) == {"ford": 0}


def test_cli_writes_only_with_apply(db: LexiconDB, tmp_path: Path) -> None:
    _breakdown(db, "Bradford", ["ford", "brad"], source="kepn", start=1)
    command = ["lexicon", "derive-surface-order", "--db", str(tmp_path / "lexicon.db")]
    for args, expected in ((command, {}), ([*command, "--apply"], {"brad": 0, "ford": 1})):
        result = CliRunner().invoke(kenning_cli, args)
        assert result.exit_code == 0, result.output
        assert _slots(db) == expected


def test_enrich_chain_writes_and_reports_the_order(db: LexiconDB) -> None:
    _breakdown(db, "Bradford", ["ford", "brad"], source="kepn", start=1)
    result = run_full_enrichment(db, apply=True)
    assert result["surface_order"]["reversed"] == 1
    assert _slots(db) == {"brad": 0, "ford": 1}
    assert "### Element order in the modern name" in format_enrichment_run(result)


def _migrate(path: Path) -> set[str]:
    result = CliRunner().invoke(kenning_cli, ["lexicon", "migrate", "--db", str(path)])
    assert result.exit_code == 0, result.output
    with LexiconDB(path) as db:
        rows = db.conn.execute("SELECT name FROM pragma_table_info('toponym_etymology_element')")
        return {r[0] for r in rows}


@pytest.mark.parametrize("revision", ["0009", "0020"])
def test_migrate_command_upgrades_an_existing_lexicon(tmp_path: Path, revision: str) -> None:
    path = tmp_path / "old.db"
    upgrade(alembic_config(path), revision)
    assert "surface_ordinal" in _migrate(path)


def test_migrate_command_leaves_an_unstamped_lexicon_to_the_old_helpers(tmp_path: Path) -> None:
    path = tmp_path / "old.db"
    upgrade(alembic_config(path), "0020")
    with LexiconDB(path) as db:
        db.conn.execute("DROP TABLE alembic_version")
        db.commit()
    assert "surface_ordinal" not in _migrate(path)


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
