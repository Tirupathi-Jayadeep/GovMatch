"""Ministry examination rules paired with independently corroborated UPSC listings."""
from datetime import date
from urllib.parse import urlsplit

from recruitment.ingestion.http import IngestionError
from recruitment.models import Post

HOST = "egazette.gov.in"
BASE = "https://egazette.gov.in/WriteReadData/2026/"
CDS = "70b4ac954a2a2cf59e027969b168ffdd8e0d308f83e62640ef78452480562774"
NDA = "68dfa48fabe53bbfbd04e9707d223203ed544388af6bb9fae42f15b2f7d97ed5"
CBI = "68ebfb060ecc2c7fd83929b8bdcae2b5f185c4af4978e4d0a68b494d6c3da3ee"
RULES = {
    CDS: ("Combined Defence Services Examination (I), 2027", "Notif-CDSE-I-27-Engl-02122027.pdf",
          date(2026, 12, 2), BASE + "278757.pdf"),
    NDA: ("National Defence Academy and Naval Academy Examination (I), 2027",
          "Notif-NDANA-I-27-Engl-02122027.pdf", date(2026, 12, 2), BASE + "278759.pdf"),
    CBI: ("CBI (DSP) LDCE, 2027", "Notif-CBI-DSP-LDCE-2027-Engl-161226.pdf",
          date(2026, 12, 16), BASE + "278880.pdf"),
}


def match_listing(title, attachment, published):
    return next((url for name, file, issued, url in RULES.values()
                 if (name, file, issued) == (title, attachment, published)), None)


def draft(notice, title, seats, page, clause, common, routes, *, dob=None, years=None):
    if not clause.strip():
        raise IngestionError("gazette_clause_missing")
    pathways = {
        "reference": f"Gazette of India {notice.published_on}, PDF p. {page}.",
        "common": common, "limits": {},
        "routes": [{"label": r, **({"years": years} if years else {})} for r in routes],
    }
    if dob:
        pathways["dob_windows"] = {"base": list(dob)}
    if years:
        pathways["experience_cutoff"] = "2026-01-01"
    return Post(
        notification=notice, post_name=title, vacancies=seats, needs_review=True, confidence="medium",
        source_page=page, source_clause=clause, pathways=pathways,
        description=("Official examination rules. Verify subsequent amendments, application instructions "
                     "and medical standards. Vacancy estimates include reserved seats where applicable."),
        experience="4 years of regular service" if years else None,
        qualification_text=" / ".join(routes),
    )


def stage(notice, pages):
    edition = RULES.get(notice.content_hash)
    if (not edition or notice.url != edition[3] or urlsplit(notice.url).hostname != HOST
            or notice.published_on not in (None, edition[2])):
        raise IngestionError("gazette_edition_mismatch")
    notice.published_on = edition[2]
    flat = [" ".join(p.split()) for p in pages]
    if notice.content_hash == CBI:
        if len(flat) < 15 or "04 years of regular service" not in flat[14]:
            raise IngestionError("gazette_service_missing")
        notice.age_cutoff_date = date(2026, 1, 1)
        clause = flat[14].partition("3. The candidates")[2].partition(" 7. After")[0]
        if "02nd January, 1986" not in clause or "Graduation" not in clause:
            raise IngestionError("gazette_service_clause")
        return [draft(
            notice, "CBI Deputy Superintendent of Police · departmental LDCE", None, 15,
            "3. The candidates" + clause,
            "Departmental applicants only. Clean service record. Four regular years including "
            "training by 1 January 2026. Born on or after 2 January 1986, with up to five years "
            "of SC/ST relief. Check Appendix II physical standards and hard-copy routing.",
            ["Recognised graduation and Sub-Inspector service (level 7).",
             "Recognised graduation and Inspector service (level 8)."], years=4,
        )]
    if len(flat) < 45:
        raise IngestionError("gazette_incomplete")
    if notice.content_hash == NDA:
        if "Total 370 24 394" not in flat[40] or "01st July, 2011" not in flat[41]:
            raise IngestionError("gazette_nda_table")
        text = flat[42].partition("(c) Educational Qualifications:")[2]
        army, sep, other = text.partition("(ii) For Air Force")
        if not sep or "12th Class" not in army or "Chemistry" not in other:
            raise IngestionError("gazette_nda_clause")
        rows = [("Army", 208), ("Navy", 42), ("Air Force flying", 92),
                ("Air Force technical ground duties", 18), ("Air Force non-technical ground duties", 10),
                ("Naval Academy 10+2 cadet entry", 24)]
        return [draft(
            notice, "NDA / NA · " + name, count, 43,
            army.strip() if not i else "(ii) For Air Force" + other.partition(" Candidates who")[0],
            "Unmarried applicants only. Check pp. 41–44 for sex-specific quotas, nationality "
            "and appearing-candidate proof by 24 December 2027. Medical standards in Appendix II.",
            ["Class 12 or equivalent." if not i else "Class 12 or equivalent with Physics, Chemistry and Mathematics."],
            dob=("2008-07-01", "2011-07-01"),
        ) for i, (name, count) in enumerate(rows)]
    if "Total 451" not in flat[40] or "Commercial Pilot Licence" not in flat[42]:
        raise IngestionError("gazette_cds_table")
    text = flat[44].partition("(c) Educational Qualifications:")[2]
    first, _, rest = text.partition("(ii) For Indian Naval Academy")
    naval, _, air = rest.partition("(iii) For Air Force Academy")
    if not first or not naval or not air:
        raise IngestionError("gazette_cds_clause")
    degree = ["Recognised university degree or equivalent."]
    rows = [
        ("Indian Military Academy", 100, first.strip(), degree, "2004-01-01", "2009-01-01"),
        ("Indian Naval Academy", 26, "(ii) For Indian Naval Academy" + naval.rstrip(),
         ["Engineering degree.", "BSc with Physics as core or elective. Check 10+2 Physics and Mathematics."],
         "2004-01-01", "2009-01-01"),
        ("Air Force Academy", 32, "(iii) For Air Force Academy" + air.partition(" Graduates with")[0],
         ["Recognised degree with 10+2 Physics and Mathematics.", "Bachelor of Engineering."],
         "2004-01-01", "2008-01-01"),
        ("Officers’ Training Academy · men", 275, first.strip(), degree, "2003-01-01", "2009-01-01"),
        ("Officers’ Training Academy · women", 18, first.strip(), degree, "2003-01-01", "2009-01-01"),
    ]
    posts = []
    for index, (name, seats, clause, routes, start, end) in enumerate(rows):
        common = ("Check nationality, sex, marriage, withdrawal and medical restrictions on "
                  "pp. 43–45 and appendices. Final-year proof deadline on p. 45 is "
                  + ("13 November 2027." if index == 2 else
                     "1 April 2028." if index >= 3 else "1 January 2028."))
        if index == 2:
            common += (" Base DOB 1 January 2004 through 1 January 2008. A valid current DGCA "
                       "commercial pilot licence may extend the start to 1 January 2002.")
        posts.append(draft(notice, "CDS · " + name, seats, 45, clause, common, routes,
                           dob=None if index == 2 else (start, end)))
    return posts
