"""Classify exact editions that do not independently establish a recruitable role."""
import re

from recruitment.ingestion.http import IngestionError

APPSC_FOREST_ERRATA = "2ed22954ddeb9ec286e1062b172b1a62065cd7993d9f2228f73223faf0a5db2b"
APPSC_AGE = "b2a9c8f8fa80b1f222e5c4fd17ce2cf9de3654458fa7c489ff5621871af83d56"
SSC_CSSS = "2e64fe0e9a81473eb50bb6a869baf439a34ef875e6095b89ecd1a0a889e7b651"
SSC_PHASE_XIV_SHORTLIST = "0a3bffaea86f2d08971f237844a688ed1441b4f27f99c7eb4da2884f0f197c12"
SSC_SERVICE = "d876287011a92a6bc92cc439443db4baf2c509da2510ed1f500e8f87868d9bed"
CSA_WITHDRAWAL = "136af169b953836090ad3984e1a77a6994df6a79d5d4d32811255e980fefc6c9"
APPSC_EXTENSIONS = {
    "a1bd03f497425fabb7723b7a8cb5f8d28cb1ced0e27130f0c59e53bc719d2abf": "09.11.2026",
    "1ab4adbab226cffca30225cb444ecedda1c2b61f097e73835b1f47b9e675a3b2": "12.11.2026",
    "39012f19dcd4ec64a0852c20f2e3b41813122aec9b7f178d51efceaff4856a54": "07.12.2026",
    "6a14e21e761453cc1ab3cb03e599094c26013a40d84d0d893ce59d74cad48bd0": "21.12.2026",
}
RURAL_EXTENSIONS = {
    "60138292261c299c06c324d8a8dc99056de38d36922f347eb3ce32e31cb55d27": "28.09.2025",
    "39c3932b2014fa728a88ec46e0a39235e6dd3aa18717f1af97cf24725e629966": "27.09.2026",
}
PROVISIONAL = {
    "5ac16f3fb59be0df75273be73090f8d5c230cf8d3a1bbb726dd1b72c09173986": 36,
    "12f018860be2a2988c1a51943766b1769f913a0a211ede427d4473782eeeb4ec": 35,
    "32de468bb92298e90d3d0103c05f6c3108e562556be7adc31c10740b74430794": 29,
    "e3d77b18bf970ecba6994ad3b406a04b99317a89111d4ded1516ad87a1cee942": 33,
    "3a9eeac0302208db439bf806fe545748014a03e80353dc41a0bac6ed917fbb11": 37,
    "ae2c7c07067f65a26ef89eb18a4cffc68082575777dc646db00ec8d430116413": 32,
    "536e22d9994ac483803cef79a6c402cff27c267e2e061b3e392a744cef3a81dc": 34,
}
SSC_SEATS = {
    "1bb449ffaff0ab5e0c57e5e2a1b9bcc50c430c38112f8558f143bd3b8c6a5575": 8859,
    "9dda54b55a599dff5ca5ca49c68bb9f8fadd691bb07f5b0d7f7ad6866d141a74": 8583,
}
IBPS_SEATS = {
    "a62c9f82ade902b5f09cdaea3097b0383ff76c343676dc880dfb1ca6a6350b27",
    "4cf089db59ed696d4dac45169711383d3394b03255bf081dda81bffc1bb6c479",
    "dd77db3b6d07e1ad1ced6e140b10e1577015ae59cf7f4c1e23dd656bc24f731a",
    "667a95d9f0e91b9a2698a5d74744b2522a055f245121cbce53772ecd96020516",
    "ed5ed998e2f849cebd29596814e77ce913f6c6659d1581e710c0eefbd771ae9f",
    "ad796c0c2906bb24803bad855ef270715cc387de706cde50e5590ce91f8803a5",
    "93e0db64e12b952a5f0b71b25d5821cb9f1e3454b878e407f04736b17cd0c176",
    "d0502c860ec3135638de9c798f08b44a8cf3dec097394d0fd047acbbb750306e",
    "d4fd9ba2cade75701d3c0ad557c91d7ce5db3959e71c8f5a2ff9c51c68ca8101",
    "63720679da51b978fba320f2a4b6318a374dc6ae9b015587cef3437c14f3c1a6",
    "b07e05cb20c191bba160ebdfe29fb6d6135748aee969340594b64a6ae47c95b7",
}
IBPS_REVISIONS = {
    "98c0812b566322ed33ba9712f795651b42f6386245b42b9b3affd89029c76745",
    "3afbcb47ec2c2c8e724d55228d03f70e071d160bfa878544a7886eb4efe666fb",
    "c63b8c11083865687c88db3741724ee4b2325ea381b30c99ca64cf4221828031",
    "9995641dbff57fd191aa63bc54877e0a4c42805a84661ead14a9c15188e5bd1a",
    "89211d508627cb82cab4bdae82ff70f4a1c9dc2a7a4db677f8c80782e4aabbf8",
    "86e92e11380ec4e1a478eb110e2207eeba61e761ab138d56e5f75c6ccd1f8b3a",
    "febbb6f40c9bc59728321a5587429962c23f787cebe74d40012503c607bc0a01",
    "71079dc30427a47559fde618926c12eae83880515dd94f7c12bc031f8222483c",
    "2bbecca5fc9a081274ed047dbcd8c0e9d612dd202323cd7bf56621f699c2f8ba",
    "001bc15c1b51e4aea1f9590bd3a7e9b306da4d28c2ece61c0568070b9803d7e4",
    "36128a07c54f90a95dcbb8161da3fc852624e84203789ee511cd34686dadb4b4",
    "a45cf56dadb3dacef2b8127f57a0e998bc09cd7e976ce1dbbf8358692ead62cc",
    "a69692a3b8b6f13f7b62dd613c4bd57531c9c7303aa1900206ab53f3a92d742d",
}
IBPS_SCHEDULES = {
    "ef05b655d2ea9234bd0f048a8e0e26e0edfa0edbae411c5994d998472b42b76a",
    "9a29b3d6f43fb9ec67e76a830242f179cb15aa4f88de69bcbbf44cb621e4dbb8",
    "2854c95824052a7418f6f51cda35c3fb30440c4193d2836b09346d96b9aa968c",
    "16d25cd04e86f1e827a606b42c041f29ef642c469a8ef3103df0d498832d5829",
    "7f3bd8414f60d15764b797f64fe4d7959b49b617a9c92d124a3b98e102a08009",
    "6f5bb1a7f660c12ab030a8080813c79e7273cd452fe3f13074615935e3b8cd40",
}
ACCOMMODATIONS = {
    "ebbbffb1b0b04e74ecf2e57b1b8e92e1b3d3f1ba65d1f57d87c84c9a4a08ef92",
    "b46d9a34358a3594f9b5f88fcfc4a19da872be11f9ec587f56e570e0b8845a67",
}


def summary(source, digest, pages):
    """Return review evidence only. Do not propagate changes across unrelated editions."""
    first = " ".join(pages[0].split()) if pages else ""
    if source == "APPSC":
        if digest == APPSC_FOREST_ERRATA:
            if not all(anchor in first for anchor in (
                "Sl.No.2,3,4,5", "Para 5.2", "(17/2026)", "(18/2026)", "Read as",
                "SC, ST, BCs and EWS 5 Years", "shall not apply", "23.10.2026",
            )):
                raise IngestionError("forest_errata_incomplete")
            return ("APPSC 23 October 2026, p. 1, paragraph 5.2 for 17 and 18/2026. "
                    "Retain five years for SC, ST, BC and EWS. Remove service rows 2–5. "
                    "No vacancy allocation change.")
        if digest in PROVISIONAL:
            number = PROVISIONAL[digest]
            return (f"APPSC {number}/2026 preliminary notice. Read the original table on pp. 1–2 "
                    "and the following clauses. Do not transfer provisional codes or counts "
                    "to a later detailed notice.")
        if digest == APPSC_AGE:
            if "read as 18-44" not in first or "notified as 20-44" not in first:
                raise IngestionError("age_revision_incomplete")
            return ("APPSC correction, pp. 1–2. Group II 37/2026 code 05 changes from 20–44 "
                    "to 18–44 on 1 July 2026. Check the revised service rules and the separate "
                    "question-paper provisions for notices 16, 17 and 18.")
        if digest in APPSC_EXTENSIONS:
            end = APPSC_EXTENSIONS[digest]
            numbers = dict.fromkeys(re.findall(r"(?<![\d/])\d\d/2026", first))
            if end not in first or not numbers:
                raise IngestionError("extension_incomplete")
            return f"APPSC p. 1 extension to {end} at 23:59 IST for {', '.join(numbers)}."
    if source == "SSC_BOARD":
        if digest == SSC_PHASE_XIV_SHORTLIST:
            if not all(anchor in first for anchor in (
                "Phase-XIV/2026/Selection Posts", "para 19.8", "28.12.2026",
                "For each vacancy reserved for any Horizontal category, in the ratio of 1:30",
            )):
                raise IngestionError("unverified_clause")
            return ("SSC Phase XIV Selection Posts, 28 December 2026, p. 1, para 19.8. "
                    "Shortlist 1:30 for up to five vacancies and 1:15 with a minimum of 150 "
                    "above five. Each horizontal reservation vacancy uses 1:30. "
                    "Other terms remain unchanged.")
        if digest == SSC_CSSS:
            return ("SSC Grade C LDCE addendum of 24 December, pp. 1–2. CSSS direct-recruit Grade D "
                    "only. Select list 2018 gives five months of relief on the result-to-cutoff interval "
                    "and up to six months on five years of continuous service. Select list 2019 gives "
                    "one year on approved service, up to 23 months on the result interval and up to "
                    "two years on continuous service. Check individual joining dates. No deadline change.")
        if digest == SSC_SERVICE:
            return ("SSC Grade C LDCE p. 1. For Armed Forces Headquarters Stenographers only, "
                    "approved service is counted on 1 July instead of 1 January 2026. "
                    "Online close 22 December 2026 at 23:00. Printed copies by 5 January 2027 "
                    "at 18:00, or 12 January at 18:00 for the specified locations.")
        if digest in SSC_SEATS:
            rows = re.findall(r"\b[ABC] (MTS \(18-2[57]yrs\)|Havaldar) (?:\d+ ){5}(\d+)",
                              " ".join(pages[2].split()) if len(pages) >= 3 else "")
            if len(rows) != 3 or sum(int(n) for _, n in rows) != SSC_SEATS[digest]:
                raise IngestionError("ssc_vacancy_conflict")
            return ("SSC p. 3 vacancy snapshot. " + ", ".join(f"{k} {n}" for k, n in rows)
                    + f". Total {SSC_SEATS[digest]}. Do not combine separate snapshots.")
    if source != "IBPS_CRP":
        return None
    if digest == "53f0d56f2cca4fa277a0434284f0431fde421c6cd30fc660ae0a813479e9d597":
        return ("IBPS PO/MT XVI p. 1, 24 December 2026. Indicative total 8,302. "
                "The category columns reconcile to this total. Keep earlier snapshots separate.")
    if digest == "d63cd4dc12c2c9fcf6db5ca0fdbce86047ac5e610d4eb394e3b9caae5232585c":
        return ("IBPS SPL XVI pp. 1–3, 24 December 2026. Indicative totals by role are "
                "Agriculture 436, HR 60, IT 376, Law 125, Marketing 10 and Rajbhasha 102. "
                "Combined 1,109. Preserve non-reporting bank entries as unknown.")
    if digest in RURAL_EXTENSIONS:
        end = RURAL_EXTENSIONS[digest]
        if end not in first:
            raise IngestionError("ibps_extension_missing")
        return (f"IBPS regional rural banks p. 1. Registration and payment extended to {end}. "
                "Other terms are unchanged. Do not move the qualification cutoff automatically.")
    if digest == CSA_WITHDRAWAL:
        return ("CSA XV p. 1 withdraws the 26 August 2025 disability guidelines corrigendum. "
                "Check the applicable replacement before relying on accommodations.")
    if digest in ACCOMMODATIONS:
        return ("IBPS disability and examination accommodation provisions, pp. 1–6. "
                "Check later withdrawals. These do not establish recruitment qualifications.")
    if digest in IBPS_SEATS:
        return "IBPS indicative vacancy annexure. Verify the edition, bank, region and category separately."
    if digest in IBPS_REVISIONS:
        return "IBPS vacancy revision, p. 1. Reconcile the corresponding annexure before using totals."
    if digest in IBPS_SCHEDULES:
        return "IBPS preliminary timetable, p. 1. Verify dates against the detailed cycle and amendments."
    return None
