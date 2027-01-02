# wyrd: lane document

For someone who takes a wyrd ticket with no history of the project. Checked on
2027-01-02 against wyrd `2c0843ebc616263601a0b6905891383a976859a6` (main) and
against the live AWS settings that day. Where this page and the code differ,
the code is right: fix the page.

Ticket ids: `wyrd-…` are in wyrd's own store, `bd_521Studios-…` in the studio
store. Both stores are private, and this repo is **public**. Unfixed security
problems, secrets, account numbers and anything about named people go in a
ticket, never in this repo, a PR or a review comment.

## What the lane owns

- This repo: the Flask API on one Lambda, the page in `spa-next/`, wyrd's own
  Terraform in `terraform/`, and the kenning place-name generator with its
  mining tools and data.
- The data buckets `521studios-<env>-kenning-runtime` (what the API serves) and
  `521studios-staging-wyrd-lexicon-bulk` (sources and papers).

Not owned here: CloudFront, certificates, DNS and the CloudWatch alarms
(521-infra), and athena with its language model (homelab-athena).

No other 521 app calls wyrd. One outside caller matters: AWS requests
`/api/kenning?count=1` on both sites every 30 minutes for the
`wyrd-<env>-check-failed` alarm. Tell 521-infra before changing that path or
its `count` parameter.

## Where to read what

| Question | Document |
|---|---|
| Which kenning document do I need? | [`KENNING_DOCS.md`](../KENNING_DOCS.md). Start here; it also lists the invariants |
| Build, test, worktree and flag rules | [`CLAUDE.md`](../CLAUDE.md) |
| Words used in this project | [`GLOSSARY.md`](GLOSSARY.md) |
| Mining a source, model settings | [`INGESTION.md`](../wyrd/generators/kenning/INGESTION.md) |
| Rebuilding the lexicon, exporting data | [`REBUILD.md`](../wyrd/generators/kenning/REBUILD.md) |
| Why something is the way it is | [`DECISIONS.md`](../wyrd/generators/kenning/DECISIONS.md), one entry at a time |

`DECISIONS.md` records intent and can lag behind. For what the system does
now (a limit, a default, whether something shipped), read the code.

## Staging and production

| | Staging | Production |
|---|---|---|
| Site | `wyrd.staging.521studios.com` | `wyrd.521studios.com` |
| Deployed by | every push to main, or by hand | by hand only, from main |
| Data file | full, about 213 MB | trimmed (`--generation-subset`), about 75 MB |
| Flags | all on | `enabled_feature_flags` in `terraform/variables.tf`: novelty, cohesion, rewind |
| Lambda versions kept | only the live one | the live one and the one before |

### State on 2027-01-02

- Production runs `5d0da1a7f8f817026fb85f0ed9edcaac5a3a5b18`, alias `live` =
  version 16, data `v/2026-12-31T18-13Z.db`.
- Staging runs `2c0843eb`, alias `live` = version 865, data
  `v/2026-12-31T17-52Z.db`.
- Main is one commit ahead of production: #962. It changes the **staging** job
  in `deploy.yml` and comments in `terraform/main.tf`. Nothing in it needs a
  production release.

### How code and data fit together

The Lambda doesn't contain the full name data. It reads `current.json` in the data
bucket, which names one data file. SnapStart freezes a started copy of the
Lambda at deploy time, so **each deployed version keeps the data that was
current when it was deployed**. Publishing data changes nothing on the site
until the next deploy of that environment.

So for a release with new data: publish the data first, then deploy. Code and
data go live together. If new code needs new data, never deploy the code first.

SnapStart stays on in both environments. Without it the full file timed out 4
of 4 times at the Lambda's 15 s limit, and production took 8 to 11 s to start
(wyrd-6u70). Every stored version costs about $6 a month, and unpruned versions
cost $413 in June 2026, so the prune steps in `deploy.yml` stay too. They are
allowed to fail without failing the deploy: look for `pruned v…` in the log.

### Releasing to production

Each production step needs Devon's yes, asked through pm-521-studios. Merges
are run by pm-521-studios, not by the worker.

1. Same commit on staging, checked there. Anything a user can see also needs
   521-design's PASS.
2. Write down the way back (next section) before changing anything.
3. Only if the data changed: export with `--generation-subset` (`REBUILD.md`,
   phase 3), then

   ```bash
   WYRD_PYTHON=.venv/bin/python bin/publish-runtime-db.sh --env production --source <file> --dry-run
   ```

   and again without `--dry-run`. Never publish the full staging file to
   production.
4. Check that main is exactly the approved commit, then

   ```bash
   gh workflow run deploy.yml --repo 521-studios/wyrd --ref main -f environment=production
   ```

5. Afterwards: `bin/smoke-check.sh wyrd.521studios.com`, which version `live`
   names, and the page at desktop and phone width.

### The way back

Write down both of these first. The AWS commands need `--region us-east-2`:

```bash
aws lambda get-alias --function-name wyrd-production --name live \
  --query FunctionVersion --output text --region us-east-2 --profile 521-Production-Admin
aws s3 cp s3://521studios-production-kenning-runtime/current.json - --profile 521-Production-Admin
```

- **API and its data together:** point the alias at the version before.

  ```bash
  aws lambda update-alias --function-name wyrd-production --name live \
    --function-version <version before> --region us-east-2 --profile 521-Production-Admin
  ```

  Today that is version 15 (data `v/2026-12-31T16-51Z.db`). The next production
  deploy deletes version 15, and 16 becomes the way back.
- **The page:** the alias doesn't touch it. Revert the PR on main and deploy.
  For today's release that is #960 (Rewind).
- **The data pointer:** if you went back with the alias, also put the old
  `current.json` back, or the next deploy picks the new data up again.
- **Staging:** there is no older version to go back to. Revert on main, or run
  `deploy.yml` for staging from a branch at the older commit.

The alias step comes from reading `deploy.yml` and the Terraform; nobody has
had to use it yet.

Never run `update-function-configuration --environment`: it replaces the whole
set of variables. To restart the Lambda, run the deploy.

## Before a merge

```bash
uvx ruff@0.17.1 format --check .     # CI's pinned version; see pyproject.toml
uvx ruff@0.17.1 check .
systemd-run --user --scope -q -p MemoryMax=8G -p MemorySwapMax=0 \
  .venv/bin/python -m pytest -n 4    # the cap is a house rule on ares
cd spa-next && npm ci && npm run check && npm test
```

- CI also runs a dead-code check (`vulture`); see `.github/workflows/ci.yml`.
- Known failures on ares that pass in CI: two in `tests/test_snapstart.py` (a
  package that isn't installed there) and seven in `savedStore.test.js` (Node
  26; CI uses 24).
- From a worktree, use the main checkout's environment with
  `PYTHONPATH=<worktree>`. Never run `pip install -e` from a worktree: it
  points the shared environment at that worktree for everybody.
- `pytest -k kenning` skips `test_rogd10_parity`, so it can be green while a
  scoring change is broken. Run the suite without a filter. If the change to
  the output is intended, renew the file with `WYRD_REGEN_PARITY=1`.
- Tests use fixtures and temporary databases. CI has no `~/.wyrd/lexicon.db`.
- After exporting new data, run `test_bundle_canonical_morphemes.py` and
  `test_kenning_realism_absolute.py` with `WYRD_RUNTIME_DB=<file>`.
- Check CI on the PR's actual head commit; the commands are in `CLAUDE.md`.
- Every code PR goes through the pr-review-loop skill, with the reviewers in
  `AGENT-REVIEWERS.md`. Don't add `.reviewers/config.json`: the skill would
  then ignore the settings in `AGENT-REVIEWERS.md` and switch two disabled
  reviewers back on.

## The lexicon

- `~/.wyrd/lexicon.db` on ares (about 4 GB) is the working database. It can be
  rebuilt from `data/mining/` in this repo plus `~/.wyrd/sources/`.
- Other sessions read it. Never rebuild on top of it: build a separate file
  with `--db` and `WYRD_LEXICON_DB`, compare, back up the live one, then swap.
- Some commands write to the live file by default. Pass `--db` every time.
- Rows in `data/mining/*.jsonl` refer to words as `language:form`, never by
  database id: ids change at every rebuild.
- Retire data by moving it to `data/mining/retired/`. Don't just delete it.
- A change to `data/mining/` reaches the live database only when somebody
  applies it there. The next export comes from the database, not from git.
  #961's fold of "town" into "tūn" is in both.
- When judging a data change, run it over the real data and count what moves.
  Unit tests didn't show 400 unwanted changes in #796.

## Mining

Nothing is being mined now. The big run over the scholarly sources finished on
2026-05-29. Searle 1897 is the one source left from it (wyrd-payp).

**Rules** (Devon, 2026-12-29, and homelab-athena):

- It runs on athena, on the `gemma4:26b` already loaded there, through LiteLLM.
  Never on Devon's work Mac, and not through athena's own Ollama: that would
  load a second copy, and there is no memory for it.
- Not between 02:30 and 04:30 UTC. Other jobs need the model then.
- One request at a time.
- The key is in the file `wyrd-litellm-key` on ares; the bd memory
  `wyrd-ollama-host` says where. Give the tools the path. Never print the key
  or put it on a command line.
- Watch the first records of any new kind of run. Long or dense prompts haven't
  been timed on athena.

**Start.** Set the three variables under "Required env (local LLM)" in
`INGESTION.md`, with `WYRD_LLM_API_KEY_FILE` set to that path, and pass
`--model gemma4:26b`, because some commands have their own default. Try it
first with `--limit 10`. For place names mentioned in a source:

```bash
.venv/bin/wyrd kenning lexicon mine-toponym-mentions-staged \
  --source <source_id> --provider ollama --model gemma4:26b --chunk-size 3000 \
  --capture-failures data/mining/phase2_failures/<run>.jsonl --skip-existing
```

For etymologies in a dictionary: `mine-llm sources/<id>.txt`.

**Check.** A run prints `[done/total]` lines. Look for the process, a growing
log and new rows, not only for a success message. A file in
`data/mining/phase2/` is written in one step when its source is complete.

**Resume.** `mine-llm` skips what it already has, so run the same command
again. `mine-toponym-mentions-staged` works per source. A source that was
interrupted leaves `data/mining/phase2/_inprogress/<source>.chunks.jsonl`, and
the command refuses to start on it until you choose:

- *Mine the whole source again:* delete that one file and run the command.
- *Keep what was found:* `recover-inprogress-chunks`. If the source had no
  finished file, the partial result now counts as finished, and
  `--skip-existing` will skip the rest of that source for good.

Never run `recover-inprogress-chunks` while anything is mining: it takes the
logs of running jobs too.

`~/521Studios/mining-recovery.md` is the history of the finished run. Don't
follow it: its commands use athena's own Ollama, and its advice on deleting
partial files is older than the in-progress log.

New sources wait in `~/521Studios/wyrd-source-staging/` until someone has
checked the text and the year in the file name. `sources/` isn't in git; its
only other copy is in S3, so run `~/.wyrd/bin/sync-source-texts.sh` after
adding one.

## Tickets

wyrd has its own beads store, synced to a private repo (`sync.remote` in
`.beads/config.yaml`). `bd dolt pull` at the start, `bd dolt push` after
changes. Never commit `.beads/issues.jsonl`. Run `bd` from the main checkout,
not from a checkout of an old branch: old branches can hold an old sync address.

About 335 tickets are open. Most date from April to July 2026 and nobody has
looked at them since, so before starting one, check whether it still applies.
Tickets with a comment headed "Handoff 2027-01-02" were checked on that day.

## What runs without a session

| What | When | Where | Who looks |
|---|---|---|---|
| Deploy to staging | every push to main | GitHub Actions | whoever merged |
| CI | every PR and push to main | GitHub Actions | the PR's author |
| Renovate | its own schedule | GitHub; list in issue #232 | nobody regularly |
| `wyrd-<env>-check` | every 30 minutes | AWS, set up by 521-infra | alarms go to the account's alarm topic |
| Collect review findings for wyrd | 03:30 UTC daily | devon's crontab on ares, `harvest-cron.sh` | nobody; see below |
| `dream-nightly.timer` | about 04:13 UTC daily | systemd user timer on ares | it sends each proposal to the owner it picks |

There are no scheduled mining runs, syncs or backups. The `~/.wyrd/bin/sync-*`
scripts are run by hand.

**The dream jobs.** `dream-nightly` reads the day's Claude sessions on the
whole box, wyrd's included, and sends each proposal to the session that owns
the repo. With no wyrd session it files a ticket in wyrd's store (label
`dream`), and the message itself is only logged as undelivered and named in its
report to mission control. The 03:30 job is an older one for wyrd only. It has
found nothing new in any run since at least 2026-12-22, and its result file was
last changed in June. Its log is `~/.dream/wyrd/harvest-cron.log`. Six reports
from November wait for Devon in `~/.dream/wyrd/review/pending/`.

**Dated jobs.** bd_521Studios-dab6w (2027-01-07) and bd_521Studios-90nv0
(2027-01-14) hold the exact commands. The second one deletes files and needs
Devon's yes on the day.

## Devon's decisions

| Date | Decision |
|---|---|
| 2026-05-03 | The MCP server waits: "punt MCP server to like last. not even interested in looking at it until we've got this polished." |
| 2026-05 | Right answers matter "far far more than expediency". Don't close real work to finish an epic. |
| 2026-05-17 | One scholarly attestation is enough to accept a place name: "as long as it's attested in one source, I'm fine with town names getting promoted." |
| 2026-05 | Sources of any year may be mined: we take facts, not wording. |
| 2026-05-16 | No Native American, Aboriginal, Māori, Hawaiian or Khoisan language as a culture to pick. Their loan patterns may inspire invented languages. |
| 2026-05-19 | Syncs to S3 are run by hand, not on a timer. |
| 2026-06 | Dashes are never part of a word's identity (D40, D45). |
| 2026-06 | Never cache anything for longer than one request. |
| 2026-06 | There are no users yet, so a correctness fix may change what a seed gives. Ask again after the launch. |
| 2026-06-23 | Rebuild beside the live lexicon, on ares. |
| 2026-12-29 | Mining runs on athena, sharing the loaded model. |
| 2026-12-31 | Rewind is on in production. |
| 2026-12-31 | wyrd keeps its own Terraform (bd_521Studios-t65j). |
| 2026-12-31 | Server code moves to Go or Rust in time. No new Python services, and ask before adding a dependency. |

## Traps

- SQLite: `LIKE` on a BLOB column matches nothing. The runtime data stores JSON
  as BLOBs, so use `CAST(data AS TEXT)`.
- SQLite: a bare column next to `MAX()` in one `SELECT` comes from the same row
  as the maximum. To compare the two, run two queries.
- `python -m wyrd.cli` does nothing and exits 0. Use `.venv/bin/wyrd`, or
  `python -c 'from wyrd.cli import main; main()'` from a worktree.
- The same seed gives different names on staging and production, because the
  data files differ (wyrd-1upt). To compare a site with a local file, set its
  defaults too: `WYRD_DEFAULT_COHESION=0.6`, `WYRD_DEFAULT_ERA=present-day`,
  `WYRD_DEFAULT_NOVELTY=0.1`.
- Dumping `data/mining/wiktionary-empirical.jsonl` or `_fantasy_morphemes.jsonl`
  from an enriched database writes derived pronunciations into the source data
  (wyrd-ejmu).
- Reflexes live in `data/mining/_reflexes.jsonl`. A rebuild without that file
  loses the common endings (-ton, -ham, -bridge).
- The bare `git stash` list is shared by all worktrees. Don't pop a stash you
  didn't make: `stash@{0}` is Devon's.
- Local `main` goes stale. Start worktrees from `origin/main`.
- POST requests through CloudFront need an `x-amz-content-sha256` header with
  the body's hash, or they get a 403.
- On ares, run one heavy job at a time, and keep big files out of `/tmp`: it is
  memory.
