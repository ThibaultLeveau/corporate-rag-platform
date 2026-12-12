"""Upgrade an isolated pre-provider database with a legacy encrypted OpenAI key."""

import json
import os
import secrets
from uuid import uuid4

from alembic import command
from alembic.config import Config
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from sqlalchemy import text
from sqlalchemy.orm import Session

from service import generation
from service.db import engine


def upgrade() -> None:
    assert os.environ["DB_HOST"] == "127.0.0.1" and os.environ["DB_PORT"] == "55483"
    org = uuid4()
    key = secrets.token_urlsafe(24)
    nonce = secrets.token_bytes(12)
    binding = json.dumps(
        [str(org), "OpenAI", "https://api.openai.com/v1/chat/completions"]
    ).encode()
    encrypted = nonce + AESGCM(bytes.fromhex(os.environ["ENCRYPTION_KEY"])).encrypt(
        nonce, key.encode(), binding
    )
    with engine.begin() as conn:
        conn.execute(
            text("""INSERT INTO organizations(id,name,provider,model,sealed_key)
            VALUES(:id,'Atlas migration','OpenAI','gpt-4.1-mini',:sealed)"""),
            {"id": org, "sealed": encrypted},
        )
    command.upgrade(Config("alembic.ini"), "head")
    with Session(engine) as db, db.begin():
        assert (
            db.scalar(
                text("SELECT sealed_key FROM organizations WHERE id=:id"), {"id": org}
            )
            == encrypted
        )
        assert generation.settings(db, org).connected == ["OpenAI"]
        assert generation.credentials(db, org)[-1] == key
        db.execute(text("DELETE FROM organizations WHERE id=:id"), {"id": org})
    print("0003 to head preserves OpenAI ciphertext and model binding.")


if __name__ == "__main__":
    upgrade()
