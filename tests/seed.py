"""Stable, disposable browser accounts. Run after the API tests, before Playwright."""

import os
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.orm import Session

from service import generation, identity
from service.db import engine
from service.schemas import Accept, Generation, Invite, Organization


def seed() -> None:
    assert (
        os.environ["DB_PORT"] in ("55483", "55484")
        and os.environ["DB_HOST"] == "127.0.0.1"
    )
    with Session(engine) as db, db.begin():
        db.execute(
            text(
                "ALTER TABLE versions ALTER COLUMN created SET DEFAULT '2026-03-17 09:00:00+00'"
            )
        )
        db.execute(
            text(
                "ALTER TABLE publication_records ALTER COLUMN activated_at SET DEFAULT '2026-03-17 09:08:00+00'"
            )
        )
        db.execute(
            text(
                "ALTER TABLE ocr_corrections ALTER COLUMN created SET DEFAULT '2026-03-17 09:12:00+00'"
            )
        )
        db.execute(
            text(
                "ALTER TABLE conversations ALTER COLUMN updated SET DEFAULT '2026-03-17 09:15:00+00'"
            )
        )
        db.execute(
            text("""CREATE FUNCTION fixture_check_time() RETURNS trigger LANGUAGE plpgsql AS $$
          BEGIN
            NEW.checked='2026-03-17 09:30:00+00';
            RETURN NEW;
          END $$;
          CREATE TRIGGER stable_check_time BEFORE UPDATE ON search_checks
          FOR EACH ROW WHEN (NEW.checked IS NOT NULL) EXECUTE FUNCTION fixture_check_time()""")
        )
        db.execute(
            text("""CREATE FUNCTION fixture_draft_time() RETURNS trigger LANGUAGE plpgsql AS $$
          BEGIN
            NEW.updated='2026-03-17 09:40:00+00';
            RETURN NEW;
          END $$;
          CREATE TRIGGER stable_draft_time BEFORE INSERT OR UPDATE ON article_drafts
          FOR EACH ROW EXECUTE FUNCTION fixture_draft_time()""")
        )
        db.execute(
            text("""CREATE FUNCTION fixture_review_time() RETURNS trigger LANGUAGE plpgsql AS $$
          BEGIN
            IF NEW.reviewed_at IS NOT NULL THEN NEW.reviewed_at='2026-03-17 09:45:00+00'; END IF;
            IF NEW.expires_at<=clock_timestamp() AND NEW.expires_at IS DISTINCT FROM OLD.expires_at
              AND (NEW.review_at IS NULL OR NEW.review_at<'2026-03-17 10:00:00+00')
            THEN NEW.expires_at='2026-03-17 10:00:00+00'; END IF;
            RETURN NEW;
          END $$;
          CREATE TRIGGER stable_review_time BEFORE UPDATE ON documents
          FOR EACH ROW EXECUTE FUNCTION fixture_review_time()""")
        )
        db.execute(
            text(
                "ALTER TABLE evaluation_sets ALTER COLUMN created SET DEFAULT '2026-03-17 09:55:00+00'"
            )
        )
        db.execute(
            text("""CREATE FUNCTION fixture_evaluation_time() RETURNS trigger LANGUAGE plpgsql AS $$
          BEGIN
            NEW.created='2026-03-17 10:00:00+00'::timestamptz +
              (SELECT count(*) FROM evaluation_jobs WHERE set_id=NEW.set_id)*interval '5 minutes';
            RETURN NEW;
          END $$;
          CREATE TRIGGER stable_evaluation_time BEFORE INSERT ON evaluation_jobs
          FOR EACH ROW EXECUTE FUNCTION fixture_evaluation_time()""")
        )
        for locale in ("fr", "en"):
            for device in (
                "mobile",
                "desktop",
                "mobile.guide",
                "desktop.guide",
                "mobile.library",
                "desktop.pages",
                "mobile.pages",
                "desktop.library",
                "mobile.formats",
                "desktop.evidence",
                "mobile.evidence",
                "desktop.formats",
                "desktop.ocr",
                "mobile.ocr",
                "desktop.camera",
                "mobile.camera",
                "desktop.visual",
                "mobile.visual",
                "desktop.visualodp",
                "mobile.visualodp",
                "desktop.visualppt",
                "mobile.visualppt",
                "desktop.visualkey",
                "mobile.visualkey",
                "mobile.visualdocx",
                "desktop.visualdocx",
                "desktop.visualrtf",
                "mobile.visualrtf",
                "desktop.visualdoc",
                "mobile.visualdoc",
                "desktop.visualpages",
                "mobile.visualpages",
                "mobile.visualodt",
                "desktop.visualodt",
                "desktop.partial",
                "mobile.partial",
                "desktop.reread",
                "mobile.reread",
                "desktop.values",
                "mobile.values",
                "desktop.checks",
                "mobile.checks",
                "desktop.imports",
                "mobile.imports",
                "desktop.archives",
                "mobile.archives",
                "desktop.sevenzip",
                "mobile.sevenzip",
                "mobile.drill",
                "mobile.legacy",
                "mobile.concurrency",
                "desktop.resume",
                "mobile.resume",
                "desktop.prices",
                "mobile.prices",
                "desktop.binaryprices",
                "mobile.binaryprices",
                "desktop.appleprices",
                "mobile.appleprices",
                "mobile.pdfscans",
                "desktop.pdfscans",
                "mobile.drawio",
                "desktop.drawio",
                "mobile.visio",
                "desktop.visio",
                "mobile.flow",
                "desktop.flow",
                "mobile.pdffields",
                "desktop.pdffields",
                "mobile.pdftables",
                "desktop.pdftables",
                "mobile.columns",
                "desktop.columns",
                "mobile.sections",
                "desktop.sections",
                "mobile.web",
                "desktop.web",
                "desktop.handbooks",
                "mobile.handbooks",
                "desktop.valuesources",
                "mobile.valuesources",
                "desktop.logevents",
                "mobile.logevents",
                "desktop.elements",
                "mobile.elements",
                "desktop.topics",
                "mobile.topics",
                "desktop.ditalinks",
                "mobile.ditalinks",
                "desktop.mailparts",
                "mobile.mailparts",
                "desktop.routines",
                "mobile.routines",
                "desktop.methods",
                "mobile.methods",
                "desktop.statements",
                "mobile.statements",
                "mobile.slides",
                "desktop.slides",
                "desktop.notes",
                "mobile.notes",
                "desktop.annexes",
                "mobile.annexes",
                "desktop.anchors",
                "mobile.anchors",
                "desktop.markdown",
                "mobile.markdown",
                "desktop.paste",
                "mobile.paste",
                "desktop.clipboard",
                "mobile.clipboard",
                "desktop.links",
                "mobile.links",
                "desktop.articles",
                "mobile.articles",
                "desktop.attachments",
                "mobile.attachments",
                "desktop.reviews",
                "mobile.reviews",
                "desktop.maintenance",
                "mobile.maintenance",
                "desktop.evaluations",
                "mobile.evaluations",
            ):
                project = f"{locale}-{device}"
                domain = f"{project}.atlas.example.com"
                address = f"camille@{domain}"
                password = os.environ["TEST_PASSWORD"]
                link = identity.create_organization(
                    db, Organization.model_validate({"name": "Atlas", "email": address})
                )
                owner, org = identity.accept(
                    db,
                    Accept.model_validate(
                        {
                            "name": "Camille Durand",
                            "token": link.token,
                            "password": password,
                        }
                    ),
                )
                db.execute(
                    text("UPDATE organizations SET language=:lang WHERE id=:org"),
                    {"lang": locale, "org": org},
                )
                if device.endswith(".evaluations"):
                    db.execute(
                        text("UPDATE users SET operator=true WHERE id=:id"),
                        {"id": owner},
                    )
                generation.configure(
                    db,
                    org,
                    Generation.model_validate(
                        {"provider": "Alpha", "model": "alpha", "key": str(uuid4())}
                    ),
                )
                invite = identity.invite(
                    db,
                    org,
                    Invite.model_validate({"email": "lea@" + domain, "role": "member"}),
                )
                lea, _ = identity.accept(
                    db,
                    Accept.model_validate(
                        {
                            "name": "Léa Bernard",
                            "token": invite.token,
                            "password": password,
                        }
                    ),
                )
                root, platform, commerce, api, sales, network = [
                    uuid4() for _ in range(6)
                ]
                for branch, name, parent in [
                    (root, "Ingénierie", None),
                    (platform, "Plateforme", root),
                    (commerce, "Commerce", None),
                ]:
                    db.execute(
                        text(
                            "INSERT INTO branches(org_id,id,name,parent_id) VALUES (:org,:id,:name,:parent)"
                        ),
                        {"org": org, "id": branch, "name": name, "parent": parent},
                    )
                for team, name, parent in [
                    (api, "API", platform),
                    (sales, "Ventes", commerce),
                    (network, "Réseau", root),
                ]:
                    db.execute(
                        text(
                            "INSERT INTO teams(org_id,id,name,parent_id) VALUES (:org,:id,:name,:parent)"
                        ),
                        {"org": org, "id": team, "name": name, "parent": parent},
                    )
                    params = {
                        "org": org,
                        "user": owner if team == network else lea,
                        "team": team,
                    }
                    db.execute(
                        text("INSERT INTO assignments VALUES (:org,:user,:team)"),
                        params,
                    )
                    db.execute(
                        text(
                            "INSERT INTO grants(org_id,user_id,team_id) VALUES (:org,:user,:team)"
                        ),
                        params,
                    )
                db.execute(
                    text(
                        "INSERT INTO grants(org_id,user_id,branch_id) VALUES (:org,:user,:branch)"
                    ),
                    {"org": org, "user": lea, "branch": root},
                )
                other = identity.create_organization(
                    db,
                    Organization.model_validate(
                        {"name": "Orion", "email": "lea@" + domain}
                    ),
                )
                identity.accept(
                    db,
                    Accept.model_validate(
                        {
                            "name": "Léa Bernard",
                            "token": other.token,
                            "password": password,
                        }
                    ),
                )
                db.execute(
                    text("UPDATE organizations SET language=:lang WHERE id=:org"),
                    {"lang": "fr" if locale == "en" else "en", "org": other.org_id},
                )


if __name__ == "__main__":
    seed()
