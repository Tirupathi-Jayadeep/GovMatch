"""Manually read essential education and service clauses. All still require review."""
from recruitment.ingestion.ssc_manifest import SUBJECTS


def route(label, *, years=None, degrees=None, branches=None):
    result = {"review_summary": label, "experience_years": years}
    if degrees:
        result["degrees"] = degrees
    if branches:
        result["branches"] = branches
    return result


def reviewed():
    by_code = {}

    def assign(codes, *routes):
        for code in codes.split():
            if code not in SUBJECTS or code in by_code:
                raise ValueError("Invalid or duplicate reviewed code")
            by_code[code] = list(routes)

    assign("CR13326 ER14226 ER14426 NR12526", route("Matriculation or equivalent."))
    assign("NR10926 WR13826 NE10526 SR13426 CR13726 ER10926 SR13026",
           route("Matriculation or equivalent from a recognized board."))
    assign("CR12726", route("Master's in Zoology.", branches=["Zoology"]))
    assign("ER13426", route("Class XII or equivalent with science."))
    assign("NW10826", route("Class XII with science from a recognized board."))
    assign("WR14026", route("Class XII with science from a recognized board or university."))
    assign("MP10326", route("Higher secondary or equivalent with science from a recognized board."))
    assign("SR13726", route("Intermediate or 10+2 with science from a recognized board or university."))
    assign("WR13226 ER11726", route("Class XII or equivalent from a recognized board or university."))
    assign("ER13926", route("Recognized MSc in Zoology.", degrees=["MSc"], branches=["Zoology"]))
    assign("KK12726", route("Matriculation with science from a recognized board."))
    assign("ER14026", route("Matriculation or equivalent with science from a recognized board."))
    assign("ER10226 ER10326", route("Recognized BSc with Botany or Horticulture.",
                                     degrees=["BSc"], branches=["Botany", "Horticulture"]))
    assign("NR13626", route("Architecture diploma from a recognized university or institute.",
                            degrees=["Diploma"], branches=["Architecture"]))
    assign("ER10526", route("Recognized MSc in Botany or Horticulture.", degrees=["MSc"],
                            branches=["Botany", "Horticulture"]))
    assign("CR13426", route("Master's in Chemistry from a recognized university or institution.",
                            branches=["Chemistry"]))
    assign("NR12826", route("Recognized science bachelor's with Zoology.", branches=["Zoology"]))
    for code, subject in {
        "WR10526": "Civil Engineering", "WR10626": "Mechanical Engineering",
        "WR10826": "Electrical Engineering", "WR10926": "Computer Science Engineering",
    }.items():
        assign(code, route(f"Recognized degree in {subject} or equivalent.", branches=[subject]))
    for code, subject in {
        "WR11026": "Geo-Physics", "WR11126": "Physics",
        "WR11226": "Mathematics", "WR11326": "Chemistry",
    }.items():
        assign(code, route(f"Recognized master's in {subject} or equivalent.", branches=[subject]))
    for code, subject in {
        "WR11426": "Physics", "WR11526": "Chemistry", "WR11626": "Computer Science",
        "WR11726": "Mathematics", "WR11826": "Statistics",
    }.items():
        assign(code, route(f"Recognized BSc specializing in {subject}.",
                           degrees=["BSc"], branches=[subject]))
    assign("NR11326 NR11426", route("Recognized Commerce or Economics degree.",
                                    branches=["Commerce", "Economics"]),
           route("Recognized law degree.", branches=["Law"]))
    assign("NR10326 NR10426", route("Recognized BSc with Botany or Zoology.",
                                   degrees=["BSc"], branches=["Botany", "Zoology"]),
           route("Recognized BSc in Agriculture.", degrees=["BSc"], branches=["Agriculture"]))
    assign("ER10426", route("Recognized master's in Organic Chemistry or Bio-Chemistry.",
                            branches=["Organic Chemistry", "Bio-Chemistry"]))
    assign("NW10226", route("Recognized master's in Geophysics or Applied Geophysics.",
                            branches=["Geophysics", "Applied Geophysics"]))
    assign("KK12526", route("Matriculation with science."),
           route("Diploma in Sericulture from a recognized institution.",
                 degrees=["Diploma"], branches=["Sericulture"]))
    assign("NR19826", route("Recognized degree in any discipline and NCC C certificate."))
    assign("NR11526", route("Recognized law degree and knowledge of computer operation.",
                            branches=["Law"]))
    assign("SR13826", route("Matriculation or equivalent and English typing at least 30 wpm."))
    assign("MP12926", route("Class X pass and two years as a cook in a government or private "
                            "institution's canteen.", years=2))
    assign("KK10326", route("Recognized master's in Chemistry, Agricultural Chemistry or Soil Science.",
                            branches=["Chemistry", "Agricultural Chemistry", "Soil Science"]))
    assign("NR10826", route("Recognized bachelor's in Commerce, Economics, Statistics or Mathematics.",
                            branches=["Commerce", "Economics", "Statistics", "Mathematics"]))
    return by_code


def attach(index):
    for code, paths in reviewed().items():
        row = index[code]
        if row["detail"] or row["status"] != "unverified" or not row["directory_listed"]:
            raise ValueError("Review links changed")
        key, digest = SUBJECTS[code]
        row["evidence"]["public_page"] = "https://ssc.gov.in/rhq-selection-post/rhq-post-details"
        row["detail"] = {
            "paths": paths, "subject_text_sha256": digest, "common_note_offset": None,
            "utc": "2026-12-22", "subject_id": key,
        }
