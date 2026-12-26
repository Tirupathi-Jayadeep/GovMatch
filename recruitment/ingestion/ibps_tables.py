"""Review drafts for two IBPS tables, indexed by original file digest and PDF page."""
from datetime import date, datetime

from recruitment.ingestion.http import IngestionError
from recruitment.models import Post

SPECIALISTS = "2293242c12b406cdee2e6c47693048a77bfdb2980606cf8a3e66e7e3d72154bd"
RURAL = "ae98e1b38b87281940c6ecdfad643f5c73d2656ad7881751253e8730247e269e"
ORIGINALS = {SPECIALISTS, RURAL}

# Left boundaries in table order. The next row on the same page terminates each quote.
SPECIALIST_ROWS = [
    (13, "01 IT Officer", 0, 0),
    (13, "02 Agricultural Field Officer", 0, 0),
    (14, "03 Rajbhasha Adhikari", 0, 0),
    (14, "04 Law Officer", 0, 0),
    (14, "05 HR/Personnel Officer", 0, 0),
    (14, "06 Marketing Officer", 0, 0),
]
RURAL_ROWS = [
    (18, "Office Assistants (Multipurpose)", 0, 0),
    (18, "Officer Scale-I (Assistant Manager)", 1, 0),
    (19, "Officer Scale-II General Banking Officer (Manager)", 2, 2),
    (19, "Information Technology Officer", 2, 1),
    (19, "Chartered Accountant Certified Associate", 2, 1),
    (19, "Law Officer Degree", 2, 2),
    (19, "Treasury Manager", 2, 1),
    (19, "Marketing Officer", 2, 1),
    (19, "Agricultural Officer", 2, 2),
    (20, "Officer Scale-III (Senior Manager)", 3, 5),
]
RURAL_AGES = [
    (18, 28, "02.09.1998", "01.09.2008"), (18, 30, "02.09.1996", "01.09.2008"),
    (21, 32, "02.09.1994", "01.09.2005"), (21, 40, "02.09.1986", "01.09.2005"),
]


def drafts(notice, pages):
    rural = notice.content_hash == RURAL
    rows = RURAL_ROWS if rural else SPECIALIST_ROWS
    flat = [" ".join(page.split()) for page in pages]
    month = 9 if rural else 7
    deadline = date(2026, month, 21)
    if (notice.content_hash not in ORIGINALS or len(flat) < (21 if rural else 15)
            or f"01.{month:02}.2026 to 21.{month:02}.2026" not in flat[0]):
        raise IngestionError("ibps_table_window")
    cycle = "IBPS Regional Rural Banks XV" if rural else "IBPS Specialist Officers XVI"
    posts = []
    for i, (page, marker, scale, years) in enumerate(rows):
        _, found, tail = flat[page-1].partition(marker)
        if not found:
            raise IngestionError("ibps_table_row")
        if i + 1 < len(rows) and rows[i+1][0] == page:
            stop = rows[i+1][1]
        elif i == len(rows)-1:
            stop = " Note: i." if rural else " * * In case of dual"
        else:
            stop = ""
        if stop:
            tail, found, _ = tail.partition(stop)
            if not found:
                raise IngestionError("ibps_table_boundary")
        clause = (marker + tail).removesuffix("Officer Scale-II Specialist Officers (Manager) ").strip()
        title = marker.removesuffix(" Certified Associate").removesuffix(" Degree")
        if rural and 3 <= i <= 8:
            title = "Scale II · " + title
        minimum, maximum, first, last = (RURAL_AGES[scale] if rural else
                                         (20, 30, "02.07.1996", "01.07.2006"))
        if first not in flat[6 if rural else 5] or last not in flat[6 if rural else 5]:
            raise IngestionError("ibps_age_evidence")
        common = (f"Use inclusive base DOB {first} through {last}. Verify citizenship and "
                  f"concessions on pp. {'6–8' if rural else '6–7'}. ")
        if rural:
            common += "Verify post-qualification service. Preferences are separate from requirements."
            if scale < 2:
                common += " Check local language proficiency and acquisition period on pp. 20–21."
        else:
            common += "No equivalent qualifications. Check specialisation restrictions on p. 14."
            if i:
                common += " Verify computer training or study evidence on p. 14."
        description = (f"Original registration 1–21 {deadline:%B %Y} (p. 1). "
                       f"Check fees on p. {21 if rural else 15} and reconcile all changes.")
        if rural:
            description += " Registration and payment extended to 27 September 2026. Qualification cutoff unchanged."
        if i == 1:
            continuation = flat[page].partition(rows[i+1][1])[0]
            description += f" Continued on PDF page {page+1} · {continuation}"
        routes = clause.split(" OR ") if not rural and i in (0, 2) else [clause]
        if rural and i == 5:
            routes = ["Two years of advocacy with the specified law degree.",
                      "Two years as a bank or financial institution law officer with the specified degree."]
        if rural and i == 6:
            routes = ["Chartered Accountant and relevant experience.",
                      "MBA Finance and relevant experience."]
        pathways = {
            "dob_windows": {"base": [datetime.strptime(v, "%d.%m.%Y").date().isoformat()
                                     for v in (first, last)]},
            "reference": f"{cycle}, PDF p. {page}", "limits": {}, "common": common,
            "qualification_cutoff": deadline.isoformat(),
            "routes": [{"label": route if len(route) <= 600 else f"Verify the complete clause on p. {page}.",
                        **({"years": years} if years else {})} for route in routes],
        }
        if years:
            pathways["experience_cutoff"] = deadline.isoformat()
        posts.append(Post(
            notification=notice, post_name=title, source_page=page, source_clause=clause,
            description=description, qualification_text=f"{cycle}. Check full qualification on p. {page}.",
            experience=f"{years} years after qualification" if years else None,
            age_min=minimum, age_max=maximum, pathways=pathways, needs_review=True, confidence="medium",
        ))
    return posts


def stage(notice, pages):
    posts = drafts(notice, pages)
    month = 9 if notice.content_hash == RURAL else 7
    notice.age_cutoff_date = date(2026, month, 1)
    # CRP RRBs XV extension (39c393…), p. 1 leaves the qualification date unchanged.
    notice.last_date = date(2026, month, 27 if month == 9 else 21)
    return posts
