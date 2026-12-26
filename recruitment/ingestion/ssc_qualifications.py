"""Official Phase XIV candidate-search evidence. No credentials or applicant data."""

from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import json
import math
import os
import re

from django.conf import settings

from recruitment.ingestion.http import IngestionError
from recruitment.ingestion.ssc_clauses import structure
from recruitment.ingestion.ssc_manifest import SUBJECTS

AD = "xjd6vda6wff7yuus"
SUBJECT = "https://ssc.gov.in/api/admin/5.1/getSubjectById?id="
DIRECTORY = "https://ssc.gov.in/api/ro-nodal/15.1/fetchAllCandidateCreatedPosts"
LINKS_PIN = "0595b98efd800b2a5492867750be9fa397ab4a64b58ef91b53b51d66c7d40f94"


def require(condition, reason):
    if not condition:
        raise IngestionError(reason)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def now():
    return datetime.now(timezone.utc).isoformat()


def folder():
    return settings.INGESTION_LOG_PATH.parent / "ssc-phase-xiv"


def save(path, data):
    path.parent.mkdir(exist_ok=True, parents=True)
    temp = path.with_suffix(f".{os.getpid()}.tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    temp.replace(path)


def directory(client, index):
    response = client.get(DIRECTORY)
    data = response.json()
    require(str(response.url) == DIRECTORY and str(data["statusCode"]) == "200"
            and data["status"] == "success", "directory_unavailable")
    rows = {}
    for item in data["data"]:
        code = item["postCategoryCode"]
        if item["rhqAdvertisementId"] != AD:
            continue
        require(code not in rows and code in index and item["id"] and item["regionId"],
                "ambiguous_directory")
        rows[code] = item
    require(set(rows) == {k for k, row in index.items() if row["directory_listed"]},
            "directory_scope_changed")
    require(len(set(item["id"] for item in rows.values())) == len(rows), "duplicate_identity")
    return rows, digest(response.content)


def bind(row, listed, record):
    code = record["code"]
    require(all(row[key] == listed[key] for key in
                ("id", "postCategoryCode", "regionId", "rhqAdvertisementId"))
            and row["isActive"] is True and row["postCategoryCode"] == code
            and row["rhqAdvertisementId"] == AD, "wrong_post")
    for child in (row["rhqSelectionPost"], row["rhqPostVacancy"]):
        require(child["rhqPostDetailId"] == listed["id"] and child["postCategoryCode"] == code
                and child["rhqAdvertisementId"] == AD, "detached_child")
    ids = []
    for value in row["rhqSelectionPost"]["postSubject"]:
        key = json.loads(value)["postSubjectId"]
        require(isinstance(key, str) and re.fullmatch("[a-z0-9]{8,32}", key)
                and key not in ids, "invalid_subject_id")
        ids.append(key)
    require(ids, "missing_subject")
    def label(s):
        return " ".join(s.casefold().split())
    conflicts = []
    if label(row["postName"]) != label(record["title"]):
        conflicts.append("title")
    if label(row["userDepartmentName"]) != label(record["department"]):
        conflicts.append("department")
    if [int(row["minAge"]), int(row["maxAge"])] != [record["age_min"], record["age_max"]]:
        conflicts.append("age")
    return {
        "id": row["id"], "region": row["regionId"], "subjects": ids, "conflicts": conflicts,
        "title": row["postName"], "department": row["userDepartmentName"],
        "skill_test": row["isSkillTestRequired"], "skills": row["typeOfSkills"],
        "remarks": row["additionalRemarks"], "genders": row["selectedGenders"],
    }


def collect(client, index):
    rows, version = directory(client, index)
    regions = defaultdict(set)
    for code, item in rows.items():
        regions[item["regionId"]].add(code)
    result, unresolved = {}, {}
    for region, codes in sorted(regions.items()):
        found = set()
        for page in range(1, math.ceil(len(codes) / 10) + 1):
            response = client.ssc_region(AD, region, page)
            data = response.json()
            meta = data["paginate"]
            require(str(data["statusCode"]) == "200" and meta["currentPage"] == page
                    and meta["totalRecords"] == len(codes)
                    and len(data["data"]) == min(10, len(codes) - len(found)), "incomplete_page")
            for row in data["data"]:
                code = row["postCategoryCode"]
                require(code in codes and code not in found, "page_identity_drift")
                found.add(code)
                receipt = dict(page=page, region=region, page_sha256=digest(response.content),
                               observed=now())
                try:
                    result[code] = {**bind(row, rows[code], index[code]), **receipt}
                except (IngestionError, ValueError, KeyError, TypeError, AttributeError) as exc:
                    unresolved[code] = dict(receipt, reason=getattr(exc, "code", "invalid_row"))
        require(found == codes, "incomplete_region")
    require(directory(client, index)[0] == rows, "directory_changed_during_scan")
    return {"advertisement": AD, "directory_sha256": version, "posts": result,
            "unresolved": unresolved, "observed": now()}


def subject_url(key):
    require(isinstance(key, str) and re.fullmatch("[a-z0-9]{8,32}", key), "invalid_subject_id")
    return SUBJECT + key


def fetch_subject(client, key):
    url = subject_url(key)
    response = client.get(url, max_bytes=256 * 1024)
    data = response.json()
    require(str(response.url) == url and str(data["statusCode"]) == "200"
            and len(data["data"]) == 1, "unknown_subject")
    row = data["data"][0]
    text = row["description"]
    require(row["id"] == key and isinstance(text, str) and text.strip(), "wrong_subject")
    return dict(id=key, url=url, description=text, sha256=digest(text.encode()),
                receipt=digest(response.content), observed=now())


def read_subject(key):
    url = subject_url(key)
    path = folder() / "subjects" / (key + ".json")
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    require(data["url"] == url and data["id"] == key and data["description"].strip()
            and data["sha256"] == digest(data["description"].encode()), "corrupt_subject")
    return data


def recover(client, inventory, limit):
    require(type(limit) is int and 1 <= limit <= 80, "invalid_batch_size")
    keys = sorted({s for p in inventory["posts"].values() for s in p["subjects"]})
    pending = [k for k in keys if read_subject(k) is None]
    for key in pending[:limit]:
        record = fetch_subject(client, key)
        save(folder() / "subjects" / (key + ".json"), record)
    return {"total": len(keys), "attempted": min(limit, len(pending)),
            "pending": max(0, len(pending) - limit)}


def validate_inventory(data):
    """Bind reviewed IDs and terms. Pagination and observation time can change."""
    rows, unresolved = data["posts"], data["unresolved"]
    require(data["advertisement"] == AD and not rows.keys() & unresolved.keys()
            and set(unresolved) == {"CR10226"}, "unexpected_inventory")
    stable = {code: {k: v for k, v in entry.items()
                     if k not in ("observed", "page", "page_sha256")}
              for code, entry in (rows | unresolved).items()}
    require(digest(json.dumps(stable, sort_keys=True).encode()) == LINKS_PIN,
            "subject_links_changed")
    require(set(rows) == set(SUBJECTS) and all(
        entry["subjects"] == [SUBJECTS[code][0]] for code, entry in rows.items()
    ), "subject_manifest_changed")
    return data


def inventory():
    return validate_inventory(json.loads((folder() / "directory.json").read_bytes()))


def inspect_code(row, data):
    code = row["code"]
    if code in data["unresolved"]:
        return {"state": "identity_conflict", **data["unresolved"][code]}
    if code not in data["posts"]:
        return {"state": "absent_from_directory"}
    entry = data["posts"][code]
    key, = entry["subjects"]
    subject = read_subject(key)
    if not subject:
        return {"state": "awaiting_recovery"}
    known = row["detail"]
    state = "unreviewed_text"
    if code in SUBJECTS and SUBJECTS[code] != (key, subject["sha256"]):
        state = "changed_qualification"
    elif known:
        state = ("matches_reviewed_text" if known["subject_text_sha256"] == subject["sha256"]
                 else "changed_qualification")
    elif code in SUBJECTS:
        clauses = structure(code, subject)
        state = "ambiguous_clauses" if clauses["ambiguous"] else "mapped_clauses"
        return {"state": state, "listing": entry, "subject": subject, "clauses": clauses}
    return {"state": state, "listing": entry, "subject": subject}
