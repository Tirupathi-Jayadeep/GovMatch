"""Edition-specific staff checks. Never infer a category, roster seat or award."""
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from recruitment.ingestion import appsc_december, appsc_editions, core_evidence, ibps_xvi


class ClaimFacts(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    category: Literal["UR", "SC", "ST", "OBC", "BC", "EWS", "EBC"] | None = None
    category_certificate: bool | None = None
    certificate_issued: date | None = None
    central_list: bool | None = None
    non_creamy: bool | None = None
    ap_community: bool | None = None
    disability_percent: float | None = Field(None, ge=0, le=100)
    disability_certificate: bool | None = None
    disability_issued: date | None = None
    railway_disability: Literal["LD_OL", "LD_OA", "other"] | None = None
    claim_pwbd: bool | None = None
    roster_confirmed: bool | None = None
    roster_unit: str | None = Field(None, min_length=1, max_length=160)
    ap_subgroup: Literal["SC-I", "SC-II", "SC-III", "BC-A", "BC-B", "BC-C", "BC-D", "BC-E"] | None = None
    local_claim: bool | None = None
    local_certificate: bool | None = None
    eligible_service_months: int | None = Field(None, ge=0, le=1200)
    military_release_qualifies: bool | None = None
    military_route: Literal["commissioned", "ESM", "DESM"] | None = None
    qualifying_unremarried_woman: bool | None = None
    ap_service: Literal["regular_state", "census_retrenched", "armed_forces", "ncc_instructor"] | None = None
    limited_sc_st_seat: bool | None = None
    ex_service_certificate: bool | None = None
    sbi_apprentice_start: date | None = None
    sbi_successful_branch_year_by_close: bool | None = None
    sbi_apprentice_certificate: bool | None = None
    matriculate_ex_service: bool | None = None
    computer_literacy: bool | None = None
    local_language: bool | None = None
    degree_subject: Literal["law", "commerce", "mathematics", "economics", "other"] | None = None
    academic_percent: float | None = Field(None, ge=0, le=100)
    professional_percent: float | None = Field(None, ge=0, le=100)
    bed: bool | None = None
    med: bool | None = None
    ma_education: bool | None = None
    masters_subject_or_approved_allied: bool | None = None
    engineering_degree: bool | None = None
    bachelor_engineering: bool | None = None
    physics_maths_12: bool | None = None
    bsc_physics: bool | None = None
    dgca_current_cpl: bool | None = None
    cbi_grade: Literal["SI7", "Inspector8", "other"] | None = None
    clean_service: bool | None = None
    psychology_masters: bool | None = None
    scheduled_veterinary_qualification: bool | None = None
    veterinary_registration: bool | None = None
    bsc_chemistry: bool | None = None
    mining_engineering: bool | None = None
    mining_diploma: bool | None = None
    social_work_or_psychology_degree: bool | None = None
    qualifying_probation_ma: bool | None = None
    draughtsman_civil_iti: bool | None = None
    technology_degree: bool | None = None
    engineering_branch: Literal["civil", "mechanical", "automobile", "electrical", "structural", "other"] | None = None
    amie_ab_branch: Literal["civil", "mechanical", "electrical", "other"] | None = None
    automobile_diploma: bool | None = None
    driving_licence: bool | None = None
    heavy_endorsement: bool | None = None
    bsc_pharmacy: bool | None = None
    msc_subject: Literal["physics", "chemistry", "botany", "ecology", "microbiology",
                         "biochemistry", "other"] | None = None
    first_or_second_class: bool | None = None
    bsc_forensic_aic: bool | None = None
    medicine_degree: bool | None = None
    listed_science_bachelors: bool | None = None
    colour_blind: bool | None = None
    bar_enrolled: bool | None = None
    ca: bool | None = None
    mba_finance: bool | None = None
    mba_marketing: bool | None = None
    qualifying_full_time_pg: bool | None = None
    qualifying_specialist_degree: bool | None = None


def all_of(*values):
    return False if False in values else None if None in values else True


def any_of(*values):
    return True if True in values else None if None in values else False


def at_least(value, minimum):
    return None if value is None else value >= minimum


def community(f, *, ap=False):
    if f.category is None:
        return None
    if f.category == "UR":
        return True
    valid = ("SC", "ST", "EWS", "BC" if ap else "OBC")
    if f.category not in valid:
        return False
    return all_of(f.category_certificate, f.ap_community if ap else True,
                  f.non_creamy if f.category in ("BC", "OBC") else True,
                  f.central_list if f.category == "OBC" else True)


def benchmark(f):
    return all_of(f.disability_certificate, at_least(f.disability_percent, 40))


def reservation(f, *, ap=False, threshold=True):
    out = {}
    if f.category and f.category != "UR":
        out["category evidence"] = community(f, ap=ap)
    if f.claim_pwbd:
        if threshold:
            out["benchmark disability evidence"] = benchmark(f)
        else:
            out["disability category and suitability"] = None
    if out:
        out["applicable reserved vacancy confirmed"] = f.roster_confirmed
    return out


def bank_relief(f, first, last):
    # IBPS community + one PwBD ground. SBI JA lists the same totals explicitly.
    out = reservation(f)
    years = {"SC": 5, "ST": 5, "OBC": 3}.get(f.category, 0)
    if years or f.claim_pwbd:
        start, end = date.fromisoformat(first), date.fromisoformat(last)
        start = start.replace(year=start.year - years - (10 if f.claim_pwbd else 0))
        ready = all_of(community(f) if years else True, benchmark(f) if f.claim_pwbd else True)
        out[f"conditional DOB {start} through {end}"] = (
            start <= f.dob <= end if ready is True and f.dob else None)
    return out


def ap_checks(digest, post, f, age, low, high):
    out = reservation(f, ap=True)
    number = appsc_editions.EDITIONS.get(digest)
    group = digest == core_evidence.GROUP
    lecturer = digest == appsc_december.LECTURERS
    proof = community(f, ap=True)
    if f.category in ("SC", "ST", "BC", "EWS"):
        extra = 5
        if group and f.category in ("SC", "ST") and f.limited_sc_st_seat and f.roster_confirmed:
            extra = 10
            if age is not None and age > high + 5 and proof is True:
                out["fresh SC/ST seat using ten-year relief"] = False
        out[f"community age ceiling +{extra}"] = (
            low <= age <= high + extra if age is not None and proof is True else None)
    if f.claim_pwbd and (group or number in (13, 24, 27) or digest in appsc_december.ORIGINALS):
        out["separate PwBD ceiling +10"] = (
            low <= age <= high + 10 if age is not None and benchmark(f) is True else None)
    if f.ap_service and (group or number == 33):
        months = f.eligible_service_months
        out["separate service age concession"] = None
        if months is not None and age is not None:
            if f.ap_service == "census_retrenched":
                out["six months census service"] = months >= 6
                extra = 3
            elif f.ap_service == "regular_state":
                extra = min(months // 12, 5)
            else:
                extra = 3 + months // 12
            # Avoid rounding partial years into a negative determination.
            if f.ap_service == "armed_forces":
                out["qualifying release from armed forces"] = f.military_release_qualifies
            if (f.ap_service != "armed_forces" or f.military_release_qualifies is True) and (
                    months >= 6 if f.ap_service == "census_retrenched" else months > 0 and months % 12 == 0):
                out["separate service age concession"] = low <= age <= high + extra
    if group:
        code = post.post_name[:2]
        out["recognised degree route"] = f.graduate
        if code in ("09", "10"):
            subjects = ("law",) if code == "10" else ("commerce", "economics", "mathematics")
            out["degree subject"] = None if not f.degree_subject else f.degree_subject in subjects
        if code in ("11", "12", "13"):
            out["certificate or alternative computer qualification"] = None
    if lecturer:
        clause = post.source_clause + " " + post.description
        if "55%" in clause and "5% relaxation" in clause:
            relief = (f.category in ("SC", "ST", "BC") and proof is True) or (
                f.claim_pwbd and benchmark(f) is True)
            minimum = 50 if relief else 55
            out[f"academic marks >= {minimum}%"] = at_least(f.academic_percent, minimum)
            out["postgraduate subject or approved allied subject"] = f.masters_subject_or_approved_allied
            if "M.Ed" in clause and "M.A (Education)" in clause and "50%" in clause:
                out[f"professional marks >= {minimum-5}%"] = at_least(f.professional_percent, minimum-5)
                out["education degree route"] = any_of(f.med, all_of(f.ma_education, f.bed))
    if number in (16, 17, 23):
        out["recognised degree route"] = f.graduate
    if number in (16, 17):
        out["listed discipline"] = f.qualifying_specialist_degree
    if digest == appsc_december.ENDOWMENTS:
        out["AP High Court or Supreme Court advocacy >= 60 months"] = at_least(f.relevant_months, 60)
    if number == 12:
        out["social work, psychology or qualifying MA route"] = any_of(
            f.social_work_or_psychology_degree, all_of(f.graduate, f.qualifying_probation_ma))
    if number == 13:
        out["listed supervisor degree"] = f.qualifying_specialist_degree
    if number == 15:
        out["civil draughtsman ITI or equivalent"] = f.draughtsman_civil_iti
    if number == 18:
        out["intermediate or equivalent"] = f.class12
    if number == 24:
        out["engineering or technology degree"] = any_of(f.engineering_degree, f.technology_degree)
    if number == 27:
        code = int(post.post_name[:2])
        branches = {1: ("civil",), 2: ("civil", "mechanical"), 3: ("civil",), 4: ("civil",),
                    5: ("electrical",), 6: ("civil", "mechanical"), 7: ("civil",), 8: ("mechanical",)}[code]
        out["engineering degree in " + " or ".join(branches)] = all_of(
            f.engineering_degree, None if f.engineering_branch is None else f.engineering_branch in branches)
        if code in (1, 2, 3, 5):
            out["alternative AMIE A and B branch"] = (
                None if f.amie_ab_branch is None else f.amie_ab_branch in branches)
    if number == 31:
        out["mining degree or recognised diploma"] = any_of(f.mining_engineering, f.mining_diploma)
    if number == 32:
        out["BSc geology"] = f.bsc_geology
    if number == 34:
        out["BSc with chemistry"] = f.bsc_chemistry
    if number == 35:
        out["science with chemistry or BSc pharmacy"] = any_of(f.bsc_chemistry, f.bsc_pharmacy)
    if number == 36:
        out["mechanical or automobile degree or automobile diploma"] = any_of(
            all_of(f.engineering_degree, None if not f.engineering_branch else
                   f.engineering_branch in ("mechanical", "automobile")), f.automobile_diploma)
        out["motor driving licence"] = f.driving_licence
        out["standard heavy endorsement and driving duration"] = all_of(
            f.heavy_endorsement, at_least(f.relevant_months, 36))
        out["shortage and licence exceptions"] = None
    if number == 38:
        code = int(post.post_name[:2])
        out["laboratory practice >= 60 months"] = at_least(f.relevant_months, 60)
        out["no colour blindness"] = None if f.colour_blind is None else not f.colour_blind
        if code == 1:
            out["mechanical or structural BE"] = all_of(
                f.bachelor_engineering, None if not f.engineering_branch else
                f.engineering_branch in ("mechanical", "structural"))
        else:
            subjects = {2: ("physics",), 3: ("chemistry",),
                        4: ("botany", "ecology", "microbiology", "biochemistry")}[code]
            route = all_of(f.first_or_second_class, None if not f.msc_subject else f.msc_subject in subjects)
            if code == 3:
                route = any_of(route, f.bsc_forensic_aic)
            if code == 4:
                route = any_of(route, all_of(f.medicine_degree, f.listed_science_bachelors))
            out["forensic science qualification route"] = route
    return out


def ibps_education(digest, name, f):
    out = {}
    if digest == ibps_xvi.CLERK:
        out["degree or matriculate military route"] = any_of(f.graduate, all_of(
            f.matriculate_ex_service, f.ex_service_certificate, at_least(f.eligible_service_months, 180)))
        out["computer literacy"] = f.computer_literacy
        out["local language proficiency"] = f.local_language
    elif "Office Assistants" in name or "Scale-I (" in name:
        out.update(graduation=f.graduate, local_language=f.local_language)
    elif "Scale-II General" in name or "Scale-III" in name:
        out["graduate with 50% aggregate"] = all_of(f.graduate, at_least(f.academic_percent, 50))
    elif "Scale II ·" in name:
        if "Treasury" in name:
            out["CA or finance MBA"] = any_of(f.ca, f.mba_finance)
        elif "Marketing" in name:
            out["marketing MBA"] = f.mba_marketing
        elif "Chartered" in name:
            out["ICAI associate"] = f.ca
        else:
            out["prescribed degree with 50%"] = all_of(f.qualifying_specialist_degree,
                                                         at_least(f.academic_percent, 50))
    elif "Law Officer" in name:
        out["LLB and Bar Council enrolment"] = all_of(
            None if not f.degree_subject else f.degree_subject == "law", f.bar_enrolled)
    elif "Rajbhasha" in name:
        out["language degree route"] = (None if not f.masters else all_of(
            f.degree_english, any_of(f.masters == "Hindi", all_of(f.masters == "Sanskrit", f.degree_hindi))))
    elif "Marketing" in name or "HR/Personnel" in name:
        out["graduate and listed two-year full-time PG"] = all_of(f.graduate, f.qualifying_full_time_pg)
    elif "IT Officer" in name or "Agricultural Field" in name:
        out["listed specialist route"] = f.qualifying_specialist_degree
    elif "Customer Service" in name or "Probationary Officer" in name:
        out["standard graduate route"] = f.graduate
    return out
