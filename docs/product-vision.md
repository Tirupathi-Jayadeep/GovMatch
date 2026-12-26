# GovMatch product vision

GovMatch helps candidates discover government jobs they are genuinely eligible to apply for, based on their personal and educational profiles, and stay informed about changes and deadlines.

## Candidate experience

1. GovMatch monitors supported official recruitment sources on a daily schedule and discovers new notices, revisions and corrigenda.
2. It extracts recruitment details and eligibility criteria from official notices and evaluates those criteria against registered candidate profiles. Each result explains which requirements were met, which were unmet and which need verification. Missing or unverified criteria cannot produce an eligible verdict.
3. Candidates get a personalized view of eligible opportunities, recruitment updates and upcoming deadlines, with links to the official information they need to act.
4. After a candidate records an application, GovMatch should eventually provide preparation resources for that recruitment, including the syllabus, exam pattern, preparation information and useful official links.

## Long-term engineering priorities

1. Comprehensive and measurable coverage of official recruitment sources.
2. Reliable automated discovery of new notices.
3. Accurate and maintainable extraction of recruitment details and eligibility criteria.
4. Correct and explainable eligibility evaluation.
5. Reliable detection of recruitment updates and corrigenda.
6. Personalized job recommendations and alerts.
7. Preparation resources linked to each application.

Measure coverage against an explicit inventory of supported sources. Track daily run outcomes and time from official publication to discovery. Use reviewed samples to measure how consistently extraction captures the correct roles and criteria, and check whether updates reach the candidates they affect. Returning an incorrect eligible verdict is a product failure even when discovery and delivery succeed.

Architecture and rollout decisions should support these candidate outcomes while protecting security, data integrity, reliability, maintainability and production readiness. Daily monitoring and post-application resources describe the target product experience. Current implementation and rollout gates are recorded in the [roadmap progress report](architecture/roadmap-progress.md).
