# Decisions

## 2026-11-24 — More reference tabs for reading; Language QA keeps the project's one reference (#519)

**Decision:** the team asked to read more than one reference Bible beside the text
(relayed by Joel, who settled the details on 2026-11-24). A reviewer can add up to
three reference tabs beside the project's own, four in all, each showing a folder of
its own. They are for reading only. The project's reference Bible is unchanged: one
folder per project or collection (#289), kept by the engine, set from the first
reference tab or Settings > Language QA, and the only one Language QA checks
quotations against, counts OV occurrences in and builds related words from.
**Status:** merged to `main` on 2026-11-24 (PR #520, merge commit d3bbfa8), after
Joel tested the desktop app.
**How:** an added tab is a fixed panel id (`reference2` to `reference4`), because
every saved layout and every separate window is keyed by a known id. Its folder is
kept in the panel's saved state, in the project's workspace on this computer
(`localStorage`), per user. The engine keeps nothing: `languageQa.reference` takes
an optional `folder`, reads it through the same loader and disk cache as the
project's own, writes no setting and does not rebind Language QA.
**Because:** comparing against two versions meant changing the one folder back and
forth, and each change also changed what Language QA checked against.
**Rules out:** an added tab's folder reaching Language QA, the AI evidence path or
any check; a hub request naming a folder to read (refused: the folder is on the
engine's computer, and the caller would be another device); storing the added
folders in the engine's settings or a database; more than four without declaring a
window for each (a separate window cannot be made while the app runs).
**Not decided here:** #371's second reference (a bundled English BSB kept by the
engine, also feeding AI evidence). This stores nothing engine-side and does not block
it. Whether the added folders should follow a user to another computer is also open;
today they do not.
**Also in #519, not a policy matter:** the four side panels' header loses its drag
handle, its tools menu (Move to separate window, Dock left / right / above / below)
and its Close, and gains one "Move to separate window" icon. Placing a panel by
keyboard through the Dock entries goes with the menu; a tab still drags, and the tab
strip keeps Split right. Raised here so the loss is on record.

## 2026-11-23 — Sign in with ChatGPT as an optional AI provider (#506)

**Decision:** Benz asked for a ChatGPT account sign-in (relayed by Joel, 2026-11-23).
Settings > AI provider gains "ChatGPT account": a browser sign-in on OpenAI's own page
(its flow for open-source apps that run locally: PKCE, a loopback redirect, a one-time
client registration), after which Bridge's existing AI requests run on that person's
ChatGPT Plus or Pro plan instead of an API key. The API key providers are unchanged.
**Status:** merged to `main` on 2026-11-24 (PR #508, merge commit e7d88e8). A login is
a stop-and-ask item, so it waited on a branch for the maintainer's agreement; Joel
confirmed that agreement before the merge. It is not recorded on the pull request
itself, which carries no review.
**Because:** a team member who already pays for ChatGPT paid again per request through
an API key (about $5.40 a chapter of tN/tW review). A live test showed Bridge's strict
JSON review format is accepted under plan usage on the default model (BUILD_LOG,
2026-11-23). Not taken: OpenAI's reference client, whose licence is noncommercial and
excludes work "by or for a business, employer, or client"; the flow is written from the
documented protocol instead. Not taken: Gemini account sign-in, for which Google offers
third-party apps no route.
**Rules out:** a login for anything but this optional AI credential; the sign-in on the
import, check or open path; Bridge seeing or storing a password; falling back from the
plan to an API key without the person choosing it; using the ChatGPT identity as
Bridge's user identity (that is still a chosen name plus a device); and reading this as
a precedent for other account sign-ins, each of which is its own question.
**Known limits, none Bridge's to fix:** each person needs their own Plus or Pro plan
(a Free account is refused); OpenAI gives no way to read the remaining allowance; other
clients report a sign-in that has sat unused for hours failing to renew, which Bridge
answers by asking the person to sign in again.

## 2026-11-02 — Automatic app updates, enabled by default (#321)

**Decision:** Benz approved the optional GitHub update network path and asked for
automatic updates enabled by default, with a Settings opt-out and manual checks.
This supersedes #321's earlier click-only proposal. Windows checks at startup and
every six hours, downloads a newer signed stable release, and installs only on
normal app exit, after explicitly stopping the frozen sidecar. Offline failures
never gate startup, project open/import or QA. Disabling discards pending downloads.
**Rules out:** forced restarts during work, unsigned packages, login/token requirements
on client devices, automatic prerelease adoption, and extending this network exception
to translation/QA paths. macOS/Linux updates require separate desktop verification.
**Release prerequisite:** the maintainer holds the private updater key in GitHub
Actions secrets; public-key configuration, a signed release, and installed-to-installed
upgrade acceptance remain required before calling this release-ready.

Architectural and product decisions, newest first. Five lines each — this is a log, not
a design document.

Every entry answers: what was decided, why, and what it rules out. A decision with no
recorded reason gets re-litigated every few weeks, which is the thing this file exists
to prevent. Rejected ideas belong here too.

**Format**

```
## YYYY-MM-DD — Short title
**Decision:** what we are doing.
**Because:** the reason, including the alternative we didn't take.
**Rules out:** what this closes off, and what would have to change to reopen it.
**Revisit when:** a condition, or "not planned".
```

---

## 2026-09-11 — Bridge-private state gets a second per-project SQLite, not v15

**Decision:** The file-based Bridge-private stores (decisions, QA dispositions, audit
copies, progress, AI review, triage, issue resolutions, alignment history, metrics, team)
move into a new `bridge-workbench.sqlite3` beside the v14 semantic DB, with an append-only
`change_log`. translationCore-compatible files stay exactly as they are. A small app-level
`workspace.sqlite3` holds users, devices, the registry and a per-project rollup cache.
**Because:** the v14 DB's invariants (`RECORD_DEPENDENCY_TABLES`, `recovery_check`) are about
analysis records with a lifecycle; forcing decision tables into them weakens the tests that
protect staleness. A project folder must stay self-contained so a copied or shared project
keeps its review history, which rules out one app-level store as the primary.
**Rules out:** extending the semantic schema for non-analysis data; any Bridge feature that
needs the app-level DB to open a project. Long form: `docs/TEAM_ARCHITECTURE.md`.
**Revisit when:** the two databases need a cross-file transaction that the transaction
journal cannot provide.

## 2026-09-11 — Identity is a chosen name plus a device, never a password

**Decision:** Every recorded action carries a `user_id` and `device_id`. Locally a user
picks a display name at startup. In team mode an admin issues a join code that becomes a
per-device token. Roles are `project_admin`, `editor`, `reporter`. Historical `"human"`
rows stay as an explicit `legacy:human` actor and are not backfilled.
**Because:** the need is "who did it", not account security. Passwords add support cost for
field teams; username-only on a shared hub lets anyone act as anyone. A join code is the
smallest thing that makes attribution and roles real.
**Rules out:** password accounts and reset flows; reassigning past decisions to a named
user. Narrows #45 to this scope.
**Revisit when:** Bridge is hosted for people who are not already a known team.

## 2026-09-11 — The team hub is an optional sync peer, not the primary store

*Superseded 2026-10-23 for packaging only: the desktop sidecar now carries the hub server
(entry "The desktop sidecar carries the hub server"). The rest of this entry stands.*

**Decision:** Collaboration is an optional `bridge-engine --serve` hub that exchanges
per-project change-log events with desktops and serves a separate browser dashboard. The
first slice syncs decisions, findings, progress and assignments only. Scripture text never
travels through the hub. Hub code lives behind an optional `[server]` extra and is never in
the desktop sidecar.
**Because:** offline-first is an invariant (entry below). A device must keep working with
the hub unreachable, so the desktop's own databases stay authoritative and the hub merges
events with the existing `expected_revision` check. Keeping Scripture out preserves Stage
9B.3b as the only Scripture writer.
**Rules out:** client-server Bridge; the hub as a second Scripture writer; a dashboard the
desktop exe depends on. Narrows #46 and #47.
**Revisit when:** a team needs live co-editing of verse text rather than shared review state.

## 2026-09-11 — Ideas are issues; no proposal stage, no status labels

**Decision:** New ideas go straight to an issue using the Idea template. There is no
Discussions stage, no `status:proposed`/`status:accepted` gate, and no ceremony
between filing and working. Triage is the maintainer reading open issues, labelling
them by `effort:`/`area:`, or closing them with a written reason.
**Because:** the alternative considered was ideas-in-Discussions promoted to issues on
acceptance, which keeps the board short and true. On a two-person project that is more
bookkeeping than it buys: it needs Discussions enabled, three more labels, and a
promotion step that is really just the maintainer deciding — which they can do on the
issue itself.
**Rules out:** reading "issue exists" as "we agreed to do this". The board is now a
mix of committed work and unsorted ideas, and the labels are what distinguish them.
**Revisit when:** the open-issue count stops being readable in one sitting, or a third
person joins.

## 2026-09-11 — Work goes directly onto main; CI is the only gate

**Decision:** No branch protection, no required review, no CODEOWNERS. Commits land on
`main`. `.github/workflows/ci.yml` runs the frontend, engine and Rust suites on every
push to `main` and on every PR.
**Because:** with two people, a required second review is a queue of one, and the real
defect risk in this project is not "nobody looked" — it is that the Python analysis
engine had no automated test run at all. Fixing the gate was worth more than adding
process around the merge.
**Rules out:** relying on review as a safety net. Everything now depends on CI being
honest, which is why `golden-notice` warns rather than blocks and why a red run on
`main` is treated as a real failure rather than a formality.
**Revisit when:** a third person joins, or a defect reaches a translation team that a
second reader would plausibly have caught.

## 2026-09-11 — Offline-first is an invariant, not a default

**Decision:** No feature may require a network call, an account or a login on a path a
translator uses during normal work.
**Because:** the users are translation teams working in the field, often without reliable
internet. It is the product's actual differentiator.
**Rules out:** a hosted database as the primary store, server-side analysis, and
login-gated features. A collaborative Bridge has to be sync-based, not client-server.
**Revisit when:** never for the desktop app. A separate web product is a separate decision.

## 2026-09-15 — The workspace database gets its own versioned ladder

**Decision:** `workspace.sqlite3` is the third versioned schema (`WORKSPACE_SCHEMA_VERSION`),
alongside the semantic database (v16) and the workbench (v2). v1 is exactly the unversioned
`devices`/`users` the first cut created, kept as `IF NOT EXISTS` so an existing file is
adopted; every later change is a forward block. No CLAUDE.md carve-out.
**Because:** the alternative -- keep `CREATE TABLE IF NOT EXISTS` and call the database
disposable -- is false for one table: `users` and `devices` ids are stamped on immutable
workbench `change_log` rows, so they must persist. Consistency with the other two ladders
costs one more version number and ~80 lines; the first non-additive change then has a home.
**Rules out:** ad-hoc column checks in `workspace_repository.py`; recreating the identity
tables. Long form: `docs/TEAM_ARCHITECTURE.md` §4, `docs/BUILD_LOG.md` 2026-09-15 (#77).
**Revisit when:** never for the ladder itself; the *contents* are revisited when the hub
adds `hub_credentials`.

## 2026-09-16 — One local user per installation until after v1; the hub after v1

**Decision:** Bridge keeps a single local user per installation (the OS-seeded name,
editable in Settings) through the v1 release. No user picker at startup, no in-app
user switching, no per-user or owner-annotated dashboard. Hub login and sync (#80)
are taken up after v1. Identity plumbing (#78: required `actor_id`, roles enum,
`authorize()`) still lands, because rows written without it cannot be re-attributed.
**Because:** the maintainer wants v1 simple, and today's users are one person per
laptop. Every workbench row already carries a stable `user_id` and `device_id`, so
adding a picker later attributes new rows correctly without touching old ones.
**Rules out:** for now, #97 (local login, switch user, owner column) — closed as
deferred, not rejected; anything in the UI that assumes several users on one machine.
**Revisit when:** v1 has shipped and a team shares a machine, or the hub slice starts.

## 2026-09-24 — Language QA benchmark: AI review rows are the positives, contradictions are "maybe"

**Decision:** The Phase 2 benchmark treats every in-scope row of the IRV Round 2 and Pass 3 reports as a positive (maintainer instruction). A row the reports contradict (a disagreeing fix, a reversal, a Pass 3 confirmed house form) or a human verdict against it is "maybe". Nothing is a negative.
**Because:** these are the only labelled data there is. The alternatives were strict human-confirmed rows only (5 in Philippians) or waiting for human review. The Philippians Rejected rows answered a different question and are not ground truth.
**Rules out:** reading benchmark precision as accuracy against verified truth; it is agreement with the AI review, and `docs/LANGUAGE_QA_BENCHMARK.md` says so at the top.
**Revisit when:** a human-labelled set exists; it fills the reserved "negative" class.

## 2026-09-24 — The accuracy gate is local; the latency gate is in CI

**Decision:** `scripts/language_qa_benchmark.py --gate` runs locally before a rule change and its output goes in BUILD_LOG. `scripts/benchmark_language_qa.py --gate --cores 2` runs in CI.
**Because:** the IRV text and review reports live outside the repository and are not committed. The latency benchmark uses a synthetic project and runs anywhere.
**Rules out:** CI catching a precision regression by itself; committing the IRV corpus or the reports to make it do so.
**Revisit when:** a redistributable benchmark slice is approved for the repository, or a self-hosted runner with the corpus exists.

## 2026-09-24 — Language QA has one polled status channel, not engine push

**Decision:** One count-only `languageQa.status` poll (`languageQaInline.ts`) feeds the marks and the panel. It runs at 500 ms while a pass is active and backs off to 10 s when idle, and a local edit or decision nudges it.
**Because:** the sidecar reader (`sidecar.rs`) routes stdout only to a pending request id, so the engine cannot push. Adding push needs a Rust and protocol change, larger than this phase. The brief allows the polled fallback.
**Rules out:** per-component Language QA pollers, since the panel no longer polls.
**Revisit when:** the protocol gains server-initiated messages for any other reason.

## 2026-09-24 — An ignore expires when its rule or pack version changes

**Decision:** An "ignored" or "rejected" Language QA decision recorded under a different pack version or rule revision is not re-applied. The finding returns flagged `previouslyIgnored` for re-checking.
**Because:** the layered-rules brief requires it: a changed rule may now be right where it was wrong. The alternative, silently keeping old ignores, hides a changed rule's new findings.
**Rules out:** treating an ignore as permanent. Every `RULE_VERSION` bump sends existing ignores back for re-check.
**Revisit when:** per-rule revisions replace the pack-wide version as the only trigger (Phase 3 pack).

## 2026-09-24 — Language QA rules are bundled data, generated from the corpus

**Decision:** Tamil rules live in a JSON rule pack (`engine/language_packs/ta-irv/` since 2026-09-30, formerly `engine/tc_ai_bridge/language_packs/ta-irv/`), loaded once per process and self-tested at load: every rule's examples run through the real `scan_text`, and a failure refuses the pack. The pack is generated by `scripts/build_ta_irv_pack.py` from the IRV corpus and the review reports, and is committed.
**Because:** abstains and examples need numbers from the corpus, such as "அந்த தேச- bare 31, doubled 8". Hand-written Python rules had no record of where their exceptions came from. The alternative, a grammar engine, is far beyond what the benchmark can justify.
**Rules out:** rules edited in Python; match primitives outside the closed set in `docs/LANGUAGE_QA_RULE_PACK.md`; shipping a pack whose examples fail.
**Revisit when:** a second language pack needs a primitive the set lacks.

## 2026-09-24 — A project override may only narrow a bundled rule

**Decision:** `.apps/translationCoreAI/language-packs/ta-irv/overrides.json` may disable a rule, take it off inline display, or add abstains. Anything else is refused, listed in the pack's `problems`, and the rest of the override still applies.
**Because:** a project that widens a rule changes what the benchmark measured without the benchmark knowing. Widening, including enabling `integrity.digits-in-text`, is a pack change.
**Rules out:** per-project new rules and per-project inline promotion.
**Revisit when:** Phase 6 scoped ignores need a new override shape.

## 2026-09-24 — Every வல்லினம் rule is inline on the maintainer's sign-off, below the 90% floor

**Decision:** The four vallinam rules and the wrong-consonant rule are drawn inline. Each carries an `inlineSignOff` holding the precision it was signed off at (41.2% to 55.0% strict; 15.4% for manner adverbs; none measured for wrong-consonant). The gate fails a signed-off rule that falls more than 2 points below its sign-off. The 90% floor still applies to any rule without one.
**Because:** this was the maintainer's instruction: a false positive costs one Ignore, and Phase 6 learns from ignores. The measured precision is agreement with a minority-form AI review, not accuracy, so it understates the rules.
**Rules out:** reading "inline" as "90% precise"; promoting a rule inline without a recorded sign-off.
**Revisit when:** a human-labelled set exists, or the ignore rate on a rule shows it is noise.
**Superseded 2026-09-28:** a human-labelled set now exists; see "Inline means at least 0.90 human-labelled precision" below.

## 2026-09-24 — A bare ை/க்கு word before a hard consonant is a root noun when the corpus inflects it

**Decision:** The accusative and dative rules abstain on words the IRV corpus shows to be root nouns rather than case forms. For ை, that is a word whose +யை form is attested (படை→படையை). For க்கு, it is a word whose ‑ில் or +க்கு form is attested (கிழக்கு→கிழக்கில்). The list is computed by the pack builder and stored as a `notLexical` abstain with its counts.
**Because:** "படை" (army) ends in ை but is not an accusative, and it takes no வல்லினம். The maintainer asked for a rule, not a word-by-word list. Attested inflection is the evidence available offline.
**Rules out:** a morphological analyser; hand-curated exception lists for this shape.
**Revisit when:** the Phase 5 lexicon provides part of speech.

## 2026-09-24 — The names adapter is not a seed for the house-style proper-noun list

**Decision:** `housestyle.properNouns` ships empty, and the vallinam rules abstain on its members once Phase 6 fills it. The names adapter's majority forms were evaluated as a seed and rejected.
**Because:** its majority forms include common words (they are transliteration matches, not a name list), and it takes about 15 s per book, over the pack load budget.
**Rules out:** deriving the name list from the adapter at scan time.
**Revisit when:** Phase 6 builds the name pack from a curated source.

## 2026-09-24 — The persisted Language QA scan is its own workbench table, holding results before decisions

**Decision:** Language QA results persist in a new `language_qa_cache` table (workbench v4), one row per chapter. Each row holds every verse's raw findings keyed by the verse's text hash. Decisions are applied on every pass, never cached.
**Because:** the brief named `check_cache`. But every reader of that table (`load_check_cache`: USFM, names, QA report, triage, analytics) loads all of a book's rows, and 150 chapter payloads would ride on each of those reads. Caching before decisions means a decision rescans nothing, and a live edit rescans only the edited verse.
**Rules out:** storing Language QA sections in `check_cache`; decision state inside the cache key.
**Revisit when:** `check_cache` gains per-section reads.

## 2026-09-24 — The Language QA job stage runs outside `_checker_lock`

**Decision:** The check-job stage runs the Language QA book pass on the job's thread in its preflight. It is serialised with the background worker by Language QA's own pass lock, not by `_checker_lock`.
**Because:** the dispatcher takes `_checker_lock` for `verse.runChecks`, so holding it for a book pass would make a save wait seconds. This violates the performance contract. The brief asked for `_checker_lock`; the pass lock gives the same guarantee, one authoritative pass at a time, without that cost.
**Rules out:** a second concurrent Language QA worker; blocking the dispatcher on Language QA.
**Revisit when:** Language QA needs a resource that `_checker_lock` guards.

## 2026-09-24 — A collection QA run is offered after import, never started automatically

**Decision:** `collection.runChecks` runs only when the user clicks "Run QA on all N books". The button is on the dashboard, which is where a multi-book import lands. While a run is active the app is read-only: no editing, no book switching, no `checks.start`. Pause takes effect between books.
**Because:** the brief requires it. A whole Bible is 66 sequential book jobs on one worker thread, which is an unattended operation (measured wall time in BUILD_LOG). An automatic start would lock a translator out of the book they just imported.
**Rules out:** background whole-collection checking while a translator works; pausing mid-book.
**Revisit when:** checks run in a separate worker process that can yield to edits.

## 2026-09-24 — Export is gated by one function, and the override is a recorded decision

**Decision:** `export.aligned` and `export.nonAligned` consult `reporting.publication_gate(project)`. Its blocking items are open AI critical issues, open Language QA findings with severity high and confidence high, and tN/tW checks marked needs-discussion. With blocking items open, nothing is written until the reviewer ticks "Export anyway". The override is then recorded as a `kind='qa'` decision with key `export.override`, listing the items open at that moment, so it lands in `change_log`.
**Because:** the brief requires one gate definition fed by every source. The full book report takes minutes, so the export gate reads persisted state only. Blocking with an override keeps export possible while making it deliberate.
**Rules out:** an export that silently ignores open blocking findings; a hard block with no override; a second gate definition.
**Revisit when:** a team role model decides who may override (TEAM_ARCHITECTURE §5).

## 2026-09-24 — The lexicon's data budget: about 3 MB, bounded by frequency

**Decision:** `language_packs/ta-irv/lexicon.json` lists every IRV word seen at least 3 times (19,618 of 79,208 distinct forms, capped at `--top`, default 60,000). It also carries the 9,515 words common enough to suggest (at least 6 occurrences), their precomputed one-cluster deletion buckets (55k keys), and 151 curated pairs. It is 3.0 MB on disk, takes about 150 ms to parse, and adds about 15 MB of resident memory once loaded. It is loaded lazily, off the dispatcher.
**Because:** the LQA-1 100 KiB budget was for runtime source, not data. The performance contract caps added RSS at 50 MB and startup at 200 ms, and a lazy load adds nothing to startup. A word left out of the list is by definition rare, which is the only thing the rule asks of it. Precomputing the buckets is what keeps a lookup a dict read.
**Rules out:** shipping the full 79k-form table or building buckets at load.
**Revisit when:** a second language pack needs a lexicon, or the frozen build's per-launch extraction makes 3 MB noticeable.

## 2026-09-24 — The lexicon is never updated from decisions

**Decision:** Translator decisions on lexicon findings (a Use, a false positive) are listed by `scripts/lexicon_feedback_report.py` for a person to fold into the curated corrections. Neither the engine nor the scan ever writes the lexicon.
**Because:** the brief, and `passage-aware-semantic-alignment.md` §31: learning may improve ranking, never become an unconditional rule. A decision is one reviewer's call at one verse, while the curated map is a hard rule applied everywhere.
**Rules out:** automatic lexicon growth; a decision silently becoming a `known-misspelling` pair.
**Revisit when:** not planned. House-style learning (Phase 6) narrows and ranks, and it is a separate mechanism.

## 2026-09-24 — House style is learned from decisions, and may only narrow or rank

**Decision:** The project's house style is derived from translator decisions by a visible, deterministic learner (`housestyle.py`).
- Three ignores of one (rule, word) in a book, with no Use since, create a learned `word-in-book` entry at once, with its evidence and an Undo.
- Project scope and rule disabling are only ever *proposed*.
- Three Uses of one suggestion rank it first.

An entry may hide findings, add list members, reorder suggestions, or propose a disable. It may never add or widen a match, change a severity, or make a rule inline.
**Because:** the maintainer asked that "the system will learn from its mistake" (2026-09-24). The brief and §31 require that learning improve ranking and never become an unconditional rule.
**Rules out:** hidden models; auto-applied project-wide changes; learning that widens what is flagged; silently raising a rule's benchmark precision (house-style hides are reported separately).
**Revisit when:** a team role model decides who may accept project-wide proposals.

## 2026-09-24 — House-style scopes, thresholds and storage

**Decision:** There are four scopes: `word-in-book`, `word-in-project`, `rule-in-book` and `rule-in-project`. The thresholds are 3 ignores to learn, 2 books to propose project scope, 20 decisions at an 80% ignore rate to propose a rule disable, and 3 Uses for a preference. Entries are `human_decisions` rows of kind `housestyle`. That kind needed workbench v5, a table rebuild to widen the kind CHECK constraint, with a data-preservation test. A project scope is written into every materialized book. Remove and Undo write a new state and never delete. An undone pair is never re-learned.
**Because:** the brief's thresholds. Per-book rows keep every scan reading only its own workbench. A second table would duplicate the decision machinery (sync, change_log, history) the decisions table already has.
**Rules out:** deleting house style; a project-scope store outside the books (a lazy book misses an entry until it is accepted again, documented in LANGUAGE_QA_HOUSESTYLE.md).
**Revisit when:** the team hub (TEAM_ARCHITECTURE §7) gives a project-level store.

## 2026-09-24 — Language QA states its own boundary, permanently

**Decision:** Every Language QA status carries a structured `coverage` from `language_qa.coverage()`: the categories it checks, and the ones it never checks (agreement, pronoun/number shifts, meaning shifts, omissions/additions, textual basis, theology). Each item is in Tamil and English, and the statement names a hand-off doc. The panel shows it whenever it is open, not behind a disclosure. The out-of-scope list is a permanent boundary of the offline engine (LANGUAGE_QA_PLAN LQA-3), not a backlog.
**Because:** a clean text-only scan says nothing about meaning or agreement. The brief (Phase 7) requires the boundary to be visible, so a clean result is not taken for a review.
**Rules out:** offline heuristics for the out-of-scope items; a "Coverage details" disclosure that hides the boundary; English-only wording for a Tamil team.
**Revisit when:** a native reviewer has checked the Tamil strings (pending), or a project supplies its own hand-off procedure. **Superseded in part (2026-10-09):** the statement now sits behind an (i) in the panel's header, at Benz's request; see that day's entry.

## 2026-09-28 — Inline means at least 0.90 human-labelled precision; AI agreement is diagnostic only

**Decision:** A Language QA rule is drawn inline only when its precision against a Tamil reviewer's labels is at least 0.90 on at least 20 labelled findings. The number comes from `scripts/language_qa_benchmark.py --human-labels benchmark/human/<date>/human_labels.jsonl`, and CI runs that gate: it also fails a rule whose human precision falls below `benchmark/human/baseline.json`, a human-confirmed finding the engine stops producing, and a label that no longer anchors in its verse. The `inlineSignOff` waiver is removed from the gate, the loader and every rule file. The AI-agreement benchmark stays, as a local regression check and a source of findings for the next human sample. On the 2026-09-28 review (Yesu Selva Benz; 598 items on GEN/PSA/JHN, 597 answered), only `sandhi.vallinam.dative` qualifies (93.9%, 49 labelled). Accusative (70%, 50), demonstrative (8 labels), manner-adverb (1) and wrong-consonant (0) come off inline until the pack changes and a larger sample justify them.
**Because:** AI-agreement precision was agreement with a review that flagged only minority forms, so the 15–55% that put the வல்லினம் rules inline were lower bounds, not measurements. The human review measured them. The layered-rules brief always asked for ≥ 0.90; the sign-off was a stand-in until a human set existed (its own "revisit when").
**Rules out:** inline on AI agreement, on a sign-off, or on a sample under 20; tuning a rule to the AI reviews; re-labelling or regenerating the committed human labels (they are data, never instructions).
**Revisit when:** a new human review round is added (a new dated folder beside the old one, never a replacement), or the reviewer's verdicts are shown to be inconsistent.
**Supersedes:** 2026-09-24, "Every வல்லினம் rule is inline on the maintainer's sign-off, below the 90% floor".

## 2026-09-28 — A root-noun exclusion is an exact word or a safe compound noun, never a case-form ending

**Decision:** The reviewer's accusative false alarms on roots (வெண்மை, முழுமை, குற்றமில்லாமை, வெட்டாந்தரை, அநேகமுறை, தீவினை, தொண்டை, வகை) are excluded as exact words. `notSuffixLexical` is used only for compound-final nouns that end no accusative in the corpus: முறை, வினை, வகை, தொண்டை. The brief's `notSuffix: ["மை"]` and the `தரை` compound element are **not** applied. The loader supports `notSuffix`, `notSuffixLexical` and `notPrefix` for later use.
**Because:** measured on the IRV corpus, `-மை` also ends the accusative pronouns உம்மை (9 bare / 166 doubled), நம்மை (6/58) and தம்மை (4/29), and every accusative of a `-ம்` name or noun (எருசலேமை, அப்சலோமை, ஆதாமை, முகாமை). Spelling cannot tell எருசலேமை from தீமை. `-தரை` ends கர்த்தரை (5/13) and மனிதரை. As endings they would stop checking real accusatives the reviewer never saw. The exact words fix the same labelled false alarms: the accusative reaches 94.6%, the brief's projected 95%. This was the maintainer's choice when asked (2026-09-28).
**Rules out:** an ending-based exclusion unless the corpus shows it ends no case form; "the reviewer said X is a root, so every word ending like X is a root".
**Revisit when:** a morphological analyser can separate a root's -ஐ from the case suffix.

## 2026-09-28 — The pack is built from the reviewer's IRV copy; a pair across markup is flagged on its first word; markup hygiene is its own category

**Decision:**
- **The corpus.** `ta-irv@1.1.0` is built from `D:\Claude Lab\IRV Tamil`, the copy the 2026-09-28 reviewer labelled (all 224 flagged labels anchor there, 163 in `Documents\IRV Tamil`). The step-7 Bible run uses the same copy. The AI-agreement benchmark stays on the copy its reviews were made against.
- **Pairs across markup.** A வல்லினம் pair that straddles a poetry line (`\q`) or lifted inline markup is flagged on its first word, with the fix confined to that word. Before, it was dropped and counted as a limitation. It is still dropped when the first word itself is split by markup.
- **The `usfm` category.** A new category, `usfm` (layer integrity), holds `integrity.space-before-note-end`: severity low, panel-only, reworded as "markup formatting, not a text error".
**Because:**
- **The corpus:** the maintainer chose the corrected copy (2026-09-28).
- **Pairs across markup:** the reviewer confirmed that both sampled poetry-line pairs (PSA 135:21, 143:11) need doubling.
- **The category:** the reviewer rejected all 15 sampled note-end spaces as text errors ("USFM formatting").
**Rules out:**
- comparing the new Bible-wide finding count with the old 7,401 as like-for-like: the text changed too, so the before/after is also measured on the new copy;
- drawing a finding over markup.
**Revisit when:** the maintainer declares one IRV copy canonical for every tool.

## 2026-09-28 — `lexicon.rare-near-common` is off by default; `lexicon.known-misspelling` is inline

**Decision:**
- **`rare-near-common`.** It ships disabled (`RuleMeta.enabled=False`). Its 21 reviewed false alarms are `protected` words in `lexicon.json`, never flagged by either lexicon rule.
- **`known-misspelling`.** It is inline. The 43 human-confirmed pairs are kept in the curated map without the frequency filters that guard AI-review pairs, and are listed as `humanConfirmed`.
- **Re-enabling `rare-near-common`** needs two things: a morphology filter (never propose a form that is itself an attested inflection: -ஆள்/-ஆல்/-ஆன்/-ஆர் endings, -ையும் …), and at least 0.90 on a new human sample of at least 20.
**Because:** the 2026-09-28 reviewer marked all 21 sampled rare-near-common findings wrong, since each suggestion was another real word (a gender/tense contrast, வாள்/வாழ், காலை/காளை, a name). They confirmed all 43 known-misspelling findings.
**Rules out:** re-enabling rare-near-common by tuning `MAX_DISTANCE` or the rarity thresholds alone; learning protected words or pairs from decisions (the lexicon is still never updated from decisions).
**Revisit when:** a morphology filter exists, or a project wants the audit as a panel-only report.

## 2026-09-29 — A rule may be inline on its whole population, when that is under 20

**Decision:** A Language QA rule may be drawn inline when either:
- **(a)** at least 20 of its findings are human-labelled, at ≥ 0.90 combined precision over the review rounds; or
- **(b)** every finding it produces in the whole collection has a confirming human label, and none of its labels is wrong.

**How (b) is checked:**
- **The population file.** `benchmark/human/population.json` is written locally from the full corpus (`--write-population --irv-dir`), because CI has no corpus. It records each small rule's findings and a hash of the rule's definition.
- **The gate.** It fails a (b) rule whose definition changed since the file was written, or whose findings are not all confirmed.
- **Confirming labels.** A TP or SPLIT label, or an abstained MISSED row, at the same verse, overlapping the finding.

**Under (b) today:**
- inline: `typo.suffix.dropped-tha` (2 of 2) and `sandhi.vallinam.wrong-consonant` (1 of 1);
- panel-only: `typo.divine-name.vowel-drop` (5 of 11) and `dative-stem` (4 of 13), until the rest are labelled.

**Promoted under (a)** with both rounds: demonstrative (24, 100%), manner-adverb (21), direction (25), `common/spacing.extra` (23).

**Because:** the ≥ 20 rule cannot be met by a rule whose whole-Bible population is under 20. For such a rule, labelling everything is a stronger claim than a sample (brief, round 2).

**Rules out:**
- (b) on a sample;
- (b) with a stale population;
- (b) with any false positive among the labels.

**Revisit when:** the collection grows beyond the IRV (a new book's findings are unlabelled, which the gate reports as incomplete coverage once the population is rewritten).

## 2026-09-29 — A misspelling pair is trusted only when a human confirmed it

**Decision:**
- **Provenance.** Every pair in the lexicon's `deprecated` map carries a provenance: `human` (confirmed in a review round) or `ai-review` (from the Round 2 / Pass 3 CSVs only).
- **What each provenance gets.** `lexicon.known-misspelling` reports a human pair at high confidence and inline. It reports an ai-review pair at medium confidence, panel-only, with "awaits human confirmation".
- **Rejected pairs.** Pairs the reviewer rejected are removed, and their wrong side becomes a `protected` word.
- **Unsure pairs.** Pairs the reviewer was unsure of stay ai-review and go into the next sample.
- **Fragments.** Single-grapheme tokens are not counted as words unless they are real monosyllables.
**Because:** round 2 found 4 of 8 sampled pairs were not misspellings but meaning or style changes inherited from the AI rows: திடமனதாயிரு→திடமானதாயிரு changes meaning; கவனிக்காதே→கவனிக்காமல் turns an imperative into a participle; பூட்டுக்களையும் is a valid plural; பெருந்தொனியாய்→ஆக is style. The human-confirmed pairs are 47 of 47.
**Rules out:** an AI-review pair drawn inline; an AI-review pair at high confidence; learning pairs from decisions.
**Revisit when:** a review round confirms or rejects the remaining ai-review pairs (135 today, 30 of them from reports added on 2026-09-29).

## 2026-09-29 — தான் after a case form: offer the pronoun first, the clitic second

**Decision:** `sandhi.clitic.fused` is disabled. The வல்லினம் rules no longer abstain on தான் (or ஆவது, which starts with a vowel and so never triggers them). A bare `X தான்` after a case form is flagged with two ranked suggestions:
- rank 1, `Xத் தான்`: the reflexive pronoun, written apart with doubling;
- rank 2, `Xத்தான்`: the clitic, written fused.

The finding is medium confidence, with the message "தான்: பிரதிப்பெயர் என்றால் பிரித்து ஒற்றுடன்; ஒட்டுச்சொல் என்றால் ஒட்டி". The mechanism is a rule-level `contexts` entry in the pack, a next-word condition with its own confidence, message and ranked alternatives. The spaced clitics கூட, மட்டும், போல, என்று, என, எனும் keep the abstain.
**Because:** all six `sandhi.clitic.fused` findings in round 2 were the pronoun (David, Jonah, the offerer), which the reviewer writes separately with doubling (பெட்டிக்குத் தான், தேவனுக்குத் தான்). Round 1 established that the clitic is written fused (அதைத்தான்). So a bare `X தான்` is always a defect, and which fix is right depends on syntax the engine cannot see.
**Rules out:** choosing one form automatically; the clitic rule's fused-only suggestion.
**Revisit when:** a review round labels a batch of the new தான் findings (the next sample); if the clitic reading turns out common, reorder the suggestions per context.

## 2026-09-29 — Split words are curated pairs, not a heuristic

**Decision:** `lexicon.known-split` matches the lexicon's `splits` map as adjacent word pairs in each verse and suggests the joined form. It is high confidence, category word-joining, and inline under rule (b).
- **The map.** It holds only pairs a reviewer judged `SPLIT`: சு வரை → சுவரை (×4 in the Bible), நே போ → நேபோ (×7).
- **Protected tokens.** One-grapheme tokens judged a word, name or interjection (சீ, சோ, நோ, பை) are `protected`.
- **Retired.** The `word-joining.orphan-syllable` heuristic is retired.
- **Cache.** The chapter cache key now includes the lexicon fingerprint, split map included, so a rebuilt map rescans.
**Because:** the whole Bible has 23 single-grapheme non-words, of which 10 are real splits. The rest are names and interjections a heuristic would join.
**Rules out:** joining a fragment by rule; adding a split without a human verdict.
**Revisit when:** a review round finds splits of a different shape (more than two tokens, or not single-grapheme).

## 2026-10-07 — indic-qa's Tamil checker runs as a layer of ta-irv, over the OV dictionary
**Decision:** This replaces one line of the first 2026-10-07 indic-qa entry
below ("Rules out: running indic-qa's Tamil profile"). The maintainer asked for
everything indic-qa's `webapp` Tamil QA has and Bridge did not.
- **ta-irv stays.** Its JSON rules, its pack version (1.1.0, so no reviewer's
  ignore expires) and its rule ids are unchanged.
- **The layer.** `pack.json` gains an `indicQa` block. The vendored Tamil
  profile runs once per book over the BSI 1957 OV dictionary, in
  `ta-irv/dictionary/` through `scripts/sync_indic_qa.py`, at the same pinned
  commit. Its findings are 17 `indicqa.*` rules: catalogue in
  `indic_qa_tamil.py`, Bridge view in `ta-irv/indic_qa_rules.json`.
- **No duplicates.** A layer finding is dropped when the pack or the common
  rules flagged the same verse span in the same category, counting raw findings
  before decisions. In verse text the layer does not run the checks Bridge has
  (double space, zero width, repeated punctuation, space before punctuation, the
  யெகோவா/-வதற்கு defects). Digits, repeated words and a space before a note's
  end stay off, as the 2026-09-28 review decided.
- **Headings and footnotes.** The layer also checks section headings and
  footnote prose. A footnote finding has raw verse offsets, and its fix goes
  through the one verse writer. A heading finding offers no fix: its offsets
  index the heading, which no Bridge writer edits.
- **Unknown words.** One rarely used in the IRV (≤ 2×) whose best OV
  suggestion is a typing slip or a reviewed correction is
  `indicqa.lex.near-miss`. One that splits into two known words is
  `indicqa.lex.compound`. Any other unknown word is `indicqa.lex.unknown`, which
  is off.
- **Policy.** Phase-1 rules apply: everything is panel-only, and nothing is
  high severity with high confidence.
**Because:** measured on the IRV, 2,200–2,700 OV-unknown tokens per book are
mostly valid modern Tamil (honorific -ார், IRV-only words). The book cap is
3,000, so reporting them would crowd out everything else. The rare,
slip-shaped ones are about 10 per book and mostly real (யெகோவவை, கீல்→கீழ்).
A frequent form is house practice, as the OV dictionary's own REPORT.md says.
**Rules out:** a second Tamil pack; running the layer's checks over verse text
that Bridge already checks; applying a fix to a heading; turning
`indicqa.lex.unknown` on without counts; changing ta-irv's version for the layer.
**Revisit when:** reviewer labels exist for an `indicqa.*` rule (inline gate), or
a heading writer exists.
**Superseded in part (2026-10-12):** the version line. ta-irv is 1.2.0, and the
layer is one of the changes it records; see "Every ta-irv change ships as a new
pack version with a changelog" below.

## 2026-10-07 — indic-qa findings are drawn in the text by default, behind the reviewer's own threshold
**Decision:** Every enabled indic-qa rule (pa/ml/hi/or packs and ta-irv's
layer) is drawn in the verse text unless the reviewer's Settings > Language QA
threshold hides it. Two settings must both pass: a minimum measured reviewer
precision (0–100, default 0) and a lowest rule confidence (default low). A
rule nobody labelled has no measured precision and passes the slider.
Precision ships per pack as `rule_precision.json`, written by
`language_qa_benchmark.py --write-precision`. A finding now carries two
answers. `inline` is the reviewed flag and stays exactly as before. `drawn`
is what the text shows, worked out per request by `language_qa_drawn.py`.
**Because:** the maintainer of the indic-qa work (Benz) wants the reviewer to
see what indic-qa sees, as indic-qa's own editor shows it, and to narrow it
themselves. Flipping `inline: true` in the pack files instead would fail the
CI human gate for every rule with fewer than 20 labels, and Odia and Punjabi
have none. It would also erase the difference between "reviewed as reliable"
and "shown because the reviewer asked".
**Rules out:** treating `drawn` as review evidence. The human gate, the
2026-09-28 rule and CI still read only `inline`, and promoting a rule is still
a `rule_versions.json` edit with its own entry here. It also rules out
applying the threshold during a pass: it must never rescan, touch a cache key
or change a finding id.
**Supersedes:** the "panel-only" clause of "indic-qa findings are recomputed
per pass…" and the Policy bullet of the Tamil layer entry, as far as the
verse text goes. Both still hold for the reviewed `inline` flag.
**Revisit when:** a team shares one threshold (the hub, #46), or reviewers
find the default too noisy and want a different starting value.

## 2026-10-07 — Learned fixes come from the reviewer's own single-word edits, per book, and never touch a dictionary
**Decision:** When a saved verse edit replaces exactly one word and changes
nothing else visible, Bridge records (old → new) in the workbench
(`language_qa_learned_fixes`). Recurrences of the old word in the same book
become ordinary Language QA findings (`learned.replacement`, category
`learned`, blue dotted) offering the new word. Typing the word back retracts
the fix; Forget and Restore re-write the row. Settings > Language QA turns the
feature off. One tokenizer, `language_qa.word_occurrences` over the lifted
text, does both the recording and the offering.
**Because:** this is indic-qa's editor feature, and the reviewer's own change
is the most trustworthy suggestion Bridge can make. It is drawn inline as
project data, like the termbase.
**Rules out:**
- Writing the word into a dictionary file (NOTICE contract 2).
- Using indic-qa's `single_token_change` and per-profile `token_re` for
  recording. They disagree with Bridge's tokenizer about what one word is.
- Sharing fixes across a collection's books in this version. That would mean
  one fsync'd write per sibling on every edit, up to 65 for a Bible.
**Revisit when:** reviewers ask for a fix learned in one book to apply in its
siblings (the read side could merge the siblings' tables once per pass).

## 2026-10-07 — A scoped Language QA correction is one journalled edit per verse, within one book, confirmed first
**Decision:** "Use in this chapter / this book" changes the same finding
(same rule and text, or same rule for a warning) everywhere the last pass
reported it in that scope. Before anything is written, the reviewer sees
every place with its before and after. Each verse is then written by
`apply_scripture_edit`, the same call `verse.edit` makes, with its own
journal transaction, backup and verseEdits record. A
`language_qa_batches` row groups them for one Undo. A verse whose text
changed since the pass (its hash) is skipped and reported. Undo leaves alone
any verse edited after the batch. Ignoring across a scope writes no
Scripture: decisions, plus a house-style entry at book scope.
**Because:** the maintainer of the indic-qa work chose verse, chapter and book
scope (2026-10-07). The cross-book "whole Bible" scope indic-qa has was left
out deliberately.
**Rules out:**
- a scoped write across a collection's books;
- a free-text search-and-replace over Scripture: only findings of the last
  pass are touched;
- a new writer or journal format;
- correcting a heading or footnote finding from the verse panel.
**Revisit when:** the maintainer rules on whether a bulk Use is an
"alternative path for applying corrections" (CLAUDE.md stop-and-ask), or
asks for the cross-book scope.

## 2026-10-07 — A project word is a house-style list entry, applied after the scan
**Decision:** indic-qa's "Add to dictionary" is a house-style entry with
`list: "projectWords"`, scope word-in-book or word-in-project. It hides
typo, name, consistency and learned-fix findings on that word. It is applied
in `HouseStyle.suppresses`, after the scan, and kept out of
`list_fingerprint`, so adding or removing a word never rescans a book.
**Because:** a translator's "this word is fine" is a project decision, and
house style already holds those, with provenance, removal and sync. The
vendored dictionaries are read-only (NOTICE contract 2), and a dictionary
write would also change every other project of that language.
**Rules out:**
- writing `extra_words.txt`;
- calling the vendored `Checker.set_ignored`, which is not needed when
  suppression happens after the scan;
- hiding a grammar or sandhi lead because one of its words is listed.
**Revisit when:** the indic-qa checker's own consistency majorities should
count a project word (they do not today).

## 2026-10-07 — The reference Bible is a folder the reviewer chooses; related words are ported, not vendored
**Decision:** indic-qa's OV panel, "OV occurrences" and related words read
a reference Bible from a folder set per pack in Settings › Language QA. The
folder is an indic-qa dictionary folder with `verses.tsv`, or a folder of
USFM books read through Bridge's importer. Tamil falls back to the 1957 OV
that ta-irv already ships. Its plain text is cached under
`%LOCALAPPDATA%\Bridge\data\reference-cache\`, keyed by the folder's
file names, sizes and mtimes. Related words are Bridge's own port of
upstream `related.py`, built in memory once per session and pack.
**Because:** the OV text for Hindi, Malayalam, Odia and Punjabi has no
settled licence (NOTICE.md), so Bridge must not ship it, and a reviewer who
has a copy can still use it. Upstream `related.py` reads indic-qa's own
book objects and private checker counts; porting ~150 lines onto Language
QA's tokenizer keeps one meaning of "word" across Bridge.
**Rules out:**
- bundling any OV-derived file for hi, ml, or or pa;
- a network fetch of a reference text;
- parsing the reference folder's USFM anywhere but the importer;
- writing to the reference folder.
**Revisit when:** the OV licence question is answered.

## 2026-10-07 — Learned fixes are shared across a collection's books
**Decision:** A fix learned in one book is offered in every materialized
book of its collection. Benz chose this on 2026-10-07. It supersedes the
"Rules out: sharing fixes across a collection's books in this version" line
of the earlier learned-fixes entry, which is otherwise unchanged. The design
is the one that entry's "Revisit when" named: the read side merges the
siblings' tables.
- Each book keeps its own rows.
- A pass reads the merged view. Siblings are read read-only, once per open
  project, and again after this project writes a fix.
- Retractions count against the collection's net total, which never goes
  below zero.
- Forget and Restore write every book that holds the fix, and forgotten
  anywhere means forgotten.

**Because:** the reviewer asked for it. A translation team's spelling
decisions are about the language, not one book. Reading the siblings
avoids the cost the earlier entry rejected: a fsync'd write to up to 65
siblings on every edit.

**Rules out:**
- writing a learned edit into every sibling's table;
- a collection-level store outside the books' own workbenches;
- materializing a lazy book to read or write its fixes.

**Revisit when:** the team hub (#46) syncs workbench rows; a shared table
would then be simpler than a merge.

## 2026-10-08 — Automatic alignment writes what two passes agree on, without a click (#219)

**Decision:** `alignment.window.autoAlign` asks the same verse window twice, once source-first and once target-first, and writes everything **both** passes give, with no per-item click:
- same-verse groups to tC `alignmentData/`, through the existing compiler and `_save_alignment`;
- cross-verse link groups;
- null decisions (grammatical, implicit or explicitation, with the identical reason in both passes).

Every write carries `origin: "ai-auto"` and a `runId`. Anything only one pass gave, or whose null reasons differ, is a suggestion with ✓/×. A token neither pass placed is reported as a possible omission or addition and is never forced. A reviewer's existing group, link or decision is never written over.

Once the project has completed alignments, an agreed **cross-verse** edge is also checked against the offline corpus scorer (#138). It is blocked when the corpus's top candidate for that source word is a different target word, or when the target word is contested. A corpus that says nothing about the word does not block it. On a cold project, two-pass agreement is the whole gate.

**Who decided:** @RevantCI. Sign-off was obtained by @selvabenz on 2026-10-08 and posted on #214 (comment 6051693007), with a request to object there if this is not what was approved.
**Because:** #214 made every model pick a proposal, so on a fresh book a verse could only come out aligned word by word, even where the model was plainly right. CLAUDE.md's rule is "two methods agreeing is the gate; a confidence threshold on one number is still not". Two readings from opposite directions are two methods in that sense, though weaker ones than #146's model-plus-corpus. Confidences are recorded and decide nothing.
**Rules out:** writing on one pass's say-so at any confidence; overwriting a reviewer's alignment; widening this to Scripture text or to findings, which stays a fresh question.
**Limits, recorded so nobody takes them for guarantees:** two samples of one model are correlated, so agreement lowers the error rate but does not bound it. Every number is uncalibrated (`two-pass-agreement-v1`). No real-provider request has been sent yet (#131), so precision is unknown until the `external` test is run with a key.
**Revisit when:** the first real-provider measurement on the PHP fixtures is recorded; or the maintainer objects on #214.

## 2026-10-08 — Unknown words are drawn, under the Settings slider
**Decision:** A word not in the language's dictionary is reported as the
indic-qa web app reports it: `<code>.lex.unknown` for hi, ml, or and pa, and
`indicqa.lex.unknown` for the Tamil layer. Each is on, at low severity and low
confidence, and never `inline`. Being drawn follows the reviewer's threshold
(language_qa_drawn): the default draws it, and a confidence floor of "medium"
hides it from the text but keeps it in the panel. Benz chose this on
2026-10-08.
- **Tamil.** The profile has no `lex.irv_accept_min`, unlike the other four
  (default 5), so the layer applies that bar itself (`IRV_ACCEPT_MIN = 5`). A
  word the IRV uses five times or more is house practice and is not
  reported. A compound the IRV uses more than twice is accepted, as the web
  app's grey compound mark says. The reviewed near-miss narrowing is
  unchanged.
- **Measured on 2026-10-08:**

  | Book | Verses | `lex.unknown` | All indic-qa findings |
  |---|---|---|---|
  | Tamil Ruth | 85 | 129 | 159 |
  | Tamil Genesis | 1,533 | 1,152 | 1,447 |
  | Tamil Luke | 1,140 | 1,140 | 1,266 |
  | Malayalam Genesis | 1,533 | 658 | 1,645 |
  | Hindi Genesis | 1,533 | 4 | 24 |

  The 2026-10-07 Tamil count of 2,200–2,700 was without the IRV bar.
- **Human labels.** Malayalam has 27 human-labelled `ml.lex.unknown`
  findings, all 27 confirmed (100%). The gates pass for all three
  languages.
- **The book finding limit** now drops the least certain book-stage findings
  first (confidence, then severity), so unknown words give way before a
  typing slip. Each rule's omitted count is a coverage note.
- **The layer's de-duplication** defers only to a finding that is drawn
  (reviewed inline). A listed-only overlap no longer removes the word's only
  mark.

**Because:** an unmarked word has no menu, so no suggestions and no "Add".
That was the most visible gap against the web app. The confidence floor
already gives the reviewer a one-step way to hide them.

**Supersedes:**
- the "`<code>.lex.unknown` is off" clause of "indic-qa findings are
  recomputed per pass ... panel-only";
- the "Any other unknown word is `indicqa.lex.unknown`, which is off" and
  "turning `indicqa.lex.unknown` on without counts" clauses of "indic-qa's
  Tamil checker runs as a layer".

**Rules out:**
- drawing the accepted-word grey marks (irv_ok, inflected_ok, compound,
  sandhi_ok, learned);
- flipping any reviewed `inline` flag;
- a confidence above low for an unknown word.

**Revisit when:** reviewer labels for `hi.lex.unknown` or
`indicqa.lex.unknown` exist, or the maintainer wants a different Tamil IRV
bar.

## 2026-10-08 — The indic-qa checker's settings are per collection, in the pack's overrides file
**Decision:** The web app's Settings dialog is Bridge's "Checker settings"
dialog. It covers text contexts, warnings, suggestions and compounds, the
language's own rule switches and spelling choices, its two numbers, and
Tamil's sandhi leads. Its values are stored per collection, in each book's
`.apps/translationCoreAI/language-packs/<pack>/overrides.json`:
- a sparse `checker` object holds only the values that differ from the
  language's defaults;
- `rules.<id>.enabled` holds a rule switched from its bundled state;
- the rest of the file (a rule's abstains) is kept;
- a save writes every materialized book, then rebinds the open one.

`apply_overrides` now accepts `enabled: true` for a rule of the pack's indic-qa
checker (`match_type: indic-qa`): the web app's own switch.
- `inline: true` stays refused for every rule.
- A pack's JSON rules still only narrow.
- Drawing stays the reviewer's runtime threshold.

Only what Bridge can honour is offered:
- the contexts Bridge feeds the checker: verse text, plus headings and
  footnotes for the Tamil layer;
- not the Tamil layer's three forced warnings (the 2026-09-28 review);
- no dictionary rebuild or reload (NOTICE contract 2).

Benz chose per collection on 2026-10-08.

**Because:** the web app keeps one settings set per language project, and a
Bridge collection is that project. The overrides file is already per pack and
per book, and it is already read on every pass. A book's other overrides
survive. No workbench table or migration is needed.

**Rules out:**
- app-wide checker settings;
- per-book settings that drift apart;
- drawing a rule inline from the dialog;
- writing the dictionaries.

**Revisit when:** the team hub (#46) syncs project settings, or a lazy book
needs the collection's settings before its first save (today it runs the
defaults until then, as for house style).

<!-- New entries go above this line. -->

## 2026-10-07 — indic-qa's checker core is vendored in-process for Punjabi, Malayalam, Hindi and Odia
**Decision:** Language QA for pa, ml, hi and or runs indic-qa's own checker
(`selvabenz/indic-qa`, pinned). The code is a byte-exact copy in
`engine/vendor/indic-qa/`, imported into the engine like versification. Its
dictionaries are pack data in `engine/language_packs/<code>-irv/dictionary/`.
Tamil stays on `ta-irv`. This answers CLAUDE.md's "stop and ask" item for a
new vendored tree; the maintainer chose it on 2026-10-07.
**Because:** those rules already went through reviewer rounds (1–3 Oct 2026).
Porting each profile's tables into rule-pack JSON would take weeks per language
and lose that review. A pip git dependency would need an upstream package and a
network fetch at build time.
**Rules out:** editing the vendored files (adaptations live in Bridge's
adapter); running indic-qa's Tamil profile; writing to its dictionaries; any
part of its editor, store or `.SFM` writer.
**Revisit when:** indic-qa is published as a package, or a language needs
behaviour that its profile hooks cannot express.

## 2026-10-07 — Corpus-attested agreement leads are in scope for the indic-qa packs, listed only
**Decision:** The Hindi, Punjabi, Malayalam and Odia packs report indic-qa's
grammar leads under a new `grammar` category. These are genitive gender,
oblique case, honorific case and bigram rules, each backed by corpus counts.
They are never drawn inline and never block export. The coverage statement
says agreement across a whole clause is still not checked.
**Because:** the maintainer chose to include them. Each lead names its
corpus evidence. LQA-3's line was drawn against clause-level judgement, which
these leads do not claim.
**Rules out:** a Tamil agreement rule without its own decision; drawing a
grammar lead inline before the human gate; treating a clean pass as a grammar
review.
**Revisit when:** labelled rounds give a grammar rule ≥ 0.90 on ≥ 20 labels.

## 2026-10-07 — indic-qa findings are recomputed per pass, from a whole-IRV snapshot, and panel-only
**Decision:** A profile pack's findings come from one book step each pass. They
are not cached per verse. IRV-wide word counts come from a shipped snapshot of
indic-qa's own index; the open book's live text replaces its share. In phase 1
every rule is `inline: false`, no rule is high severity with high confidence,
and `<code>.lex.unknown` is off.
**Because:**
- The checker's leads depend on the whole book and on the whole IRV.
- `words.tsv` misses every IRV-only word.
- The CI human gate fails any inline rule without 20 labels.
**Rules out:** seeding from `words.tsv`; drawing a rule inline because indic-qa
does; rebuilding the clusters on a pass where the text did not change.
**Revisit when:** reviewer-workbook labels are imported for a rule, or the edit
latency of the cluster rebuild needs fixing (Malayalam: 2.5 s).

## 2026-10-07 — A project's Language QA pack is a manifest key, set in Settings
**Decision:** `manifest.json` `language_qa.pack` holds `auto`, `off` or a
registered pack name. Settings > Language QA writes it through
`languageQa.setPack`, as one journalled transaction that touches no other key.
The engine then rebinds and starts a pass.
**Because:** the ml-irv registry already reads this key. A shared-script
language (Devanagari) is never guessed, so a project whose metadata is wrong
or missing needs a person to choose. translationCore ignores keys it does not
know.
**Rules out:** guessing a pack from the script for Devanagari or Bengali; a
setting stored per machine rather than with the project.
**Revisit when:** the team hub (#46) syncs project settings.

## 2026-10-09 — A general corpus accepts unknown words and reports IRV-wide consistent slips
**Decision:** Every indic-qa pack may ship a Bridge-owned general-corpus
lexicon (`general_corpus.tsv.gz` + manifest, pack.json `generalCorpus`),
consulted after the vendored checker on the two exits it leaves unexplained.
An unknown word the corpus knows, with no corpus neighbour 50x commoner, is
accepted; otherwise the finding keeps its rule and gains the corpus's
one-cluster-edit neighbours after the checker's own suggestions. A word the
IRV repeats `irv_accept_min` times that neither the OV nor the corpus knows,
one edit from a corpus word, is `<code>.lex.irv-consistent-slip`, low
severity, medium confidence, never inline, once per book, shipped off until
the owner's spot check (its GEN hits were mostly Bible names). Sources are limited
to what Bridge's GPL-3 can ship: IndicCorp v2 (CC0), the Kaniyam Tamil
counts (public domain), the Hindi hunspell list (GPL-3). The IndicCorp sample
is eight evenly spaced byte windows totalling 1.5 GB per language, read by
HTTP Range at development time; the floor is 10 in the sample; the shipped
file is capped at 300k rows and 5 MB per language.
**Because:**
- The dictionaries are the 1957 OV; Tamil GEN carried 1,152 `lex.unknown`
  findings, mostly modern words, drowning the real typos (#237, #246).
- Benz's decision (2026-10-08): fetch whatever dictionary is needed and fix
  it for every indic-qa language, within 5 MB per language, GPL-compatible
  sources only.
- A prefix of a crawl shard is one or two sites in crawl order; spaced
  windows cost nothing more over Range requests.
- The ratio guard, not the floor, keeps popular web typos out: a slip seen
  12 times is accepted only if no neighbour is 600 times commoner.
- **Amended the same day after the review:** 50x was far too loose. A web
  misspelling is often a quarter or a half of its correct form (कवियत्री 36x
  beside कवयित्री 137x), and the correct form is often one sign away, not one
  cluster. The rule is now: accepted only when no word one code point or one
  added or dropped cluster away is commoner (ratio 1), searched in the whole
  corpus. A real word with a commoner neighbour stays a finding, as it was
  before the corpus existed. Suggestions offer the commonest surface
  spelling of each key (format 2), not the lookup key.
**Rules out:** AI4Bharat IndicNLP v1's frequency files (CC BY-NC-SA); writing
the vendored dictionaries or `extra_words.txt`; a runtime fetch; a corpus
suggestion ahead of a reviewed, learned or OV one; touching the checker's
near-miss and compound branches; a per-project corpus toggle (follow-up).
**Revisit when:** a human-label gate reports `lost_tp` after a corpus lands
(raise the floor), the measured working set exceeds +60 MB per language (a
hashed membership array), or a language's IRV-wide slips are below 0.5
precision on Benz's spot check (ship the rule `enabled: false`).

## 2026-10-09 — uroman loads on a background thread once the sidecar is ready
**Decision:** `engine.info` no longer builds uroman. The names adapter reports
`available` from the package, its data files and the SED module being present,
plus `state` (`not-loaded`, `loading`, `loaded` or `failed`). `main.py` starts
the load on a daemon thread right after the `__ready__` line. Tests that build
a `BridgeEngine` start no thread. A failed load is reported as `failed` and,
at check time, as the same `NamesCheckError` as before.
**Because:** building uroman takes 4.5-5.2 s. `TopBar` calls `engine.info`
on mount, so every app start held the single-threaded dispatcher that long,
with nothing else answered (`engine-events.log`: `rpc engine.info took
4944ms`). Loading lazily on first use would move that same wait onto the
first verse save of an uncached book.
**Rules out:** building uroman inside any request; starting threads in
`BridgeEngine.__init__`; preloading Smart Edit Distance, whose language is
not known at startup and which takes 0.03-0.09 s.
**Revisit when:** startup contention matters. The load disables the garbage
collector process-wide for about 5 s and shares the GIL with the first
requests. Starting it at the end of `open_project` instead is the fallback.

## 2026-10-09 — The Language QA boundary sits behind an (i), at Benz's request
**Decision:** The open Language QA panel shows the coverage statement (what
it checks, what it never checks, the reasons, the hand-off doc, how the
language was decided and the pack's message) behind an (i) button in its
sticky header, not inline. The statement's content, wording and languages are
unchanged; only where it is shown. This reverses the "not behind a
disclosure" part of 2026-09-24.
**Because:** Benz's decision (2026-10-08): the panel was crowded, the
statement took most of the first screen above the findings, and it is the
same on every open. Offered the alternative of a one-line boundary kept in
view with the full list in the (i); chose the (i) for all of it.
**Rules out:** nothing new. The out-of-scope list is still a permanent
boundary of the offline engine (2026-09-24, LQA-3).
**Revisit when:** a reviewer or consultant reads a clean Language QA result as
a review of grammar, meaning or the source; then bring a one-line boundary
back into view (the alternative offered on 2026-10-08).

## 2026-10-12 — Full user management and the team hub are v1 scope; the dashboard is a browser app, not a web workbench
**Decision:** Full user management (October requirement 4: a display-name picker at
startup, the stable user id on every human write, three roles behind one `authorize()`,
a Users screen, `legacy:human` rendering) is v1 scope: #45, built as #236, #237 and
#240 under milestone 1. The team hub and the browser dashboard it serves (requirement
6) are v1 scope: #46, built as #227 (the architecture review first, the step the SRS
§14 requires for `FUTURE-002`/`FUTURE-003`), then #79, #80, #81. That is the
maintainer's decision to add a server, the first bullet of CLAUDE.md's stop-and-ask
list, taken for the hub only. Requirement 7 is Option A only: the browser surface is
the dashboard inside the hub (progress, assignments, reports, users) at its own URL in
Chrome and Edge; there is no full Bridge workbench in the browser.
**Because:** Benz's email of 2026-10-12, answering the 2026-10-09 requirements list
("Requirements Final", items 4, 6 and 7). Teams are the product's users; #78 already
stamps a stable user id on every write, so a picker and roles attribute new rows
correctly without touching old ones; and the hub is the sync-based collaboration the
2026-09-11 offline decision allows. Option B was estimated and declined: it moves the
engine's process boundary and the local project files into a server and gives up the
offline desktop.
**Rules out:** a full web workbench (Option B); any network dependency on a translator's
desktop path other than hub sync, which never blocks (2026-09-11 stands); skipping a
later stop-and-ask on the strength of this one — an account, a login or a hosted
service beyond the hub is still a fresh question. #97 stays closed; its scope is #237.
**Revisit when:** not planned. The hub's shape (join codes, push/pull, conflicts) is
#227's to review before #79.
**Supersedes:** 2026-09-16, "One local user per installation until after v1; the hub
after v1".

## 2026-10-12 — Language QA accuracy: the 0.90 human-precision gate is the standard; recall is the abstain-class proxy
**Decision:** Requirement 3's 70% inline-precision target is dropped. The existing gate
(2026-09-28: at least 0.90 human-labelled precision on at least 20 labelled findings) is
the standard for every inline rule. Recall is not measured directly: the measure is the
still-missed rate per abstain class in `docs/LANGUAGE_QA_BENCHMARK.md` (items the
reviewer said were missed that the pack still does not flag, over that class's reviewed
abstains). Proposed per-class target, awaiting Benz's reply: at most 10%, on at least
20 reviewed abstains per class. Labels arrive as JSONL in the existing verdict format
(`benchmark/human/<date>/human_labels.jsonl`), 50 or more per rule; the word list as a
CSV with the columns of `lexicon_curated.csv`. First batch 2026-10-13.
**Because:** Benz's email of 2026-10-12. A 70% gate would draw inline the rules the
2026-09-28 review showed reviewers stop trusting; and the harness requirement 3 named
measures precision against human labels, with recall only as a proxy, because the
labels sample the abstains and not the text.
**Rules out:** a second, lower inline threshold; quoting the proxy as recall (the
benchmark doc says it is not); editing or regenerating committed labels.
**Revisit when:** a labelled sample of the text itself exists, which would make real
recall measurable.

## 2026-10-12 — "Scalable" source text means the in-app text-size control; Windows scaling must only not break layout
**Decision:** Requirement 8's scaling acceptance is read against `editorPrefs.textScale`,
the in-app text-size control: Hebrew and Greek must render correctly, right-to-left
where the script is, at every step of that control. Windows 125% and 150% display
scaling must only not break the layout.
**Because:** Benz's email of 2026-10-12, clarifying "100/125/150% scaling" in item 8's
acceptance. The control exists; #67 needed a definition of "scales" it can be tested
against.
**Rules out:** a separate font-size setting for the source column; treating a
Windows-scaling rendering glitch as a #67 blocker.
**Revisit when:** a reviewer works at a Windows scale where the source column is
unreadable.

## 2026-10-12 — Translator feedback covers the automatic alignment path; a cross-verse-aligned verse must be able to show complete
**Decision:** Requirement 9's "verify, not build" covers the two-pass automatic alignment
(#219) as well as cross-verse links (#146): the verification on the installed 0.14.0
build (#241) exercises both and its gap list reports on both. The verse ✓ dead end — a
verse aligned only through a cross-verse link can never show complete, because the ✓
requires complete tC same-verse alignment (894b4a8) — is not accepted. It gets a
"complete via cross-verse" state (#228), which does not block the interim release.
**Because:** Benz's email of 2026-10-12. The translator's feedback will come from
using the whole alignment surface, and a tick that cannot be earned on a verse the
tool itself linked contradicts what the link means.
**Rules out:** closing #241 on cross-verse links alone; keeping the ✓ rule as it is.
**Revisit when:** not planned.

## 2026-10-12 — The engine stamps its own actor id; a request never names its actor (#183)
**Decision:** Every write is attributed to the identity the engine itself holds for the
caller — today `current_actor_id()`, the one local user; under the hub (#79, #80), the
user bound to the device token the request arrived with. The wire fields that let a
client name an actor — `actorId` on `correction.createProposal`, `editProposal`,
`rejectProposal` and `regenerateProposal`; the `actor` object on `applyProposal` and
`acknowledgeCorrected`; `requestedBy` on `reanalyzeAffected` and `verifyApplication`
(`bridge_service.py:7049-7111`) — leave the contract. A request that carries one is
refused with a clear error, not silently re-attributed: a stale client fails loudly and
a forged one writes nothing. The service-layer `actor_id` parameters stay; they and
`settings.reviewer_name` are the test injection points, so no test needs the wire field.
The removal lands with #236, the first code that depends on it, with a test that a
request asserting another actor is refused and nothing is written.
**Because:** Benz left it to us (2026-10-12). `authorize()` (#236) checks the role of the
caller the engine knows; if the body could still name someone else, it would authorize
one person and the append-only ledger (`change_log` triggers, proposal history
snapshots) would record another, permanently. The alternative — keep the field and let
`authorize()` verify the claim — is a second identity path to keep consistent with the
first, for no gain: the desktop already sends `localUserId`, the same id the engine
stamps, so dropping the field changes no row today; and the service layer already
refuses a non-HUMAN wire actor (`correction_application.py:59`,
`correction_verification.py:987`), so the `actor` object could only ever carry what the
engine would build itself. The issue's "26 tests use the wire field" overstated the cost:
seven calls do (`test_correction_stage9b1.py` ×3, `_stage9b3b.py`, `_stage9b4.py` ×2,
`_stage9b3c.py`); the rest assert on returned history or call the services directly.
**Rules out:** any wire field, on any method, that names the acting user; a client-side
`"human"` fallback (`correctionApplication.ts:70`); a hub endpoint that trusts a body
field for identity. The engine's own AI and migration actors (`ActorType.AI`,
`MIGRATION`) are unaffected: they are stamped by engine paths, never by a request.
**Revisit when:** a legitimate delegated write appears — one person recording a decision
on another's behalf. That would be an explicit `onBehalfOf` field with its own audit
column and its own `authorize()` action, not a return of `actorId`.

## 2026-10-12 — Repositories reuse one SQLite connection per thread, `synchronous NORMAL` under WAL (#113)
**Decision:** `FoundationRepository` (the semantic database) and `WorkbenchRepository`
share one connection discipline (`tc_ai_bridge/sqlite_pool.py`): one connection per
thread per file, opened on first use and reused; the dispatcher releases its thread's
connections after every request, a finished job thread's are closed on the next
acquire, and a project lets go of its files when it is replaced, deleted or restored.
The pragmas are `foreign_keys ON`, `busy_timeout 5000`, `journal_mode WAL`,
`synchronous NORMAL`. A block that ends without committing still discards its work.
The test suite's `synchronous OFF` patch is removed; tests run the product pragmas.
**Because:** measured on the profiled file (`test_qa_target_hash_contract_stage8_9b.py`,
9 tests, serial, 2026-10-12): 95 s with a connection per call and FULL, 90 s with
NORMAL and still a connection per call, 29 s with the old test patch, 10–11 s with
one connection per thread. The cost was the open and close (each close checkpointed
the WAL), not the fsync. NORMAL under WAL is durable across an application crash —
every committed transaction is in the WAL — and loses at most the last transactions to
a power cut or an OS crash; FULL only added an fsync per commit for that case.
`WorkspaceRepository` (app level, a few calls) keeps its per-call FULL connections.
**Rules out:** `synchronous OFF` anywhere in the product; sharing one connection between
threads (`check_same_thread=False` exists so `release()` can *close* a dead thread's
connection, never for two threads to use one); closing a live thread's connection from
outside — a restore while a job holds the file fails cleanly instead.
**Revisit when:** a team reports a lost decision after a power cut (then FULL for the
workbench only, measured), or the hub (#80) needs a different durability contract.

## 2026-10-12 — Every ta-irv change ships as a new pack version with a changelog (#234)
**Decision:** ta-irv goes from 1.1.0 to 1.2.0, and `engine/language_packs/ta-irv/CHANGELOG.md`
records 1.0.0, 1.1.0 and 1.2.0. From now on a change to the pack's rules, inline flags or
layers bumps `pack.json` `version` (and the builder's `PACK_VERSION`) with a changelog entry
in the same commit. Benz confirmed the bump on 2026-10-12, knowing what it expires.
**Because:** Requirement 3 asks for it: since 1.1.0 (2026-09-28) the pack gained inline
promotions, revision 3 with the தான் contexts, seven rules moved out of code, the indic-qa
layer and a new rule, all under the same version, so "ta-irv@1.1.0" no longer names one
rule set. The alternative, keeping 1.1.0 so no ignore expires, leaves the version meaningless.
**Cost:** every reviewer ignore or rejection of a ta-irv rule stamped with the pack version
comes back once as `previouslyIgnored` (2026-09-24, "An ignore expires…"): the 13 pack-native
rules and the 18 `indicqa.*` layer rules. The seven rules that carry `legacyVersion`
(`language-qa-7`) keep their stamp and their ignores.
**Supersedes:** the version line of 2026-10-07, "indic-qa's Tamil checker runs as a layer of ta-irv".
**Rules out:** changing ta-irv's findings without a version bump and a changelog entry.
**Revisit when:** per-rule revisions alone decide expiry (the 2026-09-24 entry's own revisit).

## 2026-10-12 — A wording-only ta-irv change gets a changelog line, not a new version (#235)
**Decision:** A change that only rewords text a rule shows (a title, a finding message, a
fix rationale, an indic-qa grammar rule's name) is recorded in the pack's CHANGELOG.md and
does not bump `pack.json` `version`. Anything that can change which findings appear, their
confidence, or their inline flag still bumps it. Benz, 2026-10-12, on the #235 review.
**Because:** a bump expires every reviewer ignore of 31 rules (the 1.2.0 entry above). For
a reworded title that is a re-check of findings that did not change. The stamp
(`ta-irv@<version>#<rule version>`) is about what a rule finds, not what it says.
**Amends:** "Every ta-irv change ships as a new pack version with a changelog", above.
**Rules out:** using a wording entry for anything that touches a match, abstain, context
condition, fix, confidence or inline flag.
**Revisit when:** a reviewer needs an old ignore to come back because a message changed.

## 2026-10-12 — No ஒற்று verdict after கூட, சொந்த or கள்ள; போல still doubles (#235)
**Decision:** In indic-qa's Tamil sandhi grammar (ta-irv's layer), கூட moves to a new
`amb_kooda` row and சொந்த, கள்ள to `amb_sontha_kalla`: the grammar gives no verdict on the
ஒற்று after them. `particle_dbl` keeps போல, மற்ற, கிட்ட. `no_clitic` (no ஒற்று before கூட /
போல) is unchanged. ta-irv 1.3.0. Benz, 2026-10-12.
**Because:** Benz's rule: house style wins over prescriptive grammar, and a word whose
corpus departs from a verdict more than one time in five gets an `amb_` row ("look at",
not "fix"). Measured in the IRV after கூட: 52 doubled or fused, 31 bare (both "with" and
"even"). After போல: 28 of 29 doubled, so doubling is the house style and stays a verdict.
Without கூட, `particle_dbl` fell to 89.5% OV agreement, under indic-qa's 90% test; Benz
chose to move its two weakest words (சொந்த 15/3, கள்ள 5/1) out rather than lower the guard
to four-fifths. The reviewer's "no_clitic contradicts particle_dbl" was a misreading: the
two rows are about different boundaries.
**Rules out:** an amb_ row read as "never flag": it only removes the grammar's vote, and
the OV habit still leads where the OV is near-unanimous for a pair (7 கூடப் before ப).
**Revisit when:** a review round labels the remaining கூட leads, or the IRV text after
போல stops being doubled.


## 2026-10-13 — A verse-edge space is flagged with a fix that removes it; a later round's contrary verdict is superseded, not re-labelled (#230)
**Decision:** `common/spacing.extra` keeps flagging repeated spaces and a space at the
start or end of a verse, and every finding now offers its fix: repeated spaces become one,
an edge space is removed (a poetry line break after it stays). Rule revision 2. The seven
round-3 (2026-10-13) labels that called a verse-final space "not an error" (MAT 16:8, 16:9,
16:17, 16:26; PSA 68:32, 84:8; REV 3:6) are listed in `benchmark/human/superseded.json`:
kept unedited in their round, reported by the benchmark, not scored. Benz, 2026-10-13.
**Because:** the same reviewer ruled both ways on the same shape: rounds 2026-09-28 and
2026-09-29 confirmed 18 of 18 verse-final spaces ("remove for clean text/USFM"; "remove the
line-end space, keep the line break"), round 2026-10-13 rejected 7 of 7 ("meaningless in
USFM"). Scoring both would hold an inline rule at 81.6% (31/38) over a disagreement, not
over a defect. Benz chose the earlier rounds, with the fix offered so removing the space is
one click.
**Rules out:** editing, deleting or re-labelling a committed label to settle a conflict;
a `superseded.json` row without an entry here naming who decided.
**Revisit when:** a project's house style keeps verse-final spaces (a house-style
suppression then, not a rule change).

## 2026-10-14 — The file-era team scaffold goes; the workbench team tables stay (#111)
**Decision:** `tc_ai_bridge/team.py` and `tc_ai_bridge/session.py` are deleted with #236.
`security.py` stays. The workbench tables `team_members` and `team_assignments` stay at
schema v7 and are not rebuilt. Roles live in `workspace.users.role` (v4) and one
`authorize()` in `tc_ai_bridge/authorization.py`; assignments (#240) will be the first
writer of `team_assignments`.
**Because:** nothing imported `session.py`; `team.py` was read only by `reporting.py`,
which put its constant `team` section into the project report that no reader opened
(#93 found `TeamWorkflow` never wrote `team.json`). `security.py`'s `ai_payload_manifest`
is used by the AI client and the correction wording service. #45/#46 are v1 scope
(2026-10-12), so the tables, which already carry `actor_id`/`device_id` and the
immutability triggers, are the right home for members and assignments; dropping and
re-creating them would be a migration for nothing.
**Rules out:** mapping `team.py`'s `translator / reviewer / consultant / administrator`
to the new roles (there is no data to map; the mapping in TEAM_ARCHITECTURE.md §5 is
historical); a per-project `team.json`.
**Revisit when:** the hub (#80) needs per-project roles; then `team_members` gains the
role column, and `authorize()`'s `project` argument starts to matter.

## 2026-10-15 — The hub syncs twelve workbench tables; derived and device-local ones never travel (#227)
**Decision:** The first hub slice (#80) carries `human_decisions`, `issue_resolutions`,
`alignment_cross_verse_links`, `alignment_null_decisions`, `alignment_history`,
`team_assignments`, `team_members`, `language_qa_batches`, `language_qa_flags`,
`language_qa_learned_fixes`, `project_state` and `ai_review_results`. The other fourteen
`MUTABLE_TABLES` entries (progress, check findings and cache, triage verdicts, metrics,
the backups index, semantic mappings and validation runs, alignment diagnostics and
verdicts, the Language QA scan cache) never sync; the hub keeps its own progress rollup
from the events it receives. `language-packs/<pack>/overrides.json` and the reference
cache stay on disk. A frozen `SYNCED_TABLES` tuple, pinned against `MUTABLE_TABLES` by a
test, is the record.
**Because:** the human-owned rows are the product and are small; the derived ones are
large, reproducible on every device from its own checks, and a copy of them would be
stale the moment a check ran. A learned fix carries a token's old and new wording, not
verse text, so "Scripture text never travels" (2026-09-11) holds.
**Rules out:** syncing check snapshots to spare a device a check run; carrying
`overrides.json` through the log in this slice.
**Revisit when:** the second slice mirrors `overrides.json` into `project_state`.

## 2026-10-15 — A hub project is linked by a hub project id per book, matched on natural keys (#227)
**Decision:** The hub assigns a project id when the first device registers a book; a
second device links its own import of the same book by choosing it on the hub, with the
book id and the source sha256 as the check. Change-log rows keep each device's local
`projectId`; the hub maps local id to hub id per device at push time and matches rows by
the lifted natural-key columns. `natural_row_id` takes the hub project id once one is
set (#80), so a project linked from the start gets identical row ids everywhere.
**Because:** two devices importing the same Paratext folder mint different local ids and
collection ids, and the same source imported twice on one device must stay two projects
(#91's duplicate rule), so neither the id nor the sha256 alone can link. Lifting the
natural keys into columns (v3 to v8) was what made natural-key matching possible.
**Rules out:** rewriting existing change-log rows or row ids on link; linking at the
collection level (a device may hold a subset of books, and a lazy sibling has no workbench).
**Revisit when:** a team needs to merge two projects that were worked on unlinked.

## 2026-10-15 — The hub is a pip `[server]` extra behind Task Scheduler, not a second exe (#227)
*Superseded 2026-10-23 for packaging only: the server is no longer excluded from
`bridge-engine.spec`, and Settings > Team can start a hub that lives while Bridge is open.
"Not a second exe" and the Task Scheduler route for a permanent hub stand.*
**Decision:** `bridge-engine --serve --data-dir <hub>` installs from the `[server]` extra
(FastAPI, uvicorn), excluded from `bridge-engine.spec`; it runs as a Windows Task
Scheduler task that starts at boot and restarts on failure, written by
`scripts/install-hub-task.ps1`; a nightly `sqlite3 .backup` keeps seven days. The hub
machine is the requirement's: one LAN host, 2 cores, 4 GB, a fixed hostname, one open
port, no internet.
**Because:** one administrator installs the hub once; a frozen hub exe would double the
release gate for one install, and NSSM would be a download the field machine cannot make.
A lost hub costs a re-sync, not data, because every device holds its own copy.
**Rules out:** the hub in the desktop sidecar (2026-09-11 stands); any hosted hub.
**Revisit when:** a team without a Windows machine wants to host the hub.

## 2026-10-13 — Every Language QA finding is drawn behind the Settings slider; the 0.90 tier is always drawn (#250)
**Decision:** Every Language QA finding is underlined in the verse text, with its fix one
right-click away, unless the reviewer's Settings > Language QA threshold hides it. That covers
ta-irv's own rules, the indic-qa layer and profile packs, the common checks and the project's
house-style rules. The threshold is unchanged: a minimum measured reviewer precision (default 0)
and a lowest rule confidence (default low). A rule with no labels passes the slider. A rule
reviewed inline (at least 0.90 human precision on at least 20 labels, 2026-09-28) is always drawn,
and the slider cannot hide it. A book-header finding (`context: "introduction"`, #253) is never
drawn, because it is not in the verse text. The editor's menu adds "Why is this flagged?". It
shows what was found, the rule's measured precision and label count, why the finding is
underlined, the reason for the first fix, and the rule id. Use (with Chapter and Book), Ignore,
Ignore this rule and False positive are unchanged. Benz decided this on 2026-10-13.
**Because:** Benz wants Language QA to show any typo, sandhi or grammar error in the editor
itself, with the action on the word. Most ta-irv findings were panel-only, so the reviewer had to
leave the text to act on them. The slider already gave the reviewer a way to narrow indic-qa
findings (2026-10-07), and it now does the same for every rule.
**Consequences:**
- A verse with any drawn mark is not shown as clean, so by default more rows lose their ✓
  (layered-rules 4.3, unchanged).
- The indic-qa layer's de-duplication still defers only to reviewed-inline findings. That is a
  pass-time rule, and the threshold never touches a pass. A pack finding and a layer finding on
  the same span can therefore both be drawn.
- The common checks have no shipped precision (`rule_precision.json` lists pack rules only), so
  the precision slider never hides them. The confidence floor does.
**Rules out:** treating `drawn` as review evidence. The CI human gate, the benchmark and the
`inline` flag are unchanged, and promoting a rule to the always-drawn tier is still a
`rule_versions.json` edit with its own entry here. Also ruled out: applying the threshold during a
pass, and applying any fix without a click.
**Supersedes:** for what the text draws, the first sentence of 2026-09-28 "Inline means at least
0.90 human-labelled precision". That entry now decides only the always-drawn tier. Also, the
indic-qa-only scope of 2026-10-07 "indic-qa findings are drawn in the text by default", and the
"never drawn inline" clause of 2026-10-07 "Corpus-attested agreement leads ... listed only". A
grammar lead is drawn under the slider, and it still never carries the reviewed `inline` flag.
**Revisit when:** reviewers find the default too noisy (raise the default floor), or the hub
(#46) shares one threshold across a team.

## 2026-10-13 — Greek Room runs on demand, last; it no longer re-checks live on verse focus (#252)

**Decision:** Greek Room (Wildebeest, the USFM structural checker and names spelling: the three
engines the Review panel's Greek Room tab shows) runs only when asked: Run Greek Room on the
verse (Review panel, Checks menu), the chapter or the book (Checks menu, a job with progress and
cancel), or as a ticked elective check (#251). It is off by default in the editor's selection,
on by default in Collection QA, and refused while Collection QA runs. A chapter or book run
clears the book's in-memory USFM and names results first, so findings an edit made stale come
back fresh; a verse run reads them from memory and never scans on the dispatcher.
**Because:** Rina and Benz both asked for it on 2026-10-13. Greek Room was 58–68 % of a
whole-book job, ran on every chapter open, after every edit and on every verse selection, and
the selection run had no debounce. The alternative, keeping it live and making it cheaper, still
spends the reviewer's machine on a check they reach for last.
**Rules out:** Greek Room on chapter open, after an edit or on verse selection unless the
reviewer ticks it; a verse being shown as fully checked before its selected checks have run
(the ✓ means every selected check ran clean; the verse-number title says "Greek Room not run").
**Supersedes:** the "approved design" in which Greek Room was the one engine that re-checked
live on focus (stated in `ReviewPanel.svelte`'s comment, never entered here).
**Revisit when:** Greek Room gets a cache that makes a chapter run cheap enough to be automatic.

## 2026-10-14 — The recall proxy's target: at most 10% still missed per abstain class with at least 20 reviewed abstains (#230)
**Decision:** Benz accepts Revant's proposal of 2026-10-12 as it stands. For every abstain
class with at least 20 reviewed abstains (missed, correct skip and house form together), the
still-missed rate in `docs/LANGUAGE_QA_BENCHMARK.md` must be at most 10%. A class with fewer
than 20 is reported, not gated. On the labels committed by 2026-10-13 (three rounds), the gated
classes stand at:
- `A_ai_rootnoun`: 3.3% (30 reviewed);
- `B_ai_baremajority`: 0.0% (50 reviewed);
- `T_theva_abstain`: 0.0% (20 reviewed).

The reported classes (`D_rku_dative` 17, `E_kku_exception` 12, `split` 13,
`H_demonstrative_houseform` 9, `G_marker` 4) are all at 0.0%.
**Because:** the proxy is the only recall measure the labels support (2026-10-12), and a rate
over fewer than 20 abstains moves by 5 points or more on a single label.
**Rules out:** quoting the proxy as recall; gating a class under 20 reviewed abstains.
**Not yet done:** the human gate (`language_qa_benchmark.py --gate`) prints the table but does
not fail on it. Adding the check is a separate change, to be proposed.
**Revisit when:** a labelled sample of the text itself makes real recall measurable (as
2026-10-12).

## 2026-10-14 — Hub row ids: adopting the hub's project id is the mechanism; no natural-key fallback (#278)

**Decision:** A book shares row ids with the hub because linking adopts the hub's project id
(#80, `adopt_project_id`): every row is then built from it, so one decision is one row id on every
device and two first decisions on one finding are one row with a conflict. A book that already holds
synced-table rows under its own id is refused at link time with a plain message, and nothing is
rewritten. There is no natural-key matching on push or pull.
**Because:** the hub review (§3) planned `natural_row_id` to take the hub id once linked, with a
natural-key fallback for books linked after use. Adoption delivered the first part. The fallback
cannot be built on what is stored: row ids are one-way hashes of their natural keys, so matching
old rows would need the natural key kept per row (a workbench v10 column) and a translation step on
both push and pull, risk on the sync path for a case a fresh import already covers. Revant chose
this on 2026-10-14.
**Rules out:** linking a book after decisions were made in it; any rewrite of existing rows to new
ids (the change log is append-only).
**Revisit when:** a team needs to bring an in-use book onto the hub without a fresh import.

## 2026-10-14 — A role on a project decides everything there but managing users (#279)

**Decision:** A user may have a role on a project (`team_members`, one row per user per book,
written to every book of a collection). Where they have one, it decides every action on that
project: read, run checks, write, and manage the project (assignments, rename, archive). Managing
users, including giving someone a role on a project, stays with the installation role on the desktop
and the token role on the hub, because the user list is not a project's. `authorize()` is the one
place this is decided: the desktop dispatcher, `/rpc`, and the hub's dashboard endpoints and push
all call it. The desktop shows the per-project role in the top bar and a banner for a reporter. It
hides no controls: a refused action says why, as it has since #236.
**Because:** Revant chose both on 2026-10-14. One user can be an editor on one book and a reporter
on another. A per-project admin can run their project without being able to change who exists.
Hiding controls one by one is a separate piece of work across the editor, panels and modals, which
the installation roles do not do either.
**Rules out:** a per-project role that changes the user list; role checks outside `authorize()`.
**Revisit when:** reviewers ask for disabled controls rather than refusals, or a project needs its
own admins to invite people.

## 2026-10-15 — PROPOSED, awaiting sign-off: a display-only likelihood filter may hide Greek Room findings the AI triage judged unlikely (#290)

**Status:** Proposed by Benz on 2026-10-15 from Revant's Part B workflow (comment on #290). Not
signed off. Hiding findings on a score is on the stop-and-ask list, so nothing of the filter is built
until @RevantCI signs off on this entry, here or on #290; on sign-off this line changes to the date
and name, and an amended version replaces the text below if he amends it.
**Decision:** The editor gets the AI triage the Project Report already has: an explicit "Triage with
AI" click for the current chapter or book runs the existing `triage.run` job, verdicts and
likelihoods land on the chapter's Greek Room findings from `triage_verdicts`, and a finding already
triaged is not sent again unless its text changed. A filter on the top panel may then hide the
findings whose triage likelihood is below the reviewer's chosen level. The filter is display only
and reversible: a hidden finding keeps its status, is never dismissed, decided or resolved, the bar
states how many are hidden, one click shows them all, the filter opens at "show everything" on every
launch, and the report's own threshold (`triageHideThreshold`) is the only other place a score
changes what is drawn. No check type is switched off and no finding is created or removed by a
score; the per-type remedies from Part A (an adapter rule, a per-language exception, grouping,
default-off with a visible count) are separate changes that cite their measured share judged real.
**Because:** Amos's feedback that reviewers stop trusting a list with too many positives. The
report-side threshold set the precedent that a display-only filter on a stored verdict is not an
auto-apply: Greek Room says "suspicious", the AI says "unlikely" and the human still decides, with
the hidden count always visible. Running triage only on a click keeps the offline invariant: no
provider is called on the import, open or check path.
**Rules out:** hiding on any score that is not a stored triage verdict (a raw confidence, a Stage 7
judgement); a filter that persists hidden findings as decided or that opens hidden by default;
sending a triaged finding to the provider again while its text is unchanged.
**Revisit when:** Part A's table shows a type whose findings are overwhelmingly not real, which is a
case for a rule or a default-off type rather than a score (measured 2026-10-15:
`names.spelling_similarity`, 0–1 of 20 real per book); or when reviewers ask for the filter's level
to persist across launches.

## 2026-10-23 — The desktop sidecar carries the hub server; "Start a hub" runs it as a child of the engine (Benz, #46)
**Decision:** `bridge-engine.spec` no longer excludes `bridge_server`, FastAPI, Starlette or
uvicorn. Settings > Team gets **Start a hub** and **Join a hub**. Start runs
`bridge-engine --serve --data-dir %LOCALAPPDATA%\Bridge\hub --host 0.0.0.0 --port 8765
--parent-pid <engine>` as a child of the engine process. It lives only while Bridge is open,
and it comes back on the next launch if it was running. Start is disabled while a hub runs
here or answers `/health` at the typed address. Decided by Benz, 2026-10-23.
**Because:** a team should not need a source checkout and pip to try the hub (QA_TEST_MATRIX
noted it as the barrier on 2026-10-14). A child started through `sys.executable` reuses the
frozen parent's extraction, so there is still one exe and one release gate. The stdio path
still imports nothing of the server; a test keeps that true.
**Rules out:** a detached or boot-time hub started from the desktop (the pip `[server]` extra
behind Task Scheduler remains the route for a permanent hub); any hub call on an import,
check or open path (offline-first, 2026-09-11, unchanged). Supersedes only the packaging
sentences of the 2026-09-11 hub entry and the 2026-10-15 #227 entry.
**Revisit when:** a desktop-started hub has to outlive the app, or must serve the dashboard.

## 2026-10-24 — A damaged workspace.sqlite3 is quarantined, restored from a startup backup, then rebuilt from data\projects; a hub-joined install re-pulls users and roles (Revant, #338)
**Decision:** the engine always starts. On `sqlite3.DatabaseError` at open, `WorkspaceRepository`
renames `workspace.sqlite3` and its `-wal` / `-shm` to a timestamped quarantine name (never
deleted), then: (1) restores the last-good backup if one opens cleanly; (2) failing that, and only
if time allows before 2 November, salvages table by table from the quarantined copy; (3) always
rediscovers `data\projects`, the truth for the registry, merging into whatever survived; (4) reports
what happened on the startup / `project.open` result and on Project Home, never as a fatal error.
The backup is `VACUUM INTO` on every healthy **startup**, not shutdown. A hub-joined install then
**re-pulls users and roles from the hub** instead of trusting the restored or salvaged local rows.
Decided by Revant, 2026-10-24.
**Because:** `.recover` is a `sqlite3` shell feature the frozen engine does not ship and Python's
module has no equivalent, and `PRAGMA integrity_check` cannot run on a file that does not open, so
SQLite's own repair cannot be tier 1. A startup backup makes salvage almost unnecessary and costs
one statement; a crash on exit is one way the file gets damaged, so shutdown is the wrong moment.
The hub is the source for membership; the local copy is a cache of it.
**Rules out:** deleting the damaged file; a rebuild that drops users, roles, settings and external
project paths when a backup exists; a startup that fails because the workspace store does.
**Revisit when:** the hub protocol carries membership in `hub.pull` (then the re-pull is free), or
when a workspace store schema bump makes a backup from an older version unreadable.

## 2026-10-26 — Paratext write-back: plugin API only; no direct Notes_*.xml writes; ParatextData.dll not adopted (Benz, #358)
**Decision:** Bridge writes to Paratext only through its companion plugin (connector 0.8.0), and
only Project Notes: create a thread, add a comment, resolve. It never writes a `Notes_*.xml` file
or any other file in a Paratext project folder, and does not load `ParatextData.dll`. Every write
is queued first in the workbench's device-local `paratext_outbox` (v11, never synced) and goes to
the project the book was imported from, named by its Guid, never to the window Paratext has active.
The six questions on #358, as answered (Revant's reference answers of 2026-10-24, taken by Benz):
1. **Author:** the PC's logged-in Paratext user; every Bridge note or comment ends with
   `[Bridge ref <message_id>]`. No dedicated project member.
2. **Content:** the reviewer's own note by default; AI-derived text (the proposed correction and
   evidence) goes in only when the reviewer ticks to include it.
3. **Paratext → Bridge:** a reply or `done` in Paratext is shown on the finding and offered as one
   click, never applied.
4. **Who may post:** any Bridge write role.
5. **The companion Notes 1.1 file** (`paratextNotes/Notes_AI_Suggestion.xml`), `record_paratext_note`,
   `paratext_notes_path` and the 1.1 writer and converters are deleted under the pre-release
   amendment; `validate_comment_list` and `COMMENT_CHILD_ORDER` stay. No migration; files on disk
   are left alone.
6. **Workbench v11 is Benz's:** `paratext_links` (synced) and `paratext_outbox` (not synced) as
   shaped in the #358 body.
**Because:** Paratext desktop reads its own `<CommentList>` notes files and owns them: a direct
write races Paratext's in-memory notes and its Send/Receive merge, and the Notes 1.1 file was the
Data Access web API's format, which desktop Paratext never read and which could not hold a reply or
a resolve. The plugin API writes through Paratext's own write lock and records the real author.
`ParatextData.dll` would tie Bridge to Paratext's internal assembly and its licence, version by
version. A Paratext note has no id in the plugin API, so the footer is the idempotency key, checked
against the notes index before every send; an outbox that synced would let a second device send the
same note again.
**Rules out:** writing any file in a Paratext project folder; ~~Scripture writes from any Paratext
path (`PutUSFM`/`PutUSX`)~~; deleting or reopening a Paratext note; ~~applying a Paratext reply or
`done` to a Bridge record automatically~~; posting to the active project instead of the linked one.
**Amended 2026-11-02 (Benz, #423):** the two struck items are reversed. Bridge may write one
reviewer-confirmed exact verse replacement through the plugin (`put_verse_text`, connector 0.9.0,
under Paratext's chapter write lock, read back after writing), after and never instead of the
verified apply on Bridge's own copy; and a verified Paratext resolve closes the linked Bridge
record with no click. See the 2026-11-02 entry below. Everything else here stands.
**Revisit when:** Paratext's plugin API gains note ids or tags (the footer becomes redundant), or a
team needs notes written while Paratext is closed (that would need Paratext's own data layer and is
a fresh question).

## 2026-10-26 — #358 decision 3's one click: "Mark resolved in Bridge" (Benz, #358)
**Decision:** when a Paratext thread linked to an issue resolution is resolved in Paratext, the card
offers "Mark resolved in Bridge". The click sets the resolution's status to `resolved` and records a
`resolved_from_paratext` event naming the reviewer, the thread and the Paratext resolve comment
(user and date) it followed. (Paratext 9.5 writes a resolve as Status `deleted`, not `done`; Bridge reads both
as resolved, #358 g.) The engine refuses unless the thread is linked to that resolution and
the notes index shows it resolved. Nothing is sent to Paratext, and no new status is introduced.
**Because:** the six answers said "offered as one click" without saying what the click does; the
existing `resolved` status is what the reviewer means, and the event keeps the reason auditable.
**Rules out:** ~~applying it without a click~~; offering it on a thread that is still open in Paratext.
**Revisit when:** ~~findings (not only issue resolutions) carry Paratext links~~ (they do since 2026-11-02, `paratext.queueRecord`, #433).
**Amended 2026-11-02 (Benz, #423):** the click is gone. A verified Paratext resolve closes the
linked record as Bridge reads it (`_reconcile_paratext_closures`), for issue resolutions,
findings and correction proposals alike, recording "resolved in Paratext", the external actor and
the resolve comment on the link and, for an issue resolution, the same `resolved_from_paratext`
event. The click's RPC stays and is refused as already resolved. See the 2026-11-02 entry below.

## 2026-11-02 — Paratext Scripture write, automatic closure, named attribution, all three record types (Benz, #423 / #424 / #425 / #429 / #433)
**Status:** DECIDED by Benz on #423 (comment 6573021022, 2026-11-02 08:54 UTC) and implemented
the same day on PR #437. Benz's five answers, as taken:
1. **Bridge saves.** Bridge owns the reviewed, human-confirmed correction. For a linked project
   the same exact replacement is written through Paratext's supported API and locks
   (`put_verse_text`, connector 0.9.0), persistence is verified by reading the chapter back, and
   Bridge refreshes. Ownership: the apply happens on Bridge's copy first (one writer,
   `edit_verse`, `expected_old_text`) and is verified there; only then is the Paratext write
   queued, with the note's before/after context; Paratext places the original exactly once in
   the verse outside notes or refuses; a refusal is final (never retried blind, the reviewer
   looks first); neither side's text is ever silently overwritten. "Also write to Paratext" is a
   per-apply choice in the review queue, off by default.
2. **Named attribution.** Every note, reply and resolve Bridge sends names the authenticated
   Bridge user (display name and id) on its first line and on the outbox row; a Bridge-origin
   resolve is preceded by a "Resolved in Bridge." comment. Paratext's logged-in user stays the
   author and the editor of record; the Scripture write carries `bridge_user` as evidence only.
3. **All three record types.** A verified Paratext resolve closes the linked issue resolution,
   finding or correction proposal: the link gets `closure` ("resolved in Paratext", external
   actor, resolve comment date, when Bridge saw it); an issue resolution also becomes `resolved`
   with its `resolved_from_paratext` event; a finding or proposal gets the closure and nothing
   else -- no Apply/Reject is invented and CORRECTED is never set. One closure per link; a resolve
   Bridge itself sent is recorded as "resolved in Bridge".
4. **Reference permission.** selvabenz/Paratext-sug-in-context-menu is Benz's; he permits use and
   redistribution. The repository still carries no licence file; this records the owner's
   permission, not a licence. Only its note format was used; no code was copied.
5. **Host acceptance.** Benz tests Paratext. Real-host rows stay NOT RUN until his results are
   recorded; `docs/PARATEXT_HOST_ACCEPTANCE_CHECKLIST.md` is the disposable-project checklist.
**Because:** the maintainer's explicit answers to the questions this entry held while PROPOSED
(kept below for the record).
**Rules out (still):** deleting or reopening a Paratext note; token-level or USX writes; any
automatic resolution of a *source* thread from Bridge decisions (that stays a click once every
proposal in the thread has a terminal decision); writing into a Paratext project folder.
**Revisit when:** Benz's host results land (connector 0.9.0 has not been compiled or run against
Paratext yet), or the plugin API gains note ids.

*The questions as they stood before the decision, for the record:*
**What #423 asks for:**
1. Bridge writing human-confirmed Scripture corrections through Paratext's supported editing
   APIs (`PutUSFM`/`PutUSX`, #429, #430, #431). The 2026-10-26 decision *rules out* "Scripture
   writes from any Paratext path", and `CLAUDE.md` lists "a second Scripture writer, or an
   alternative path for applying corrections to the text" under stop-and-ask: Stage 9B.3b's
   authorized write is deliberately the only one.
2. A verified Paratext thread resolution automatically closing its linked Bridge QA record with
   no second click (#425, #433). The 2026-10-26 "decision 3" entry *rules out* "applying it
   without a click"; today the card offers "Mark resolved in Bridge".
**What was done instead (same day):** the two children that need neither reversal nor a real
Paratext host were implemented and verified in source: #427 (the QA proposal parser, read-only)
and the core of #426 (notes created, replied to and resolved from the Paratext notes panel,
pending state shown, drafts kept). See BUILD_LOG 2026-11-02.
**Questions the maintainer has to answer before either reversal lands:**
- Does the Paratext-API Scripture write replace Stage 9B.3b as the writer for Paratext-linked
  books, or sit beside it? Two writers over one verse need one ownership rule (#424's
  "stale-baseline detection, two-sided refresh, recovery when only one save succeeds").
- Is automatic closure a status change (`resolved`) with an `external` actor in the append-only
  history, as #425 describes, and does it apply to findings and correction proposals as well as
  issue resolutions? Today only issue resolutions carry Paratext links.
- The reference plugin (selvabenz/Paratext-sug-in-context-menu) has no licence file (checked
  2026-11-02 through the GitHub API: `license: null`). Its parser shape was used as a format
  reference only; no code was copied. Reusing more than that is a licensing question (#424).
**If approved:** amend the two 2026-10-26 entries (do not delete them), then the "Rules out"
lines there, then this entry's status. The implementation order in #423 (#424 spike first, on a
real Paratext 9.5 host) still holds; this machine has no Paratext installation.

## 2026-11-02 — Paratext Scripture writes and automatic linked QA closure approved (Benz, #423–#436)

**Decision:** at Benz's explicit request, reverse two restrictions in the
2026-10-26 Paratext write-back decision and its one-click follow-up:

1. **Bridge may write Scripture through Paratext.** The Paratext notes workflow
   may submit human-confirmed corrections through the companion and Paratext's
   supported Scripture editing APIs. This is an approved extension of the
   correction workflow, including the supported text regions and limited marker
   operations planned in #429 and #430. The former blanket prohibition on
   `PutUSFM`/`PutUSX` or equivalent supported Scripture APIs no longer applies.
2. **Resolving a Paratext thread may automatically close its linked Bridge QA
   record.** A second "Mark resolved in Bridge" click is no longer required.
   Implement this for verified links to QA records, not only the existing
   translation-help issue resolutions (#425, #433). Record the external
   resolution, actor, thread/comment identity and time in append-only history;
   repeated refreshes must not create duplicate closure events or sync loops.

**Required behavior:** validate the linked project, current permissions, locks,
source discussion and current Scripture before writing; verify saved USFM and
refresh Bridge from the result. Specify text ownership, concurrent-change
checks and partial-save recovery in #424 before implementing #429. Never
overwrite intervening edits or report an uncertain save as verified. Do not
write Paratext project files directly or use private host data layers.

Automatic QA closure records "resolved in Paratext"; it does not invent an
Apply/Reject decision, assert a Scripture change occurred, or establish semantic
verification. The existing positive-verification and human acknowledgement
requirements for Stage 9B's `CORRECTED` remain. Define a separate closure state
or event where the QA model needs one, with a forward migration as required.
Missing/ambiguous links and conflicting record revisions require reconciliation
rather than guessing which record to close. Handle offline/reconnect delivery
durably and do not silently reopen a record on unrelated note activity.

**Because:** the requested round trip treats Paratext as a supported Scripture
editing host and allows a reviewer's resolution there to complete linked work
in Bridge without repeating the same action.

**Scope:** this supersedes only the Scripture-write ban and mandatory local
closure click in the two 2026-10-26 entries. Other restrictions, including direct
project-file writes and unapproved note delete/reopen actions, remain. Automatic
resolution of a Paratext source thread after all Bridge proposals have terminal
decisions still needs its own completion rules in #433.

**Status when recorded:** policy and planning only. Subsequent merged work and
live-host evidence are recorded in PARATEXT_HOST_ACCEPTANCE_CHECKLIST.md;
the remaining acceptance criteria stay tracked under #423.

## 2026-11-02 — Bridge save ownership, named attribution and resolution scope confirmed (Benz, #423, #437)

**Decision:** Benz answered the remaining questions on the Paratext notes plan:

1. **Bridge initiates and saves the reviewed changes.** Keep one Bridge-owned,
   human-confirmed correction workflow. For a linked Paratext project it submits
   the save through Paratext's supported APIs, permissions and locks, verifies
   the saved result and refreshes Bridge. This is not a choice to replace Bridge's
   workflow with a separate Paratext-only editing workflow. Define concurrent
   changes and partial-save recovery without silently overwriting either copy.
2. **Name the Bridge user who changed and saved the text.** Persist the actual
   authenticated Bridge actor's id and display name with the edit, save and
   resolution history. Surface that name in the linked discussion/audit evidence
   and reports. A resolution initiated there records "resolved in Bridge". If
   Paratext's API records the logged-in Paratext user as native author, retain that
   real author too and distinguish "changed/saved by <Bridge user> through Bridge"
   rather than impersonating another native account. Inspect API support for
   attribution in #424; any host limitation must be visible.
3. **Automatic external closure covers findings, correction proposals and issue
   resolutions.** A verified resolution in Paratext closes the explicitly linked
   work record and records "resolved in Paratext", the external actor and source
   evidence. Keep the underlying proposal, prior decisions and lifecycle events;
   closure does not imply that a proposal was applied or positively verified.
   Stage 9B's separate `CORRECTED` requirements remain. Bridge-origin resolution
   retains its Bridge origin when its echo returns from Paratext.
4. **Reference reuse permission:** Benz states that
   `selvabenz/Paratext-sug-in-context-menu` is his repository and explicitly permits
   its use and redistribution for this work. A fresh repository/API check still
   finds no licence file, no licence text in README and `license: null`. Record
   the owner's grant rather than inventing a standard licence identifier. This
   entry does not claim that the upstream repository's files were changed or
   that third-party material has been relicensed.
5. **Real-host acceptance:** Benz will test Paratext. Prepare the disposable-project
   round-trip checks and evidence checklist under #424/#436; live compatibility
   remains NOT RUN until his results are recorded.

**Status:** confirmed product decisions, not a fresh proposal awaiting the same
approval. API capability checks, safe synchronization design and implementation
remain tasks. No runtime code or Scripture was changed in recording this answer.

## 2026-11-03 — Paratext round trip completed in source: regions, marker rename, two-sided revert, reconciliation, project-wide queue (#424–#436; Joel, for Benz's host walk)

**Decision (implementation of the approved policy, with one point raised for the maintainer):**

1. **Regions.** A QA proposal is applied in its own region and never mapped into
   another. Verse body, footnote and cross-reference text are edited on Bridge's
   copy through the one Scripture writer (`edit_verse` → `apply_scripture_edit`:
   a note lives inside the verse's raw string). A **heading** is edited on
   Bridge's copy through a new journalled writer of `<chapter>.headings.json`
   (`TranslationCoreProject.apply_heading_edit`): refused unless the heading
   still reads as the reviewer saw it, backed up and journalled like a Scripture
   edit, rolled back on failure. **Raised for the maintainer:** CLAUDE.md lists
   "a second Scripture writer" among the stop-and-ask items. A heading is not
   Scripture by the repository's own definition (#180: it is kept out of the
   verse map because its words are not a translation of any source word), so
   this writer is recorded here as a *heading-file* writer, not a Scripture
   writer, and the verse map is never touched by it. If the maintainer reads
   the rule more widely, the heading region drops back to review-only by
   removing the `REGION_HEADING` branch in `paratext_review_decide`; nothing
   else depends on it.
2. **Paratext-only regions.** A book **introduction** (Bridge keeps no copy) and
   a **heading-marker rename** (#430; ms/ms1–3, s/s1–4, cl, cd only, label
   unchanged, unique at the anchor, round-tripped through Paratext's own parser
   before the write) are applied only with "Also write to Paratext" and are
   verified by Paratext's read-back alone. Bridge's heading tag follows a
   rename. Everything else structural stays review-only.
3. **Revert is two-sided and checked on each side.** The latest verified apply
   is reverted on Bridge's copy only while it still equals its post-image; when
   it was written into Paratext, the exact reverse replacement is queued there
   (a deletion is undone by replacing the window around the gap), verified by
   Paratext's read-back, and a comment records the revert on the thread. A
   reverse that cannot be built exactly is reported as manual, never
   approximated. The thread is not reopened (reopen stays a separate question).
4. **Interrupted applies are classified, never retried blind.** An `applied`
   decision without verification is compared with the current text: verified /
   not applied / conflict. The reviewer reconciles it explicitly; an
   unreconciled one blocks further applies on that verse.
5. **Resolution gate, no automatic source-thread resolution.** A thread with QA
   proposals is resolved from Bridge only when every current proposal (reloaded
   from the notes as they are now) has a terminal decision — applied and
   verified in Bridge and, when written there, in Paratext; rejected; completed
   manually. A saved resolve that could not go is retried on its own and never
   reapplies Scripture. Automatic resolution from Bridge decisions remains the
   separate policy question #424 names; the resolve stays a click.
6. **Project-wide queue.** The queue scans the books the reviewer chooses from
   the Paratext notes index (a never-opened sibling is never materialized),
   orders them from a chosen starting book and says where it wraps around, shows
   a sibling's decisions read-only from its own workbench, and acts only on the
   open book. Its state (filter, scope, position, drafts, session start) is kept
   per linked Paratext project in the app settings so it survives a book switch,
   a close and a restart; the workbench v12 table `paratext_review_state` is no
   longer written (schema unchanged; removed at the next bump).
7. **Evidence.** CSV and HTML name the Bridge user (id, display name), Paratext's
   own editor of record, the save verification, the region, the reconciliation
   and where the thread was resolved. Reports can be cumulative or per session,
   saved to a chosen destination when the project folder cannot be written,
   opened in the default browser, and an interrupted generation is cleared and
   reported (the decisions are the evidence; a report is derived).

**Status:** source complete and tested with the connector stand-in; connector
0.10.0 (`text_regions`, `rename_marker`) compiled nowhere yet — Benz's host walk
(`PARATEXT_HOST_ACCEPTANCE_CHECKLIST.md`, sections E–G) is the acceptance for
every region but the verse body, for the rename, the reverse write, lock
revocation, Send/Receive and two devices.

## 2026-11-03 — Windows signing gate relaxed until a signing identity exists (Benz, #413)

**Decision:** The v0.24.0/v0.24.1 release runs failed the Windows leg because
`BRIDGE_WINDOWS_SIGN_COMMAND` is not set: no certificate has been provisioned
(Microsoft's Artifact Signing does not accept the Indian publisher; another CA
must be chosen). Benz decided, relayed by Joel, that a release must not wait on
that: a tagged release now builds and attaches an **unsigned** Windows
installer, flagged in the run summary, while the Defender scan and hash checks
stay as gates. The unsigned-release prohibition of #413 is suspended, not
withdrawn: revert the three `release.yml` lines when the identity exists.

## 2026-11-03 — Windows updater-key gate relaxed for the acceptance-test build (Benz, #413, #321)

**Decision:** v0.24.3's Windows leg stopped at the second gate: no Tauri
updater key pair (`BRIDGE_UPDATER_PUBLIC_KEY`, `TAURI_SIGNING_PRIVATE_KEY`)
has been provisioned. Benz approved (#413, 2026-11-03) a tagged Windows build
**without updater artifacts**, with a warning in the run summary, so the
Paratext acceptance walk can proceed; the Defender scan and exact-artifact hash
checks stay. No `latest.json` feed is published, so an installed app reports
"no updater signing key" and never checks for updates. **Rules out:** nothing
from #321 — key provisioning remains outstanding and the original throw is
restored once the keys exist.

## 2026-11-04 — Configurable quotation QA with reference evidence (Benz, #456)

Benz confirmed a dedicated Quotations filter, editable target-language quotation
rules based on an English preset, and quotations spanning chapters (Matthew 5–7).
He also authorized use of the local reference Bible to identify passages where
both target quotation marks may be absent. This supersedes #456's proposed
chapter limitation and wait for Malayalam-specific examples.

Reference punctuation is review evidence: a complete reference quotation with
exact corresponding target verse keys and no target quotation evidence produces
a **possible missing quotation** finding. It does not prove that direct speech
is required or supply cross-language insertion offsets. Missing/ambiguous verse
correspondence, unavailable reference text, and unbalanced reference quotation
conventions are reported as limitations. Target and reference conventions are
configured separately; no automatic Scripture correction or network access is
introduced.

Rules live in the existing per-book common overrides document and apply to all
collection roots, including lazy imports. Reference folder paths remain in the
existing machine-local setting. The permissive continuation option accepts a
repeated opener at a paragraph/verse start because imported verse text and
reference TSV can omit paragraph markers; a strict no-repeat option is available.
New coverage wording is English pending human Tamil review.


## 2026-11-05 — Preserve reviewed quotation checks by default (Benz, #456)

After CI reported 29 lost human-confirmed Malayalam quotation findings, Benz
chose: "Keep reviewed checks by default; saved project quotation settings take
precedence". The absence of a saved `quotations` member preserves the language
profile's reviewed rule switches and existing per-rule project overrides. An
explicitly saved common quotation policy supersedes the profile's quotation
checks, including a saved English preset or a saved disabled policy. This avoids
fixed curly conversions contradicting a project's selected marks and preserves
book-wide and reference-assisted checks. No reviewed labels are retired and no
benchmark, confidence threshold or golden is changed.

## 2026-11-06 — Review tier default: gpt-5.6-terra (Rina, relayed by Revant, #479)

**Decision:** a fresh install reviews with `gpt-5.6-terra` at medium reasoning
(`DEFAULT_REVIEW_MODEL` in `model_router.py`; the one-model default follows it).
Rina approved it on 2026-11-06 for the paid-token R&D, without waiting on Benz,
on the #469 measurement: Hindi IRV GEN 1, 281 checks, three fresh imports, a
translator judging every disagreement — terra gave the same verdict as gpt-5.6
on 276/281, was wrong once and the only correct run once, at $5.40 a chapter
against $10.18 (about $6,400 against $12,100 a Bible). An install that saved a
model keeps it; Settings > AI provider changes it back at any time, which is why
this is a default and not a behaviour change. **Rules out:** nothing — the
alignment and triage tiers are unchanged (#131 unmeasured), and the two-method
agreement gates of #146 and #219 are untouched.

## 2026-11-12 — A stored gpt-5.6 is switched to gpt-5.6-terra once; the model is an admin's, and confirmed (#492)

**Decision:** three things, the maintainer's (Revant, 2026-11-12). On the first
engine start after the upgrade, a stored review model of exactly `gpt-5.6` (the
main model, and the per-task review model) becomes `gpt-5.6-terra`, once per
installation; the `review_model_switch` setting records that it ran, so the same
model chosen again afterwards is kept. Only a project admin changes the model,
the per-task models or their reasoning effort; the engine refuses anyone else
(`forbidden`), not only the screen. An admin saving a review model other than
`gpt-5.6-terra` confirms it first, with the measured cost per chapter.
**Because:** Settings > Save writes the whole form, so every installation that
saved anything before 0.25 has `gpt-5.6` stored and never saw #479's default,
the maintainer's own among them; and the model was a free-text field anyone
could change by mistake, at about twice the cost per chapter (#469). The
alternative, leaving stored models alone and asking each person to change it,
leaves the machines nobody remembers on the costlier model.
**Reverses:** the "an install that saved a model keeps it" clause of the
2026-11-06 entry above, once. The switch cannot tell an old default from a
deliberate choice of `gpt-5.6`; a person who chose it on purpose chooses it
again. **Rules out:** nothing else. The default, the prices and the alignment
and triage tiers are unchanged, and a single-user installation is its own admin,
so the confirmation is its only guard there.
**Revisit when:** another model is approved as the review default; the approved
name is in two places (`DEFAULT_REVIEW_MODEL`, `APPROVED_REVIEW_MODEL` in
`SettingsModal.svelte`) and the confirmation quotes the #469 figures.

## 2026-11-23 — Headings, psalm titles and the introduction are edited from the editor (Joel, for the team, #507)

**Who decided, and its standing.** Joel, with the team, while the maintainer
(Revant) was on long leave. CLAUDE.md lists each of the three points below under
"Stop and ask before writing any code" and names the maintainer as the one to
ask. He could not be asked, so this is the team's decision in his absence, and
he should look at it again when he is back.

**Decision:** three things, all for #507 (every listed marker is both shown and
editable in the editor).

1. **A heading's text is edited from the editor.** `heading.edit` is a new
   caller of `TranslationCoreProject.apply_heading_edit`, which until now only
   the Paratext review queue called. It covers `\s`, `\ms`, `\ms1`, `\r` and
   their kin. Text only: the marker is not changed and no heading is added or
   removed.
2. **A psalm title before verse 1 is kept, shown and edited.** A `\d` between
   `\c` and the chapter's first `\v` is in no verse; it was stored nowhere but
   the preserved source and could not be seen. The parser now files it with the
   first verse's headings under tag `d`, and it is edited through the same
   `heading.edit`. A `\d` after a `\v` is unchanged: it stays in that verse's
   text, as #180 decided.
3. **Bridge shows and edits the book's introduction.** `book.introduction`
   reads the introduction lines (`\imt`, `\is`, `\ip`, `\iot`, `\io1` ...) from
   `<book>/headers.json`, which the import has always written and nothing read.
   `book.introduction.edit` changes the text of one line through a new writer,
   `apply_header_edit`: journalled with a backup and the before and after,
   refused when the line changed meanwhile, introduction markers only, no
   marker change, no line added or removed.

Two things follow from these and are part of the decision:

- **Where a heading is filed.** A heading after a chapter's last verse now
  introduces the next chapter's first verse, and a heading before the first
  `\c` introduces chapter 1's. So `\ms BOOK TWO` before `\c 42` is drawn at the
  top of Psalm 42, not above the last verse of Psalm 41, and `\ms BOOK ONE`
  before `\c 1` is drawn at all.
- **Export writes these edits.** `_source_preserving_usfm` used to copy every
  heading and introduction line from the preserved source, so a heading changed
  in Bridge (through the Paratext review queue, until now) was missing from
  Bridge's own export. A heading, title or introduction line that differs from
  the source is now written back in its own place. One that was not changed is
  not touched: an unedited book still exports byte for byte.

**Because:** the requirement is that a reviewer can read and correct these in
the editor. A psalm's title and a book's introduction are the team's translated
text; before this they were invisible in Bridge and could be changed only by
editing the USFM file outside it. Poetry and titles are most of what a reviewer
looks at in Psalms.

**Reverses:**
- #180's "a heading after a chapter's last verse is filed a verse early".
- The part of the 2026-11-03 entry that says the introduction is Paratext-only
  because "Bridge keeps no copy" of it. Bridge does keep a copy and now edits
  it. The Paratext review queue's introduction region is **not** changed by
  this: it still writes to Paratext only and does not touch `headers.json`.
  Making the two agree is a separate question.
- CLAUDE.md's "`\d` is deliberately NOT split out", for the one position where
  there is no verse to keep it in.

**Rules out:**
- A second Scripture writer. A verse's text is still written only by
  `apply_scripture_edit`. A title before verse 1 is the translation's own text,
  but it is in no verse: its words were not alignable target words before and
  are not now, and no check that reads verse text reads it.
- Changing a marker, or adding or removing a heading or an introduction line,
  from the editor.
- Anything automatic. Each change is a reviewer's own save on text they see.

**Costs, known when this was taken:**
- A project imported before this keeps its old filing: a title before verse 1
  is not shown, and a heading before a `\c` is still drawn a verse early, until
  the book is imported again. Nothing is migrated (pre-release amendment,
  CLAUDE.md).
- For such a project, export leaves alone any verse whose stored headings do
  not line up with the source by count, so it cannot write the wrong heading.
- A Paratext heading proposal is looked up among the headings of the note's
  verse. For a heading that sits before a `\c`, that lookup may now miss
  Bridge's copy and the proposal becomes review-only. Read from the code; not
  tried against a Paratext host.

**Revisit when:** the maintainer is back; when Bridge has its first real user
(re-import is then no longer free, and the heading filing needs a migration);
and if a team wants the words of a title before verse 1 aligned to the source,
which this deliberately does not do.

## 2026-11-24 — One click of "Align with AI" may cover several chapters or the whole book (Joel, for the team, #517)

**Decision:** Joel asked for the editor's "Align chapter with AI" to become "Align
with AI": a dialog where the reviewer picks one, several or all chapters of the
open book and presses Start. Taken by Joel for the team on 2026-11-24, while the
maintainer was on leave, and to be looked at again on his return.

CLAUDE.md lists a change to the auto-apply behaviour as a question to ask first.
This one was asked and answered before any code: the rule for what is written is
the #219 decision above, unchanged, and what grows is how much one click covers.

**What stays exactly as #219 decided:**
- Only what two passes agree on is written, each with `origin: "ai-auto"`. A
  single-pass claim is a suggestion. A word neither pass placed is reported and
  never forced.
- A reviewer's alignment, link or null decision is never written over.
- It runs only on the reviewer's explicit Start, and the number of requests and
  the cost (or "uses your ChatGPT plan allowance") are shown before anything is
  sent.
- Nothing about Scripture text or findings.

**What changes:**
- One Start may write alignment for many chapters instead of one. The engine
  already accepted a list of chapters and a `book` scope (#221); only the UI
  held it to the open chapter.
- The run is watched from one store and survives the dialog being closed and
  the editor screen being left, so a long run is never out of sight.
- Cancel stops after the request in flight; chapters already finished keep what
  was written. Resume runs what is left.
- On a ChatGPT sign-in the job stops when the plan's limit is reached, as the AI
  review job does, instead of sending and failing every remaining request.

**Rules out:**
- Writing on one pass's say-so, at any confidence.
- Starting a run without the reviewer's click, or without the cost shown first.
- Treating this as a precedent for Scripture text or findings.

**Costs, known when this was taken:**
- A larger amount is written before a reviewer has looked at any of it. The
  agreement of two passes is correlated and uncalibrated
  (`two-pass-agreement-v1`), and its precision has not been measured (#131). A
  wrong agreed link in a whole-book run is one of many, and is found only when
  that verse is reviewed. Each verse keeps its verdict and **Undo a verse**.
- Every selected chapter is sent, including one that is already fully aligned.
  A reviewer's work is protected word by word, but the requests are paid for.
  Skipping or marking aligned chapters is not part of this.
- A whole book is hundreds of requests. The dialog says the count and the cost;
  it does not say how long it will take.

**Revisit when:** the maintainer is back; when #131 gives a measured precision
for two-pass agreement; and before any run is allowed to start without a click.

## 2026-11-25 — A proofreading run: Benz's toolkit, with Bridge's own AI as its reader (Joel, for the team, #505)

**Decision:** Bridge can run a publishing-level proofreading check of chosen books
from the dashboard. It runs the toolkit Benz shared (`bible-qa-universal`, now
`engine/proofreading_toolkit/`) as he wrote it, and uses Bridge's own AI client,
on an API key or a ChatGPT sign-in, as the reader that the toolkit's skill
describes. Taken by Joel for the team on 2026-11-25, while the maintainer was on
leave, and to be looked at again on his return.
**Status:** merged to `main` on 2026-11-25 (PR #523, merge commit `51b2952`), after
Joel proofread one short book in the desktop app and CI passed on the branch. Not
released: the release workflow's smoke test has not yet run this on macOS or Linux.

**This is not what #505 first described.** The issue proposed starting the Claude
Code CLI once per book. Joel dropped that on 2026-11-25 ("the Claude CLI is having
challenges") in favour of the sign-in the team already has (#506). Three things the
CLI design would have needed a ruling on do not arise: whether a third-party app may
run `claude -p` under a user's claude.ai login (Anthropic's Agent SDK pages say
third-party products may not offer that login without approval, and say nothing
about a spawned CLI), a model writing Python that Bridge then executes, and shell
writes that cannot be sandboxed on native Windows.

**Three rules in CLAUDE.md that this touches, and how each was settled:**

1. **Gotcha 14: USFM is read by exactly two modules.** The toolkit's
   `tools/project.py` reads USFM with its own regular expressions. Joel was asked
   before anything was bundled and allowed it, on these terms: the tools run in
   their own process (`bridge-engine --proofread-tool`, `proofread_tool_main.py`),
   they are pointed only at staged copies that Bridge writes for the run
   (`<data>/proofreading/<project>/stage`), and nothing they parse is read back as
   Scripture. It is the shape the vendored Greek Room USFM checker already has: a
   separate tool on its own input. No Bridge module gained a USFM regex;
   `tc_ai_bridge/proofreading.py` does not parse USFM at all.
2. **A third vendored tree.** The toolkit is not under `engine/vendor/` and is not
   vendored: it has no upstream repository. It is Bridge-owned code, copied
   unchanged, with what was found while integrating it and every later change
   listed in `engine/proofreading_toolkit/NOTICE.md`. #505 flagged this for the
   maintainer; it stays flagged.
3. **A network path.** None is added. The reader is the existing optional,
   human-invoked `ai_client.py` path, through `BridgeEngine._ai_client`. Nothing on
   the import, open or check path touches the toolkit or the AI, and Bridge works
   unchanged without an AI provider.

**What a run does:**
- It starts only on a reviewer's Start, in a dialog that shows the AI in use, the
  reference Bible, the books, and an estimate (requests, tokens, dollars or "uses
  your ChatGPT plan allowance") worked out offline before anything is sent.
- For each chosen book it stages the current text, runs the toolkit's lead tools,
  sends the AI a few chapters at a time with the reference beside them and the
  toolkit's own rules (`SKILL.md` sections 4 and 5, the meaning and theology
  checklist, the language profile), runs the toolkit's `q.py` and `nearby.py` on
  the findings the AI was unsure of and asks it again, and then runs the toolkit's
  `build.py`, which keeps a finding only if its quoted words stand in the text.
- The AI returns findings as data against a strict schema. Bridge writes the
  toolkit's findings file itself, every value through `repr()`. Nothing a model
  wrote is executed.
- It writes: the findings, per chapter, to each book's workbench
  (`proofreading_results`, schema v13, on this device only); each book's run to
  `.bridge/collection.json` `proofreadRuns[]`; and the toolkit's own files (CSV,
  Excel workbook, Paratext notes file, run report) to the run folder under Bridge's
  data folder.
- The app is read-only while it runs, as during Collection QA, and the two never
  run at once. A book unchanged since its recorded run is skipped. A cancel or a
  reached plan limit keeps the books already read and the chapters already read of
  the book in flight.

**Rules out:**
- Any write to Scripture, alignment, a finding, a decision or a project file other
  than the two named above. A proofreading finding is a row in a report: nothing
  applies it, and it is not a `QaFinding`.
- Sending anything to Paratext. The toolkit's notes file is written to the run
  folder and stays there.
- Starting a run without the reviewer's click, or without the estimate shown.
- Executing text a model returned, in any form.
- A tool reading a project folder, Bridge's stored text or the reference folder
  itself.

**Costs, known when this was taken:**
- **The quality of the findings on this reader is unproven.** The toolkit was
  calibrated on a Claude model working as an agent over many turns. Here another
  model answers one structured request per few chapters. No real book has been
  read through this path yet: every test uses a scripted reader. Until someone
  compares a real run with the toolkit's own Telugu results (it reproduced Daniel,
  Obadiah and Jonah), treat the report as unvalidated.
- The reference Bible's text is sent to the AI provider with the translation. For
  a licensed text such as the ESV that is a question for whoever holds the licence.
- Only Telugu has a language profile. Every other language gets the generic
  checks, and the AI is told that rows resting on unreviewed language rules are
  Confidence Medium with decision Review, as `SKILL.md` section 0 says.
  `make_profile.py` and `approve_candidates.py` are bundled but not wired: drafting
  a profile needs a linguist's approval step Bridge has no screen for.
- The toolkit's `cost.py` describes a Claude agent session and is not used for the
  estimate. Bridge's estimate is its own, from the size of the text.
- From the frozen exe each tool call costs about 2.6 s of start-up (measured, ten
  calls in 25.8 s). A long book makes a few hundred.
- `openpyxl` moves from a development tool to a runtime dependency, and
  `bridge-engine` gains a second argv mode.
- A second set of scripted checks now exists beside Language QA's, and some of its
  leads repeat what Collection QA reports. Joel chose to run everything the toolkit
  checks; the leads are input to the reader, not findings.

**Not decided here:** sending findings to Paratext or into the Paratext review
queue (the parser there accepts only an `[AI-QA ...]` header, and the queue reads
only a linked Paratext project's notes); language profiles for new languages;
applying a finding from the report; syncing findings to the hub; proofreading a
single-book project from the dashboard (the bar follows Collection QA's gate).

**Revisit when:** the maintainer is back; when Benz has seen it run on a real book;
and before a proofreading finding is allowed to change anything.

## 2026-11-30 — Accept on a proofreading finding opens the verse editor with the proposal in place (Joel, for the team, #528)

**Who decided.** Joel, for the team. He said on 2026-11-30 that he had been
given the authority to take the decisions on this work. Who gave it, and in
what words, is not recorded here; the maintainer should look at this entry as
he does the three taken in his absence (#507, #517, #505).

**What was asked.** Testers of 0.27.0 wanted to act on a proofreading finding
from the Review panel's Proofreading tab: Accept, to take the proposal into the
verse, and Ignore, to put a finding aside in a list of rejected ones.

**Decision.** Accept, in this form and no wider. On a finding that has a
proposal and is in a verse's own words, Accept opens that verse in the verse
editor the reader already has, with the proposal put in place of the words the
finding quotes and selected (drawn green), so the reviewer sees exactly what
changed. The reviewer changes it further if they wish and saves, or cancels.
The save is the editor's: `verse.edit` with the text the edit started from,
journalled, refused if the verse changed meanwhile, re-checked afterwards.

**Why this form.** It was Joel's proposal, and it is the smallest thing that
does what was asked. It adds no writer and no route around the editor: the
#505 entry ruled out "any write to Scripture" by the proofreading run, and that
still holds, since the run writes nothing and neither does the tab. What
reaches Scripture is a reviewer's own save of text they have in front of them.
It is the shape of Greek Room's "Accept and edit", with one difference kept on
purpose: Greek Room's fix can be applied in one click; this one always stops in
the open editor.

**How a taken proposal is known.** It is not recorded. Whether a proposal
stands in the verse is read from the verse's text each time (the quoted words
gone and the proposal's there: "Applied"; the quoted words gone otherwise:
"Verse changed"). Nothing is stored, so nothing can disagree with the text, and
there is no schema change.

**Rules out:**
- A write without the reviewer's save in the editor: no one-click apply, no
  automatic apply, no applying more than one finding at a time.
- Guessing where the words are. If they stand more than once in the verse, or
  not as stored (a marker among them), the verse is opened unchanged and the
  reviewer is told to make the change by hand.
- Findings outside a verse's own words: a heading's, a footnote's, a
  cross-reference's and the introduction's get no Accept.
- Turning a finding into a `QaFinding`, giving it a stored status or a
  decision, counting it in the panel's open count or in any report or progress
  figure, and sending anything to Paratext.
- Accept in a Review panel moved to its own window: the editor is not there.

**Costs, known when this was taken:**
- **The findings are still unvalidated** (#505): one short book judged by eye.
  Accept makes it one click easier to take an unproven proposal into Scripture.
  The stop in the editor is the safeguard, and it is only as good as the
  reviewer's reading.
- "Applied" is an inference from the text, not a record. A verse that already
  held the proposal's words for another reason reads as applied; a proposal
  taken and then reworded reads as "Verse changed". Nobody can later ask who
  accepted which finding, beyond what the verse's own change history shows.
- A proposal is placed in the stored text, which carries USFM markers. Quoted
  words that cross a marker cannot be placed and fall back to a hand edit.
- The proposal's words are told apart only while they are selected: a textarea
  cannot colour part of its text, so the green goes with the first click in it.

**Not decided here:** Ignore and a kept list of rejected findings. That needs
a decision store: `proofreading_results` is rewritten by every run and is kept
on one computer, so a new workbench table and a schema bump (v13 to v14), on
projects that are now real ones, and with it the questions of whether such
decisions sync to the hub and what becomes of one when the book is proofread
again. Also not decided: Accept for headings, footnotes or the introduction;
any bulk or one-click form; recording acceptances.

**Revisit when:** the maintainer is back; when the findings have been compared
with the toolkit's own on a real book; and before any of the "not decided"
items is built.

## 2026-11-30 — Reject on a proofreading finding is kept, on one computer (Joel, for the team, #528)

**Who decided.** Joel, for the team, the same day as the Accept entry above and
on the same authority. He was asked three things and answered: yes to the
schema change, on this branch, and "go with one computer now then we plan later
if needed".

**Decision.** A reviewer can set a proofreading finding aside (Reject) and
bring it back (Restore), from the Review panel's Proofreading tab. The decision
is kept in the book's workbench in a new table, `proofreading_decisions`
(workbench schema v13 to v14), one row per finding, on this computer only.

**What a rejection is.** A reviewer's note that a finding is not wanted. The
finding is still a row of the report: in the report table and in the export it
stays, marked "Rejected"; in the Review tab it leaves the lists and the counts
for a Rejected list at their foot. It is keyed by the finding's id, which was
made the same across runs for this (`proofreading.finding_id`), so reading the
book again does not bring a rejected finding back as new. Restore is kept as a
decision ("restored"), not as a deleted row, and every change is a change_log
event, so the history says the finding was once set aside.

**Why a table and not something lighter.** The findings table is rewritten by
every run, so a flag on a row would be lost at the next reading. Browser
storage would have held it, but a reviewer's decisions are human-owned records
and those live in the workbench (`docs/TEAM_ARCHITECTURE.md` section 3), where
they are backed up with the project and can be synced later without being
moved.

**Why one computer.** Joel's call, to start small. It also matches what a
rejection is about: the findings themselves are device-local, tied to the text
as it stood on the computer that read it. Sharing rejections without sharing
findings would hand another computer decisions about rows it may not have.

**Rules out:**
- Any write to Scripture, alignment, a check finding or a check's decision.
- A rejection changing what the next run sends to the AI, or what the run
  records: the reader is not told what was rejected.
- Deleting a finding. Reject hides it from the working list and nothing more.
- Rejecting from the dashboard's report or the report dialog: those show the
  mark and do not change it. Rejecting a finding of a book that is not the one
  open: the open book's workbench is the one open for writing.
- Any other stored decision on a finding: an acceptance, a note, a status.

**Costs, known when this was taken:**
- **A project opened with this build cannot be opened again with 0.27.0.** The
  workbench becomes v14, and an older build refuses a database newer than it
  understands, as designed. The change is additive (one new table, nothing
  else touched), a backup of the database is written before the upgrade
  (`backups/pre-workbench-v14-*`), and a test builds a v13 database, upgrades
  it and compares every earlier row. It is still a one-way step on real
  projects, and the first since Bridge has had them.
- The header's counts ("52 findings") are what the reading found, rejected
  ones included; the Review tab's counts are what is still open. Two numbers
  for one book, by design, and a possible source of questions.
- Rejections are lost with the computer, and a teammate does not see them.
- The export gained a column ("Rejected"), which changes the file's shape for
  anything that reads it by position.

**Not decided here:** syncing rejections to the hub; a reason or a note with a
rejection; recording acceptances; rejecting several findings at once;
telling the reader what was rejected; whether a rejection should lower the
counts the dashboard and the report show.

**Revisit when:** the maintainer is back; when a second person works on the
same book's findings; and before rejections are allowed to change anything
other than what the Review tab lists.

## 2026-12-01 — A proofreading run holds only the books it has still to read (Joel, for the team, #528)

**Who decided.** Joel, for the team, on the authority he reported on
2026-11-30. It changes one line of the 2026-11-25 entry (#505): "The app is
read-only while it runs, as during Collection QA." For the maintainer to look
at with the rest.

**What was asked.** The team, working while a run went on, could not open a
book or align a verse, for as long as the run lasted; a run of a whole Bible is
hours. Joel asked that a book the run has finished be open for work at once.

**Decision.** A run holds a book from its start until that book's reading
ends: the books waiting their turn and the one being read. Every other book of
the project can be opened, edited and aligned while the run goes on: the ones
it has finished, and the ones that were never in it.

**Why that line and not another.** It is where the run stops touching a book.
A run reads each chosen book's text as it stood when the run started, and
writes that book's findings when its reading ends; after that it neither reads
nor writes the book again. A book that was not chosen is copied once at the
start, as imported, for the whole-translation counts, and never again. So work
on those books cannot disturb the run, and the run cannot disturb the work.

**What still waits for the whole run, on every book:** a check job (a chapter's
or a book's), Collection QA, an AI review, and another proofreading run. The
engine refuses each. The first two and the last already were; AI review is
refused since this decision, because until now the read-only app was what kept
it away, and a review beside a run would draw on the same provider and the same
plan allowance. A verse's own re-check after a save, and Greek Room on one
verse, are not jobs and run as usual.

**What does not change.** A book the run has still to read is held exactly as
the whole app was: no opening it from another book, no editing, no aligning, no
Accept or Reject on its findings. The hold is in the frontend, as it has been
since #505; the engine does not refuse an edit of such a book, and did not
before. It does refuse `proofreading.decide` for one, since that book's
findings are about to be rewritten.

**Rules out:**
- Unlocking a book that is waiting or being read. Its findings would be about
  a text the reviewer was changing under the run.
- Starting a check job, Collection QA, an AI review or a second run beside a
  run, for any book.

**Costs, known when this was taken:**
- **A finished book's report is about the text the run read.** A verse edited
  afterwards still has its findings; the Review tab marks a proposal whose
  words are gone as "Verse changed" or "Applied", and the next reading sees the
  book has changed and reads it again.
- Alignment with AI, an AI explanation of a finding and the other AI features
  that are not an AI review are not refused during a run. They are a person's
  click on one verse or one job, and they share the provider with the run. Not
  looked at as a load question.
- `.bridge/collection.json` is rewritten in every book's folder each time the
  run finishes a book, with no lock. Editing, aligning and opening a book do
  not write that file; adding books to the project and relinking Paratext do,
  and both could be done beside a run before this decision as well. A write
  that met the run's would lose one of the two updates.
- The rule is harder to say than "read-only": which books are free depends on
  where the run has got to. The book list shows it (a spinner, a still ring, a
  report icon), and the notice on a held book names the two ways out.
- It was built and tested against a scripted reader: one test holds a run on
  its second book and edits, re-checks and decides on the first. Nobody has yet
  worked in a real project while a real run went on.

**Not decided here:** holding less than a whole book (a chapter being read);
letting a run start while a check job or an AI review is going; an engine-side
refusal of edits to a held book; a lock on `.bridge/collection.json`.

**Revisit when:** the maintainer is back; after the first real run with people
working beside it; and if a lost update to `.bridge/collection.json` is ever
seen.

## 2026-12-01 — Accept on a proofreading finding, for every text that has an editor (Joel, for the team, #528)

**Who decided.** Joel, for the team, on the authority he reported on
2026-11-30. It widens the Accept entry of that day, which ruled out "findings
outside a verse's own words: a heading's, a footnote's, a cross-reference's and
the introduction's" and listed them under "not decided".

**What was asked.** A finding in a book's introduction had no Accept. Joel
asked for it there, and wherever else it was missing.

**Decision.** Accept is offered on any finding that has a proposal and whose
text has an editor in Bridge, and it opens that editor, with the proposal in
place of the quoted words and selected:

| The finding is in | The editor | Its writer |
|---|---|---|
| a verse's words | the verse editor | `verse.edit` |
| a footnote or a cross-reference | the verse editor: a note is part of the verse's stored string | `verse.edit` |
| a heading | that heading's own editor (#507) | `heading.edit` |
| the introduction | that line's own editor (#507) | `book.introduction.edit` |

The reviewer changes the text further if they wish and saves, or cancels.
Nothing is saved by Accept.

**Why this is the same decision and not a new kind.** Each editor and each
writer existed before; #507 decided that a reviewer may change a heading's and
an introduction line's text from the editor, by "a human's explicit save,
journalled, and refused when the text changed meanwhile". Accept does the
first keystrokes of such an edit and stops. #507 left "any automatic edit of
these" undecided; this is not one, since nothing is written until the reviewer
saves.

**How the text is found.** By the finding's quoted words, which must stand
once. For a heading the search is over the chapter's headings, not the verse
the reading named: the reading attaches a heading to a verse by its own rule,
and Bridge keeps it with the verse it introduces. For the introduction it is
over the lines Bridge shows. Words that stand in two headings or two lines, or
in none as stored (a marker among them), open nothing, and the card says to
make the change by hand.

**Rules out, as before:** a write without the reviewer's save; more than one
finding at a time; guessing between two places. **And for these two:**
changing a heading's or a line's marker, and adding or removing one. Accept
only replaces words inside a line that is there.

**Costs, known when this was taken:**
- The findings are still unvalidated (#505), and an introduction or a heading
  is where a reader's proposal is most a matter of style.
- A note's proposal is placed in the verse's stored string. If the same words
  stand once in the verse and the note is elsewhere, the proposal goes where
  the words are: the reviewer sees it selected before saving, and that is the
  safeguard.
- For a heading or the introduction, "Applied" is shown only when the
  proposal's words are found. When neither the words nor the proposal are
  found, the card says nothing and keeps Accept, which then answers that the
  words are not there. The reading's idea of a heading is not always Bridge's,
  so "changed" could not be claimed.
- The Paratext review queue's introduction region is still Paratext-only
  (#429); nothing here sends an accepted change to Paratext.

**Not decided here:** recording acceptances; one-click or bulk forms; a
finding whose text has no editor in Bridge (the book's title lines in
`headers.json`).

**Revisit when:** the maintainer is back, with the entries of 2026-11-30.

## 2026-12-03 — A print preview of the open book, set with Typst (Joel, for the team, #532, #533)

**In short.** A reviewer can ask for a print preview of the book that is open:
its current text as printed pages, with a choice of layout and font, and a PDF
to save. The pages are set by Typst, the typesetter behind BCS's Bible Glyph,
with Glyph's page styles. Bridge reads the book with its own reader, writes
nothing to the project and uses no network. Taken by Joel for the team; for the
maintainer to look at.

**What was decided, one line each.**

| Question | Decision |
|---|---|
| Typesetter | Typst, as the Python package `typst==0.15.2` (Typst 0.15.1 inside, Apache-2.0), pinned exactly. |
| How Bridge carries it | A third sidecar, `bridge-print-preview`, frozen by PyInstaller from that package, beside `bridge-engine` as `bridge-usfm-checker` is. Not inside `bridge-engine`. |
| USFM | Read only through `usfm_parser.py` and `usfm_verse.py`. Glyph's parser (`usfm-grammar`) is not added; gotcha 14 stands unchanged. |
| From Bible Glyph | Its Typst style file, copied in as Bridge-owned (`engine/print_templates/`, with a notice). None of its Python, none of its web service. |
| Verse text and Typst | Text is handed to Typst as string literals, never as markup. |
| What the reader does not expose | Tables, pictures, sidebars and chapter labels are not drawn in version 1. The preview lists what it can count and says once what it cannot. |
| Scope | The open book, from a top-bar button between Export project and Settings. |
| Options | Columns (one, two), page size (A4, Letter), font, hyphenation, footnotes, cross-references, page numbers, verse numbers, drop-cap chapters. |
| Fonts shipped | The open-licence faces Bridge already shows on screen, unpacked from WOFF2 to TrueType (`engine/resources/fonts/print/`). A reviewer may add fonts, kept on that computer. |
| Output | SVG pages for the preview, one PDF made in the same layout run for Save as PDF. |

**Why Typst and not something already in Bridge.** The other candidates were
weighed on 2026-12-03 from what is known of them, none run here: the webview's
own print CSS (no dependency, but the three webviews page differently and none
puts a footnote at the foot of the page), Paged.js (slow on a whole book,
little maintenance), WeasyPrint (needs Pango and GLib, hard to freeze on
Windows), ReportLab and fpdf2 (weak complex-script shaping; Bridge would write
the page layout itself), PTXprint (needs a TeX installation). Typst is one
self-contained compiler, works offline, shapes Indic scripts, and is what
Glyph's styles are written for, so a preview looks like what Glyph prints.

**Why a third sidecar, when the first plan was to build Typst into the
engine.** That plan had a gate: engine start-up was not to grow by more than
about 0.3 s. Measured on Joel's machine (median of five, two rounds, frozen
builds): the engine went from 20.9 MB to 49.7 MB, `ping` from 1.9 s to 2.8-3.0
s, and each `--proofread-tool` call from 1.4-1.5 s to 2.0-2.3 s. A onefile
executable unpacks all of itself at each launch, and the compiler's module is
62 MB whether or not a preview is asked for. As its own executable the helper
is 34 MB, starts in 1.6 s, and the engine is exactly as it was. Joel chose the
helper when shown the numbers. The official Typst command-line binary was the
other option; it would mean fetching, verifying and signing a third-party
binary on three systems, and reading the font list from text.

**Why this does not touch the invariants.**
- *Offline.* The generated document imports only the bundled style files. The
  helper is given a package cache inside the run folder, so a compile that ever
  reached for a download would leave it there. Nothing on the import, check or
  open path touches any of this.
- *One USFM reader.* `tc_ai_bridge/print_typst.py` parses nothing: verses,
  headings and header lines go through `lift_verse`. One small function was
  added to `usfm_verse.py` (`dropped_content_markers`), so the preview can say
  it left a picture out without a regex of its own.
- *No writer.* A preview reads the open book once, at the click, and writes a
  run folder under the app's data folder. It writes no project file and no
  database row. A test hashes the project before and after.
- *No schema change* in any of the three databases.

**What a reviewer adds.** A font file (`.ttf`, `.otf`, `.ttc`) is copied to
`<data>/fonts/` and kept only if Typst can read it. It serves every project on
that computer and is not synced. A chosen font is embedded in a saved PDF; the
dialog says to add only fonts one has the right to use. Bridge ships none of
them.

**Costs, known when this was taken.**
- The installer grows by about 34 MB (the helper) and 6.6 MB (23 font files).
- Typst is pre-1.0. The pin is exact, and the styles must be checked against
  a new version before it moves.
- Glyph's way of gathering a page's cross-references does not always settle:
  on Luke, Typst gives up after five passes. Pages are still made; the preview
  says a note or a running head may sit on a neighbouring page.
- Hyphenation is offered only for the languages Typst carries patterns for.
  For Indic scripts Glyph uses a Typst package and pattern files that Typst
  downloads; they are not bundled, so the switch is refused for those
  languages with the reason. Not tried here.
- "Drop-cap chapters" is the large chapter number at the start of the first
  verse, as Glyph draws it, not a two-line drop cap with the text wrapped
  beside it. Typst has none built in. Not tried here.
- Glyph's source has no licence file. Joel's word on this day is that it is
  BCS open source; `engine/print_templates/NOTICE.md` records that.
- Nobody has compared a preview with a page Glyph or a press produced. What
  was looked at: Philippians and Luke of the Tamil IRV, by Claude, as images.

**Rules out.** A preview of text that is not saved; any write to the project;
a download at run time; a second USFM parser; Typst in `bridge-engine`.

**Not decided here.** Tables, pictures, sidebars and chapter labels (each
needs the reader extended, with tests); several books in one document;
diglot; text size and other page sizes; Glyph's publisher templates; bundling
hyphenation patterns; syncing added fonts through the hub; a preview started
from the dashboard's book row.

**Revisit when:** the maintainer is back; and before the `typst` pin moves.

## 2026-12-04 — Print preview: long words break between syllables; the print editor is held back (Joel, for the team, #532, #533)

**In short.** The print preview now breaks a long word in an Indic script at
the end of a line, between two syllables, so a justified column no longer has
wide gaps between words. Bridge works out the places itself, by rule, with no
download. Asked for by Joel on 2026-12-03 after the team saw the gaps in
Malayalam. A print editor was tried the same day; the team wants more changes
to it, so it is not part of this and stays on a local branch. Taken by Joel for
the team; for the maintainer to look at.

**What was decided, one line each.**

| Question | Decision |
|---|---|
| Where a word may break | Between two orthographic syllables: a consonant, the consonants joined to it by a virama, its vowel sign and its modifiers stay together. A consonant that carries only a virama, and a Malayalam chillu, stay with the syllable before, so no line starts with one. |
| Limits | A word of fewer than four syllables is never broken; at least two syllables stay on each side of a break. |
| Which languages | Thirteen: ta, ml, te, kn, gu, or, hi, mr, ne, sa, bn, as, pa. For these Typst's own hyphenation is switched off. Languages Typst has patterns for keep Typst's. Any other language: the switch is refused with the reason. |
| What is drawn at a break | The reviewer's choice: a hyphen (a soft hyphen in the text) or nothing (a zero-width space). For languages Typst hyphenates itself it is always a hyphen. |
| Where the marks live | Only in the Typst string literals, as they are written. Not in the stored verse, not in any project file. |
| Not broken | Headings, titles, the running head, centred and right-aligned paragraphs. |
| Default | Hyphenation is on. The remembered options moved to a new key, so a reviewer who had it off (because it was refused) gets it on. |
| Letter spacing | A second switch, off by default: a justified line may stretch a little between letters (Typst's `justification-limits`, -0.01em to 0.03em). Refused for scripts written under a head line and for joined scripts (hi, mr, ne, sa, bn, as, pa, ur, ar, fa). |
| Text size | The body text's size in points, 6 to 16 in half points, 9 by default (the size the page styles were written at). Headings, notes and verse numbers are set relative to it and scale with it. Asked for by Joel on 2026-12-04; "text size" was left undecided on 2026-12-03. |
| The print editor | Not on `main`. The whole trial is one commit on a local branch, `printEditor`. |

**Why by rule, and not Glyph's way.** Glyph hyphenates Indic text with a Typst
package and pattern files that Typst downloads. A download at run time is ruled
out (DECISIONS 2026-12-03). A syllable rule needs only `unicodedata`, which
Python carries.

**Why this does not touch the invariants.**
- *Offline.* Nothing is fetched; `indic_syllables.py` imports `unicodedata`
  and nothing else.
- *One USFM reader.* The rule works on plain words the reader already lifted.
  It parses nothing.
- *No writer.* The break marks go into the derived Typst document. A test reads
  the stored verse back after a preview and finds no mark in it.
- *No schema change, no new dependency.*

**Costs, known when this was taken.**
- The rule is not a dictionary. It breaks at syllables, not at word parts
  (root and suffix), and a reader may find a break they would not make. Nobody
  who reads any of the thirteen languages has checked the rule. The tests pin
  it on a few words a script, as written. Joel and the team looked at
  Malayalam pages and found them good.
- A book takes about a second longer to set with breaks on. Luke in
  Malayalam, two columns, from source on Joel's machine on 2026-12-04: 1.1 to
  1.4 s without breaks, 2.3 to 2.5 s with (11,442 break places); Judges 0.7 to
  0.9 s and 1.6 s. The 16 to 25 s reported on 2026-12-03 was measured with the
  print editor's position marks in the document and is not this preview's
  cost.

**What the editor trial found that the preview needed to know.** While the
editor was in the working tree, every preview carried the editor's invisible
position marks, and those marks doubled the space between every two words. The
preview the team approved on 2026-12-03 and 04 was that one. With the marks
gone the pages are tighter: the English Judges the team looked at is 17 pages
in two columns, not 18. So the preview on `main` is not, page for page, the one
the team saw; it is the same preview without that fault.

**Rules out.** A break mark in stored text; a download for hyphenation; a
dictionary bundled without a new decision.

**Not decided here.** The print editor, in any form. Breaks at word parts.
A reviewer's own break or no-break mark on one word. Other scripts.

**Revisit when:** the maintainer is back; when a reader of one of these
languages reports a bad break; when the editor is taken up again.
