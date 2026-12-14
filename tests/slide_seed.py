"""Stage a withdrawn version for the browser without exposing old excerpts."""

import base64
import os
from pathlib import Path

import httpx2
from sqlalchemy import text

from service.db import engine
from service.schemas import Profile
from tests.recovery import wait_for_publication


def seed() -> None:
    base = os.environ["BASE_URL"]
    assert base in {"http://127.0.0.1:18417", "http://127.0.0.1:18521"}
    assert (
        os.environ["DB_PORT"] in ("55483", "55484")
        and os.environ["DB_HOST"] == "127.0.0.1"
    )
    content = base64.b64encode(
        (Path(os.environ["FILES_DIR"]) / "rates.odp").read_bytes()
    ).decode()
    for locale in ("fr", "en"):
        for device in ("desktop", "mobile"):
            with httpx2.Client(
                base_url=base + "/api/v1/", timeout=12, trust_env=False
            ) as client:
                credentials = {
                    "email": f"camille@{locale}-{device}.slides.atlas.example.com",
                    "password": os.environ["TEST_PASSWORD"],
                }
                user = Profile.model_validate(
                    client.post("session", json=credentials).raise_for_status().json()
                )
                client.headers["X-CSRF-Token"] = user.csrf
                docs = f"organizations/{user.selected}/documents"
                version = (
                    client.post(
                        docs,
                        json={
                            "title": "Atlas · ODP",
                            "format": "odp",
                            "content": content,
                            "preview_only": True,
                        },
                    )
                    .raise_for_status()
                    .json()
                )
                wait_for_publication(client, docs + "/" + version["id"], 1)
                # Reproduce the post-migration state for this document only.
                # test_slide_migration runs the actual upgrade on previous data.
                with engine.begin() as conn:
                    args = {
                        "org": user.selected,
                        "doc": version["id"],
                        "author": user.id,
                    }
                    conn.execute(
                        text("""UPDATE versions SET state='failed',error='presentation_review',disk_original=true,passage_count=NULL,reused_count=NULL
                        WHERE org_id=:org AND document_id=:doc AND number=1 AND author=:author
                        AND format='odp' AND state='ready' RETURNING number"""),
                        args,
                    ).scalar_one()
                    conn.execute(
                        text(
                            "UPDATE documents SET published=NULL WHERE org_id=:org AND id=:doc AND published=1 RETURNING id"
                        ),
                        args,
                    ).scalar_one()
                client.delete("session").raise_for_status()


if __name__ == "__main__":
    seed()
