"""Annexure A for verified RRB Apply editions only. Credentials refer to recognised awards."""
from datetime import date

from pydantic import BaseModel, ConfigDict, Field

from eligibility.core_relief import all_of, any_of, at_least


class RailwayEducation(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    registered_nurse_midwife: bool | None = None
    inc_gnm_or_concession: bool | None = None
    bsc_nursing: bool | None = None
    bsc: bool | None = None
    dialysis_degree: bool | None = None
    haemodialysis_diploma: bool | None = None
    documented_dialysis_months: int | None = Field(None, ge=0)
    bsc_chemistry_main_or_optional: bool | None = None
    one_year_sanitary_diploma_or_ntc: bool | None = None
    baslp: bool | None = None
    rci_registration: bool | None = None
    allopathic_bpharm: bool | None = None
    pharm_d: bool | None = None
    pharmacy_act_registered: bool | None = None
    physics_chemistry_12: bool | None = None
    radiography_two_year_diploma: bool | None = None
    listed_radiography_alternative: bool | None = None
    science_12: bool | None = None
    listed_ecg_diploma_or_degree: bool | None = None
    listed_ecg_certificate_months: int | None = Field(None, ge=0)
    optometry_bsc: bool | None = None
    ophthalmic_diploma_months: int | None = Field(None, ge=0)
    optometry_registration: bool | None = None
    dmlt_or_bsc_mlt: bool | None = None
    recognized_fulltime_mlt_certificate_months: int | None = Field(None, ge=0)
    mlt_exam_passed: bool | None = None
    law_degree: bool | None = None
    advocate_months: int | None = Field(None, ge=0)
    serving_railway_months: int | None = Field(None, ge=0)
    listed_publicity_diploma: bool | None = None
    translation_masters_language_route: bool | None = None
    hindi_english_translation_award: bool | None = None
    government_translation_months: int | None = Field(None, ge=0)
    listed_personnel_or_welfare_award: bool | None = None
    psychology_masters_percent: float | None = Field(None, ge=0, le=100)


def specialist(cen, facts, windows):
    # Each row follows the category number, not the order of vacancies within a board.
    e = facts.railway_education or RailwayEducation()
    if cen == "05/2026":
        duration = e.ophthalmic_diploma_months
        routes = [
            (20, 40, "Nursing Superintendent", any_of(e.bsc_nursing, all_of(
                e.registered_nurse_midwife, e.inc_gnm_or_concession))),
            (20, 33, "Dialysis Technician", any_of(e.dialysis_degree, all_of(e.bsc, any_of(
                e.haemodialysis_diploma, at_least(e.documented_dialysis_months, 24))))),
            (18, 33, "Health and Malaria Inspector", all_of(e.bsc_chemistry_main_or_optional,
                                                           e.one_year_sanitary_diploma_or_ntc)),
            (21, 30, "Audiologist and Speech Therapist", all_of(e.baslp, e.rci_registration)),
            (20, 35, "Pharmacist", all_of(any_of(e.allopathic_bpharm, e.pharm_d), e.pharmacy_act_registered)),
            (19, 33, "Radiographer", any_of(e.listed_radiography_alternative,
                                           all_of(e.physics_chemistry_12, e.radiography_two_year_diploma))),
            (18, 33, "ECG Technician", all_of(any_of(e.science_12, e.bsc), any_of(
                e.listed_ecg_diploma_or_degree, at_least(e.listed_ecg_certificate_months, 12)))),
            (18, 33, "Optometrist", all_of(e.optometry_registration, any_of(
                e.optometry_bsc, None if duration is None else 36 <= duration <= 48))),
            (18, 33, "Lab Assistant II", all_of(e.science_12, any_of(e.dmlt_or_bsc_mlt, all_of(
                at_least(e.recognized_fulltime_mlt_certificate_months, 12), e.mlt_exam_passed)))),
        ]
    else:
        routes = [
            (18, 40, "Chief Law Assistant", all_of(e.law_degree, any_of(
                at_least(e.advocate_months, 36), at_least(e.serving_railway_months, 60)))),
            (18, 32, "Public Prosecutor", all_of(facts.graduate, e.law_degree, at_least(e.advocate_months, 60))),
            (18, 33, "Senior Publicity Inspector", all_of(facts.graduate, e.listed_publicity_diploma)),
            (18, 33, "Junior Translator", all_of(e.translation_masters_language_route, any_of(
                e.hindi_english_translation_award, at_least(e.government_translation_months, 24)))),
            (18, 33, "Staff and Welfare Inspector", all_of(facts.graduate, e.listed_personnel_or_welfare_award)),
            (18, 35, "Scientific Assistant", at_least(e.psychology_masters_percent, 50)),
            (18, 30, "Lab Assistant III", e.physics_chemistry_12),
        ]
    if not facts.railway_post or facts.railway_post > len(routes):
        return {"select valid Annexure A post": None}
    low, high, name, qualified = routes[facts.railway_post - 1]
    windows[cen] = (date(2027-high, 1, 2), date(2027-low, 1, 1))
    return {name + " qualification route": qualified}
