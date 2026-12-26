"""Role-specific guidance bound to the reviewed post and its official guide."""

import hashlib
from unicodedata import normalize

from eligibility import counsel
from recruitment.ingestion.district_evidence import chittoor_form

PDF = ("https://crda.ap.gov.in/apcrdacommuni/Media/APCRDADOCS/Careers/Notifications/"
       "91de08f8e465432e918084c5ede5e617.pdf")
DIGEST = "c5d316ac2cc15d49ee9620783361c4a077cd628f2c1d521b910828841a8e9bd0"
TEXT_DIGEST = "ac4b48aa16b2a5f2874631846222a859146f3a35ee98e27832ce66ac63bc7d70"
STAGES = (
    ("Screening", 20),
    ("AI-assisted practical", 30),
    ("Technical interview", 30),
    ("Committee interview", 20),
)

# Page, section, editorial practice idea based on the listed duties or skills.
PRACTICE = {
    "Technology Officer": (2, "1.3",
        "Review a proposed city service architecture. Explain a design change, a vendor "
        "acceptance criterion and how you would measure the outcome of a pilot."),
    "Senior Full Stack Engineer": (2, "2.3–2.4",
        "Build a small React feature backed by an API and PostgreSQL. Explain your "
        "authentication choices and show the automated tests you would run before release."),
    "Front-End Engineer": (3, "3.3–3.4",
        "Prototype a bilingual map view in Telugu and English. Test keyboard navigation "
        "and measure how quickly it loads on a slow connection."),
    "Data Engineer": (3, "4.3–4.4",
        "Model a small geospatial dataset in PostgreSQL and PostGIS. Demonstrate a pipeline "
        "that detects missing or duplicate records before updating a dashboard."),
    "AI/ML Engineer": (4, "5.3–5.4",
        "Evaluate a document classifier on synthetic Telugu and English examples. Show "
        "where it fails and when a reviewer should take over."),
    "Junior Full Stack Engineer": (4, "6.3",
        "Build a small form that calls an API and saves a record. Write tests, explain "
        "a bug you fixed and show how you checked any AI-generated code."),
    "Senior QA/QC Engineer": (5, "7.3–7.4",
        "Trace a release requirement to a browser test and an API test. Show which "
        "failures would stop the release and how you would report the evidence."),
}


def role_details(post):
    """Read the reviewed skills paragraph without importing another post's criteria."""
    notice = post.notification
    if (notice.content_hash != DIGEST or notice.url != PDF
            or notice.title != "APCRDA Contract Notification 12/2026"
            or post.post_name not in PRACTICE or notice.review_state != "approved"
            or not notice.is_current or notice.status not in ("new", "reviewed")
            or notice.awaiting_publication()
            or hashlib.sha256((notice.raw_text or "").encode()).hexdigest() != TEXT_DIGEST):
        return None
    page, section, _ = PRACTICE[post.post_name]
    number = section.split(".")[0]
    skills = ""
    if number in {"2", "3", "4", "5", "7"}:
        text = " ".join(normalize("NFKC", notice.raw_text).split())
        _, start, tail = text.partition(f"{number}.3 Skills: ")
        skills, end, _ = tail.partition(f" {number}.4 Role")
        if not start or not end or not skills:
            return None
    return {"pdf": PDF, "page": page, "section": f"{number}.3", "skills": skills}


def selection_plan(post, resources):
    """Require the identified notice and a current guide from current_resources."""
    notice = post.notification
    if not any(r.post_id == post.pk and r.kind == "guide" and r.url == notice.url
               for r in resources):
        return None
    form = chittoor_form(notice)
    if form and post.pathways.get("age_references"):
        return {
            "pdf": notice.url, "form": form,
            "steps": [
                (1, f"Review the criteria for {post.post_name} and match each to supporting evidence."),
                (1, "Ask which age date applies and confirm the roster allocation and concessions."),
                (2, "Prepare for an oral interview. Keep a copy of each application and its supporting documents."),
            ],
        }
    source = notice.source
    if counsel.matches(post) and source and (
        source.code == "UPSC" or (source.code is None and source.name == "UPSC")
    ):
        return {
            "pdf": notice.url,
            "steps": [
                (2, "Identify the qualification route you are relying on and check the credit rules on pages 2–3."),
                (4, "Review the duties and the cancellation of the earlier vacancy. Check that your application is for 26121501212."),
                (7, "Review the shortlisting conditions on pages 7–8."),
                (11, "Match each period of qualifying work to documents and check exclusions on pages 11–12."),
            ],
        }
    if (notice.content_hash == "a2075ad98a71c56591f3238cb2f085993a6c79bf2637a1502bb348a21bba8bfd"
            and notice.title == "APCRDA Contract Notification 13/2026"
            and notice.url == "https://crda.ap.gov.in/apcrdacommuni/Media/APCRDADOCS/Careers/Notifications/4f787ab342674eae9b03df612bdfef11.pdf"
            and post.post_name == "Assistant Manager-Legal"):
        return {
            "pdf": notice.url,
            "steps": [
                (1, "Organize your court case history by year. Keep sensitive details out of GovMatch."),
                (2, "Review the contract and land acquisition responsibilities."),
                (3, "Prepare an example of reviewing tender documents or a procurement decision."),
                (4, "Rehearse how you would organize documents and coordinate a filing."),
                (5, "Check the record-keeping duties, place of work and contract terms."),
            ],
        }
    if not role_details(post):
        return None
    page, section, exercise = PRACTICE[post.post_name]
    return {
        "stages": STAGES, "total": sum(score for _, score in STAGES),
        "pdf": PDF, "page": page, "section": section, "exercise": exercise,
    }
