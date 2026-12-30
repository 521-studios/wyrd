"""``wyrd kenning lexicon derive-surface-order`` — element order in the modern name (wyrd-z3me)."""

from __future__ import annotations

from pathlib import Path

import click

from wyrd.generators.kenning.cli.utils import _DEFAULT_LEXICON_PATH
from wyrd.generators.kenning.lexicon import LexiconDB
from wyrd.generators.kenning.lexicon.surface_order import derive_surface_order
from wyrd.generators.kenning.paths import LEXICON_DB_DEFAULT_DISPLAY


@click.command("derive-surface-order")
@click.option(
    "--db",
    "db_path",
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    default=_DEFAULT_LEXICON_PATH,
    show_default=LEXICON_DB_DEFAULT_DISPLAY,
)
@click.option("--apply", "apply_changes", is_flag=True, help="Write surface_ordinal.")
def lexicon_derive_surface_order(db_path: Path, apply_changes: bool) -> None:
    """Derive the order each breakdown's elements have in the modern name.

    Runs inside ``lexicon enrich``; run ``lexicon decompose --apply`` afterwards
    so scholar picks see the new order.
    """
    with LexiconDB(db_path) as db:
        counts = derive_surface_order(db, apply=apply_changes)
    click.echo("  ".join(f"{k}={v}" for k, v in counts.items()), err=True)
    if not apply_changes:
        click.echo("(dry-run; pass --apply to write surface_ordinal)", err=True)


def add_to(parent: click.Group) -> None:
    """Register ``derive-surface-order`` on the parent ``@lexicon`` group."""
    parent.add_command(lexicon_derive_surface_order)
