"""Audit the upstream security revision until a fixed PyPI release ships."""

import json
import tomllib
from importlib.metadata import distribution
from pathlib import Path
from time import sleep

import httpx2

COMMIT = "f1d7ae17507a9131ee5f7599dd045a6ef4d40e08"
ARCHIVE = f"https://github.com/python-pillow/Pillow/archive/{COMMIT}.tar.gz"
DIGEST = "df52016021bf423b62e56a09d5feb303d3ff429c320df4b2dbe7dff6bff25e05"


def check_osv(query: dict[str, object]) -> None:
    for attempt in range(3):
        try:
            response = httpx2.post(
                "https://api.osv.dev/v1/query",
                json=query,
                timeout=15,
                follow_redirects=False,
            )
            data = response.raise_for_status().json()
        except httpx2.HTTPError:
            if attempt == 2:
                raise
            sleep(2**attempt)
            continue
        if data != {}:
            raise RuntimeError(
                f"OSV reported findings or an unexpected response: {data}"
            )
        return


def audit() -> None:
    package = distribution("pillow")
    installed = json.loads(package.read_text("direct_url.json") or "{}")
    lock = tomllib.loads(Path("uv.lock").read_text())
    (entry,) = [item for item in lock["package"] if item["name"] == "pillow"]
    if (
        installed.get("url") != ARCHIVE
        or entry["source"] != {"url": ARCHIVE}
        or entry["sdist"]["hash"] != "sha256:" + DIGEST
        or package.version != entry["version"]
    ):
        raise RuntimeError("Unexpected Pillow source or version")
    check_osv({"commit": COMMIT})
    check_osv(
        {"package": {"ecosystem": "PyPI", "name": "pillow"}, "version": package.version}
    )
    print(f"OSV verified Pillow {package.version} and upstream commit {COMMIT}")


if __name__ == "__main__":
    audit()
