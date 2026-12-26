# Candidate discovery scale check

The opt-in test exercises the authenticated Django discovery page in an isolated PostgreSQL database. It checks a fictional candidate with a B.Tech degree against ten posts per reviewed notice. Half have a simple age and degree requirement with a verbatim clause at the end of the notice. Half have conditional qualification routes. Every request must return equal eligible and conditional totals, 15 visible results and the expected evidence. The preview must leave decision history empty.

## Reproduction

Use a fresh PowerShell session with the project environment and a local development PostgreSQL server. The regression runner allocates a new verification database and preserves it after testing. The benchmark requires the runner's database identity and skips by default.

```powershell
$env:GOVMATCH_SCALE = '1'
.\.roadmap-clean-20261216-no-pip.tmp\Scripts\python.exe scripts/verify_postgres.py eligibility.test_scale
```

For each case the test warms the page, counts SQL executions on a second request with Django's database execute wrapper and times five additional requests. Python garbage collection runs before each timer starts. A separate request measures peak Python allocations using tracemalloc. Each timed sample includes the Django test client, authentication, rendering and result assertions. It excludes login, dataset setup, network transport to a browser and client rendering. The query count excludes cursor fetch round trips. The peak excludes native database buffers, interpreter baseline and PostgreSQL memory. The synthetic ASCII documents are compressible. This single-client local check gives no concurrent throughput or production latency guarantee.

## Baseline on 22 December 2026

| Posts | Notices | Evidence per notice | SQL executions | Median ms | Range ms | Peak MiB |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 100 | 10 | 32 KiB | 7 | 118.0 | 101.9–160.4 | 0.96 |
| 1,000 | 100 | 32 KiB | 11 | 720.7 | 713.6–775.1 | 7.27 |
| 5,000 | 500 | 32 KiB | 31 | 3,780.9 | 3,736.6–4,308.3 | 18.05 |
| 1,000 | 100 | 256 KiB | 11 | 936.0 | 852.0–1,045.0 | 29.18 |

The baseline reads notices in batches of 20 and prefetches posts once per batch. Grouping by verdict precedes pagination, so every request evaluates all visible posts and holds the full list of decisions until rendering. Increasing the document size also increases working memory. Additional profiling is needed to apportion latency between Python, template rendering and database work.

## Recheck after changing the discovery query

The first pass now streams criteria and reuses the immutable profile and notice inputs. It retains post IDs grouped by verdict. The second pass checks visibility again and loads the documents and explanations for the displayed page. A concurrent edit can still change the displayed verdict or shorten the page after the counts were computed. Refresh the preview to obtain updated totals.

| Posts | Evidence per notice | SQL executions | Median ms | Range ms | Peak MiB |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 100 | 32 KiB | 8 | 122.1 | 110.6–142.4 | 0.42 |
| 1,000 | 32 KiB | 8 | 511.6 | 499.3–548.8 | 0.45 |
| 5,000 | 32 KiB | 8 | 2,176.5 | 2,010.2–2,312.7 | 0.62 |
| 1,000 | 256 KiB | 8 | 436.3 | 412.0–470.0 | 1.11 |

The 5,000-post median fell by about 42 percent. The smallest case used one more SQL execution and had a slightly higher median. Every visible post still requires a screening pass. A late-page regression checks mixed verdict order, changing evidence, absence of preview writes and six calls to build quotations on a six-item page.
