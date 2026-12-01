# Bridge stabilization QA matrix

This is the release gate for the current import → check → review → export
workflow. A feature is not considered release-ready merely because its unit
tests pass; the relevant source, frozen-sidecar, and desktop rows must pass.
Use [`FULL_APP_MANUAL_QA_CHECKLIST.md`](FULL_APP_MANUAL_QA_CHECKLIST.md) as the
categorized, checkbox-based procedure for a new installed-app manual run.

Status values: **PASS**, **FAIL**, **BLOCKED**, or **NOT RUN**.

## Automated and packaged checks

| ID | Area | Scenario | Level | Status |
|---|---|---|---|---|
| A01 | Backend | Complete Python suite | Source | PASS — **1014 passed, 0 failed** on Windows/Python 3.12.10 (2026-09-08, after the Stage 9B meaning-failure eligibility repair). Previously 319 passed on Windows/Python 3.12.4 with real Wildebeest 0.9.2, real uroman 1.3.1.1, vendored Smart Edit Distance, and the full Stage 3 semantic source database. Includes adaptive structural passage expansion, expanded-cache reuse, byte-identical USFM preservation, conservative Basic/Advanced mapping policy, generated IRVTam validation mappings and the human validation audit safeguards (the validation queue was removed in #100 once its review was complete), Milestone 3B.3 structured/background AI review, resumable AI batches, Milestone 3A resource/import, project management, and Milestone 3B.4 Paratext handoff/recheck lifecycle tests |
| A02 | Frontend | Svelte/TypeScript diagnostics | Source | PASS — 0 errors, 0 warnings |
| A03 | Frontend | Production Vite build | Source | PASS — existing chunk-size warning |
| A04 | Desktop | Rust tests and compilation | Source | PASS — release and test profiles compile; `cargo test` 9 passed (2026-09-16, #103), covering the Beta 7 interactive-timeout guard and the sidecar shutdown's forced process-tree kill (both the live-process and already-exited results, since the shutdown log line distinguishes them). The passage-semantic wire enum/offset tests went with `passage_semantic_wire.rs` in #103 |
| A05 | Packaging | Build both target-suffixed sidecars | Frozen | PASS — rebuilt for Beta 14; the `dist`, Tauri staging, and release-staged copies are byte-identical |
| A06 | USFM | Non-Latin duplicate/missing-verse job | Frozen | PASS — the real standalone checker found both conditions in the packaged Odia fixture |
| A07 | Protocol | Sidecar remains responsive during a background job | Frozen | PASS — status polling completed the background job while lightweight requests remained responsive |
| A08 | Security | Settings never serialize plaintext secrets | Source | PASS — regression suite |
| A09 | Alignment | Manual protocol, conflicts, history, restart and USFM round trip | Source | PASS |
| A10 | Versification | Detect/orgRef/backVersificationMap against real schema data | Source | RETIRED (#102, 2026-09-16) — the three protocol methods had no Tauri command and were removed; the library they wrapped (`versification.py`) stays, imported by the Stage 4 runtime, and A12's module-level tests still cover it |
| A11 | Versification | Same three protocol methods from a real frozen bridge-engine.exe | Frozen | RETIRED (#102) — the frozen smoke no longer calls them; the frozen build still imports `versification.py` through `project.open` |
| A12 | Versification | Edge cases: merges, splits, unknown books, verse bridges/segments | Source | PASS — 11 tests against real vendored data |
| A13 | Versification | Concurrent callers: correctness and a GIL-contention regression guard | Source | PASS — a fresh-process test verifies concurrent first-load correctness against real schema data; a deterministic instrumented test verifies the expensive matcher is serialized (`max_active == 1`) without using a machine-dependent deadline |
| A14 | Names/Transliteration | Whole-book spelling-consistency check against real uroman + vendored Smart Edit Distance | Source | PASS — 15 tests; real Muhammad/Mohamed and Titus/Tituss cases, a real Tamil vowel-sign inconsistency through full verse sentences, a false-positive exclusion (church/churches), and a bigram-blocking performance regression guard |
| A15 | Names/Transliteration | Same check from a real frozen bridge-engine.exe; `engine.info` answers in under 2 s without building uroman, and names reports `state: loaded` after the check (#242) | Frozen | PASS — real Uroman and vendored Smart Edit Distance loaded, and the planted Titus/Tituss inconsistency was found through `verse.runChecks`; timing and `state` asserted by `smoke_sidecars.py` |
| A16 | Alignment statistics | Corpus co-occurrence/probability/PMI/SED-boost against real completed alignments and a real multi-book collection | Source | PASS — 7 tests; completed-only filtering, hand-verified PMI/probability math, multi-book aggregation with lazy-sibling skipping, protocol-level summary/forVerse calls, cache invalidation on newly-completing a verse, a real (no-mock) Uroman+SED case, and a 2,000-completed-verse performance measurement (well under a second) |
| A17 | Alignment statistics | Same protocol methods from a real frozen bridge-engine.exe | Frozen | PASS — summary/forVerse returned the expected completed-alignment joint count and probability |
| A18 | AI alignment proposals | `alignment.aiPropose`/`alignment.aiApplyProposal` against real `compile_link_proposal`/`apply_proposal` logic, fake HTTP transport (no live API key) | Source | PASS — 4 tests; missing-API-key error, an accepted link compiled into a new group with the existing protected group surviving untouched, real AI-usage-totals accumulation confirmed (`settings.record_ai_usage` was dead code before this phase), a cross-link between two different established groups correctly rejected as a conflict rather than silently merged, and apply saving through the normal identity-checked pipeline |
| A19 | AI alignment proposals | Same protocol methods from a real frozen bridge-engine.exe | Frozen | PASS — packaged dispatch/imports execute and return the expected clean missing-API-key error without a live external call |
| A20 | Resource materialization | translationWordsLinks resource-level `{kt,names,other}/groups/<book>/<term>.json` index (the shape `knowledge_base.py`'s TWL reader actually reads) | Source | PASS — 3 tests; real Titus TWL data produces the correct real file layout, is idempotent, and `TranslationHelpsKnowledgeBase.twl_occurrences()` reads real materialized data end to end through a full import → verse.runChecks flow, not just "the files got written" |
| A21 | Resource materialization | translationAcademy bundling + `knowledge_base.py`'s TA-reading fix | Source | PASS — 4 tests against a real, freshly-downloaded 2.2MB/728-file `git.door43.org/unfoldingWord/en_ta` v90 tag (not a synthetic fixture): confirms the real nested-directory article shape (`checking/accuracy-check/{title.md,01.md}`), a real article read with the correct human-readable title (not the raw "01" filename stem), a graceful empty result for an unknown slug, and all 13 hardcoded `global_checking_evidence()` identifiers resolving against real content |
| A22 | AI explain | `ai.explain` (wires `prepare_verse_review`) against real materialized tN/tW/TA evidence, fake HTTP transport (no live API key) | Source | RETIRED (#105, 2026-09-16) — `ai.explain` had no UI caller and was a thinner duplicate of `ai.review`; removed. The selection-gate tests that drove `prepare_verse_review` through it now drive it through `ai.review.start` (`tests/ai/test_ai_review_protocol.py`) |
| A23 | AI explain | Same protocol method from a real frozen bridge-engine.exe | Frozen | RETIRED (#105) — the frozen smoke no longer calls it. `knowledge_base.py` is imported at module level by `bridge_service.py`, so the frozen `ping` already proves that bundle |
| A24 | Paratext/Logos connectors | `paratext.getState/setReference`, `logos.getState/setReference` protocol wiring — no companion Paratext plugin instance or Logos installation available on this machine | Source | PASS — 4 protocol-level tests plus 4 direct `LogosConnectorClient`↔real `logos_bridge.ps1` integration tests (real subprocess, real `-STA` PowerShell, real newline-delimited JSON exchange, a real "not installed" COM error round-tripping cleanly) — see paratext_plugin/README.md and engine/logos_connector/README.md for what remains genuinely unverified against live Paratext/Logos |
| A25 | Paratext/Logos connectors | Same protocol methods from a real frozen bridge-engine.exe | Frozen | PASS — Paratext returns the expected clean companion-unavailable response; the packaged Logos PowerShell bridge launches and cleanly reports unavailable COM integration |
| A26 | Paratext companion plugin | `paratext_plugin/AiBridgeConnectorPlugin.cs` (connector 0.8.0), installed by `paratext_install.py` | Build + live | PASS (2026-10-26) — connector 0.8.0 installed into Paratext 9.5.110.1 and loaded: `get_state` listed 14 projects; on NTB, with IRVTam active, `create_note` by id, `list_notes`, `add_comment` and `resolve_note` all worked and the thread (`565d540e`, PSA 1:1) appeared in `Notes_Yesu Selva Benz.xml` with `Date` equal to the plugin's `created`. Paratext writes the resolve as Status `deleted`. BUILD_LOG 2026-10-26 (#358 g) |
| A27 | Original-language resources | Exact pinned UHB v3.0.0/UGNT v0.34 packs, all 66 books, metadata and artifact hashes, golden Hebrew/Greek tokens, Qere/Ketiv, occurrence and verse-bridge behavior | Source + Frozen | PASS — 42 focused Milestone 3A tests and the 211-test full suite, including anchored provenance-tampering rejection, 39 UHB + 27 UGNT pack loads, and exact totals of 31,103 verses/443,131 tokens; rebuilt frozen worker imported raw Titus and returned the pinned UGNT provenance plus all 17 Titus 1:1 source tokens |
| A28 | AI provider compatibility | Model/provider explicitly rejects optional `reasoning.effort` | Source | PASS — retries exactly once without `reasoning`, records `provider-default`, and does not retry unrelated or invalid-value HTTP 400 responses |
| A29 | Automatic tN/tW AI review | Strict structured contract, exact target-token occurrence resolution, evidence gate, Advanced proposal-only behavior, Basic safe application, persisted current evaluation, cancellation/retry, compact whole-book status, human-selection protection, and contradictory Nothing-to-Select prevention | Source | PASS — fake-transport runs use real materialized Titus tN/tW/TA data; exact quoted target text is recovered only when unique, while ambiguous pass/NTS output remains pending; no live API call. **Real provider (#469, 2026-11-05):** Hindi IRV GEN 1, 31 verses, 281 checks, three fresh imports — 0.24.4 / gpt-5.6 $12.53 on the OpenAI dashboard (Bridge estimate $10.58, 40 min); main 9aae7e7 / gpt-5.6 $10.18 (one 240 s timeout on 1:30, Retry recovered it); main / gpt-5.6-terra $5.40, same verdict as the baseline on 276/281, every difference pass→review. A Hindi translator judged the 37 disagreements (2026-11-06): 33 acceptable in every run, terra wrong 1 / uniquely right 1 of 281, gpt-5.6 wrong 1–2; the pass→review changes came from the semantic-mapping state (two 240 s mapping timeouts on gpt-5.6, #480), not the model. Terra recommended as the review default (#479); the mapping and gap-fill calls are outside Bridge's cost line (#476) and two price-table values are wrong (#475). See BUILD_LOG 2026-11-06 |
| A30 | First-open review responsiveness | Hold the translation-help preparation lock, then issue the desktop request order `verse.runChecks(greekroom)` → `checks.status` → `check.listForVerse` | Source + Frozen | PASS — deterministic source regression failed at 2.0s before the fix and now stays below 0.25s; frozen Beta 13 smoke also completes the live check, list and status sequence within the five-second interactive bound |
| A31 | Edited-verse AI lifecycle | Current AI review → Scripture edit → stale/no cached evaluation → verse AI rerun → current | Source + Frontend | PASS — backend lifecycle regression passes; UI compiles cleanly with an explicit stale warning and one-click **Run AI review again** action |
| A32 | AI review navigation state | Switch verse, chapter, and project after verse/chapter/book AI jobs; distinguish active background work from reference-specific progress, completion, and errors | Frontend | PASS — 4 focused scope regressions cover exact verse, chapter, project and active-state behavior; Svelte diagnostics are clean and Translation Helps keeps a stable loading surface |
| A33 | Local development startup | Compile the desktop frontend, start an isolated local preview, and request its index and application bundle | Source + Desktop | PASS — `npm run test:dev-start` verifies the same deterministic build-and-preview path used by `npm run tauri dev`; live WebView DOM inspection confirms the app mount is populated instead of blank |
| A34 | Issue resolution and Paratext handoff | Persist a resolution, reject target text outside the verse, queue/retry offline without duplicate XML threads, send once only for a matching confirmed live project, and refuse a wrong active project | Source + Manual | PASS — automated connector/resolution regressions pass, including the installed v0.7.4 companion's `project_notes` capability name; a live Paratext Project Note send and sent-state persistence after Bridge restart were manually confirmed |
| A35 | Paratext QA proposals (#427) | `tc_ai_bridge/paratext_proposals.py`: Original / Suggested / Reason / Location / metadata parsed from `[AI-QA …]` notes across all 16 categories; literal vs alternatives vs instruction vs deletion vs insertion vs no-change vs structural; legacy `sug:` / `Changed to`; unreadable notes diagnosed, never raised; Tamil combining marks verbatim; stable proposal ids | Source | PASS (2026-11-02) — 57 unit tests `tests/project_io/test_paratext_proposals.py`, synthetic notes only, plus the wire shape (`proposals` counts on summaries, `proposalItems` on full threads) in `tests/service/test_paratext_notes_panel_protocol.py`. Not run against a real project's notes files |
| A36 | Paratext notes panel writes (#426) | `paratext.createNote` (standalone note on a verse, optional unique selection, footer, outbox, linked-project destination), reply / resolve on any thread with no Bridge record (`kind: note`), `pending` on `paratext.notesForVerse` (queued, refused, sent-but-not-read-back), context-menu command and composer drafts | Source | PASS (2026-11-02) — 6 protocol tests against the connector 0.8.0 stand-in and a synthetic Paratext folder; 5 Vitest cases in `ParatextNotesPanel.test.ts`. Real Paratext round trip (create in Bridge → see in Paratext → reply there → refresh here) NOT RUN: no Paratext on the development machine used |
| A37 | Paratext QA review queue (#428, #431, #432, #433, #434) | Workbench v12 `paratext_review_decisions` / `paratext_review_state`; `paratextReview.*` RPCs: Scripture-ordered queue with filters, exact locate (once, on text-element boundaries, by the note's context, never across markup or into a note), apply through `edit_verse` with read-back verification, rejected / manual with comment and observed text, deferred, thread completion, checked revert, formula-safe CSV, escaped HTML session report with atomic write and latest-report recovery | Source | PASS (2026-11-02) — 11 protocol tests `tests/service/test_paratext_review_queue_protocol.py`; 7 Vitest cases `ParatextReviewQueue.test.ts`; workbench/hub/roles suites 149 passed. Desktop layout at 1366×768 NOT RUN |
| A38 | Paratext decided policy (DECISIONS 2026-11-02, Benz): Scripture write, automatic closure, attribution | Connector 0.9.0 `put_verse_text` (one exact verse replacement under the chapter lock, read back) queued after a verified Bridge apply, final refusal never retried blind, older connector keeps it queued; a verified Paratext resolve closes the linked issue resolution / note link once with the external actor, Bridge-origin resolves recorded as "resolved in Bridge"; every note write names the Bridge user | Source | PASS (2026-11-02) — 6 protocol tests `tests/service/test_paratext_decided_policy_protocol.py` against the stand-in; plugin source checked for exactly one `PutUSFM` after which the chapter is read back. **Connector 0.9.0 has not been compiled or run against Paratext**; `docs/PARATEXT_HOST_ACCEPTANCE_CHECKLIST.md` is NOT RUN (Benz) |
| A42 | Paratext regions and marker rename (#429, #430) | Footnote / cross-reference proposals applied inside the note through the verse writer, never in the body; heading proposals through the journalled heading writer (`apply_heading_edit`, `headingEdit` journal label) and reverted the same way; introduction applied in Paratext only with its read-back as the verification; allowlisted marker rename written in Paratext with Bridge's heading tag following, others refused; a region write waits for connector 0.10.0 (`text_regions`) | Source | PASS (2026-11-03) — 6 protocol tests `tests/service/test_paratext_review_regions_protocol.py` against the 0.10.0 stand-in. **Connector 0.10.0 not compiled anywhere yet**; host walk sections E–F NOT RUN |
| A43 | Two-sided revert and interrupted-edit reconciliation (#431) | Revert reverses the Paratext write with the exact reverse (a deletion by the window around the gap) and comments on the thread; interrupted applies classified verified / notApplied / conflict; notApplied returns to the queue, conflict blocks until decided manually; an unreconciled apply blocks a new apply on the verse | Source | PASS (2026-11-03) — 4 protocol tests in `tests/service/test_paratext_review_recovery_protocol.py`; `reverse_write` / `classify_apply` unit checks there |
| A44 | Project-wide review queue (#432) | Scope over the collection's books from the notes index (lazy sibling never materialized), starting book, explicit wraparound, sibling decisions peeked read-only, OPEN_BOOK refusal, state per linked project across a book switch and a restart, stale drafts dropped | Source + Frontend | PASS (2026-11-03) — 3 protocol tests `tests/service/test_paratext_review_scope_protocol.py`; 4 Vitest cases `ParatextReviewQueueScope.test.ts`. 1366×768 desktop layout NOT RUN |
| A45 | Resolution gate, pending resolves, reports and evidence (#433, #434) | Resolve refused until every current proposal is terminal (reloaded, a new proposal blocks), saved resolve retried without Scripture, reports listed with interrupted generations cleared, chosen destination, cumulative vs session, browser open through `open_path`, CSV/HTML naming Bridge user, Paratext actor, verification, resolution origin | Source + Frontend | PASS (2026-11-03) — 2 protocol tests in `test_paratext_review_recovery_protocol.py`; Vitest cases in `ParatextReviewQueueScope.test.ts`; `open_path` compiled, `cargo test` 18 |
| A46 | External closure under repeated delivery (#425) | One closure per link and one `resolved_from_paratext` event across repeated file delivery and re-reads; Bridge-origin kept when the echo returns; an unseen or unrelated thread closes nothing; two threads on one record close it once | Source | PASS (2026-11-03) — 4 protocol tests `tests/service/test_paratext_closure_recovery_protocol.py`. Two-device (hub) run NOT RUN |
| A39 | Paratext threads for findings and correction proposals (#433) | `paratext.queueRecord`: card lines + reviewer note, attributed, idempotent per record+note; link on read-back; a verified Paratext resolve closes the link only (no finding decision invented); `links` on `notesForVerse` threads; finding menu and correction panel entry points | Source | PASS (2026-11-02) — 3 protocol tests `tests/service/test_paratext_record_threads_protocol.py`; Vitest cases in `ParatextNotesPanel.test.ts` and the VerseList menu list. Real host NOT RUN |
| A35 | Automatic issue-resolution lifecycle | Edit a verse with a saved issue, invalidate any prior pass, automatically recheck, resolve on grounded pass/not-applicable, reflag on problem, retain uncertainty/failure for human review, persist evidence and append-only audit | Source + Frontend + Manual | PASS — 9 focused resolution regressions include refusal to auto-close an ungrounded/low-confidence pass and explicit human acceptance of an Advanced AI proposal; local manual acceptance confirmed rationale/evidence/confidence, retryable cancellation, restart persistence, safe pending-human-review behavior and explicit Apply |
| A36 | Project QA report | `report.generate/status/get/cancel/export` over a real check job's finding snapshot, lazy/missing siblings, tN/tW selection provenance (Bridge AI / human / translationCore), Ignore decisions, alignment-invalid marks, cached USFM findings, CSV/TSV export | Source | PASS — 11 tests in `tests/service/test_qa_report.py`; a raw `python main.py` stdio smoke of the same methods against a throwaway project |
| A37 | Project QA report UI | Book list progress, book/category/fixed-by/result/severity/text filters, stat tiles, chart legends, table columns, CSV export through the save dialog, cancelled dialog, print for PDF, generation progress/cancel, empty/error states, verse navigation, paging | Frontend | PASS — 19 Vitest tests (`reportStats.test.ts`, `ProjectReportScreen.test.ts`); svelte-check 0/0 |
| A38 | Finding context menu | Verse editor: **Accept finding** (applies a proposed correction through `applySuggestedFindingFix` then files the accept, or files the accept alone when nothing was proposed) and **Ignore**, by right-click and by keyboard; a correction that cannot be applied is not accepted instead. QA review queue: right-click/Shift+F10 row actions via `applyCorrectionProposal`/`decideFinding`. Decisions routed through the same `decideLocalFinding`/`decideFinding` the panels use | Frontend | PASS — 16 Vitest tests across `FindingContextMenu.test.ts` (3), `VerseList.test.ts` (10, including the exact two-item menu, both Accept branches, a stale correction refusing to accept, Ignore clearing the underline, Shift+F10, the Menu key, arrow navigation, and the no-finding case), `QaFindingList.test.ts` (1), `AlignmentQaMode.test.ts` (1) and `accessibility.test.ts` (1 — the fix-applying Accept reachable with no pointer); svelte-check 0/0. Escape/outside-click dismissal and viewport clamping are unit-tested in `FindingContextMenu.test.ts` but jsdom does not lay out — near-edge positioning needs M37 |
| A39 | World-language Unicode semantic comparison | NFC/NFD canonical equivalence; grapheme/mark preservation across Tamil, Devanagari, Malayalam, Telugu, Bengali, Kannada, Gujarati, Gurmukhi, Odia, Sinhala, Hebrew, Arabic, Greek, Vietnamese, Latin, Thai, Khmer, Myanmar and Lao; punctuation/format controls; Tamil Stage 7 polarity → Stage 8 → Stage 9B.4; cache invalidation; raw-Scripture and code-point-span safety | Source | PASS — 175 focused semantic/cache/correction tests; 1069 full Python/Greek Room tests; 310 frontend tests; Svelte 0/0; production build; Cargo check; and 12 Rust tests. |

| A40 | AI cross-verse link proposals (#146) | `alignment.crossVerse.aiPropose` through a fake `ai_transport`: the model is handed opaque S*/T* handles and never Bridge's positional ids; an invented id raises rather than being dropped; a same-verse pair is discarded; agreement with the corpus scorer sets `autoLinkable` and carries both evidence kinds; a 99-confidence uncorroborated pick never becomes auto-linkable; two links onto one target keep only the first; proposing writes nothing (byte-compared); no key returns a structured `unavailable`; corpus proposals survive an empty model reply; an empty menu spends no request; `origin: "ai-auto"` lands on the append-only `change_log` | Source | PASS — 12 tests in `tests/alignment/test_cross_verse_ai_proposals.py`. **No live API call**: every test injects a transport. |
| A41 | AI cross-verse suggestions UI (#146) | Nothing sent until the reviewer clicks; an agreed pair is linked with `origin: "ai-auto"` and reported; an uncorroborated pick shows "AI only" and links nothing; the model's own reason is shown; corpus suggestions survive an empty model reply; the batch stops at the first refused link; no API key hides the AI button and leaves the offline pass working; an unavailable provider is reported, not thrown | Frontend | PASS — 8 Vitest tests in `CrossVerseAlignmentModal.test.ts`; svelte-check 0/0. jsdom does not lay out — the real window is M-row work. |
| A42 | Offline Language QA foundation (#169) | Automatic open/import/edit checks; Tamil characters and detection ambiguity; bounded worker/pages; content-hash reuse; exact bridges/spans; stale-result isolation; pause/recovery/error/limit states; UTF-8-safe diagnostics; separate panel | Source + Frontend + Frozen | PASS — 35 focused engine and 6 panel tests; full engine 1,313 / frontend 480; Svelte 0/0 and production build. Source/frozen 401-verse protocol benchmarks pass. Standard whole-sidecar smoke blocked by pre-existing version mismatch #170. Installed visual acceptance found and fixed the idle 15-second rescan loop and a pause/resume restart on the same kind of unconditional reschedule; retested on the rebuilt sidecars 2026-09-22 — confirmed clean (no restart loop, pause/resume preserves state, 15s+ idle wait stays completed). Grammar and other publication gates remain planned in `LANGUAGE_QA_PLAN.md`. |
| A43 | LQA-2, whole-Bible wordlist audit (item 49, #169) | Rare word flagged only when also a near-duplicate of a far more common word (rarity or similarity alone never flag); pulli presence/absence as an ordinary edit-distance-1 case; limitation-producing verses excluded from word-counting; a truncated book scan skips the audit rather than risk a false rare/common read; finding id survives its anchor occurrence moving elsewhere in the book | Source | PASS — 44 focused engine tests (9 new). Full engine suite 1111 passed / 1 skipped. Synthetic performance check only (20,000-word vocabulary in ~0.25s); **no real, previously-reviewed Tamil book was available in this environment to calibrate the rarity/frequency constants' false-positive rate** — they are an unvalidated starting point mirrored from the existing `alignment.inconsistent_rendering` precedent, not a calibrated default. No frontend or frozen-build changes in this slice. |
| A44 | LQA-2 Part B1, வல்லினம் மிகுதல் after அந்த/இந்த/எந்த (item 3, #169) | One closed-class rule only, maintainer-specified: demonstrative + a following க/ச/த/ப-initial word needs the matching linking consonant; every stated abstention (already-correct form, punctuation/other boundary, verse/USFM boundary, near-miss token, அது/இது/எது non-generalization) verified against the maintainer's own examples | Source + Desktop | PASS — 23 new focused engine tests, directly against every example supplied (6 flagged, 6 not-flagged, plus boundary/exact-match/non-generalization cases). Focused Language QA suite 44 -> 67. Full engine suite 1134 passed / 1 skipped. `RULE_VERSION` bumped to `language-qa-2` (informational only). Installed desktop acceptance 2026-09-22 against a 10-verse controlled test project (`vallinam-test`, Philippians): all 4 consonant classes flagged with exact expected wording/span/severity, all 6 negative cases (correct forms, non-trigger, punctuation) produced zero false positives, no Scripture auto-edit, survives verse navigation/pause/resume/15s+ idle wait. No frontend or frozen-build changes in this slice; general sandhi (accusative -ஐ, dative -க்கு, compounds, participles, குற்றியலுகரம், noun+noun joining) is explicitly not covered. |
| A45 | LQA-2 termbase v1, explicit exact-match deprecated-form consistency (items 20-21/50, #169) | Preferred/allowed forms clean; explicit deprecated form flagged (`terminology.deprecated-form`, high severity, distinct from wordlist audit's low-confidence tier); unlisted/unknown forms never called wrong; only `status=="approved"` entries are ever authoritative (provisional/imported and pre-existing no-status payloads inert); multi-word phrase matching; raw span vs. NFC comparison; deterministic finding id and conflict resolution; per-chapter cache invalidated by termbase change, not just by chapter edit; storage round-trip and restart persistence via a real `TranslationCoreProject`; no-termbase and malformed-loader graceful degradation | Source + Desktop | PASS — 26 new focused engine tests (`test_terminology.py`): 10 pure-function, 5 storage/persistence, 8 `LanguageQaManager` integration, 1 real-project end-to-end. Full engine suite 1160 passed / 1 skipped (up from 1134). Synthetic performance check only (300 concepts / 602 rejected forms against 30,000 generated verses, 0.048 ms/verse) — **no real Tamil termbase or reviewed book available to measure an actual false-positive rate**. No SQL schema migration (`WORKBENCH_SCHEMA_VERSION` unchanged at 3; payload-only `schemaVersion` 1->2). Backend/storage/domain only — no frontend, no curation UI, no frozen-build changes in this slice. Installed desktop acceptance 2026-09-22 against the real `vallinam-test` project (seeded one termbase entry via `record_terminology_rule`, edited one verse through Bridge's own editor): deprecated form flagged with exact expected wording/span/severity, cleared the instant the verse was corrected, coexisted cleanly with Part B1's unrelated findings, no Scripture auto-edit. |
| A46 | LQA-2 termbase v2, inline double-underline + right-click suggest/edit/ignore (#169) | `terminology.deprecated-form` spans render with a distinct double-underline mark (`.m-term`) in the verse editor; right-click offers `Use "<preferred>"` (omitted, not disabled, when no preferred form is recorded)/`Edit`/`Ignore`; Ignore and Use both durably record a decision via the existing `verse.decide`; a decided finding does not reappear on the next scan pass; a decision on one occurrence never suppresses another in the same verse; decision changes invalidate the per-chapter cache the same way termbase changes do; inline decoration works without the reviewer opening the Language QA side panel | Source + Frontend | PASS — 10 new backend tests (`test_terminology.py`, 26 -> 36), full engine suite 1170 passed / 1 skipped (up from 1160). 7 new frontend tests (Vitest, 480 -> 487) plus 1 existing test updated for the deliberate collapsed-state fetch change. `npm run check` 0 errors/warnings, `npm run build` clean (pre-existing large-chunk notice only). Synthetic performance only (5,000 decided findings, 4.1 ms/pass) — no real termbase/review-history scale available to measure against. Backend/frontend only, no frozen-build changes in this slice. Desktop retest 2026-09-23 found two more real bugs — a stale "accepted" record silently suppressing a reintroduced occurrence, and "Ignore" never actually taking effect because nothing invalidated Language QA when a decision (as opposed to an edit) was recorded — both fixed (`3dd074a`, and the `decide_verse`/`VerseList.svelte` fix below). A third 2026-09-23 report ("not getting the double underline on the new verse") investigated and confirmed NOT a code defect — two new passing regression tests (`7ed01e9`) proved the ignore-then-edit-elsewhere sequence works correctly; the real cause was the live project's termbase being empty after a reimport (no seed rule present, confirmed via direct DB inspection), not a pipeline bug. Reseeded the rule directly, maintainer reopened the project, and confirmed all three test verses correctly show the double underline with the panel count updating 4 -> 7. Filed #171 for the underlying gap (no UI/signal for an empty termbase). Desktop acceptance for the core double-underline/suggest/edit/ignore mechanics is now fully confirmed working end to end. |
| A47 | Minimal termbase curation UI: add a rule from Settings, no script required (#171) | A new "Terminology" Settings pane lists existing rules and adds one (concept id + comma-separated preferred/rejected renderings) through two new RPC methods (`terminology.list`/`terminology.record`) wrapping the already-tested `tc_project.py` storage API; both methods fail cleanly with `project_error` when no project is open; a rule added this way is picked up by the very next Language QA scan pass with no script and no app restart; validation errors (missing concept id, no renderings at all) surface in the pane rather than failing silently | Source + Frontend | PASS — 6 new backend dispatcher-level tests (`test_terminology.py`, 37 -> 43), full engine suite 1391 passed / 1 skipped (up from 1385). 6 new frontend tests (`SettingsModal.test.ts`, 9 -> 15), full Vitest suite 493 passed (up from 488). `npm run check` 0 errors/warnings, `npm run build` clean (pre-existing large-chunk notice only). No schema change — storage already existed and was already tested (A45). Deliberately does not expose edit/delete, `allowedAlternatives`, `category`, `sourceLemma`, `strong`, `note`, or `status` through this RPC surface — same scope discipline as termbase v1. First desktop retest 2026-09-23 found a real bug: `terminology.record` wrote the rule but never invalidated Language QA (same class as the earlier `decide_verse` gap), so a rule added through the pane sat invisible until an unrelated edit happened to trigger a fresh scan — fixed with a new book-wide `LanguageQaManager.invalidate_all()`; the test written for this exact scenario had passed by a race condition (recorded the rule before the initial post-open scan had settled) and was rewritten to be deterministic. Full engine suite reran clean (1391 passed / 1 skipped). Fix additionally verified directly against the frozen binary and the real `vallinam-test` project before the second desktop retest (a `terminology.record` call followed by polling picked up a fresh occurrence with zero manual steps). Second desktop retest 2026-09-23 confirmed clean: added a rule through the pane, it took effect immediately with no script and no app restart; "Use" applied the preferred form and re-checked the verse correctly; a previously-ignored occurrence (from #169's earlier testing) correctly stayed suppressed while a fresh one at a different verse was flagged. Desktop acceptance complete. |
| A48 | LQA-2 Part B2, வல்லினம் மிகுதல் after அப்படி/இப்படி/எப்படி (#169) | Second closed-class trigger set for the same B1 rule, maintainer-specified: அப்படி/இப்படி/எப்படி + a following க/ச/த/ப-initial word needs the matching linking consonant; every stated abstention (already-linked form, look-alike suffixed word like அப்படித்தான், punctuation/USFM boundary, trigger at end of verse) verified against the maintainer's own examples; B1's own behavior unaffected | Source + Desktop | PASS — 45 new focused engine tests, directly against every example supplied (12 flagged, 12 not-flagged, plus non-trigger-initial/punctuation/look-alike-suffix/end-of-verse/USFM/NFD/stable-identity/no-mutation/B1-B2-coexistence/B1-regression cases). Full engine suite 1436 passed / 1 skipped (up from 1391) — the delta is exactly the 45 new tests. `RULE_VERSION` bumped to `language-qa-3` (informational only). Implementation is one line (`VALLINAM_TRIGGERS` extended) — every abstention case turned out to already be covered by B1's existing exact-match mechanism, no new logic. No frontend or frozen-build changes in this slice. Desktop acceptance 2026-09-23 confirmed against the real `vallinam-test` project: all three triggers flagged positively against a live consonant class each (அப்படி/க, அப்படி/த, அப்படி/ப, அப்படி and இப்படி/ச, எப்படி/க, எப்படி/ப) with exact expected wording; both negative cases confirmed clean (அப்படித்தான் look-alike, அப்படி, punctuation boundary, எப்படி முடியும் non-trigger-initial); multiple findings in one verse coexist correctly; B1's own findings unaffected. Desktop acceptance complete. |
| A49 | Extend inline highlight + suggest/edit/ignore to வல்லினம் (#173) | Termbase v2's double-underline + Use/Edit/Ignore mechanism, deliberately scoped to `terminology.deprecated-form` only when built (A46), extended to `tamil.vallinam-missing` (B1/B2): a `tamil.vallinam-missing` finding now carries a structured `suggestedReplacement` (the whole corrected span, not just message text); an "ignored" decision on this rule suppresses it on the next scan pass (previously no suppression existed for it at all); a new yellow-highlight `.m-vallinam` mark, distinct from every border-only mark including termbase's double underline; the inline context menu plumbing (renamed off termbase-specific naming) is confirmed rule-agnostic, not just assumed | Source + Frontend | PASS — 10 new/extended backend tests: existing B1/B2 flagged-form tests gained a `suggestedReplacement` assertion each; new tests for the `None` default on other rules, ignore-suppression on the next scan, one-occurrence-doesn't-suppress-another, and a real-dispatcher `verse.decide` end-to-end check. Full engine suite 1440 passed / 1 skipped (up from 1436). 3 new frontend tests (`.m-vallinam` mark, `applyLanguageQaSuggestedFix` explicitly proven rule-agnostic). Full Vitest suite 495 passed (up from 493). `npm run check` 0 errors/warnings, `npm run build` clean. `RULE_VERSION` bumped to `language-qa-4` (informational only). Cache invalidation needed no change — `decisions_version` was already project-wide, not terminology-scoped, confirmed by tracing its construction before writing code. First desktop retest found a real bug: `LanguageQaPanel.svelte`'s own inline-store filter had a second, separately-maintained copy of the terminology-only rule check that dropped every வல்லினம் finding before `buildSegments` ever saw one — fixed by exporting `INLINE_LANGUAGE_QA_MARKS` from `highlight.ts` as the one source of truth (`b72b75f`). Second desktop retest 2026-09-23 confirmed clean: yellow highlight appeared correctly across every வல்லினம் occurrence in the test verses, "Ignore" correctly cleared one occurrence with the expected toast, no false highlights elsewhere. Desktop acceptance complete. |
| A50 | LQA-2 Part B3, வல்லினம் மிகுதல் after explicit dative -க்கு (#169) | Third closed-class trigger set for the same B1/B2 rule, maintainer-specified after web-research corroboration (Tamil Virtual Academy, Tamil Wikipedia, cross-checked against an independent 8th-standard grammar textbook chapter): எனக்கு/உங்களுக்கு/தேவனுக்கு (explicit fourth-case/நான்காம் வேற்றுமை விரி surface forms) + a following க/ச/த/ப-initial word needs the matching linking consonant; ships as an allowlist of verified surface forms, not a `-க்கு` suffix rule, per the maintainer's explicit morphological-safety guard; genitive -உடைய and எல்லா explicitly excluded (different, unconfirmed/opposite-direction grammar); every stated abstention (already-linked form, look-alike suffixed word like எனக்குள்/தேவனுக்குரிய, punctuation/USFM boundary, trigger at end of verse, non-trigger initial) verified; B1/B2's own behavior unaffected | Source | PASS (desktop pending) — 45 new focused engine tests, directly mirroring B1/B2's own structure (12 flagged across every trigger x initial combination, 3 tied to the maintainer's literal Philippians fixtures and their verse references, 12 correct-forms, plus non-trigger-initial/punctuation/look-alike-suffix/end-of-verse/USFM/NFD/stable-identity/no-mutation/B1-B2-B3-coexistence/B1-B2-regression cases). `test_language_qa.py` alone: 161 passed, up from 116 — the delta is exactly the 45 new tests. Full engine suite (serial, ~19 minutes): 1491 passed, 0 failed, 0 skipped. `RULE_VERSION` bumped to `language-qa-5` (informational only). Implementation is again additive-only (`VALLINAM_TRIGGERS` gained 3 words) — no new mechanism. No frontend changes needed: `INLINE_LANGUAGE_QA_MARKS` keys on `finding.rule`, not trigger word, so B3 findings get the existing yellow highlight/suggest/edit/ignore/panel listing automatically (confirmed by reading the mechanism, not assumed). Three of the maintainer's own earlier Philippians Round 2 QA review dispositions (php 1:29, 4:15 "Rejected"; 1:12 "Fixed") are exact instances of this rule — the maintainer explicitly flagged those dispositions as review outcomes, not linguistic ground truth, and B3's fixture tests re-derive the correct forms independently. Desktop acceptance not yet run. |
| A51 | LQA-2 Part B4, வல்லினம் மிகுதல் after explicit accusative -ஐ (#169) | Fourth closed-class trigger set for the same B1/B2/B3 rule: என்னை/உங்களை/அவனை/அதை/எதை (explicit second-case/accusative surface forms) + a following க/ச/த/ப-initial word needs the matching linking consonant; allowlist of verified pronoun forms, not a suffix rule (ordinary nouns/participles ending in ஐ are explicitly excluded — need a morphological analyzer Bridge doesn't have); every stated abstention (already-linked form, look-alike suffixed word like என்னைவிட/அவனைப்போல, punctuation/USFM boundary, trigger at end of verse, non-trigger initial) verified; B1/B2/B3's own behavior unaffected | Source | PASS (desktop pending) — 63 new focused engine tests (20 flagged across every trigger x initial combination, 1 tied to the real, independently-verified php 2:28 text `அவனை சீக்கிரமாக`, 20 correct-forms, plus non-trigger-initial/punctuation/look-alike-suffix/end-of-verse/USFM/NFD/stable-identity/no-mutation/B1-B2-B3-B4-coexistence/B1-B2-B3-regression cases). `test_language_qa.py` alone: 224 passed, up from 161 — the delta is exactly the 63 new tests. Full engine suite (serial, ~19 minutes): 1554 passed, 0 failed, 0 skipped, up from 1491. `RULE_VERSION` bumped to `language-qa-6` (informational only). Implementation is again additive-only (`VALLINAM_TRIGGERS` gained 5 words) — no new mechanism. No frontend changes needed, same reasoning as B3/A50. During candidate research, one external citation error was found and corrected (a source page cited for the accusative example was wrong; a corrected URL from the maintainer verified the underlying grammar claim), and an external "Psalms corpus" archive (`D:\GPT Lab\...`) could not be verified (inaccessible path, wrong book) and was explicitly not used — B4 is grounded only in the independently-verified real php 2:28 occurrence. Desktop acceptance not yet run. |
| A52 | Inline Language QA marks cover the whole book, past the panel's first 100 findings (#169 review, defect 1) | A book with more than 100 Language QA findings still gets the double-underline / yellow வல்லினம் mark and the right-click menu on every inline finding in the chapter on screen, not only the ones on the panel's first page. The panel still pages. Inline rules are one engine constant, `INLINE_RULES`, parity-tested against `INLINE_LANGUAGE_QA_MARKS` | Source | PASS (desktop pending). Engine: `languageQa.inline(chapter="3")` returns all 60 of chapter 3's inline findings in a 360-finding book, while `status(0, 100)` still pages; whole-book mode returns inline rules only; class-map parity; the RPC is project-guarded and validates `chapter`. Frontend: `languageQaInline.test.ts` (150 findings → `buildSegments` marks the last verse; late answers for another chapter or project are discarded; a failed poll keeps the marks), and `LanguageQaPanel.test.ts` asserts that paging never writes the store. Desktop check still to run: open a book with more than 100 findings, go to a late chapter, confirm the marks. |
| A53 | Footnoted and cross-referenced verses are scanned by Language QA (#169 review, defects 2 and 4) | A verse with `\f … \f*` / `\x … \x*` is checked on its visible text (notes lifted exactly as `parseVerseNotes` does): வல்லினம், termbase and character rules fire before and after the note, with raw offsets (`originalText == verse[start:end]`). Right-click Use on a mark after a footnote applies the fix at the raw position and leaves the note byte-identical. An unbalanced `\f`, note markup outside a note, a stray backslash or unclosed word attributes skip the verse with a named reason. A candidate crossing lifted markup is dropped and counted | Source | PASS (desktop pending). Engine: footnote-before/after, doubled-space-inside-note, unbalanced-`\f`, unliftable-markup, crossing-drop and manager-level raw-offset tests; a verse with no markup is unchanged (same ids and offsets). Frontend: `VerseList.test.ts` right-click Use after a footnote equals the manual raw splice (fails on the previous code); `verseEditor.test.ts`; a shared note-lifting table in `usfmNotes.test.ts` and `test_language_qa.py`. Read-only run on the local IRV Philemon import: all 8 noted verses checked, every span exact. Desktop check still to run: a footnoted verse shows its mark, and Use applies there. |
| A54 | `\wj` (and other character-marker) verses are scanned by Language QA (#169 review, defect 2) | Character markers (`\wj`, `\add`, `\nd`, `\qt`, `\w` with attributes, nested `\+…`, milestones) are lifted and their content scanned. B2/B3/B4 inside `\wj` are found, e.g. `\wj அவனை கொன்றார்கள்` → `அவனைக் கொன்றார்கள்`, with raw offsets, and a `\wj` word counts toward the wordlist at raw offsets. An unbalanced `\wj` skips the verse with `Unbalanced \wj: …; verse not checked.` | Source | PASS (desktop pending). Engine: the three B2/B3/B4 inline-USFM tests now assert the finding and its raw span (they used to assert omission); a `\wj` doubled space is found at its raw offset; `\w`/`\zaln` attribute lifting; wordlist raw-offset and unbalanced-exclusion tests. |
| A55 | Language QA decisions are excluded from the review-progress rollup (#169 review, defect 3) | Use or Ignore on a Language QA mark records the decision (with its `issue`: source, rule, ruleVersion, originalText, suggestedReplacement, message, start, end) and still suppresses on the next scan ("ignored") or does not ("accepted"). It never adds a finding row, and never changes progress totals, a verse's reviewed state or the dashboard's cached rollup. Greek Room and other decisions still count exactly as before | Source | PASS (desktop pending). Engine: through the real dispatcher, the rollup after accept+ignore equals the rollup before (this test fails without the fix); payload `issue.rule` is recorded; suppression holds; Greek Room regression with no issue, an empty issue and another source; a non-object issue is refused. Frontend: the exact `issue` is sent on Use (`verseEditor.test.ts`) and on Ignore (`VerseList.test.ts`). Desktop check still to run: ignore a vallinam mark, and the project dashboard's reviewed or approved counts do not move. |
| A56 | Layered-rules Phase 1.1–1.2: every Language QA finding carries layer/category/confidence/suggestions/ruleId/packVersion, and marks are styled per category (#169) | Every finding (scan rules, termbase, wordlist) has the full shape, with `rule`/`suggestedReplacement` kept as aliases. The engine's `inline` flag alone decides what is drawn. Each category has its own style, distinguishable without colour: typo red wavy / amber dotted, sandhi green dashed, punctuation and spacing grey thin, unicode hatched, termbase purple double. Where marks overlap, the higher severity (then category order) supplies the one Language QA style | Source | PASS (desktop pending). Engine: shape test per producer, metadata registry, category and type parity with the frontend. Frontend: class for each of 11 category/confidence/layer cases; overlap priority in both orders; tie-break order; other sources' classes kept. Desktop check still to run: the green dashed underline replaces #173's yellow வல்லினம் highlight. |
| A57 | Layered-rules Phase 1.3: Language QA menu with ranked suggestions, Edit-in-place, false positive; no click waits on the engine (#169) | Right-click shows up to five `Use "…"` items with rationale tooltips, Edit… (the verse opens with the flagged span selected, correct past astral-plane characters), Ignore this occurrence, and Mark as false positive (hidden, listed under False positives). Use applies the chosen suggestion and records its rank. Every action closes the menu and changes the screen before the engine answers, and rolls back if recording or saving fails | Source | PASS (desktop pending). Frontend VerseList tests: 0/1/5+ suggestions; the second suggestion used and its rank recorded; the verse changes before `verse.edit` resolves; rollback on a failed save; a false positive restored on a failed decision; Edit… selection past `𝔸`. Engine: false positives hidden and listed; decisions apply to every rule. Ignore scoped to a word or rule waits for Phase 6. Desktop check still to run. |
| A58 | Layered-rules Phase 1.4: Language QA decision history (#169) | `languageQa.history` returns every decision on a finding or verse, oldest first, from the append-only change_log: verdict, chosen suggestion, time, revision. It is shown lazily under each panel finding and from the verse menu's "Language QA history…" | Source | PASS (desktop pending). Engine: order, chosen suggestion and rank, revisions 1/2/3, Greek Room decisions excluded, validation, project guard. Frontend: the panel history loads only when asked, behind a placeholder; the verse menu opens the history dialog. |
| A59 | Layered-rules Phase 1.5: an ignore expires when the rule changes (#169) | An ignored or false-positive decision recorded under a different pack version or rule revision is not re-applied: the finding returns flagged previouslyIgnored and is listed under Re-check. Deciding again under the current version suppresses it again. A decision with no version still suppresses | Source | PASS (desktop pending). Engine: `decision_effect` over 12 cases; pack-version and rule-revision expiry through the real dispatcher; the recheck view and count; re-deciding. Frontend: the panel's Re-check list is paged by the engine. |
| A60 | Layered-rules Phase 1.6: the Settings pane never silently replaces a termbase rule (#169) | Adding a rule for an existing concept writes nothing and asks "Replace it?"; only Replace overwrites | Source | PASS (desktop pending). Engine: conflict returned and nothing written; `overwrite: true` replaces; a non-boolean `overwrite` is refused. Frontend: Keep existing and Replace flows. |
| A61 | Layered-rules Phase 2: Language QA accuracy benchmark against the IRV review reports (#169) | `scripts/language_qa_benchmark.py` scans every reviewed book with the app's own Language QA and reports per-rule precision (strict, lenient) and per-bucket recall. All AI proposals are positives; contradictions and human verdicts are "maybe" (maintainer decision). `--gate` fails an inline rule below 0.90 strict precision, or a drop of more than 2 points against the committed baseline. It is a local gate: the corpus is not in the repository | Source (local) | **Gate FAILS on the baseline, as designed to report**: `tamil.vallinam-missing`, the only inline rule, is at 37.9% strict precision; 77 of its 193 false positives fall on confirmed house forms. That is the input to Phase 3. Harness: 9 tests on a synthetic book and report. Labelled fixtures: 489 checks in CI. |
| A62 | Layered-rules Phase 2: performance contract, foreground latency during a scan, click budget, one status channel (#169) | While a pass runs, pinned to 2 cores, the RPCs Language QA owns or runs beside keep a p95 under 50 ms (ping, verse.get, a Language QA verse.decide, languageQa.status, languageQa.inline). A Language QA menu action changes the screen in under 100 ms with the engine silent. Language QA has one status poll: 500 ms while active, 10 s when idle, nudged by local actions. The panel does not poll | Source + CI | PASS for the gated set: p95 16.6 / 3.4 / 0.3 / 0.4 / 0.5 ms; CI step added. Click-budget test passes. Channel and panel tests pass. **Not met, and not Language QA:** another verse.decide (85 ms), verse.edit (412 ms) and project.open (174 ms) exceed 50 ms with or without a scan (profiled: SQLite connection per query, fsync per commit); App's 800 ms navigation poll stays awake when idle. Both reported in BUILD_LOG. |
| A63 | Layered-rules Phase 3: Tamil rules load from the bundled `ta-irv` rule pack and self-test (#169) | The pack loads once per process in under 200 ms. Every rule's examples run through the real `scan_text` at load, and a failing example refuses the pack. Schema errors (unknown keys, bad regex, a raw match outside the integrity layer) are refused. The frozen `bridge-engine.exe` bundles the pack and finds a வல்லினம் finding | Source + Frozen | PASS. 41 tests in `test_language_pack.py`. Pack load 162 ms, once per process, lock-guarded. A status poll never triggers it: the first gate run caught `languageQa.status` at 82 ms p95 from a duplicate load, and after the fix it is 0.34 ms. Frozen smoke (scratch build of `bridge-engine.spec`): `project.open` and a completed pass report `rulePack: ta-irv@1.0.0`, flag `அந்த காகம்` → `அந்தக் காகம்`, and abstain on the house form `அந்த தேசத்தில்`. |
| A64 | Layered-rules Phase 3: B1–B4 migrated to four vallinam shape rules plus wrong-consonant, with corpus abstains; decisions carry over (#169) | Findings keep `rule: tamil.vallinam-missing` and their ids (`legacyId`), so earlier decisions still match. Because `ruleVersion` changed, an existing ignore comes back once as `previouslyIgnored`. House forms, root nouns (படை, கிழக்கு), clitics and names in -க்கு abstain | Source (local benchmark) | PASS. Across the four rules: 989 findings and 507 strict true positives (51.3%), against 311 and 118 (37.9%) before. Demonstrative false positives on house forms fell from 77 to 13. Sandhi recall is 28.3%, up from 6.8%. A fresh ignore is no longer misread as expired (legacy `ruleVersion` parsing fixed). |
| A65 | Layered-rules Phase 3: inline sign-off below the 90% floor (#169) | All வல்லினம் rules are inline on the maintainer's recorded sign-off. `--gate` holds a signed-off rule to within 2 points of its sign-off precision, still requires 90% of any unsigned inline rule, and fails a sign-off that records no precision | Source (local) | PASS. `language_qa_benchmark.py --gate` passes, with sign-offs of 41.2% / 15.4% / 55.0% / 49.8% (demonstrative / manner / accusative / dative). Wrong-consonant has no benchmark findings, so nothing is measured. The gate logic is covered by `test_gate_fails_an_imprecise_inline_rule_and_a_precision_drop`. |
| A66 | Layered-rules Phase 3: project overrides only narrow (#169) | `.apps/translationCoreAI/language-packs/ta-irv/overrides.json` can disable a rule, take it off inline, or add abstains. Enabling, inlining, or changing a pattern or fix is refused and listed in coverage notes; the rest still applies. An override changes the pack fingerprint, which is in the per-chapter cache key | Source | PASS (desktop pending). Loader and manager tests: narrowing applied; widening refused and listed in `limitations`; an unknown rule refused; the fingerprint changes; the next pass honours the override file. Malformed override abstains are refused by the code but have no dedicated test. |
| A67 | Layered-rules Phase 4.1: Language QA is a check-job stage whose results persist (#169) | "Run whole book" and chapter activation run a "Language QA" stage. Its findings count in the progress rollup (an ignore lowers the open count; a decision alone never adds a row), appear in `checks.status`, and persist in the workbench (`language_qa_cache`, v4). Reopen rescans nothing, a decision rescans nothing, and a live edit rescans one verse. The job path and the live path produce the same findings | Source | PASS (desktop pending). 7 new engine tests. Psalms: 2.45 s cold (Phase 3: 2.2 s), 0.47 s on reopen, 70.5 MB peak. Two budget misses (per-chapter fsync; payload size) fixed before commit. Latency gate passes. |
| A68 | Layered-rules Phase 4.2: Language QA in the QA report, exception queue and publication gate (#169) | The report has a Language QA category, with its rule columns (ruleId, packVersion, layer, confidence, suggestions, houseStyleSuppressed) in CSV/TSV and in the HTML report. Open high/high findings block the advisory gate. More than 50 open medium findings add an advisory line and never block. High-severity or high-confidence open findings join the exception queue after AI high issues. The report, the queue and the gate share one reader, so they agree | Source | PASS (desktop pending). 5 engine tests. Queue ranking is verified by reading the code only; the HTML is unviewed. |
| A69 | Layered-rules Phase 4.3: one review surface for Language QA (#169) | The review panel's Language QA tab lists the selected verse's findings, panel-only ones included, with Use / Ignore / False positive. It uses the same `verse.decide` payload as the verse menu, and the screen changes before the engine answers. A span with Greek Room and Language QA findings offers a section per finding. Left/Right and Shift+F10 reach Language QA marks. A drawn mark keeps a verse from showing ✓ | Source | PASS (desktop pending). 1 engine test and 6 Vitest tests. Layout at 1366×768 is unverified (jsdom does not lay out). |
| A70 | Layered-rules Phase 4.4: collection QA runner (#169) | "Run QA on all N books" checks every book in turn with the ordinary check job, and never starts by itself. The editor's project is never switched. Each finished book is recorded in `qaRuns[]`, and an unchanged book is skipped on the next run, so a run resumes after a cancel or crash. Pause holds the next book; cancel keeps nothing half-written. A whole-collection stage runs once: termbase coverage and cross-book names. The app is read-only while a run is active | Source | PASS (desktop pending). 7 engine and 2 Vitest tests. Whole-Bible wall time is in BUILD_LOG. |
| A71 | Layered-rules Phase 4.5: export gate (#169) | Export consults one `publication_gate`: AI critical, Language QA high/high, and tN/tW needs-discussion. With blocking items open nothing is written until "Export anyway" is ticked, and the override is recorded as an `export.override` decision listing the open items | Source | PASS (desktop pending). 2 engine tests (both formats) and 1 Vitest test. |
| A72 | Layered-rules Phase 5: corpus lexicon, Tamil confusion-set distance, ranked suggestions (#169) | `lexicon.rare-near-common` flags a word rare in the book and the corpus that is one typist confusion away from common corpus words, with up to 5 ranked suggestions and their evidence. `lexicon.known-misspelling` applies the curated Round 2 / Pass 3 corrections. `tamil_distance` gives each confusion pair 0.5. The lexicon is never updated from decisions; the feedback report only lists them | Source (local benchmark) | PASS (desktop pending). 30 engine tests. Benchmark: rare-near-common 76 findings at 2.6%; known-misspelling 140 at 92.9%, which is not independent. Typo recall 20.9%, up from 8.9%. Psalms: no added wall time under the same load (3.19 s against 3.16 s); +15 MB RSS. |
| A73 | Layered-rules Phase 6.1: termbase v3 (#169) | A rule can list inflected forms, which match at high confidence, and can match its rejected renderings with a closed list of case and plural endings. Those matches are at medium confidence, and the suggestion carries the same ending (தேவனை → இறைவனை). Extra preferred renderings and allowed alternatives are ranked suggestions. Settings shows the v3 fields and edits a rule in place | Source | PASS (desktop pending). 6 new engine tests and 1 Vitest test. |
| A74 | Layered-rules Phase 6.3: scoped ignores as house style (#169) | Ignore ▸ this word in this book / in the project / this rule in this book / in the project records an explicit house-style entry, which hides matching findings on the next pass. A hidden finding shows as resolved with houseStyleSuppressed in the reports. Remove writes a new state and nothing is deleted. The v4→v5 rebuild keeps every decision | Source | PASS (desktop pending). Engine and Vitest tests; v4→v5 data-preservation test. |
| A75 | Layered-rules Phase 6.4: house-style learner (#169) | 3 ignores of one (rule, word) with no Use since learn a word-in-book entry at once, with its evidence and a "Learned … Undo" notice. Undo supersedes it and the pair is never re-learned. 2 books, or 20 decisions at 80% ignored, only propose. 3 Uses of one suggestion rank it first without adding any. `--housestyle` reports suppressions separately and exports reviewer-labelled negatives. Export/import keep provenance and mark entries imported until confirmed | Source | PASS (desktop pending). Boundary tests: 2 vs 3 ignores, 1 vs 2 books, 19 vs 20 decisions, 0.75 vs 0.80, a Use resetting the streak, a preference never adding. |
| A76 | Layered-rules Phase 6.2: name pack (#169) | Approved proper nouns (Settings, or suggested from the names check's majority spellings and approved one by one) abstain the வல்லினம் rules and raise `name.minority-spelling` on a rare near-spelling, suggesting the approved name | Source | PASS (desktop pending). 2 engine tests; Settings Vitest. |
| A77 | Layered-rules Phase 6.5: export ledger (#169) | Every export writes `<book>.language-qa-changes.csv`, listing each Language QA Use (chapter, verse, rule, original, replacement, time, user) and each export made over the gate | Source | PASS (desktop pending). 2 engine tests. |
| A78 | Layered-rules Phase 7: scope boundary (#169) | The open Language QA panel always shows what it checks (every engine category) and what it does not check (agreement, pronoun/number shifts, meaning, omissions/additions, textual basis, theology), in Tamil and English with the reason and the hand-off doc, whether or not there are findings | Source | PASS (desktop pending; Tamil strings pending native review). 1 engine test; 1 Vitest. |
| A79 | Human-label accuracy gate (#169, 2026-09-28) | `language_qa_benchmark.py --human-labels benchmark/human/2026-09-28/human_labels.jsonl --gate` scores each rule on the reviewer's labels; inline needs ≥ 0.90 on ≥ 20; no rule below `benchmark/human/baseline.json`; no confirmed finding lost | Source + CI | PASS. Runs in `ci.yml` (1.6 s); reproduces the reviewer's `summary.json` exactly on the unchanged pack. |
| A80 | `ta-irv@1.1.0` follows the review (#169) | Dative (incl. -ற்கு) and accusative drawn inline; no doubling flagged before தேவ-; a name does not block doubling; demonstrative house forms flagged; direction compounds (கிழக்குக் காற்று) in the panel; a pair across a `\q` line flagged on its first word; note-end spaces shown as low `usfm` markup items; repeated words not flagged | Source | PASS (desktop pending). Human precision: dative 100% (46/46), accusative 94.6% (35/37); every reviewer verdict is a pack example. |
| A81 | `ta-irv-lexicon@2` (#169) | Known misspellings drawn inline (43/43 confirmed); `rare-near-common` off by default; the reviewer's 21 correct words never flagged | Source | PASS (desktop pending). |
| A82 | Bundled house-style seed and the short-name guard (#169) | Settings → House style shows the seed name சேத்து as "bundled" with Remove; no ordinary word (காத்து, பத்து, சேர்த்து …) is offered as a misspelling of a short approved name | Source | PASS (desktop pending). Bible-wide `name.minority-spelling`: 0. |
| A83 | Round-2 human labels (#169, 2026-09-29) | The human gate reads every review round, gates inline on the combined figure and regression per round; a rule whose whole population is labelled may be inline (`population.json`, stale if the rule changes) | Source + CI | PASS. 818 labels over 2 rounds; dative 87/87, accusative 74/76. |
| A84 | Promoted rules drawn inline (#169) | Demonstrative, manner-adverb, direction, spacing.extra, known-split, dropped-tha and wrong-consonant findings are drawn inline in the verse; divine-name typo rules stay panel-only | Source | PASS (desktop pending). |
| A85 | Misspelling provenance (#169) | A human-confirmed misspelling is high confidence and inline; an AI-review pair is medium, panel-only and says it awaits confirmation; the four rejected pairs are never flagged | Source | PASS (desktop pending). |
| A86 | தான் and known splits (#169) | A bare `X தான்` after a case form offers `Xத் தான்` then `Xத்தான்`; `சு வரை` and `நே போ` offer the joined word; சீ, சோ, நோ, பை are never joined | Source | PASS (desktop pending). |
| A87 | One USFM parser for import (#91) | usfmtc 0.4.8 decides verse boundaries and headings; verse text is cut verbatim from the source; a `\v` that does not start its line is a verse; a numberless `\v` keeps its text with the verse before it and is reported; aligned USFM parses within the import timeout; the preview identifies books from the preamble and fully parses only the first | Source + Frozen + Desktop | PASS (source, frozen and desktop). Desktop 2026-10-01 after the merge (1dfa31c): imported the ESV (`Vachan-Copyright-Content/bibles/eng/esv`, 66 books) and opened Psalm 1 — verse 1 ("Blessed is the man", a `\q1  1` opening the old regex dropped) is present, "Book One" and "The Way of the Righteous and the Wicked" sit above verse 1 and no heading text trails any verse; the literal `\q1`/`\q2`/`
| A88 | Export writes into parser spans (#190) | An unedited project exports byte-identical to its source; a section heading between two verses survives export once, in place; a verse whose `\v` does not start its line has its edit written back; the export re-imports to the same verse texts and headings | Source + Frozen | PASS (source and frozen; desktop not run). `test_export_keeps_a_heading_between_verses_and_writes_back_a_mid_line_verse` plus two span tests in `test_usfm_parser.py`. Real data, unedited export vs source: ESV Psalms, ESV Job, IRV Luke, IRV Psalms all identical on the branch; on main before the fix Luke lost 285 lines (174 heading lines) and Job 14. Desktop still to run: export the ESV Psalms project and diff against `19PSAGSB.SFM`. |
| A89 | Redundant style reopen check (#203) | A character style closed and reopened with nothing between (`\wj*\wj `) is a USFM_REDUNDANT_MARKER finding with a one-click fix that merges the runs, keeping a space where the pair was glued to the previous word; back-to-back notes and `\w*\w ` are never flagged; applying the fixes through verse.edit clears them; `scripts/normalize_usfm_markup.py` reports and repairs source files, keeping encoding | Source | PASS (source; desktop not run). `tests/service/test_usfm_redundant_marker_check.py`, detector tests in `test_usfm_verse.py`, `test_normalize_usfm_markup_script.py`. Dry run on the local ESV: 2,707 pairs in 8 files; KJV and IRV: 0. Desktop still to run: open ESV Luke 4:27, see three findings, apply one, confirm "lepers in". |
| A90 | Tokeniser on the fragment reader (#91 1b) | `strip_usfm`/`whitespace_tokens`, the aligned exporter's masking and the names check's offsets all read through `usfm_verse.lift_verse`; tokens on both IRV fixtures are identical to the regex tokeniser they replaced; `Lord’s` is one token and `word\|attr` is `word`; aligned export round-trips; a names finding against `
| A91 | Display payload on the protocol (#91 2a) | `verse.get`, `chapter.verseData`, the `verse.edit` result and a correction application's `canonicalEdit` carry `display: {plain, notes, removed, styles, warnings}` from the fragment reader, in code points; `text` stays raw for the editor | Source + Frozen | PASS (source and frozen; no UI change yet). `tests/service/test_verse_display_payload.py`, `test_correction_case_c_production.py`; the frozen smoke asserts verse 2's `display.plain` and its `nd` style span. The reader starts using it in Phase 2b. |
| A92 | The reader stops parsing USFM (#91 2b) | The reader renders the engine's `display`: notes as buttons at their position, no literal `\it`/`\nd`/`\q1`, finding and Language QA underlines on the right word after a note; tN/tW selection counts use the visible text; a verse saved optimistically shows raw text until the engine answers, then its display; a correction application refreshes the display from its record | Source | PASS (source; desktop not run). `usfmNotes.parseVerseNotes` deleted; `verseDisplay.test.ts`, `VerseList.test.ts` (styling assertion flipped on purpose), `verseEditor.test.ts` display tests; fixtures are the engine's own output (`verseDisplayFixtures.ts`, generated). `npm run check` 0/0, Vitest 530 passed, `npm run build` clean. Desktop still to run: Philippians 1 clean with note buttons, a finding underline on the right word, edit a footnoted verse and watch the display refresh, apply a Language QA fix. |
| A93 | Passage index snapshot and overlay cache (#91 3a) | `UsfmPassageIndex` windows, segment texts and overlay structure markers over both IRV fixtures and three fixture-project shapes match `tests/fixtures/passage-windows-snapshot-v1.json` (recorded from the pre-Phase-3 regex code); `build_current_text_overlay` serves a second identical call from cache, a verse edit misses only the overlay level, a changed source misses both, a guard failure is never cached | Source | PASS (source; frozen in the commit). `test_passage_windows_snapshot.py`, `test_overlay_cache.py`; `tests/semantic` 312 s → 277 s with the cache on the unchanged regex code. The snapshot and its test were deleted in Phase 4 once 3b/3c landed with every boundary unchanged; the cache tests stay. |
| A96 | #91 closed: two USFM readers, no regex elsewhere (Phase 4) | The characterisation test and the passage-windows snapshot are gone; `export_aligned` finds or inserts `\usfm 3.0` through the parser's header offsets; the unused `usfm-js` frontend dependency is removed; CLAUDE.md gotcha 14, ARCHITECTURE, INVARIANTS and IMPORTS describe the final design | Source + Frozen | PASS (source and frozen). Export round-trip tests green; engine suite, `npm run check`/`test`/`build` and the frozen smoke in the commit. |
| A94 | Passage index on the parser (#91 3b) | `UsfmPassageIndex.from_text` reads verses and window boundaries from `usfm_parser` and verse text from the fragment reader; every window boundary over both IRV fixtures and the three fixture-project shapes is unchanged against the Phase 3a snapshot; the only text change is 150 Tamil Luke segments where the old regex deleted the space after a closing `\wj*`; both goldens pass by name | Source | PASS (source; frozen in the commit). Snapshot re-recorded in its own commit with the 150-verse reason; `test_semantic_mapping_stage3.py` (reads Luke through the index), runtime and cache tests green. |
| A97 | ml-irv step 1 rebased onto 0.13.0 | Pack registry and packs outside the exe (`--language-packs-dir`); whole-Bible Tamil Language QA byte-identical to `main` (2,618 findings) | Source + Frozen | PASS (source and frozen, 2026-10-07). Human gate, engine suite, frontend gate, cargo, frozen smoke. |
| A98 | indic-qa profile packs: pa, ml, hi, or | A project declared hin/mal/ory/pan reports indic-qa's findings with raw offsets. Verse-text parity with indic-qa itself (`measure_indic_qa.py`): GEN in all four languages, PSA in hi/or. A book's findings do not depend on books checked before it | Source + Frozen | PASS (source; frozen: `smoke_sidecars.py` requires the `hi-irv` finding). Desktop NOT RUN. Known: ml PSA reaches the 3,000-finding cap; `verse.edit` p95 is 404 ms during a Hindi pass (ungated). |
| A99 | Settings > Language QA pack | `languageQa.setPack` writes only `manifest.language_qa.pack`, is project-guarded, and refuses unknown packs; the panel names the pack | Source | PASS (dispatcher and Vitest). Desktop NOT RUN. |
| A100 | indic-qa human labels | Hindi final and Malayalam round-4 workbook verdicts imported onto Bridge's own findings (`benchmark/human/<code>/`); both gates pass in CI | Source | PASS (source). No indic-qa rule is inline yet; candidates are listed in BUILD_LOG 2026-10-07. |
| A101 | indic-qa re-vendored at `ab53636` | Checker and five profiles re-synced; the five `irv_state.json.gz` rebuilt from their recorded `irvFolder`. Every pack finding of a real pass (hi GEN/PSA/ACT, ml GEN, or GEN/PSA, pa GEN, ta GEN/MAT) is identical before and after; the three human gates' output is byte-identical | Source + Frozen | PASS (source). Frozen: see BUILD_LOG 2026-10-07 "indic-qa re-vendored at ab53636". |
| A102 | indic-qa findings drawn by default; Settings > Language QA threshold | `languageQa.inline` returns every enabled indic-qa finding with `drawn: true` while its reviewed `inline` stays false; a confidence floor and a measured-precision slider (from `rule_precision.json`) hide rules from the text but not the panel; a threshold change rescans nothing; the pack picker and house style moved to the new Language QA pane | Source + Desktop | PASS (source: dispatcher, `language_qa_drawn` unit tests, Vitest). Desktop NOT RUN. Latency gate ta and hi pass at 50 ms. |
| A103 | Learned fixes | A saved single-word edit is learned (`verse.edit` says so); the next pass offers the new word wherever the old one recurs in the book, drawn blue dotted; a multi-word edit learns nothing; typing it back retracts; Forget/Restore in the Review panel, the verse menu and the panel's Dictionary tab; an ignored learned finding stays hidden; Settings switch | Source + Desktop | PASS (source: dispatcher, pure and Vitest tests). Desktop NOT RUN. |
| A104 | Scoped Language QA corrections | Use in this chapter/book lists every place (before → after) and writes nothing until confirmed; each verse is one journalled `apply_scripture_edit` with a verseEdits record carrying the batch id; a verse changed since the check is skipped and named; Undo all restores every verse not edited since and keeps both batches; ignore across a scope writes no Scripture (house style at book scope); a heading finding or one without a replacement cannot be accepted | Source + Desktop | PASS (source: 9 dispatcher, 6 pure, 7 Vitest tests; `cargo test` timeout table). Desktop NOT RUN; book-wide timing on a long book NOT MEASURED. |
| A105 | Reviewer flags | A flag from a Language QA mark, the Review panel, a text selection (refused across a footnote) or the whole verse; ⚑ drawn after the flagged text, past lifted notes; popover Resolve/Reopen/Delete with rollback on refusal; Flags tab lists and navigates; the engine refuses a span that is not the verse's text; a one-word suggestion is learned; delete keeps every image | Source + Desktop | PASS (source: 4 dispatcher, 13 Vitest tests incl. a raw/plain offset round-trip over the engine's fixtures). Desktop NOT RUN (mouse selection in a real webview). |
| A106 | Project word list, Book words, IRV occurrences | Adding a word hides its spelling findings (not grammar leads) with no rescan; removing it brings them back; Book words lists IRV-only words by frequency with IRV/OV counts and marks added ones; tick by IRV frequency and add in bulk; a known-misspelling rule cannot be added (disabled with a reason); IRV occurrences with raw offsets, snippet and cap | Source + Desktop | PASS (source: 5 dispatcher, 5 Vitest tests). Desktop NOT RUN. |
| A107 | Reference Bible panel, OV occurrences, related words | A Tamil book shows the bundled 1957 OV with no folder set; a folder set in Settings (verses.tsv or USFM) replaces it and is cached in the app's data folder; a folder without Scripture is refused; the panel follows the selected verse and a click selects the verse; OV occurrences; related words built once in the background, turned off by the setting | Source + Desktop | PASS (source: 9 module, 5 dispatcher, 7 Vitest tests). Desktop NOT RUN. |
| A108 | Verse change history, Raw view | An edited verse shows ↺ with its edit count from `chapter.verseData`; the history lists each edit newest first with a visible-text diff, change-set and undo entries marked; restoring an earlier wording takes a second click and is an ordinary journalled edit; the Edits tab lists the book's edits by day; Raw view shows the stored string with marks on the same characters; marker warnings after a save are shown, never blocking | Source + Desktop | PASS (source: 3 dispatcher, 9 Vitest tests). Desktop NOT RUN. |
| A109 | Bookmarks, recent chapters, text size | ★ Bookmarks toggles the selected verse and lists the open collection's bookmarks and recent chapters, each navigating (switching book when needed); a chapter stayed on for 2 s joins the recent list (20, newest first, no repeats); both survive a restart (app-level settings, validated); A−/A+ step the verse text size over six sizes, kept per browser | Source + Desktop | PASS (source: 3 dispatcher, 5 Vitest tests). Desktop NOT RUN. |
| A110 | Kind legend, list scope, F8 / Shift+F8 | The legend shows each kind with its swatch and count (`categoryCounts`) and narrows the list to the kinds ticked; Verse / Chapter / Book scope; F8 / Shift+F8 walk the drawn marks in reading order, ring the mark, announce "Finding k of n", go on to the next or previous chapter, and do nothing while typing, editing or with a dialog open; Left/Right or a row click hands the ring back to the verse | Source + Desktop | PASS (source: 4 Vitest tests). Desktop NOT RUN. |
| A95 | Overlay skeleton on the parser (#91 3c) | `build_current_text_overlay` takes its source skeleton from `ParsedUsfm.headers`/`structure` with inline markers from the fragment reader; the Phase 3a snapshot is identical including structure markers and mismatches; a mid-line `` is a verse event and a mid-line `\c` a chapter; usfmtc's implicit paragraph after `\c` is not recorded; the runtime has no USFM regex left | Source | PASS (source; frozen in the commit). `test_overlay_skeleton.py`, snapshot, cache and runtime tests; both goldens by name. |
| A111 | Null alignment decisions (#216) | `alignment.null.set`/`.clear`: closed reasons per side; no row = unaligned; row + event + history without backup; a new reason keeps `previousReason`; a text edit invalidates a removed word's decision in the same transaction; a null closes the gap, `accounted` when every token has a home; tC status unchanged; survives restart | Source | PASS — 13 tests (`tests/alignment/test_alignment_null_decisions.py`, `tests/service/test_alignment_null_rpc.py`). Desktop not run. |
| A112 | One token one home; cross-verse N:M groups (#217) | `{sources, targets}` link writes one group (N×M rows, one history row); a drop onto a grouped word extends the group; a third verse or a duplicate is refused; unlink removes the whole group; a removed target invalidates the whole group; realign/null refuse a token with another home | Source | PASS — 8 tests (`tests/service/test_alignment_one_home.py`); existing cross-verse tests unchanged. Desktop not run. |
| A113 | Stage 6B/8 read groups and nulls (#218) | a link group is one N:M precedent; a GRAMMATICAL/IMPLICIT source decision turns NOT_LOCATED into COVERED_BY_RESTRUCTURING (AMBIGUOUS stays UNCERTAIN); a target decision gives GRAMMATICALLY_REQUIRED / EXPLICITATION_SUPPORTED; goldens unmoved | Source | PASS — 8 tests (`tests/semantic/test_null_and_group_evidence.py`); both golden tests pass unchanged. |
| A114 | Automatic window alignment, two-pass agreement (#219) | fake transport: a clean window is written with no click (tC group, 1:2 link group, null, ledger, `origin: "ai-auto"`); a one-pass edge is a suggestion; an unplaced word is reported and never forced; no key ⇒ no request; `apply: false` writes only the verdict; a reviewer's decision is kept; a re-run supersedes its own writes; revert skips reviewer-changed records; an invented handle fails with nothing written; a word that only bridges two separate pairs (1 Cor 7:2's καὶ) is split out and offered as grammatical instead of fusing them into one 3:2 group | Source | PASS — 28 tests (`tests/alignment/test_alignment_agreement.py`, `tests/service/test_auto_align_window.py`). **No real-provider run (#131): precision unmeasured.** |
| A115 | Possible omission/addition as verse findings (#220) | quiet before any pass; stable ids across checks; model note in the explanation; target finding underlines the word; a reviewer's null silences it; a decision on the finding is re-applied; an edit after the pass replaces the note; a reverted verse goes quiet | Source | PASS — 6 tests (`tests/service/test_alignment_gap_checks.py`). Desktop not run. |
| A116 | Chapter-wide automatic alignment job (#221) | windows of 3 overlapping by 1 cover every verse; the estimate is offline and counts windows and calls; a chapter job sends two requests per window and records every verse's verdict with its jobId; no key ⇒ nothing sent; cancel stops between requests and retry runs only what is left; a second job while one runs is refused; the frozen smoke runs the estimate and an offline pass | Source + Frozen | PASS — 6 tests (`tests/service/test_auto_align_jobs.py`); `scripts/smoke_sidecars.py` covers the frozen pair (see BUILD_LOG for the run). **No real-provider run (#131).** |
| A117 | Cross-Verse Alignment page: automatic alignment UI (#222) | Align automatically runs only on a click and is disabled with the reason without a key or for an unacceptable range; verdict strip per verse; the omission badge sits in its cell with the model's note; disputed suggestions show both votes and accept through the ordinary writers; Not missing ▸ Implicit writes `alignment.null.set`; Undo a verse calls revert; stored verdicts load on open; corpus suggestions moved inline; chapter toolbar shows the offline estimate before Start, progress with Cancel, and the result with Open review | Source | PASS — Vitest: 28 in `CrossVerseAlignmentModal.test.ts`, 7 in `autoAlign.test.ts`; the chapter toolbar became the Align with AI dialog on 2026-11-24 (22 in `AutoAlignDialog.test.ts`, 9 in `AutoAlignStrip.test.ts`, 13 in `autoAlignRun.test.ts`). **Desktop 1366×768 not run** (jsdom does not lay out). |
| A118 | Unknown words drawn (DECISIONS 2026-10-08) | `<code>.lex.unknown` (hi/ml/or/pa) and `indicqa.lex.unknown` (ta, IRV use < 5) are low/low, never inline, drawn by default and hidden by a medium confidence floor; suggestions carry kind and frequency, up to nine; a project word silences one; the book limit drops the least certain first; the Tamil layer defers only to a drawn overlap | Source + Desktop | PASS (source: 12 new tests, 3 changed expectations; human gates pass; latency gates pass). Desktop NOT RUN. |
| A119 | Checker settings, engine (DECISIONS 2026-10-08) | `languageQa.checkerSettings.get` describes the checker (contexts Bridge feeds, warnings with labels, suggestions, compounds, rules with last-pass counts, numbers, style once resident; ta: sandhi); `.set` validates first, writes every materialized book keeping other overrides, prunes defaults (file removed when empty), rebinds, and changes the findings; an indic-qa rule may be re-enabled, inline never; `occurrences` `match: text` | Source | PASS (source: 15 dispatcher, 13 module tests). Desktop: with the dialog (A121). |
| A120 | Word menu as in the indic-qa editor | A Language QA mark's menu heads with the word and what was found; up to nine suggestions, learned first, each with its kind and frequency shown and Chapter/Book buttons on its row; Add only where it silences the finding (same rule in the review panel); Ignore with Book/Project; Flag, Copy, Search in this book (any run of text), IRV/OV occurrences; related words arrive after it opens; a Greek Room mark adds Flag/Copy/Search; the mixed menu is flat (its scope items were dead in a flyout); an unmarked word offers Add/Copy/Search/occurrences/Flag | Source + Desktop | PASS (source: 17 new Vitest tests, 9 changed expectations; 624 passed). Desktop NOT RUN. |
| A121 | Checker settings dialog | Settings › Language QA shows a one-line checker summary (rules on, contexts checked, warnings on) and a Checker settings… button for a language with an indic-qa checker; the dialog is the web app's size (min(92vw, 40rem), top-anchored, scrolling body) with folding sections that start closed and stay as left (localStorage `bridge.checkerSettings.open.v1`): contexts, Sandhi leads (Tamil only), the pack's rules with their counts in this book, spelling style and numbers (profile packs), warnings, suggestions and compounds, project words; "Still being prepared" before a pass has loaded the checker; Save sends only the changed sections, written to every book of the collection, and a pass follows; Cancel/Esc/✕ send nothing; Tab stays inside | Source + Desktop | PASS (source: 15 new Vitest tests; 639 passed). Desktop NOT RUN. |
| A122 | Greek Room Unicode: a lone symbol, a whole word in another script, NFD on the mock (#204, #205; QA 05A GR-04, GR-16–18) | `@`/`#` alone or inside a token → `wildebeest.special_character` on the token (symbol set `@ # $ % & * + ~ _ \| ¦ § € £ ¥ ₪ ¢ ¤ ₨ ₹ µ`); a word whose letters are all in a script other than the language's (`ദൈവം` in `eng`, `called` in `ta`) → `wildebeest.foreign_script`; `ദൈവംcalled` stays `notable_token`; ordinary punctuation, `3:16`, `1/2`, quotes and a clean Tamil verse yield nothing; NFD `café` → `non_canonical` with the NFC suggestion on the real engine and the mock; with a lifted verse the two token checks map spans through `\wj`, footnote and `\zaln` markup and skip a `@` inside a footnote, without one they stand down on any marked-up verse | Source + Frozen | PASS — `greek_room_engine/tests/test_wildebeest_real.py` (14, real wildebeest-nlp 0.9.2), `test_wildebeest_mock.py` (9), `tests/service/test_greek_room_unicode_protocol.py` (4: the reporter's USFM imported, live `verse.runChecks` and chapter job); both Tamil IRV books (1,244 verses) produce no finding; the frozen `bridge-engine.exe` from this tree gives the same three findings over stdio and `smoke_sidecars.py` passes. The dispatcher does not pass the lifted verse yet (asked on #204), so on a styled or aligned verse the two token checks are silent until it does. Installed-app rows: QA 05A on the next build.; **Desktop PASS (installed 0.18.0 (575235b) at 1366x768, scratch profile, real CDP input, 2026-10-15 (#156, #175))**: `@`/`#` one `special_character` each at 10–11 with the U+ names; `ദൈവം` (eng) and `called` (tam) `foreign_script` with the stated wording; `ദൈവംcalled` `notable_token` only; NFD `café` `non_canonical` with the NFC suggestion; the `\wj`/footnote verse yields nothing (lifted verse not passed yet, #204). The punctuation-control verse has no Wildebeest finding but a names finding (`end`/`and`, #290). |
d Lord
d*,` gets a span | Source + Frozen | PASS (source and frozen; desktop not run). `test_usfm_tokens_characterisation.py` (frozen copy of the old regexes, 1,244 IRV verses identical; deleted in Phase 4 with the code it characterised), `test_aligned_usfm.py`, `test_names_check.py`, export round-trip. Desktop still to run: open a Tamil chapter, run checks, align a verse, export aligned USFM and re-import it. |
d` markers in the reader are expected until Phase 2 of #91. 20 tests in `tests/project_io/test_usfm_parser.py` and one deferred-book error test in `test_project_import.py`; full engine suite 4,670 passed / 0 failed. Corpus parity against the line regex over 443 distinct local files / 209,715 verses: identical tokens everywhere except the regex's own errors (263 lost verses, 6 invented ones). Frozen: rebuilt pair; the release-style `smoke_sidecars.py` (a hard gate since #130) passes end to end, including a heading and a mid-line `\v` parsed in the frozen exe. The smoke's optional `--import-source` 66-book gate measured 10.21 / 10.74 s against main's 9.77 / 9.36 s, ~+0.8 s cold from the parser; its default budget was raised 10 → 15 s on merge with that cause in the message (see BUILD_LOG #91). |
| A123 | AI review requests carry each fact once (#500) | Review: no `resource_provenance`, no `semantic_passage_mappings`, no local path or sha256 anywhere in the body; evidence items are kind/title/content and a check keeps something to cite; renderings grouped with a count; alignment groups are token ids; the stored review still has `resourceProvenance` with its paths and the full evidence item behind each citation; a grounded pass is still applied. Mapping: no `resource_provenance`. Gap-fill: each word list once. `aiReview.leanEvidence` and `countInInput` are off by default, refuse a non-boolean, and change only what they name | Source + Offline capture | PASS (source: `tests/ai/test_ai_review_payload.py` 9, `tests/service/test_ai_review_request_shape.py` 2; full suite 5,953 passed, 1 unrelated timing failure that passes alone). Offline capture on a copy of Hindi IRV GEN 1: input 3,432,666 → 1,890,950 characters, 1,405,578 with `leanEvidence`. **No paid run: no verdict compared.** Frozen: `smoke_sidecars.py` passed on the rebuilt pair; it sends no AI review request. |
| A124 | Several verses per review request (#502) | Default (1 verse, both options off) is the single-verse job and its requests are byte-identical to the pre-change capture (109 of 109 on GEN 1); a window never crosses a section heading and closes at 24 checks / 60,000 characters; one stored review per verse with its own fingerprint and `batch`, current afterwards; a second chapter run sends nothing; a failed window is retried at half size then verse by verse; a verse with an unacceptable row fails alone and Retry sends it alone; a verse edited while its window is in flight is discarded alone; chapter context is one identical block at the front of every request with no number in the instructions or schema; whole chapter sends a small chapter in one request; Settings shows 1 and every option off, saves the size as a number, locks for a non-admin; the AI tab names the verses reviewed together | Source + Offline capture + Desktop | PASS (source: `tests/ai/test_ai_review_windows.py` 13, `tests/service/test_ai_review_window_jobs.py` 7, Vitest 5 new; 1,263 passed). Offline capture, GEN 1 review input: 1,414,499 (1 verse) / 1,289,750 (4, caps as designed, 26 requests) / 990,502 (4, caps lifted, 10 requests) / 939,058 (whole chapter, 6 requests). **No paid run: verdict quality in a window, answer length limits, timeouts and the provider's cache are unknown. Desktop NOT RUN.** |
| A125 | Local translationWords rule, shadow mode only (#501) | The rule would pass a tW check only when its quote is aligned in the verse, the group holds no other source word and the aligned words are another check's selection for the term; a check's own selection never counts; invalidated and Nothing-to-Select records are not renderings; working it out changes no project file and creates no checkData; a failure is stored, never raised; `MODE` is `shadow` and no engine module but the two that store `localTwShadow` reads it; the record is stored by the single-verse and the window run and is in no request; every check is still sent | Source + Offline comparison | PASS (source: `tests/ai/test_local_tw_pass.py` 9 and assertions in the two service tests). Offline comparison on GEN 1 (121 tW checks): would pass 53 (terra copy) / 62 (gpt-5.6 copy) counting earlier verses only; AI passed the same words on 32 / 36, other words on 0 / 0, left 21 / 26 for review, all by Stage 3 mapping state. **Skipping the AI or recording a local pass is not built and needs a DECISIONS entry.** |

## Import workflows

| ID | Scenario | Expected result | Status |
|---|---|---|---|
| I01 | One `.usfm` file | One normalized tC-compatible book project | PASS |
| I02 | One `.sfm`/`.txt` Scripture file | Accepted after marker validation | PASS |
| I03 | Folder containing several books | All books discovered; one project per book | PASS |
| I04 | translationCore project folder | Existing alignments/check state preserved | PASS |
| I05 | `.tcore`/`.tstudio`/`.zip` archive | Safely extracted and imported | PASS — all three extensions |
| I06 | Paratext-style folder | Metadata and Scripture detected without modifying source | PASS |
| I07 | Unknown language | Searchable language/project/Bible form is required | PASS — required metadata protocol and ISO-639-3 UI source |
| I08 | Malformed markers/duplicate verses | Import/check failure is explicit, never false-clean | PASS |
| I09 | Path traversal in archive | Import rejected; nothing written outside destination | PASS |
| I10 | UTF-8 BOM and non-Latin Scripture | Text preserved exactly through normalization | PASS |
| I11 | Drag a file/folder from the OS onto the window (not the file picker) | Same inspect/preview/import flow as the picker | NOT RUN — `npm run check`/`npm run build` verify the code compiles; no real OS-level drag was exercised in a running Tauri window this session |
| I12 | Import the exact same source twice | Existing project is offered by default; no write without explicit separate-copy choice | PASS — protocol regression verifies exact fingerprint match, default rejection, and explicit suffixed copy |
| I13 | Same book/language/Bible with changed or unknown source | Possible overlap is shown for human review; no automatic merge or overwrite | PASS — deterministic registry classification coverage; desktop wording still needs manual acceptance |
| I14 | Move a registered project and locate it | Stable project identity is retained and the registry path is repaired | PASS — managed rename discovery and external locate regressions |
| I15 | Move a multi-book collection parent | Every sibling remains switchable through portable relative collection metadata | PASS — schema 2 move/reopen regression; schema 1 absolute paths remain readable |
| I16 | Inspect a large folder with hundreds of registered book projects | Registry discovery is not repeatedly hashed; request has bounded 180-second headroom | PASS — real 337-entry Project Home discovery measured 5.20s and a real 66-book folder inspection measured 1.58s after the fix; installed Beta 4 GUI retest NOT RUN |
| I17 | Multi-book source whose exact books are scattered across unrelated projects | Warn with exact coverage but allow a new collection; never treat the unrelated projects as one complete duplicate | PASS — registry and real `project.import` endpoint regressions |
| I18 | One existing collection exactly covers every incoming source book | Offer that collection and block the default import until separate-copy intent is explicit | PASS — registry and real `project.import` endpoint regressions |
| I19 | Same display name with different canonical book/content, or same book with different language/Bible metadata | Never classify by display name; metadata overlap remains non-blocking | PASS — canonical-book, content, language, Bible, whitespace, and case regressions |
| I20 | Exact source belongs only to a missing registered folder | Explain the missing match, allow recovery import, and retain Locate behavior | PASS — missing-path classification regression; installed wording NOT RUN |
| I21 | Raw OT/NT Scripture import | Initialize one blank source group per canonical UHB/UGNT token, with full lexical attributes and version provenance | PASS — source regressions for Genesis and Titus |
| I22 | Import aligned USFM or native translationCore project | Preserve its source groups and version state exactly; do not apply the bundled source | PASS — aligned-USFM preservation regression; native tC imports are ineligible for recovery by design |
| I23 | Reopen an older Bridge raw import | Fill only empty source arrays; preserve non-empty verses; repeated opens are idempotent | PASS — source regression |
| I24 | Reopen with damaged optional import metadata or a different pinned resource stamp | Open without guessing or rewriting alignments; expose version mismatch when available | PASS — source regressions; installed warning presentation NOT RUN |

## Desktop core loop

| ID | Scenario | Expected result | Status |
|---|---|---|---|
| D01 | Open/import then select first verse | Editor appears before checking completes | PASS — installed 66-book acceptance test |
| D02 | Chapter background pass | Real stage/verse progress and findings | PASS — source and frozen process |
| D03 | Whole-book pass | Every chapter checked once; results remain navigable | PASS — backend job coverage |
| D04 | Cancel and retry | Unfinished verses are not approved; retry succeeds | PASS — includes cancellation during USFM subprocess; **Desktop PASS (installed 0.18.0 (575235b) at 1366x768, scratch profile, real CDP input, 2026-10-15 (#156, #175))**: Mark (16 ch) whole-book run cancelled at 8% showed "Checking was cancelled." with Retry; Retry resumed at 3:1 and every chapter ended current with no duplicate finding id. |
| D05 | Switch chapter/book during checking | No stale result is applied to the new selection/project | PASS — installed Beta 7 rapid chapter/book switching showed prompt Scripture, preparing state instead of timeouts, correct eventual tN/tW cards, and working Cancel/Retry/Dismiss |
| D06 | Edit verse during/after checking | Transaction is safe and findings are rechecked | PASS — background edit lock plus transaction/E2E coverage |
| D07 | Accept/reject/ignore then restart | Decisions retain stable IDs and state | PASS — fresh-process E2E; **Desktop PASS (installed 0.18.0 (575235b) at 1366x768, scratch profile, real CDP input, 2026-10-15 (#156, #175))**: accept (NFC fix applied), accept without correction (text unchanged, "Accepted (1)"), ignore (Greek Room and Language QA, on `1:7`, `3-4`, `5a`) all held after a normal close and relaunch and after a whole-book re-run with the same finding ids. |
| D08 | Sidecar crash/restart | UI reports failure and can recover without app restart | NOT RUN — transport restart path compiles; live kill still manual |
| D09 | Checker error | Bounded, readable error with useful retry behavior | PASS; **Desktop PASS (installed 0.18.0 (575235b) at 1366x768, scratch profile, real CDP input, 2026-10-15 (#156, #175))**: with `bridge-usfm-checker.exe` hidden, a fresh book showed "USFM structural checker unavailable (frozen helper not found or incomplete)" with Retry and "Greek Room: not run in this chapter"; after restoring it, Retry produced the findings. A book whose source was checked before reuses the cached result (the checker reads the imported source, which verse edits never change). |
| D10 | Real Wildebeest | Real adapter is packaged and identifies itself | PASS — frozen smoke verifies usingRealEngine; **Desktop PASS (installed 0.18.0 (575235b) at 1366x768, scratch profile, real CDP input, 2026-10-15 (#156, #175))**: `engine.info` from the installed app: wildebeest 0.9.2, usfm vendored-18ddcf0, names uroman-1.3.1.1, all `usingRealEngine: true`. |
| D11 | Generate report from the project screen, filter, click a verse, export CSV and print to PDF in the installed app | Report screen renders at 1366x768, filters scope charts and table together, verse link opens the editor on that verse (switching books), CSV opens in Excel with Tamil intact, print dialog shows only the report | NOT RUN — source and frontend tests pass; no real Tauri window was exercised this session |
| D12 | Run AI triage against a real provider, then use the slider and thumbs in the installed app | Verdicts arrive with usable reasons and a defensible spread (not all "uncertain", not everything at 99%); slider hides only false positives and the "N hidden" count matches; thumbs persist across a restart; a second run makes no billed calls | NOT RUN — no request has ever been sent to a real provider. Every test and smoke uses an injected callable, a fake transport, or a closed port, so **prompt quality and real verdict distribution are unmeasured**. Protocol behaviour (no key → unavailable; dead endpoint → failed run with uncertain/0 records; sidecar survives) IS verified against a live source sidecar |
| D13 | AI triage on a project with no API key | Report is fully usable; Run AI triage is disabled with a tooltip explaining why; no triage UI competes for attention | PASS — raw stdio smoke plus component tests; installed window NOT RUN |
| D14 | Run **Suggest with AI** on a real cross-verse range in the installed app, with a real API key | Suggestions arrive with readable reasons; pairs marked "both agree" are already linked and the count matches; "AI only" rows link nothing until accepted; an unlinked ×-removal works; token spend and latency are plausible; the agreement-gate hit rate is worth recording | PARTIAL (2026-10-13, spend limit lifted). Installed 0.14.0, Cross-Verse Alignment on IRV Tamil GEN 1:1–3 (20 source, 20 target unmatched): **Align automatically** ran 275.6 s and ended with "The read operation timed out" (the AI client's socket timeout), wrote nothing; for the whole call the single-threaded dispatcher was held, so `languageQa.status` timed out seven times at 30 s and the status bar read "Language QA: unavailable" until it returned; the "pass 2 of 2" stage text is a 20 s timer in the modal, not the engine's state. Over the protocol on the frozen engine from main, `alignment.crossVerse.aiPropose` on the PHP fixture answered in 4.5 s (model consulted, 1 proposal) and `alignment.window.autoAlign` on PHP 1:3–4 in 26.7 s: 2 calls, 3,447 tokens, USD 0.047, both passes agreed on every pair — Θεῷ↔தேவனை grouped, εὐχαριστῶ↔ஸ்தோத்திரிக்கிறேன் and the second link written, τῷ null-decided GRAMMATICAL with the model's reason, both verses `complete_cross_verse`. Token spend and latency recorded; the agreement-gate hit rate on a real Tamil window is still unmeasured because the real window timed out — see the two follow-ups proposed in #241 |

## Project management

| ID | Scenario | Expected result | Status |
|---|---|---|---|
| P01 | Restart after importing/opening projects | Project Home discovers managed projects and lists recent external projects | PASS — registry/discovery source regressions; installed GUI NOT RUN |
| P02 | Open a recent project | Project opens without browsing for its folder | PASS — command/client/UI wiring and source regression; installed GUI NOT RUN |
| P03 | Registered folder is missing | Card remains visible with Locate and Forget actions | PASS — registry and frontend diagnostics; installed GUI NOT RUN |
| P04 | Locate a moved folder | Old project ID is retained and path is updated atomically | PASS — source regression |
| P05 | Forget a missing project | Registry entry is removed; files are never deleted | PASS — source regression |
| P06 | Corrupt registry | Damaged file is quarantined and managed projects are rediscovered | PASS — source regression |
| P07 | Run the Python suite | Default `BridgeEngine()` instances use isolated temporary app data and cannot pollute the user's Project Home | PASS — autouse isolation fixture; 84 leaked Beta 3 development entries were backed up and removed from the affected machine |
| P08 | Review exact, partial, metadata-only, and missing-folder matches | Content versus metadata reason, book coverage, related project/collection, and the correct Open/Separate/Continue action are explicit | PASS — backend contract regressions plus clean Svelte diagnostics; installed GUI wording NOT RUN |
| P09 | Many related registry entries match one preview | Review remains bounded instead of rendering an unbounded list | PASS — UI shows five groups and a remaining-count summary; installed large-library GUI NOT RUN |

## Export and compatibility

| ID | Scenario | Expected result | Status |
|---|---|---|---|
| E01 | Aligned export | Re-importable USFM 3 with occurrence-aware `zaln`/`w` groups | PASS — source round trip |
| E02 | Non-aligned export | Valid USFM is generated and re-importable | PASS |
| E03 | Footnotes/headings/poetry/milestones | No silent structural loss | PASS — source-template export; explicit fallback without source |
| E04 | ESFM content | Supported markers preserved or limitation made explicit | PASS — custom markers retained by source-template export |
| E05 | Windows bundle | Both helper executables are present and runnable | PASS — Beta 4 app and NSIS installer produced; both workers are version-checked, hash-matched across staging locations, and exercised by the enhanced frozen smoke |
| E06 | macOS/Linux bundles | Build, permissions and runtime behavior verified | PARTIAL — since 2026-10-12 (#250, selvabenz/Bridge) `release.yml` builds an arm64 DMG (ad-hoc signed, sidecar signatures checked), an AppImage and a deb, each gated by the frozen-sidecar smoke and `cargo test` on that OS; no recorded run on a real macOS or Linux desktop (Joel reported on 2026-11-26 that some users run it on both and find it fine; which version and what they exercised is not recorded, so this row stays PARTIAL), and #251–#253 record the known runtime gaps |
| E07 | QA report CSV/TSV export | Filtered rows written with a UTF-8 BOM, RFC-4180 quoting, the reviewer's column labels | PASS — source tests |
| E08 | QA report PDF (print) | Only the report prints, every filtered row, across pages | NOT RUN — print CSS compiles and `window.print()` is invoked (Vitest); WebView2 print preview not exercised |

## Manual word alignment

| ID | Scenario | Expected result | Status |
|---|---|---|---|
| L01 | 1:1, 1:many, many:1 and many:many | Exact source/target identities are regrouped without loss | PASS — source tests |
| L02 | Repeated target word | Occurrence and total-occurrence attributes round-trip | PASS — source tests |
| L03 | Unalign then undo/selected restore | Word bank and selected verse return to the saved state | PASS — source tests |
| L04 | Concurrent/stale editor save | Save is rejected and no other edit is overwritten | PASS — source tests |
| L05 | Edit target Scripture | Existing alignment is reconciled and marked invalid | PASS — source tests |
| L06 | Complete verse | Blocked until source and every target token have valid groups | PASS — source tests |
| L07 | Missing original source | Readable import guidance; no invented/downloaded tokens | PASS — source and UI |
| L08 | RTL source/target | Direction metadata is respected by token panes | PASS — source/UI diagnostics; manual RTL layout NOT RUN |
| L09 | Restart persistence | Alignment, completion and history survive a new engine instance | PASS — source tests |
| L10 | Frozen protocol/export/undo | Packaged sidecars perform the real workflow | PASS — the Beta 4 frozen worker completed many-to-many alignment, completion, aligned export, and undo |

## Manual desktop and usability checks

| ID | Scenario | Status |
|---|---|---|
| M01 | Every visible button, menu, modal and keyboard flow | NOT RUN |
| M02 | Tamil, Odia and English projects | NOT RUN |
| M03 | RTL project layout | NOT RUN |
| M04 | 100%, 125%, 150% display scaling and narrow window | NOT RUN |
| M05 | Screen-reader labels, focus order and contrast | NOT RUN |
| M06 | Large-book performance and memory use | NOT RUN |
| M07 | Basic mode: run one-verse AI review and confirm only grounded high-confidence selections are applied | NOT RUN |
| M08 | Advanced mode: proposals/evidence appear without changing tC state; Apply, Edit, and Clear work | NOT RUN |
| M09 | Run chapter and whole-book AI review while navigating; Scripture remains responsive and results attach to the correct verse | NOT RUN |
| M10 | Cancel during a model request, then Retry; the cancelled result is marked incomplete and Retry resumes only failed/unfinished verses | NOT RUN |
| M11 | Existing imported/human selection is never overwritten by Basic AI review | NOT RUN |
| M12 | Edit a reviewed verse; confirm the explicit stale warning appears, use **Run AI review again**, and confirm it clears after success | NOT RUN |
| M13 | Open a newly imported collection/book for the first time; translation helps show **Preparing** and no `checks.status`/`check.listForVerse` timeout appears | NOT RUN |
| M14 | Open a tN and a tW finding, choose **Resolve / Paratext**, enter an issue and reviewer note, and save | PASS — user acceptance, both persisted after restart |
| M15 | Enter target text that is not an exact substring of the current verse | PASS — user acceptance, save rejected |
| M16 | Save a handoff while Paratext is closed or the companion lacks `create_note` | PASS — user acceptance, queued rather than sent and preserved |
| M17 | Retry the same queued handoff repeatedly | PASS — user acceptance, no duplicate resolution or Notes thread |
| M18 | Connect Paratext to a different active project than the confirmed project ID | PASS (2026-10-26, connector 0.8.0) — a note is addressed by the linked project's id: with IRVTam active it went to NTB, and an unknown id was refused ("Paratext has no project with id … on this computer"). Navigation keeps #347's active-window refusal |
| M19 | Edit a verse with a saved resolution; confirm AI recheck starts automatically and the card becomes **Resolved after recheck** or **Issue remains after recheck** with rationale | NOT RUN |
| M20 | Cancel or fail the automatic recheck, restart Bridge, and confirm the stale/failed retryable state and previous Paratext sent status both persist | NOT RUN |
| M21 | Open a target-language passage that moves a checked meaning to a nearby verse; confirm the card says **Meaning found in another target verse** rather than omission/Nothing to Select | NOT RUN — automated PHP Tamil regression passes; installed UI acceptance required |
| M22 | Click a cross-verse semantic span; confirm Bridge navigates to the mapped target verse and does not offer a native verse-local **Apply AI proposal** action | NOT RUN — navigation and safety gate compile/test; exact-span highlighting is a documented follow-up |
| M23 | Review a normal same-verse mapping; confirm Advanced mode can still apply its exact proposal and Basic mode retains the existing safe auto-apply behavior | NOT RUN — automated policy and selection regressions pass |
| M24 | Disconnect from the internet and review a mapped passage in the installed Beta 14 app; confirm the bundled semantic database is available | NOT RUN — installer manifest contains the verified 125,005,824-byte database |
| M25 | Exhaust the configured structural passage budget and confirm the card says **Needs extended passage review**, never omission or Nothing to Select | NOT RUN — deterministic backend regression passes; installed UI acceptance required |
| M26 | In Basic mode, verify only a ≥90%-confidence, preserved, unambiguous same-verse mapping with an exact USFM-backed native selection and no contradictory QA evidence is applied | NOT RUN — policy regressions pass; installed AI acceptance required |
| M27 | In Advanced mode, inspect cross-verse/split/implicit proposals and confirm they remain companion mappings and cannot be applied as verse-local tC selections | NOT RUN — policy and UI gates compile/test; installed acceptance required |
| M28 | Edit either a source/current verse or mapped target verse and confirm the content fingerprint prevents reuse of stale mapping data | NOT RUN — target-edit fingerprint regression passes; full two-sided installed acceptance required |
| M29 | Generate/review the IRVTam validation queue and explicitly confirm/reject selected `MACHINE_PROPOSED` rows before using them as evidence | RETIRED (#100, 2026-09-16) — the 40-row queue was fully human-reviewed in the installed app (38 confirmed / 1 corrected / 1 rejected, see `DEVELOPER_GUIDE.md`), after which the validation UI, protocol methods and engine service were removed. `docs/validation/` keeps the manifest as the historical record |
| M30 | In Advanced mode, open the project dashboard and **Validate semantic mappings**; verify the current IRVTam book queue, filters, source/target evidence, relationships and model confidence load | RETIRED (#100) — the screen and its dashboard button no longer exist |
| M31 | Enter a reviewer, confirm one exact mapping, restart Bridge, and verify **Human confirmed**, reviewer, timestamp and note persist | RETIRED (#100) — restart persistence was observed during the 2026-08-31 review; the feature is gone |
| M32 | Reject one proposal and mark another **Needs discussion**; verify both latest states persist while the full audit history remains append-only | RETIRED (#100) — the `Needs discussion` path was never exercised before removal |
| M33 | Correct a multi-span or reordered mapping; verify absent/ambiguous target quotes are rejected and a valid exact correction becomes **Human corrected** | RETIRED (#100) — one correction (LUK 3:34) was recorded during the 2026-08-31 review; the feature is gone |
| M34 | Validate 15–20 representative mappings and review overall/confidence-band/relationship agreement before changing classification or confidence policy | RETIRED (#100) — all 40 were reviewed; no classification or confidence policy was changed on that evidence |
| M35 | Verify confirm/reject/correct actions leave target USFM, verse markers/order, translationCore selections and alignments unchanged | RETIRED (#100) — the actions no longer exist; the Stage 3 mapping engine that remains never writes project files |
| M36 | Analyze PHP 1:3-1:6, then PHP 1:1; verify the default QA queue contains only the active canonical scope, switching back restores prior decisions/history, cross-verse source-owned findings remain included, and counts/pagination stay scoped | PASS — schema-v10 repository/API/UI regressions pass; exact installed Beta 14 sidecar acceptance split 26 persisted findings into 13/13 scoped queues and restored review history |
| M37 | Right-click a highlighted finding in the verse text and one in the QA review queue; confirm the menu opens at the pointer, that a finding near the right or bottom window edge still opens a fully visible menu (8px gap), and that opening a second menu closes the first | NOT RUN — jsdom does not lay out or paint, so `positionInsideViewport` is only unit-tested; real 1366x768 acceptance required |
| M38 | With no mouse: Tab to a verse carrying findings, use Left/Right to move the ring between its underlines, press Shift+F10 and then the Menu key, move through the items with Up/Down/Home/End, and press Escape; confirm focus returns to the verse row both times | NOT RUN — automated keyboard regressions pass in jsdom; installed acceptance required |
| M39 | Dismissal: open a finding menu and click outside it; open another and press Tab; confirm both close without applying anything and without leaving focus stranded | NOT RUN — unit-tested; installed acceptance required |
| M40 | Choose **Accept finding** on a Greek Room finding that carries a correction; confirm the verse text changes, the verse re-checks, the finding moves to the panel's **Accepted** section, and its underline clears rather than reappearing — including after navigating away and back, and after reopening the project | NOT RUN — `edit_verse` deliberately does not invalidate the USFM/names caches (documented limitation), so the underline clears via the accept path in `ReviewPanel`'s save hook rather than because the finding stopped being produced. Verify the flash-then-clear behavior and that navigating to another verse mid-save does not strand a stale underline |
| M41 | Vocabulary and parity: confirm the verse-editor menu offers exactly **Accept finding** and **Ignore** and that both land in the same panel sections as the panel's own buttons; then make an **Accept translation as correct** decision in the QA review queue and confirm each view reports the decision it actually recorded, with the hover hints distinguishing the two opposite senses of "accept" | NOT RUN — the two views use different decision models over different data sources; the hints are the only thing that disambiguates them |
| M42 | Open a book whose USFM uses a verse bridge (`\v 3-4`) or a lettered segment (`\v 3a`); accept and ignore a finding there from the context menu, reopen the project, and confirm both decisions persisted against the bridged reference and agree with what the review panel shows | NOT RUN — the menu now keys decisions by the displayed verse string rather than `QaFinding.verse`'s numeric anchor; the fix is source-only so far |
| M43 | Close the app window normally; confirm no `bridge-engine.exe` survives, that `engine-events.log` records "exited on stdin close" rather than a forced kill, and that no `_MEI*` folder is left in `%TEMP%` | PASS — verified against the running `tauri dev` app: window close left no sidecar and logged `Sidecar stopped on app exit (pid …, exited on stdin close)`; a hard kill of the app process also left none, since closing its pipe handles gives the sidecar the same EOF |
| M44 | Kill the app (Task Manager, or close the dev terminal) *while a whole-book check is running*, then start `tauri dev` again | NOT RUN — the residual case the exit hook cannot cover: the engine only notices stdin EOF between requests, so a sidecar inside a long `handle_request` can outlive an app that never got to run `RunEvent::Exit`. If it orphans, `Stop-Process -Name bridge-engine -Force` clears it; a preflight in `scripts/dev_desktop.mjs` would close it properly |
| M45 | Alignment glyph (#70): confirm the per-row indicator always shows `⇄`, colored by completion (grey/amber/green/red), clicking it opens the same Align Words modal the review panel's own button opens for that row's verse, and it visibly disables while a background check is running | PASS — installed acceptance against `Bridge_V1.1-acceptance-01_x64-setup.exe`, 2026-09-12 (`docs/archive/V1_1_ACCEPTANCE_01.md`) |
| M46 | Verse right-click menu (#69): right-click a verse with no findings opens **AI review ▸ Verse/Chapter/Book** and **Edit verse**; a finding's underlined span still opens only its own Accept/Ignore menu; the submenu stays fully on-screen and the parent item stays visibly highlighted while it's open; choosing a scope starts the same AI review the review panel's own buttons start | PASS — installed acceptance against `Bridge_V1.1-acceptance-01_x64-setup.exe`, 2026-09-12 (`docs/archive/V1_1_ACCEPTANCE_01.md`); submenu edge-positioning and the highlighted-parent state were verified as part of the overall walkthrough rather than itemized individually |
| M47 | Verse menu keyboard access (#69): Shift+F10 on a verse with no findings opens the same menu at the row (extends M37/M38's mechanism to a verse with nothing to right-click before this); Escape closes it and returns focus to the row; every item disables under the same conditions as the review panel's own buttons | PASS — installed acceptance against `Bridge_V1.1-acceptance-01_x64-setup.exe`, 2026-09-12 (`docs/archive/V1_1_ACCEPTANCE_01.md`) |
| M48 | Startup loading screen (#233): launch the installed exe and confirm the Bridge wordmark, version and a stage line ("Starting the engine process" → "Engine process started, loading Python" → "Loading engine modules" → "Starting the engine" → "Engine ready") appear before any other screen; rename `bridge-engine-x86_64-pc-windows-msvc.exe` away and launch again: the error, **Show details**, **Copy diagnostics** (version, paths, stages, engine log on the clipboard) and **Retry** appear at once, not after 30 s; record cold start to the Home screen from the stage timestamps in `engine-events.log` | PASS (installed 0.15.0, 2026-10-13, first launch after install): the card with the wordmark and "Version 0.15.0" at 2.7 s showing "Engine process started, loading Python", "Loading engine modules · 2 s" at 4.7 s, Home with the project list by 6.6 s; engine-events.log: "Sidecar started" to "Engine ready" 2.4 s. The failure view was seen on the dev exe only (sidecar renamed away: error, Show details, Copy diagnostics, Retry at 0.8 s). Reference-machine number still to record (#232) |
| M49 | Cross-verse page (#134): the editor toolbar's **Cross-verse alignment** opens the page on the selected verse ± 1, and on the Ctrl/Shift-click multi-selection when there is one | PASS (installed 0.14.0, 2026-10-13): with GEN 1:2 selected, the toolbar's **Cross-verse alignment** opened the page on 1:1–3 with the v.1 / v.2 / v.3 cards, the range line and the chapter tally; the multi-selection variant NOT RUN |
| M50 | Cross-verse drag writes a link: one `alignment_cross_verse_links` row, a `crossVerseLink` change_log event, an `alignment_history` row without `backupPath`, and `alignmentData/<book>/<chapter>.json` byte-identical | PASS (protocol, frozen 0.14.0 engine, 2026-10-12) as before; desktop drag NOT RUN — synthetic mouse input (drag, and pick-then-click) did not register in WebView2 from the test harness, and the page's own click on a source word opens its lexicon popup; needs a hand on the installed app; **Desktop PASS (installed 0.16.0 at 1366x768, 2026-10-14, IRV Tamil GEN 1:1–3 on a scratch import, driven with real CDP pointer input through WebView2's debug port (#159))**: a drag of பூமியானது (1:2) onto the הָאָרֶץ cell of 1:1, and pick-then-click of ஒழுங்கற்றதாகவும் (1:2) onto the בָּרָא cell, each showed "Cross-verse link saved" and the word on both sides ("realized in v.2" / "↔ v.1"). On disk: 2 `alignment_cross_verse_links` rows, 2 `crossVerseLink` events, 2 `alignment_history` rows without `backupPath`, and `alignmentData/gen/1.json` byte-identical to a separate untouched import (sha256 160c4fcf…). |
| M51 | Unlink (× "Remove this cross-verse link") removes the annotation and the row; a second unlink is refused | PASS (protocol, 2026-10-12): `alignment.crossVerse.unlink` returned both verses back to zero link counts; the same id a second time → `alignment_error`. Desktop NOT RUN; **Desktop PASS (installed 0.16.0 at 1366x768, 2026-10-14, IRV Tamil GEN 1:1–3 on a scratch import, driven with real CDP pointer input through WebView2's debug port (#159))**: × on the பூமியானது link showed "Cross-verse link removed", deleted only that row (`crossVerseUnlink` event), and left the other link; after a restart the page showed the remaining link on both verses and the same range tally. |
| M52 | A target text edit invalidates a link: the link is kept with `state: invalid` (not deleted), the edited verse shows `invalid`, the other verse keeps the invalid link in its list | PASS (protocol, 2026-10-12): `verse.edit` on 1:4 reported `crossVerseLinksInvalidated`; `alignment.get` showed `links=[invalid]` on both verses and 1:4 `status: invalid`. Desktop NOT RUN |
| M53 | A verse whose only gaps are linked reports `fullyAccounted` but never `canComplete`; the chapter stays `partial`; the verse ✓ is not shown (until #228) | PASS (installed 0.15.0, 2026-10-13): on the PHP fixture auto-aligned over the protocol, the status bar reads "Alignment: 0 complete · 2 via cross-verse · 0 partial", both ⇄ glyphs carry the green ring, and verse 4's glyph tooltip reads "Alignment: complete (cross-verse) — click to open Align Words". The ✓ itself needs the verse checked with nothing open and was not reached in this walk (1:3 has one Core finding) |
| M54 | Align words (per-verse modal) shows a word accounted for by a link with ↔ and the title "Accounted for by a cross-verse link"; its foot has **Cross-verse alignment ›** | NOT RUN — desktop |
| M55 | A finding whose kind is a cross-verse candidate offers **Cross-verse alignment ›** in the finding detail and the Alignment Review action menu, opening the page on the finding's references | NOT RUN — desktop; covered by A41 and the QaFindingDetailCrossVerse Vitest file |
| M56 | **Suggest links** (offline) proposes nothing on a project with no completed alignments and says so (`unavailable`); it proposes from the project's own completed verses once there are any (#208) | PASS (protocol, 2026-10-12) as before; desktop: **Suggest links** on the installed 0.14.0 ran and relabelled itself "Suggest again" with no visible suggestion cards on GEN 1:1–3 (one completed verse in the corpus) |
| M57 | **Align with AI** (Alignment menu; "Align chapter with AI" until 2026-11-24) opens a dialog of chapter boxes: one, several or all chapters; the requests, tokens and cost of the selection are shown before anything is sent; after Start the boxes show progress, the dialog can be closed and a strip above the text follows the run; Start becomes Cancel once the run is on; Cancel keeps finished chapters and Resume continues; leaving the editor and coming back still shows the run | PASS (protocol, 2026-10-12) for the estimate: `alignment.autoAlign.estimate` for IRV Tamil GEN 1 → 15 windows, 30 requests, ~126k input tokens, estimated USD 1.98 at the configured model, with no provider call. Source (2026-11-24): a job over two chapters, cancel in the second and retry, and the ChatGPT plan-limit stop in `test_auto_align_jobs.py`; the dialog, strip and run store in Vitest. **Desktop 1366×768 NOT RUN** for the dialog |
| M58 | Provider failure on the automatic path fails closed: **Align automatically**, **Suggest with AI** and the chapter job report the provider's message, write no link, group, null decision or verdict | PASS (protocol, 2026-10-12) as before; desktop (installed 0.14.0, 2026-10-13): the window call's failure was shown in the page's error strip as the raw text "The read operation timed out" and nothing was written; plain wording proposed in #241 |
| M59 | Cross-verse page, same-verse drag (#134): dragging a target word onto a source word of the *same* verse saves an ordinary tC alignment group (`alignmentData/<book>/<chapter>.json` changes, no `alignment_cross_verse_links` row), and the verse's checks and the page's status line refresh | NOT RUN — desktop (synthetic drag input does not register in WebView2, see M50); **PASS (installed 0.16.0 at 1366x768, 2026-10-14, IRV Tamil GEN 1:1–3 on a scratch import, driven with real CDP pointer input through WebView2's debug port (#159))**: ஆதியிலே dragged onto the בְּרֵאשִׁית cell of the same verse showed "Alignment saved. Local and Greek Room checks for 1:1 are current."; `alignmentData` 1:1 gained one group (bank 5 → 4), no cross-verse row was added, the history row carries a backup, and the chapter tally became 1 partial. |
| M60 | A workbench the installed build cannot read (#134): open a project whose `bridge-workbench.sqlite3` `schema_version` is newer than the build's `WORKBENCH_SCHEMA_VERSION`: the open is refused with a message that names the version, nothing is written to the database, and re-importing the same source in that build gives a project that opens and checks | NOT RUN — desktop |
| M61 | **Checks ▾** (#251): untick Translation Words, open another chapter; the chapter job's progress names "tN · Alignment · Text" and "Language QA", no tW finding is refreshed, the status line ends "Checked: tN, Alignment, USFM and text, Language QA"; restart the app and the box is still unticked; a verse's ✓ title lists what ran | NOT RUN — source only: `tests/service/test_elective_checks.py` (one run per single check, merge of a subset run into the snapshot and rollup), `checkSelection.test.ts` |
| M62 | Greek Room on demand (#252): selecting verses and editing one run no Greek Room (no Wildebeest finding appears, title says "Greek Room not run"); **Run Greek Room on this verse** in the Review panel and **Checks ▾ › Greek Room › Chapter / Whole book** run it with progress and Cancel; the earlier tN/tW findings stay; with Collection QA running every Greek Room action is disabled | NOT RUN — source only: `ReviewPanelGreekRoom.test.ts`, `test_elective_checks.py` (cache clear on a chapter run, cached scans on a verse run, refusal during Collection QA) |
| M63 | Chapter entry reads stored findings (#272): open book A chapter 1 and let its checks finish, switch to book B, switch back to A; no job starts for A 1 (no progress bar), the status line reads "Stored results, text unchanged: …", the findings and ticks match before the switch; edit a verse of A 1, switch away and back: the chapter job runs | NOT RUN — source only: `tests/service/test_chapter_findings_readback.py`, `chapterEntry.test.ts` |
| M87 | No white window before the loading screen (#276, beside M48): launch the installed build cold at 1366x768; from its first frame the window is the loading screen's grey (#F3F4F6), then the card, then Home | PARTIAL — release build of the source tree (a6787e2, `tauri build --no-bundle`, dev machine, not 1366x768), window sampled every ~40 ms: before the change plain white from the first visible frame (1.33 s) to 2.75 s, i.e. 1.4 s white, then the grey loading screen, Home at 4.8 s; after the change #F3F4F6 from the first visible frame (0.32 s) to Home at 3.6 s, no white frame. Installed build at 1366x768 not yet run (field laptop, with the next release) |
| M88 | Per-project roles (#279): as an admin, Settings › Users › On this project: make a user a reporter on book B only; switch to that user; on B the top bar says "Reporter on this project", the banner shows and an edit is refused with "on this project"; on book A they edit as usual; on the dashboard the same user sees Assign… only on a book where they are project admin | NOT RUN — source only: `tests/service/test_project_roles.py`, `DashboardApp.test.ts`, `UsersPane.test.ts` |

## 0.18.0 installed-app regression walk, QA 01 / QA 05 / QA 05A (2026-10-15)

Build: installed 0.18.0 (575235b), Windows 11, WebView2 155.0.4283.45, 1366x768, a scratch
`LOCALAPPDATA` so no real project was touched (the shell's own log still goes to the real
`org.translationcore.aibridge\logs`). Input: real mouse and keyboard over WebView2's debug port; a
file drop is the `tauri://drag-drop` event the OS would send, everything after it through the UI;
Save As driven with UI Automation. Fixtures (sha256 on #175): English Titus 1 (Unicode and names
cases), Tamil 3 John 1 (mixed script, U+200B, foreign word, markup verse, near-spelling), English
Philemon broken twice (duplicate `\v 1`; missing `\v 2` + unclosed `\bd`), Tamil 2 John 1 (`3-4`,
`5a`, `5b`), Tamil IRV Mark, and a copy of a real IRV Tamil Philippians project at workbench v7.

| Case | Result |
|---|---|
| INS-001 | NOT WATCHED — Benz ran the installer; not observed here |
| INS-002 | NOT RUN — launched the installed exe directly, not from the Start entry |
| INS-003 | PASS — both workers present; import, checks and the USFM checker ran with no missing-sidecar error |
| INS-004 | NOT RUN — the machine was not taken offline |
| INS-005 | OBSERVATION — two plain launches both open a full window, each with its own engine on the same data, no guard or warning; concurrent writes to one project not exercised. (With the debug-port argument on the first, the second gets no WebView2 and no window: a test-setup artefact) |
| INS-006 | NOT WATCHED — the 0.17.0 → 0.18.0 upgrade was Benz's; workspace schema is v5 in both builds |
| INS-007 | PASS — copy of a real project at workbench v7 opened in 0.18.0: v7 → v10, every earlier row kept, the 15 decisions hash-identical, Scripture files byte-identical; only `change_log` (+336) and migration bookkeeping grew |
| INS-008 | PASS — normal close: no process left, log "Sidecar stopped on app exit (…, exited on stdin close)", this run's `_MEI` folder removed (50 older ones in TEMP predate it) |
| INS-009 | PASS — app force-ended mid whole-book job: both engines exited within 6 s, relaunch clean, earlier complete results kept, nothing claimed the killed run finished, no `_MEI` leak |
| INS-010 | NOT RUN — would remove the install in use |
| CHK-001 | PASS — verse Greek Room run (`Run Greek Room again`) attached its finding to the verse |
| CHK-002 | PASS — whole-book runs on five books; results stayed with their book |
| CHK-003 | PASS — "Checking was cancelled." with Retry |
| CHK-004 | PASS — Retry resumed unfinished chapters only; no duplicate ids |
| CHK-005 | PASS — progress line stayed visible after moving to chapter 2 mid-job |
| CHK-006 | PARTIAL — names, USFM structure, Unicode and Language QA findings each show category, severity, message and place; versification-sensitive not exercised |
| CHK-007 | PASS with note — right-click Accept finding wrote NFC `é` only on the click, re-checked, cleared the mark, logged one edit; the finding then disappears (fixed text) rather than listing as Accepted |
| CHK-008 | PASS — Accept on `#` (no correction): text unchanged, mark cleared, "Accepted (1)" |
| CHK-009 | PASS — Ignore cleared the mark; "Ignored (1)" after relaunch |
| CHK-010 | PASS — re-run gave the same 8 Greek Room ids; the ignore reattached |
| CHK-011 | PASS (bottom and left edges) — menu flips up and stays inside; text never reaches the right edge at this width. The menu now also carries Language QA and word actions, beyond the card's "exactly Accept finding and Ignore" |
| CHK-012 | FAIL — #304 (Tab leaves focus on the side panel's resize handle); Shift+F10, Menu key, arrows, Home/End, Escape and outside click PASS |
| CHK-013 | PASS — plain text gives AI review ▸ and Edit verse, no finding actions |
| CHK-014 | PASS — ignores on `3-4` (Greek Room) and `5a` (Language QA) held after relaunch and a fresh run; verse order wrong, #302 |
| CHK-015 | PASS — see D09 |
| GR-01 | PASS — see D10; offline launch not run |
| GR-02, GR-03, GR-04, GR-16, GR-17, GR-18 | PASS — see A122; U+200B finding inspectable on the Greek Room tab |
| GR-05 | PASS for Wildebeest; names findings on clean English and Tamil (`There`/`Their`, `உனக்கு` forms) are #290 |
| GR-06 | PASS — missing verse ("Chapters with missing verses: Missing verse: 2", at 1:1) and unclosed `\bd` (3) found; a duplicate verse is refused at import with "Duplicate verse 1:1 in PHM.usfm." |
| GR-07 | FAIL — #303 (`5a`/`5b` reported as "Duplicate verse number 5", high) and #302 (bridge and segments drawn after verse 13) |
| GR-08 | PASS — see D04 and D09 |
| GR-09 | PASS — `Tituss` → `Titus` (3x); `தித்து` → `தீத்து` (3x); text unchanged until a decision |
| GR-10 | PASS — `church/churches` not flagged; no leak across five projects |
| GR-11 | NOT RUN — source/frozen runtime case, not a desktop step |
| GR-12 | PASS — see D07 |
| GR-13 | PARTIAL — book runs, cancel and retry PASS; multi-book collection run not done |
| GR-14 | PASS — report filtered to Greek Room (9 rows: 7 open, 1 ignored with Human/Pass, a `TC_VERSE_EDITS` row filed under Greek Room), CSV saved (2,267 bytes) with matching rows; PDF and verse link not run |
| GR-15 | Recorded as not wired (#125) |
| Import | FAIL — #301 (returning to Projects reopens the last dropped file's import review; a second drop shows the first file) |
| Fonts | FAIL on 0.18.0, fixed on main — every English verse in Vijaya's italic Latin (#286, f9adccb) |

## 0.18.0 installed-app regression walk, QA 02 / 03 / 04 / 06 (2026-10-16)

Same build and setup as 2026-10-15 (installed 0.18.0 (575235b), scratch `LOCALAPPDATA`, real CDP input;
folder pickers driven with real keystrokes and clicks). Fixtures are disposable copies under
`D:\Claude Lab\Claude outputs\qa-0.18.0\2026-10-16\fixtures`: the Jonah structure fixture, IRV Tamil
RUT/OBA/JON, Malayalam RUT/OBA, Odia RUT, a UTF-8 BOM 3JN with Hebrew and Greek, a real Paratext
project (DevaTest, 27 NT books), two 66-book IRV folders (Kannada, Telugu), a real Bridge-made tC
project (IRV Tamil PHP) as folder, `.zip` and `.tcore`, and negative samples. Per-case detail is on
#153, #154, #155 and #157.

| Case | Result |
|---|---|
| IMP-001 – IMP-004, IMP-007, IMP-009 – IMP-018 | PASS — IMP-009: a zip with `../`, `..\`, absolute and drive entries refused ("Archive contains an unsafe path …"), nothing written outside; IMP-010: BOM, Hebrew, Greek, Odia stored byte-identical; IMP-011/012 by the `tauri://drag-*` events, not a physical Explorer drag |
| IMP-005 | PASS for `.zip`/`.tcore`; `.tstudio` BLOCKED (no sample) |
| IMP-006 | FAIL — #308 (Paratext `LanguageIsoCode` `sa:::` copied raw, import blocked until a language is picked); books, names and an unchanged source otherwise |
| IMP-008 | FAIL — #310 (QA report gate "No blocking issues" at 0% checked and with high USFM findings open); a duplicate verse is refused at import |
| Project Home | FAIL — #309 (re-importing a Bridge-made project keeps its id; with both folders known `project.list` fails and Home shows "No projects are registered yet") |
| PRJ-001 – PRJ-006, PRJ-008 – PRJ-012 | PASS — PRJ-004: a moved 3-book collection relocated from one book; PRJ-008: 135 entries, Home 4.1 s after launch, `project.list` ≤ 0.45 s |
| PRJ-007 | FAIL — #311 (a damaged `workspace.sqlite3` crash-loops the engine at start) |
| EDT-001, EDT-002, EDT-005 – EDT-009, EDT-011, EDT-013 – EDT-015 | PASS — EDT-008/013: an NFD é and Tamil text identical after restart; EDT-006 bridge/segment rows after verse 10 are #302 |
| EDT-003, EDT-004 | FAIL — #200 (cross-chapter jump lands on verse 1; no message for bad input; `5:1` in a 1-chapter book opens an empty chapter) |
| EDT-010 | FAIL — #127 (a stale editor save overwrites newer text; `verse.edit` carries no expected text) |
| EDT-012 | PASS against a stand-in for the Paratext companion on its named pipe, not real Paratext: an edit in progress blocks the move with a message, Cancel then follows |
| TH-001 – TH-008 | PASS — offline selection editing (exact, refused, multiple with occurrence, nothing to select, clear with history kept) and the no-key AI message |
| TH-009 – TH-018 | BLOCKED — need a configured AI provider |
| ALN-001 – ALN-003, ALN-005 – ALN-014 | PASS — 1:1, 1:many, many:1, many:many groups with token identity and repeated-word occurrence kept; a stale Align Words save refused ("The alignment file changed on disk …"); Undo and Restore selected byte-identical; an edit marks the verse invalid and keeps surviving groups; all of it after a restart. #306 still applies to the row glyph with the Review panel closed |
| ALN-004 | PARTIAL — bank → column pointer drag works; column → bank drag is not in 0.18.0 (added by #285 in 0.19.0) |
| ALN-015 | BLOCKED — needs an AI provider |
| ALN-016 | FAIL — #312 (a group whose target words are not adjacent refuses the whole book's aligned export, on real IRV Tamil PHP data) and #307; the round trip on a clean book with two groups keeps both groups and every verse |
| REV-003, REV-005, REV-006, REV-008, REV-012 – REV-014 | PASS — REV-009/014 (P0): dispositions, notes and append-only history survive a restart; an edit marks the analysis and every finding Stale. REV-012: no "cancelled" message and the old "Analysis complete" banner stays |
| REV-009 | PASS for persistence; the reviewer is shown as a raw actor id, #313 |
| REV-004, REV-010 | PARTIAL — a running job is not shown while another scope is selected; scopes keep their own status |
| REV-001, REV-002, REV-015 | Card out of date — one Passage analysis view with passage/chapter/book/range scopes, no Word/Semantic/QA tabs |
| REV-007, REV-011 | NOT RUN — no cross-verse finding in the data; no empty scope tried |
| COR-001, COR-002, COR-006, COR-008 – COR-010, COR-012, COR-014, COR-016 | PASS — manual insertion proposal on a confirmed finding; a stale proposal refuses Apply; Cancel writes nothing; a double Apply gives one Scripture write and one intent; re-analysis leaves verification PENDING; UNCERTAIN offers no Mark corrected; the whole ledger (4 proposals, 2 intents, 1 verification, 14 events) survives a restart |
| COR-003 | PASS with defect — #314 (the insertion slider runs over raw text with markup; Apply would have written `\x QA-COR-2- \xo …`) |
| COR-005 | PARTIAL — the old wording is kept as an event snapshot but not shown in the panel |
| COR-007 | FAIL — #315 (after a rejection no new proposal can be created for the finding) |
| COR-013 | FAIL on a verse with markup — #316 (job hashes lifted text, verifier raw text: ANALYSIS_NOT_CURRENT forever); PASS on a plain verse (UNCERTAIN with reason codes) |
| COR-004, COR-015 | BLOCKED — no provider; no PASSED verification reachable with lexical-only retrieval |
| COR-011 | NOT RUN — no kill timed around Apply |
| RPT-003, RPT-004, RPT-006, RPT-007, RPT-010, RPT-012 | PASS — book/category/severity/text filters agree with tiles and counts; Clear filters restores 1,776; row link opens the verse; unopened collection books listed "Not yet opened — no checks run"; filtered CSV/TSV: BOM, 44 rows, quoting, Tamil intact |
| RPT-005 | FAIL — #317 (a Greek Room check's own suggestion shown and exported as "AI proposal") |
| RPT-011 | FAIL — #211 still on 0.18.0 (PDF bar charts not drawn, a strip of dashes down the right side) |
| RPT-015 | FAIL — #318 (an unreachable model leaves an "Uncertain · 0%" verdict on every finding); the error itself is clean and the engine stays up |
| RPT-001, RPT-009 | PARTIAL — reports build in 1–2 s (no progress to watch); empty report clear, failure not forced |
| RPT-013, RPT-014, RPT-016 | BLOCKED — need a real AI provider (RPT-014 is P0) |
| RPT-002, RPT-008 | NOT RUN |
| SET-002, SET-003, SET-004, SET-006, SET-009, SET-013, SET-015, SET-016 | PASS — SET-004 (P0): the key exists only as `api_key_dpapi`; a unique marker was found in no file, log, export or the Diagnostics view, also after failed calls to a dead local endpoint |
| SET-005 | FAIL — #319 (no way to remove a saved key) |
| SET-011 | FAIL — #320 (Paratext navigation never checked against the active Paratext project) |
| SET-001 | PARTIAL — panes open by mouse; keyboard and Security pane not exercised; Diagnostics ignores Escape |
| SET-007, SET-008, SET-010, SET-012, SET-014 | NOT RUN — no other resource version, no network cut, no real Paratext/Logos |
| EXP-003 – EXP-009 | PASS — export identical to source structure; existing-name and unwritable destinations go through explicit Windows prompts; export writes CRLF and drops a source BOM |
| EXP-002 | FAIL — #312, #307 on real data; a clean two-group book round-trips |
| EXP-001 | Card out of date — Export is offered with a "Review is not complete" warning and an explicit override for blocking gate items, never disabled |
| EXP-010 | OBSERVATION — save dialogs open in the last folder used by any save |
| A11Y-002, A11Y-010, A11Y-013 | PASS — visible focus ring and logical Project Home order; 19 scripts each drawn by a real font, no tofu (Latin in Vijaya on 0.18.0 is #286); no visible control without an accessible name on seven screens |
| A11Y-001 | FAIL — #322 (Enter on a book's Open in the dashboard does nothing) |
| A11Y-003 | FAIL — #321 (Escape does not close Settings, Engine diagnostics, Export, Assignments) |
| A11Y-008 | FAIL — #324 (at ~1000 px wide the verse list scrolls out of view) |
| A11Y-011 | FAIL — #323 (RTL project: verse list and editor laid out LTR) |
| A11Y-015 | OBSERVATION — raw codes (CONFIRMED_TRANSLATION_ERROR, ANALYSIS_NOT_CURRENT, code-point ranges, actor ids) on normal screens |
| A11Y-004 – A11Y-007, A11Y-009, A11Y-012, A11Y-014 | NOT RUN — no screen reader, contrast tool, scaling change or zoom test |
| ROB-002, ROB-014, ROB-015 | PASS — engine killed with a project open: restarted and reconnected in ~10 s (status bar kept "Engine: ready"); no sockets from app or engine; the working project differs from its backup only by the authorised edits and Bridge metadata |
| ROB-003, ROB-006, ROB-008, ROB-009, ROB-011, ROB-013 | PASS by reference — INS-009, IMP-014/COR-010/CHK-010, REV-014/COR-008, COR-016, EDT-005, SET-004 |
| ROB-004 | PARTIAL — unwritable/existing destinations via Windows prompts; full disk not tried |
| ROB-005 | FAIL — #311 |
| ROB-001, ROB-007, ROB-010, ROB-012 | NOT RUN |
| REL-005 | PASS — the v0.18.0 `smoke_sidecars.py` against the installed workers |
| REL-006 | Recorded — `Bridge_0.18.0_x64-setup.exe` 81,040,879 bytes, sha256 `382de3ae…` (= release asset), app 0.18.0, workers and uninstaller: all NotSigned; source 575235b |
| REL-001, REL-008 | OPEN — P0 failures #127, #307, #310, #311, #312, #315, #316, #320; sign-off pending |
| GR-13 | PASS — Collection QA over three books with Greek Room and Language QA, re-run skips all unchanged; progress % stays 0 |
| CHK-006 | FAIL (versification part) — #325 (UGNT 3JN 1:15 dropped for a 14-verse target, no finding) |
| DATA-004 | NOT COVERED — the "IRV Urdu" fixture is Devanagari, not RTL (corrected on #151) |

## 0.20.0 installed-app walk: release smoke, the 0.18.0 fixes, Paratext (2026-10-23)

A focused walk, not a full regression (Benz's scope, 2026-10-23): the release smoke, every 0.18.0 failure
that 0.20.0 fixes, Paratext #354–#357 and the reference Bible #289. Installed 0.20.0 (966b50b), scratch
`LOCALAPPDATA`, 1366×768, real CDP input; native Save As and Select Folder driven with real keystrokes.
Fixtures are disposable copies under `D:\Claude Lab\Claude outputs\qa-0.20.0\2026-10-23\fixtures` (the
0.18.0 set, an Arabic-script Urdu Ruth, and copies of the Paratext projects IRVTam, DVT and BHDNT without
`.hg`). Issue numbers are RevantCI's; the selvabenz copies of #306–#324 are +27, #289 is selvabenz #317.
The ledger with every message quoted is in that folder.

| Case | Result |
|---|---|
| SMK-001 – SMK-008 | PASS — SMK-006: aligned export of Jonah writes the book, 1:5a/1:5b unaligned and named in the dialog; both exports re-import. SMK-008: title-bar close leaves no process (1.9 s), three times |
| EDT-010 (#127) | PASS — a stale editor save is refused, the newer text quoted, the typed text kept |
| ALN-001 / SMK-005 (#306) | PASS — Align Words from a verse row with the Review panel closed opens on screen |
| EXP-002 lettered segments (#307) | PASS — PHP's discontinuous group (#312) not re-walked, no fix in 0.20.0 |
| IMP-006 (#308) | PASS — DVT `sa:::` → Sanskrit / `san` pre-filled |
| Project Home (#309) | PASS — a Bridge-made project opened in place plus its `.zip` imported: `project.list` lists all 8, the copy gets a new id and `importedFrom` |
| REV-009 (#313) | PASS — Alignment Review history names the reviewer. Correction-proposal history still shows the actor id |
| COR-003 (#314) | PASS — insertion points are word boundaries and the verse end after `\f*`, none inside the note |
| COR-007 (#315) | PASS — after a rejection a new proposal is created; the old one is kept as SUPERSEDED |
| COR-013 (#316) | PASS on a verse with a footnote — verification reaches UNCERTAIN with reason codes |
| RPT-005 (#317) | PASS — screen and CSV: the check's suggestion in "Check suggestion", "AI proposal" empty |
| RPT-015 (#318) | PASS — dead endpoint: "2 batches could not reach the model", 0 `triage_verdicts` rows |
| SET-005 (#319) | PASS for removal — the confirmation is never shown, #326 |
| A11Y-003 (#321) | PASS — Escape closes Export, Assignments, Settings, Engine diagnostics; focus returns to the opener |
| A11Y-001 (#322) | PASS — Enter on a book's Open opens it |
| A11Y-011 (#323) | PASS — RTL verse text and editor carry `dir="rtl"`. Picking Urdu still leaves the import form LTR (optional in the issue) |
| A11Y-008 (#324) | PASS — 1000×680 with two side panels: verse list ~340 px, no horizontal scroll |
| #354, #355 | PASS — IRVTam: 66 books, four RegExBackup files skipped with reasons, Tamil pre-filled, dashboard in 10.3 s; the three Paratext copies byte-identical after every test |
| #356 | PASS — linked; moved (same-Guid candidate under My Paratext 9 Projects offered); missing → Relink… refuses another project's folder and relinks all 27 books to the right one |
| #357 | PASS — JOS 3:4 PT 3 badge and its three threads; an edited note appears after reopening the book |
| #289 | PASS — Change → BHDNT shown for Joshua and for Ruth of the same collection; Settings Clear → built-in Old Version. The open Reference panel keeps the old Bible until reopened |
| New | #326 (P1; selvabenz #372) — `window.confirm` is the dialog plugin's async version and is refused by the ACL, so the chapter/book AI review ("may … incur API charges") and Remove key run without asking |
| Not walked | #200, #211, #310, #311, #312, #320, #325 (no fix in 0.20.0); AI cases with a real key |

## Team hub, dashboard, users and projects: the two-laptop walk (#281)

The hardware walk for requirements 4, 5 and 6. Two laptops on one LAN, both with the installed **0.17.0** (`Bridge_0.17.0_x64-setup.exe`, release v0.17.0, built from 81ff377). Laptop **A** (Benz) runs the hub and desktop A. Laptop **B** (Revant) runs desktop B and the browser dashboard. There is no third machine, so the dashboard rows use B's Chrome and Edge, not the hub's own machine. Rows are in walking order: some depend on earlier ones. Each row ends PASS, or FAIL with the issue it was filed under (failures found here are filed without asking first, per #281).

**Facts checked in the code before the walk (2026-10-14), which shape the steps:**
- The installed `bridge-engine.exe` cannot serve the hub: `bridge-engine.spec` excludes `bridge_server`, FastAPI and uvicorn by design (the `[server]` pip extra). The hub runs from a source checkout. *(Since 2026-10-23 the sidecar carries the server and Settings › Team › Start a hub runs it; see DECISIONS 2026-10-23.)*
- Hub defaults: `127.0.0.1:8765`. A LAN needs `--host 0.0.0.0`.
- A desktop syncs only the open book: automatically every 60 s, or on **Sync now**.
- **Settings › Team** does not refresh itself. Reopen it to see a new "Last synced" or a new conflict.
- A book is the same book on two machines when its id and the sha256 of its source file match. B must import the identical file and link it **before** making any decision there.
- **Join**, **Link this book** and **Leave the hub** need a local project admin. **Sync now** needs an editor or above.
- Join codes have no expiry and are not single-use. Deleting `admin-join-code.txt` does not revoke the admin code.

| ID | Scenario | Status |
|---|---|---|
| M64 | **Install.** Install 0.17.0 on A and B over any earlier build. Settings shows "Bridge 0.17.0" at the foot of the nav on both. | NOT RUN — 0.17.0 |
| M65 | **Hub on A** (source checkout at 81ff377 or later). From `engine\`: `pip install -e ".[server]"`. At the repo root: `npm run build:dashboard`. From `engine\`: `python main.py --serve --data-dir D:\bridge-hub --host 0.0.0.0 --port 8765`. Expected: it prints "Bridge hub on http://0.0.0.0:8765 -- data in D:\bridge-hub", and `D:\bridge-hub\admin-join-code.txt` holds an `XXXX-XXXX-XXXX` code. Allow inbound TCP 8765 for `python.exe` in Windows Firewall. From B's browser, `http://<A's hostname>:8765/` shows the dashboard's sign-in page. | NOT RUN — 0.17.0 |
| M66 | **Hub as a Windows task.** #281 and the hub review (§7) name a Task Scheduler task (`scripts/install-hub-task.ps1`) with a nightly backup. Expected FAIL: no such script exists in the tree or its history, so file it. | NOT RUN — known gap |
| M67 | **Desktop users, as admin (A).** Settings › Users: **Add a user** (name + Role) → **Add**. **Rename** (Enter commits). Change a role in the select. **Deactivate** another user, then **Show deactivated (n)** lists them. Each action shows a notice. The table reads Name / Role / Status with " (you)" on yourself. | NOT RUN — 0.17.0 |
| M68 | **Users: the refusals.** **Deactivate** is disabled on yourself. Demoting or deactivating the last project admin is refused: "The last project admin must keep that role." / "The last project admin cannot be deactivated." | NOT RUN — 0.17.0 |
| M69 | **Reactivate a user** (#45 acceptance: "deactivate, and reactivate"). Expected FAIL: there is no reactivate control and no engine method, so file it. | NOT RUN — known gap |
| M70 | **Startup name picker.** With two active users, close and restart Bridge. "WHO IS WORKING" / "Pick your name" lists both with their roles. **New name** → "Your name" + "Role" → **Continue** also works. Pick one. Restart again: no picker, because the choice is saved. Record that there is no switch-user or sign-out on the desktop: the picker returns only after `current_user_id` is cleared in `%LOCALAPPDATA%\Bridge\data\settings.json`. | NOT RUN — 0.17.0 |
| M71 | **A non-admin's Users pane.** Picked as an editor: Settings › Users reads "Only a project admin can change this list." Renaming or deactivating anyone is refused. Restore the admin before M75. | NOT RUN — 0.17.0 |
| M72 | **Import progress and Cancel** (A). Import the full IRV Tamil folder. The banner reads "Importing: {phase} (book i of n) … — {pct}%" with a moving bar. **Cancel** → "Cancelling…" → "Import cancelled. Nothing was written." The projects list is unchanged. Import again to completion and record the time for 66 books. | NOT RUN — 0.17.0 |
| M73 | **Projects list** (A). **Open**, **Rename**, **Archive** → the project hides, **Show archived (n)** shows it, **Unarchive**. **Delete** asks "Delete permanently?": Cancel keeps it, Confirm removes it from the list. Use a scratch import. Each row shows "checked a/b ch · reviewed … · aligned … · LQA clean …" and "opened {time} by {name}". | NOT RUN — 0.17.0 |
| M74 | **Assign and My work on one desktop** (A). On the project dashboard, **Assign…** (shown to admins only) → "Assign {book}" with Scope / Assigned to / Since. Set Whole book or Chapter N to a local user. **My work (n)** filters the books. Picked as that user, the top-bar chapter select shows "Ch N ●". A desktop assignment stays local: user ids differ between laptops, so M84 is the cross-machine case. | NOT RUN — 0.17.0 |
| M75 | **Join the hub from A.** Settings › Team: "Hub address" `http://<A's hostname>:8765`, "Join code" from `admin-join-code.txt`, "Your name on the team" → **Join** → "Joined the hub." It shows "Hub" and "Joined as Benz (project admin)". Delete `admin-join-code.txt`. | NOT RUN — 0.17.0 |
| M76 | **Join codes from the dashboard** (B's browser). Sign in with the admin code ("Sign in with a join code from your project admin…") → the header shows "Name · project admin". Users tab: "Invite as" **editor** → **Create join code** → "Join code: …". Do the same for **reporter**. Keep both codes. | NOT RUN — 0.17.0 |
| M77 | **Join the hub from B** with the editor code (B's local user is a project admin). It shows "Joined as Revant (editor)". A wrong code shows "That join code is not valid on this hub." | NOT RUN — 0.17.0 |
| M78 | **Link the same book on both.** Both import the identical SFM (e.g. `08RUTIRVTam.SFM`) fresh. On A, open it → Settings › Team › **Link this book**. On B, open it → **Link this book**: B adopts the hub's id and the book reopens. The negative case on a second scratch copy: make one decision first, then **Link this book** shows "This book already holds decisions made before linking… nothing has been changed." | NOT RUN — 0.17.0 |
| M79 | **A decision reaches the other desktop.** On A, record a decision on a finding (e.g. Ignore on a RUT 1 finding) → **Sync now** ("Sync started."). On B, **Sync now**, then reopen the chapter: the decision shows, with A's name where authorship is shown. Repeat from B to A. Reopen Settings › Team: "Last synced" has moved. Record the time from A's Sync now to the decision showing on B. | NOT RUN — 0.17.0 |
| M80 | **Conflict: visible, nothing overwritten** (requirement 6). With no sync in between, A and B record different decisions on the same finding. Sync A, then B, then A. On each, Settings › Team shows "Conflicts (N)": "Someone else changed a decision you also changed. Yours is kept; theirs is shown here so you can decide again." The row shows the other person's name, decision and time. Each desktop still shows its own decision. **Keep mine** → "Kept your decision." Record N on each side. | NOT RUN — 0.17.0 |
| M81 | **500 decisions in under 30 s on the LAN** (requirement 6). Make 500 decisions on A's linked book, **Sync now**, then sync B. Measure A's push and B's pull separately; the budget is under 30 s. The UI cannot make 500 decisions, and the repo has no script for it: a protocol script is needed first (see the note on #281). The in-process figure was 1.15 s (#80). | NOT RUN — needs a timing script |
| M82 | **Hub unreachable** (requirement 6). Stop the hub (Ctrl+C on A). On B, open, edit a verse, run checks and decide: all work as before, with no wait. **Sync now** → within about 10 s Settings › Team shows "Last attempt: The hub at … could not be reached (…)". Make 3 decisions. Restart the hub → **Sync now** on B → the error clears. A receives the 3 decisions after its own sync. | NOT RUN — 0.17.0 |
| M83 | **Dashboard projects and progress** (B, Chrome and Edge). The Projects tab lists RUT with Book / Checked (x/y ch) / Reviewed % / Aligned % / Assigned to / Last activity, matching the desktops after their sync. **Refresh** updates it. **Export CSV** downloads `bridge-team-progress.csv` with Book, Project, Chapters, Checked chapters, Verses, Reviewed verses, Aligned verses, Language QA clean verses, Assigned to, Last activity. | NOT RUN — 0.17.0 |
| M84 | **Assignment from the dashboard reaches My work.** As admin, **Assign…** RUT → "Chapter 1" to Revant → **Done** → "Saved. Devices pick it up on their next sync." On B, **Sync now**, then reopen the project dashboard: **My work (1)** and "book: … · ch 1: Revant", with "Ch 1 ●" in the chapter select. | NOT RUN — 0.17.0 |
| M85 | **Reporter is read-only.** Dashboard: sign out, then sign in with the reporter code → Projects and **Export CSV** work, with no Users tab and no **Assign…**. Desktop: on B, **Leave the hub** ("Left the hub; nothing on this device was removed."), join with the reporter code, make a decision → **Sync now** shows "… is a reporter and cannot push changes." Then record whether B still receives A's later decisions: the code pushes before it pulls, so a reporter with unpushed rows may never pull. File it if so. | NOT RUN — 0.17.0 |
| M86 | **1366x768.** At 1366x768 and 100% scaling, every screen above shows with no clipped button or hidden field: Settings › Users, Settings › Team (with a conflict listed), the Assign dialog, the name picker, the import banner, the projects list, the dashboard tabs. | NOT RUN — 0.17.0 |
| M87 | **Start a hub from the installed app** (#46, DECISIONS 2026-10-23). On A, not joined: Settings › Team shows **Start a hub** and **Join a hub**, both enabled. **Start a hub** → "Starting the hub…" → within ~10 s "running on this machine", "Others join at http://&lt;A's name&gt;:8765" and a join code. Start is now disabled. Windows Firewall asks once: allow on private networks. `%LOCALAPPDATA%\Bridge\hub\hub.log` holds "Bridge hub on http://0.0.0.0:8765". | NOT RUN |
| M88 | **Join this hub, then link.** On A, **Join this hub** → "Joined as &lt;A's user&gt; (project_admin)", the hosting box stays with **Stop the hub**. Open RUT → **Link this book** → **Sync now** → "Last synced" has a time. | NOT RUN |
| M89 | **A second machine joins.** On B, **Join a hub** → type `http://<A's name>:8765` → within a second **Start a hub** is disabled with "A hub already answers at … Join it instead." Enter A's join code → **Join** → link RUT → a decision made on A reaches B after both sync (as M79). | NOT RUN |
| M90 | **Start disabled when a hub already runs here.** With a source hub already on port 8765 (`python main.py --serve`), open Settings › Team on that machine: **Start a hub** is disabled with "Something on this machine already answers on port 8765, probably a hub. Join it instead."; **Join a hub** works. | NOT RUN |
| M91 | **Stop, close, relaunch.** **Stop the hub** → "Hub stopped.", Start enabled again; B's **Sync now** shows the unreachable error within ~10 s. Start again, then close Bridge on A → `Get-Process bridge-engine` returns nothing and `cargo build` is not blocked (gotcha 13). Relaunch A → the hub comes back by itself, Start disabled. | NOT RUN |

Requirement 6 figures to record with their measured numbers: M81 (500 decisions, seconds), M80 (conflict visible, N on each side), M82 (offline unaffected, and the time for the error to show).

## Automated evidence

- Python: the suite has grown to 1,030 tests as of 0.11.0 (row A01 carries the current
  count and date; the list below is what the 319-test suite covered when this section was
  written and is kept because it names the kinds of evidence, not the total) — Stage 3
  language-aware semantic passage mapping and all alignment cardinalities, conflicts/history/restart/rollback,
  RTL metadata, nested aligned-USFM round trips, versification detection/org-normalization/
  back-versification against the real vendored schema data (including merge/split edge cases),
  a concurrency regression guard for a real GIL-contention slowdown, a whole-book
  names/spelling-consistency check against real uroman + vendored Smart Edit Distance
  (including a bigram-blocking performance regression guard for a real ~24x slowdown found
  that session), alignment corpus statistics (co-occurrence/probability/PMI/SED-boost)
  computed over real completed alignments across a real multi-book collection, including a
  2,000-completed-verse performance measurement, real AI alignment-proposal compilation
  (fake transport, real `compile_link_proposal`/`apply_proposal` logic), a real
  translationWordsLinks resource-layout fix, real translationAcademy content (a genuine
  2.2MB/728-file download, not a fixture) with its own reading-shape fix, `ai.explain`
  against real materialized evidence, and real subprocess-level Paratext/Logos connector
  protocol tests (the Logos ones spawn the actual bundled PowerShell helper).
- Frontend: `svelte-check` reports 0 errors and 0 warnings; production Vite build succeeds;
  `npx vitest run` passes 288 tests across 24 files (279 before the issue #38
  keyboard-parity and Accept/Ignore work).
- Frozen workers: pinned UGNT provenance/Titus tokens, real Wildebeest, Uroman, and Smart Edit Distance load; versification,
  a planted spelling inconsistency, corpus statistics, AI-proposal/explain packaging,
  connector error paths, Project Registry/exact-duplicate reason/count protocol, manual many-to-many
  alignment/export/undo, and USFM duplicate/missing-verse checks pass. A live
  Greek-Room-only review, translation-help list and status calls remain responsive
  in the desktop's first-open request order during the job.
- Windows: the Beta 14 release executable and NSIS installer were produced with both
  verified worker binaries. The installer is
  `Bridge_0.8.0-beta.14_x64-setup.exe` (SHA-256
  `CB202DAF28CBB61E3539BB61A3072B6B4933402AFF2852A9DC79221CBCA38318`).

## Beta 14 artifact provenance — 2026-08-28

- Release source: commit `0668a62` plus the Beta 14 version/provenance release commit.
- Desktop executable: 13,342,720 bytes, ProductVersion `0.8.0-beta.14`, SHA-256
  `6063E6176234AE2DF82020F1A318D8CF1FE839AC9DD9A9EF3B8E3A4F79AC302B`.
- `bridge-engine.exe`: 12,079,239 bytes, SHA-256
  `31038545B4629BEA548EFB3534748B9AFA065397974889D903A949C1D38E633B`.
- `bridge-usfm-checker.exe`: 7,775,480 bytes, SHA-256
  `A2EA8C946A4386B789DD3CA11F3B6D2A01083C02B55017DFAEC91D2590D37E2B`.
- Bundled Stage 3 semantic database: 125,005,824 bytes, SQLite integrity `ok`, SHA-256
  `E7E26E1A0A12A33A75E5DC61201FA0D6F1CF4BA940284D70FB6FD492894DEB2F`.
- Installer: 55,044,246 bytes, ProductVersion `0.8.0-beta.14`, SHA-256
  `CB202DAF28CBB61E3539BB61A3072B6B4933402AFF2852A9DC79221CBCA38318`.
- Source gates: 304 Python tests; 2 Rust tests; 4 focused AI-job navigation tests;
  clean Svelte diagnostics; production frontend and NSIS builds passed.
- Frozen smoke: the exact release-staged workers passed real Wildebeest/Uroman,
  pinned UGNT, versification, names, alignment statistics/proposals, AI packaging,
  connectors, registry/duplicates, responsiveness, alignment/export/undo, and USFM checks.
- Sidecar identity: each `dist`, Tauri staging, and release-staged worker copy is byte-identical.
- Signing: `NotSigned` (the expected Windows warning remains).
- Installed Beta 14 GUI acceptance and exact mapped-span highlighting remain open manual gates.

## Beta 13 artifact provenance — 2026-08-27

- Release source: Beta 12 release worktree plus the contradictory
  pass/Nothing-to-Select selection-consistency hotfix; release commit pending.
- Desktop executable: 13,232,640 bytes, ProductVersion `0.8.0-beta.13`, SHA-256
  `D13F130CFC90A466139844B720102179B5A1CF8DC9614E1F6B2A752E49AD1C65`.
- `bridge-engine.exe`: 27,389,994 bytes, SHA-256
  `FE177B833379DE48115EC2FBC80F27751D303D9207D50720EDAA701A16BEB48A`.
- `bridge-usfm-checker.exe`: 7,775,124 bytes, SHA-256
  `C564FDBFBC6F438FABBF2F51041491C97AD971173836CD36A005EA236F05135E`.
- Installer: 37,259,009 bytes, ProductVersion `0.8.0-beta.13`, SHA-256
  `FBB2C6D796369EBA887717F18760B1CB520F22B7B6DC66C68FA73C72EF8EA1D1`.
- Source gates: 261 Python tests, including 19 focused AI/lifecycle tests;
  2 Rust tests; 4 focused AI-job navigation tests; clean Svelte diagnostics;
  production frontend, local-start smoke and NSIS builds passed.
- Frozen smoke: passed real Wildebeest/Uroman, pinned UGNT, versification,
  names, alignment statistics/proposals, AI packaging imports, connectors,
  project registry/duplicates, first-open live-review responsiveness,
  alignment/export/undo, and USFM checks.
- Sidecar identity: each `dist`, Tauri staging, and release-staged copy has the
  same SHA-256 for its worker.
- Signing: `NotSigned` (the expected Windows warning remains).

## Beta 12 artifact provenance — 2026-08-27

- Release source: committed Milestone 3B.4 issue-resolution lifecycle at
  `d149972`, plus the Beta 12 version and release-documentation worktree.
- Desktop executable: 13,232,640 bytes, ProductVersion `0.8.0-beta.12`, SHA-256
  `F8143B909E1A1D0CD12BE1323E719835971EB0F5F05878559A6A733E8957CA0F`.
- `bridge-engine.exe`: 27,387,912 bytes, SHA-256
  `86ABCD151818C9734CA0D624ED3FE45487565E16F100D2FC7BB762105722AFD3`.
- `bridge-usfm-checker.exe`: 7,775,198 bytes, SHA-256
  `1612DFA1AFB3579365BD3A5A43338AB4E0D48BC109C7E2103F8A1EF6F3CD277E`.
- Installer: 37,256,189 bytes, ProductVersion `0.8.0-beta.12`, SHA-256
  `C5BF9CC0D7E20E037BE859815F93FFCBE0D5B61C2B0660D068533966C6EE18CE`.
- Source gates: 259 Python tests, 2 Rust tests, 4 focused AI-job navigation
  tests, clean Svelte diagnostics, production frontend, local-start smoke and
  NSIS builds passed.
- Frozen smoke: passed real Wildebeest/Uroman, pinned UGNT, versification,
  names, alignment statistics/proposals, AI packaging imports, connectors,
  project registry/duplicates, first-open live-review responsiveness,
  alignment/export/undo, and USFM checks.
- Sidecar identity: each `dist`, Tauri staging, and release-staged copy has the
  same SHA-256 for its worker.
- Signing: `NotSigned` (the expected Windows warning remains).

## Beta 11 artifact provenance — 2026-08-26

- Release source: Beta 11 reference-scoped AI job presentation and stable
  Translation Helps loading worktree based on commit `2377832`; release commit
  pending.
- Desktop executable: 13,063,680 bytes, ProductVersion `0.8.0-beta.11`, SHA-256
  `C9B17ED0A6DF1EB4047930A744F10B113C8E08C32FECC57597CDF299FC34BFEE`.
- `bridge-engine.exe`: 26,450,133 bytes, SHA-256
  `7DD9E883CB9D0B4A6CA137D5B8F4405EED65E0142B9647511BC7BD51771CC2C8`.
- `bridge-usfm-checker.exe`: 7,775,531 bytes, SHA-256
  `F138A4F28CD08E6F1E2D220E34FB133FEC555DF64B32A3F6F0BBF74A417F43F0`.
- Installer: 36,293,094 bytes, ProductVersion `0.8.0-beta.11`, SHA-256
  `1315E9F607731943020E329DD838F438AE9261653BDA1BE580796930E8D8CE11`.
- Source gates: 224 Python tests, 2 Rust tests, 4 focused AI-job navigation
  tests, clean Svelte diagnostics, and production frontend/NSIS builds passed.
- Frozen smoke: passed real Wildebeest/Uroman, pinned UGNT, versification,
  names, alignment statistics/proposals, AI packaging imports, connectors,
  project registry/duplicates, first-open live-review responsiveness,
  alignment/export/undo, and USFM checks.
- Sidecar identity: each `dist`, Tauri staging, and release-staged copy has the
  same SHA-256 for its worker.
- Signing: `NotSigned` (the expected Windows warning remains).

## Beta 10 artifact provenance — 2026-08-26

- Release source: Beta 10 first-open responsiveness and stale-review UX
  worktree based on commit `6656724`; release commit pending.
- Desktop executable: 13,063,168 bytes, ProductVersion `0.8.0-beta.10`, SHA-256
  `8CE4B94F2B99C31EC55896EDCC70550DCFAEF78C6A545F57FC4D2BF54C006D7C`.
- `bridge-engine.exe`: 26,449,028 bytes, SHA-256
  `DF0240A17DF2E05CBA378EA450C7B8016C7F2FA72CF341601F397D2ED33DCEE6`.
- `bridge-usfm-checker.exe`: 7,775,608 bytes, SHA-256
  `A44638F0A447E72015183DE43BBF9FB1F496C21BC05FA959243B01006CEED113`.
- Installer: 36,282,719 bytes, ProductVersion `0.8.0-beta.10`, SHA-256
  `EFFFD91FBB43EFF4D2C7274F3759CFBDBE2DACE2B22B23E71E7E468702CC0A63`.
- Source gates: 224 Python tests, 2 Rust tests, clean Svelte diagnostics, and
  production frontend/NSIS builds passed.
- Frozen smoke: passed real Wildebeest/Uroman, pinned UGNT, versification,
  names, alignment statistics/proposals, AI packaging imports, connectors,
  project registry/duplicates, first-open live-review responsiveness,
  alignment/export/undo, and USFM checks.
- Signing: `NotSigned` (the expected Windows warning remains).

## Beta 9 artifact provenance — 2026-08-26

- Release source: merge commit `4b27e1a` plus the synchronized Beta 9 release
  version and provenance update; release commit pending.
- Desktop executable: 13,062,656 bytes, ProductVersion `0.8.0-beta.9`, SHA-256
  `DB398D349E7E2B302D1490099467D02A312832B8EA01D5933C2B9EDB10E6F1EE`.
- `bridge-engine.exe`: 26,448,619 bytes, SHA-256
  `D468344BDCA5AC58CCF55969BEDFF93B9CD7DD20E28C303F7B70490932112096`.
- `bridge-usfm-checker.exe`: 7,774,839 bytes, SHA-256
  `0AB824EBCE64AC6560291F08728F907486C243678218B05DB57D4E701835D320`.
- Installer: 36,279,732 bytes, ProductVersion `0.8.0-beta.9`, SHA-256
  `9FE8A3FAC79A8462BABCAED8C99A9757515DCCD765D154FF55085E1AB1F4E3F8`.
- Source gates: 223 Python tests, 2 Rust tests, clean Svelte diagnostics, and
  production frontend/NSIS builds passed.
- Frozen smoke: passed real Wildebeest/Uroman, pinned UGNT, versification,
  names, alignment statistics/proposals, AI packaging imports, connectors,
  project registry/duplicates, alignment/export/undo, and USFM checks.
- Signing: `NotSigned` (the expected Windows warning remains).

## Beta 8 artifact provenance — 2026-08-26

- Release source: the current Milestone 3B.3 worktree; commit pending.
- Desktop executable: 13,030,912 bytes, ProductVersion `0.8.0-beta.8`, SHA-256
  `5196691D7F0992CC35D61CDF4C5A04400CD78B752B75ABA47D2138958D3DEA78`.
- `bridge-engine.exe`: 26,445,579 bytes, SHA-256
  `FA422C00490F01CF36B23D66058A714346B3A2533BF39774FCA1EEE79A01E372`.
- `bridge-usfm-checker.exe`: 7,774,770 bytes, SHA-256
  `A117E9E1CA5EFFC8A820DA25799A2E4D663735A9E857455D53F9AB74B161ACC0`.
- Installer: 36,276,624 bytes, ProductVersion `0.8.0-beta.8`, SHA-256
  `D15F4597DF21F2A530CECD8399EA1887D1066DF120F2D271DB0EF439F1411349`.
- Source gates: 218 Python tests, 2 Rust tests, clean Svelte diagnostics, and
  production frontend/NSIS builds passed.
- Frozen release-staged smoke: passed real Wildebeest/Uroman, pinned UGNT,
  versification, names, alignment statistics/proposals, AI packaging imports,
  connectors, project registry/duplicates, alignment/export/undo, and USFM checks.
- Signing: `NotSigned` (the expected Windows warning remains).

## Beta 7 artifact provenance — 2026-08-26

- Release source: the current Beta 7 responsiveness-hotfix worktree; commit pending.
- Desktop executable: 12,931,584 bytes, ProductVersion `0.8.0-beta.7`, SHA-256
  `639589EE09B47EA662ADF5B9CBE414A111A54976116C1CD3268C56736ED9C1BE`.
- `bridge-engine.exe`: 26,418,372 bytes, SHA-256
  `C2B289EB6DADBDF6EA0678FFF411D907A085DEB2392BC1C1CA4BD1281E39640B`.
- `bridge-usfm-checker.exe`: 7,673,735 bytes, SHA-256
  `10DDB375469733B7ABF27905B85CCC0BDB6ADE96A78D1DAB644CE9CD2898406F`.
- Installer: 36,130,801 bytes, ProductVersion `0.8.0-beta.7`, SHA-256
  `D7C0B9A75849D7421881F1768E5F1DE1592297FF1D088948D04537DEA96800E1`.
- Source gates: 213 Python tests and 2 Rust tests passed; Svelte diagnostics
  reported 0 errors and 0 warnings; production frontend and Rust release builds passed.
- Frozen smoke passed against the exact release-staged workers, including a
  `check.listForVerse` request during an active background job followed by a responsive
  `checks.status` call, both within the five-second regression bound. All four executables
  remain `NotSigned`; installed rapid chapter/book-switching retest is pending.

## Beta 6 artifact provenance — 2026-08-25

- Release source: the current Milestone 3B.2 worktree plus the synchronized Beta 6
  version bump; commit pending.
- Desktop executable: 12,931,072 bytes, ProductVersion `0.8.0-beta.6`, SHA-256
  `8A68D9CF964082575F913355247F0B5930FADDEEFD535F25221C4AA399DFA874`.
- `bridge-engine.exe`: 26,419,176 bytes, SHA-256
  `0E2FC9B19AB4250448ADFFEB88D00AF4A19E29C0A7545FF8190A55ED457E65F6`.
- `bridge-usfm-checker.exe`: 7,673,799 bytes, SHA-256
  `1C0D3BE189225AB44565C18240008D2A054FBE94C4E842BB94E86E149E23C56B`.
- Installer: 36,130,368 bytes, ProductVersion `0.8.0-beta.6`, SHA-256
  `88D8176EB6CEF053CE2C8D5BC6C7969F107A209561A22CF2BF0A94CC2E76B9EB`.
- Source gates: 211 Python tests passed; Svelte diagnostics reported 0 errors and
  0 warnings; the production frontend and Rust release builds passed.
- Frozen smoke passed against the exact release-staged workers. All four
  executables remain `NotSigned`; installed GUI/API acceptance remains manual.

## Beta 5 artifact provenance — 2026-08-25

- Release source: Milestone 3A commit `f5d0f28` plus the pending Beta 5 version
  bump and explicit unsupported-`reasoning.effort` compatibility fallback.
- Desktop executable: 12,740,096 bytes, ProductVersion `0.8.0-beta.5`, SHA-256
  `10D6D38E747DCA029289EA5E5045D69D913CAD8189DBC11A56656B946EBFDA3F`.
- `bridge-engine.exe`: 26,407,792 bytes, SHA-256
  `21DDB5A13295B09C31BDEDEA71769C8DCBAD755EC4C3A6134FA64BDFCD46A56A`.
- `bridge-usfm-checker.exe`: 7,673,682 bytes, SHA-256
  `88FC723E2F9EE5D8C7410A2ECE18591118E3DDC3FD722B1452A8C270C914AF8D`.
- Installer: 36,097,566 bytes, ProductVersion `0.8.0-beta.5`, SHA-256
  `A802DF0326E057F7A15C914EAF9E5366A520C3FCD11B5EE34016566318CE6427`.
- The frozen smoke passed against the exact release-staged workers. All four
  executables remain `NotSigned`; installed GUI/API acceptance remains manual.

## Beta 4 artifact provenance — 2026-08-25

### Milestone 3A rebuild

- Desktop executable: 12,740,096 bytes, SHA-256
  `FDF4BFD1ABC3C691422B5A15AA80C2534450B64718969A1DDB6B3D9384FC6ECC`.
- `bridge-engine.exe`: 26,407,679 bytes, SHA-256
  `AF04851F3310452F0936CB93FF265600DD3E1C5466CCC1B4621C7A2BE99710D9`.
- `bridge-usfm-checker.exe`: 7,671,723 bytes, SHA-256
  `3D274F3ECD999154BAEE565172DEBB2E4DB7C3400FD458592917876F02792E83`.
- Installer: 36,086,198 bytes, SHA-256
  `1BCFEEFC7DD970585C2CEF28E1DBFDD752D6F627FC00C9EE633DD7272518DAA8`.
- The `engine/dist`, Tauri binary staging, and release-staged worker copies are
  byte-identical. The frozen smoke imported raw Titus and verified the bundled
  pinned UGNT resource/token path. All four executables remain `NotSigned`;
  installed-GUI acceptance remains manual.

- Release source: current Milestone 2.1 duplicate-classification completion worktree (commit pending).
- Desktop executable: 12,739,072 bytes, ProductVersion `0.8.0-beta.4`, SHA-256
  `CC8617CD06C96E0FDAA5BE9B6373733AB304ECEC549AC081EB5726965D39C2BF`.
- `bridge-engine.exe`: 21,045,827 bytes, SHA-256
  `769E6B25D735B8334FBB8E8893A2281981C049177C828216A7B2FB9BD26999C9`.
- `bridge-usfm-checker.exe`: 7,673,749 bytes, SHA-256
  `91CC1C5E18CDCF0A467DAF3FE6ED79EE553D3E9C39213987FE8CFB35A62A86E1`.
- Installer: 30,672,848 bytes, ProductVersion `0.8.0-beta.4`, SHA-256
  `256466811DBD80B9363B04E52B621CDF3E735EBFB1898D1889DD39E98776AC77`.
- Exact release-staged workers passed the enhanced frozen smoke. The app, workers,
  and installer remain `NotSigned`; installed GUI and native drag-and-drop acceptance
  remain manual release gates.

## Beta 3 artifact provenance — 2026-08-25

- Release source: current Milestone 2.1 worktree (commit pending).
- Desktop executable: 12,733,952 bytes, ProductVersion `0.8.0-beta.3`, SHA-256
  `6B2889A8F06B519AA21F2CAC3CEE42CE8FBDA82DD6723E1CA4A5C98FB2361B54`.
- `bridge-engine.exe`: 21,044,442 bytes, SHA-256
  `20611103C4280E3C43FD3E5DD78B5CCF337E7D11CE051E7CE60EF989139DD020`.
- `bridge-usfm-checker.exe`: 7,673,012 bytes, SHA-256
  `D3A103E8CF51CA5A60FCFE9929277989BBAC083B05569452DB5ED4C418164B37`.
- Installer: 30,665,068 bytes, ProductVersion `0.8.0-beta.3`, SHA-256
  `DF27F012ADDC630E04DDDF919F3A38D4ED5982011F34665D51E7ADE8886C4205`.
- The enhanced frozen-worker smoke passed against the exact release-staged workers,
  including Project Registry and exact-duplicate classification. The app, workers,
  and installer are `NotSigned`; installed GUI and native OS drag-and-drop acceptance
  remain manual release gates.

## Beta 2 artifact provenance — 2026-08-25

- Release source: `a7a0747` (`chore(release): bump Bridge to 0.8.0-beta.2`).
- Desktop executable: ProductVersion `0.8.0-beta.2`, SHA-256
  `16C0DB7D96BC3B003C323E58FD850AD02BE2761DA7DDD42FF26197F3F688D092`.
- `bridge-engine.exe`: 21,031,375 bytes, SHA-256
  `5DD3B2962192AF65E3BC32FCE274018CB0AA9CA6FEA566AF26F550243261D2C6`.
- `bridge-usfm-checker.exe`: 7,673,124 bytes, SHA-256
  `C8EB228675EA875E6827E8B92F728D7CE1F72452CE6E40DDBDCB45402CCA8E5E`.
- Installer: 30,644,707 bytes, ProductVersion `0.8.0-beta.2`, SHA-256
  `9CC512F8F3BAA18B4CB93A61FA8CB51651038A8D1DEC788D07043700EDBABB03`.
- The enhanced frozen-worker smoke test passed against the exact release-staged
  workers. Installing and clicking through this newly produced Beta 2 NSIS artifact
  remains a manual acceptance step; the 2026-08-21 acceptance below was Beta 1.

## Windows acceptance test — 2026-08-21

- Installer launched successfully.
- A real 66-book Bible imported successfully in approximately four minutes.
- Real check progress, Cancel, Retry, Dismiss, verse navigation, decisions, and verse editing
  were exercised successfully.
- Acceptance feedback led to a fixed-width progress layout, selected-verse scroll-to-top,
  explicit decision-save confirmation, visible post-edit rechecking, and export access before
  review completion. These five UI refinements require one short installed-build retest.

## Release rule

P0/P1 failures in A, I, D, or E block the stabilization release. Manual-only
and unavailable-platform rows may remain blocked only when recorded explicitly
in the release notes with an owner and follow-up milestone.

### 2026-10-27 — #358 NTB outbox supplement (source engine, connector 0.8.1)

A26 supplement: the full connector compiled/installed with Paratext closed; Paratext 9.5.110.1
loaded 0.8.1 and `get_state` listed NTB by its linked Guid. M17 outbox retry and the #358 restart
scenario passed against real NTB: queue create/reply/resolve offline, restart the engine with
statuses/errors intact, reopen Paratext, normal navigation polls flush, retry the same ids with
no extra send or duplicate file comments. This is source-engine/plugin evidence, not a desktop
card acceptance or a pass for M20's separate automatic-recheck lifecycle scenario.

File evidence: `Notes_Yesu Selva Benz.xml`, create `178180fa` (PSA 1:1,
`2026-10-27T13:06:54.5157134+05:30`); reply on `dff9683d` (PSA 1:2,
`2026-10-27T13:06:48.1712332+05:30`); native resolve on `17f9f8bb` (PSA 1:3,
`2026-10-27T13:06:56.5637349+05:30`, Status `deleted`). Each create/reply footer occurs once;
exactly one resolve comment. The create exercised the footnote-repeat context fix.

Held: desktop walk/screenshots (stale Windows automation state); user cleanup of the above
threads and prior `565d540e` before Send/Receive; full engine gate (three failures outside the
Paratext paths, details in BUILD_LOG). No issue closure or release-readiness claim.

Follow-up on 2026-10-27: Benz confirmed all four test threads removed through
Paratext before Send/Receive. Desktop acceptance now passed on an isolated synthetic
Titus/Notes fixture, comparing installed 0.21.0 with the newly compiled bundled debug
app (1282x824): open-thread actions present, resolved Paratext state displayed,
explicit Mark resolved in Bridge updates the card, exactly one persisted
`resolved_from_paratext` event, no send/outbox row, and a repeated request refused.
Screenshots: `D:\Claude Lab\Claude outputs\qa-0.21.0\2026-10-27-codex-358`.
`tauri dev` itself was not verified (blank webview/Vite timeout); the bundled build
was used. M20's separate automatic-recheck recovery remains NOT RUN. Final gate
results and the unrelated intermittent progress-count failure are recorded in BUILD_LOG.

Final #358 gate: [CI on `c2bd236`](https://github.com/Bridgeconn/bridge/actions/runs/40480265616)
passed the full Windows Python suite (5,655 passed, 2 skipped, 3 xfailed), frontend,
foreground latency and both human-label accuracy gates. #132, #358 and #353 are
closed; the #358 and #353 board items are Done. This does not change the NOT RUN
status of M20's separate automatic-recheck recovery scenario.


### 2026-10-30 — #414 spelling packs for the seven additional languages

Source: 43 focused tests passed; the final Book words/review flow gate passed
8 tests after the missing-corpus-count UI integration. All twelve packs load
through the real scanner. Frontend: check 0 errors/warnings, 1,046 tests passed,
production build passed.
Full engine run: 5,696 passed, 3 xfailed, 2 failures from pre-registration
assertions (Marathi canonical code and Bengali pack availability). Both
expectations are updated; the complete Language QA service module rerun passed
298 tests. The full suite was not repeated after these test-only updates.
Genesis 1 was scanned read-only in Assamese, Bengali, Gujarati, Kannada,
Marathi, Nepali and Telugu. The measured dictionary-miss counts and substantial
coverage gaps are in LANGUAGE_QA_PACKS.md; these are not native-labelled errors.

Frozen: isolated PyInstaller pair built; expanded smoke passed, including the
new Marathi dictionary plus existing Hindi/Tamil checks. Desktop **NOT RUN**:
open each new-language project,
confirm the selected pack/coverage, inspect marks and raw Unicode spans, add an
accepted word to Dictionary, Ignore a candidate and reopen, and confirm that
existing Hindi/Tamil checks still appear. No new linguistic accuracy sign-off:
each language still needs native-labelled correct and incorrect examples.


### 2026-10-30 — #417 provisional AI review during normal work

Source: 32 importer/flags/authorization tests passed on the final importer;
true code-point spans, verse bridges/segments, unsafe chapter keys,
source/project changes, untrusted provenance and repeat imports covered.
The actual review packet has 111 matching source questions; real dispatcher
Ruth replays across 12 languages imported 21 matching cases, reimported
none, and wrote no Scripture or learned fixes. Full engine result is recorded
in BUILD_LOG. Frontend: check 0 errors/warnings, 1,048 tests passed,
production build passed.

Frozen: isolated final engine built and expanded smoke passed, including
preview/import and no learned fix/Scripture write/recreated resolved case.
Desktop NOT RUN: open a matching book, go to Language QA > Flags, preview
the D-drive AI review JSON, check scope/staleness counts, import, inspect
inline flags, record a conclusion, keep an uncertain question open, resolve
and reopen another, and repeat import without resurrecting deleted cases.
The installed app was not replaced.

Native accuracy remains PENDING. R1 was confirmed AI-assisted; neither the
44 reported errors nor the other AI verdicts are native ground truth. No new
grammar rule, precision promotion, approved dictionary word, ignored finding
or automatic Scripture correction was introduced. A resolved flag is only
a recorded review outcome, not linguistic certification.

Final #417 full engine gate: 5,709 passed and 3 xfailed; the final targeted
32-test gate covers the later import validation cases. Frozen final rebuild
and smoke pass. Native and installed desktop rows remain pending as above.

## App updater (#321, 2026-11-02)

| Layer | Gate | Evidence |
|---|---|---|
| Source | Default-on persisted opt-out; scheduler/manual checks; stale-download rejection; signed Windows release manifest | Final combined checkout: Svelte check 0 errors/warnings, all 1,102 frontend tests, 18 Rust tests, and 5 settings tests passed. Earlier full Python run had 3 failures, all passing serial retry; see BUILD_LOG.md for exact results and build/manifest checks. |
| Frozen | Rebuilt sidecar settings/protocol smoke | PASS: both sidecars rebuilt; full smoke passed on retry after an initial timeout under concurrent test/build load. |
| Desktop | Install updater-enabled version, publish a newer signed stable release, verify download and install on normal exit, both sidecars replaced and project/review/settings retained | NOT RUN: requires release signing credentials and two real installed releases. |
| Failure/opt-out | Offline or invalid signature never installs/blocks work; opt-out cancels staging even mid-download; manual checks remain available | Source policy tests; actual installed/network cases NOT RUN. |

Windows only for in-app installation. macOS/Linux installers remain manual.
The first updater-enabled installer must be installed manually. Signing setup is
in DEVELOPER_SETUP.md; a green source suite is not updater release acceptance.


## Detached review notes queue (#450, 2026-11-03)

| Layer | Gate | Evidence |
|---|---|---|
| Source/frontend | Organized layout, draft transfer/recovery, preview invalidation, project-switch event rejection and editor refresh | Full run: 1,121 tests / 110 files passed; focused queue/window/guard: 23 passed; last queue/host refinement: 21 passed. Svelte check 0 errors/warnings; final application/dashboard production builds passed. |
| Source/engine | Old queue requests cannot act on a new project | Six dispatcher precondition regressions passed. Full engine: 5,836 passed, 3 xfailed, one Paratext closure failure that passed isolated retry; full run is not a clean pass. See BUILD_LOG.md. |
| Shell | Compilation and existing Rust unit tests | Final cargo check and all 18 Rust tests passed after the resumed desktop check; hidden-window native debug/no-bundle build passed. |
| Frozen | Rebuilt engine/checker pair, wrong-project write refusal and current-project read | PASS: expanded smoke passed; stale request changed no Scripture bytes. |
| Desktop/layout | Review content and persistent actions at 1366x768 | PASS for sampled English content: embedded and detached layouts observed on synthetic UIQA450 with a separate app identifier/profile; fixed footer and grouped columns visible. Long Tamil/RTL and resizing/DPI still pending. |
| Desktop/final design | Detach/return, main editor usable, saved-text refresh, confirmations, draft preservation, close/reopen and normal exit | PASS on resumed synthetic UIQA450 no-installer build: editor navigation and edit controls remained usable; draft survived docking; detached apply and checked revert refreshed editor text; Revert confirmation visible; native close/reopen reused one window and retained Reports tab; normal main exit closed both windows and sidecar. See BUILD_LOG.md for evidence boundary. |
| Two monitors/DPI | Move to second monitor; resize; disconnect/reconnect; recover visible placement | Physical second-monitor use PASS, reported by Benz with screenshots; visible Tamil content and accessible footer accepted by Benz. Mixed-DPI transitions and monitor disconnection/reconnection NOT RUN. Native Paratext writes and installed release-package acceptance also NOT RUN in this task. |

## Alignment workspace (#447, #448, #381, #449, #451, 2026-11-03)

| Layer | Gate | Evidence |
|---|---|---|
| Source/frontend | Follow/pin, deferred navigation, stale project events, word/cross-verse structure, source ordering and chapter reset confirmation/progress | Full run: 1,132 tests passed; final window/host tests: 3 passed. Final Svelte check 0 errors/warnings and application/dashboard production builds passed. |
| Source/engine | Reset native groups, links and nulls; affected partners; stale preview refusal; combined undo; interrupted reset/group restoration; arbitrary source-member separation; chapter progress/cancel/resume | 12 dispatcher regressions passed. Full suite: 5,848 passed, 3 xfailed, one Language QA progress failure (#455); isolated retry passed. Full suite is not a clean pass. No golden changed. |
| Shell | Existing-engine auxiliary window compilation and Rust regressions | cargo check and all 18 Rust tests passed. |
| Frozen | Rebuilt engine/checker pair; source separation, reset cross-verse links and combined undo over the real protocol | Expanded smoke passed. See BUILD_LOG.md for final rebuild evidence. |
| Native desktop | Detach/dock, editor usability, Follow/Pin across verses/books, main exit, second-monitor movement, close/reopen and placement recovery | NOT RUN: Windows helper initialization/list-apps timed out; browser fallback failed kernel initialization. #450's prior acceptance is not evidence for this new window. |
| Layout/scripts | Move/resize/dock each area; Reset layout without alignment changes; uniform Greek/Hebrew/Aramaic cards, long glosses, RTL, narrow screens, zoom and mixed DPI | Component structure/logic checked; actual painting and physical monitor behavior NOT VERIFIED. These checks remain acceptance work before release. |
| UI feedback refinement | Compact uniform cards, complete gloss hover, mixed horizontal/vertical docking with dividers/free floating, direct separation of a middle source card in both views | Full frontend: 1,148 tests / 117 files passed; final docking interaction tests: 3 passed. Svelte check 0 errors/warnings; production builds passed. DOM/geometry tests cover docking and content-preserving reset; actual desktop painting and pointer interaction NOT VERIFIED because UI tooling could not initialize. |

## Startup visibility regression (#315, #435, 2026-11-03)

| Layer | Gate | Evidence |
|---|---|---|
| Shell | Compile and existing Rust regressions after excluding saved visibility from window restoration | PASS: `cargo check --offline`; all 18 `cargo test --offline` tests passed outside the restricted sandbox. The initial two shutdown-test failures were sandbox restrictions on `taskkill`; no tests were weakened or skipped. Fix: daf1e3f. |
| Installed desktop | Restart with saved `main.visible=true`: only the 480×220 splash appears until ready; failure/Retry and splash-close reveal the main window; remembered geometry remains usable after monitor changes | NOT RUN for this fix. Historical startup acceptance does not verify the new window-state interaction. Issues remain open for acceptance. |

## Quotation rules and reference evidence (#456, 2026-11-04)

| Layer | Required evidence | Status |
|---|---|---|
| Source engine | Config validation, nesting/apostrophes/USFM spans, Matthew 5–7, reference styles and missing-both-marks evidence, exact bridges/segments and ambiguous correspondence, lazy collection persistence, role/path guard and invalidation | Prior revision 0c78c55 passed CI's complete suite: 5,860 passed, 2 skipped, 3 xfailed. Quotation precedence repair 409c6b2 passed the complete local suite: 5,881 passed, 3 xfailed, exit 0 (four workers, 31m36s), plus 56 focused tests and unchanged Malayalam/Hindi/Tamil human-label gates. New CI is pending. #464/#465 retain the separate parallel-load investigations. |
| Source frontend | Settings scope/preview/save/reset/error, dedicated Quotations filter and expandable reference evidence; check/test/build | PASS: Svelte 0 errors/warnings; all 1,152 tests in 118 files; app/dashboard production builds. |
| Frozen pair | Build the isolated engine/helper and run `scripts/smoke_sidecars.py`, including quotation settings/save, Matthew 5–7 and local reference evidence | PASS: isolated final engine/helper built and complete smoke passed. Installed app untouched. |
| Installed Windows | At 1366×768, configure target/reference styles, navigate both finding types and evidence, save/restart/reset, cross chapters, unavailable reference, reporter refusal and collection/lazy-book scope on real multilingual projects | NOT RUN. Source/jsdom/frozen checks do not establish desktop acceptance. |

## Coordinated workspace UI (#457-#463, #415, 2026-11-04)

| Layer | Required evidence | Status |
|---|---|---|
| Source/frontend | Per-user/project/collection restoration and recency, exact verse keys and sibling locations, corrupt snapshots/reset, content-preserving docking, keyboard menus/cancellation, native event isolation/stale guards and language-aware About | PASS: all 1,172 tests / 122 files; focused final interactions 62 passed; Svelte 0 errors/warnings; final app/panel/dashboard production builds passed. No snapshot/golden was regenerated. |
| Shell | Existing single-engine auxiliary windows compile, closed panel inventory, normal process shutdown | PASS: `cargo check --offline` and all 19 Rust tests outside the restricted sandbox. |
| Native debug desktop | Recent open, resize hit testing, sticky centered header, floating, detach/redock, stacked layout and reading offset after project reopen and process restart | PASS on sampled Tamil Philemon: 440-to-384 px QA resize; native QA displayed findings and redocked; stacked QA above Scripture and verse-3 reading offset survived restart/reopen. Existing word alignment detached/redocked; detached Source displayed Greek, navigated the main editor to verse 4 and redocked. Normal main exit stopped the sidecar. |
| About content | Effective language/pack, explicit override/off/common/unavailable and stale configuration replies | Source tests PASS for language/override/common/off and late replies. Native Tamil popup observed with `ta` / `ta-irv`; other language modes were not manually exercised. |
| Fourteen UI refinements | Compact matching headers, leading move grips, one-pixel seams/cursor-only resize hover, compact alignment title/actions, coverage in About, conditional Pause/Resume, Quotations in Kinds, upper-left red badges, retained check choices, Settings Diagnostics and sync icon | PASS: final 1,176 tests / 123 files, Svelte 0 errors/warnings, app/panel/dashboard builds. Native Tamil Genesis with Hebrew source observed: headers/actions, seams, badges, About coverage, completed-scan Pause absence, Settings Diagnostics/Escape and retained five-check selection after reload. Fresh-profile default and session reinitialization tested in source. Actual signed-package reinstall was NOT RUN. |
| Remaining desktop/release | Physical out-of-window drag, full actions in each detached editor panel, review-queue window regression, long RTL/narrow layouts, mixed DPI, monitor disconnection, installed package | NOT RUN in this task. Reusing existing window behavior and passing jsdom tests do not establish these acceptance rows. Engine/frozen quotation limits in the preceding section remain applicable. |

## Several reference tabs and the panel header (#519, 2026-11-24)

| Layer | Required evidence | Status |
|---|---|---|
| Source engine | `languageQa.reference` with `folder`: reads that folder with origin `viewer`, leaves `reference_bibles`, `settings.get` and the Language QA binding alone; a wrong type refused, a missing folder reported with Change still possible; a hub request refused; a reference text in use not pushed out of the cache by other folders | PASS: `tests/service/test_language_qa_reference.py` with the two quotation-rules files, 40 passed. The full engine suite was NOT RUN locally (three Python files changed); CI runs it on the pull request. |
| Source frontend | Rail button: opens the project's reference when none is open or added, otherwise the list (open badge, reopen a closed one, bring a separate window forward, Add new reference, Remove, four at most); a reference tab named after its reference; an added tab reads its own folder and never calls `languageQa.setReference`; a folder chosen in a separate window reaches the main window; saved layouts and workspaces from before load with their reading place; folders per project; the header's one tool on all four panels | PASS: Svelte 0 errors and 0 warnings; 1,492 tests in 146 files; production build. |
| Shell | Three more declared panel windows; `PANELS`, `tauri.conf.json` and the startup skip list name the same windows; `focus` action | PASS: `cargo check`; 22 `cargo test` tests, the inventory test among them. |
| Frozen pair | Build both sidecars; `scripts/smoke_sidecars.py`; the folder read against the frozen engine over stdio | PASS: smoke passed; a seven-step stdio check of `languageQa.reference` with a folder passed against `engine/dist/bridge-engine.exe`. |
| Desktop, 1366×768 | Header on Source, Reference, Paratext and Review: one row, the title cut first, "follow" loses its word when narrow, the Move to separate window icon. Fresh project: icon opens the empty tab; choose a folder; the list with "open"; Add new reference; four tabs side by side; a fifth refused. A closed added tab stays in the list and reopens; Remove frees its place. Each reference to a separate window and back; brought forward from the list without moving; a folder chosen inside a separate window sticks. Reopen the project and switch books: tabs and folders return. Language QA's reference unchanged after using added tabs. Start-up time with three more hidden windows, and verse navigation speed | NOT RUN. jsdom lays nothing out and opens no window. |

## Proofreading by book, the Proofreading tab, Accept and Reject, the per-book hold (#528, 2026-12-01)

| Layer | Required evidence | Status |
|---|---|---|
| Source engine | Workbench v13 to v14 (`proofreading_decisions`); `proofreading.decide` and `proofreading.rows` with rejections that survive a new run; a finished book's report readable during a run; progress inside one book; a cancel that does not wait for the request in hand; a run that holds only the books it has still to read (`unfinished_books()`), with a check job, Collection QA and an AI review refused during any run and a decision refused for a book still to be read; a book's run recorded before it is shown done | PASS: the complete suite in CI on the tagged commit `e653cbc`, 6,151 passed, 2 skipped, 3 xfailed, after one re-run (the first run's suite passed too; the Language QA latency gate after it failed once on a slow runner, BUILD_LOG 2026-12-01). Also green on the #530 head and on its merge commit. Locally the full suite was run twice during the work: 6,128 passed with 15 failed (three were tests pinning the workbench at v13, corrected and re-run with their folder), then 6,148 passed with 12 failed. The twelve are the Stage 3 failures expected on that machine. |
| Source frontend | A book's Proofread and report icons on its dashboard row; the report in the card with Export, the workbook, Proofread again (asks first, names the cost) and close; a report row opens its verse; the Proofreading tab (chapter first, Show all, filters, More and Less, the quoted words lit from outside the verse text); Accept into the verse, heading and introduction editors, with the proposal placed only when the quoted words stand exactly once (an overlapping repeat counts as a second place); Reject, the Rejected list and Restore; the book strip's spinner and ring; what a held control says; AI review refused during a run in the Review panel and in the verse menu | PASS: Svelte 0 errors and 0 warnings; 1,617 tests in 155 files; production build. |
| Shell | No Rust file changed; `proofreading.decide` is one small write and has no timeout arm | PASS: `cargo check` (in a target folder of its own, the development app being open) and 23 `cargo test` tests on the tagged tree; the Rust job in CI on the same commit. |
| Frozen pair | Build both sidecars; `scripts/smoke_sidecars.py`; the toolkit's ten tool calls from the frozen exe | PASS for what the smoke test covers: locally on the pair built on 2026-11-30 (the engine as far as Reject), and in `release.yml` run 46525335598 on Windows, macOS and Linux at the tagged commit. The smoke test starts no proofreading run and does not call `proofreading.decide`, so the run-time behaviour in the first row has never been exercised frozen. |
| Upgrade from 0.27.0 | A project made by the 0.27.0 engine, with an edit, a check, a terminology rule, two stored proofreading findings and a lazy sibling, opened by the new engine | PASS from source (BUILD_LOG 2026-12-01): backup `pre-workbench-v14-<stamp>` first, v14, no table lost a row, no project file outside Bridge's folders changed, Reject and Restore on the old findings, the lazy sibling opens as v14; the 0.27.0 engine then refuses the project ("Workbench schema 14 is newer than supported v13"). NOT RUN: the two installers, the in-app update, one of the team's real projects, two devices on different versions through a hub. |
| Desktop, development build | The dashboard row and card, the tab, the highlight, Accept in each editor, Reject and Restore | Reported working by Joel, round by round, on `npm run tauri dev` (2026-11-30 and 2026-12-01, with screenshots for the first rounds). What he exercised in each round is in BUILD_LOG, not itemised here; no check at 1366x768 is recorded. The sidecars he ran were built before the last three engine changes, so the next row was not part of it. |
| Installed Windows, 0.28.0 | (1) A one-book run: the bar moves while the book is read. (2) Cancel answers within a second or two. (3) A two-book run: when the first is done its report icon is there at once, its report opens, the book opens and can be edited, and Reject works on it while the second is still read. (4) In that finished book during the run, AI review is greyed out in the Review panel and in the verse's right-click menu, and both say the run is using the AI. (5) One of the team's real projects, installed over 0.27.0, opens with its work kept | NOT RUN. The installer is drafted, not installed by anyone. |
| Known limits | A Review panel in its own window does not refresh the Proofreading tab when a run ends. A typed "3a" inside a bridge "3-4" lands on the bridge's first verse. Whether a proposal was taken is read off the text, so for a heading or an introduction line it is a guess. Rejections stay on one computer | Stated in the release notes or in DECISIONS 2026-12-01; none is tested as a requirement. |

Proofreading findings themselves remain unvalidated (CLAUDE.md, #505): every
test above uses a scripted reader.

## The Review panel's other tabs in the Proofreading tab's look (#529, 2026-12-01)

| Layer | Required evidence | Status |
|---|---|---|
| Source frontend | Greek Room, Language QA and its inner tabs, AI review and the translation helps on the same cards and standard buttons; Language QA's rows of text buttons as icons with tooltips; the flag dialog, the occurrences popup and a finding's history in the same look; no behaviour changed | PASS: Svelte 0 errors and 0 warnings; the full Vitest run (1,617 tests in 155 files on the merged tree); production build. |
| Engine, shell, frozen | Nothing changed: against `main` after #530 the branch touches no Python and no Rust file | Not applicable. |
| Desktop, 1366x768 | All of it, since all of it is how things look: each tab's cards and buttons, the icon rows and their tooltips, the three popups, long Tamil text in a card, a narrow panel, a panel in its own window | Reported working by Joel on the development build (2026-12-01); no itemised check at 1366x768 is recorded. Text contrast of the app's shared colour tokens, raised by a review bot on both pull requests, was NOT looked at: it is a design pass of its own. |
