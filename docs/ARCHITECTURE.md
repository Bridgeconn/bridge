# Bridge — Architecture (current state)

*Rewritten 2026-09-16 against commit `83221fd`, after the workbench database cutover
(#75, #76, #77). Every number and path below was read from the code on that day, not from
older docs. The pre-cutover version of this file, with the original design rationale and
the beta roadmap, is in git history (`git show 83221fd:docs/ARCHITECTURE.md`); the roadmap
now lives only in `DEVELOPER_GUIDE.md`, and the detailed narrative in `BUILD_LOG.md`.*

## 1. Core principle (unchanged since the first design)

> Bridge owns the workflow, UI, project state, human decisions and AI.
> Greek Room is a local, offline QA/NLP engine underneath it.

Three-way division of responsibility, never blurred:

- **Greek Room** says: "This is objectively/statistically suspicious."
- **AI** says: "Here is what it may mean in this passage."
- **Human** says: "This is what the translation should be."

Nothing auto-applies to Scripture. Every finding carries an explicit review status. The one
authorized Scripture writer is Stage 9B's apply step behind a human confirmation. Offline
operation is a product invariant: the only network-shaped code (`ai_client.py`, the Paratext
registry client) is optional and human-invoked, never on the import, open or check path.

## 2. Process boundary and the RPC path

```mermaid
flowchart LR
  subgraph Desktop["Bridge.exe (Tauri 2, Rust shell + Svelte frontend)"]
    UI["Svelte frontend<br/>30 components, 11.6k LOC<br/>App.svelte 1127 LOC, no router (screen = five booleans)"]
    TS["bridgeClient.ts<br/>90 typed methods over one EngineMethod union"]
    RS["commands.rs<br/>engine_call + 4 native dialogs/log commands"]
    SC["sidecar.rs<br/>JSON lines over stdio, per-method timeouts (default 30 s)"]
    UI --> TS --> RS --> SC
  end
  SC -- "stdin / stdout" --> ENG
  subgraph Sidecar["bridge-engine (PyInstaller, one process per session, single-threaded dispatcher)"]
    ENG["bridge_service.py BridgeEngine<br/>148 Methods, 668-line if-chain dispatcher, 4545 LOC"]
    JOBS["background job runners<br/>check, ai_review, triage, report, analysis"]
    TC["tc_ai_bridge/<br/>77 modules, 34.5k LOC"]
    GR["greek_room_engine/<br/>adapters: Wildebeest, USFM, Names"]
    ENG --> JOBS
    ENG --> TC
    ENG --> GR
  end
  GR -- "subprocess" --> USFMX["bridge-usfm-checker.exe<br/>vendored 4k-line Greek Room script"]
  ENG -- "subprocess, per preview" --> PPX["bridge-print-preview.exe<br/>the Typst compiler (#532)"]
  TC -. "optional, human-invoked" .-> AI["ai_client.py<br/>OpenAI Responses API"]
  TC -. "optional" .-> PT["Paratext<br/>named pipe, notes XML, C# plugin"]
  TC -. "optional" .-> LG["Logos<br/>PowerShell helper"]
```

**How a request travels.** A component calls `bridge.someMethod()` in
`src/lib/api/bridgeClient.ts`; that invokes the one generic `engine_call` command in
`src-tauri/src/commands.rs` with the dotted method name (typed as the `EngineMethod`
union) and a params object; the command hands both to
`sidecar.rs`, which writes one JSON line to the sidecar's stdin and correlates the reply by
`id`; `bridge_service.py`'s `handle_request` matches the name against the `Methods` class
and calls one `BridgeEngine` method. The dispatcher is single-threaded, so a slow handler
delays every other request behind it (`build_project_report`'s docstring records one such
case). Long-running work therefore goes through a background job runner and the UI polls
its status.

**Cost of the shape.** An RPC is defined in two places: an engine constant + handler +
dispatcher branch, and a TS client method (plus its TS types in `finding.ts` and friends).
Adding a method is an engine handler, one member of the `EngineMethod` union and one
`bridge.*` wrapper; no Rust changes and no Rust rebuild, because `commands.rs` holds one
generic `engine_call` and four native commands (#115). Before that, the 2026-09-16 audit
found every method defined four times, 50 of 140 with no UI caller, 13 engine methods with
no Rust command, and a 1491-line Rust mirror of the passage-semantic types referenced only
by `mod`; #102, #103 and #105 removed the dead half first, so the union was built from the
live 86 methods. The engine keeps the Stage 4 to 8 handlers as the test harness for those
stages. See `SIMPLIFICATION_AUDIT_2026-09.md`.

**Per-method timeouts** live in `sidecar.rs` (`request_timeout_seconds`): 30 s default;
`project.import` 300; `project.open`, `project.inspectImport`, `project.list`, `report.get`,
`report.export`, `triage.results`, `correction.applyProposal` 180; `verse.runChecks` 150;
model calls 260 to 300. `project.open` joined the 180 class in #112 (step one); since step
two (2026-10-14) the call returns before `PassageSemanticRuntime` is built, so the 180 s now
covers the translationCore load, registration and recovery alone.

### 2.0 The three sidecar executables

| Executable | What it is | When it runs |
|---|---|---|
| `bridge-engine` | The engine: one process per session, the JSON-lines dispatcher. It also re-invokes itself with `--serve` (the hub) and `--proofread-tool` (one proofreading tool per process). | From app start to exit. |
| `bridge-usfm-checker` | The vendored Greek Room USFM checker script. | Once per structural check, started by `UsfmAdapter`. |
| `bridge-print-preview` | The Typst compiler, from the pinned `typst` Python package, behind `print_preview_main.py` (#532). | Once per print preview and once per font listing, started by `print_preview_service.py`; ended if the preview is replaced or cancelled. |

The third is separate from the engine for a measured reason: a onefile executable unpacks
all of itself at each launch, and the compiler is 62 MB. Inside `bridge-engine` it added
about one second to every engine start and 0.6 to 0.8 s to every `--proofread-tool` call
(2026-12-03, `DECISIONS.md`). `bridge-engine.spec` excludes `typst` so that cannot come back
by accident. Bridge runs without the helper; only Print preview then says it is unavailable.

**Print preview in one paragraph.** `printPreview.start` reads the open book on the
dispatcher's thread (stored verse text, headings, header lines, paragraph openers: what the
reader draws from), `tc_ai_bridge/print_typst.py` turns it into a Typst document in which
every run of text is a string literal, and a job thread runs the helper on it in a run
folder under the app's data folder. The helper writes one SVG per page and one PDF from the
same layout run. The dialog polls `printPreview.status`, fetches pages with
`printPreview.page` as they scroll into view, and `printPreview.savePdf` copies the PDF.
The page styles are `engine/print_templates/` (Bible Glyph's marker styles, unchanged, and
a Bridge layout with a switch per dialog option, passed as Typst `sys.inputs`). Nothing is
written to the project, and the document imports nothing that is not bundled.

### 2.1 Why these choices

*Moved verbatim from `DEVELOPER_GUIDE.md` section 1, 2026-09-17.*

| Layer | Choice | Why |
|---|---|---|
| Desktop shell | **Tauri v2** (Rust) | Native OS webview instead of bundling Chromium → smaller binary, faster cold start, lower idle memory. Matters for an all-day tool on modest field hardware. Rejected **Electron** for this reason. |
| Frontend | **Svelte 4 + TypeScript + Tailwind** | A real web-app UI (colored status badges, inline findings, tabbed panels) that a native widget toolkit fights rather than enables. Also gives a direct path to a future web deployment. Rejected **Python + Tkinter** (the original app's stack) for this reason. |
| Business logic | **Python 3.12/3.13 sidecar** (`bridge-engine`, PyInstaller-bundled) | Reuses the 29 (now 30) existing, proven `tc_ai_bridge` modules from the legacy app rather than rewriting them. |
| Sidecar transport | **JSON-lines over stdin/stdout** | Transport-agnostic protocol defined once in `engine/greek_room_engine/protocol.py`. Desktop uses stdio (`stdio_transport.py` / `src-tauri/src/sidecar.rs`); a future web deployment reuses the same `GreekRoomEngine.handle_request()` behind an HTTP wrapper — no protocol or UI rewrite needed. |

**Trade-off accepted:** Rust has a learning curve for a team with none; in
practice, day-to-day work stays in the Python engine and Svelte frontend —
the Rust shell is intentionally thin (spawn sidecar, route JSON, expose a
few Tauri commands).

**Never integrated directly:** Greek Room's `ephesus/` web API (Docker,
database, its own web UI) — Bridge only uses the underlying check modules,
not the reference web app around them.

## 3. Storage

```mermaid
flowchart TB
  subgraph App["LOCALAPPDATA/Bridge/data (app level)"]
    WS["workspace.sqlite3, schema v2<br/>users, devices, projects, project_progress_cache, settings_kv"]
    SJ["settings.json (DPAPI-wrapped secrets only)"]
  end
  subgraph Proj["PROJECT/ (one folder per book; siblings of a multi-book import linked by collection.json)"]
    M["manifest.json, BOOK.usfm, BOOK/CHAPTER.json<br/>(translationCore project shape)"]
    subgraph TCdir[".apps/translationCore/ (owned by translationCore, kept compatible)"]
      AD["alignmentData/BOOK/CHAPTER.json"]
      IDX["index/translationNotes, index/translationWords"]
      CD["checkData/ and tools/wordAlignment/completed, invalid"]
    end
    subgraph AIdir[".apps/translationCoreAI/ (Bridge-private)"]
      WB["bridge-workbench.sqlite3, schema v7, 27 tables<br/>human_decisions, issue_resolutions, ai_review_results, alignment_history,<br/>alignment_cross_verse_links (#117), alignment_null_decisions, alignment_verdicts (#216), alignment_diagnostics, check_findings, check_cache, triage_verdicts,<br/>language_qa_cache (#169), language_qa_batches, language_qa_learned_fixes, language_qa_flags,<br/>progress_chapters, progress_findings, progress_totals, metrics_events, metrics_counters,<br/>semantic_mappings, semantic_validation_runs, project_state, team_members,<br/>team_assignments, file_backups, change_log (append-only, trigger-guarded)"]
      SEM["passageSemantic/bridge-semantic.sqlite3, schema v16, 49 tables<br/>Stage 4 foundation: token_lineages, token_instances, passage_records,<br/>record_dependencies, pending_invalidations, source_resource_locks<br/>Stage 5 to 8 run tables, 9A review_records and analysis_jobs,<br/>9B correction_proposals, _events, _intents, _verifications"]
      TX["transactions/ (pre-write journal), backups/"]
    end
    subgraph Bdir[".bridge/ (plain JSON, read before any database exists)"]
      BJ["project.json, import.json, collection.json (sibling links; qaRuns[] and qaFinalStage: the collection QA runner's per-book last run, keyed by a sha256 of the book's chapter files, #169 / #215), lazy-import.json, original-manifest.json"]
    end
  end
  subgraph Res["engine/resources/ (bundled, read-only, about 170 MB)"]
    R1["semantic_mapping/bridge_semantic_source_v0.3.sqlite, 119 MB (Stage 3)"]
    R2["en/translationHelps, 44 MB (tN, tW, TWL, tA)"]
    R3["hbo/ UHB 4.4 MB, el-x-koine/ UGNT 1.8 MB, lexicons"]
  end
```

Three independent schema ladders, each with its own version constant and migration blocks
in one module: `passage_semantic_repository.py` (`DATABASE_SCHEMA_VERSION = 16`),
`workbench_repository.py` (`WORKBENCH_SCHEMA_VERSION = 7`), `workspace_repository.py`
(`WORKSPACE_SCHEMA_VERSION = 2`). A bump on one is never a bump on another. The
pre-cutover JSON store directories are listed in `tc_project.py`'s `_PRE_CUTOVER_STORE_DIRS`;
a project carrying any of them refuses to open and is re-imported (no migration, by the
2026-09-14 pre-release decision).

**What opens a project** (`BridgeEngine.open_project`, phase-timed as `[trace] project.open`
on stderr): materialize a lazy import, ensure the original-language packs, construct
`TranslationCoreProject` (which opens and migrates the workbench DB), register the project,
recover incomplete journal transactions, sync the dashboard progress cache, and return
with `passageSemantic.state == "BUILDING"`. A worker thread then constructs
`PassageSemanticRuntime` (opens and migrates the semantic DB, replays pending invalidations,
establishes current text revisions, syncs the source lock and alignment state) and the
correction services (#112 step two, 2026-10-14). `passage_semantic_runtime` is a property on
both `BridgeEngine` and `TranslationCoreProject` that waits for that build, so a Scripture
edit, an alignment write or a semantic RPC issued meanwhile waits for the runtime rather
than racing it or going without its semantic intent; a read that never touches the runtime
never waits, and `passageSemantic.status` reports `BUILDING` without waiting. A caller that
needs the old all-done-on-return behaviour (scripts, tests, the sync `project.import`)
passes `awaitSemantic: true`. After #99 (2026-09-16) a first open of Genesis from source
measures about 1 s and a lazy sibling's first open about 4 s, of which the runtime was
0.3 to 1 s; before #99, per-verse fsyncs made the same step take minutes. Any runtime
failure degrades the status to `RECOVERY_REQUIRED` rather than failing the open.

### 3.1 Vendored source and bundled data

*Moved verbatim from `DEVELOPER_GUIDE.md` section 4, 2026-09-17. Each vendored
directory's own `NOTICE.md` remains the authority on provenance and licence.*

### Vendored source (not available as installable packages)

All three live under `engine/vendor/`, sourced from
[`BibleNLP/greek-room`](https://github.com/BibleNLP/greek-room), pinned
commit `18ddcf0e6c03fa2774b73b21186115d712e4cba9` (USFM checker and
versification; SED vendored separately, no PyPI package exists under any
name for it either):

| Vendored dir | Source path in upstream repo | Why vendored, not `pip install` |
|---|---|---|
| `engine/vendor/greekroom-usfm/` | `greekroom/greekroom/usfm/` | Not published on PyPI at all — only `owl` and `gr_utilities` are part of the `greekroom` package; `usfm` exists only in the source tree. Monolithic CLI script — invoked via subprocess/temp-dir, not a direct Python import (path-sensitive internal import: `from ualign_utilities import ...`). |
| `engine/vendor/greekroom-versification/` | `greekroom/greekroom/versification/` | Same repo/commit as USFM. Unlike the USFM checker, this one **is** a genuine importable library, so it's wired in as a direct import. Its `data/standard_mappings/*.json` files carry **CC BY-SA 4.0**, a different license than the BSD-3-Clause code around them — real distinction to track, not a rubber-stamp of the USFM checker's licensing precedent. |
| `engine/vendor/greekroom-smart-edit-distance/` | `smart_edit_distance/` | Not published on PyPI under any name (checked `smart-edit-distance` and `smart_edit_distance`, neither exists), and not part of the `greekroom` PyPI package either. |
| `engine/vendor/indic-qa/` | `selvabenz/indic-qa`: `qa_app/` checker core, profiles, `scripts/build_dictionary.py` | A FastAPI editor, not a package. Only its pure-stdlib checker is used, imported in-process for the pa/ml/hi/or Language QA profile packs (2026-10-07). It is copied byte-exact by `scripts/sync_indic_qa.py`, with sha256 in `VENDORED.json`. Its OV-built dictionaries and Bridge's IRV snapshots are pack data in `engine/language_packs/<code>-irv/`, outside the exe. The code is MIT; the dictionaries' terms are an open question (its `NOTICE.md`). |

Each vendored directory has its own `NOTICE.md` with full provenance
(source URL, path, pinned commit, fetch date) — check those before updating
or re-vendoring anything.

### Bundled offline data (`engine/resources/`)

Bridge ships original-language source text and English translation-helps
data so a raw Scripture import produces real, working checks and alignment
targets **without any network access** — the whole premise is field teams
with unreliable connectivity.

| Path | Contents | Size | Source |
|---|---|---|---|
| `engine/resources/hbo/bibles/uhb/` | Hebrew OT tokens | ~3.9 MB | unfoldingWord UHB v3.0.0, checksum-verified, exact pinned commit |
| `engine/resources/el-x-koine/bibles/ugnt/` | Greek NT tokens | ~1.5 MB | unfoldingWord UGNT v0.34, checksum-verified, exact pinned commit |
| `engine/resources/en/translationHelps/` | translationNotes, translationWords, translationWordsLinks, translationAcademy | ~42 MB | Pinned English unfoldingWord snapshot (raw Door43 TSV for tN), matching real translationCore's own practice of shipping English checking helps in its installer |

All 66 books / 31,103 verses / 443,131 canonical tokens are covered.
Existing aligned USFM or native translationCore projects are **never**
overwritten by this baseline — it only fills empty source arrays and stops
outright on a resource-version mismatch for legacy raw-import recovery. Full
generation process and licensing (CC BY-SA 4.0, with attribution) is
documented alongside the resources and reproducible via
`npm run vendor:original-language`
(`scripts/vendor-original-language-resources.mjs`).

## 4. QA pipelines and AI overlays

```mermaid
flowchart LR
  subgraph GRq["Greek Room and local checks (per verse, offline; the selected checks on chapter entry, Greek Room on demand: #251, #252)"]
    W["Wildebeest"] --> F
    U["USFM structural checker"] --> F
    N["Names (Uroman, smart edit distance)"] --> F
    L["local_checks, tN/tW knowledge_base,<br/>alignment consistency"] --> F
    F["QaFinding<br/>stable sha1 id"] --> RP["ReviewPanel: Accept / Ignore<br/>FindingStatus in the workbench DB"]
  end
  subgraph S58["Stages 4 to 8: passage-semantic pipeline (deterministic, offline)"]
    S5["5 source inventory<br/>UHB / UGNT"] --> S6B
    S6A["6A target inventory<br/>built independently of 5"] --> S6B
    S6B["6B passage-aware location"] --> S7["7 meaning preservation"] --> S8["8 QA audit<br/>omission, addition, shift..."]
    S8 --> S9A["9A qaReview queue<br/>human dispositions"] --> S9B["9B correction<br/>propose, apply, verify, CORRECTED"]
  end
  subgraph S3["Stage 3 semantic mapping (older, model-driven, parallel; removal decided 2026-09-16)"]
    S3m["semantic_mapping.py and the 119 MB source DB<br/>workbench semantic_mappings table"]
    S3m -. "prompt context and policy gate" .-> AIR
    S3m -. "cross-verse guard" .-> AAP["alignment.aiPropose<br/>no UI caller"]
  end
  subgraph LQ["Language QA (offline, background worker; per verse, then one book stage)"]
    LQr["rule pack: ta-irv, or an indic-qa profile pack (pa, ml, hi, or)<br/>common rules, termbase, house style, learned fixes"] --> LQf
    LQi["vendored indic-qa checker<br/>profile packs, and ta-irv's OV dictionary layer"] --> LQf
    LQf["Language QA findings<br/>the Review panel's Language QA tab (LanguageQaPanel); drawn inline behind the reviewer's threshold"]
  end
  subgraph Overlay["AI overlays (online, optional, human-invoked)"]
    TR["triage: false-positive score per Greek Room finding<br/>report screen only"]
    AIR["ai.review: tN/tW AI review<br/>ReviewPanel's AI review tab"]
    CP["9B correction wording"]
    AA["alignment.window.autoAlign, alignment.autoAlign.start<br/>writes only what two passes agree on (origin ai-auto)"]
  end
```

Stage 6B also reads human alignment as evidence (`word_alignment_evidence.py`): completed
same-verse translationCore alignment groups (V11-000a) and, since #119, Bridge's own
cross-verse links from `bridge-workbench.sqlite3`, both projected into the same precedent
shape and scored as one `WORD_ALIGNMENT` component at the `HUMAN_PRECEDENT` weight. A change
to either stales downstream Stage 6B/7/8 records through the book-level `WORD_ALIGNMENT`
dependency anchor, because both are folded into `alignment_state_digest`.

Since #217 and #218 a cross-verse link is an N:M **group**, and each token belongs to one group
only, so a group is a single precedent. A **null alignment decision**
(`alignment_null_decisions`, #216) records that a word has no counterpart, for a named reason.
Stage 6B/8 read it as evidence: a grammatical or implicit source word is
`COVERED_BY_RESTRUCTURING`, not `NOT_LOCATED`. **Automatic alignment** (#219–#222) asks a
verse window twice, source-first and target-first. It writes only what both passes give:
tC groups, link groups and nulls, each journalled with `origin: "ai-auto"`. Anything else is
a suggestion, and a word neither pass placed becomes a possible omission/addition finding
(`alignment_gap_checks.py`). It never overwrites a reviewer's alignment; DECISIONS
2026-10-08 records the gate and its limits.

Two review vocabularies coexist on purpose because they sit on two data sources. The
ReviewPanel writes engine `FindingStatus` values against Greek Room findings; the QA mode of
Alignment Review writes Stage 9A dispositions against `qa_findings` in the semantic DB.
"Accept finding" in the first means the opposite of "Accept translation as correct" in the
second (`VerseList.svelte` documents this). Stage numbering: 6B is location and 7 is meaning;
the test file names are the source of truth.

Each stage's refusals are load-bearing and are stated in its module docstring: Stage 5 never
reads target text; 6A is never seeded from 5; 7 never relocates; 8 never re-runs 6B or
re-judges 7; 9B.4 never re-judges 7 and never sets `CORRECTED` on `PASSED` alone.

## 5. UI surface map

Startup (#315, #435) shows a fixed 480×220 splash while the main window loads
hidden. The startup controller reveals the main window and closes the splash
on readiness or failure, with a 45-second shell fallback. Window-state
restoration preserves geometry but excludes visibility; saved `visible: true`
must never reveal the main window early. The splash skips initial restoration.

The Paratext review queue (#450) can move into a separate, non-modal native
window (`review.html`, `ReviewQueueWindow.svelte`), leaving the main editor usable.
`ReviewQueueHost` owns visibility and forwards navigation and saved-change
notifications. Both windows use the same Rust-owned sidecar/default project
session. Queue instances bind requests to their original project path; the
dispatcher checks `_expectedProjectPath` before dispatch, so a project switch
cannot redirect a queued operation. Local presentation preferences and a
proposal-checked emergency draft supplement the existing persisted queue state.
Return/close saves the draft before transferring the UI; main-window exit also
closes the auxiliary window and follows the existing sidecar shutdown path.

```mermaid
flowchart TB
  Home["home: ImportScreen<br/>project list, import wizard, file drop"] --> Dash
  Dash["dashboard: ProjectDashboard<br/>book list with progress, per-book project.report panel,<br/>CollectionQaPanel and ProofreadingPanel (any project with a book, a single book included): for Collection QA one Check button opening CollectionCheckDialog (the checks, Start), then<br/>collection.runChecks / qaStatus / pauseChecks / cancelChecks, never automatic (#215, #490)"] --> Report["report: ProjectReportScreen<br/>collection-wide report.generate, filters, charts, export, triage overlay"]
  Dash --> Editor["editor: EditorHeader (book, chapter picker of N, Go to, Raw USFM, overflow menu)<br/>over VerseList, with the side panels to its right: Source, Reference, Paratext, Review"]
  Editor --> AR["review: AlignmentReview shell<br/>tabs Word, Semantic, Passage, QA"]
  Editor --> AM["AlignmentModal (Align words)<br/>translationCore-compatible word alignment"]
  AR --> AM
  Editor --> RPt["ReviewPanel tabs: Greek Room / Core check (TranslationHelpsReview) / Language QA / AI review"]
  RPt --> LQP["Language QA tab: LanguageQaPanel, a tab and not a panel (#487)<br/>sections Findings, Book words, Flags, Edits, Dictionary;<br/>ScopeConfirmDialog for a chapter or book Use, with batch undo"]
  Editor --> RefP["ReferencePanel, one per reference tab (#519)<br/>the project's reference Bible, and up to three folders added for reading;<br/>ReferenceMenu on the left rail lists them and adds one"]
  Editor --> CVM["CrossVerseAlignmentModal (Cross-verse alignment)<br/>Align automatically; AutoAlignDialog (Align with AI) picks chapters and starts the job,<br/>which autoAlignRun owns and AutoAlignStrip shows above the text while it runs or has a result"]
  AR --> QA["AlignmentQaMode (Stage 9A)<br/>QaFindingList, QaFindingDetail, EvidenceInspector, CorrectionReviewPanel (9B)"]
  Top["TopBar. Editor: the File, View, Check, Bookmarks and Alignment menus, the project name (opens the project page), Sync.<br/>Other screens: the breadcrumb (Projects, project, screen) and Settings"]
```

Global chrome: `TopBar.svelte`; modals `SettingsModal` (AI, quality, connections, resources,
security panes; Diagnostics, the engine log, is `DiagnosticsPanel` embedded under App updates),
`ExportModal`, `LexiconPopup`, `VerseNotesPopup`, `FindingContextMenu`. State lives in `stores.ts` (chapter/verse-keyed
maps, `verseKey()`), `reviewStores.ts` (Stage 9A queue), `alignmentUi.ts`, `verseEditor.ts`.

**Editor chrome (2026-11-14, branch `uifixes-v25`; before it 2026-11-11, #486 to #490).**
After VS Code: a 32 px top bar and a status bar on the window's background, and between
them two rounded boxes, the left rail and the work area.

- **Top bar** (`TopBar.svelte`): the name, then on the editor screen the breadcrumb
  Projects › project › book, whose last crumb is the book switcher (`BookPicker.svelte`, a
  searchable list; plain text for a single book) and a button that closes the editor; then
  Sync, Export project and Settings. There are no menus: `FileMenu` and `ViewMenu` are deleted.
- **Left rail** (`ActivityBar.svelte`): one icon per pane (Verses, Source, Reference,
  Paratext, Review), then Check (`CheckMenu rail`), Bookmarks and Alignment
  (`AlignmentMenu rail`), each opening to its right.
- **Work area: tab groups** (`editorTabs.ts`, `EditorWorkspace.svelte`, `EditorTabs.svelte`).
  The verse list and every open side panel is a tab; tabs sit in groups, each with its own
  tab strip, showing one tab at a time. Dragging a tab to a group's edge splits it, onto a
  group moves it there, and the line between groups resizes them. Whether a pane is open
  stays in `versesOpen` / `sidePanels`; `editorTabs.ts` only places the open ones
  (`tabLayout`, saved in localStorage, and since 2026-11-16 also per book with the book's
  open alignment tabs: `projectWorkspace.ts` `BookSession`) and is reconciled when that set
  changes. The top bar's layout picker (`EditorLayoutMenu.svelte`) splits the work area by a
  preset; places with no tab are empty groups that fill from the rail or a dragged tab. A side panel dragged out of the window is its own window; closing that
  window makes it a tab again. The floating box inside the window, the per-column width
  drag, column order and folding for width are gone (`foldedPanels` is always empty).
- **Side panels** are `source`, `reference`, `paratext` and `review` (`SidePanelId` in
  `editorPrefs.ts`).
- **Language QA is a tab of the Review panel, not a panel.** It has no View entry, no saved
  open flag and no separate window; the status bar's Language QA button opens the Review
  panel on that tab. Layouts saved while it was a panel are read with the retired id taken
  out (`withoutRetiredPanels` in `editorPrefs.ts`, used by `projectWorkspace.ts`).
- **Editor header** (`EditorHeader.svelte`), above the scrolling verses: the chapter picker
  with its steppers and "of N", the Go to box,
  then Raw USFM (an icon) and the overflow menu. It has no breadcrumb. Go to is checked
  before the editor moves (`goTo.ts`): an entry that is not a chapter or verse, a chapter
  the book does not have and a verse the chapter does not have each show a sentence under
  the box; a verse inside a bridge or lettered segment goes to that row.
- **Dashboard check.** The Check button and its dialog (`CollectionCheckDialog`) are part of
  the Collection QA bar, which appears only for a multi-book collection. A single-book
  project has no such button: its book is checked with Run QA on the book's row.

**Polling.** App.svelte polls the sidecar for: navigation sync every 800 ms for the app's
lifetime (guarded only by in-flight and engine-ready, not by whether a connection is
enabled), check jobs every 750 ms, QA report jobs every 500 ms, triage every 1000 ms while
running, and cancel-wait every 400 ms.

**Alignment workspace (#447–#451).** `AlignmentHost` owns the one Word or
Cross-Verse workspace, either embedded or in the hidden-at-startup `alignment`
webview. `alignmentWindow.ts` carries explicit project/reference, Follow editor /
Pin verse, busy and saved-state events. Both views use the existing Rust-owned
sidecar and instance-bound project guards. A project switch closes alignment;
navigation waits while its mutation is busy. Window position uses the existing
window-state plugin. Since 2026-11-16 both alignment tabs draw three panels (verse text,
source words, target words) with `WordPanels` / `WordPanel` over `wordPanels.ts`: a saved
split tree per tab, laid out as a CSS grid that fills the tab (`panelGrid`), panels moved
by their title rows or a layout preset, dividers on both axes, a text size per panel.
`AlignmentWorkspace` / `AlignmentPane`, the movable Read/Source/Target areas they replaced,
were deleted on 2026-11-18; the split-tree helpers they used live on in `alignmentLayout.ts`,
which the editor's tab groups and `wordPanels.ts` share. Compact shared card geometry preserves script-specific fonts and bidi
isolation for Greek, Hebrew/Aramaic and target text. Glosses are clamped with an
ellipsis; hover includes the full definition and renderings. Source words are
merged with the button on a card and split with the button on the seam between two
merged words (2026-11-18); neither needs a target word, and neither changes the source order.

`alignment_reset.py` records an operator recovery intent in existing workbench
`project_state` before clearing native groups, whole cross-verse groups and null
decisions through their existing writers. Undo refuses changed affected snapshots.
`alignment_reset_jobs.py` persists chapter progress and advances one verse per
dispatcher request, allowing cancel/resume without a worker racing project switches.
`alignment_source_split.py` separates any existing source member, retains targets
with the residual group and records display placement separately from token identity.
Cross-verse replacements/undo retain a resumable intent. These use existing generic
state rows and append-only change history; no database schema or Scripture writer changed.

## 6. Engine subsystems (tc_ai_bridge/)

| Subsystem | Main modules (LOC) |
|---|---|
| Project I/O and import | `tc_project.py` 2980, `project_import.py` 992, `project_registry.py` 531, `usfm_parser.py` (reads a book: usfmtc behind Bridge's own walker; verse boundaries, headings, structure, headers, #91), `usfm_verse.py` (reads a verse string: plain text, notes, styles, offset map — the one fragment reader), `usfm.py` (aliases over it), `usfm_passages.py` (passage windows from the parser's structure) |
| translationCore compatibility and resources | `resource_materializer.py` 364, `original_language_resources.py` 288, `lexicon_resources.py` 196, `knowledge_base.py` 450, `local_checks.py`, `plugins.py` 251 |
| Word alignment | `alignment_engine.py` 204, `aligned_usfm.py` 166, `word_alignment_evidence.py` 284, `alignment_statistics.py` 372 (backs the consistency finding), `alignment_reliability.py` 428 and `semantic_alignment_guard.py` 124 (AI proposals; removal decided) |
| Cross-verse and automatic alignment | `cross_verse_links.py` 450 (N:M link groups, #117/#217), `alignment_null_decisions.py` 312 (#216), `alignment_window.py` 269 and `alignment_agreement.py` 245 (two-pass automatic alignment, #219), `alignment_gap_checks.py` 182 and `alignment_gaps.py` 113 (possible omission/addition, #220), `cross_verse_proposals.py` 273, `cross_verse_ai_proposals.py` 351 |
| Language QA | `language_qa.py` 578, `language_qa_jobs.py` 1243 (the background pass), `language_qa_drawn.py` 91 (the reviewer's threshold), `language_qa_learned.py` 142, `language_qa_scope.py` 125, `language_qa_benchmark.py` 923; `language_packs/` (`loader.py` 749, `registry.py`, `lexicon.py`, `indic_qa_adapter.py` 784, `indic_qa_tamil.py` 262, `reference_text.py`, `related_words.py`) |
| Stages 4 to 8 | `passage_semantic_repository.py` 5070, `passage_semantic_runtime.py` 1364, `passage_semantic_models.py` 1171, `source_semantic_inventory.py` 779, `target_semantic_inventory.py` 392, `semantic_location.py` 853, `meaning_analysis.py` 560, `qa_audit.py` 822, `analysis_jobs.py` 724 |
| Stage 9A review | `qa_review.py` 412, `review_policy.py`, `qa_target_hash.py` |
| Stage 9B correction | `correction_eligibility.py` 570, `correction_wording.py` 694, `correction_application.py` 306, `correction_application_recovery.py` 232, `correction_affected_analysis.py` 269, `correction_verification.py` 1036 |
| Stage 3 semantic mapping (removal decided) | `semantic_mapping.py` 867, `semantic_mapping_bridge.py` 319, `semantic_mapping_service.py`, `semantic_review_policy.py` 164 (the validation queue on top of it was removed in #100, the corpus-discovery generator in #101) |
| AI (optional, online) | `ai_client.py` 911, `triage.py` 620, `triage_prompts.py` 220 |
| Connectors | `paratext_connector.py`, `paratext_notes.py` 420, `logos_connector.py` 281, `navigation.py` 446 |
| Storage and durability | `workbench_repository.py` 1162, `workspace_repository.py` 489, `transaction_journal.py` 177 |
| Reporting | `qa_report.py` 828, `reporting.py` 203, `analytics.py`, `metrics.py` |
| Print preview (#532) | `print_typst.py` (the stored book as a Typst document; parses no USFM); beside `tc_ai_bridge/`: `print_preview_service.py` (the eight `printPreview.*` methods, fonts), `print_preview_jobs.py` (one preview at a time, the newest wins), `print_preview_main.py` (the helper, the only importer of `typst`), `print_templates/` (page styles, with a `NOTICE.md`) |
| Versification | `versification.py` 333 (imports the vendored Greek Room library directly) |

Greek Room adapters live in `engine/greek_room_engine/adapters/`. There are three vendored
upstream trees: `engine/vendor/greekroom-usfm/` (run as a separate executable),
`engine/vendor/greekroom-versification/` (imported as a library) and `engine/vendor/indic-qa/`
(indic-qa's checker core, imported in-process; see §3.1). Each has a `NOTICE.md`.

## 7. Adapter boundary and the QaFinding model

Bridge never imports Greek Room's internal modules directly. Every engine gets a thin
`CheckAdapter` subclass that normalizes native output into `QaFinding[]`
(`engine/greek_room_engine/models/finding.py`, mirrored in `src/lib/types/finding.ts`), fails
soft via `is_available()` when the upstream package is missing, and pins an exact upstream
commit. `WildebeestAdapter` degrades to a mock on Python 3.13 (see CLAUDE.md). Finding ids are
a stable sha1 of chapter, verse, engine, check type and disambiguator, so review decisions
survive re-running checks.

## 8. Explicit non-goals

- No automatic file modification outside Stage 9B's human-confirmed apply.
- No neural retraining; "human approvals become corpus evidence" means local statistics.
- No dependency on an AI API for core QA; Greek Room checks and the Stage 4 to 8 pipeline
  run with zero connectivity.
- Paratext Scripture writes and automatic linked QA closure are approved
  extensions (DECISIONS 2026-11-02, #423). The connector supports body-text writes;
  see PARATEXT_HOST_ACCEPTANCE_CHECKLIST.md for closure evidence and remaining
  region/recovery work. Other additional Scripture writers need a decision. No
  server or login on a translator's runtime path.

## 9. Where the direction is recorded

This is the repository's one doc map; `CLAUDE.md`, `DEVELOPER_GUIDE.md` and
`TEAM_ARCHITECTURE.md` point here rather than keeping their own lists.

| Doc | Covers |
|---|---|
| `SOFTWARE_REQUIREMENTS_SPECIFICATION.md` | Normative current-product requirements: scope, functional behavior, data and safety rules, quality attributes, interfaces, acceptance, and traceability. |
| `DEVELOPER_GUIDE.md` | Roadmap: what was planned per phase and what actually shipped, plus dependencies, AI triage and the finding context menu. |
| `DEVELOPER_SETUP.md` | How to get engine, frontend and desktop app running on Windows, and how to build the installer. |
| `WINDOWS_RELEASE_SECURITY.md` | Windows signing prerequisites, Defender release gates, exact-artifact checksums, Microsoft detection review, and clean-Windows installed acceptance. |
| `BUILD_LOG.md` | The session record: the investigation behind every decision and gotcha, appended as work lands. |
| `DECISIONS.md` | Five lines per decision, newest first, with what each one rules out. |
| `INVARIANTS.md` | The rules the pipeline may not break: token identity (§20), the Unicode span contract (§21) and comparison invariant (§21a), embeddings policy (§31), the hard constraints (§39) and continuity rules (§44.8). Cited by section number from engine code. |
| `passage-aware-semantic-alignment.md` | The requirements spec those invariants come from: passage awareness, the semantic/lexical split, coverage accounting, meaning states. |
| `IMPORTS.md` | Import pipeline: supported inputs, normalized project schema, duplicate safety, provenance, and the tN/tW materialization boundary. |
| `ALIGNMENT.md` | Manual word alignment and the Bridge-private cross-verse link store: protocol, persistence, completion states. |
| `Greek_Room_Findings.md` | Upstream Greek Room module map: what the `greekroom` PyPI package ships as of 0.1.5, what must still be vendored, the Windows and import bugs reproduced in each module, and drift from Bridge's pinned vendor trees. Point-in-time (verified 2026-09-15). |
| `TEAM_ARCHITECTURE.md` | Direction for #44 to #47. Its §3 to §5 describe shipped code (the workbench and workspace databases, identity and roles); §6 to §8 are the hub design, reviewed in the note below. |
| `HUB_ARCHITECTURE_REVIEW_2026-10-15.md` | The architecture review SRS §14 requires before `FUTURE-002`/`FUTURE-003` (#227): which tables sync and which never do, how a project is linked across devices, conflict semantics for links and batches, where `authorize()` runs on the hub, packaging and the hub machine, the acceptance restated as tests, and the order #79 → #80 → #81. |
| `QA_TEST_MATRIX.md` | The release gate: what is tested, how, and the current pass state per row. |
| `PARATEXT_WRITE_CONTRACT.md` | #424/#425: the native-note parity inventory (what the connector can and cannot do with a Project Note, which Scripture regions it writes, what stays review-only), the ownership of the text between Bridge's copy and Paratext's, and the recovery contract for every interrupted or refused write, revert, resolve and external closure. |
| `PARATEXT_HOST_ACCEPTANCE_CHECKLIST.md` | The real-Paratext walk for the notes round trip, automatic closure and the reviewer-confirmed Scripture write (#423, #436): disposable project, connector 0.9.0, what to expect at each step, where to record the result. NOT RUN until someone with Paratext records it. |
| `LANGUAGE_QA_PLAN.md` | Offline Language QA (#169): scope, coverage, the layered-rules phase table. `LANGUAGE_QA_BENCHMARK.md` holds the per-rule precision and recall against the IRV review reports and how to run them; `LANGUAGE_QA_HOUSESTYLE.md` is house style as project data (entries, scopes, the learner's thresholds, export ledger); `LANGUAGE_QA_PACKS.md` is the three tiers (core, `indic` rule kinds, data-only packs), the `index.json` registry, where packs live at runtime, and how to add a language with no code; `LANGUAGE_QA_RULE_PACK.md` is the rule-pack schema (the bundled `ta-irv` pack, examples-as-tests, narrowing-only project overrides, inline sign-off); `LANGUAGE_QA_TAMIL_SPECIFICATION.md` maps the 56-item Tamil proofreading framework to pack ids, status and owner; `LANGUAGE_QA_REVIEW_FIXES_ACCEPTANCE.md` holds the desktop cases for A52–A55; `TAMIL_UI_STRINGS.md` is every Tamil string on screen with its English, screen and source, for native review, generated by `scripts/export_tamil_ui_strings.py` and kept current by a test (#235). |
| `SIMPLIFICATION_AUDIT_2026-09.md` | What is slowing the codebase down, ranked, with the decisions taken. Point-in-time (2026-09-16). |
| `USER_MANUAL.md` | What the app does, screen by screen, for translators and checkers. |
| `RELEASE_*.md` | Release notes, one per version. |
| `archive/` | Point-in-time records kept for citation: acceptance runs, review prompts, spikes, the Beta 15 handoff, the font-support plan. |
