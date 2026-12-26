# UPSC counsel screening • 22 December 2026

## Scope

[UPSC advertisement 15/2026](https://www.upsc.gov.in/uploads/2026/12/AdvtNo-15-2026-Engl-111226.pdf) for vacancy 26121501212. The earlier 26091202226 was cancelled and candidates must apply again. Pages 1–4 establish the vacancy, duties, pay, alternatives and credit rules. Page 6 establishes 1 January 2027 at 18:00 IST as the deadline. Pages 7–8 cover nationality and shortlisting. Pages 11–12 cover documentary evidence and excluded service. Pages 15–16 include additional concessions. The local staged summary was checked against those pages and the application URL. A targeted search for corrections did not establish exhaustive coverage. Robots restrictions continue to prevent automatic polling by the project client. Manually check the issuer before relying on terms.

The reviewed record was made available in local development using the existing publication service after an exact pending fingerprint check. The pending fingerprint was `9f0a5e9733d15ffcbb3a2fafc78c5895773aed6a538271e16c7c5ad35a880bd1`. The approved fingerprint was `e3b1bb53852d0f9bfc555bf6f74ea36cd03d3cfd19e3bee82cdf7b838904365e`. A version-bound official preparation guide covers duties and selection. No separate syllabus was inferred.

## Decision boundaries

Rule version 6 binds the standard positive path to this specific notice, source, post, dates and reviewed routes. A positive screen requires Indian citizenship, a recognized law degree and documented qualifying service declared on the user's profile. The implementation counts completed days, merges overlaps, and separates government and judicial service, legal practice and academic experience. The academic route conservatively counts only work after the master's. The day in progress is excluded. A degree before age 18 triggers a chronology check as a data-quality precaution. This is not a UPSC minimum age. Category labels alone cannot confer concessions. Nationality by certificate, equivalent degrees, uncertain prior service, PwBD suitability and discretionary credit still require review. A positive result describes the declared minimum criteria. UPSC makes the documentary and shortlisting decisions.

## Evidence and limits

The independently written fixture set in `eligibility/test_counsel_independent.py` covers 11 positive, 17 review and five source or deadline cases. All 33 matched the expected screening outcomes after correcting the partial-day and chronology issues. Labels are manual interpretations of one advertisement. They include no authority-adjudicated applications. This is regression evidence only and gives no population accuracy estimate.

`eligibility/test_counsel_journey.py` saves a fictional profile, discovers the post, generates an alert, checks the recorded decision, removes evidence and verifies both staleness and the conditional result. A read-only probe against the working records used a May 1992 birth, a January 2015 law award and judicial service from January 2016 through January 2024. It produced one positive and eight conditional decisions, with one current preparation reference per role.

Run `python scripts/verify_postgres.py eligibility.test_counsel_independent eligibility.test_counsel_journey` with the project environment.
