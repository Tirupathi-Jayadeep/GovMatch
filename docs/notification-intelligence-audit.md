# GovMatch notification intelligence audit

**Phase A · 29 December 2026 · local Django workspace · before implementation**

## Decision

Keep Django, PostgreSQL, the existing download controls, immutable source files and human publication gate. **Do not use the current golden score to authorize automatic eligibility or publication.** The evaluator can pass absent criteria, the generic parser can transfer conditions between posts, and the three historical test labels point to different documents from the ones they describe. None of the available field labels in the main research inventory have independent approval.

This audit inspected the working tree, ran the existing tests, queried aggregate counts in a read-only PostgreSQL transaction and replayed retained PDFs in memory. No applications were submitted, notices approved, source files replaced or candidate decisions written. Tests used isolated databases. Source access observations come from the latest archived local run, not a new crawl. This report contains no candidate data.

### Findings by confidence

| Status | What the evidence establishes |
|---|---|
| Verified | Bounded retrieval, PDF validation, raw-text retention, pending staging, edition-specific extraction, reviewed publication, stored-decision history, owner-scoped eligibility and a separate staff audit path exist. The tests and replays below exercise those paths to different depths. |
| Partial | Multi-post separation, tables, age windows, qualifications, alternatives, relaxation, application deadlines, amendments and evidence links work for selected formats or editions. They do not share a complete field-level evidence model. |
| Missing in the active pipeline | General four-state requirement semantics, per-value provenance with human edit history, automatic OCR with quality gates, a general field-scoped amendment ledger and a released independent accuracy benchmark. |
| Unverified | Real-world eligibility error rates, exhaustive source recall, generalization to new layouts, regional-language accuracy, and the correctness of any disputed reservation allocation. An accessible official domain does not establish complete discovery. |

## 1. What happens to a notification

1. **Select sources.** [Settings](../config/settings.py), [core registry](../recruitment/core.py), [adapter registry](../recruitment/ingestion/scrapers/__init__.py) and [runner](../recruitment/ingestion/runner.py) distinguish configured feeds from installed adapters. The management command and [daily task](../scripts/daily_ingestion.py) use the same runner. A PostgreSQL advisory lock limits overlapping runs. Attempts retain counts and error codes. A failed source can coexist with successful ones.
2. **Discover listings.** [Core adapters](../recruitment/ingestion/scrapers/core.py) use selectolax, source-specific URLs, restricted document hosts, listing metadata and hashes. SSC reads paginated JSON and checks attachment binding. Some extended adapters use HTML links and title heuristics. A ScrapedItem can carry listing dates and application links. Inferred publication dates are excluded from part of the deduplication key, but their provenance is not a general dated-evidence record.
3. **Select and download.** [Classification](../recruitment/ingestion/classifier.py) can skip results and admit cards before retrieval. The runner deduplicates observations within a run and caps items. [SafeHTTPClient](../recruitment/ingestion/http.py) uses httpx, HTTPS and host checks, public address validation, robots rules, redirect checks, retries and size limits. [Download](../recruitment/ingestion/pdf.py) checks the final document host for core sources. [PDF validation](../recruitment/validators.py) checks the signature, 50 MiB limit, parseability, encryption, page count, embedded files and active content. Good transport and structurally valid PDF bytes say nothing about role accuracy.
4. **Extract text.** PyMuPDF native text is the active reader. Extended extraction reads up to 25 pages and joins them with blank lines. It rejects an oversized text result. Core reading returns up to 200 pages, stops before the configured 2,000,000-character ceiling and retains page boundaries using form feeds. It returns the true page count separately. The generic path lacks a durable complete-page coverage record. No production OCR fallback was found.
5. **Construct drafts.** [prepare_item](../recruitment/ingestion/persistence.py) canonicalizes URLs, computes a content digest and derives an ingestion key from evidence and listing metadata. It branches by source. [Core staging](../recruitment/ingestion/core_evidence.py) recognizes selected document hashes, official URLs and page anchors. Unknown editions may become low-confidence document placeholders with up to three passages per field. These passages are search aids. AP district records have a separate review path, APCRDA a validated contract extractor, and other extended sources use [Pydantic models and regex heuristics](../recruitment/ingestion/extractor.py). The generic parser caches up to 128 text digests. Generic predictions require review regardless of predicted confidence.
6. **Store before review.** [Persistence](../recruitment/ingestion/persistence.py) uses model validation, duplicate checks and a transaction with a source row lock. It saves a uniquely named private PDF, a pending Notification and its Post rows. It removes the newly written file on handled transaction failure. Storage is outside the database transaction, so crash recovery still needs integrity checks. The ordinary ingestion path does not publish. Existing duplicates can return the previous record without replacing old staff work.
7. **Review and publish.** [Readiness](../recruitment/readiness.py) checks legacy status, placeholders, unresolved criteria, versions and source-specific requirements. Core scraped publication rechecks document bytes, page coverage and quoted evidence. Some missing dates or education fields are warnings in other paths. [Review](../recruitment/review.py) locks records and checks the expected fingerprint when an actor is supplied. Actor-backed decisions write a Django admin log with evidence fingerprint. The service also accepts actorless calls. It is not a complete before/after edit ledger.
8. **Match and record.** [Discovery](../eligibility/dashboard.py) filters reviewed current notices, screens profiles and hydrates selected results without writing candidate decisions. [Services](../eligibility/services.py) recheck ownership and publication under lock, then persist an EligibilityResult per profile and post with DecisionVersion history. The [evaluator](../eligibility/evaluator.py) distinguishes eligible, not eligible and check. [Pathways](../eligibility/pathways.py) and [counsel](../eligibility/counsel.py) provide specialized checks. [Alerts](../notifications/services.py) have separate relevance checks. None of these controls can reconstruct a condition missing from the structured evidence.
9. **Audit separately.** [Core audit](../eligibility/core_audit.py) verifies pending PDF digests, re-extracts text, checks page clauses, reconstructs draft roles and combines them with reviewed supplements and separate source observations. [Unattended verification](../eligibility/unattended.py) checks controls, synthetic previews and allocations. These drafts are separate from approved candidate vacancies. An audit hit must never be counted as a published role or a correct candidate decision.

## 2. Source and evidence coverage

The configured core scope has eight feeds in five categories. The registry also contains SSC, RRB, IBPS, TNPSC, APCRDA and 24 district adapters outside that scope. Registered alternatives are not evidence of scheduled coverage.

| Category | Active feeds | Verified implementation and limits | Last local recovery, 29 December |
|---|---|---|---|
| UPSC | UPSC_FEED | CMS listings, RSS reconciliation, selected Gazette and indexed advertisements. A listing can lack the application document. | Partial, including a missing exam document |
| SSC | SSC_BOARD | Notice-board pagination, full and recent monitoring, departmental staging and a separate pinned Phase XIV evidence index with selected corrections. | Six matching items already stored. Recent watch succeeded. |
| Railway | RRB_CEN, RRC_NER | Regional discovery plus [Annexure B](../recruitment/ingestion/railway_annexures.py) checks against selected editions, tables and totals. The JE FAQ cannot establish allocation. | Regional discovery blocked. Six annexure editions in the audit, JE FAQ only |
| Banking | IBPS_CRP, SBI, BOB | Cycle-specific IBPS tables, supplements and registration observations. SBI registration is distinct from an advertisement. | IBPS succeeded, SBI returned not found, Bank of Baroda blocked |
| APPSC | APPSC | Edition-specific transcription, group notices, rosters, selected deadline changes and supplements. | Successful listing pass |

The extended [RRB](../recruitment/ingestion/scrapers/rrb.py) and [TNPSC](../recruitment/ingestion/scrapers/tnpsc.py) adapters inspect links. [IBPS](../recruitment/ingestion/scrapers/ibps.py) also parses dates and follows internal categories. Their listing support does not imply a parser for every underlying PDF. No fresh availability claims are made for these disabled sources.

### Stored rows versus present-day replay

The local database contained 161 notifications and 256 posts. Four notices were approved, 157 pending. Only one current approved post matched the core recommendation scope before checking open dates. All 88 core scraper records were pending. Zero persisted eligibility results pointed to these 88 notices. Historical imported and manual records are a different population.

| Source | Stored notices | Stored posts | Placeholder posts | Replayed notices with roles | Supplements | Replayed role rows | Notices with changed role-name lists |
|---|---:|---:|---:|---:|---:|---:|---:|
| SSC_BOARD | 6 | 11 | 5 | 1 | 5 | 6 | 0 |
| APPSC | 32 | 61 | 31 | 19 | 13 | 88 | 18 |
| IBPS_CRP | 47 | 47 | 47 | 9 | 38 | 46 | 9 |
| UPSC_FEED | 3 | 12 | 0 | 3 | 0 | 12 | 0 |
| Total | 88 | 131 | 83 | 32 | 56 | 152 | 27 |

Method: select pending scraped notices whose source code belongs to REGISTRY. Verify each PDF against content_hash. Call core_audit.rebuild in memory. Compare sorted persisted names excluding the explicit placeholder with sorted reconstructed names. A supplement returns no independent roles. All 88 hashes matched, representing **87 distinct PDF digests**, 1,891 pages, 32 records longer than 25 pages and none beyond 200. No full document was text-empty or page-count truncated on this replay. That does not rule out missing regions within pages. There were no staged core scraper rows for Railway, SBI or BOB in this query. Separate evidence indexes are excluded.

The 27 differences are review candidates, not 27 proven extraction errors. Older drafts can remain intact while newer extractors propose roles through review_drafts. Do not bulk-replace them. Of the 152 replayed rows, all had a clause, pathways and qualification text, but zero had a populated scalar required_degree. IBPS had 46 rows with separate roster evidence and no positive scalar vacancy count. Coverage must inspect the correct representation. Counting populated columns would miss structured evidence, while counting any text would overstate interpretation.

## 3. Field-by-field assessment

| Requested facts | Current representation | Gap or failure mode |
|---|---|---|
| Organization, title, notification number | Source name/code, notification title, adapter references and number passages | No universal verified circular identifier, cycle key or title provenance |
| Source, PDF and application URLs | Source URL, notice URL, application URL, listing receipts, private path and content hash | A discovery page and a final PDF are not always separately linked in the row. A hash proves identity, not applicability. |
| Publication, opening, closing and cutoff dates | published_on, last_date, closing_time, age_cutoff_date, inferred listing values and selected overrides | No general opening-date field or persistent provenance per date. Registration, payment, paper submission and age dates can differ. |
| PDF version and revisions | content_hash, ingestion_key, supersedes, is_current and source-specific receipts | No general per-field effective timeline or replay of rescinded changes |
| Post name and code | post_name, titles, pathways, selected SSC identifiers and edition-specific mappings | No universal post code bound to an issuing office, cycle and version. Duplicate titles cannot safely identify roles. |
| Vacancies and reservation | Scalar vacancies, [roster checks](../eligibility/core_rosters.py), local tables, board and category allocations | A total does not identify eligible cells. Horizontal categories, shared pools, unreported counts, zero and missing need distinct representations. |
| Education, subject, experience and marks | qualification_text, degree, branch, percentage, experience, pathways, dated service and counsel-specific checks | Field presence cannot prove equivalence, OR groups, concurrent service, essential versus desirable status or cutoffs. |
| Age and relaxation | Min/max, notice cutoff, specific category limits, windows and [relief checks](../eligibility/core_relief.py) | Generic concessions still need verification. A notice-level date may not apply to every post. |
| Nationality, domicile, gender, disability, medical and physical standards | Some profile fields, restrictions, technical evidence and passage locators | No universal executable set of mandatory standards. A cited page alone cannot establish that each condition was evaluated. |
| Fees, exemptions, selection stages, licenses and other conditions | Passages, specialized clauses, verified resources and selection plans | Missing general, scoped normalized facts. Keep application costs and selection instructions separate from disqualifying rules unless explicitly mandatory. |
| Evidence, method, confidence, correction history | Original bytes, raw text, page/clause, some offsets, source receipts, post confidence, admin log and decision versions | No general association of each normalized value with source span, extractor version, reviewer, previous value and correction reason. |

## 4. Real-PDF benchmark and ground truth

### Why the previous score cannot be used

[The historical score script](../scripts/evaluate_golden_set.py) iterates over labels for age_min, age_max and education_level. It counts non-null labels, sets recall and F1 equal to that fraction and never calls a parser. Its output of **100% on nine populated fields is label completeness only**. The [actual sample comparison](../scripts/measure_extraction_sample.py) calls the generic reader and parser, matches unique normalized post names and skips null labels. On this run it matched zero of three labelled roles, with eight predictions and nine non-null fields counted absent. Neither output estimates real parser accuracy.

| Fixture | Historical label | Retained document verified by digest and content | Generic predictions |
|---|---|---|---:|
| 23 | IBPS PO / Management Trainee XIV | CRP RRBs XV vacancy corrigendum, 1 page | 3 |
| 24 | IBPS Clerk XIV | CRP RRBs XV vacancy annexure, 10 pages | 1 |
| 25 | IBPS Specialist Officer XIV | CRP RRBs XV registration corrigendum, 1 page | 4 |

The [golden file](../data/golden_set.json) is a useful frozen compatibility fixture, but the three PDFs are not the three advertised ground truths. They belong to one regional rural banking cycle, not Railway. Reproduction: hash each pdf_file, look it up in the research manifest and compare the first page, cycle, role and document purpose. Example predictions include “Director” from a supplement. Do not tune against these pairs, relabel them silently, or change the legacy parity inputs. Retire the misleading score from quality gates and mark its historical outputs explicitly.

### Existing research inventory

The local research inventory under `research/r16/phase-0` verified 39 document hashes across 13 cycles. It contains 31 IBPS, four SSC and four TNPSC documents. The cycle years are 2020 (4), 2022 (1), 2023 (1), 2024 (6), 2025 (12) and 2026 (15). Ten cases cover eight distinct annotated posts and 130 field entries. Of those entries, 49 are explicitly stated, 74 require reviewer verification, five were recovered from another applicable document, one conflicts and one was derived. There are eleven proposed positive relationship examples and one negative. **Zero independently approved fields. Scoring is disabled.**

The phase-0.5 status file has no freeze digest or approved relationships. All 39 documents remain unassigned. Empty adjudication templates do not constitute a second review. The 31 original local PDFs also occur in the Django PDF inventory by digest. Different filenames or storage roots cannot be used to establish independence. The three historical fixtures, native pilot examples, developer-viewed paperwork and hard-coded editions are exposed development material. Reserve fresh, unseen families for independent assessment.

An existing layout probe recorded 957 pages, including 574 pages beyond page 25 in 12 documents. Eleven SSC CGL pages were flagged as raster/sparse. These are historical diagnostic counts, not OCR accuracy. The native pilot covers eight exposed documents and four relationships. It tests word coordinates, vector bands, table detection, anchors and sparse-page routing. Its 15 tests passed. It is not the live reader and its examples are not a holdout. No accepted three-way split, independently approved multilingual OCR transcripts, or verified real candidate confusion matrix was found.

### Test execution before changes

| Executed check | Run | Passed | Failed | Skipped | Interpretation |
|---|---:|---:|---:|---:|---|
| Django apps via protected PostgreSQL runner | 521 | 518 | 0 | 3 | Functional and regression controls |
| Existing pytest reference suite | 56 | 56 | 0 | 0 | Engine, reference contracts, packaging and boundaries |
| Native layout pilot | 15 | 15 | 0 | 0 | Development examples only |
| **Total test cases** | **592** | **589** | **0** | **3** | Counts of test executions, not labels or accuracy |

Skipped: eligibility.test_scale.DiscoveryScale.test_catalogue and test_long_documents were opt-in. recruitment.test_management.RecruitmentPDFTests.test_symlink_escape_rejected_if_supported lacked the Windows symlink privilege. The runner retained its isolated database as designed. No production-like load result is claimed.

Separate checks: all 100 protected artifacts and four working-version pins verified. The manifest verifier checked 39 PDFs. The aggregate replay found no digest mismatch. These counts overlap and must not be summed. The latest existing manual monitoring receipt had 12,201 definite allocation checks and 18 unresolved cells (Railway 5, APPSC 13). Those are repeated checks against available roster evidence, not ground-truth labels, application recommendations or proof of complete source access.

The differential script ran 744 historical fixture comparisons and 527 supplemental comparisons over 31 profile variants. Its expected difference digest matched. **1,145 of 1,271 comparisons differed in at least one field, including 277 verdict differences**. Of those verdicts, 195 moved from legacy eligible to check, and 82 from legacy not eligible to check. The remaining differences include explanations and individual checks. A matching digest means the known differences are stable. It proves neither identical engines nor independent eligibility correctness.

| Test category | Code inspected or run | Remaining gap |
|---|---|---|
| Unit and structured validation | eligibility/test_uncertainty.py, test_integration.py, recruitment/test_core_relief.py and test_core_rosters.py | Missing-versus-unrestricted truth tables for every field and every route |
| PDF and ingestion | recruitment/test_ingestion.py, test_core_feeds.py, test_monitor_ssc.py | More unseen layouts, scans, merged cells, reordered columns and footnote traps |
| Amendments | test_core_feeds.py, test_ssc_clauses.py, test_railway_annexures.py | Multi-parent and cross-cycle changes, partial rollback and field-level supersession |
| Eligibility and ownership | eligibility/test_discovery.py, test_counsel_journey.py, test_experience.py, test_publication.py | Independently judged decisions by source and candidate subgroup |
| Database and end-to-end | recruitment/test_management.py, test_legacy_migration.py, test_unattended.py, notifications/test_phase8.py | Entire unseen PDF to role to candidate decision, evaluated against sealed expectations |
| Independent benchmark | No scoreable accepted set identified | Exact-match, precision, recall, OCR character error and false-positive rates remain unmeasured |

## 5. Reproduced failure cases and safety assessment

The following are targeted diagnostic probes, not prevalence estimates.

**Cross-post contamination.** The generic fallback finds title-like lines, takes the first occurrence of each title and the following 20 lines, then falls back to document-level values. Gender, state and experience are assigned globally. The parser produced five raw candidates for the two headings below, including an education line as a title. Both real roles received the second role's five-year condition. Persistence strips heading labels and collapses identical signatures, but cannot repair the wrong scope.

~~~text
Name of the Post: Junior Engineer
Age limit: 18 to 25 years
Vacancies: 12
Educational Qualification: B.Tech in Civil Engineering

Name of the Post: Accounts Officer
Age limit: 21 to 35 years
Vacancies: 4
Educational Qualification: M.Com
Experience: 5 years
~~~

**Missing versus unrestricted.** In a direct generic evaluator probe dated 1 January 2026, a General-category B.Tech profile born 1 January 2000 passed a high-confidence Bachelor post with ages 18–30, known reference date and deadline. No gender, branch, marks, domicile or experience requirement was supplied. All seven checks returned true. This is a reproducible risk if extraction omitted a restriction, not evidence of a real candidate receiving a wrong decision. Scraper review gates reduce exposure, but the evaluator cannot distinguish missing evidence from verified absence. Some tests currently depend on this interpretation.

**Coverage loss.** A generated 26-page test PDF put a qualification only on page 26. The extended reader missed it and the core reader retained it. Both returned empty text on a one-page raster-only PDF with visibly rendered text. Mixed pages may contain a selectable heading and scanned criteria. Text length alone cannot detect that omission. No production OCR or general multi-column reconstruction was found.

**Dates.** The generic cutoff helper parsed “Age as on 01.07.2026” and “Age as on 01/07/2026”. It returned no date for “Age as on 1 July 2026” or “Age as on 2026-07-01”. This finding is for the helper, not every adapter. Unmarked numeric dates, two-digit years, birth windows, inclusive end dates and multiple cutoff events need typed context.

**Amendment classification.** Running classify_document_type on “Corrigendum to the cut-off date for age” returned result. The runner skips results. “Withdrawal of post” and “Revised vacancies” returned ordinary notification. “Extension of application deadline” and “Cancellation of recruitment” returned corrigendum. Result-keyword precedence can silently divert a consequential change. A title is evidence for routing, not sufficient authority to change a rule.

**Eligibility boundaries.** Missing DOB, maximum age, cutoff, inconsistent age limits or missing category can initiate review. Category-related concessions beyond the ordinary limits are often sent to check. Cancellation, deadline and confidence override rules exist. The generic path checks age, gender, education, branch, marks, state and experience. It does not run a universal nationality, physical, medical, licensing or reservation test. The pathways path is separate, with conservative verification and a narrow counsel exception. Staff roster screens do not automatically constrain every public verdict. An exact quotation matching the page is insufficient if the value belongs to a different post, table column or footnote.

## 6. Amendments and history

The ingestion key, source lock, duplicate checks and content digests are useful. Core revisions commonly use the most recent same-source URL, with special handling for IBPS variants and a known APPSC deadline extension. APCRDA matches verified title identity. SSC has pinned, post-specific updates in recruitment/ingestion/ssc_updates.py. The generic comparison in core_evidence.review_delta covers selected dates, application link changes and changed passages. A missing passage is not automatically taken as repeal.

Approval walks the supersedes chain, marks approved ancestors non-current and clears earlier result input hashes. That invalidates freshness but does not itself re-evaluate every affected candidate. DecisionVersion preserves recorded evidence. A changed URL can miss a parent and a reused URL can point to a different cycle. A notice-wide retirement is too coarse for a single amended row. Only two of the 88 pending core rows had a supersedes link. This is not a linkage recall estimate because many documents are supplements and no complete parent-edge gold set exists.

Identify potential parents by authority, circular number, cycle, post code, region and referenced paragraph. Require positive identification before applying a patch. Store each operation with prior version, field, before/after values, applicability, effective date, page, quote, document hash and reviewer. Distinguish replace, add, withdraw, cancel and clarify. Quarantine ambiguous, out-of-order, competing and cyclic links. A confirmed deadline-only amendment must preserve unaffected posts and criteria. Invalidate only affected results, then recompute under a versioned rule set. Keep application state and notify only after approval and a real change. Prove idempotence under retries.

## 7. Ranked recommendations and migration design

| Rank | Change | Acceptance evidence |
|---|---|---|
| P0.1 | Replace the label-completeness score in reporting. Verify document identity, cycle, scope, hash and reviewer approval before scoring. Preserve the legacy fixtures. | All three mismatches are disqualified. An intentionally wrong prediction fails the scorer. Zero accepted fields produces “unscored”. |
| P0.2 | Introduce explicit requirement states across discovery, persisted decisions and alerts. | Removing evidence for a mandatory check cannot upgrade a case to eligible. Cover blank, contradictory and explicitly exempt cases. |
| P0.3 | Detect possible amendments before excluding results. Bound each post section and reject unsupported inheritance. | Regression cases cover the five title probes, the two-role example, shared headers, same-name roles with different codes and deadline-only changes. |
| P1.1 | Add immutable extraction runs and comparison of stored versus proposed drafts. Start with the 27 differing role lists. | Staff can accept or reject individual changes without overwriting history or publishing a new role. |
| P1.2 | Add coverage checks, page geometry, table lineage and selective OCR. | Page 26, sparse scans, mixed text, footnotes, merged cells and bilingual notices either yield supported facts or explicit unknowns. |
| P1.3 | Reconcile disputed cells and missing originals separately. | Each resolution cites an authoritative row, column and version. Keep JE and SBI PO unresolved where primary evidence is missing. |
| P2 | Profile processing cost and review load. | Measure time, peak memory, cache hits and human review per format. Cache by document digest, parser version and configuration. |

### Keep the current application and add evidence alongside it

Retain Notification, Post, EligibilityResult and DecisionVersion. Introduce append-only document versions, extraction runs, scoped facts and reviewer corrections. Each document needs a publisher, cycle, edition, listing and acquired URL, raw digest, language and page inventory. Each run needs a parser build and a record of attempted, skipped, truncated and unreadable pages. Each fact needs a post and scope, raw value, normalized value and units, exact page and span or bounding box, supporting passage, method, confidence and validation state. Keep old and new values, reason, reviewer and time on every correction. Preserve contradictory evidence.

| State | Required evidence | Decision behavior |
|---|---|---|
| REQUIRED | An explicit applicable condition with a supported comparison | Missing candidate evidence or an unsupported comparison requires review. |
| NO_RESTRICTION | Explicit source statement covering this post and scope | No barrier for this field. Never infer this state from a blank. |
| UNKNOWN | Missing, contradictory, unreadable, incomplete or ambiguously scoped evidence | Block eligibility if potentially mandatory. Give staff a specific question to resolve. |
| NOT_APPLICABLE | A supported applicability rule excluding this post or route | Exclude only within that scope and preserve the rationale. |

Keep condition state, candidate evidence and outcome separate. A proven mandatory failure can rule out an AND group. For alternatives, one fully proven route can satisfy the group only if common gates pass. A failed route plus an unresolved alternative requires review. Separate qualification from an open application window and from vacancy availability for a particular claim.

Start with read-only shadow comparisons. Backfill unknown historical facts as UNKNOWN. Retain reviewer changes and route any newly unsupported positive to review. Investigate every parity change before revising a baseline. Roll out by authority and document family with a reversible switch. Rollback selects the prior approved projection while retaining evidence and applications.

### Document-processing trade-offs

1. Preserve native text. Compare word and block coordinates, vector row bands and table detection on the same development pages. Use post codes, headers and footnote scope to bind cells. Reconcile vertical totals without adding horizontal reservations twice. Do not assume a carried-forward blank is zero.
2. Route sparse and image regions to an isolated OCR pilot. Keep image references, language settings, word boxes and raw output. Test English and available regional scripts separately. Require review of uncertain digits in dates, marks and allocations. Limit per-page time and memory. The [PyMuPDF text and table guide](https://pymupdf.readthedocs.io/en/latest/recipes-text.html) and [OCR guide](https://pymupdf.readthedocs.io/en/latest/recipes-ocr.html) describe candidate tools. API availability is not evidence of installed OCR or correct interpretation.
3. Defer an LLM until deterministic baselines exist. A pilot must measure repeatability, unsupported assertions, cost per document, citation validity, latency and abstention on the same development cases. Do not send candidate records. Reject unsupported spans and keep model output outside publication authority.

## 8. Independent benchmark protocol

1. **Verify identity.** Hash each file and confirm the title page, publisher, cycle, edition, role codes, related documents, language and format. Record unreachable originals as acquisition failures. Report discovery coverage separately from extraction.
2. **Split by family before tuning.** Treat all inspected examples as exposed. Build development, validation and sealed independent holdout sets. Keep parent, annexures, translations, revisions and mirrors together. Audit shared digests, near-duplicates and templates. Stratify by source, cycle, language and difficulty. Include banking and Railway as distinct populations alongside SSC, UPSC, APPSC, TNPSC and regional notices. Underrepresented strata remain unscored. Keep unseen inputs and labels away from developers.
3. **Obtain independent labels.** Two reviewers work from source documents without seeing predictions. Require exact passages, page coordinates, post identity, table context, dates, exceptions, alternative routes and all four states. A third reviewer resolves disputes. Preserve disagreements, signatures and manifest hashes. Existing research templates do not substitute for this work.
4. **Freeze role matching.** Match issuer, cycle, post code and unit first. For absent codes adjudicate the section and title before scoring. Enforce one-to-one assignment. Count spurious roles, missing roles, merges, splits and wrongly scoped values separately.
5. **Separate candidate tests.** Evaluate independently judged synthetic profiles first against verified structured criteria and then against extracted criteria. Cover minimum and maximum birthdays ±1 day, category relief and exclusions, subject alternatives, simultaneous service, missing attributes, physical standards, application deadlines, amendments and unaffected controls. Label decisive reasons and effective versions. Never generate expected outcomes from the engine being tested.
6. **Freeze evaluation.** Tune only on development, choose configurations on validation and run the holdout once per approved release. Pin code, data, rules, exclusions and denominators first. Replace exposed families before converting a holdout failure into a regression case.

### Scorecard definitions

Report each source × format × field with sample sizes, coverage and unsupported cohorts. Separate end-to-end results from results conditional on extraction success. Where enough independent families exist, use family-level uncertainty intervals.

| Measure | Definition |
|---|---|
| Field exact match | Correct state and value on the right role divided by all adjudicated field opportunities, including missed roles. Also show exact raw match separately from normalized match. |
| Field precision and recall | Correct role-field-value tuples divided by all asserted tuples and by all expected tuples respectively. A wrong assertion is both a false positive and a miss. Unlabelled fields are not negatives. |
| Missing fields | Four-state confusion matrix, UNKNOWN precision and recall, missing-state accuracy and unsupported assertion count. |
| Post separation | One-to-one role precision and recall, exact role-set match per notice, mergers, splits and cross-post assignments. |
| Tables and vacancies | Correct cells by post, row, unit, category and column. Score footnotes, merged headers, missing versus zero and aggregate reconciliation separately. |
| OCR | Character and word edit distances divided by reference lengths on transcribed regions. Report numeric accuracy by script and missed image regions. |
| Dates, age, relaxation, education | Match date role, value, timezone and inclusivity. Score limits, categories, exceptions, reference dates, subject requirements and route logic separately. |
| Amendments | Parent-link precision and recall, changed-field and affected-role exact match, effective state after replay and unintended changes to controls. |
| Eligibility | Publish a three-class matrix. FPR = eligible predictions on true ineligible cases / true ineligible cases. FNR = ineligible predictions on true eligible cases / true eligible cases. Positive precision = correct eligible / predicted eligible. Recall = correct eligible / true eligible. Accuracy = diagonal / all labelled cases. Review rate = predicted check / all cases. Report deferred positives separately and flag every eligible prediction on a true check case. |

An empty denominator is “not estimable”. Do not average away a dangerous unsupported positive. An observed zero on a small sample does not prove safety.

## 9. Phased execution and exit gates

| Phase | Deliverable |
|---|---|
| A · Audit | This report and pre-change diagnostics. No runtime changes. |
| B · Ground truth | Quarantine mismatched pairs from scoring without deleting them. Verify identity, partition by family, acquire independent labels and seal the holdout. |
| C · Baseline | Run unchanged generic, specialist and end-to-end paths under the frozen protocol. Publish denominators and failure buckets. Today's diagnostics do not establish this baseline. |
| D · Root causes | Rank failures by risk and frequency. Distinguish acquisition loss, extraction, interpretation, amendment linkage and evaluator defects. |
| E · Incremental fixes | Add regression tests first. Fix uncertainty, routing and role boundaries. Admit layout or OCR improvements only with development evidence. |
| F · Validation | Repeat application, source, publication, parity and evidence checks, then independent holdout evaluation. Compare with Phase C by stratum. |
| G · Handover | Update this report and PROJECT_CONTEXT.md with versioned results, unresolved cohorts, approvals, review burden and rollback instructions. |

A demonstrated unsupported eligible verdict, leaked evaluation family, untraceable mandatory fact or silent evidence loss should block release for that family. Agree coverage and review-load thresholds before independent evaluation.

### Reproduction

Use the project interpreter at the repository root. The protected runner retains an isolated verification database. The Windows run used the built-in Windows PowerShell module path for ACL checks and reported individual skips. Research and private checks require the local evidence. The historical score command is included solely to reproduce its defect.

~~~text
python -B scripts/verify_postgres.py accounts config eligibility notifications recruitment
python -B -m pytest tests/ -q -p no:cacheprovider -rs
python -B -m unittest discover -s research/r16/native -p test_pilot.py
python -B scripts/verify_legacy_integrity.py --require-private
python -B research/r16/phase-0/verify_benchmark.py
python -B scripts/measure_extraction_sample.py
python -B scripts/evaluate_golden_set.py
python -B scripts/evaluate_eligibility_parity.py
~~~

The targeted in-memory probes and read-only aggregate comparisons above are excluded from the automated test counts.
