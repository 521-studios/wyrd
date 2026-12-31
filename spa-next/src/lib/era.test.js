// wyrd-qc0g: unit tests for the family × era reflex-grid helpers. These are
// pure functions on the era_grid payload (wyrd-lftl); svelte-check only
// type-checks, so the fold-match + de-accent behavior is pinned here.
import { describe, it, expect } from 'vitest';
import {
  deAccent,
  cellForSurface,
  cellById,
  hasEraGrid,
  pronForSurface,
  eraBadge,
  primaryGloss,
  glossForSurface,
  isGlossDrift,
  eraAxis,
} from './era.js';

// A stand-in label fn matching the production languageLabel for the tags under
// test: 'modern-english' → 'Modern' (so it aliases the default fold-in, as it
// does live), everything else title-cased ('old-english' → 'Old English').
const label = (t) =>
  t === 'modern-english'
    ? 'Modern'
    : t.replace(/(^|-)([a-z])/g, (_, sep, c) => (sep ? ' ' : '') + c.toUpperCase());

// A morpheme shaped like the backend ships (era_grid: families → stages →
// forms). Keyed by hyphenated canonical language tags.
const STAN = {
  usage: 'Stan-',
  era_grid: [
    {
      family: 'english',
      stages: [
        {
          language: 'old-english',
          forms: [{ form: 'stān', source: 'cluster', ipa: '/stɑːn/', reader_pronunciation: 'STAAN' }],
        },
        {
          language: 'middle-english',
          forms: [{ form: 'ston', source: 'cluster' }],
        },
      ],
    },
    {
      family: 'norse',
      stages: [{ language: 'old-norse', forms: [{ form: 'steinn', source: 'descent' }] }],
    },
  ],
};

describe('deAccent', () => {
  it('strips diacritics but preserves case and dashes', () => {
    expect(deAccent('Trebȳ')).toBe('Treby');
    expect(deAccent('-bȳ')).toBe('-by');
    expect(deAccent('-tūn-')).toBe('-tun-');
    expect(deAccent('Stāntūn')).toBe('Stantun');
  });
  it('is a no-op on plain ASCII and handles empty input', () => {
    expect(deAccent('Stoneton')).toBe('Stoneton');
    expect(deAccent('')).toBe('');
    expect(deAccent(null)).toBe('');
  });
});

describe('cellForSurface', () => {
  it('matches a surface to its cell folding accent + dash + case', () => {
    // accented original_script form, surface comes in de-accented + dashed
    const hit = cellForSurface(STAN, '-stān');
    expect(hit?.language).toBe('old-english');
    expect(hit?.cell.ipa).toBe('/stɑːn/');
    // de-accented + lowercased surface still matches the accented cell form
    expect(cellForSurface(STAN, 'stan')?.language).toBe('old-english');
  });
  it('resolves the right stage/family for a later-era form', () => {
    expect(cellForSurface(STAN, 'ston')?.language).toBe('middle-english');
    const norse = cellForSurface(STAN, 'steinn');
    expect(norse?.family).toBe('norse');
    expect(norse?.language).toBe('old-norse');
  });
  it('prefers the pinned _lang stage for a homograph surface', () => {
    // same surface "don" present in two families/stages; the pin disambiguates.
    const homograph = {
      usage: 'don',
      _lang: 'old-french',
      era_grid: [
        { family: 'english', stages: [{ language: 'old-english', forms: [{ form: 'don' }] }] },
        { family: 'norman-french', stages: [{ language: 'old-french', forms: [{ form: 'don' }] }] },
      ],
    };
    expect(cellForSurface(homograph, 'don')?.language).toBe('old-french');
    // with no pin, falls back to the first match (English, listed first).
    expect(cellForSurface({ ...homograph, _lang: undefined }, 'don')?.language).toBe('old-english');
    // pin is a SOFT preference: a pin whose stage has no matching cell still
    // falls back to the first match (surface drifted out of the pinned stage).
    expect(cellForSurface({ ...homograph, _lang: 'old-norse' }, 'don')?.language).toBe(
      'old-english',
    );
  });

  it('returns null for a surface in no cell, and for missing grid/surface', () => {
    expect(cellForSurface(STAN, 'nowhere')).toBeNull();
    expect(cellForSurface(STAN, '')).toBeNull();
    expect(cellForSurface({}, 'stan')).toBeNull();
    expect(cellForSurface(null, 'stan')).toBeNull();
  });

  it('honours an explicit _cellId pin over a surface-fold collision (rogd.7)', () => {
    // bǣre and bære fold equal — without an id pin BOTH would match and the
    // grid lit two cells. The recorded cell id picks exactly one.
    const collide = {
      usage: 'bǣre',
      era_grid: [
        {
          family: 'english',
          stages: [
            {
              language: 'old-english',
              forms: [
                { id: 'old-english:0', form: 'bǣre' },
                { id: 'old-english:1', form: 'bære' },
              ],
            },
          ],
        },
      ],
    };
    // the pin returns the EXACT cell regardless of which surface is live.
    expect(cellForSurface({ ...collide, _cellId: 'old-english:1' }, 'bǣre')?.cell?.id).toBe(
      'old-english:1',
    );
    // no pin → first fold-match wins (the pre-swap initial state).
    expect(cellForSurface(collide, 'bære')?.cell?.id).toBe('old-english:0');
    // a stale pin (id not in the grid) falls back to the surface match.
    expect(cellForSurface({ ...collide, _cellId: 'gone:9' }, 'bære')?.cell?.id).toBe(
      'old-english:0',
    );
  });

  // wyrd-i4jd: the backend stamps `active_form_id` — the id of the form actually
  // generated — so the UNSWAPPED highlight is by id, not a brittle surface fold.
  const COLLIDE = {
    usage: 'roth',
    era_grid: [
      {
        family: 'english',
        stages: [
          {
            language: 'old-english',
            forms: [
              { id: 'old-english:roth', form: 'roth' },
              { id: 'middle-english:roth', form: 'roth' },
            ],
          },
        ],
      },
    ],
  };

  it('honours active_form_id over a surface-fold collision (initial highlight)', () => {
    // two cells fold equal on "roth"; the backend id picks the EXACT one the
    // generator rendered, where a surface fold would pick the first.
    expect(
      cellForSurface({ ...COLLIDE, active_form_id: 'middle-english:roth' }, 'roth')?.cell?.id,
    ).toBe('middle-english:roth');
    // no active_form_id → first fold-match wins (legacy bundles).
    expect(cellForSurface(COLLIDE, 'roth')?.cell?.id).toBe('old-english:roth');
  });

  it('lets _cellId (a user swap) win over active_form_id', () => {
    expect(
      cellForSurface(
        { ...COLLIDE, active_form_id: 'old-english:roth', _cellId: 'middle-english:roth' },
        'roth',
      )?.cell?.id,
    ).toBe('middle-english:roth');
  });

  it('falls through to the surface fold when active_form_id is stale/missing', () => {
    expect(cellForSurface({ ...COLLIDE, active_form_id: 'gone:x' }, 'roth')?.cell?.id).toBe(
      'old-english:roth',
    );
  });
});

describe('cellById', () => {
  const grid = [
    {
      family: 'english',
      stages: [{ language: 'old-english', forms: [{ id: 'old-english:tūn', form: 'tūn' }] }],
    },
  ];
  it('returns the {family, language, cell} for a matching id', () => {
    const hit = cellById(grid, 'old-english:tūn');
    expect(hit?.family).toBe('english');
    expect(hit?.language).toBe('old-english');
    expect(hit?.cell?.form).toBe('tūn');
  });
  it('is null for a missing id, empty id, or empty grid', () => {
    expect(cellById(grid, 'nope:0')).toBeNull();
    expect(cellById(grid, null)).toBeNull();
    expect(cellById([], 'old-english:tūn')).toBeNull();
  });
});

describe('pronForSurface', () => {
  it('returns the matching cell when it carries sound', () => {
    expect(pronForSurface(STAN, 'stān')).toEqual({
      form: 'stān',
      source: 'cluster',
      ipa: '/stɑːn/',
      reader_pronunciation: 'STAAN',
    });
  });

  it('falls THROUGH a pronless matched cell to rendered_pron', () => {
    // The surface matches the ME cell ('ston'), but that cell has no ipa/reader
    // — must not blank the guide; fall through to the era render pron.
    const m = { ...STAN, rendered_pron: { ipa: '/stoːn/' } };
    expect(pronForSurface(m, 'ston')).toEqual({ ipa: '/stoːn/' });
  });

  it('returns an empty object (never null) when nothing has pron', () => {
    // matched cell pronless, no rendered_pron, no renderings to fall back on.
    expect(pronForSurface(STAN, 'ston')).toEqual({});
    expect(pronForSurface({ usage: 'x' }, 'x')).toEqual({});
  });
});

describe('hasEraGrid', () => {
  it('is true only when the morpheme carries at least one stage', () => {
    expect(hasEraGrid(STAN)).toBe(true);
    expect(hasEraGrid({ usage: 'x' })).toBe(false);
    expect(hasEraGrid({ usage: 'x', era_grid: [] })).toBe(false);
    expect(hasEraGrid({ usage: 'x', era_grid: [{ family: 'english', stages: [] }] })).toBe(false);
    expect(hasEraGrid(null)).toBe(false);
  });
});

describe('eraBadge', () => {
  const word = (...ms) => [ms]; // one word of morphemes

  it('is "as generated" when no morpheme carries an explicit era nor a distinct native form', () => {
    expect(eraBadge(word({ usage: 'Stan-' }, { usage: '-ton' }), label)).toBe('as generated');
    expect(eraBadge([], label)).toBe('as generated');
    expect(eraBadge(null, label)).toBe('as generated');
  });

  it('is "native" (D41) when a morpheme carries a distinct native rendered form', () => {
    // a native-default roll: each morpheme has a `rendered` (native) distinct
    // from its `usage` (modern bucket key), but no explicit era pin.
    expect(
      eraBadge(word({ usage: 'bo-', rendered: 'bol' }, { usage: '-combe', rendered: 'cumb' }), label),
    ).toBe('native');
    // a slot whose native == modern (rendered equals usage) carries no
    // distinction and doesn't tip the badge to 'native' on its own.
    expect(eraBadge(word({ usage: 'green', rendered: 'green' }), label)).toBe('as generated');
  });

  it('shows the single era when every morpheme shares one', () => {
    // an era render: all morphemes rendered_language old-english
    expect(
      eraBadge(word({ usage: 'Stan-', rendered_language: 'old-english' }, { usage: '-tun', rendered_language: 'old-english' }), label),
    ).toBe('Old English');
    // a swap pins via _lang
    expect(eraBadge(word({ usage: '-tun', _lang: 'middle-english' }), label)).toBe('Middle English');
  });

  it('is Mixed when eras differ, and folds in Modern for still-default morphemes', () => {
    // one morpheme swapped to OE, the other still default (modern)
    expect(eraBadge(word({ usage: 'Stan-', _lang: 'old-english' }, { usage: '-ton' }), label)).toBe(
      'Mixed (Old English, Modern)',
    );
    // two distinct explicit eras, none default
    expect(
      eraBadge(word({ usage: 'a', _lang: 'old-english' }, { usage: 'b', _lang: 'middle-english' }), label),
    ).toBe('Mixed (Old English, Middle English)');
  });

  it('ignores blank morphemes when resolving the badge', () => {
    expect(eraBadge(word({ usage: '  ' }, { usage: '-tun', _lang: 'old-english' }), label)).toBe(
      'Old English',
    );
  });

  it('collapses to the single era when the labels dedup to one', () => {
    // a modern-english pin maps to 'Modern' — same as the default fold-in, so
    // it is NOT 'Mixed (Modern)', just 'Modern'.
    expect(eraBadge(word({ usage: 'a', _lang: 'modern-english' }, { usage: 'b' }), label)).toBe(
      'Modern',
    );
  });

  it('lets _lang (a grid swap) win over rendered_language (an earlier render)', () => {
    expect(
      eraBadge(word({ usage: 'x', _lang: 'middle-english', rendered_language: 'old-english' }), label),
    ).toBe('Middle English');
  });

  it('resolves across multiple words (flattens morphemes_by_word)', () => {
    expect(
      eraBadge([[{ usage: 'Stan-', _lang: 'old-english' }], [{ usage: 'ton' }]], label),
    ).toBe('Mixed (Old English, Modern)');
    expect(
      eraBadge([[{ usage: 'a', _lang: 'old-english' }], [{ usage: 'b', _lang: 'old-english' }]], label),
    ).toBe('Old English');
  });
});

describe('primaryGloss', () => {
  it('takes the first sense of the first group, else the first flat meaning', () => {
    expect(primaryGloss({ meaning_groups: [['farm', 'enclosure'], ['hill']] })).toBe('farm');
    expect(primaryGloss({ meanings: ['stone'] })).toBe('stone');
    expect(primaryGloss({})).toBe('');
    expect(primaryGloss(null)).toBe('');
  });
});

describe('glossForSurface', () => {
  // a morpheme whose OE cell carries a (drifted) gloss
  const WORTH = {
    usage: '-worth',
    meanings: ['enclosure'],
    era_grid: [
      {
        family: 'english',
        stages: [
          {
            language: 'old-english',
            forms: [
              { form: 'worþ', source: 'cluster', gloss: 'enclosure' },
              { form: 'hirdels', source: 'cluster', gloss: 'hurdle' },
            ],
          },
        ],
      },
    ],
  };

  it('returns the matching cell gloss (the variant meaning)', () => {
    expect(glossForSurface(WORTH, 'worþ')).toBe('enclosure');
    expect(glossForSurface(WORTH, 'hirdels')).toBe('hurdle'); // the drifted cognate
  });
  it('returns empty string when the cell has no gloss or no cell matches', () => {
    expect(glossForSurface(STAN, 'stān')).toBe(''); // STAN cells carry no gloss
    expect(glossForSurface(WORTH, 'nowhere')).toBe('');
    expect(glossForSurface(null, 'x')).toBe('');
  });
});

describe('isGlossDrift', () => {
  const means = (...group) => ({ meaning_groups: [group, ['blackbird']] });
  it('is true only when both glosses are non-empty and share no meaning', () => {
    expect(isGlossDrift(means('enclosure'), 'hurdle')).toBe(true); // genuine drift
    expect(isGlossDrift(means('enclosure'), 'Enclosure ')).toBe(false); // case/space fold = same
    expect(isGlossDrift(means('farm'), 'farm')).toBe(false);
  });
  it('ignores wording: articles, punctuation, bracketed notes, extra meanings', () => {
    expect(isGlossDrift(means('bride'), 'A bride.')).toBe(false);
    expect(isGlossDrift(means('An otter (aquatic mammal)'), 'Otter')).toBe(false);
    expect(isGlossDrift(means('hood'), 'A hood; topographically a hood-shaped hill.')).toBe(false);
    expect(isGlossDrift(means('city, fort, stronghold'), 'city')).toBe(false);
    expect(isGlossDrift(means('a gate'), 'A hatch or gate')).toBe(false);
    expect(isGlossDrift(means('farm/settlement'), 'The settlement and yard')).toBe(false);
  });
  it('still flags a word that only appears inside a different meaning', () => {
    expect(isGlossDrift(means('stump'), 'A place with tree-stumps, a clearing.')).toBe(true);
    expect(isGlossDrift(means('oak'), 'oak grove')).toBe(true);
    expect(isGlossDrift(means('hill (steep)'), 'steep')).toBe(true);
  });
  it('compares with every meaning in the first group, but not later groups', () => {
    expect(isGlossDrift(means('Meadow', 'clearing', 'lea'), 'A clearing.')).toBe(false);
    expect(isGlossDrift(means('Way', 'Lane'), 'blackbird')).toBe(true);
    expect(isGlossDrift({ meanings: ['stone'] }, 'Stone')).toBe(false); // no groups
    expect(isGlossDrift({ meanings: ['stone'] }, 'hill')).toBe(true);
  });
  it('ignores a plural or possessive s', () => {
    expect(isGlossDrift(means('Monk'), "monks'")).toBe(false);
    expect(isGlossDrift(means("king's"), 'A king.')).toBe(false);
    expect(isGlossDrift(means('hills'), 'Hill')).toBe(false);
    expect(isGlossDrift(means('pas'), 'pass')).toBe(true); // ss is not a plural
  });
  it('never flags drift when the base (or variant) gloss is empty', () => {
    // a glossless morpheme must NOT false-flag every variant as drifted.
    expect(isGlossDrift(means(''), 'anything')).toBe(false);
    expect(isGlossDrift(means('something'), '')).toBe(false);
    expect(isGlossDrift(undefined, 'x')).toBe(false);
    expect(isGlossDrift(null, null)).toBe(false);
  });
});

// wyrd-rogd.12: eraAxis lays populated stages onto the family's fixed axis.
describe('eraAxis', () => {
  const ERA_STAGES = {
    english: ['old-english', 'middle-english', 'modern-english'],
    norse: ['old-norse'],
  };

  it('places populated stages on the full axis, null for empty slots', () => {
    const section = {
      family: 'english',
      stages: [{ language: 'old-english', forms: [{ form: 'tūn' }] }],
    };
    const axis = eraAxis(section, ERA_STAGES);
    expect(axis.map((c) => c.language)).toEqual([
      'old-english',
      'middle-english',
      'modern-english',
    ]);
    expect(axis[0].stage).toBe(section.stages[0]); // populated
    expect(axis[1].stage).toBeNull(); // empty slot
    expect(axis[2].stage).toBeNull();
  });

  it('falls back to populated stages when the family is unknown', () => {
    const section = { family: 'klingon', stages: [{ language: 'tlhingan', forms: [] }] };
    const axis = eraAxis(section, ERA_STAGES);
    expect(axis).toEqual([{ language: 'tlhingan', stage: section.stages[0] }]);
  });

  it('appends a present-but-unmapped stage after the canonical order', () => {
    const section = {
      family: 'english',
      stages: [{ language: 'late-modern-english', forms: [] }], // not in the axis
    };
    const axis = eraAxis(section, ERA_STAGES);
    expect(axis.map((c) => c.language)).toEqual([
      'old-english',
      'middle-english',
      'modern-english',
      'late-modern-english', // appended, not dropped
    ]);
    expect(axis[3].stage).toBe(section.stages[0]);
  });

  it('is null-safe for an empty/missing section', () => {
    expect(eraAxis(undefined, ERA_STAGES)).toEqual([]);
    expect(eraAxis({ family: 'english', stages: [] }, ERA_STAGES)).toEqual([
      { language: 'old-english', stage: null },
      { language: 'middle-english', stage: null },
      { language: 'modern-english', stage: null },
    ]);
  });
});
