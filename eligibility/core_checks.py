"""Independent checks for staff review. Never create an Evaluation or an alert."""
from datetime import date
from typing import Literal

from pydantic import Field

from eligibility.core_relief import (
    ClaimFacts, all_of, any_of, ap_checks, at_least, bank_relief,
    benchmark, community, ibps_education, reservation,
)

from eligibility.evaluator import Evaluator
from eligibility.railway_education import RailwayEducation, specialist
from recruitment.ingestion import (
    appsc_december, appsc_editions, core_evidence, ibps_prior, ibps_tables, ibps_xvi,
    ssc_departmental, supplements, upsc_gazette,
)


class Facts(ClaimFacts):
    """Only facts applicable to the selected role and its stated reference dates."""
    dob: date | None = None
    qualification_date: date | None = None
    relevant_months: int | None = Field(default=None, ge=0, le=1200)
    bsc_geology: bool | None = None
    qualifying_geology_masters: bool | None = None
    graduate: bool | None = None
    indian_citizen: bool | None = None
    po_professional_equivalent: bool | None = None
    po_main_appearances: int | None = Field(None, ge=0)
    po_single_exam_appearances: int | None = Field(None, ge=0)
    po_disability_group: Literal["VI", "HI", "LD", "d&e"] | None = None
    po_interview_date: date | None = None
    po_ews_2025_26_valid_2026_27: bool | None = None
    class12: bool | None = None
    class12_percent: float | None = Field(None, ge=0, le=100)
    higher_than_class12: bool | None = None
    railway_post: int | None = Field(None, ge=1, le=99)
    railway_education: RailwayEducation | None = None
    railway_unit: str | None = Field(None, min_length=1, max_length=16)
    pcm: bool | None = None
    unmarried: bool | None = None
    cds_entry: Literal["men", "women"] | None = None
    previous_marriage: Literal["widowed", "divorced"] | None = None
    no_children: bool | None = None
    not_remarried: bool | None = None
    divorce_documents: bool | None = None
    pre_rule_regular_grade_d: bool | None = None
    prescribed_training_complete: bool | None = None
    computer_transcription: bool | None = None
    cadre: Literal["CSSS", "IFS", "AFHQ", "RBSS", "ECI", "CVC"] | None = None
    approved_months: int | None = Field(default=None, ge=0, le=1200)
    continuous_months: int | None = Field(default=None, ge=0, le=1200)
    result_months: int | None = Field(default=None, ge=0, le=1200)
    competitive_entry: bool | None = None
    csss_direct_list: Literal[2018, 2019] | None = None
    lasik: bool | None = None
    masters: Literal["Hindi", "English", "Sanskrit", "Other"] | None = None
    masters_medium: Literal["Hindi", "English", "Other"] | None = None
    degree_hindi: bool | None = None
    degree_english: bool | None = None
    other_indian_language: bool | None = None
    security_rank: Literal["major_or_above", "captain", "deputy_commandant_or_above",
                           "assistant_commandant"] | None = None
    fire_route: Literal["listed_degree", "ife_graduate_or_nfsc_divisional_officer"] | None = None
    eligible_data_degree: bool | None = None
    minimum_marks_both: bool | None = None
    specialist_months: int | None = Field(default=None, ge=0, le=1200)
    model_development_months: int | None = Field(default=None, ge=0, le=1200)


def date_check(value, cutoff):
    return None if not value else value <= cutoff


def service_checks(code, facts, verified):
    _, _, _, _, months, continuous = next(s for s in ssc_departmental.SERVICES if s[0] == code)
    if code == "AFHQ" and supplements.SSC_SERVICE not in verified:
        return {"corrected service date": None}
    cutoff = "2026-01-01" if code == "CVC" else "2026-07-01"
    result = {"cadre": None if facts.cadre is None else facts.cadre == code}
    if facts.cadre != code:
        return result
    if facts.category in ("SC", "ST") or facts.claim_pwbd:
        result.update(reservation(facts))
        # SSC paras 31–32. Standards can change only after a shortfall.
        result["cadre authority decision on relaxed selection standard"] = None
    interval = months
    if code == "CSSS" and facts.csss_direct_list:
        if supplements.SSC_CSSS not in verified or facts.competitive_entry is not True:
            return {**result, "direct recruitment evidence": None}
        # The order states maxima. Never assume the full concession was granted.
        if facts.csss_direct_list == 2018:
            interval, continuous = 67, 54
        else:
            months, interval, continuous = 60, 49, 36
        result["individual relief and joining date"] = None
    if code == "CVC":
        result["regular Grade D service at " + cutoff] = at_least(facts.relevant_months, months)
    else:
        result[f"approved months >= {months} at {cutoff}"] = at_least(facts.approved_months, months)
    if continuous:
        if facts.competitive_entry is True:
            result[f"continuous months >= {continuous}"] = at_least(facts.continuous_months, continuous)
            result[f"result interval months >= {interval}"] = at_least(facts.result_months, interval)
        elif facts.competitive_entry is None:
            result["competitive appointment route"] = None
    if code in {"IFS", "RBSS"}:
        previous = 60 if code == "IFS" else 36
        result[f"pre-rule approved service >= {previous} months"] = all_of(
            facts.pre_rule_regular_grade_d, at_least(facts.approved_months, previous))
        if code == "IFS":
            result["prescribed MEA training"] = facts.prescribed_training_complete
        else:
            result["computer transcription"] = facts.computer_transcription
    if code in {"CVC", "ECI"}:
        result["cadre inclusion"] = None
    return result


def role_checks(notice, post, facts, verified):
    digest = notice.content_hash
    if digest == ssc_departmental.DIGEST:
        return service_checks(post.post_name.split()[0], facts, verified)
    checks = {}
    pathways = post.pathways
    cutoff = notice.age_cutoff_date
    born = facts.dob
    lower, upper = post.age_min, post.age_max
    if digest == core_evidence.GROUP and post.post_name.startswith("05 ·"):
        if supplements.APPSC_AGE not in verified:
            return {"code 05 correction": None}
        lower = 18
    if digest == upsc_gazette.CBI:
        checks["base DOB from 1986-01-02"] = None if not born else born >= date(1986, 1, 2)
        checks["graduation"] = facts.graduate
        checks["departmental grade"] = None if not facts.cbi_grade else facts.cbi_grade in ("SI7", "Inspector8")
        checks["clean service record"] = facts.clean_service
        if facts.category in ("SC", "ST"):
            checks["category evidence"] = community(facts)
            checks["SC/ST DOB with maximum five years"] = (
                born >= date(1981, 1, 2) if born and community(facts) else None)
    elif "dob_windows" in pathways:
        first, last = pathways["dob_windows"]["base"]
        checks[f"base DOB {first} through {last}"] = None if not born else first <= born.isoformat() <= last
    elif digest == upsc_gazette.CDS and "Air Force" in post.post_name:
        checks["base DOB 2004-01-01 through 2008-01-01"] = (
            None if not born else date(2004, 1, 1) <= born <= date(2008, 1, 1))
        checks["commercial pilot licence exception"] = (
            date(2002, 1, 1) <= born <= date(2008, 1, 1) if born and facts.dgca_current_cpl else None)
    elif cutoff and lower is not None and upper is not None:
        age = Evaluator._compute_age(born, cutoff) if born else None
        checks[f"base age {lower}–{upper} on {cutoff}"] = None if age is None else lower <= age <= upper
    if digest == upsc_gazette.CDS:
        if "Naval Academy" in post.post_name:
            checks["naval degree route"] = all_of(
                any_of(facts.engineering_degree, facts.bsc_physics), facts.physics_maths_12)
        elif "Air Force" in post.post_name:
            checks["air degree route"] = any_of(
                all_of(facts.graduate, facts.physics_maths_12), facts.bachelor_engineering)
        else:
            checks["graduation"] = facts.graduate
        women = post.post_name.endswith("· women")
        if "Air Force" not in post.post_name:
            checks["entry stream"] = None if not facts.cds_entry else facts.cds_entry == (
                "women" if women else "men")
        never_married = False if facts.previous_marriage else facts.unmarried
        if women:
            checks["OTA marriage condition"] = any_of(never_married, all_of(
                bool(facts.previous_marriage) if facts.previous_marriage or never_married else None,
                facts.no_children, facts.not_remarried,
                facts.divorce_documents if facts.previous_marriage == "divorced" else True))
        elif "Air Force" in post.post_name:
            checks["marriage condition at 25 on 2028-01-01"] = (
                False if facts.cds_entry == "men" and facts.previous_marriage else
                any_of(never_married, None if not born else born <= date(2003, 1, 1)))
        else:
            checks["unmarried"] = never_married
    if digest == upsc_gazette.NDA:
        checks.update(unmarried=facts.unmarried, class12=facts.class12)
        if post.post_name != "NDA / NA · Army":
            checks["physics, chemistry and mathematics"] = facts.pcm
    if digest in {ibps_xvi.OFFICER, ibps_xvi.CLERK}:
        checks["standard graduate route"] = facts.graduate
    qualification = pathways.get("qualification_cutoff")
    if digest in {ibps_xvi.OFFICER, ibps_xvi.CLERK}:
        qualification = notice.last_date.isoformat()
    if digest == core_evidence.GROUP:
        qualification = notice.published_on.isoformat()
    if qualification:
        checks["qualification by " + qualification] = date_check(
            facts.qualification_date, date.fromisoformat(qualification))
    if appsc_editions.EDITIONS.get(digest) == 33:
        checks["geology degree plus experience or postgraduate waiver"] = all_of(
            facts.bsc_geology, any_of(facts.qualifying_geology_masters, at_least(facts.relevant_months, 24)))
    else:
        requirements = {r.get("years") for r in pathways["routes"]}
        if len(requirements) == 1 and None not in requirements:
            months = requirements.pop() * 12
            checks[f"qualifying months >= {months}"] = at_least(facts.relevant_months, months)
    if digest in ibps_prior.EDITIONS or digest in ibps_tables.ORIGINALS or digest in ibps_xvi.ORIGINALS:
        checks.update(bank_relief(facts, *pathways["dob_windows"]["base"]))
        checks.update(ibps_education(digest, post.post_name, facts))
        if digest in ibps_tables.ORIGINALS or digest in ibps_xvi.ORIGINALS:
            assistant = digest == ibps_xvi.CLERK or "Office Assistants" in post.post_name
            checks.update(service_relief(facts, assistant, cutoff, pathways["dob_windows"]["base"]))
    if digest in appsc_editions.EDITIONS or digest == core_evidence.GROUP or digest in appsc_december.ORIGINALS:
        age = Evaluator._compute_age(born, cutoff) if born and cutoff else None
        checks.update(ap_checks(digest, post, facts, age, lower, upper))
        if appsc_editions.EDITIONS.get(digest) in (17, 18):
            corrected = supplements.APPSC_FOREST_ERRATA in verified
            checks["forest paragraph 5.2 correction verified"] = True if corrected else None
            if facts.ap_service:
                checks["separate service age concession"] = False if corrected else None
    return checks


def service_relief(f, assistant, cutoff, window):
    """IBPS XVI and regional rural XV, section II. Each route is evaluated separately."""
    out = {}
    starts, ends = map(date.fromisoformat, window)
    age = Evaluator._compute_age(f.dob, cutoff) if f.dob and cutoff else None
    proof = community(f)
    if assistant and f.qualifying_unremarried_woman:
        cap = {"UR": 35, "EWS": 35, "OBC": 38, "SC": 40, "ST": 40}.get(f.category)
        out["separate unremarried widow, divorce or legal separation ceiling"] = (
            age <= cap and f.dob <= ends if cap and proof is True and age is not None else None)
    if f.military_route:
        months = f.eligible_service_months
        out["qualifying military release"] = f.military_release_qualifies
        if assistant:
            out["military maximum age 50"] = None if age is None else age <= 50
            extra = 8 if f.military_route == "DESM" and f.category in ("SC", "ST") else 3
            out["defence service plus statutory years, before community stacking"] = (
                starts.replace(year=starts.year-months//12-extra) <= f.dob <= ends and age <= 50
                if months and not months % 12 and age is not None and f.military_release_qualifies
                and (extra == 3 or proof is True) else None)
        elif f.military_route == "commissioned":
            out["five years qualifying military service"] = at_least(months, 60)
            extra = 5 + {"SC": 5, "ST": 5, "OBC": 3}.get(f.category, 0)
            out["commissioned officer DOB before government ceiling"] = (
                starts.replace(year=starts.year-extra) <= f.dob <= ends
                if f.dob and proof and f.military_release_qualifies and at_least(months, 60) else None)
            out["government service ceiling"] = None
        else:
            out["officer military route applicability"] = None
    return out


def upsc_selection(facts, vacancy):
    """Indexed advertisement 16/2026, pp. 1–6. No assumption of discretionary waivers."""
    cutoff = date(2027, 2, 3)
    vet = vacancy == "26121602126"
    if not vet and vacancy != "26121601426":
        raise ValueError("Unreviewed UPSC vacancy")
    checks = reservation(facts)
    checks["qualification by 2027-02-03"] = date_check(facts.qualification_date, cutoff)
    if facts.category and facts.category != "UR":
        checks["advertised vertical category"] = vet and facts.category in ("SC", "EWS")
        checks.pop("applicable reserved vacancy confirmed", None)
    if facts.claim_pwbd:
        checks["horizontal PwBD seat advertised"] = not vet
        checks["functional suitability and medical standards"] = None
    age = Evaluator._compute_age(facts.dob, cutoff) if facts.dob else None
    limit = 35 if vet else 30
    checks[f"open age ceiling {limit}"] = None if age is None else age <= limit
    if vet and facts.category == "SC" and community(facts):
        limit = 40
        checks["SC ceiling 40"] = None if age is None else age <= limit
    if facts.claim_pwbd and benchmark(facts):
        checks["within maximum additional PwBD ten years"] = None if age is None else age <= limit + 10
    if vet:
        checks["scheduled veterinary qualification"] = facts.scheduled_veterinary_qualification
        checks["State or Indian veterinary council registration"] = facts.veterinary_registration
    else:
        checks["recognised psychology masters"] = facts.psychology_masters
        checks["qualifying practical psychology months >= 24"] = at_least(facts.relevant_months, 24)
    checks["current edition and subsequent amendments"] = None
    return checks


def railway_checks(cen, closing, facts, *, detailed=False):
    checks = {"result by original close " + closing: date_check(
        facts.qualification_date, date.fromisoformat(closing))}
    if cen in {"03/2026", "04/2026", "05/2026", "06/2026", "07/2026", "08/2026", "09/2026"}:
        checks.update(reservation(facts, threshold=cen not in ("03/2026", "08/2026")))
        if facts.category in ("SC", "ST", "OBC", "EWS"):
            checks["community evidence by original close"] = all_of(
                community(facts), date_check(facts.certificate_issued, date.fromisoformat(closing)))
        if cen != "08/2026" and facts.claim_pwbd:
            checks["disability proof by original close"] = all_of(
                facts.disability_certificate, date_check(facts.disability_issued, date.fromisoformat(closing)))
    if cen == "03/2026" and facts.claim_pwbd:
        # FAQ 5 separates suitability for a post from reservation of a seat.
        if facts.category in (None, "UR"):
            checks.pop("applicable reserved vacancy confirmed", None)
        checks["horizontal PwBD seat advertised"] = False
        checks["locomotor category listed in FAQ"] = (
            None if not facts.railway_disability else facts.railway_disability in ("LD_OL", "LD_OA"))
        checks["Annexure A suitability and exact age relief"] = None
    if cen in ("06/2026", "08/2026"):
        checks["graduation"] = facts.graduate
    if cen == "06/2026":
        checks["ministry base age 18–33 on 2027-01-01"] = (
            None if not facts.dob else 18 <= Evaluator._compute_age(facts.dob, date(2027, 1, 1)) <= 33)
        checks["detailed DOB windows and category concessions"] = None
    if cen == "08/2026":
        checks["no LASIK for A2"] = None if facts.lasik is None else not facts.lasik
    if detailed:
        checks.pop("detailed DOB windows and category concessions", None)
        checks.pop("Annexure A suitability and exact age relief", None)
        if cen == "03/2026":
            checks["graduation or equivalent"] = facts.graduate
        if cen == "07/2026":
            waiver = any_of(facts.graduate, facts.higher_than_class12, facts.ex_service_certificate,
                            benchmark(facts), community(facts) if facts.category in ("SC", "ST") else False)
            checks["class 12 or equivalent"] = facts.class12
            checks["50 percent aggregate or documented exemption"] = any_of(
                at_least(facts.class12_percent, 50), waiver)
        windows = {
            "03/2026": (date(1993, 7, 2), date(2006, 7, 1)),
            "06/2026": (date(1994, 1, 2), date(2009, 1, 1)),
            "07/2026": (date(1997, 1, 2), date(2009, 1, 1)),
            "08/2026": (date(1994, 1, 2), date(2007, 1, 1)),
        }
        if cen in ("05/2026", "09/2026"):
            checks.update(specialist(cen, facts, windows))
        if cen in windows:
            lower, upper = windows[cen]
            checks["base DOB window"] = None if not facts.dob else lower <= facts.dob <= upper
            if facts.category in ("SC", "ST", "OBC"):
                years = 3 if facts.category == "OBC" else 5
                proof = all_of(checks["community evidence by original close"], facts.roster_confirmed)
                checks["category DOB window on confirmed reserved post"] = (
                    lower.replace(year=lower.year-years) <= facts.dob <= upper if proof and facts.dob else None)
        checks["post-specific suitability, additional concessions and amendments"] = None
    else:
        checks["detailed CEN and subsequent changes"] = None
    return checks


def specialist_checks(facts, role):
    lower, upper, minimum = {
        "security-manager": (25, 40, 120), "security-deputy": (25, 40, 60),
        "fire": (21, 40, None), "data-chief": (27, 37, 72),
        "data-manager": (26, 36, 48), "data-deputy": (24, 32, 36),
    }[role]
    cutoff = date(2026, 10, 31)
    checks = {
        f"base age {lower}–{upper} on {cutoff}": None if facts.dob is None else
        lower <= Evaluator._compute_age(facts.dob, cutoff) <= upper,
        "qualification by 2026-10-31": date_check(facts.qualification_date, cutoff),
        "current primary edition and concessions": None,
    }
    if role.startswith("security-"):
        checks["graduation"] = facts.graduate
        checks["qualifying military or paramilitary rank"] = (
            None if not facts.security_rank else role == "security-deputy"
            or facts.security_rank in ("major_or_above", "deputy_commandant_or_above"))
    elif role == "fire":
        minimum = {"listed_degree": 24, "ife_graduate_or_nfsc_divisional_officer": 36}.get(facts.fire_route)
        checks["verify listed degree or IFE membership/NFSC divisional officer course and duties"] = None
    else:
        checks["listed discipline and degree"] = facts.eligible_data_degree
        checks["minimum 60 percent or equivalent in both degrees"] = facts.minimum_marks_both
        if role == "data-deputy":
            checks["full-time analytics or AI months >= 24"] = at_least(facts.specialist_months, 24)
            checks["model development months >= 12"] = at_least(facts.model_development_months, 12)
        else:
            checks["scaled Python generative AI months >= 24"] = at_least(facts.specialist_months, 24)
    if minimum:
        checks[f"qualifying months >= {minimum}"] = at_least(facts.relevant_months, minimum)
    return checks


def po_checks(f):
    """SBI CRPD/PO/2026-27/09 original sections 1–5. No combined service concession."""
    checks = reservation(f)
    checks["Indian citizenship"] = f.indian_citizen
    checks["recognised graduation or accepted professional equivalent"] = any_of(
        f.graduate, f.po_professional_equivalent, f.engineering_degree, f.ca)
    checks["result proof by 2026-09-30 including provisional applicants"] = date_check(
        f.qualification_date, date(2026, 9, 30))
    start, end = date(1996, 4, 2), date(2005, 4, 1)
    checks["base DOB 1996-04-02 through 2005-04-01"] = None if not f.dob else start <= f.dob <= end
    proof = community(f)
    if f.category == "OBC":
        issued = f.certificate_issued
        valid = all_of(None if not issued else issued >= date(2026, 4, 1),
                       None if not issued or not f.po_interview_date else issued <= f.po_interview_date)
        checks["OBC-NCL issued 2026-04-01 through interview"] = valid
        proof = all_of(proof, valid)
    if f.category == "EWS":
        proof = all_of(proof, f.po_ews_2025_26_valid_2026_27)
    if f.category and f.category != "UR":
        checks["category evidence"] = proof
    if f.claim_pwbd:
        proof = all_of(proof, benchmark(f), date_check(f.disability_issued, date(2026, 7, 8)))
        checks["benchmark certificate by original closing date"] = all_of(
            benchmark(f), date_check(f.disability_issued, date(2026, 7, 8)))
        checks["subgroup and functional suitability"] = None
    years = {"UR": 0, "EWS": 0, "OBC": 3, "SC": 5, "ST": 5}.get(f.category)
    if years is not None:
        years += 10 if f.claim_pwbd else 0
        if years:
            checks[f"separate category DOB relief {years} years"] = (
                start.replace(year=start.year-years) <= f.dob <= end if proof and f.dob else None)
        if f.category in ("SC", "ST"):
            checks["unrestricted PO appearances with category proof"] = True if proof else None
        else:
            cap = 9 if f.category == "OBC" or f.claim_pwbd else 6
            known = f.po_main_appearances is not None and f.po_single_exam_appearances is not None
            checks[f"prior qualifying appearances below {cap}"] = (
                f.po_main_appearances + f.po_single_exam_appearances < cap if known and proof else None)
    else:
        checks["applicable attempt cap"] = None
    if f.military_route:
        military = all_of(at_least(f.eligible_service_months, 60), f.military_release_qualifies)
        checks["military service and release conditions"] = military
        checks["separate military DOB relief 5 years"] = (
            date(1991, 4, 2) <= f.dob <= end if military and f.dob else None)
    checks["later amendments, antecedents and joining requirements"] = None
    return checks


def junior_associate_checks(f):
    """SBI CRPD/CR/2026-27/17 Hindi notice, not the separate backlog drive."""
    first, last = date(1998, 4, 2), date(2006, 4, 1)
    out = bank_relief(f, first.isoformat(), last.isoformat())
    out["base DOB 1998-04-02 through 2006-04-01"] = None if not f.dob else first <= f.dob <= last
    out["graduation and result by 2026-12-31"] = all_of(
        f.graduate, date_check(f.qualification_date, date(2026, 12, 31)))
    out["military education alternative"] = all_of(
        f.matriculate_ex_service, f.ex_service_certificate, at_least(f.eligible_service_months, 180))
    out["local language proficiency"] = f.local_language
    if f.category == "OBC":
        out["OBC certificate from 2026-04-01 through appointment"] = (
            False if f.certificate_issued and f.certificate_issued < date(2026, 4, 1) else None)
    if f.sbi_apprentice_start:
        valid = all_of(date(2022, 1, 1) <= f.sbi_apprentice_start <= date(2025, 8, 31),
                       f.sbi_successful_branch_year_by_close, f.sbi_apprentice_certificate)
        out["qualified SBI apprentice"] = valid
        if f.category in ("UR", "EWS", "SC", "ST", "OBC"):
            # Mutually exclusive rows. Do not stack another concession on top.
            years = {"UR": 1, "EWS": 1, "OBC": 4, "SC": 6, "ST": 6}[f.category]
            if f.claim_pwbd:
                years += 10
            ready = all_of(valid, community(f), benchmark(f) if f.claim_pwbd else True)
            out[f"separate SBI apprentice DOB relief {years} years"] = (
                first.replace(year=first.year-years) <= f.dob <= last if f.dob and ready is True else None)
    out["current primary edition and appointment documents"] = None
    return out


def sbi_checks(facts):
    # CRPD/SCO/2026-27/32, original pp. 2–4. The indexed edition is advisory only.
    cutoff = date(2026, 10, 31)
    language = None
    if facts.masters == "Hindi":
        language = facts.degree_english
    elif facts.masters == "English":
        language = facts.degree_hindi
    elif facts.masters in ("Other", "Sanskrit"):
        language = any_of(
            all_of(facts.degree_english, facts.degree_hindi),
            all_of(None if not facts.masters_medium else facts.masters_medium == "Hindi", facts.degree_english),
            all_of(None if not facts.masters_medium else facts.masters_medium == "English", facts.degree_hindi),
        )
    checks = reservation(facts)
    if facts.category == "OBC":
        checks["OBC-NCL issue date from 2026-04-01"] = (
            None if not facts.certificate_issued else facts.certificate_issued >= date(2026, 4, 1))
        checks["interview date and prescribed NCL declaration"] = None
    return {
        **checks,
        "base age 23–32 on 2026-10-31": None if not facts.dob else
        23 <= Evaluator._compute_age(facts.dob, cutoff) <= 32,
        "master's language route": language,
        "master's by 2026-10-31": date_check(facts.qualification_date, cutoff),
        "full-time qualifying translation months >= 12": at_least(facts.relevant_months, 12),
        "additional Indian language literacy": facts.other_indian_language,
        "current primary edition and registration extension": None,
    }
