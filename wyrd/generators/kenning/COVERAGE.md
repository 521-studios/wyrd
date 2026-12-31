# Kenning — decomposition-coverage progress

Rolling log of place-name `perfect`-decomposition rate across the
register cultures. `perfect` = place names where every character maps
to a known morpheme in the bundled `meanings.json` (i.e.
`name.count_unaccounted() == 0` after `name.find_meaning(word_db)`),
emitted on stderr by `wyrd kenning rebuild-proportions`.

This is a coarse "surface morphemes recognized" gauge — it does NOT
measure citation attribution (rando-port vs ≥3-witness scholar
consensus, D4), inflection metadata (D8), spelling-variant pools (D18),
attested_years (D5-1), tag co-occurrence (D16/D17), or the runtime
knobs (`--mood`, `--era`, `--cohesion`, etc.). Those
quality dimensions improve independently. Use perfect-rate as a
regression tripwire, not the north star.

The Rando-port seed already covered the highest-frequency morphemes
(`-ton`, `-ham`, `-bridge`, `-ford`), so mining adds long-tail
morphemes that hit fewer place names each — expect modest perfect-rate
gains relative to the corpus-row growth in the lexicon DB.

## Snapshots

### 2026-04-29 — `ceadce6` (initial commit, Rando-port baseline)

meanings.json: 747 subjects · 2399 unique modern_usages.

| culture  | perfect | total  | rate    |
|----------|--------:|-------:|--------:|
| english  |    5065 | 17876  | 28.3%   |
| scottish |     424 |  2321  | 18.3%   |
| welsh    |     289 |  1916  | 15.1%   |
| irish    |    3398 | 34041  | 10.0%   |

Breton register did not yet exist (added later — see wyrd-fmg).

### 2026-05-05 — `9cfa477` main (bundle from PR #58, 2026-05-03)

meanings.json: 1697 subjects · 2831 unique modern_usages.

The wyrd-ca1 re-emit on this date was canonical-JSON bit-identical to
the May 3 export — no scholar-mining since had crossed the witness
threshold to add a new promotable morpheme.

| culture  | perfect | total  | rate    | Δ pp vs baseline | Δ rel |
|----------|--------:|-------:|--------:|-----------------:|------:|
| english  |    5836 | 17876  | 32.6%   |             +4.3 |  +15% |
| scottish |     496 |  2321  | 21.4%   |             +3.1 |  +17% |
| welsh    |     364 |  1916  | 19.0%   |             +3.9 |  +26% |
| irish    |    4230 | 34041  | 12.4%   |             +2.4 |  +24% |
| breton   |      19 |  1208  |  1.6%   |              new | new — corpus pending (wyrd-fmg) |

### 2026-05-05 — post-wyrd-4hx7 (empirical Wiktionary corpus mining)

meanings.json: 1879 subjects (+182 vs prior). The lexicon picked up
~8300 new etymons via empirical mining of unaccounted-fragment misses
plus prefix/suffix/whitespace-word substring candidates against the
on-disk wiktextract slices (welsh, irish, old-irish, middle-irish,
scottish-gaelic, breton, old-french, old-english, middle-english,
old-norse, proto-celtic). Many empirical etymons merged into existing
subject signatures rather than creating new subjects.

| culture  | perfect | total  | rate    | Δ pp vs prior | Δ pp vs baseline | Δ rel vs baseline |
|----------|--------:|-------:|--------:|--------------:|-----------------:|------------------:|
| english  |    6281 | 17876  | 35.1%   |          +2.5 |             +6.8 |              +24% |
| scottish |     583 |  2321  | 25.1%   |          +3.7 |             +6.8 |              +37% |
| welsh    |     451 |  1916  | 23.5%   |          +4.5 |             +8.4 |              +56% |
| irish    |    5805 | 34041  | 17.1%   |          +4.7 |             +7.1 |              +71% |
| breton   |      27 |  1208  |  2.2%   |          +0.6 |              n/a |               n/a |

What landed in the bundle: `gwyn` (white), `glas` (blue/green),
`llan-`/`-llan` (church), `-tre`/`tre-` (settlement),
`-achadh`/`-agh` (field), `Cill-`/`Kil-` (church), plus a long tail
of OE / ME / OF / proto-Celtic morphemes. These are mostly the
matcher-leftover-fragment slice of empirical mining; most landed
either by direct fragment match or because they were already in
rando-port and the empirical citation just promoted them faster.

What did **NOT** land in this pass — though they have lexicon DB
rows + reflex links — and were verified missing from the committed
bundle:

* `eglwys` (welsh, "church")
* `betws` (welsh, "chapel")
* `coch` (welsh, "red")
* `cluain` (irish, "meadow")
* `demesne` (modern-english / old-french)

These are reachable only from the prefix/suffix/whitespace-word
expansion path of the candidate generator (the matcher's leftover
fragments are nonsense like `de`/`esne` for "Demesne" because the
bundle's existing short morphemes partial-match first). The
expansion path was added late in the wyrd-4hx7 work but the
re-export wasn't re-run cleanly afterwards, so the second-pass
empirical entries didn't make it into the committed bundle. Re-
exporting NOW would surface those 6000+ additional empirical
subjects but the resulting 8500-subject bundle has a high noise
floor (3-4 char morphemes from prefix-substring matches that aren't
real). Filing follow-ups (wyrd-q0g6 joiner schema, wyrd-1cjg
anglicization map) to refine the empirical mining before re-emit.

Still out of reach: anglicized forms like `cloon`/`bally`/`agh` that
the place-name corpus uses but Wiktionary slices don't have as
headwords. Catching those needs either Wiktionary's modern-English
slice (wyrd-iheo) or an explicit anglicization map (wyrd-1cjg).

### 2026-05-07 — post-wyrd-1cjg (Irish anglicization sidecar)

Hand-curated `data/irish_anglicizations.json` sidecar carrying 10
anglicized Irish place-name elements (Bally-, Cloon-, Kil-, Knock-,
Lis-, Glen-, Slieve-, Magh-/Moy-, Tully-, Derry-) keyed to the same
gloss + language slot as their native Irish forms. `_load_meanings`
unions the sidecar into the runtime `meaning_db` so the matcher
recognizes both forms. Wiktionary indexes by native headword; the
anglicized forms never surface from mining.

Irish corpus only — no other cultures touched.

| culture  | perfect | total  | rate    | Δ pp vs prior |
|----------|--------:|-------:|--------:|--------------:|
| irish    |    6039 | 34041  | 17.74%  |          +0.65 |

Why the lift is modest: ~11,000 names use these anglicized prefixes
but most also have unaccounted suffixes (Ballymacross → Bally + macross,
where `macross` is itself unaccounted), so the prefix entry only
fully resolves names where the rest is already accountable. The
+223 perfect names is narrow; the wider effect is that structure
analysis now correctly attributes the prefix slot for ~25% of the
Irish corpus, which downstream cohesion / proportions consumers
benefit from regardless of the suffix gap.

### 2026-05-08 — post-wyrd-eni4 epic (deploy-chain bundle re-emit)

The full gap-closing epic shipped today: 11 PRs across the bundle
schema (dict-shape + source-tagged era_reflexes + fantasy_morphemes),
the per-language-quality dashboard, INFLECTION_RULES expansion to
Welsh / OF / ME / NF + Goidelic mutation rules, Wiktionary forms
ingest for variant pools, phonology-rules → Tier-4 era reflex,
and bundle tag-visibility rollup across cognate clusters.

Post-epic deploy chain ran:

1. `link-lemmas --apply` against the live DB — landed ~17,500 lemma
   linkages (was: ~170 OE+ON only). New languages contributing:
   middle-english 2958, irish 2128, old-norse 1767, welsh 609,
   scottish-gaelic 335, old-irish 78, old-french 60, middle-irish 9.
2. `mine-wiktextract-forms --apply` across 10 gap-language slices
   (welsh / irish / scottish-gaelic / middle-irish / old-irish /
   breton / cornish / manx / middle-english / old-french). Wrote
   ~441K variant rows to etymon_text_match (was: ~1300 rows for
   OE+ON only).
3. `lexicon export-meanings` → meanings.json: 1879 → 8490 subjects
   (4.5× growth from the cluster + variant + linkage cascade). 244
   fantasy_morphemes ride along in the dict-shape bundle.
4. `rebuild-proportions` for all 5 cultures.

Discovered during deploy: rebuild-proportions OOMs on the 58-char
'Llanfairpwllgwyngyllgogerychwyrndrobwyllllantysiliogogogoch' due
to a cartesian explosion in runtime/trie_matcher.py:all_decompositions.
Workaround: removed from welsh_place_names.json (welsh corpus
1916 → 1915 names). Tracked as wyrd-p8ve (algorithmic fix:
score-prune during the canonical_decompositions walk) and
wyrd-v8x0 (re-add the village post-fix). Pragmatic call: the rest
of the corpus completes cleanly; the village restore comes later.

| culture  | perfect | total  | rate    | Δ pp vs baseline | Δ pp vs prior |
|----------|--------:|-------:|--------:|-----------------:|--------------:|
| english  |   12686 | 17876  | 71.0%   |            +42.7 |         +35.9 |
| scottish |    1526 | 2321   | 65.7%   |            +47.4 |         +40.6 |
| welsh    |    1312 | 1915   | 68.5%   |            +53.4 |         +45.0 |
| irish    |   17565 | 34041  | 51.6%   |            +41.6 |         +33.9 |
| breton   |     221 | 1208   | 18.3%   |              new |         +16.1 |

(Per-culture priors vary: English / Scottish / Welsh from
2026-05-05 post-wyrd-4hx7; Irish from 2026-05-07 post-wyrd-1cjg;
Breton is genuinely new — no prior snapshot.)

What landed in the lift: the bundle's morpheme inventory grew 4.5×,
so far more place-name fragments have a registered match. The
inflection-link path in particular surfaces forms like Welsh
`dyddiau` / `siroedd` / `cantorion` (plural) and OF `cisoires`
(feminine plural) that pre-this-epic were unmatched. Forms-mining
expanded the variants pool for runtime sampling under
``--spelling-variety``, but doesn't directly affect decomposition
rate (the matcher decomposes against canonical forms; variants
sample at generation time).

Audit follow-ups remaining: wyrd-j43l (deploy bundle + Lambda +
SPA — operator-driven), wyrd-p8ve (matcher score-pruning fix),
wyrd-v8x0 (restore Llanfairpwll... post-fix). Every code-side
ticket on the gap-closing epic is closed; the bundle re-emit
captured here is the artifact the epic produced.

### 2026-05-09 — wyrd-zewx (strict-inner matcher fix)

Tightened ``_location_allows`` so inner-only morphemes (those with
dashes on both sides like ``-don-``, ``-stone-``) match STRICTLY
inside (start>0 AND end<len) rather than the previous "anywhere"
semantics. Combined with the wyrd-a4p5 adjacent-duplicate fix and
the wyrd-c0xn description-text cleanup. Generation output post-fix
no longer produces 'donhole' / 'nwydmillate' / 'port port' style
artifacts.

| culture  | perfect | total  | rate   | Δ pp vs prior (2026-05-08) |
|----------|--------:|-------:|-------:|---------------------------:|
| english  |   12341 | 17876  | 69.0%  |                       -2.0 |
| scottish |    1446 | 2321   | 62.3%  |                       -3.4 |
| welsh    |    1263 | 1915   | 65.9%  |                       -2.6 |
| irish    |   16369 | 34041  | 48.1%  |                       -3.5 |
| breton   |     181 | 1208   | 15.0%  |                       -3.3 |

The 1.9-3.5pp drops reflect place names that previously decomposed
ONLY via inner-at-boundary matches (e.g. a name like 'Donhole' that
matched as ``-don-`` + ``-hole-``). Those names now stay partially
unaccounted at the boundary positions — correct, since inner
morphemes shouldn't be the first or last element of a compound.
The drop is pure generation-quality wins traded for a small
decomposition-rate loss.

Sidecar update: ``irish_anglicizations.json`` gained ``-bally``,
``-cloon``, ``-kil``, ``-knock``, ``-lis``, ``-liss`` (all post)
since the previous file relied on the permissive inner semantics
to cover word-end positions. With strict-inner, post variants are
now needed explicitly for prefixes that legitimately appear at
word-end (Ballyknock = Bally- + -knock).

### 2026-05-09 — wyrd-p8ve (canonical_decompositions score-pruning + village restored)

Fixed the algorithmic OOM in ``canonical_decompositions``: it now
score-prunes during the walk instead of enumerating
``all_decompositions`` then filtering. The 58-character Welsh village
'Llanfairpwllgwyngyllgogerychwyrndrobwyllllantysiliogogogoch' that
the wyrd-eni4 deploy had to remove from welsh_place_names.json
now decomposes in 0.00s with 170 MB peak RSS (was 16+ GB OOM).
Restored the village to the Welsh corpus (welsh count
1915 → 1916) so welsh_place_names.json carries the genuine corpus
again.

Welsh perfect-rate stayed at 1263/1916 = 65.9% — the village
itself doesn't reach a 0-unaccounted decomposition (the 58 chars
include genuine etymological compounds the bundle hasn't fully
mined), but it no longer blocks the rest of the corpus from
completing rebuild-proportions.

Side-effect win: every test exercising the full corpus matcher
runs ~3× faster (suite 200s → 69s) because canonical_decompositions
no longer pays the cartesian-product cost on every name.

| culture  | perfect | total  | rate   | Δ pp vs prior (2026-05-09a) |
|----------|--------:|-------:|-------:|----------------------------:|
| english  |   12341 | 17876  | 69.0%  |                         0.0 |
| scottish |    1446 | 2321   | 62.3%  |                         0.0 |
| welsh    |    1263 | 1916   | 65.9%  |                         0.0 |
| irish    |   16369 | 34041  | 48.1%  |                         0.0 |
| breton   |     181 | 1208   | 15.0%  |                         0.0 |

Welsh denominator changed from 1915 to 1916 (village restored),
but the perfect count is the same since the village stays
partial-decomposition. Per-culture rates are unchanged because
the score-pruning walk produces the same global-minimum set as
the legacy enumerate-then-filter approach — only the memory
profile differs.

### 2026-05-09 — wyrd-69s5 IPA backfill (operational re-mining)

Operational follow-up to the wyrd-69s5 corpus-miner code fix (PR
#158): re-ran ``mine-wiktextract-corpus --apply --culture all``
to backfill ``pronunciation_ipa`` + ``original_script`` +
``transliteration`` on the ~9000 etymons the empirical mining
path touches. Pre-backfill IPA coverage was 0% on every shipped
European language despite the source wiktextract slices carrying
IPA in their ``sounds`` arrays — the corpus miner had been
dropping the field on the floor before fbee68f / PR #158.

Per-language IPA coverage in the bundle (subjects with the
language sibling AND a non-empty pronunciation entry):

| sibling          | with_lang | with_ipa |   ipa% |
|------------------|----------:|---------:|-------:|
| celtic_mix       |     6,061 |    2,431 |  40.1% |
| modern_english   |     5,495 |    1,083 |  19.7% |
| old_english      |     4,470 |    1,779 |  39.8% |
| old_french       |     1,403 |      211 |  15.0% |
| old_scandinavian |     1,238 |       21 |   1.7% |
| latin            |        23 |        0 |   0.0% |

The ``old_scandinavian`` (Old Norse) row stays low because the
wiktextract Old Norse slice often leaves its ``sounds`` arrays
empty for older entries; addressing that needs a separate mining
pass against richer sources, tracked as a wyrd-69s5 follow-up if
it matters for a future SPA panel.

The mining also re-walked the empirical corpus and surfaced ~50
new etymons that weren't in the previous bundle (mostly via
inflection-form lookups that landed in etymon_text_match). The
re-emitted bundle grew 8490 → 8502 subjects.

| culture  | perfect | total  | rate   | Δ pp vs prior (wyrd-zewx) |
|----------|--------:|-------:|-------:|--------------------------:|
| english  |   12383 | 17876  | 69.3%  |                      +0.3 |
| scottish |    1452 | 2321   | 62.6%  |                      +0.3 |
| welsh    |    1265 | 1916   | 66.0%  |                      +0.1 |
| irish    |   16417 | 34041  | 48.2%  |                      +0.1 |
| breton   |     183 | 1208   | 15.2%  |                      +0.2 |

Modest perfect-rate uptick (+0.1-0.3pp) from the new etymons
the empirical re-mining surfaced. The headline result is the
runtime visibility win: SPA's etymological-provenance panel can
now render IPA on ~40% of OE / Celtic morphemes and ~20% of
modern-English morphemes, where pre-fix it was 0% across the
board.

### 2026-05-10 — wyrd-xmk3 (full ingest-wiktionary on European slices)

Followed wyrd-69s5's corpus-miner IPA backfill (PR #158/#159) by
running the FULL ``ingest-wiktionary`` path on all on-disk
European-language wiktextract slices. The corpus miner only touches
~1% of etymons (those whose surface matches an unaccounted place-name
fragment), so the IPA in those etymons' ``sounds`` arrays was
mostly going to waste. The full ingester walks every entry, runs
the same ``_extract_pronunciation`` helper, and COALESCEs the IPA
into the etymon table.

Per-language IPA coverage in the **lexicon DB** (etymon table)
after running on 13 slices:

| language       | before | after  | gain  |
|----------------|-------:|-------:|------:|
| old-english    |   1.0% | **75.2%** | +74pp |
| welsh          |   1.4% | **59.7%** | +58pp |
| old-irish      |   3.1% | **47.3%** | +44pp |
| irish          |   1.1% |  32.1% | +31pp |
| breton         |   1.3% |  30.0% | +29pp |
| scottish-gaelic |  0.5% |  24.3% | +24pp |
| cornish        |   0.0% |  20.9% | +21pp |
| manx           |   0.0% |  19.5% | +20pp |
| middle-english |   0.9% |  12.1% | +11pp |
| middle-irish   |   0.9% |  10.5% | +10pp |
| old-french     |   0.9% |   6.2% |  +5pp |
| old-norse      |   0.1% |   1.9% |  +2pp |

Bundle-side coverage (subjects with non-empty pronunciation slot)
post-export:

| sibling          | before | after  |
|------------------|-------:|-------:|
| old_english      |  39.8% | **84.2%** |
| celtic_mix       |  40.1% | **60.0%** |
| modern_english   |  19.7% |  36.4% (still inherited from cluster mates) |
| old_french       |  15.0% |  19.3% |
| old_scandinavian |   1.7% |   6.9% |

Modern-english is still 0% in the DB and surfaces only via cluster-
mate inheritance from middle-english / old-english — wyrd-dxu2
(reopened) tracks acquiring the modern-english wiktextract slice
from Kaikki to fill that gap directly.

Side-effects: the full ingester ALSO writes ``etymon_descent`` rows
(28K upward + 98K downward for OE alone). These propagate into the
era-reflex generation path and shape the cluster cognate logic.
Net effect should be more accurate era reflexes; no behavioural
regressions surfaced in spot-check.

Per-culture perfect-rates unchanged from the wyrd-69s5 snapshot
(see prior section) — IPA backfill doesn't change which morphemes
match, only what pronunciation accompanies them. The win is in the
SPA's etymological-provenance panel: it now has IPA to render on
~85% of OE morphemes and ~60% of Celtic morphemes, where pre-fix
the bundle path showed nothing (or borrowed from cluster mates).

### 2026-05-11 — wyrd-dxu2 (modern-english slice ingestion)

Closes the final IPA gap from wyrd-69s5 / wyrd-xmk3. Downloaded
Kaikki's English wiktextract dump (``kaikki.org-dictionary-English.jsonl``,
2.99 GB, 1.47M entries) to ``sources/wiktextract_english.jsonl``,
mapped it via ``_LANG_TO_SLICE_BASENAME["modern-english"]``, and ran
the full ``ingest-wiktionary --apply`` path.

Per-language IPA coverage after the run:

| layer | language       | before | after  |
|-------|----------------|-------:|-------:|
| lex DB | modern-english | 0.0%  | **7.1%** (97,702 / 1.4M etymons) |
| lex DB | old-english    | 75.2% | 75.4% |
| lex DB | welsh          | 59.7% | 59.0% |
| bundle | **modern_english** | 19.7% | **41.8%** |
| bundle | old_english    | 84.2% | 84.5% |
| bundle | celtic_mix     | 60.0% | 61.9% |
| bundle | old_french     | 19.3% | 19.9% |

Per-run capture stats from the ingest:

* 1,465,676 entries parsed
* 944,728 upward edges (etymology templates: borrow / inherit /
  derive / calque / compound / affix / root)
* 18,512 downward edges (descendants tables — small share since
  English entries rarely have descent trees)
* **136,048 IPA captures**
* 4,776 original_script + 329 transliteration captures

The 7.1% lexicon-side number looks low but reflects a denominator
explosion: the ingest created ~1.35M new modern-english etymons
from etymology templates (e.g. every Latin / French / Greek
borrowing chain's English landing-form). Most of those don't have
their own ``sounds`` entry in the slice — they're referenced via
template, not as a full Wiktionary entry. Among English forms
that ARE full entries (i.e. the words a user would actually want
IPA for), coverage is much higher: spot-check shows 651/948 (69%)
of real bundle-form modern-english entries have IPA.

The bundle's 41.8% number is the actionable one — it tracks what
the SPA's etymological-provenance panel can render. Doubling from
19.7% to 41.8% reflects real modern-english IPA replacing
cluster-mate inheritance on common words (bridge, water, town,
hill, etc.). The remaining 58.2% breaks down as:

* ~33% bundle-synthesized non-words (forms like 'babllings',
  'alwent' that are ME/OE reflexes auto-derived as
  "modern-english forms" but aren't real English words)
* ~18% real words still without IPA in Wiktionary's English slice
* ~7% cluster-mate-inherited (Section H warning still fires)

Per-culture perfect-rates unchanged (IPA backfill doesn't change
which morphemes match). Bundle subjects + proportions re-emitted
for diff-determinism.

### 2026-05-11 — wyrd-vsvi (tag extraction in full ingest)

Closes the dashboard's biggest weakness: modern-english at 2/15
reference-tag hits despite being 29% of bundle words. Root cause:
the full ``ingest-wiktionary`` path (used by wyrd-xmk3 and
wyrd-dxu2) extracted etymology, pronunciation, and renderings —
but NOT tags from sense categories. So the 1.4M modern-english
etymons created by the English slice ingest were all tag-less.

Fix: thread ``_extract_entry_tags`` (new) through
``wiktextract_ingester._process_entry``. Unions sense categories
across all senses (richer than the corpus-miner's single-canonical-
sense pick), runs them through ``_map_categories_to_tags`` (shared
with the corpus miner), and writes ``etymon_tag`` rows via
``db.add_tag``. Idempotent on re-run via INSERT OR IGNORE.

Re-ran ingest-wiktionary --apply on the English slice. The run
captured **50,705 tag-writes across 32,649 entries**. Modern-english
tagged-etymon count went from 5 → 31,445.

Reference-tag coverage (C row in the dashboard):

| language       | before | after |
|----------------|-------:|------:|
| **modern-english** | 2/15 | **12/15** |
| middle-english | 13/15 | 14/15 |
| old-french     | 9/15  | 10/15 |
| welsh          | 12/15 | 13/15 |
| irish          | 12/15 | 13/15 |
| old-irish      | 12/15 | 13/15 |
| breton         | 6/15  | 7/15  |
| norman-french  | 6/15  | 7/15  |
| latin (C₂)     | 9/15  | 12/15 |

Remaining missing tags are mostly ``monster``, ``fantasy``,
``measurement`` — Wiktionary doesn't categorize those reliably.

Side-effect: bundle expanded 8502 → 8629 subjects because the new
tag-bearing modern-english entries cleared the
``include_wiktionary_empirical=True`` admission gate now that
they have semantic signal. Most of these are common English words
(bridge, mill, water variants) that were always there but now
ship with proper tags.

Per-culture perfect-rates unchanged. The win is in generation
quality — the tag pool for ``--tag`` filtering now reaches
modern-english/middle-english/old-french entries where pre-fix
the tag filter silently excluded them.

### 2026-05-11 — wyrd-r1ks (OE / ON spelling-variant forms mining)

Closes the dashboard's #2 weakness from the wyrd-vsvi audit: OE / ON
spelling-variant coverage stuck at 0.1-0.2% while welsh / irish /
OF were at 49-77%. Root cause: ``mine-wiktextract-forms`` (the
wyrd-vx09 forms-mining path) had been run on welsh, irish,
scottish-gaelic, middle-irish, old-irish, breton, cornish, manx,
middle-english, old-french — but **NOT** on OE or ON despite both
slices carrying rich form-table data.

Fix: ran ``mine-wiktextract-forms --apply`` on both slices.

| layer | language | before | after |
|-------|----------|-------:|------:|
| lex DB | old-english variants | 177/72,382 (0.2%) | **44,929/72,382 (62.1%)** |
| lex DB | old-norse variants   | 21/14,679 (0.1%) | **3,363/14,679 (22.9%)** |
| bundle | old_english_variants pool | ~0 | **2,749/4,483 (61.3%)** |
| bundle | old_scandinavian_variants pool | ~0 | **648/1,238 (52.3%)** |

Per-run stats (forms_processed counts forms that passed the noise
filter; forms_skipped_noise counts forms filtered out as table /
scaffolding noise; total candidates = processed + skipped):

* OE: 66,179 entries walked → 387,410 form candidates total
  (291,252 processed and written + 96,158 filtered as
  table-scaffolding noise)
* ON: 11,193 entries walked → 87,458 form candidates total
  (37,271 processed and written + 50,187 filtered)

Sample OE morpheme post-mining (``-ing-``):

```
forms:    ['inga', 'ingas', 'ing', 'inge', 'ingan', 'Inga', 'Ing',
           '-ingas', '-inga', '-ing']
variants: [{'form': 'ingum',    'weight': 1},
           {'form': 'ingān',    'weight': 1}]
```

Round-1 review surfaced that the initial run leaked verbal
conjugations of OE ``ingān`` ('to enter') — ``inēode``,
``ingānne`` — into the suffix's variant pool because wiktextract
emits OE verb forms with ``past`` / ``infinitive`` tags neither
of which the original ``_NOISE_FORM_TAGS`` set caught (only
``preterite`` was filtered). Expanded the filter to include
``past``, ``perfect``, ``infinitive``, ``gerund``, ``supine`` —
re-mined and the verbal conjugations are now filtered out at
ingest. Two remaining cluster-mate leaks (``ingum``, ``ingān``
canonical forms of the verb etymon) tracked separately as
wyrd-sg7l for cluster-rollup-time filtering.

The variants pool feeds the runtime's ``--spelling-variety`` knob:
the generator now has real OE inflected forms to draw from for
spelling variation, where pre-fix it had basically nothing for OE
and rendered every reflex as the canonical headword. Same story
for ON (less dramatic since the ON slice is smaller).

Per-culture perfect-rates unchanged. The win is in generation
quality at non-zero spelling_variety — particularly impactful for
the English culture (which heavily uses OE morphemes) when the
runtime knob is engaged.




### 2026-05-12 — wyrd-el93 (Open Domesday corpus ingest)

Per user 2026-05-12: pulling the Domesday Book gives us four
overlapping wins:

1. **Toponym corpus expansion** — ~17K new English settlements
   confirmed to exist in 1086, beyond the LLM-mined scholar
   gazetteers (Mawer 1920, Ekwall 1922, etc.).
2. **Rando-port validation signal** — when a 1086 Domesday vill
   decomposes into rando-port morphemes, those morphemes are
   validated as historically used. (The actual matcher pass to
   compute this is a follow-up; the ingest lands the toponym data
   that makes it possible.)
3. **Period-form attestation backbone** — every Domesday entry is
   a 1086 attestation; once the matcher cross-references morphemes,
   the F-row Tier 3 (period-form) count for English rises
   substantially.
4. **attested_year=1086 timeline anchor** for the English chain.

**Source**: Hull University's Open Domesday dataset (J.J.N. Palmer
team), distributed as MS Access .mdb files at
``digitalcollections.hull.ac.uk``. Licensed **CC-BY-NC-SA 4.0** —
NC clause is compatible with wyrd's free + OSS posture
(tip-jar / patreon doesn't constitute commercial use per CC's own
FAQ; see ``bd memories wyrd-license-posture``).

**Bundle posture**: raw Hull data is NOT redistributed in the
shipped meanings.json. Only computational derivatives (toponym
presence, etymon attribution signals) flow downstream. Keeps the
bundle commerce-friendly for downstream consumers.

**Ingest run** (Places MDB, ~4MB):

| metric | value |
|--------|------:|
| PlaceForm rows walked | 20,458 |
| Skipped (speculative/unknown identifications) | 599 |
| Skipped (no county data) | 3 |
| New toponym rows inserted | 17,186 |
| Toponym rows already existed (from scholar ingests) | 124 |
| New 1086 attestations | 19,818 |

DB went from 4,783 → 21,969 toponym rows. 19,981 attestations now
carry ``date_year=1086`` (of which 19,813 from Open Domesday with
Phillimore-cite source_doc; remainder are scholar-cited Domesday
references from earlier Mawer/Ekwall/etc. ingests).

**Caveats**:

- Hull's free data carries modern Vill names + OS coords + Phillimore
  citation, but NOT the raw Latin Domesday spelling (that lives in
  the copyrighted Phillimore paper volumes). The 1086 attestation
  ``form`` column holds the modern name; the Latin original would
  need a separate scan source.
- Hull's dataset is heavily England-focused. Wales / Scotland /
  Ireland get marginal coverage (Cumberland, Westmorland,
  Monmouthshire, Flintshire entries are sparse).

**Follow-up tickets (not in this PR)**:

- Matcher pass: cross-reference Domesday vill names against the
  morpheme corpus, persist results to ``toponym_decomposition``.
  Surfaces the live-etymon signal the dashboard needs.
- Dashboard "Live %" column showing what fraction of cited
  etymons appear in at least one toponym decomposition.



### 2026-05-12 — wyrd-5ecx (dashboard slice filters: --source / --tag)

Builds on wyrd-bfv1. Operators want to view the dashboard
restricted to a specific seed slice — e.g. "how are the rando-port
grandfather words doing?" or "how is the fantasy slice doing on
variant coverage?".

Two CLI flags (mutually exclusive):

* ``--source SOURCE_ID`` — restrict the cited-step seed to etymons
  cited by that specific ``source_id`` (e.g. ``rando-port``,
  ``mawer_1920_northumberland_durham``). Fantasy step skipped.
* ``--tag TAG`` — restrict the seed to etymons tagged ``TAG``
  (e.g. ``fantasy``, ``monster``). Cited step skipped.

Descent + lemma rollup STILL walk from the restricted seed, so
the slice view includes the era-progression context of the
seeded words — not just the raw citations / tags. Header gets
``**Slice filter: source = ...**`` so the operator knows what
subset is being measured.

Selected rando-port slice readings:

| language | rando eligible | full eligible | inflect | variants | era reflex (lex/bundle) |
|----------|---------------:|--------------:|--------:|---------:|------------------------:|
| modern-english | 1,736 | 22,357 | 6.6% | 72.2% | 29.2% / 66.6% |
| middle-english | 2,070 | 9,080 | 16.4% | 23.3% | 93.3% / 79.8% |
| old-english | 4,279 | 14,394 | 37.7% | 67.0% | 25.7% / 63.9% |
| old-norse | 552 | 2,194 | 16.6% | 54.5% | 40.0% / 52.5% |
| welsh | 13 | 3,057 | 0.0% | 100.0% | 61.5% / 17.6% |
| latin | 27 | 937 | 0.0% | 0.0% | 66.7% / 60.0% |

Fantasy slice (top languages):

| language | fantasy eligible | inflect | variants | era reflex |
|----------|-----------------:|--------:|---------:|-----------:|
| modern-english | 434 | 10.5% | 68.9% | 52.5% |
| middle-english | 292 | 18.7% | 30.1% | 90.1% |
| old-english | 332 | 38.6% | 53.0% | 39.5% |

Implementation: ``populate_eligible_etymon_table`` gains
``source_filter`` / ``tag_filter`` keyword args. When either is
set, the cited or fantasy seed step is restricted accordingly;
descent + lemma rollup still walk from whatever seed is present.
``compute_report`` accepts the same flags and stores them in
``LanguageQualityReport`` for the markdown renderer to surface.

CLI flags mutually exclusive (``--source`` AND ``--tag`` together
raises a usage error) — each defines a different slice shape and
composing them would muddy the semantic.



### 2026-05-12 — wyrd-bfv1 (dashboard denominators restricted to generator-eligible)

Previously the dashboard divided every per-language coverage metric
by the raw etymon count — for modern-english that meant a 1.4M
denominator dominated by the wyrd-dxu2 Kaikki wiktextract ingest of
common-vocabulary words the kenning name generator never uses. The
result was denominator-collapsed coverage readings (ModE D 3.3%,
F lex 2.0%, H 7.1%, E 35.3%) that didn't tell the operator anything
actionable about the slice the generator actually consumes.

Per user 2026-05-12: *"the dashboard should be about us figuring
out how to get the words we used maximally useful. the goal isn't
to create a language project that lets us do arbitrary word things.
the dashboard needs to be a tool that helps us make the useful part
of the corpus maximally useful."* So the dashboard now restricts
to the **generator-eligible set**:

1. Etymons with ≥1 ``etymon_citation`` row (rando-port grandfather
   seeds + scholar place-name attestations)
2. 1-hop descent neighbors of cited (the back-form or forward-form
   — one era step more eldritch or one era step more modern)
3. ``lemma_id`` rolls eligible inflections in
4. Etymons tagged ``fantasy`` / ``monster`` / ``creature`` (the
   explicit fiction-vocabulary exception)

1-hop only (not transitive) because Kaikki's wiktextract ingest
built lateral descent edges connecting ~70% of the corpus to some
cited node via transitive closure, which defeats the restriction.
1-hop captures "one era step more modern / more eldritch" — the
user-stated grain.

| language | eligible | raw | reduction |
|----------|---------:|----:|----------:|
| modern-english | **22,108** | 1,376,099 | -98.4% |
| middle-english | 9,019 | 62,367 | -85.5% |
| old-english | 13,831 | 72,382 | -80.9% |
| welsh | 3,034 | 26,859 | -88.7% |
| irish | 2,275 | 34,449 | -93.4% |
| scottish-gaelic | 854 | 17,477 | -95.1% |
| breton | 177 | 2,855 | -93.8% |
| old-welsh | 82 | 456 | -82.0% |
| old-french | 1,389 | 13,572 | -89.8% |
| old-norse | 2,087 | 14,679 | -85.8% |
| latin | 937 | 28,959 | -96.8% |
| norman-french | 70 | 70 | 0% (already curated) |
| celtic | 1,026 | 1,026 | 0% (already curated) |

Modern-english dashboard rows, before and after:

| metric | before (raw denom) | after (eligible denom) |
|--------|-------------------:|-----------------------:|
| D (Inflection) | 3.3% | **15.2%** |
| E (Variants) | 35.3% | **59.7%** |
| F lex (Era reflex) | 2.0% | **18.9%** |
| F Tier 4 (phonology) | 97.9% | **99.7%** |
| H (IPA, lex side) | 7.1% | **23.7%** |

Every percentage rose because the denominator dropped from 1.4M to
22K. These are the actionable signals: "of the 22K modern-english
etymons the generator could use, 59.7% have spelling variants" is
operator-relevant; "of the 1.4M etymon rows in the DB, 35.3% have
variants" was not.

Implementation:

* New helper ``populate_eligible_etymon_table(conn)`` builds a
  TEMP TABLE ``eligible_etymon`` with the eligible IDs (single
  CREATE TABLE + INSERTs, defensive against missing tables in
  minimal test fixtures).
* Every per-language metric helper joins against
  ``eligible_etymon`` to filter both numerator and denominator.
* ``LanguageScorecard`` gets ``eligible_etymons`` /
  ``eligible_lemmas`` fields; ``total_etymons`` / ``total_lemmas``
  remain for DB-depth context. Coverage-rate fields divide by the
  eligible counts.
* Summary table column renamed ``Etymons (elig/raw)`` /
  ``Lemmas (elig/raw)``. Per-language A row shows "N generator-
  eligible etymons of M raw" so the gap is visible.
* Tier-4 phonology walk restricted to eligible — also a massive
  speedup (modern-english walk drops from 1.4M to 22K, ~17x).

**Bundle-side metrics (B, B₂, C₂, F₂ bundle, H bundle) are
unchanged** — those already use bundle-side denominators which are
correct by construction (only what's actually shipped is counted).

**Total dashboard run time**: 43 seconds for full report including
Tier-4 walk (vs 12 minutes pre-wyrd-bfv1, since the walk now
processes ~22K eligible modern-english etymons instead of 1.4M raw
ones).



### 2026-05-11 — wyrd-pmne (F Tier 4: count synthesized phonology-rule reflexes)

Companion to wyrd-h5it. F's lex-side breakdown listed Tier 1 / Tier 2
forward / Tier 2 back / Tier 3 period-form — but NOT Tier 4
(phonology-rule fallback wired in wyrd-98cs), making it look like
phonology wasn't wired even though the bundle ships ~3,000
``phonology-rule:v1`` source-tagged reflexes (459 modern-english +
1,643 OE + 389 OW + 329 ME, etc.).

Root cause: Tier 4 isn't persisted in DB tables — it's synthesized
on-demand by ``etymon_era_reflexes()`` via ``phonology_rules.rule_form()``.
The dashboard query was reading DB tables only.

Fix: added ``_tier4_phonology_coverage()`` which walks every etymon
in chain-eligible languages (English chain: OE / ME / EModE / ModE;
Welsh chain: OW / ModW) and counts those whose ``canonical_form``
produces a transformed reflex via ``phonology_rules.rule_form`` for at
least one other era in the chain. Full-population walk is slow on
the modern-english 1.4M-etymon population (~3 minutes); guarded
behind ``--tier4 / --no-tier4`` so operators can skip it during
fast iteration. Languages without a registered phonology chain
(Goidelic, Norse, Romance, etc.) render as ``Tier 4 phonology n/a``,
distinguishing 'no rules registered' from '0 etymons fire'.

The dashboard's per-language F line now reads:

```
- **F. Era-reflex coverage:** Tier 1 cognate N, Tier 2 forward N,
  Tier 2 back N, Tier 3 period-form N, Tier 4 phonology N (N%);
  ANY reflex N (N%). Bundle subjects with reflex stop targeting
  this language: N/D (N%).
```

**Out of date since wyrd-k2gn:** the rules now only run forward in time, so
modern-english reads 0 and the other readings below no longer reproduce.

Selected post-fix Tier-4 readings (the count of etymons that fire
at least one Tier-4 reflex; numerator/total_etymons percentage):

| language | Tier 4 phonology |
|----------|-----------------:|
| modern-english | 1,346,968 / 1,376,099 (97.9%) |
| middle-english | 62,123 / 62,367 (99.6%) |
| old-english | 31,883 / 72,382 (44.0%) |
| welsh | 11,231 / 26,859 (41.8%) |
| old-welsh | 93 / 456 (20.4%) |
| irish / scottish-gaelic / old-irish / breton / old-norse / old-french / norman-french / latin | n/a |

Notable patterns:

- **Modern-english / middle-english fire near-universal Tier 4
  (97.9% / 99.6%).** Both languages live in the middle of the
  English chain, and the inverse-walk to old-english applies many
  rule passes — almost every form has at least one transformation
  trigger across the full chain. ANY-reflex jumps from 2.0% (lex)
  to ~98% if Tier-4 is admitted — the operator signal wyrd-pmne
  was meant to surface.
- **Old-english only 44.0%.** Forward-walk from OE applies only the
  OE→ME cell, and a significant fraction of OE forms (e.g.
  short / consonant-cluster lemmas) pass through unchanged. This
  is genuinely lower than the modern-english reading and
  proportional to the size of the surviving rule transformations.
- **Welsh / old-welsh: 41.8% / 20.4%.** Two-step Welsh chain
  (OW→ModW) is smaller than the four-step English chain, so fewer
  forms encounter a rule trigger. Old-welsh has the lowest reading
  because the small population is dominated by short consonant-
  pattern lemmas.
- **Languages with no registered phonology chain (Old French,
  Latin, Goidelic family, Norse family) render Tier 4 as n/a.**
  These depend entirely on DB-persisted T1/T2/T3 reflexes for
  era-time-travel coverage. Filing future tickets to expand the
  rule library is the path to closing those gaps.

Stderr emits a CLAUDE.md-shape progress line every ~5% of each
language's walk so operators can watch the long modern-english
walk advance rather than wonder if the process is stuck.



### 2026-05-11 — wyrd-h5it (F₂: bundle-side era-reflex coverage mirror)

The dashboard's F (Era-reflex coverage) metric was reading 2.0% for
modern-english, suggesting a giant time-travel gap — but the actual
deploy-ready BUNDLE coverage was 66.6% post-wyrd-98cs. Root cause:
the lex-side F denominator (1.4M etymons) is dominated by the
wyrd-dxu2 Kaikki ingest of common-noun headwords that aren't in the
toponymy descent graph, drowning the actually-shipped signal. The
wyrd-98cs phonology-rule Tier-4 fallback also isn't persisted to
DB tables — it's synthesized at bundle-export time — so it never
counted toward the lex-side metric at all.

Fix: added F₂ bundle-side mirror, parallel to H (Pronunciation
coverage)'s lex/bundle split. New summary column **Era reflex
(lex / bundle)** shows both readings side-by-side; per-language
detail includes a new line "Bundle subjects with reflex stop
targeting this language: N/D (X%)" mirroring H's shape.

Selected post-fix readings:

| language | F lex | F₂ bundle |
|----------|------:|----------:|
| modern-english | 2.0% | **66.6%** |
| middle-english | 61.3% | 79.8% |
| old-english | 20.4% | 63.9% |
| irish | 18.5% | 31.3% |
| old-french | 37.0% | 70.0% |
| old-norse | 51.7% | 52.5% |
| latin | 40.1% | 60.0% |
| welsh | 16.4% | 17.6% |
| scottish-gaelic | 18.0% | **0.0%** |
| breton | 39.4% | **0.0%** |

Patterns the dual reading surfaces that the single lex-side
reading hid:

1. **Wiktextract-ingest denominator bias** (modern-english) — lex
   F is denominator-collapsed by ~1.3M common-noun etymons. F₂'s
   bundle-only denominator (2,485 subjects) gives the real
   deploy-ready coverage. Same pattern will hit any language that
   gains a bulk wiktextract slice ingest in future.
2. **Tier-4 phonology rule firing** — wyrd-98cs's phonology-rule:v1
   source contributes 471 modern-english + 1,643 OE + 389 OW + 329 ME
   reflexes to the bundle, all invisible to lex-side F. F₂ counts
   them by reading the bundle directly.
3. **Cluster-sibling languages with 0% F₂** — scottish-gaelic and
   breton both show F₂ = 0% because they share a `celtic_mix`
   sibling with welsh / irish / etc. but the bundle's era_reflexes
   are keyed by chain-target, and the celtic cluster doesn't have
   stops at scottish-gaelic / breton (only welsh / irish / old-irish
   / old-welsh). NOT a bug — it's the chain config; flagged for
   future wyrd-pmne work on Tier-4 visibility.

Implementation: ``_bundle_era_reflex_coverage(bundle, language,
sibling)`` walks bundle subjects, counts those where sibling is
populated AND any word carries ``era_reflexes[language]`` with a
non-empty list. Includes all source tags (cluster / descent /
period-form / phonology-rule:v1) so wyrd-98cs Tier-4 coverage
finally surfaces in the metric.



### 2026-05-11 — wyrd-m032 (modern-english spelling-variant forms mining)

Closes the dashboard's largest single-cell gap surviving wyrd-r1ks:
modern-english E (Spelling-variant coverage) at 0.0% on 1.4M
lemmas, 29.2% of bundle. Same shape as wyrd-r1ks — the
``mine-wiktextract-forms`` pipeline had been run on welsh, irish,
scottish-gaelic, OE, ON, etc. but **NOT** on the modern-english
slice (``sources/wiktextract_english.jsonl``, 2.8GB, 1.47M entries)
despite that slice carrying rich plural / comparative form arrays.

Fix: ran ``wyrd kenning lexicon mine-wiktextract-forms --apply
sources/wiktextract_english.jsonl``.

| layer | language | before | after |
|-------|----------|-------:|------:|
| lex DB | modern-english variants | 0/1,376,099 (0.0%) | **485,400/1,376,099 (35.3%)** |

Per-run stats:

* 1,465,676 entries walked → 967,982 form candidates total
  (703,929 processed and written + 264,053 filtered as
  table-scaffolding / verbal-conjugation noise)
* 644 etymons missing (entries whose canonical headword isn't in
  the lexicon — 0.04% miss rate)

The noise filter inherited from wyrd-r1ks already catches
``past`` / ``infinitive`` / ``preterite`` / ``participle`` /
``gerund`` / ``supine`` for English verb conjugations, so the leak
that drove the round-1 wyrd-r1ks fix doesn't recur here — what's
left after filtering is plurals, comparatives, superlatives, and
genuine spelling variants.

Sample modern-english variants now pooled:

```
abbess  → abbesses (plural)
ancient → ancients (plural), more ancient (comparative),
          most ancient (superlative)
mouse   → mice (plural)
```

The variants pool feeds the runtime's ``--spelling-variety`` knob:
the English culture (which heavily reuses modern-english morphemes
in synthetic place-name generation) now has 485K real variant forms
to draw from at non-zero spelling_variety, where pre-fix it had zero.

Per-culture perfect-rates unchanged after rebuild-proportions —
the variant pool is a generation-time enrichment, not a corpus
metric. The win is in generation diversity at non-zero
spelling_variety.



### 2026-05-11 — wyrd-gf28 (modern-english inflection rules)

Closes the dashboard's #4 weakness from the wyrd-vsvi audit:
modern-english D (Inflection coverage) at 0% despite the bundle
having 1.4M modern-english etymons via the wyrd-dxu2 Kaikki ingest.
Root cause: ``INFLECTION_RULES`` in ``lexicon.py`` had rules for
6 languages (OE/ON/OF/ME/NF/welsh) but NOT modern-english.

Added conservative rules:

| suffix | label  | risk |
|--------|--------|------|
| ``-ed`` | past   | low — false-positive stems ('sh' from 'shed') usually aren't verb etymons, so link-lemmas' EXISTS check rejects them |
| ``-ing`` | gerund | low — same: stems like 'str' from 'string' aren't verb etymons |

Re-ran ``link-lemmas --apply``:

| language | before | after |
|----------|-------:|------:|
| **modern-english** | 0 (0.0%) | **42,495 lemmas (3.3%)** |
| middle-english | 4.2% | 4.7% |

Round-2 review fix: silent-e collisions (``hoped`` → ``hop`` instead
of ``hope``) caught by Gemini. Extended the ``INFLECTION_RULES``
schema to support a 3-tuple ``(suffix, label, restore_suffix)``:
the stripped stem plus ``restore_suffix`` is the PREFERRED candidate,
the bare stem is the fallback. For modern-english:
``("ed", "past", "e")`` tries ``stem + "e"`` first (catches hoped→
hope), falls back to ``stem`` (catches walked→walk where no
``walke`` lemma exists). The silent-e restore lifted ModE coverage
from 1.9% (bare-stem only, where 'hoped' had been linking to 'hop')
to 3.3% (silent-e preferred, where 'hoped' correctly links to
'hope' and the additional verb-pairs the bare stem missed —
'baked'/'liked'/'loved'/etc. — also get correctly linked).

DEFERRED rules (too risky given 1.4M ModE etymon denominator):
- ``-s`` / ``-es`` plural: many natural -s lemmas (is, this, pass)
- ``-er`` comparative: conflicts with agent-noun -er
- ``-ly`` adverb: conflicts with adjective-final -ly (ugly, silly)

These would need richer rules with frequency-of-stem context to
avoid corrupting lemma rollups. Filed as wyrd-gf28-followup.

Sample of new links: impending→impend, neighing→neigh, bemused→
bemuse, dejeunered→dejeuner, beshivered→beshiver. Real morphology.


### 2026-05-15 — wyrd-j43l (post-epic deploy refresh)

Full pre-deploy enrichment chain rerun against the live DB before
re-exporting the bundle for production deploy:

* `mine-attestations --apply` — 1943 candidates, 0 new (idempotent)
* `project-period-forms --apply` — 1232 candidates, 97 new rows
* `link-lemmas --apply` — 0 new (idempotent — last big lift was
  wyrd-gf28 modern-english silent-e restore)
* `cluster-cognates --apply` — walked 139,044 roots, assigned
  cognate_id on 656,939 etymons (154,260 rows written)
* `classify-stratum --apply` per language:
  - welsh: 289 new, 31,067 skipped (already classified)
  - french: 14,975 new, 21,782 skipped (largest delta — most
    French etymons hadn't been stratum-tagged before)
  - old-english: 2,231 new, 70,151 skipped
  - old-norse: 328 new, 18,977 skipped
* `mine-wiktextract-forms <slice> --apply` for 8 slices:
  - welsh: 37,770 forms
  - irish: 242,972 forms (biggest single slice — Irish
    inflection-rich)
  - middle_english: 52,521
  - old_french: 22,515
  - scottish_gaelic: 22,529
  - breton: 2,511
  - cornish: 7,560
  - middle_irish: 689
  - **Total**: 389,067 form rows across non-OE/ON languages

**Bundle**: 34MB → 39MB (+5MB / +14.7%). 8,668 subjects
(unchanged), 10,187 canonical_decompositions, 244 fantasy_morphemes.
The enrichment payload is the new fields:

| field                       | subjects-with-this-field |
|-----------------------------|-------------------------:|
| era_reflexes                |                   13,964 |
| old_english_stratum         |                    4,453 |
| old_french_stratum          |                    1,351 |
| old_scandinavian_stratum    |                    1,218 |
| celtic_mix_stratum          |                    1,473 |
| old_english_original_script |                    1,957 |
| old_english_pronunciation   |                    3,774 |

Per-culture proportions vs prior snapshot (2026-05-09 wyrd-69s5):

| culture  | perfect | total  | rate    | Δ pp vs prior | Δ pp vs baseline |
|----------|--------:|-------:|--------:|--------------:|-----------------:|
| english  |   12383 | 17876  | 69.3%   |           0.0 |            +41.0 |
| scottish |    1452 |  2321  | 62.6%   |           0.0 |            +44.3 |
| welsh    |    1265 |  1916  | 66.0%   |           0.0 |            +50.9 |
| irish    |   16417 | 34041  | 48.2%   |           0.0 |            +38.2 |
| breton   |     183 |  1208  | 15.1%   |          -0.1 |              n/a |

(2026-04-29 Rando-port baseline: english 28.3%, scottish 18.3%,
welsh 15.1%, irish 10.0%, breton n/a.)

Perfect-rate flat is the right outcome: this epic enriched
existing morpheme subjects (era_reflexes, stratum tags,
multi-script renderings, variant forms) rather than adding new
subjects. The single_usages distribution within each proportions
JSON did shift — many fragments (Cliffe-, Letton-, Magna-) dropped
in count as more place names decompose via the canonical scholar
or canonical heuristic paths. Trend is canonical-pick density up,
single-usage fallback density down.

**Flagged for follow-up**: bundle has 0 `<lang>_english_shaped` and
`<lang>_transliteration` sibling fields despite 48,070 etymon rows
carrying english_shaped values and emission code present at
lexicon.py:6997. wyrd-vsrn Phase 2c was supposed to wire this up;
the bucket-population path is short-circuiting somewhere. Filing
as a separate ticket — does not block deploy.

**Caught at deploy-gate**: `test_explainer_decomposes_single_word_manorial_affix`
failed on the first re-export because the enrichment added enough
short morphemes (`Ca-` OE derivational + `-ry` general) that
"Castle Cary" now perfectly decomposed at export time, the
tiebreaker emitted a canonical pick (`castle + Ca + ry`), and the
canonical pick was overriding the runtime Norman-manorial-affix
detector's `castle + Cary (Norman manorial family)` synthesis.
Fixed in `collect_canonical_decompositions` by skipping picks for
toponyms whose final whitespace-split token matches a known Norman
family name (39 surnames in `norman_manorial_families.json`) and
the name has ≥2 tokens. Bundle's canonical_decompositions count
dropped 10,187 → 10,168 (-19) — the manorial-shape skips. All 8
manorial-affix tests pass; all 2,753 tests in the suite pass.


### 2026-05-24 — wyrd-zzli (proportions re-emit after structure filter)

Re-ran `rebuild-proportions` for all 5 cultures after the wyrd-zzli
filter landed in `_encode_structs` (PR #346). The filter drops
multi-word structures whose word slots are bare pre/post/inner
morphemes — the source of the user-reported `By Green` /
`Ton North` / `Ham Bishop`-shape ungrammatical names.

Structure counts collapsed per culture as the bad templates dropped:

| culture  | structures HEAD → NEW | bad-weight HEAD → NEW |
|----------|----------------------:|----------------------:|
| english  |             290 → 34 |       46.7% → 0.0%   |
| scottish |              49 → 16 |       17.9% → 0.0%   |
| welsh    |              74 → 18 |       31.7% → 0.0%   |
| irish    |             213 → 31 |       32.3% → 0.0%   |
| breton   |              13 →  5 |        5.3% → 0.0%   |

The bundle (`meanings.json`) was intentionally NOT re-emitted here —
the wyrd-ecjp phonological_vector data + wyrd-kutx event effects
are a separate deploy step. Re-emitting just the proportions keeps
this PR scoped to the wyrd-zzli structure cleanup.

| culture  | perfect | total  | rate    | Δ pp vs prior (wyrd-j43l) |
|----------|--------:|-------:|--------:|--------------------------:|
| english  |   13114 | 17876  | 73.4%   |                      +4.1 |
| scottish |    1558 |  2321  | 67.1%   |                      +4.5 |
| welsh    |    1335 |  1916  | 69.7%   |                      +3.7 |
| irish    |   18065 | 34041  | 53.1%   |                      +4.9 |
| breton   |     215 |  1208  | 17.8%   |                      +2.7 |

(The perfect-count rate gains come from corpus-quality improvements
between the wyrd-j43l snapshot and HEAD — primarily the wyrd-kutx
gloss-suppression / split events landed via PRs #343–346, and the
wyrd-ecjp phonological vector enrichment. The rate delta is a
matcher-side effect, not directly from the wyrd-zzli filter, which
only touches structure templates.)

Net effect on generation: the runtime structure picker now draws
exclusively from grammatically-consistent templates, so seeded
output across the entire SPA / Lambda / CLI surface no longer
produces the wyrd-zzli bug-shape names. Bit-stability with the
pre-fix output is intentionally broken (seeds map to different
names now); the wyrd-zzli runtime warning at NameGenerator init
no longer fires because the bundle's proportions carry no bad
templates to filter.


## How to record a new snapshot

After a bundle re-emit (`wyrd kenning lexicon export-meanings` →
commit), run `rebuild-proportions` for each culture and capture the
stderr line `culture=… perfect=… names=… saints=… total=…`:

```bash
for c in english scottish welsh irish breton; do
  .venv/bin/wyrd kenning rebuild-proportions "$c" \
    "wyrd/generators/kenning/data/${c}_place_names.json" \
    > /dev/null
done
```

Append a new `### <date> — <commit> (<context>)` section under
**Snapshots** with the resulting table. Don't rewrite older snapshots
— the trend across them is the point.
