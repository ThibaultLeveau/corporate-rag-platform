import os
from collections.abc import Iterator

from sqlalchemy import URL, create_engine
from sqlalchemy.orm import Session

engine = create_engine(
    URL.create(
        "postgresql+psycopg",
        username="corporate",
        password=os.environ.get("DB_PASSWORD"),
        host=os.getenv("DB_HOST", "127.0.0.1"),
        port=int(os.getenv("DB_PORT", "5432")),
        database="corporate",
    ),
    connect_args={"connect_timeout": 3, "options": "-c statement_timeout=10000"},
    pool_pre_ping=True,
    pool_timeout=4,
    hide_parameters=True,
)


def database() -> Iterator[Session]:
    with Session(engine) as session, session.begin():
        yield session
