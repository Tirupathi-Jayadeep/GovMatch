"""Production logs retain operational codes without request bodies or exception values."""

import json
import logging

from django.views.debug import SafeExceptionReporterFilter


class PrivateFormatter(logging.Formatter):
    def format(self, record):
        trusted = record.name.startswith(
            (
                "govmatch.email",
                "recruitment.ingestion",
                "accounts.security",
                "notifications",
                "eligibility.views",
            )
        )
        result = {
            "time": self.formatTime(record),
            "level": record.levelname,
            "logger": record.name,
            "event": record.getMessage() if trusted else "server_event",
        }
        if isinstance(getattr(record, "status_code", None), int):
            result["status"] = record.status_code
        if record.exc_info:
            result["error_type"] = record.exc_info[0].__name__
        return json.dumps(result)


class PrivateExceptionReporterFilter(SafeExceptionReporterFilter):
    def get_post_parameters(self, request):
        return {key: self.cleansed_substitute for key in request.POST}

    def get_safe_request_meta(self, request):
        data = super().get_safe_request_meta(request)
        for key in ("QUERY_STRING", "HTTP_REFERER", "HTTP_AUTHORIZATION", "HTTP_COOKIE"):
            if key in data:
                data[key] = self.cleansed_substitute
        return data
