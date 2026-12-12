"""Create the first platform operator locally, without a default credential."""

import argparse
import getpass
import sys

from pydantic import BaseModel, EmailStr, ValidationError
from sqlalchemy import text

from service.db import engine
from service.identity import hasher
from service.schemas import Name, Password


class Operator(BaseModel):
    email: EmailStr
    name: Name
    password: Password


def bootstrap(email: str, name: str, password: str) -> None:
    try:
        data = Operator(email=email, name=name, password=password)
    except ValidationError:
        raise SystemExit(
            "Invalid email, name or password (12–256 characters)."
        ) from None
    with engine.begin() as conn:
        conn.execute(text("LOCK TABLE users IN SHARE ROW EXCLUSIVE MODE"))
        if conn.scalar(text("SELECT 1 FROM users WHERE operator")):
            raise SystemExit("An operator already exists.")
        conn.execute(
            text(
                "INSERT INTO users(email,name,password_hash,operator) VALUES(:email,:name,:hash,true)"
            ),
            {
                "email": data.email.lower(),
                "name": data.name,
                "hash": hasher.hash(password),
            },
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("email")
    parser.add_argument("--name", default="Operator")
    parser.add_argument("--password-stdin", action="store_true")
    args = parser.parse_args()
    password = (
        sys.stdin.readline().rstrip("\n")
        if args.password_stdin
        else getpass.getpass("Password (12–256): ")
    )
    bootstrap(args.email, args.name, password)
