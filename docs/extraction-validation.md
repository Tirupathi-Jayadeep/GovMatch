# GovMatch extraction validation

## Operating boundary

The daily Django ingestion path keeps official-host controls, immutable PDF storage, source-specific editions and staff publication approval. The generic live reader now reads up to 200 pages and fails explicitly above that limit or the configured character budget. The original plain-text separator is retained for existing reviewed fingerprints. The core evidence reader retains its separate bounded staging behaviour. Frozen native research explicitly requests the old 25-page baseline.

Generic labelled role sections stop at the next heading or a recognized common section. Multiple ambiguous unlabelled leads retain titles only. The fallback for one inferred title can still misread unlabelled multi-role text. Generic output is a review draft. Conflicting recognized age cutoffs are not collapsed into a single date. Corrigenda and withdrawals are routed ahead of result keywords.

Rule version 8 adds reviewed requirement states in recruitment migration 0009. In ordinary scraped post checks, an absent branch, marks threshold, gender, state or experience constraint is unknown until reviewed. Missing required values, explicit UNKNOWN and contradictory value/state pairs need verification. A separate established disqualifier still rules the candidate out. A reviewer may record NO_RESTRICTION or NOT_APPLICABLE in Post admin for a verified blank. For example, use {"experience": "NO_RESTRICTION"} only after checking the applicable role and common conditions. Use REQUIRED for a populated mandatory condition. Existing reviewed alternative pathways retain their own logic. Manual posts retain the prior defaults unless a state is supplied. Adding states changes the reviewed fingerprint and decision inputs. Empty states retain historical document fingerprints. Recheck old saved decisions before relying on them.

Layout, OCR and amendment proposals are shadow output only. Nothing here authorizes publication or sends alerts. The additive migration is required before deploying the new evaluator. To disable the shadow readers, stop invoking the commands. Preserve review state data if rolling back application code.

## Unknown core editions

For an unrecognized core document the ingestion worker first checks for a supplement, FAQ, corrigendum or other supporting evidence. It proposes low-confidence roles from explicit headings or clearly labelled table rows on the same page. A weak lead stays in the review queue. Only one unambiguous application deadline can fill a missing date. A fee deadline cannot replace the application deadline. OCR output is separated from native text and cannot supply a verified deadline.

Review all pages even when a draft exists. Check that no role continued onto another page, verify merged cells, and resolve any difference between listing and PDF dates. Rows reconstructed from disjoint text may require a replacement citation. Degree alternatives and category marks are retained as pathways requiring verification. Printed percentages alone do not establish eligibility. Optional OCR setup and limits are in the [Linux guide](linux-monitoring.md).

## First pass on 38 additional PDFs

The initial comparison found **24 exact matches across 70 selected checks**. Forty-five checks returned no value on the expected page. One SSC deferral was missed by the supporting-document check. This sample contains 37 recruitment documents and one deferral. All documents remained subject to review.

| Category | PDFs | Exact checks | Missing | Incorrect |
| --- | ---: | ---: | ---: | ---: |
| UPSC | 7 | 6 | 1 | 0 |
| SSC | 10 | 6 | 3 | 1 |
| Railway | 3 | 1 | 5 | 0 |
| Banking | 6 | 2 | 10 | 0 |
| APPSC | 12 | 9 | 26 | 0 |

The reference values were recorded from PDFium text and a rendered scan before running the extractor. Each check required an exact value on the selected physical page. A minimum and maximum age together counted as one range. The native evidence reader matched 9 of 30 original closing dates, 6 of 7 Gazette issue dates, 3 of 17 selected age ranges and 6 of 15 vacancy totals. The final check tested whether the SSC deferral was recognized from its PDF text.

In a separate check of core staging, nine documents produced at least one structured role draft. Four of the 30 expected closing dates reached the notice draft. This run passed the PDFs directly to the staging code without listing dates or live downloads. It did not verify role completeness, approved eligibility decisions, later extensions or end-to-end discovery. Native text was absent from all 59 pages of one Railway PDF. An isolated OCR retry on its summary page read both the date and vacancy total as text, but neither became a structured field.

These figures describe one first-pass comparison. Two independent reviewers have yet to approve the labels. The mix of checks differs across categories, so the overall match fraction cannot estimate general extraction accuracy. Keep reviewer records, source PDFs and per-document predictions outside Git. Treat this set as exposed when choosing future blind evaluation data.

## Blinded field review

Keep PDF bytes and the two reviewer files in ignored private storage. Each reviewer works from the original documents without access to predictions or the other reviewer's answers. Check the title and issuer first. Exclude support-only documents from the recruitment field study and record them separately for routing tests. Identify related cycles, mirrors and amendments before allocating families to the holdout. A distinct file hash alone cannot prove a new family.

For every post, record its exact title, applicable age bounds, degree, branch, marks, vacancies, experience, gender and state criteria. Retain page, quote, any exception and the amendment that controls each decision in the evidence list. Keep an unknown field out of the scored fields for that document. Use null only for confirmed absence. An untouched expected_posts value is unlabelled. An empty list is a reviewed negative. Do not convert one into the other just to obtain a score.

Adjudicate disagreements against the source before setting approved and listing both reviewer IDs. Freeze the final manifest before any predictions. Run the commands below on identical inputs. Report counts and per-field precision, recall and F1 for each category. The scorer does not test deadline changes, concession applicability or alternative-route semantics. Audit those separately. With a small or uneven sample, report denominators and avoid broad accuracy claims.

## Run locally

Use the project interpreter. For optional comparisons install requirements-extraction.txt alongside the project requirements in an isolated environment. Windows defaults to the local Arial font. Set GOVMATCH_OCR_FONT to an existing font file elsewhere. The worker renders images up to 2,200 pixels on the longer edge and limits each recognition process to 75 seconds. By default it attempts five sparse, image-heavy or damaged pages per document. A skipped, failed or recognized page still requires review. OCR on a mixed page supplies evidence separately. It does not replace substantial native text. No regional-script quality claim has been established.

```text
python manage.py inspect_extraction private_pdfs/notice.pdf --pages 1 2 31
python manage.py inspect_extraction private_pdfs/notice.pdf --engine pdfplumber --ocr --full
python manage.py inspect_extraction private_pdfs/original.pdf --amendment private_pdfs/extension.pdf
python scripts/replay_hybrid.py
python scripts/replay_hybrid.py --engine pdfplumber --ocr
python scripts/evaluate_golden_set.py private_documents/reviewed.json --pipeline generic
python scripts/evaluate_golden_set.py private_documents/reviewed.json --pipeline hybrid
python scripts/evaluate_golden_set.py private_documents/reviewed.json --pipeline hybrid-ocr
```

Full output contains source text. Keep it private. Native evidence boxes use unrotated PDF coordinates, OCR boxes use rendered-page coordinates. Table rows preserve empty and merged cells as emitted by each engine. A maximum of 12 selected table pages is inspected per run. Use explicit page sets for longer annexures. A missing grid is a review signal. Counts from different readers cannot be treated as correct cell counts.

The replay uses locally retained PDFs by SHA-256 in data/django-recruitment-pdfs, logs and research/r16/phase-0.5/sources. It checks five specific editions, two IBPS parent/extension pairs and optionally a scanned Ministry of Defence example. It raises on absent inputs. Extension patches are restricted to the two verified IBPS RRB pairs and only propose a change to last_date. Other parents and amendments require review. No general amendment or automatic decision rewrite is enabled.

## Development observations

The comparison selected PDF pages 1, 2, 5 and 31 through 37 where present. All 263 pages were read. Roles are edition-specific drafts with a source quote located on its cited page. The Railway result uses the pinned Annexure B verifier, independently of the grid count.

| Document | Pages | Cited roles or allocation | Native grids | pdfplumber grids |
|---|---:|---|---:|---:|
| UPSC CDS I 2027 Gazette | 68 | 5 roles | 3 | 7 |
| SSC Grade C LDCE 2026 | 39 | 6 roles | 5 | 3 |
| Railway CEN 06/2026 NTPC Graduate | 54 | 21 boards, 3,548 vacancies | 17 | 24 |
| IBPS RRB XIV | 71 | 10 roles | 3 | 5 |
| APPSC 34/2026 | 31 | 1 role, 1 vacancy, ages 18–44 | 3 | 2 |

The Railway check covers the original NTPC Graduate edition. It does not establish JE allocations or later revisions. A wider in-memory replay over 96 distinct local PDFs located 122 role quotations in edition-specific drafts, recognized 55 supplements and left nine documents on generic extraction. Page matches check traceability only. In the separate three-page scan, native text missed three first-page probes. RapidOCR found qualification, experience and age limit, with visible spacing and transcription errors elsewhere.

## Independent scoring protocol

The original historical script is preserved byte for byte under scripts/integrity/phase7_5/scripts. The working scorer rejects the old unreviewed data/golden_set.json. Do not relabel fixtures 23–25 by their filenames. Verify the actual identity, edition and complete role list from the PDF.

Create one JSON array of adjudicated records. The following example is deliberately unapproved. Paths are relative to the repository root.

```json
[
  {
    "pdf_file": "private_pdfs/notice.pdf",
    "sha256": "<full PDF digest>",
    "category": "State",
    "family": "<issuer and cycle>",
    "split": "development",
    "approved": false,
    "reviewers": [],
    "fields": ["age_min", "age_max", "vacancies"],
    "expected_posts": [
      {"post_name": "<exact designation>", "age_min": 18, "age_max": 30, "vacancies": 0}
    ]
  }
]
```

Use category UPSC, SSC, Railway, Banking or State. Two independent reviewers should label source pages without predictions, adjudicate differences and retain their page-level evidence separately. Record distinct reviewer identifiers and set approved only after adjudication. Metadata checks cannot establish independence. Include a complete label for each selected field on each post. Null means verified absence, zero is a real value. Leave an unreviewed field out of fields for that document. Use an empty expected_posts list for a verified negative. Match roles by case-folded whitespace-normalized name, and disambiguate repeated titles before scoring.

Separate development and holdout by issuer, cycle and amendment family. Keep mirrors, translations and revisions together. Keep all exposed examples out of holdout, including copies under a new filename. The script detects duplicate hashes and family crossover within a manifest and rejects holdout paths under the development archives. A human must check near duplicates and prior exposure across separate runs.

Scores are micro-aggregated per split, category and field. A wrong fact contributes both a false positive and a false negative. Missing denominators are null. The CLI scores flat post fields, not pathway equivalence, horizontal reservations or end-to-end candidate outcomes. Use the separate Railway verifier for matrices. Before promotion, independently annotate table headers and cells, alternative routes, age boundaries, concessions, unaffected amendments and candidate verdicts. Compare manual decisions with the evaluator on adjudicated facts and then on extracted facts. Report false eligibility, false exclusion, deferral and per-source review workload separately. No independent holdout score has been released.

## Local acceptance notes

The opt-in comparison replay increases its OCR budget to 15 pages per document. RapidOCR returned text for 13 flagged SSC pages, one flagged Railway page and all three pages of the separate scan. Output still requires review. These pages were not used to override the edition-specific roles or pinned Railway figures.

The read-only command `python manage.py verify_core_eligibility --unattended` used the saved receipt from 29 December 2026 at 16:22 UTC. It reported no document failures, with review required. Five synthetic controls per category covered eligibility, exclusion, uncertainty, closing time and cancellation. Only UPSC had an approved open post in this snapshot, with three synthetic previews deferred. Across 12,201 checked allocation entries, the report separately flagged five unresolved Railway entries and thirteen APPSC entries. It also identified a missing Railway roster, partial UPSC rosters, unreported banking values and shared pools. These counts do not establish correctness for real candidate decisions.
