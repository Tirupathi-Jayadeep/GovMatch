"""Read-only historical comparison. Never issue a decision on an old SSC snapshot."""

from datetime import date

from django.core.management.base import BaseCommand, CommandError

from eligibility.evaluator import Evaluator, NotificationInput, PostInput, ProfileInput
from eligibility.pathways import pathway_checks
from recruitment.ingestion import ssc_qualifications as qualifications
from recruitment.ingestion.http import IngestionError
from recruitment.ingestion.ssc_clauses import clause_groups
from recruitment.ingestion.ssc_evidence import load_index, report


class Command(BaseCommand):
    help = "Compare a fictional profile with historical SSC Phase XIV conditional evidence."

    def add_arguments(self, parser):
        parser.add_argument("code", type=str.upper)
        parser.add_argument("--dob", type=date.fromisoformat)
        parser.add_argument("--degree")
        parser.add_argument("--branch")
        parser.add_argument("--experience")
        parser.add_argument("--index", help="Pinned export of the reviewed evidence.")

    def handle(self, *args, **options):
        try:
            index = load_index(options["index"])
            record = report(index[options["code"]], index)
        except (OSError, ImportError, KeyError, TypeError, ValueError, RecursionError) as exc:
            raise CommandError("Unknown code or unavailable verified snapshot.") from exc
        if record["status"] != "unverified" or record["conflicts"]:
            raise CommandError("Cannot preview this post: " + ", ".join(record["blockers"]))

        bounds = record["base_dob_inclusive"]
        if not record["qualification"]:
            try:
                recovered = qualifications.inspect_code(index[options["code"]], qualifications.inventory())
            except (OSError, ValueError, TypeError, KeyError, AttributeError, IngestionError) as exc:
                raise CommandError("Cannot preview this post. Verify the local SSC evidence.") from exc
            if "clauses" not in recovered:
                raise CommandError("Cannot preview this post: " + recovered["state"])
            self.preview_clauses(record, recovered, options)
            return
        routes = []
        for path in record["qualification"]["routes"]:
            route = {"label": path["review_summary"]}
            for key in ("degrees", "branches"):
                if key in path:
                    route[key] = path[key]
            if path["experience_years"] is not None:
                route["years"] = path["experience_years"]
            routes.append(route)
        pathways = {
            "common": "Verify the original post details, common conditions and later amendments.",
            "reference": (
                f"{record['cycle']} {record['code']}, age notice p. {bounds['cycle_notice_page']}, "
                f"cutoffs p. {record['cutoffs_cycle_notice_page']}. "
                f"Qualification snapshot: {record['qualification']['url']}"
            ),
            "routes": routes, "limits": {},
            "dob_windows": {"base": [bounds["earliest"], bounds["latest"]]},
            "qualification_cutoff": record["original_qualification_cutoff"],
        }
        cutoff = date.fromisoformat(record["advertised"]["age_cutoff_date"])
        post = PostInput(notification=NotificationInput(age_cutoff_date=cutoff), pathways=pathways)
        candidate = ProfileInput(dob=options["dob"], degree=options["degree"], branch=options["branch"],
                                 experience=options["experience"])
        self.stdout.write("Historical evidence only. No current eligibility or opening confirmed.")
        for check in pathway_checks(candidate, post, Evaluator(), cutoff):
            self.stdout.write(f"{check.criterion}: {check.reason}")

    def preview_clauses(self, record, recovered, options):
        write = self.stdout.write
        write("Historical evidence only. No current eligibility or opening confirmed.")
        write(f"{record['code']} · {record['title']} · {recovered['subject']['url']}")
        bounds = record["base_dob_inclusive"]
        start, end = bounds["earliest"], bounds["latest"]
        write(f"Original qualification cutoff {record['original_qualification_cutoff']}")
        write(f"Base birth window {start} through {end} inclusive. No relaxations applied.")
        if options["dob"]:
            inside = start <= options["dob"].isoformat() <= end
            write("Within base window" if inside else "Outside base window")
        write(f"Check education manually against {options['degree'] or 'unknown degree'} "
              f"and {options['branch'] or 'unknown branch'}.")
        if recovered["clauses"]["ambiguous"]:
            write("Unresolved wording or scope. Verify the original before interpreting any route.")
        write("Compare each service period separately. Periods may overlap. Verify field and dates.")
        actual = Evaluator.duration_months(options["experience"])
        for label, clauses in clause_groups(recovered["clauses"]):
            write(label)
            for clause in clauses:
                write(f"  {clause['kind'].capitalize()} · {clause['text']}")
                if clause["months"]:
                    comparison = "unknown duration"
                    if actual is not None:
                        comparison = "below duration" if actual < clause["months"] else "duration alone met"
                    write(f"    {clause['months']} months · {comparison}")
