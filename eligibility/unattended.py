"""Read-only daily regression checks. No stored candidate data or application history."""
from collections import Counter
from datetime import date, time
from dataclasses import replace

from eligibility.core_checks import Facts
from eligibility.core_rosters import screen
from eligibility.evaluator import Evaluator, NotificationInput, PostInput, ProfileInput
from eligibility.services import inputs_for
from recruitment.deadlines import expired_filter, ist_now
from recruitment.models import Post
from recruitment.scope import CATEGORIES, recommendation_filter


def compare(evaluator, profile, post, moment):
    """The discovery preview and full evaluation must agree for the same clock."""
    args = {"today": moment.date(), "clock": moment.time()}
    light = replace(post, notification=replace(post.notification, raw_text=None))
    preview = evaluator.screen(profile, light, **args)
    full = evaluator.evaluate(profile, post, **args)
    if (preview[0] != full.verdict or tuple(preview[1]) != full.reasons
            or [vars(item) for item in preview[2]] != full.checks_data
            or full.verdict not in {"eligible", "not_eligible", "check"}):
        return "disagreement"
    return full.verdict


def decision_checks(moment=None):
    """Exercise the approved discovery population without writing any result or sending mail."""
    now = moment or ist_now()
    evaluator = Evaluator()
    report = {}
    failures = []
    profiles = (
        ProfileInput(dob=date(2001, 1, 1), category="General", degree="B.Tech", indian_citizen=True),
        ProfileInput(dob=date(1950, 1, 1), category="General", degree="B.Tech", indian_citizen=True),
        ProfileInput(),
    )
    for category in CATEGORIES:
        approved = Post.objects.filter(
            recommendation_filter(category), notification__review_state="approved",
            notification__is_current=True,
        ).exclude(notification__status__in=["cancelled", "error"]).exclude(
            expired_filter(now.date(), prefix="notification__", clock=now.time())
        ).exclude(notification__published_on__gt=now.date()).select_related("notification")
        counts = Counter()
        posts = 0
        for post in approved.iterator(chunk_size=50):
            posts += 1
            _, vacancy = inputs_for(profiles[0], post)
            for profile in profiles:
                verdict = compare(evaluator, profile, vacancy, now)
                counts[verdict] += 1
                if verdict == "disagreement":
                    failures.append({"category": category, "post": post.pk, "reason": verdict})
        report[category] = {"approved_open_posts": posts, "synthetic_previews": dict(counts)}
    return report, failures


def controls():
    """Known synthetic boundaries, independent of whether live vacancies are available."""
    from datetime import datetime

    engine = Evaluator()
    moment = datetime(2026, 7, 1, 12)
    notice = NotificationInput(age_cutoff_date=moment.date(), last_date=moment.date(), closing_time=time(18))
    case = ProfileInput(dob=date(2001, 1, 1), category="General", degree="B.Tech")
    outcomes = {}
    for category, upper in (("UPSC", 30), ("SSC", 27), ("Railway", 33), ("Banking", 28), ("APPSC", 44)):
        post = PostInput(notification=notice, age_min=18, age_max=upper, required_degree="Bachelor",
                         confidence="high", source_clause="Synthetic degree requirement", source_page=1)
        outcomes[category] = {
            "eligible": compare(engine, case, post, moment),
            "not_eligible": compare(engine, replace(case, dob=date(1975, 1, 1)), post, moment),
            "check": compare(engine, replace(case, category="SC", dob=date(2025-upper, 1, 1)), post, moment),
            "at_close": compare(engine, case, post, moment.replace(hour=18)),
            "cancelled": compare(engine, case, replace(post, notification=replace(notice, status="cancelled")), moment),
        }
    return outcomes


def seats(roster, category, *, unresolved=None):
    """Exercise reported vertical cells only. Ambiguous or shared allocations cannot prove a match."""
    if not roster:
        return Counter(missing_roster=1)
    counts = Counter()
    if roster.get("shared_pool"):
        return Counter(shared_pool=1)

    def check(row, **kwargs):
        for key, amount in row.items():
            if key not in ("OC", "UR", "SC", "ST", "OBC", "EWS") and not key.startswith(("SC-", "BC-")):
                continue
            opened = key in ("OC", "UR")
            facts = Facts(category="UR" if opened else key.split("-")[0],
                          ap_subgroup=key if "-" in key else None, **kwargs)
            result = screen(roster, facts, category)
            answer = result.get("open competition seats reported" if opened else "claimed vertical category seats reported")
            if answer is None:
                counts["unresolved"] += 1
                if unresolved is not None:
                    unresolved.append({"category": key, **kwargs})
            elif answer != (amount > 0):
                counts["disagreement"] += 1
            else:
                counts["checked"] += 1

    if "zone_rows" in roster:
        for name, pair in roster["zone_rows"].items():
            for kind, row in pair.items():
                check(row, roster_unit=name, local_claim=kind == "local")
    elif "units" in roster:
        for name, unit in roster["units"].items():
            if not unit:
                counts["unreported"] += 1
            elif "posts" in unit:
                for post, railways in unit["posts"].items():
                    for railway, row in railways.items():
                        check(row, roster_unit=name, railway_post=int(post), railway_unit=railway)
            else:
                check(unit["vertical"], roster_unit=name)
    elif "vertical" in roster:
        check(roster["vertical"])
    else:
        counts["partial_roster"] += 1
    return counts


def verify(result):
    """Attach aggregate evidence and decision checks to a detailed core audit."""
    summary, failures = decision_checks()
    expected = {"eligible": "eligible", "not_eligible": "not_eligible", "check": "check",
                "at_close": "not_eligible", "cancelled": "not_eligible"}
    for category, outcomes in controls().items():
        summary[category]["controls"] = outcomes
        summary[category]["allocation_checks"] = Counter()
        if outcomes != expected:
            failures.append({"category": category, "reason": "decision_control_failed"})
    for key, row in result["roles"].items():
        if row.get("included_in_daily_counts") is False:
            continue
        category = row["category"]
        unresolved = []
        counts = seats(row["original_roster"], category, unresolved=unresolved)
        if unresolved:
            summary[category].setdefault("unresolved_cells", {})[key] = unresolved
            roster = row["original_roster"]
            if roster.get("reconciliation"):
                evidence = []
                for cell in unresolved:
                    kind = "local" if cell["local_claim"] else "open"
                    value = roster["zone_rows"][cell["roster_unit"]][kind][cell["category"]]
                    evidence.append({**cell, "printed_count": value})
                summary[category].setdefault("review_evidence", {})[key] = {
                    **roster["reconciliation"], "cells": evidence, "reason": roster["warning"],
                }
        summary[category]["allocation_checks"].update(counts)
        if counts["disagreement"]:
            failures.append({"role": key, "reason": "seat_check_disagreement"})
    result["failures"].extend(failures)
    result["unattended"] = summary
