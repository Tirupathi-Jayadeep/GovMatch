"""Original APPSC detailed notices only. Earlier provisional tables have different posts."""
from datetime import date, datetime, time
import re

from recruitment.ingestion.http import IngestionError
from recruitment.models import Post

# Notice number, p. 1 title, original seats (including carried seats), base age.
SINGLES = {
    12: ("District Probation Officer Grade II / Intake Probation Officer", 15, 25, 44),
    13: ("Supervisor Grade I (Women Development and Child Welfare)", 31, 18, 44),
    15: ("Draughtsman Grade II (Technical Assistant)", 20, 18, 44),
    16: ("Forest Range Officer", 5, 18, 30),
    17: ("Forest Section Officer", 26, 18, 30),
    18: ("Forest Beat Officer", 23, 18, 30),
    23: ("Executive Officer Grade III", 104, 18, 44),
    24: ("Industrial Promotion Officer", 78, 18, 44),
    31: ("Assistant Director (Mines)", 1, 18, 44),
    32: ("Technical Assistant (Mines and Geology)", 36, 18, 44),
    33: ("Royalty Inspector (Mines and Geology)", 9, 18, 44),
    34: ("Lab Assistant (Mining)", 1, 18, 44),
    35: ("Assistant Chemical Examiner", 9, 18, 44),
    36: ("Assistant Motor Vehicle Inspector", 50, 21, 36),
}
EDITIONS = {
    "1c9bc9d0133eb252b56c0049f6ea612b40c86a8fb30f394808158ef18df3d611": 33,
    "db2af45acbad939dab64359362eaada7e9ff22f30d4859c0702c775e86f6d6e0": 16,
    "15fa3395f877eca119598cf3f3a2e8fa0b407bf0d8052222997bf00fc5541708": 17,
    "1fab8cc8c4f592825aabd623d12738595d1ef7b1c8517363ae2c81eff3743af3": 15,
    "f9824255d9fb52941ac32acdc947c90e0a920d6b6eddb246a65f63f003df0cc6": 24,
    "41a01c6cd91d86c6966d27cd38adce0fd2666921adc27d8016c92c2ff223d472": 13,
    "6f20122a206ff53d6b980d3026fd22196daf90ba7acb8c950ce9575e4b84bcb6": 12,
    "fc3eff973f49d703450165ffb54de8a989e7ab134a450212ece372bc5b3170be": 23,
    "cb7c87446662271ccd1dd5b62c2710deb9e980e52bf28e0cd08bbdb5dec37014": 18,
    "68e908c9854b5d0b246f350d060933fd8d98c6049ae89d9ca0696c5b45afefd9": 27,
    "ad9b57bf5f4a919b3925a5ca0705b6683f0e32470218a2f70e51934430a1f425": 31,
    "605af3a97ab6ffc835d67cd9c1e839ac3b219481c9615f53f9e1d6287f97184c": 32,
    "b94f0fbc6f705477846727ea9e475c8bb859a72133726423c8c5d65dc4a25a2d": 34,
    "a66d61be6558387644ed6642f27bca764ef1753f6ac0cd2a6c61a6a219fb6f1f": 35,
    "aed85664ba7ce5b2fdb46da90662828d0c252772079ea600480bf3bb761bf7cb": 36,
    "cb85813445d62eb1579218ebef7682fbd7fbc4ab43886dd32b35f53eeecc34b6": 38,
}


def table(number, flat):
    if number in SINGLES:
        title, count, low, high = SINGLES[number]
        if f"{low}-{high}" not in flat[0] or not re.search(rf"\b{count:02}\b", flat[0]):
            raise IngestionError("appsc_age_or_seats")
        parts = re.split(r"PARA\s*-\s*3\b", flat[1], flags=re.I)
        if len(parts) != 2:
            raise IngestionError("appsc_education_boundary")
        clause = re.split(r"PARA\s*-\s*4\b", parts[1], flags=re.I)[0].strip()
        if len(clause) < 300:
            raise IngestionError("appsc_education_incomplete")
        yield title, count, low, high, 2, clause
        return
    engineering = number == 27
    pattern = (r"(\d\d) (Assistant Executive Engineer .*?) (\d+) 18-44" if engineering
               else r"(\d\d) (Assistant Director in A.P. State Forensic Science Service, [A-Za-z ]+) (\d\d)")
    seats = re.findall(pattern, flat[0])
    size, total = (8, 503) if engineering else (4, 8)
    if ([c for c, _, _ in seats] != [f"{i:02}" for i in range(1, size+1)]
            or sum(int(x[2]) for x in seats) != total or "18-44" not in flat[0]):
        raise IngestionError("appsc_table_mismatch")
    marker = (r"\b(\d)\. Assistant Executive Engineers? " if engineering
              else r"\b(\d\d) Assistant Director in A\.P\. State Forensic Science Service")
    starts = [(int(m[1]), p, m.start()) for p in range(2, 5) for m in re.finditer(marker, flat[p-1])]
    if [s[0] for s in starts] != list(range(1, size+1)):
        raise IngestionError("appsc_role_mismatch")
    for (key, page, pos), (code, name, count) in zip(starts, seats):
        end = starts[key][2] if key < size and starts[key][1] == page else None
        clause = re.split(r"PARA\s*-\s*4\b|NOTE: If the", flat[page-1][pos:end])[0].strip()
        if len(clause) < 100:
            raise IngestionError("appsc_table_clause")
        yield f"{code} · {name}", int(count), 18, 44, page, clause


def stage(notice, pages):
    number = EDITIONS.get(notice.content_hash)
    flat = [" ".join(p.split()) for p in pages]
    if not number or len(flat) < 4 or f"{number}/2026" not in flat[0]:
        raise IngestionError("appsc_detail_missing")
    dates = re.findall(r"\d\d[./]\d\d[./]20\d\d", flat[0])
    minute = 55 if number == 33 else 59
    if len(dates) < 4 or f"11:{minute} P.M" not in flat[0]:
        raise IngestionError("appsc_dates_missing")
    issued, opened, closed, cutoff = [
        datetime.strptime(d.replace(".", "/"), "%d/%m/%Y").date() for d in dates[:4]
    ]
    if issued != opened or opened >= closed or cutoff != date(2026, 7, 1):
        raise IngestionError("appsc_dates_conflict")
    notice.published_on, notice.last_date = issued, closed
    notice.age_cutoff_date, notice.closing_time = cutoff, time(23, minute)
    posts = []
    for title, seats, low, high, page, clause in table(number, flat):
        common = ("Verify citizenship, applicable service rules, locality, reservation, "
                  "concessions and equivalence against the complete notice.")
        if number in (16, 17, 18, 36):
            common += " Physical standards continue on p. 3. Check measurements, tests and exemptions."
        if number == 13:
            common += " Verify the women-only condition on page 1."
        if number == 23:
            common += " Review the special endowments service conditions on page 2."
        posts.append(Post(
            notification=notice, post_name=title, vacancies=seats, age_min=low, age_max=high,
            description=(f"Original registration {opened} through {closed} at 23:{minute} IST. "
                         f"Base age on {cutoff}. Check subsequent amendments."),
            qualification_text=f"See APPSC {number}/2026, PDF p. {page}.",
            source_page=page, source_clause=clause, needs_review=True, confidence="medium",
            pathways={"reference": f"APPSC {number}/2026 pp. 1 and {page}.",
                      "qualification_cutoff": issued.isoformat(), "common": common, "limits": {},
                      "routes": [{"label": clause if len(clause) <= 600 else
                                  f"Check every prescribed qualification and alternative on p. {page}."}]},
        ))
    if number == 33:
        post, = posts
        if ("TOTAL 09" not in flat[0] or "along with B.Sc. in Geology" not in post.source_clause
                or "shall not be required to possess any practical experience" not in post.source_clause):
            raise IngestionError("royalty_inspector_routes_missing")
        post.pathways.update(experience_cutoff=issued.isoformat(), routes=[
            {"label": "B.Sc. Geology plus qualifying practical experience in the activities specified on p. 2.",
             "years": 2},
            {"label": "B.Sc. Geology together with M.Sc. Geology or Applied Geology, or M.Sc. (Tech.) "
                      "Applied Geology from a UGC-recognised university. Practical experience waived."},
        ])
    return posts
