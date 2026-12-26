"""Official recruitment sources in the current release. No database access."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Authority:
    category: str
    label: str
    listing: str
    documents: tuple[str, ...]
    updates: tuple[str, ...] = ()


REGISTRY = {
    "UPSC_FEED": Authority("UPSC", "UPSC exams and advertisements",
        "https://cms.upsc.gov.in/active-examinations/", ("www.upsc.gov.in", "egazette.gov.in"),
        ("https://cms.upsc.gov.in/advertisements/", "https://cms.upsc.gov.in/exam-notification/")),
    "SSC_BOARD": Authority("SSC", "SSC public notice board",
        "https://ssc.gov.in/home/notice-board", ("ssc.gov.in",)),
    "RRB_CEN": Authority("Railway", "RRB Bengaluru CEN",
        "https://rrb.indianrailways.gov.in/bengaluru", ("rrb.indianrailways.gov.in",)),
    "RRC_NER": Authority("Railway", "North Eastern Railway Recruitment Cell",
        "https://ner.indianrailways.gov.in/offerings/vacancies/view/397",
        ("ner.indianrailways.gov.in",)),
    "IBPS_CRP": Authority("Banking", "IBPS recruitment cycles", "https://www.ibps.in/",
        ("www.ibps.in",), tuple("https://www.ibps.in/index.php/" + name + "/" for name in (
            "management-trainees", "clerical-cadre", "regional-rural-bank", "specialist-officers"
        ))),
    "SBI": Authority("Banking", "SBI careers",
        "https://sbi.bank.in/web/careers/current-openings", ("sbi.bank.in",)),
    "BOB": Authority("Banking", "Bank of Baroda careers",
        "https://bankofbaroda.bank.in/career/current-opportunities", ("bankofbaroda.bank.in",)),
    "APPSC": Authority("APPSC", "APPSC recruitment notifications",
        "https://portal-psc.ap.gov.in/HomePages/RecruitmentNotifications",
        ("psc.ap.gov.in", "portal-psc.ap.gov.in"), ("https://portal-psc.ap.gov.in/",)),
}
