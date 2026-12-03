# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

Read it before writing code here. It records the constraints that are not visible
from the source and the ones that are expensive to get wrong. If a request in your
session conflicts with anything in this file, stop and say so rather than working
around it — ask the maintainer (@RevantCI).

`CONTRIBUTING.md` is the companion: this file holds the technical constraints, that
one holds the idea → issue → PR flow.

## What this is

Bridge is a local-first Bible translation QA workbench (a rewrite of a legacy
Python/Tkinter tool): one Tauri+Svelte desktop window driving a single
long-lived Python sidecar process (`bridge-engine`) over a JSON-lines
stdio protocol. The sidecar composes Greek Room QA/NLP checks (Wildebeest,
USFM structural checker, versification) with 30+ pre-existing
`tc_ai_bridge` business-logic modules (translationCore project I/O,
alignment, import, Paratext/Logos, transaction safety) — none of that
existing logic was rewritten, only wrapped behind one protocol.

Windows (`x86_64-pc-windows-msvc`) is the only verified target so far.
`release.yml` also builds macOS (Apple Silicon, ad-hoc signed) and Linux
bundles since 2026-10-12 (#250 on selvabenz/Bridge), smoke-tested in CI.
Joel reported on 2026-11-26 that some users run Bridge on macOS and Linux and
find it fine; which version, and what they exercised, is not recorded, so
nothing there counts as verified. #251–#253 there list the known runtime gaps
(secret store, data folder, shutdown signal).

## Commands

### Python engine (`engine/`)

```bash
cd engine
pip install -e ".[dev]"
pytest -n auto            # full suite, parallel (pytest-xdist) -- ~3x locally; CI stays serial, see ci.yml
pytest -n auto -m "not slow"   # inner loop: drops the sidecar/subprocess/concurrency tests
pytest tests/correction   # one area; tests/ is packaged by engine area (see below)
```

`testpaths`, `pythonpath`, markers and `--durations=25` live in
`engine/pyproject.toml` (`[tool.pytest.ini_options]`), so a bare `pytest` from
`engine/` collects both roots. `engine/tests/` is a package tree mirroring the
engine: `service` (dispatcher, stdio, protocol), `jobs`, `persistence`,
`semantic` (Stages 3–8), `review` (9A), `correction` (9B), `alignment`, `ai`,
`project_io`, `connectors`, `resources`, `versification`; shared helpers in
`tests/support/` (`paths.py` for repo paths — never `Path(__file__).parents[N]`;
`projects.py` for fixture projects and the protocol `call`/`wait_for_job`;
`semantic.py` for a passage-semantic runtime).
Markers are registered with `--strict-markers` (`slow`, `subprocess`, `desktop`,
`resources`, `stage3db`, `external`); directory- and file-level ones are applied
automatically in `tests/conftest.py`. `scripts/affected_tests.py` runs the tests
your uncommitted changes could affect — useful for frontend, docs and test-only
edits, but it degrades to the full suite for any engine module, for the reason in
the next paragraph. The full suite on every push to `main` is the gate; there is
no nightly or weekly run.

**Two rules when adding an engine test.** Both exist because
`bridge_service.py` is 7,100 lines and 59 test files import it (2026-10-08), so "which tests
could this change affect?" has no useful answer (#74 phase 4, stopped
deliberately — see `docs/BUILD_LOG.md` 2026-09-30 for why finishing it does not
pay off):

1. **A test that drives an RPC belongs in `tests/service/`**, not appended to the
   test file for the module behind it. One protocol test at the bottom of a stage
   file makes that entire file import the dispatcher; that is how six stage files
   ended up coupled to it. `tests/service/test_semantic_protocol_apis.py` is
   where the Stage 6B/7/8 ones live.
2. **Never import from another test module.** `from tests.service.test_bridge_service
   import fixture_project` was in seven files and is now gone: a borrowed helper
   drags the whole importing module's dependencies with it. Shared builders go in
   `tests/support/`. `tests/support/test_no_cross_test_imports.py` enforces this
   (both `from tests.x.test_y` and `from .test_y`); 25 had crept back by
   2026-10-07 before it existed.

**If you extract a helper**, take its decorators and its imports with it.
`ast.get_source_segment()` starts at the `def`, so a copy loses `@pytest.fixture`
and a removal leaves it orphaned on whatever follows; and a helper that calls
something imported at the top of its old file breaks silently in its new one.
Both happened during #74 phase 4 and both were caught only by running the tests.

Single test file or test: `pytest tests/service/test_bridge_service.py -v` or
`pytest tests/service/test_bridge_service.py::test_open_real_fixture_project -v`.
Set `PYTHONDONTWRITEBYTECODE=1` first if re-running after editing vendored
files (stale `.pyc` in `vendor/*/__pycache__` can otherwise mask an edit).

Sanity-check the raw protocol without any UI: `echo '{"id":"1","method":"ping","params":{}}' | python main.py`.
`python demo.py` runs a live walkthrough against a throwaway fixture project.

Real Wildebeest (`wildebeest-nlp`, not the PyPI package literally named
`wildebeest` — that's an unrelated project) requires **Python 3.12, not
3.13** (a 3.13 compile-time change rejects a lone-surrogate escape in one of
its docstrings). Without it, `WildebeestAdapter` degrades to a mock
automatically — `pip install -e ".[dev]"` alone always works; add the
`wildebeest` extra only on a 3.12 interpreter.

### Frontend (`/`, repo root)

```bash
npm install
npm run check    # svelte-check, should be 0 errors/warnings
npm run test     # Vitest component/store tests (jsdom) — added Stage 9A.2
npm run build    # production Vite build
npm run dev      # browser-only dev server at localhost:1420 — no sidecar, bridge.ping() etc. will fail
```

`npm run check` + `npm run test` + `npm run build` are the frontend
verification gate. Vitest uses jsdom, which does not lay out or paint — it
catches logic/structure regressions, not real 1366x768 rendering; a visual
check still needs the actual desktop app.

### Full desktop app (Windows, MSVC toolchain + Rust required)

```powershell
npm install
.\scripts\build-sidecars.ps1
npm run tauri dev
```

`build-sidecars.ps1` builds **three** PyInstaller executables from
`engine/bridge-engine.spec`, `engine/bridge-usfm-checker.spec` and
`engine/bridge-print-preview.spec` and copies the target-triple-suffixed
binaries into `src-tauri/binaries/` — all three are named in
`tauri.conf.json`'s `externalBin`, so a Rust build fails until all three are
there. `bridge-engine.exe` deliberately never re-invokes itself to run
the USFM checker script (a per-check hot path, and the frozen exe is not an
interpreter you can hand a script). The third, `bridge-print-preview` (#532,
DECISIONS 2026-12-03), is the Typst compiler behind Print preview: the pinned
`typst` Python package and `print_preview_main.py`, the only module that
imports it. It is **not** a mode of `bridge-engine`, for a measured reason: a
onefile executable unpacks all of itself at each launch and the compiler is
62 MB, which built into the engine added about one second to every engine
start and 0.6 to 0.8 s to every `--proofread-tool` call. `bridge-engine.spec`
excludes `typst`; do not undo that. The helper starts in about 1.6 s, once per
preview. The engine does re-invoke itself once with
`--serve` for Settings > Team > Start a hub (DECISIONS 2026-10-23): an argv
mode `main.py` already dispatches, started once per session, its stdout
sent to `hub.log`, never to the protocol pipe. It also re-invokes itself with
`--proofread-tool <tool> [args]` (#505, DECISIONS 2026-11-25): one tool of the
bundled proofreading toolkit per process, only during a proofreading run a
reviewer started, handled at the top of `main.py` before the engine is imported
so the tool's stdout is the tool's alone (`proofread_tool_main.py`). About 1.2 s
of start-up per call from the frozen exe on an idle machine, up to 3 s on a busy
one. Verify the frozen pair directly (not just source)
with `python scripts/smoke_sidecars.py engine/dist/bridge-engine.exe`.

`src-tauri/` has both: `cargo check`/`cargo build` for compile success, and a
handful of real `#[test]` unit tests (`sidecar::tests` — 11 as of 2026-10-08;
`passage_semantic_wire.rs` and its tests were removed in #103) run with
`cargo test`. Run both, not just the compile check.

## Architecture

### Process boundary

```
Bridge.exe (Tauri/Rust shell + Svelte frontend)
   │  spawns once at startup, JSON-lines over stdin/stdout
   ▼
bridge-engine (PyInstaller-bundled Python sidecar, stays alive all session)
   │
   ▼
tc_ai_bridge business logic  +  GreekRoomEngine QA adapters
```

`engine/bridge_service.py` (`BridgeEngine`) is the single dispatcher — read
it first. It composes `greek_room_engine/engine.py`'s `GreekRoomEngine`
(offline QA adapters) with the 30 `tc_ai_bridge/*.py` modules, and exposes
one flat JSON-RPC-style method namespace (`Methods` class + `if m ==
Methods.X:` chain in `handle_request`). Every result — whether from
Wildebeest, the USFM checker, or a `tc_ai_bridge` QAIssue — gets normalized
into one `QaFinding` shape (`greek_room_engine/models/finding.py`) so the
UI never special-cases which engine produced it.

Three-way division of responsibility that the whole design hinges on:
Greek Room says "this is objectively suspicious," AI (when wired up) says
"here's what it may mean," the human decides. Nothing auto-applies to
project files — every finding carries an explicit review `status`.

The one thing that now applies without a per-item click is a **cross-verse
link** (#146), and the boundary is worth stating precisely because it is the
boundary: a cross-verse link is a Bridge-private workbench row, not a project
file — `alignmentData/` is untouched, unlink is ordinary, and the write is
journalled to the append-only `change_log` with `origin: "ai-auto"`. It happens
only where an LLM proposal and the offline corpus scorer independently choose the
same uncontested pair, and only on an explicit "Suggest with AI" click. Two
methods agreeing is the gate; a confidence threshold on one number is still not,
anywhere. Nothing about Scripture, tC alignment data or findings changed.

The second (#219, maintainer sign-off 2026-10-08, DECISIONS.md) is the
**automatic window alignment**: on an explicit "Align automatically" click, the
same verse window is asked twice (source-first and target-first), and what both
passes agree on is written. That covers tC same-verse groups, cross-verse link
groups and reasoned null decisions, each with `origin: "ai-auto"`. A
single-pass claim is a suggestion. A word neither pass placed is a *possible*
omission or addition and is never forced. A reviewer's existing alignment is
never written over. Since 2026-11-24 (Joel, for the team, DECISIONS.md) one
Start of the editor's "Align with AI" may cover several chapters or the whole
book, chosen in a dialog that shows the cost first; the gate and everything
else in this paragraph are unchanged.

The third (#423, Benz's decision 2026-11-02, DECISIONS.md) is **closure on a
Paratext resolve**: when the notes index shows a linked Paratext thread resolved,
the linked Bridge record -- an issue resolution, a finding or a correction
proposal -- is closed as it is read, with no click (`_reconcile_paratext_closures`
in `bridge_service.py`). What it writes is a `closure` on the `paratext_links`
row ("resolved in Paratext", the external actor, the resolve comment's date) and,
for an issue resolution, the existing `resolved` status with its
`resolved_from_paratext` event. It invents no Apply/Reject decision, never sets
`CORRECTED`, and closes each link once. The same decision admits **one Scripture
write into Paratext** (`put_verse_text`, connector 0.9.0, #429): a reviewer's
"Apply and next" in the Paratext review queue, with "Also write to Paratext"
ticked, applies the exact replacement on Bridge's copy through the one writer
first, verifies it by read-back, and only then queues the same replacement for
the linked Paratext project, where the plugin places the original once in the
verse under the chapter write lock, writes, reads back, or refuses. That is still
not an automatic path: it is the reviewer's click, on text the reviewer saw.
Since 2026-11-03 (connector 0.10.0, #429/#430) the same click can target a
footnote, a cross-reference or a heading (each located in its own region, never
mapped into the body), a book introduction (Paratext only: Bridge keeps no copy)
and an allowlisted heading-marker rename (Paratext only; Bridge's heading tag
follows). A heading on Bridge's copy is written by
`TranslationCoreProject.apply_heading_edit` -- a journalled writer of
`<chapter>.headings.json`, not of Scripture (#180's definition), raised for the
maintainer in DECISIONS 2026-11-03. The checked revert reverses the Paratext
write too, with the exact reverse replacement, or says it cannot.
Findings are untouched by any automatic path.

### Two different vendoring shapes for the same upstream repo

Both the USFM structural checker (`engine/vendor/greekroom-usfm/`) and
versification support (`engine/vendor/greekroom-versification/`) are
unpublished code pulled from `BibleNLP/greek-room` at a pinned commit — not
real dependencies, not on PyPI. **They're integrated differently, and that
difference is deliberate, not inconsistent:**

- The USFM checker is a 4,000-line CLI script with no reusable functions,
  so it runs as an isolated subprocess/helper executable
  (`bridge-usfm-checker[.exe]`), invoked via `UsfmAdapter`.
- `versification.py` is a genuine library (real classes/methods on
  in-memory dicts), so `tc_ai_bridge/versification.py` imports it directly
  into the long-lived `bridge-engine` process — no subprocess.

Each vendor directory's `NOTICE.md` records provenance, license, and the
concrete bugs found while integrating it (Windows encoding crashes, an
upstream PyPI/GitHub version-skew bug, a class-level-state crash on a
second call in the same process, catastrophic GIL contention under thread
concurrency). Read the relevant `NOTICE.md` before touching either vendor
tree or adding a third — don't edit vendored files in place; adaptations
belong in Bridge's own adapter/wrapper code.

A second upstream repo is vendored the in-process way: **indic-qa's checker
core** (`engine/vendor/indic-qa/`, from `selvabenz/indic-qa`, maintainer's
decision 2026-10-07). It runs Language QA for Punjabi, Malayalam, Hindi and
Odia. Tamil stays on Bridge's own `ta-irv` pack, which also runs indic-qa's
Tamil profile as a second, book-stage layer (`pack.json` `indicQa`,
`indic_qa_tamil.py`; DECISIONS, the later 2026-10-07 entry). That layer drops
any finding the pack already raised, and offers no fix inside a heading. Its
dictionaries are pack data in `engine/language_packs/<code>-irv/dictionary/`,
outside the onefile exe.
Rules for this tree:

- Files enter only through `scripts/sync_indic_qa.py`, which reads committed
  blobs and records sha256 in `VENDORED.json`. `.gitattributes` keeps both
  trees byte-exact.
- `qa_app.usfm_doc` imports `scripts/build_dictionary.py` from the vendor
  tree through `sys.path`. Bridge's own `scripts/` is on the pytest path, so
  never add a Bridge `scripts/build_dictionary.py`.
- Bridge builds the checker's `Line`/`Book` objects from chapter JSON. It never
  calls indic-qa's USFM parser (gotcha 14).
- The dictionaries are never written.

### On-disk project shape

A raw Scripture import becomes a translationCore-compatible book project:

```
<project>/manifest.json                         `language_qa.pack` ("auto" | "off" | a pack name) is
                                                Bridge's only settings key here: Settings > Language QA,
                                                written through the journal (languageQa.setPack, 2026-10-07).
                                                `bridge_versification` (#352, 2026-10-27) records the
                                                versification detected at import from the book's
                                                chapter/verse shape (`schema`, `detected`, `reason`,
                                                `costBySchema`; `org` when every schema fits equally or
                                                the library is unavailable). The source verse map is
                                                derived from it (`source_verse_map.py`); a source verse no
                                                target verse receives is never merged by guess -- it is
                                                listed in `.bridge/import.json` `unplacedSourceVerses` and
                                                raised as a finding on the nearest target verse
                                                (`alignment.source_verse_unplaced`, severity medium).
<project>/<book>.usfm                          original source, preserved verbatim
<project>/<book>/<chapter>.json                 verse-keyed target Scripture
<project>/<book>/<chapter>.headings.json        section headings (\s, \ms, \r ...), keyed by the
                                                verse each INTRODUCES, not the one it trailed (#180).
                                                Written only when a chapter has any. Kept out of the
                                                verse map because every reader of that file treats
                                                each key as a verse number, and out of the verse TEXT
                                                because a heading is not a translation of any source
                                                word — its words must never become alignable targets.
                                                A heading after a chapter's last verse introduces the
                                                NEXT chapter's first verse, and one before the first \c
                                                introduces chapter 1's (#507; it used to be filed a
                                                verse early, or kept as a header line). \d after a \v
                                                is deliberately NOT split out: a Psalm superscription
                                                is translated content and stays in that verse's text.
                                                A \d between \c and the chapter's first \v is in no
                                                verse, so since #507 it is kept here under tag "d",
                                                with the first verse's headings. Readers tell it from
                                                an editorial heading by the tag. One writer after
                                                import: `apply_heading_edit` (the Paratext review
                                                queue, and since 2026-11-23 `heading.edit` from the
                                                editor: text only, never the marker).
<project>/<book>/headers.json                   the book's header and introduction lines before the
                                                first \c, `[{tag, content}]` in source order: \h,
                                                \toc1, \mt, then \is, \ip, \iot, \io1 ... Written at
                                                import. Read by `book.introduction` (the introduction
                                                markers only, `usfm_parser.INTRODUCTION_MARKERS`),
                                                shown above chapter 1. One writer after import:
                                                `apply_header_edit` (`book.introduction.edit`, #507,
                                                2026-11-23): the text of one introduction line,
                                                journalled like a heading edit; no marker change, no
                                                line added or removed. Not Scripture.
<project>/.apps/translationCore/alignmentData/<book>/<chapter>.json
<project>/.apps/translationCore/index/{translationNotes,translationWords}/<book>/
<project>/.bridge/import.json                   SHA-256 provenance + per-tool capability status
<project>/.apps/translationCoreAI/language-packs/<pack>/overrides.json
                                                a project's narrowing of one Language QA pack (`rules`:
                                                enabled=false, inline=false, abstains) and its indic-qa
                                                checker settings (`checker`, sparse), written to every
                                                materialized book of a collection by the Checker settings
                                                dialog (2026-10-08). An indic-qa rule may be switched back
                                                on there; inline never.
<project>/.apps/translationCoreAI/bridge-workbench.sqlite3
                                                schema v14. Every Bridge-private store lives here:
                                                the human-owned ones (#76), the derived ones
                                                (#77) -- progress rollup, check-finding snapshots,
                                                check cache, triage verdicts, metrics, backups index --
                                                the cross-verse alignment links (#117), which
                                                tC alignmentData cannot hold because its groups are
                                                verse-local, the persisted Language QA scan
                                                (`language_qa_cache`, #169), the reviewer's
                                                Language QA correction batches, learned fixes
                                                and flags (v6; a batch only groups ordinary
                                                journalled verse edits, it never writes Scripture),
                                                null alignment decisions (`alignment_null_decisions`: a word with
                                                no counterpart for a named reason, #216 -- no row
                                                means unaligned), the per-verse automatic
                                                alignment verdicts (`alignment_verdicts`, #216),
                                                each user's role on this project
                                                (`team_members`, #279; no row means the
                                                installation or hub-token role applies),
                                                and Paratext write-back's two tables (v11, #358):
                                                `paratext_links`, the team's record that a Bridge
                                                issue resolution / finding / correction proposal
                                                and a Paratext note thread point at each other
                                                (synced), and `paratext_outbox`, this device's
                                                queue of plugin calls keyed by the message id in
                                                the note's "[Bridge ref ...]" footer (never synced:
                                                another device must not send the note again), and
                                                the Paratext QA review queue's two (v12, #432/#433,
                                                2026-11-02): `paratext_review_decisions` (synced; one
                                                row per QA-proposal decision -- applied / rejected /
                                                manual / deferred / reverted -- with before/after
                                                snapshots and whether the saved verse was read back;
                                                every revision is a change_log row) and
                                                `paratext_review_state` (device-local; unused since
                                                2026-11-03: the queue's state lives in the app
                                                settings per linked Paratext project, #432, so it
                                                survives a book switch; the table was to go at the
                                                next bump and v13 left it, so it is still there),
                                                and the proofreading run's findings (v13, #505,
                                                2026-11-25): `proofreading_results`, one row per
                                                chapter and `basis` ("ai": the toolkit run with
                                                Bridge's AI as reader), the introduction's rows
                                                under chapter "intro". A run rewrites every chapter
                                                of the book. Device-local and derived: rows in a
                                                report, never a `QaFinding`, never a decision,
                                                and a reviewer's Reject on one of them (v14, #528,
                                                2026-11-30): `proofreading_decisions`, one row per
                                                finding id, "rejected" or "restored". Human-owned
                                                (a run never touches it) and device-local for now.
<project>/.apps/translationCoreAI/backups/      the backup files themselves, indexed by the DB
%LOCALAPPDATA%\Bridge\data\workspace.sqlite3    app-level, schema v5 (#77, #236, #238, #240): users
                                                with their role and the chosen one, devices, the
                                                project registry, non-secret settings (bookmarks and
                                                recent chapters among them), and one cached
                                                progress rollup per project for the dashboard
%LOCALAPPDATA%\Bridge\data\workspace.last-good.sqlite3
                                                #338: a VACUUM INTO copy of workspace.sqlite3 written on
                                                every healthy engine start (not shutdown). If the
                                                database fails to open as a database, it and its
                                                -wal/-shm are renamed workspace.quarantined-<stamp>.sqlite3
                                                beside it (nothing deleted), this copy is restored, else
                                                a fresh database is built; data\projects is rediscovered
                                                either way and the outcome is reported on engine.info /
                                                project.open as `workspaceRecovery`, never as an error
%LOCALAPPDATA%\Bridge\data\settings.json       DPAPI-wrapped secrets only: the API key, the hub token
                                                and (#506) the ChatGPT sign-in's tokens. Who is signed
                                                in and the client id OpenAI issued for this computer are
                                                ordinary settings in workspace.sqlite3, not secrets
%LOCALAPPDATA%\Bridge\data\reference-cache\    plain text of each reference Bible folder chosen in
                                                Settings > Language QA, and of each folder opened in an
                                                added reference tab (#519), `<fingerprint>.json.gz`;
                                                derived, rebuilt when the folder changes, never shipped.
                                                Which folders the added tabs show is not here or in any
                                                database: it is the editor's saved layout (`localStorage`,
                                                per user and project). Language QA uses only the
                                                project's one reference Bible (#289, DECISIONS 2026-11-24)
%LOCALAPPDATA%\Bridge\data\proofreading\<project>\
                                                only once a proofreading run was started (#505): one
                                                folder per collection (or single book). `stage/` holds
                                                the copies the toolkit's tools read (every book as USFM,
                                                the reference Bible, the linked Paratext project's team
                                                data), rewritten at each run; `work/` the toolkit's
                                                findings files, its corpus cache and one checkpoint per
                                                book (the chapters already read, so a stopped run does
                                                not pay for them twice); `output/` what the toolkit
                                                delivers (per-book CSV, Excel workbook and Paratext
                                                notes file, the cumulative notes file, the run report).
                                                Derived; nothing here is read back as Scripture, and
                                                nothing is sent to Paratext. Which folder a run compares
                                                against is the `proofreading_references` setting, apart
                                                from the project's Language QA reference Bible
%LOCALAPPDATA%\Bridge\data\print-preview\<project>\<BOOK>\
                                                only once a print preview was asked for (#532): one
                                                folder per book of a collection (or single book).
                                                `main.typ` (the Typst document Bridge wrote from the
                                                book's stored text), `templates/` (a copy of the page
                                                styles), `pages/page-NNNN.svg`, `preview.pdf`, and the
                                                helper's job and result files. Emptied and rewritten
                                                at each preview; only the newest preview is kept.
                                                Derived: nothing here is read back as Scripture, and
                                                nothing is sent anywhere
%LOCALAPPDATA%\Bridge\data\fonts\               font files a reviewer added from the Print preview
                                                dialog (#532): `.ttf`, `.otf`, `.ttc`, copied in and
                                                kept only if Typst can read them. For every project on
                                                this computer; not synced, in no database. The fonts
                                                Bridge ships for print are not here: they are
                                                `resources/fonts/print/`, the screen's faces unpacked
                                                from WOFF2 to TrueType by `scripts/vendor-fonts.py`
%LOCALAPPDATA%\Bridge\hub\                      only when Settings > Team > Start a hub was used: the
                                                hub's hub.sqlite3, its own engine's settings.json and
                                                workspace, admin-join-code.txt and hub.log
```

**The file stores have moved (#76 and #77, 2026-09-15).** `decisions/`,
`qaDecisions/`, `review/`, `terminology/`, `aiReview/`, `issueResolutions/`,
`alignmentHistory/`, `alignmentDiagnostics/`, `semanticMappings/`,
`semanticValidation/` (#76) and `checkFindings/`, `triage/`, `metrics/`,
`checkCache.json`, `.bridge/progress.json` (#77) are rows in
`bridge-workbench.sqlite3`, not JSON files. There is **no migration**: the
maintainer confirmed there is no user data to preserve while Bridge is
pre-release, so a project holding any of them refuses to open and is
re-imported. Nothing is deleted from anyone's disk. The names are
`_PRE_CUTOVER_STORE_DIRS` and `_PRE_CUTOVER_STORE_FILES` in `tc_project.py` — a
store that moves must be added there in the same commit, or an old project opens
and silently ignores its own records. See `docs/TEAM_ARCHITECTURE.md` §3.5 for
why the lazy-migration machinery was built and then removed.

**The dashboard reads a cache, not the siblings.** `project.listBookProgress`
walks every book in a collection, most of them lazy stubs that have never been
opened, and the rollup is per project. So it reads `project_progress_cache` in
`workspace.sqlite3` in one query; a materialized sibling with no entry is peeked
read-only (`peek_progress_totals`, a `mode=ro` connection that never creates or
migrates) and its entry written back. Every totals write refreshes the entry
with the `change_log.seq` it came from, and `project.open` compares that seq,
the project id and the book (`sync_progress_cache`) and repairs, clears or
keeps the entry — reported on the open result as `progressCache`, never fatal.
The correctness question for that cache is invalidation, not placement.

`audit/` is the exception and is **not** in that list. It was a write-only shadow
of records already held natively under `.apps/translationCore/checkData/`, and
Bridge no longer writes it; the one field that existed nowhere else — a check
selection's `provenance`/`metadata` — is now a `change_log` event. Projects on
disk still carry the old tails, and their presence says nothing about which build
made the project, so they must not be treated as pre-cutover.

`TranslationCoreProject` (`tc_ai_bridge/tc_project.py`) is the reader/writer
for this; `project_import.py` is the normalizer. translationNotes/Words are
never fabricated for a raw import — they're `requires-resource-index` until
a real background materialization pass runs (`resource_materializer.py`),
matching real translationCore's own boundary between "imported Scripture"
and "materialized checking tool indexes."

### Multi-book collections

Upstream translationCore rejects multi-book projects; Bridge imports a
folder/Paratext project with several books as one project **per book**,
linked via `.bridge/collection.json` on every sibling. Only the first book
is normalized eagerly; the rest carry `.bridge/lazy-import.json` and
normalize on first open (this is why a 66-book import is ~5s, not minutes).

Books can be added to an existing project from Project Home (the "Add books" row action,
2026-10-27): `project.inspectAddBooks` / `project.addBooks.start` in `project_import.py`'s
`inspect_add_books` / `add_books`. New books land as lazy siblings beside the project, a single
book becomes a collection, every sibling's `collection.json` is rewritten in canonical order, and
a book the project already has is skipped unless the reviewer chose Replace -- which swaps the
whole folder, workbench database included.

The dashboard's **Collection QA** panel (`collection.runChecks`, Benz, 2026-09-24,
documented in #215) checks every book of a collection in turn, unattended, with the
ordinary check job: local tN/tW/alignment, Greek Room and Language QA. It is never
started automatically, and the app is read-only while it runs. Each finished book is
upserted into `.bridge/collection.json` `qaRuns[]` with a sha256 of its chapter files,
so an unchanged book is skipped on the next run and a cancelled or crashed run resumes;
the whole-collection stage's summary lands in `qaFinalStage`. Engine:
`engine/collection_jobs.py`; UI: `CollectionQaPanel.svelte`. Since 2026-11-26
(Joel) the bar, and the Proofreading bar under it, are shown for a project of one
book too: the engine runs the open book alone, and records the run in that book's
`.bridge/collection.json` (`qaRuns[]` / `proofreadRuns[]`, no `projects`), which
does not make the book a collection.

Directly under it is the **Proofreading** bar (`proofreading.*`, #505, DECISIONS
2026-11-25, Joel for the team): a publishing-level read of chosen books against a
reference Bible. It runs Benz's toolkit (`engine/proofreading_toolkit/`,
Bridge-owned code, not a vendor tree; read its `NOTICE.md` before touching it) with
Bridge's own AI client as the reader the toolkit's skill describes, so it needs an
AI provider and is never started automatically. The engine does the skill's steps
itself: it stages copies of the text, runs the toolkit's tools one process each
(`proofread_tool_main.py`), sends the AI a few chapters at a time, and keeps a
finding only if the toolkit's `build.py` can place its quoted words in the text.
The AI returns findings as data; Bridge writes the toolkit's findings file itself,
every value through `repr()`, so nothing a model wrote is executed. Findings go to
each book's workbench (`proofreading_results`), each book's run to
`.bridge/collection.json` `proofreadRuns[]` (an unchanged book is skipped), and the
toolkit's own files to the run folder. A proofreading finding is a row in a report:
it is not a `QaFinding`, nothing applies it, and nothing is sent to Paratext. A
run never goes beside Collection QA, a check job or an AI review. Until 2026-12-01
the whole app was read-only while a run was active; since then (#528, Joel for the
team, DECISIONS.md) **a run holds only the books it has still to read**, the ones
waiting or being read. A book it has finished, and a book that was never in it,
can be opened, edited and aligned while it goes on with the others. The hold is
the frontend's (`proofreadingLockedBooks`, `collectionStrip`, `switchBook`), as it
always was; the engine refuses the three kinds of job above and a decision on a
finding of a book still to be read. Engine: `proofreading_service.py` (what the engine offers),
`proofreading_jobs.py` (the run), `tc_ai_bridge/proofreading.py` (one book); UI:
`ProofreadingPanel.svelte`, `ProofreadingStartDialog.svelte`,
`ProofreadingReportDialog.svelte`. Since #528 (2026-11-30) each book's row on the
dashboard carries its proofreading state too: Proofread opens the same start
dialog for that one book, and View proofreading report shows that book's findings
in the report card (`BookProofreadingReport.svelte`; the table is
`ProofreadingBookFindings.svelte`, shared with the report dialog). Frontend only:
the same `proofreading.*` calls, and a book that has a report is read again only
after a confirmation that names the cost. A row of either report opens its verse
in the editor, where the Review panel has a fifth tab, Proofreading
(`ProofreadingReviewTab.svelte`): the open book's report beside the text, on the
editor's chapter, the whole book on Show all. A finding's reference lights the
words it quotes in the reader (`proofreadingReveal.ts`): from outside, with the
CSS Custom Highlight API, because a proofreading finding is not a mark in the
verse text and must not become one. A finding is still not a `QaFinding` and
has no stored status; the one thing kept about it is a reviewer's Reject
(below). **Accept** on a card (Joel for the team,
2026-11-30, widened 2026-12-01, DECISIONS.md) opens the finding's text in the
editor that text already has, with the proposal in place of the quoted words,
selected (`proofreadingAccept.ts`): the verse editor for a verse's words and for
a footnote or cross-reference in it, a heading's own editor, an introduction
line's own editor. The reviewer changes it if they wish and saves there, through
that editor's own writer (`verse.edit`, `heading.edit`, `book.introduction.edit`),
or cancels. Nothing is written by the tab, and whether a proposal was taken is
read off the text, never stored. **Reject** (same decision, same day) sets a
finding aside: `proofreading.decide` keeps "rejected" or "restored" for the open
book's finding in `proofreading_decisions` (workbench v14, this computer only).
A rejected finding leaves the tab's lists and counts for a Rejected list at
their foot, from which Restore brings it back; in the report table and the
export it stays a row, marked. Its id is the same in every run, so the next
reading does not undo it. Reject writes no Scripture.
Merged 2026-11-25 (PR #523). **Its findings are
not validated:** every test uses a scripted reader, the toolkit was calibrated on a
different model, and the one real reading so far is a single short book that Joel
judged by eye on 2026-11-25. Nobody has compared a run with the toolkit's own
results. On macOS and Linux only its bundled tools have run, in the release
workflow's frozen smoke test (first passed 2026-11-26); a whole run never has.

### Print preview

The editor's top bar has a **Print preview** button between Export project and
Settings (`printPreview.*`, #532 and #533, DECISIONS 2026-12-03, Joel for the
team, for the maintainer to look at): the open book as printed pages, with a
choice of columns, page size, font, text size, hyphenation (with what is drawn
at a break), letter spacing, footnotes, cross-references, page numbers, verse
numbers and drop-cap chapters, and a PDF to save. The pages
are set by Typst with Bible Glyph's marker styles (`engine/print_templates/`,
Bridge-owned code like the proofreading toolkit; read its `NOTICE.md` before
touching it). What makes it safe is what it does not do:

- **It writes nothing to the project.** `printPreview.start` reads the open
  book once, on the dispatcher's thread, the way the reader does (stored verse
  text, headings, header lines, the paragraph openers), and everything after
  that happens in the run folder above. A test hashes the project before and
  after. It holds no book and no other job refuses it.
- **It parses no USFM** (gotcha 14 is unchanged). `tc_ai_bridge/print_typst.py`
  works only on what `usfm_verse.lift_verse` returns. Glyph's own converter and
  its parser (`usfm-grammar`) were not taken. What the reader does not expose
  is not drawn: table rows come out as plain lines, pictures and alternate
  numbers are left out and counted in the preview's notices; sidebars and
  chapter labels (`\cl`, `\cd`, `\cp`) are lost before the reader and the
  dialog says so once. Drawing any of them means extending the two reader
  modules, with tests, not a regex in the emitter.
- **No text enters Typst markup.** Every run of text is written as a Typst
  string literal (`#"...";`), so `$ # * @ ]` in a verse print as themselves and
  cannot break the compile or run anything. Do not "simplify" that into markup.
- **No network.** The document imports only the bundled style files, and the
  helper's package cache is inside the run folder. Hyphenation is Typst's own
  for the languages its compiler carries patterns for. For thirteen languages
  in Indic scripts (DECISIONS 2026-12-04) Bridge marks where a long word may
  break itself, between two syllables (`tc_ai_bridge/indic_syllables.py`: a
  rule on `unicodedata`, no word list, nothing downloaded), and Typst's own
  hyphenation is off for them. The mark is a soft hyphen or a zero-width space
  written into the Typst string literals only: no stored verse and no project
  file ever holds one. For any other language the switch is refused with the
  reason. Glyph's way was not taken: it needs a Typst package that is
  downloaded.

Engine: `print_preview_service.py` (what the engine offers, and the fonts),
`print_preview_jobs.py` (one preview at a time; a new one replaces the one in
hand and ends its process), `print_preview_main.py` (the helper's program);
UI: `PrintPreviewDialog.svelte`, `src/lib/printPreview.ts`. Since 2026-12-04
(Joel) the dialog has a "Move to separate window" button: the same preview in a
Tauri window of its own (`print-preview`, `PrintPreviewWindow.svelte`,
`src/lib/printPreviewWindow.ts`, `src-tauri/src/print_preview_window.rs`), to
make it large or put it on a second monitor. It is the dialog's component with
`windowed`, over the same engine and the same `printPreview.*` calls: no new
RPC, no second session. The engine keeps one preview in hand, so the preview is
in the dialog or in the window, never both (`printPreviewDetached`); while it is
in the window the top bar's button brings the window forward, and the window
follows the main window to another book and closes when none is open. Pages reach the
dialog as SVG through `printPreview.page`, a page at a time, so the shell needs
no file permission; the SVG is glyph outlines, so the app needs no font to show
it. The PDF is made in the same layout run as the pages and `savePdf` only
copies it. **Not validated:** nobody has compared a preview with a page Glyph or
a press produced; the syllable rule is by rule and no reader of any of the
thirteen languages has checked where it breaks words (Joel and the team looked
at Malayalam and English pages on 2026-12-03 and 04); Glyph's cross-reference gathering does not always settle
(Typst says "did not converge" on Luke, and the preview says a note may sit on a
neighbouring page); a drop-cap chapter is a large first-line number, not a
two-line drop cap. On macOS and Linux only the helper's frozen smoke test has
run (first passed 2026-12-04, in the 0.29.0 release build: one page set and
saved on each); a preview has never been opened on a desktop there.

## Hard invariants

These are the things that cost real people real work if they break. Every one of
them is enforced somewhere in the code or the tests; none of them is aspirational.

**The correction ledger is append-only.** Proposals are never updated in place and
never deleted. An edit, a rejection or a supersession writes a new row and the
previous wording survives as a snapshot
(`passage_semantic_repository.py`'s proposal history, added in Stage 9B.1).
Crash recovery, the audit trail, and the ability to explain to a translation team
why a verse changed all depend on this. The same rule holds for the tN/tW
disposition history in `tc_project.py` — compacting a record must not compact its
lifecycle events.

**Token lineage is identity.** Tokens carry a `lineage_id` and an
`instance_fingerprint` (`token_lineages` / `token_instances`, unique on the pair).
Code that re-tokenises, re-imports, or rebuilds an inventory must resolve lineage
through `token_lineage_candidates` — `SAME_LINEAGE` / `POSSIBLE_SUCCESSOR` /
`SPLIT_FROM` / `MERGED_FROM` / `NO_CORRESPONDENCE` — not mint fresh ids. A broken
lineage silently detaches a team's review history from the text it was about.
This is the same class of rule as gotcha 3 below: identity has to survive a
re-run, or decisions keyed to it are lost.

**Staleness propagates through the dependency graph.** `record_dependencies`
plus `pending_invalidations` are what mark downstream analysis `STALE` rather
than silently keeping it. If you add a derived record type, register it — there
are two real tests asserting it, both in `engine/tests/correction/test_correction_stage9b0.py`:
`test_every_writable_dependency_type_is_registered` checks that every writable
record type appears in the authoritative `RECORD_DEPENDENCY_TABLES` map at the top
of `passage_semantic_repository.py`, and
`test_dependency_tables_all_exist_and_are_stale_propagatable` checks each mapped
table can actually carry a `STALE` lifecycle. (The comment at
`passage_semantic_repository.py:63` names a `test_dependency_graph_invariants` that
does not exist under that name — trust the test files, not the comment.) A derived value that never goes stale is worse
than no derived value.

**Latest job authoritative, history retained.** `lifecycle_status` carries
`SUPERSEDED` precisely so a superseded analysis attempt can stay on disk. Do not
prune superseded rows to save space.

**Schema changes are migrations.** The companion SQLite database is at
**schema v16** (`DATABASE_SCHEMA_VERSION` in
`engine/tc_ai_bridge/passage_semantic_repository.py`). There is no `migrations/`
directory and no `.sql` files — the schema and every `_MIGRATION_V1` … `_V16`
block live in that one module, applied in order. Any change needs: a version
bump, a new forward migration block, and a note in `docs/BUILD_LOG.md`. The
repository refuses to open a database newer than it understands, and never
downgrades. Never edit the schema in place.

**Pre-release amendment (2026-09-14, while Bridge has no users).** The
maintainer confirmed there is no user data to preserve on any machine: every
project on disk is a development import and fresh imports are cheap. Until first
release, two parts of the rule above are relaxed:

- **A data-preservation migration test is no longer required** for every bump —
  the `test_vN_to_vN+1_…_keeps_vN_data_readable` style. Write one when the
  migration does something a reader should not have to take on trust (v16 has
  one because it backfills an ordering column); skip it for a plain additive
  change.
- **A schema bump is no longer a "stop and ask"** and has been removed from that
  list below.

What does *not* relax: the version bump and forward migration block still happen
(a fresh database is built by running the ladder, so editing an earlier block is
still wrong — v13 and v15 rebuild tables and would silently drop a column added
above them), and the append-only invariants are unchanged. **When Bridge has its
first real user, restore both requirements and delete this amendment** — for a
translation team that database *is* months of work, and no reset is available.

This same discipline now has two more, independent ladders. `bridge-workbench.sqlite3`
(`WorkbenchRepository`, `engine/tc_ai_bridge/workbench_repository.py`,
`WORKBENCH_SCHEMA_VERSION`, currently v14 — v2 added `change_log.columns_json` for
sync and rebuilt the immutability trigger; v3 added `alignment_cross_verse_links`,
#117; v4 added `language_qa_cache`, #169; v5 rebuilt `human_decisions` to admit the `housestyle` kind, #169;
v6 added `language_qa_batches`, `language_qa_learned_fixes` and `language_qa_flags`, indic-qa editor
features;
v7 added `alignment_null_decisions` and `alignment_verdicts`, #216; v8 lifted
`team_assignments` into real columns, #240; v9 added the hub's device-local
`sync_state` and `sync_conflicts`, #80; v10 lifted `team_members.user_id` and `role` for
per-project roles, #279; v11 added `paratext_links` (synced) and `paratext_outbox`
(device-local, never synced) for Paratext write-back, #358; v12 added
`paratext_review_decisions` (synced) and `paratext_review_state` (device-local)
for the Paratext QA review queue, #432/#433, 2026-11-02; v13 added
`proofreading_results` (device-local, derived) for the proofreading run's findings,
#505, 2026-11-25; v14 added `proofreading_decisions` (device-local, human-owned) for a
reviewer's Reject on a proofreading finding, #528, 2026-11-30) and `workspace.sqlite3`
(`WorkspaceRepository`, `engine/tc_ai_bridge/workspace_repository.py`,
`WORKSPACE_SCHEMA_VERSION`, currently v5 — v1 is exactly the unversioned
devices/users the first cut created, kept as `IF NOT EXISTS` so an existing
database is adopted with its ids intact; v2 added `projects`, `settings_kv`,
`project_progress_cache`; v3 added `projects.archived_at` and `last_opened_by`, #238;
v4 added `users.role`, #236; v5 added `project_assignments_cache`, #240). Three
databases, three version numbers; a bump in one
is never a bump in another, and each gets its own forward block. The pre-release
amendment above applies to all three.

**Offline operation is a product invariant, not a preference.** Do not introduce a
runtime dependency on a network service, a hosted API, or a login, in any code path
a translator hits during normal work. The one bundled network-shaped thing —
`ai_client.py` — is explicitly optional, human-invoked, and never on the path that
imports, checks, or opens a project. If a feature seems to need a network call, say
so and stop; that is an architecture decision, not an implementation detail.
The team hub (#46, decided 2026-10-12) is the one agreed exception, and it is a
sync peer the desktop never waits on, not a dependency on any path above.
Since 2026-10-23 the desktop can also *host* one (Settings > Team > Start a
hub, a child of the engine alive only while Bridge is open); that changes
packaging, not this rule.
The optional AI can also authenticate with a **ChatGPT sign-in** instead of an
API key (#506, DECISIONS.md 2026-11-23; merged to `main` 2026-11-24 in PR #508).
It is the same optional, human-invoked `ai_client.py` path
with a different credential: `chatgpt_signin.py` (the protocol),
`chatgpt_session.py` (what is kept, token renewal, the pause after a plan limit)
and `chatgpt_plan_client.py` (the request differences). Nothing on the import,
check or open path touches it. Three things about plan usage that are not in
OpenAI's pages and were found on live runs: a string `input` is refused (it must
be a list of messages), the event stream arrives with no `Content-Type`, and a
Free account passes the whole browser sign-in and is refused only at the code
exchange with a bare `invalid_grant`. OpenAI's reference client is under a
noncommercial licence: read it for the protocol if you must, never copy it in.

## The analysis pipeline, and why stage numbers matter

The passage-aware semantic pipeline runs in numbered stages, followed by human
review and correction. Note the numbering collision flagged in
`DEVELOPER_GUIDE.md`: these semantic **Stages** are a different axis from the
Greek Room **Phases**, and the two are easy to confuse in older notes.

| Stage | Does | Lives in |
|---|---|---|
| 4 | Runtime integration | `passage_semantic_runtime.py` |
| 5 | Source semantic inventory, from UHB/UGNT | `source_semantic_inventory.py` |
| 6A | Target semantic inventory | `target_semantic_inventory.py` |
| 6B | Passage-aware source→target location | `semantic_location.py` |
| 7 | Meaning-preservation analysis | `meaning_analysis.py` |
| 8 | Bidirectional source-coverage / target-support QA | `qa_audit.py` |
| 9A | Human review UI: the QA findings queue | `qa_review` methods + Alignment Review |
| 9B.0–9B.4 | Correction proposal → review → authorized apply → affected re-analysis → positive verification → human `CORRECTED` acknowledgement | `correction_*` services |

Get the numbers right before quoting them: **6B is the location engine and 7 is
meaning preservation**, not 7 and 8. The test files are named for their stage
(`test_semantic_location_stage6b.py`, `test_meaning_analysis_stage7.py`,
`test_qa_audit_stage8.py`) and so are the goldens — use them as the source of
truth over any prose, including this file.

Each stage's module docstring states what it deliberately does *not* do, and those
refusals are load-bearing:

- **Stage 5 is source-only.** It never reads target Scripture.
- **Stage 6A is target-only, and is built independently of Stage 5 on purpose.**
  That independence is what makes the later comparison meaningful. Do not
  "optimise" Stage 6A by seeding it from Stage 5 output.
- **Stage 7 never relocates target expressions** — it analyses frozen Stage 6B
  locations.
- **Stage 8 never re-runs Stage 6B location search and never re-judges Stage 7.**
- **Stage 9B.4 never re-judges Stage 7 meaning.** Verification asks whether the
  original failed obligation is now positively satisfied by current Stage 6B/7/8
  evidence. A correction is never verified merely because a finding disappeared,
  and `PASSED` alone never sets `CORRECTED`.

## Goldens and thresholds

**The goldens are two files**, and they are not in a `goldens/` directory —
they sit beside the tests that read them:

```
engine/tests/fixtures/stage5-source-golden-v1.json    <- test_source_semantic_inventory_stage5.py
engine/tests/fixtures/stage6b-location-golden-v1.json <- test_semantic_location_stage6b.py
```

There are no Vitest snapshots and no `__snapshots__` directories anywhere in the
repo. `golden-notice` keys on the filename, so **a new golden must have `golden` in
its name** and live in that directory or CI will not flag a change to it.

**Never re-baseline a golden as part of another change.** If your change makes one
fail, that is a finding to report, not a file to regenerate. A re-baseline is its own
commit doing nothing else, with the reason in the message.
`.github/workflows/ci.yml`'s `golden-notice` job raises a warning naming the files
whenever one moves — it does not block, so it is a prompt to look, not a gate. Nothing
mechanical will stop you re-baselining by accident; this rule is the only thing that
does.

**The confidence thresholds are uncalibrated.** The 0.85 / 0.9 cut-offs in
`qa_audit.py`'s `severity_for()` (MEANING_SHIFT → HIGH, and HIGH → CRITICAL) are
placeholders, as is every confidence value elsewhere in the pipeline —
`MEANING_CALIBRATION_VERSION` is literally `"meaning-uncalibrated-v1"`, and raw
score and calibrated value are deliberately kept as separate fields so a real
calibration can land later. Do not build behaviour that assumes these numbers are
meaningful, and do not tune them to make a test pass.

**Known-pinned bug: Tamil negation.** `meaning_analysis._comparison_norm` does
`re.findall(r"[^\W_]+")` over NFD-decomposed text. Indic combining marks are not
alphanumeric, so a Tamil word is **split at every virama and vowel sign** and the
marks are discarded: `இல்லை` becomes two tokens. Stage 7's POLARITY branch tests
whole tokens, so it cannot see the negative and returns `CONTRADICTED` against a
Greek negative — a false contradiction, on this project's primary target language.
(`_category` survives because it substring-matches, so QUANTITY, TEMPORAL and
PARTICIPANT still work. The docstring's claim that Tamil vowel signs "remain
intact" is wrong.) This is pinned deliberately by
`test_tamil_negation_polarity_limit_is_pinned_not_worked_around`, which asserts
both the comparator's current output and that Stage 9B.4 verification reports the
resulting disagreement as `UNCERTAIN` rather than papering over it. When Stage 7
is fixed that test fails on purpose. Do not work around it locally in an unrelated
change. **This is scheduled work, not accepted behaviour.**

## Non-obvious gotchas (confirmed still true in current code, not assumed)

1. `TranslationCoreProject.summary` is a `@property` — `summary()` crashes.
2. `TranslationCoreProject.__init__` creates its own `self.journal`; never
   create a second one.
3. Finding ids must be **stable** (`_stable_finding_id()` in
   `bridge_service.py`, a sha1 of `chapter:verse:engine:check_type:disambiguator`),
   not `uuid4()` — decisions are keyed by finding id and must survive
   re-running checks.
4. `verse.runChecks` re-applies prior decisions from
   `qa_decisions_for_verse()` after running checks — keep this inline in
   the check flow, don't split it into a separate call.
5. Windows stdout must stay UTF-8
   (`sys.stdout.reconfigure(encoding="utf-8")` in `stdio_transport.py`) —
   removing it makes the sidecar crash silently on any non-Latin verse
   text and the Rust side just sees a timeout. Same failure mode shows up
   in file I/O throughout the vendored tools (default Windows `cp1252`
   choking on Tamil/Odia/Hebrew) — explicit `encoding="utf-8"`/`"utf-8-sig"`
   everywhere text touches disk, not just at the stdio boundary.
6. `plugins.shell.sidecar` must **not** appear in `tauri.conf.json` — not a
   valid field, causes a startup panic. Sidecar exec permission comes
   entirely from `src-tauri/capabilities/default.json`'s
   `shell:allow-execute` entry.
7. Store keys in `stores.ts` are composite `"chapter:verse"` — use
   `verseKey()`, not a bare verse number (silently collides data across
   chapters). The same class of bug exists at the book level when
   switching books; `resetBookState()` clears chapter/verse-keyed stores
   on `switchBook()` for exactly this reason.
8. The sidecar binary name must match the Rust target triple exactly
   (`bridge-engine-x86_64-pc-windows-msvc.exe` — get the triple from
   `rustc -vV`).
9. Avoid icon-font classes for icon-only controls with no text fallback —
   an offline/PyInstaller build can't reach a CDN icon font and they
   render as empty boxes; use Unicode glyphs or pair with a label.
10. `icons/icon.ico` missing → `cargo tauri dev` fails; placeholders are
    committed under `src-tauri/icons/`, referenced from `tauri.conf.json`'s
    `bundle.icon`.
11. `cargo metadata ... program not found` even though `cargo --version`
    works elsewhere usually means the current shell predates Rust's PATH
    changes — open a fresh terminal, don't fight it.
12. USFM verse bridges (`3-4`) and lettered segments (`3a`) are real,
    already-seen input — `_qaissue_to_finding`/finding conversion uses the
    first numeric component as the anchor while project navigation keeps
    the exact string; several vendored/wrapper functions pass these
    through as an identity fallback rather than crashing. Don't assume
    every `verse` parameter is a bare integer string.
13. A **running `bridge-engine.exe` blocks the next Rust build**:
    `tauri-build` copies each `externalBin` into `target/`, and Windows
    refuses to overwrite a running executable, so it panics with a bare
    `PermissionDenied: Access is denied.` that names nothing. `RunEvent::Exit`
    now stops the sidecar by closing its stdin (`run_stdio_loop` ends on EOF),
    with a `taskkill /T` backstop — a *tree* kill, because terminating the
    PyInstaller bootloader alone leaves the real Python child holding the
    file. A sidecar busy inside a long request when the app dies abruptly can
    still orphan; `Stop-Process -Name bridge-engine -Force` clears it.
14. **USFM is read by exactly two modules, and nothing else may regex-parse it**
    (#91, complete 2026-10-01). `engine/tc_ai_bridge/usfm_parser.py` reads a
    *book*: usfmtc 0.4.8 pinned exactly, the only module that may import it,
    behind Bridge's own walker. It decides where each verse starts and ends,
    which paragraphs are headings, and exposes `structure` (chapter/verse/
    paragraph events in order) and `headers`; the stored verse string is cut
    **verbatim** from the source at its element positions, so offsets, `\zaln`/
    `\w` markup and notes survive byte-for-byte, and export writes current text
    back into those same spans. `engine/tc_ai_bridge/usfm_verse.py` reads a
    *verse string*: `lift_verse` gives plain text, notes, style spans, the
    removed ranges and a raw→plain offset map, by deletion only and never
    refusing (warnings instead). It is Bridge's own scanner, not usfmtc (usfmtc
    has no text-node offsets and this runs per verse on hot paths), bound to
    usfmtc by a parity test over every stored verse of both IRV fixtures. On
    them: import, export, `strip_usfm`/`whitespace_tokens` (so every tC
    `occurrence` tokenises one text), the aligned exporter, the names check's
    offsets, Language QA, the passage index and the Stage 4 overlay, and the
    frontend, which receives `display` on every verse read and never parses.
    usfmtc quirks the parser hides: a string argument that `os.path.exists`
    accepts is opened as a file (always pass a StringIO); its lexer is
    quadratic, so books are parsed a chapter at a time and the import preview
    parses only the first book; it opens an implicit `\p` after a `\c` with no
    paragraph marker, reported at the chapter's position, which the parser
    drops. A new USFM edge case is fixed in one of these two modules, with a
    parity or snapshot test, never with a regex elsewhere. The same holds for
    *changing* markers (#507): the verse editor's toolbar (`\k`, `\qs`, a
    poetry line's level, break, join) asks `usfm_verse.edit_markup` through
    `verse.markup`, which works on the editor's unsaved string, writes nothing,
    and refuses any edit that would change the verse's words. `display.paras`
    (the paragraph markers inside a verse) and `chapter.verseData`'s `openers`
    (the paragraph a chapter's first verse, or a verse after a heading, opens
    in, read from the preserved source by `usfm_parser.opening_paragraphs`) are
    what the reader draws poetry lines from.
    **One exception, and it is not in Bridge's own code** (#505, DECISIONS
    2026-11-25, Joel for the team, for the maintainer to look at again): the
    bundled proofreading toolkit's tools (`engine/proofreading_toolkit/tools/`,
    `project.py` above all) read USFM with their own regular expressions. They
    are run only as separate processes, only on the staged copies a proofreading
    run writes for them, and nothing they parse is read back as Scripture or
    stored as text. That is the standing of the vendored USFM checker, not a
    licence: `tc_ai_bridge/proofreading.py`, which drives them, parses no USFM
    and must not start to, and no other module may borrow the toolkit's parser.

## Working in this repo

**Never trust a doc's or an upstream dependency's description of what it
does — install/vendor it, run it against real input, and read what actually
happens before writing an adapter around it.** Every external integration
attempted so far (Wildebeest, the USFM checker, versification) turned out
to have a real, non-obvious problem invisible from reading the docs alone:
a wrong PyPI package name, a Python-version compile break, an unpublished
dependency, a Windows-only crash, upstream's own GitHub/PyPI releases
drifting apart, a class-level-state bug that only appears on a second call,
catastrophic slowdown only visible under real thread concurrency. This
applies to this file and to `docs/*.md` too — verify a claim against the
current code before relying on it for follow-up work.

Read `docs/DEVELOPER_GUIDE.md` first — it's the oriented summary of stack
decisions and the phase roadmap (planned vs. actual outcome per phase), kept
current. Don't assume the next task is just the next numbered phase; the
guide's roadmap table shows what's actually done.

`docs/BUILD_LOG.md` (formerly `DEVELOPER_HANDOFF.md`) is the authoritative,
continuously-updated detailed record underneath that summary — the full
investigation behind every decision and gotcha (exact root causes, file:line
references, session-by-session narrative). Read it when the guide's summary
isn't enough, and **keep appending to it** as work progresses — it's the
record `DEVELOPER_GUIDE.md` gets distilled from, not a doc to let go stale.

`docs/ARCHITECTURE.md` is the current-state map (process boundary, why the stack
is what it is, the three databases, vendored and bundled data, pipelines, UI
surfaces, subsystems) — and its **§9 is the repository's one doc map**: every
other doc is listed there with what it covers, so go there rather than guessing
from filenames. `docs/INVARIANTS.md` holds the rules the pipeline may not break,
still numbered as they were in the old handoff because engine code cites them by
number (§20 token identity, §21 the Unicode span contract, §39 the hard
constraints). `docs/QA_TEST_MATRIX.md` is the release gate — a feature isn't
release-ready because its unit tests pass; check the matrix's source/frozen/desktop
rows.

`docs/TEAM_ARCHITECTURE.md` (2026-09-11) is the design record for the direction
behind issues #44–#47: a second per-project `bridge-workbench.sqlite3` for the
Bridge-private stores (the semantic DB is not extended), a named user + device
on every write, an *optional* team hub that syncs review state, and a
hub-served dashboard. Its §3 and §4 (the two databases, #75–#77) are what the
code does as of 2026-09-15; §5–§8 (identity and roles, engine session model,
hub, dashboard) are still design. When one of those lands, this file's on-disk
shape and invariants sections must be updated in the same commit.

## How to work here

`CONTRIBUTING.md` has the full flow. The short version, and the parts that apply
to an AI-assisted session specifically:

1. **Non-trivial work should have an issue**, so the reason survives the commit.
   File it with the Idea template; there is no acceptance step to wait for.
2. **Small and single-purpose.** One issue per PR. A PR that touches the engine,
   the schema and the UI at once cannot be reviewed properly by one person.
3. **Work goes directly onto `main`.** There is no branch protection and no
   required review, so CI on `main` is the only automated gate — treat a red run
   as a real failure, not a formality. Branch when you want a second opinion
   before something lands, not as a matter of routine.
4. **Say what you verified.** In the PR description, separate what you ran and
   watched work from what you believe to be true because the code looks right.
   This matters more here than anywhere else: a confident explanation is not
   evidence. "I built the installer, imported a project and the findings
   appeared" is evidence. "The tests pass" is evidence. "This should now handle
   the edge case" is not.
5. **Report surprises, don't absorb them.** If you find a bug adjacent to your
   task, file it. Don't fix it quietly in the same PR.
6. **Verification gates.** Frontend: `npm run check` + `npm run test` + `npm run
   build`. Engine: the pytest suite. Shell: `cargo check` *and* `cargo test` —
   both, not just the compile. `.github/workflows/ci.yml` runs the first three on
   every PR; `docs/QA_TEST_MATRIX.md` is the release gate beyond that, and a
   feature is not release-ready just because its unit tests pass.
7. **Don't trust the frozen build because source passed.** The two have diverged
   before. `scripts/smoke_sidecars.py` checks the frozen pair, and since #130
   (2026-09-29) it is a **hard gate** in `release.yml` again — it had been
   `continue-on-error` since 2026-09-07 over a `project.inspectImport`
   self-duplicate mismatch, which is fixed. A green release build now does mean
   the frozen sidecars were exercised. Run it locally after any change to the
   engine, the spec files or the vendored trees; a source-only pass still proves
   nothing about the frozen pair.

## Stop and ask before writing any code

**Approved Paratext exception (2026-11-02, #423):** Benz reversed the blanket
Paratext Scripture-write ban and the mandatory local closure click. Bridge may
write human-confirmed Scripture corrections through Paratext's supported APIs,
and a verified Paratext resolution may automatically close its linked Bridge QA
record. See `docs/DECISIONS.md`'s 2026-11-02 entry for safeguards and the distinction
between external closure and Stage 9B's `CORRECTED`. These capabilities are approved
policy. The merged implementation supports body-text writes and linked closure;
see `docs/PARATEXT_HOST_ACCEPTANCE_CHECKLIST.md` for verified scope and remaining
work. Other new writers and auto-apply changes still need a decision below.

**Decided for the editor (2026-11-23, #507, `docs/DECISIONS.md`):** taken by Joel
for the team while the maintainer was on leave, and to be looked at again on his
return. A reviewer may change, from the editor, the text of a heading, of a psalm
title that stands before verse 1, and of a line of the book's introduction. None
of the three is a verse's text and none goes through the Scripture writer:
headings and titles through `apply_heading_edit`, the introduction through
`apply_header_edit`. Both are a human's explicit save, journalled, and refused
when the text changed meanwhile. What this does **not** decide: changing a
marker, adding or removing a heading or a line, any automatic edit of these, and
the Paratext review queue's introduction region (still Paratext-only). Each of
those is still a question.

These are cheap to start and expensive to undo. If a task appears to require one,
raise it as a question in the issue rather than deciding it in a commit:

- Anything that adds a server, an account, a login, or a network round-trip on a
  runtime path a translator hits. Decided 2026-10-12 for the hub only
  (`docs/DECISIONS.md`; #46, architecture review in #227 before #79): the team
  hub is an optional sync peer the desktop never waits on. A ChatGPT sign-in as
  the optional AI's credential was asked for by Benz on 2026-11-23 (#506) and
  merged on 2026-11-24 (PR #508) once the maintainer's agreement was confirmed;
  that covers this one credential and nothing else. Any other network
  dependency — an account, a login, a hosted service, a call on the import,
  check or open path — is still a question
- Re-baselining either golden
- Changing the confidence thresholds or the auto-apply behaviour. Still on this
  list after #146 and #219: those decisions were taken for cross-verse links
  (#146) and for the two-pass window alignment of tC groups, links and null
  decisions (#219), each on an agreement-between-two-methods gate. Widening it —
  to Scripture, to findings, to a single pass, or to any single-score threshold —
  is a fresh question, not a precedent already set. (How many chapters one click
  of "Align with AI" covers was decided on 2026-11-24: that is scope, not the
  gate, and starting a run without a click is still a question)
- A second Scripture writer, or an alternative path for applying corrections to
  the text — Stage 9B.3b's authorized write behind an explicit human confirmation
  is deliberately the only one. (A scoped Language QA correction, 2026-10-07,
  adds no writer: it calls the same `apply_scripture_edit` as `verse.edit` and the
  single-verse Use, once per verse, within one book, after the reviewer confirms
  the listed verses. Whether a bulk Use is an "alternative path" in this sense is
  raised for the maintainer in BUILD_LOG's handoff; do not widen it further.
  The Paratext review queue's apply, 2026-11-02, is the same writer again --
  `edit_verse` with `expected_old_text` -- and the write *into Paratext* that may
  follow it is decided (Benz, DECISIONS 2026-11-02), scoped to one exact verse
  replacement through the plugin after a verified Bridge apply. Widening that --
  to headings, footnotes, markers, or any write Paratext makes first -- is a
  fresh question.)
- Bundling or switching the multilingual embedding model
  (`SemanticEmbeddingProvider.available` is `False` in the shipped app today, so
  production location runs use lexical/structural evidence only — that is a known
  state, not a bug to fix in passing)
- Adding a third vendored upstream tree under `engine/vendor/`. (The
  proofreading toolkit, #505, is not one: it has no upstream and lives in
  `engine/proofreading_toolkit/` as Bridge-owned code. That was decided by Joel
  for the team on 2026-11-25 and is still flagged for the maintainer. Bundling
  another outside tool the same way is a fresh question. One more was decided
  on 2026-12-03, by Joel for the team, #532: the Typst compiler as the pinned
  `typst` package in its own helper executable, and Bible Glyph's Typst style
  file in `engine/print_templates/`. That covers this compiler and these style
  files and nothing else)
- Making the print preview more than a derived view (#532). Today it reads the
  open book's saved text and writes its own run folder. A preview of unsaved
  text, any write to the project, a Typst package or font fetched at run time,
  a second USFM parser to draw what the reader does not expose, the Typst
  compiler inside `bridge-engine`, and a preview that starts without a click
  are each a new decision. So is a print editor: one was tried on 2026-12-03
  (type into the pages, a layout saved apart from the verses) and the team
  held it back for more changes. It is not on `main`; Joel keeps it on a local
  branch, `printEditor`. Bringing it in is a decision of its own, with its own
  issue
- Letting a proofreading finding change anything. Today it is a row in a report
  (#505). Applying one to the text, turning one into a `QaFinding` or a
  decision, or sending one to Paratext or into the Paratext review queue is
  each a new decision, not a follow-up. One was taken on 2026-11-30 (Joel for
  the team, `docs/DECISIONS.md`, #528): **Accept** opens the finding's verse in
  the verse editor with the proposal put in place of the quoted words, and the
  reviewer saves it there or cancels. That adds no writer and no path around
  the editor: it is the reviewer's typed save with the first keystrokes done
  for them. On 2026-12-01 the same Accept was allowed for a footnote or a
  cross-reference (the verse editor), a heading and a line of the introduction
  (each in its own #507 editor, through its own writer). **Reject** was decided
  with it: a finding is set aside, or restored, in `proofreading_decisions` on
  this computer, and nothing else about it changes. Everything past that is
  still a question: a write without the reviewer's save, more than one finding
  at a time, changing a marker or adding or removing a heading or a line, any
  other stored decision on a finding (an acceptance, a note, a status), syncing the
  rejections to the hub, and letting a rejection change what a run sends or
  what a report counts

---

*Maintainer: @RevantCI. When in doubt, the answer is a question in the issue, not
a commit.*
