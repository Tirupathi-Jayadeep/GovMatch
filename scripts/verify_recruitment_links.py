"""Read-only bounded official-link checks; never publish or change recruitment data."""

from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import time
from urllib.parse import urlsplit

import httpx

ROOT = Path(__file__).resolve().parent.parent


def inspect(item):
    result = {"id": item["id"], "url": item["url"], "factually_verified": False}
    time.sleep(0.5)
    try:
        # No redirects, retries, credentials, cookies, ingestion or saved remote files.
        with httpx.Client(timeout=8, follow_redirects=False) as client:
            with client.stream("GET", item["url"], headers={"User-Agent": "GovMatch-ReadOnly-Verification/1.0"}) as response:
                result.update(status=response.status_code, content_type=response.headers.get("content-type", ""))
                if response.is_redirect:
                    result["redirect_host"] = urlsplit(response.headers.get("location", "")).hostname
                    result["evidence"] = "Redirect not followed; administrator must verify final official document"
                elif response.status_code == 200:
                    digest, size, signature = hashlib.sha256(), 0, b""
                    for block in response.iter_bytes():
                        if not signature:
                            signature = block[:5]
                        size += len(block)
                        if size > 10 * 1024 * 1024:
                            result["evidence"] = "Response exceeded bounded verification limit; manual comparison required"
                            break
                        digest.update(block)
                    else:
                        result.update(bytes=size, content_sha256=digest.hexdigest(), pdf_signature=signature == b"%PDF-")
                        result["evidence"] = "Reachability/content hash only; dates, criteria and amendments still require human review"
                else:
                    result["evidence"] = "Official response not successful; cannot infer recruitment accuracy"
    except httpx.HTTPError as exc:
        result.update(error_type=type(exc).__name__, evidence="Network verification unavailable; no retry attempted")
    return result


if __name__ == "__main__":
    items = json.loads((ROOT / "docs/django-phase11-integrity.json").read_text())["review"]
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(inspect, items))
    (ROOT / "docs/django-phase11-official-links.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"attempted": len(results), "http_200": sum(r.get("status") == 200 for r in results), "factually_approved": 0}))
