# AP district evidence • 22 December 2026

Run `python manage.py recover_district_evidence --verify-live` from the project environment. Six primary documents and five related files matched their pinned hashes. The command links only recognized pending versions, checks local primary bytes and reports mismatches. Source links and SHA-256 receipts are in `recruitment/ingestion/district_evidence.py`. The findings cover these six reviewed packets only.

| Record | Evidence | Disposition |
| --- | --- | --- |
| 70 Chittoor | Signed scheme contract notice and application | Four pending roles with six seats, due 31 December 2026 at 17:00 IST |
| 71 Kakinada | Cardiologist walk-in, 28 December at 11:00 IST | Verify appointment basis and reporting instructions |
| 72 Annamayya | ASHA, schedule through 20 December | Past advertised window, check extensions |
| 73 Tirupati | Mission Vatsalya, 18 December | Past window. Separate outsourced and part-time roles. Verify conflicting terms |
| 74 Kurnool | ICPS, 19 December | Past window. Verify employer and exclude outsourced cook |
| 75 Krishna | ASHA, 24 December at 17:00 IST | Verify appointment type and conflicting age and marital conditions |

The [Chittoor notice](https://cdn.s3waas.gov.in/s333e75ff09dd601bbe69f351039152189/uploads/2026/12/17974926517805.pdf) uses 1 December 2026 for age. The [form](https://cdn.s3waas.gov.in/s333e75ff09dd601bbe69f351039152189/uploads/2026/12/17974926632207.pdf) asks for age on 1 January 2026. The age cutoff remains unset. A one-time `recover_district_evidence --notice 70 --stage-chittoor` rechecked the live listing and both PDFs before replacing the unedited placeholder with a counselor, case workers, helpers and a guard. It requires a local development database and refuses a repeat against edited posts. Confirm employer, roster, age and concessions before publication. No district roles were approved.

The isolated test checks that an altered attachment leaves the placeholder intact, verifies deadline and seat totals after staging and confirms idempotent rediscovery.
