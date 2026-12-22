"""Upgrade an isolated pre-provider database with a legacy encrypted OpenAI key."""

import hashlib
import json
import os
import secrets
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from alembic import command
from alembic.config import Config
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from service import generation
from service.db import engine
from service.main import app


def check_reader_upgrade(
    config: Config,
    org: UUID,
    user: UUID,
    previous: str,
    revision: str,
    reason: str,
    ext: str,
    data: bytes,
) -> None:
    """Reject missing or corrupt originals, withdraw on upgrade and guard downgrade."""
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 503
    record = {
        "org": org,
        "doc": uuid4(),
        "reason": reason,
        "ext": ext,
        "user": user,
        "storage": uuid4(),
        "size": len(data),
        "digest": hashlib.sha256(data).digest(),
    }
    with engine.begin() as conn:
        conn.execute(
            text("""INSERT INTO documents(org_id,id,title,latest,published)
                   VALUES(:org,:doc,:reason,1,1)"""),
            record,
        )
        conn.execute(
            text("""INSERT INTO versions(org_id,document_id,number,author,format,size,
                         state,profile,storage,sha256) VALUES
            (:org,:doc,1,:user,:ext,:size,'ready','fixture',:storage,:digest)"""),
            record,
        )
    with pytest.raises(RuntimeError, match="private volume"):
        command.upgrade(config, revision)
    fixture = Path(os.environ["FILES_DIR"]) / str(record["storage"])
    fixture.write_bytes(data.replace(b"Atlas", b"Wrong"))
    with pytest.raises(RuntimeError, match="private volume"):
        command.upgrade(config, revision)
    fixture.write_bytes(data)
    command.upgrade(config, revision)
    with engine.begin() as conn:
        assert conn.scalar(
            text("""SELECT d.published IS NULL AND v.state='failed'
            AND v.error='document_review' AND v.disk_original
            FROM documents d JOIN versions v ON (d.org_id,d.id)=(v.org_id,v.document_id)
            WHERE d.id=:doc"""),
            record,
        )
    with pytest.raises(DBAPIError, match=reason):
        command.downgrade(config, previous)
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM documents WHERE id=:doc"), record)
    fixture.unlink()
    command.downgrade(config, previous)
    command.upgrade(config, revision)


def check_pending_grade_upgrade(config: Config, org: UUID, user: UUID) -> None:
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 503
    params = {"org": org, "user": user, "set": uuid4(), "job": uuid4()}
    with engine.begin() as conn:
        conn.execute(
            text("""INSERT INTO evaluation_sets(org_id,user_id,id,plan,documents)
                    VALUES(:org,:user,:set,'{}','[]')"""),
            params,
        )
        conn.execute(
            text("""INSERT INTO evaluation_jobs(org_id,user_id,set_id,id,session_hash,
                         config,mode,processed,correct,results)
                    VALUES(:org,:user,:set,:job,'fixture','{}','fast',1,1,'[{"correct": true}]')"""),
            params,
        )
    command.upgrade(config, "0094")
    read = text("""SELECT pending_grade,processed,correct,results FROM evaluation_jobs
                   WHERE org_id=:org AND user_id=:user AND id=:job""")
    write = text("""UPDATE evaluation_jobs SET pending_grade=CAST(:data AS jsonb)
                    WHERE org_id=:org AND user_id=:user AND id=:job""")
    history = (1, 1, [{"correct": True}])
    with engine.connect() as conn:
        assert conn.execute(read, params).one() == (None, *history)
    for data in ("[]", "null", "false", "0", '"invalid"'):
        with (
            pytest.raises(DBAPIError, match="evaluation_pending_grade_object"),
            engine.begin() as conn,
        ):
            conn.execute(write, {**params, "data": data})
    pending = {"answer": "Atlas"}
    with engine.begin() as conn:
        conn.execute(write, {**params, "data": json.dumps(pending)})
    with pytest.raises(DBAPIError, match="pending grading"):
        command.downgrade(config, "0093")
    with engine.begin() as conn:
        assert conn.execute(read, params).one() == (pending, *history)
        conn.execute(write, {**params, "data": None})
    command.downgrade(config, "0093")
    command.upgrade(config, "0094")
    with engine.begin() as conn:
        assert conn.execute(read, params).one() == (None, *history)
        conn.execute(
            text(
                "DELETE FROM evaluation_sets WHERE org_id=:org AND user_id=:user AND id=:set"
            ),
            params,
        )

    command.upgrade(config, "0095")
    with engine.begin() as conn:
        conn.execute(
            text("""INSERT INTO sn_connections(org_id, id, owner_id, name, origin, environment, policy)
                      VALUES(:org, :set, :user, 'Test', 'https://demo.service-now.com', 'test', '{}')"""),
            params,
        )
    command.upgrade(config, "0096")
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE sn_connections SET importing=true WHERE id=:set"), params
        )
    with pytest.raises(DBAPIError, match="Disable connections"):
        command.downgrade(config, "0095")
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE sn_connections SET importing=false WHERE id=:set"), params
        )
    command.downgrade(config, "0095")
    with pytest.raises(DBAPIError, match="purge ServiceNow"):
        command.downgrade(config, "0094")
    with engine.begin() as conn:
        assert (
            conn.execute(
                text("DELETE FROM sn_connections WHERE org_id=:org AND id=:set"), params
            ).rowcount
            == 1
        )
    command.downgrade(config, "0094")
    command.upgrade(config, "0096")


def check_symbol_upgrade(config: Config, org: UUID, user: UUID) -> None:
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 503
    with engine.begin() as conn:
        original = conn.execute(
            text("""SELECT d.id AS doc,p.id AS passage,d.title,p.section,p.embedding::text AS vector
                FROM documents d JOIN passages p ON (p.org_id,p.document_id)=(d.org_id,d.id)
                LIMIT 1""")
        ).one()
        params = {"doc": original.doc, "passage": original.passage}
        conn.execute(
            text("UPDATE documents SET title='Atlas VDD_IO' WHERE id=:doc"), params
        )
        conn.execute(
            text("UPDATE passages SET section='PDK_3.4 - DATA_BUS' WHERE id=:passage"),
            params,
        )
    query = text("""SELECT 'vdd_io'=ANY(d.title_ids) AS title_match,
                'data_bus'=ANY(p.identifiers) AS section_match,
                'pdk_3.4'=ANY(p.identifiers) AS numeric_match, p.embedding::text AS vector
            FROM documents d JOIN passages p ON (p.org_id,p.document_id)=(d.org_id,d.id)
            WHERE d.id=:doc AND p.id=:passage""")
    with engine.connect() as conn:
        assert conn.execute(query, params).one() == (
            False,
            False,
            True,
            original.vector,
        )
    command.upgrade(config, "0091")
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 503
    command.upgrade(config, "0092")
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 503
    command.upgrade(config, "0093")
    command.downgrade(config, "0092")
    command.upgrade(config, "0093")
    check_pending_grade_upgrade(config, org, user)
    with engine.connect() as conn:
        assert conn.execute(query, params).one() == (True, True, True, original.vector)
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 200
    command.downgrade(config, "0090")
    with engine.begin() as conn:
        assert conn.execute(query, params).one() == (
            False,
            False,
            True,
            original.vector,
        )
        conn.execute(
            text("UPDATE documents SET title=:title WHERE id=:doc"),
            {**params, "title": original.title},
        )
        conn.execute(
            text("UPDATE passages SET section=:section WHERE id=:passage"),
            {**params, "section": original.section},
        )


def check_import_bounds(config: Config, org: UUID, user: UUID) -> None:
    command.upgrade(config, "0089")
    params = {"org": org, "user": user, "batch": uuid4()}
    with engine.begin() as conn:
        conn.execute(
            text("""INSERT INTO import_batches(org_id,id,user_id,request_id,fingerprint,source)
                         VALUES(:org,:batch,:user,gen_random_uuid(),sha256('file'),'files')"""),
            params,
        )
        conn.execute(
            text("""INSERT INTO import_items(org_id,batch_id,position,path,title,size,digest,state)
                        VALUES(:org,:batch,1,'file.txt','file',4,sha256('file'),'waiting')"""),
            params,
        )
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 503
    command.upgrade(config, "0090")
    check_symbol_upgrade(config, org, user)
    with engine.connect() as conn:
        assert conn.scalar(
            text(
                "SELECT admission IS NULL AND submission IS NULL FROM import_items WHERE batch_id=:batch"
            ),
            params,
        )
    limits = {"file_mib": 8, "reader_mib": 8, "batch_mib": 256, "batch_files": 250}
    set_limits = text(
        "UPDATE import_items SET admission=CAST(:data AS jsonb) WHERE batch_id=:batch"
    )
    for value in (
        {"file_mib": 0},
        {"storage_mib": 1024},
        {"batch_files": None},
        {"reader_mib": 80},
    ):
        with pytest.raises(DBAPIError), engine.begin() as conn:
            conn.execute(
                set_limits, {**params, "data": json.dumps({**limits, **value})}
            )
    with engine.begin() as conn:
        conn.execute(set_limits, {**params, "data": json.dumps(limits)})
    with pytest.raises(DBAPIError, match="import bounds"):
        command.downgrade(config, "0089")
    with engine.begin() as conn:
        assert (
            conn.scalar(
                text("SELECT admission FROM import_items WHERE batch_id=:batch"), params
            )
            == limits
        )
        conn.execute(
            text("DELETE FROM import_batches WHERE id=:batch AND org_id=:org"), params
        )
    command.downgrade(config, "0089")
    command.downgrade(config, "0088")


def check_publications(config: Config) -> None:
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 503
    command.upgrade(config, "0089")
    with engine.connect() as conn:
        assert not conn.scalar(text("SELECT count(*) FROM publication_records"))
    insert = """INSERT INTO publication_records(org_id,document_id,version,publisher,audience)
        SELECT org_id,document_id,number,{},'o' FROM versions LIMIT 1"""
    with pytest.raises(DBAPIError), engine.begin() as conn:
        conn.execute(text(insert.format("gen_random_uuid()")))
    with engine.begin() as conn:
        conn.execute(text(insert.format("author")))
    with pytest.raises(DBAPIError, match="publication records"):
        command.downgrade(config, "0088")
    with engine.begin() as conn:
        assert conn.scalar(text("SELECT count(*) FROM publication_records")) == 1
        conn.execute(text("DELETE FROM publication_records"))
    command.downgrade(config, "0088")
    with engine.connect() as conn:
        assert conn.scalar(text("SELECT to_regclass('publication_records')")) is None


def check_archive_actions(config: Config, org: UUID, user: UUID) -> None:
    command.upgrade(config, "0086")
    command.upgrade(config, "0087")
    inventory = text("""SELECT d.org_id,d.id,d.published,d.latest,v.number,
      v.storage,v.sha256,v.profile,v.state,p.id AS passage,p.position
      FROM documents d JOIN versions v ON (d.org_id,d.id)=(v.org_id,v.document_id)
      LEFT JOIN passages p ON (p.org_id,p.document_id,p.version)=(v.org_id,v.document_id,v.number)
      ORDER BY d.org_id,d.id,v.number,p.position,p.id""")
    with engine.connect() as conn:
        before = conn.execute(inventory).all()
        assert before
    command.upgrade(config, "0088")
    with engine.begin() as conn:
        assert conn.scalar(
            text("""SELECT bool_and(
            processing_id IS NULL AND wait_ms IS NULL AND peak_rss_bytes IS NULL
        ) FROM versions""")
        )
    for assignment in (
        "peak_rss_bytes=0",
        "wait_ms=1",
        "wait_ms=-1,processing_id=gen_random_uuid()",
    ):
        with pytest.raises(DBAPIError), engine.begin() as conn:
            conn.execute(text("UPDATE versions SET " + assignment))
    check_publications(config)
    check_import_bounds(config, org, user)
    command.downgrade(config, "0087")
    with engine.connect() as conn:
        assert conn.scalar(text("SELECT version_num FROM alembic_version")) == "0087"
        assert conn.execute(inventory).all() == before
    request = {"org": org, "user": user, "key": uuid4()}
    with engine.begin() as conn:
        conn.execute(
            text("""INSERT INTO document_requests(org_id,user_id,operation,request_id)
            VALUES (:org,:user,'schedule',:key),(:org,:user,'expire',:key)"""),
            request,
        )
    with pytest.raises(DBAPIError, match="policy receipts"):
        command.downgrade(config, "0086")
    with engine.begin() as conn:
        conn.execute(
            text("DELETE FROM document_requests WHERE request_id=:key"), request
        )
    command.downgrade(config, "0086")
    params = {"org": org, "user": user, "key": uuid4(), "digest": bytes(32)}
    insert = text("""INSERT INTO archive_actions(org_id,user_id,operation,request_id,fingerprint,audiences)
        VALUES(:org,:user,'purge',:key,:digest,CAST(:audiences AS jsonb))""")
    with pytest.raises(DBAPIError), engine.begin() as conn:
        conn.execute(insert, {**params, "audiences": "[]"})
    with engine.begin() as conn:
        conn.execute(insert, {**params, "audiences": "[{}]"})
    with pytest.raises(DBAPIError, match="archive actions"):
        command.downgrade(config, "0085")
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM archive_actions WHERE request_id=:key"), params)
    command.downgrade(config, "0085")


def check_answer_requests(config: Config, org: UUID, user: UUID) -> None:
    command.upgrade(config, "0085")
    check_archive_actions(config, org, user)
    params = {"org": org, "user": user, "key": uuid4()}
    with pytest.raises(DBAPIError), engine.begin() as conn:
        conn.execute(
            text("""INSERT INTO answer_requests(org_id,user_id,request_id,conversation_id,turn_id,started,updated)
           VALUES (:org,:user,:key,gen_random_uuid(),gen_random_uuid(),true,now())"""),
            params,
        )
    with pytest.raises(DBAPIError), engine.begin() as conn:
        conn.execute(
            text("""INSERT INTO answer_requests(org_id,user_id,request_id,lease)
             VALUES (:org,:user,:key,gen_random_uuid())"""),
            params,
        )
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO answer_requests(org_id,user_id,request_id) VALUES (:org,:user,:key)"
            ),
            params,
        )
    with pytest.raises(DBAPIError, match="answer requests"):
        command.downgrade(config, "0084")
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM answer_requests WHERE request_id=:key"), params)
    command.downgrade(config, "0084")


def check_draft_actions(config: Config, org: UUID, user: UUID) -> None:
    command.upgrade(config, "0084")
    check_answer_requests(config, org, user)
    params = {"org": org, "user": user, "key": uuid4()}
    insert = text("""INSERT INTO draft_actions(org_id,user_id,operation,request_id,draft_id,fingerprint)
           VALUES (:org,:user,'edit',:key,:draft,:digest)""")
    with pytest.raises(DBAPIError), engine.begin() as conn:
        conn.execute(insert, {**params, "draft": uuid4(), "digest": bytes(32)})
    with engine.begin() as conn:
        conn.execute(insert, {**params, "draft": None, "digest": None})
    with pytest.raises(DBAPIError, match="draft actions"):
        command.downgrade(config, "0083")
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM draft_actions WHERE request_id=:key"), params)
    command.downgrade(config, "0083")


def check_import_actions(config: Config, org: UUID, user: UUID) -> None:
    command.upgrade(config, "0083")
    check_draft_actions(config, org, user)
    params = {"org": org, "user": user, "key": uuid4()}
    insert = text("""INSERT INTO import_actions(org_id,user_id,operation,request_id,batch_id,fingerprint)
           VALUES (:org,:user,'cancel',:key,:batch,:digest)""")
    with pytest.raises(DBAPIError), engine.begin() as conn:
        conn.execute(insert, {**params, "batch": uuid4(), "digest": bytes(32)})
    with engine.begin() as conn:
        conn.execute(insert, {**params, "batch": None, "digest": None})
    with pytest.raises(DBAPIError, match="import actions"):
        command.downgrade(config, "0082")
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM import_actions WHERE request_id=:key"), params)
    command.downgrade(config, "0082")


def check_library_requests(config: Config, org: UUID, user: UUID) -> None:
    command.upgrade(config, "0081")
    params = {"org": org, "user": user, "key": uuid4()}
    command.upgrade(config, "0082")
    check_import_actions(config, org, user)
    with engine.begin() as conn:
        conn.execute(
            text("""INSERT INTO document_requests(org_id,user_id,operation,request_id)
            VALUES (:org,:user,'review',:key),(:org,:user,'confirm',:key)"""),
            params,
        )
    with pytest.raises(DBAPIError, match="review receipts"):
        command.downgrade(config, "0081")
    with engine.begin() as conn:
        conn.execute(
            text("DELETE FROM document_requests WHERE request_id=:key"), params
        )
    command.downgrade(config, "0081")
    insert = text("""INSERT INTO library_requests(org_id,user_id,operation,request_id,folder_id,fingerprint)
        VALUES (:org,:user,'folder',:key,:folder,sha256('input'))""")
    with pytest.raises(DBAPIError), engine.begin() as conn:
        conn.execute(insert, {**params, "folder": uuid4()})
    with engine.begin() as conn:
        folder = conn.scalar(
            text(
                """INSERT INTO folders(org_id,name) VALUES (:org,'Request fixture') RETURNING id"""
            ),
            params,
        )
        conn.execute(insert, {**params, "folder": folder})
        conn.execute(
            text("DELETE FROM folders WHERE id=:folder AND org_id=:org"),
            {**params, "folder": folder},
        )
        assert (
            conn.scalar(
                text(
                    """SELECT count(*) FROM library_requests WHERE request_id=:key AND fingerprint IS NULL AND folder_id IS NULL"""
                ),
                params,
            )
            == 1
        )
    with pytest.raises(DBAPIError, match="library requests"):
        command.downgrade(config, "0080")
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM library_requests WHERE request_id=:key"), params)
    command.downgrade(config, "0080")


def check_document_requests(config: Config, org: UUID, user: UUID, doc: UUID) -> None:
    command.upgrade(config, "0080")
    check_library_requests(config, org, user)
    params = {"org": org, "user": user, "doc": doc, "key": uuid4()}
    insert = text("""INSERT INTO document_requests(org_id,user_id,operation,request_id,document_id,version,fingerprint)
      VALUES (:org,:user,'restore',:key,:doc,:number,sha256('input'))""")
    with pytest.raises(DBAPIError), engine.begin() as conn:
        conn.execute(insert, {**params, "number": 2})
    with engine.begin() as conn:
        conn.execute(insert, {**params, "number": 1})
    with pytest.raises(DBAPIError, match="document requests"):
        command.downgrade(config, "0079")
    with engine.begin() as conn:
        conn.execute(
            text("DELETE FROM document_requests WHERE request_id=:key"), params
        )
    command.downgrade(config, "0079")


def check_link_counts(config: Config, org: UUID, user: UUID) -> None:
    article, mapping, storage = uuid4(), uuid4(), uuid4()
    link = f"[↗](internal/{uuid4()})"
    data = f"Atlas {link}\n\n`{link}`\n\n{link}".encode()
    record = {
        "org": org,
        "user": user,
        "doc": article,
        "map": mapping,
        "storage": storage,
        "digest": hashlib.sha256(data).digest(),
        "size": len(data),
    }
    fixture = Path(os.environ["FILES_DIR"]) / str(storage)
    with engine.begin() as conn:
        conn.execute(
            text("""INSERT INTO documents(org_id,id,title,latest,published,article)
        VALUES(:org,:doc,'Article',1,1,true),(:org,:map,'Map',1,1,false)"""),
            record,
        )
        conn.execute(
            text("""INSERT INTO versions(org_id,document_id,number,author,format,size,state,profile,storage,sha256)
        VALUES(:org,:doc,1,:user,'md',:size,'ready','fixture',:storage,:digest),
              (:org,:map,1,:user,'ditamap',:size,'ready','fixture',gen_random_uuid(),:digest)"""),
            record,
        )
        conn.execute(
            text("""INSERT INTO dita_files(org_id,document_id,version,batch_id,position,address,members,links)
        VALUES(:org,:map,1,gen_random_uuid(),1,ARRAY['parent','map'],ARRAY[1],jsonb_build_object('1',jsonb_build_array('{}'::jsonb),'2',jsonb_build_array('{}'::jsonb,'{}'::jsonb)))"""),
            record,
        )
    with pytest.raises(RuntimeError, match="private volume"):
        command.upgrade(config, "0079")
    fixture.write_bytes(data.replace(b"Atlas", b"Wrong"))
    with pytest.raises(RuntimeError, match="private volume"):
        command.upgrade(config, "0079")
    fixture.write_bytes(data)
    command.upgrade(config, "0079")
    with engine.begin() as conn:
        assert dict(
            conn.execute(
                text("""SELECT document_id,outgoing_links FROM versions
          WHERE org_id=:org AND document_id IN (:doc,:map)"""),
                record,
            )
            .tuples()
            .all()
        ) == {article: 2, mapping: 3}
    check_document_requests(config, org, user, article)
    command.downgrade(config, "0078")
    with engine.begin() as conn:
        assert (
            conn.scalar(
                text("SELECT count(*) FROM documents WHERE id IN (:doc,:map)"), record
            )
            == 2
        )
        conn.execute(text("DELETE FROM documents WHERE id IN (:doc,:map)"), record)
    fixture.unlink()


def upgrade_originals(org: UUID) -> None:
    config = Config("alembic.ini")
    command.upgrade(config, "0004")
    doc, user, storage = uuid4(), uuid4(), uuid4()
    original = b"Atlas original"
    queued = b"Atlas replacement"
    path = Path(os.environ["FILES_DIR"]) / str(storage)
    keys = {"org": org, "user": user, "doc": doc, "storage": storage}
    with engine.begin() as conn:
        conn.execute(
            text("""INSERT INTO users(id,email,name,password_hash)
                  VALUES(:user,'upgrade@example.com','Upgrade','disabled')"""),
            keys,
        )
        conn.execute(
            text(
                "INSERT INTO memberships(org_id,user_id,role) VALUES(:org,:user,'owner')"
            ),
            keys,
        )
        conn.execute(
            text("""INSERT INTO documents(org_id,id,title,latest,published)
                   VALUES(:org,:doc,'Upgrade',3,1)"""),
            keys,
        )
        conn.execute(
            text("""INSERT INTO versions(org_id,document_id,number,author,format,size,
                          state,profile,storage,pending,error) VALUES
            (:org,:doc,1,:user,'txt',:size,'ready','fixture',:storage,NULL,NULL),
            (:org,:doc,2,:user,'txt',4,'failed',NULL,gen_random_uuid(),NULL,'superseded'),
            (:org,:doc,3,:user,'txt',:length,'pending',NULL,gen_random_uuid(),:raw,NULL)"""),
            {**keys, "size": len(original), "raw": queued, "length": len(queued)},
        )
    with pytest.raises(RuntimeError, match="private volume"):
        command.upgrade(config, "0005")
    path.write_bytes(original)
    command.upgrade(config, "0005")
    command.downgrade(config, "0004")
    command.upgrade(config, "0005")
    keys.update(chat=uuid4(), scoped=uuid4())
    with engine.begin() as conn:
        conn.execute(
            text("""INSERT INTO conversations (org_id,id,user_id)
                            VALUES (:org,:chat,:user)"""),
            keys,
        )
        conn.execute(
            text("""INSERT INTO turns (org_id,conversation_id,question,answer,abstained,citations)
                            VALUES (:org,:chat,'Question','No evidence',true,'{}')"""),
            keys,
        )
    command.upgrade(config, "0006")
    with engine.begin() as conn:
        assert (
            conn.scalar(
                text("""SELECT selected_count FROM conversations c JOIN turns t
           ON (c.org_id,c.id)=(t.org_id,t.conversation_id)
           WHERE c.id=:chat AND t.answer='No evidence'"""),
                keys,
            )
            == 0
        )
        conn.execute(
            text("""INSERT INTO conversations (org_id,id,user_id,selected_count)
                            VALUES (:org,:scoped,:user,1)"""),
            keys,
        )
        conn.execute(
            text("""INSERT INTO conversation_documents (org_id,conversation_id,document_id)
                            VALUES (:org,:scoped,:doc)"""),
            keys,
        )
    with pytest.raises(DBAPIError, match="restricted conversations"):
        command.downgrade(config, "0005")
    command.upgrade(config, "0007")
    with engine.begin() as conn:
        assert (
            conn.scalar(
                text("""SELECT count(*) FROM versions WHERE document_id=:doc
             AND restored_from IS NULL AND passage_count IS NULL AND reused_count IS NULL"""),
                keys,
            )
            == 3
        )
        conn.execute(
            text("""UPDATE versions SET restored_from=1 WHERE
             org_id=:org AND document_id=:doc AND number=3"""),
            keys,
        )
    with pytest.raises(DBAPIError, match="version provenance"):
        command.downgrade(config, "0006")
    command.upgrade(config, "0008")
    with engine.begin() as conn:
        assert conn.scalar(
            text("""SELECT folder_id IS NULL AND cardinality(tags)=0 AND NOT archived
                 AND first_visible=1 FROM documents WHERE id=:doc"""),
            keys,
        )
        assert conn.scalar(
            text("""SELECT folder_id IS NULL AND NOT include_subfolders
                 FROM conversations WHERE id=:scoped"""),
            keys,
        )
    command.downgrade(config, "0007")
    command.upgrade(config, "0008")
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE documents SET tags=ARRAY['demo'] WHERE id=:doc"), keys
        )
    with pytest.raises(DBAPIError, match="library restrictions"):
        command.downgrade(config, "0007")
    with engine.begin() as conn:
        conn.execute(
            text("""INSERT INTO passages(org_id,document_id,version,position,body,embedding)
             VALUES (:org,:doc,1,0,'legacy','[1]')"""),
            keys,
        )
    command.upgrade(config, "0009")
    with engine.begin() as conn:
        assert conn.scalar(
            text("SELECT location IS NULL FROM passages WHERE document_id=:doc"), keys
        )
    command.downgrade(config, "0008")
    command.upgrade(config, "0009")
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE versions SET format='ods' WHERE document_id=:doc AND number=3"
            ),
            keys,
        )
    with pytest.raises(DBAPIError, match="structured sources"):
        command.downgrade(config, "0008")
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE versions SET format='txt' WHERE document_id=:doc AND number=3"
            ),
            keys,
        )
    command.upgrade(config, "0010")
    with engine.begin() as conn:
        assert conn.scalar(
            text("SELECT capture_settings='{}' FROM organizations WHERE id=:org"), keys
        )
        assert not conn.scalar(
            text("SELECT 1 FROM versions WHERE working_copy IS NOT NULL OR revision<>0")
        )
    command.downgrade(config, "0009")
    command.upgrade(config, "0010")
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE organizations SET capture_settings=jsonb_build_object('enabled',false) WHERE id=:org"
            ),
            keys,
        )
    with pytest.raises(DBAPIError, match="OCR reviews"):
        command.downgrade(config, "0009")
    command.upgrade(config, "0011")
    with engine.begin() as conn:
        assert conn.scalar(
            text(
                "SELECT identifiers=ARRAY[]::text[] AND body='legacy' FROM passages WHERE document_id=:doc"
            ),
            keys,
        )
        assert not conn.scalar(text("SELECT 1 FROM search_checks"))
    command.downgrade(config, "0010")
    command.upgrade(config, "0011")
    with engine.begin() as conn:
        conn.execute(
            text("""INSERT INTO search_checks(org_id,user_id,passage_id,question)
         SELECT org_id,:user,id,'Legacy?' FROM passages WHERE document_id=:doc"""),
            keys,
        )
    with pytest.raises(DBAPIError, match="retrieval checks"):
        command.downgrade(config, "0010")
    command.upgrade(config, "0012")
    with engine.begin() as conn:
        assert (
            conn.scalar(
                text("SELECT import_limits FROM organizations WHERE id=:org"), keys
            )
            == {}
        )
        assert not conn.scalar(text("SELECT 1 FROM import_batches"))
    command.downgrade(config, "0011")
    command.upgrade(config, "0012")
    with engine.begin() as conn:
        conn.execute(
            text(
                """UPDATE organizations SET import_limits='{"batch_files": 20}' WHERE id=:org"""
            ),
            keys,
        )
    with pytest.raises(DBAPIError, match="import receipts"):
        command.downgrade(config, "0011")
    command.upgrade(config, "0013")
    with engine.begin() as conn:
        assert not conn.scalar(
            text("SELECT article FROM documents WHERE id=:doc"), keys
        )
        assert not conn.scalar(text("SELECT 1 FROM article_drafts"))
    command.downgrade(config, "0012")
    command.upgrade(config, "0013")
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO article_drafts(org_id,user_id,title) VALUES (:org,:user,'Atlas')"
            ),
            keys,
        )
    with pytest.raises(DBAPIError, match="articles and drafts"):
        command.downgrade(config, "0012")
    command.upgrade(config, "0014")
    with engine.begin() as conn:
        assert (
            conn.scalar(
                text(
                    "SELECT policy_revision FROM documents WHERE id=:doc AND num_nonnulls(steward,review_at,expires_at,reviewed_at)=0"
                ),
                keys,
            )
            == 1
        )
    command.downgrade(config, "0013")
    command.upgrade(config, "0014")
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE documents SET steward=:user,review_at=now(),expires_at=now()+interval '1 month' WHERE id=:doc"
            ),
            keys,
        )
    with pytest.raises(DBAPIError, match="document deadlines"):
        command.downgrade(config, "0013")
    command.upgrade(config, "0015")
    with engine.begin() as conn:
        assert not conn.scalar(
            text(
                "SELECT 1 FROM versions WHERE runs IS NOT NULL OR phase IS NOT NULL OR quality IS NOT NULL OR timings<>'{}'::jsonb"
            )
        )
        assert not conn.scalar(text("SELECT 1 FROM file_purges WHERE failures<>0"))
    command.downgrade(config, "0014")
    command.upgrade(config, "0015")
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE documents SET title='Équipe REF-4200' WHERE id=:doc"), keys
        )
        conn.execute(
            text(
                "UPDATE passages SET section='Échéance DOC-4201' WHERE document_id=:doc"
            ),
            keys,
        )
        previous = conn.execute(
            text(
                "SELECT id,embedding::text FROM passages WHERE document_id=:doc ORDER BY id"
            ),
            keys,
        ).all()
        assert previous
    command.upgrade(config, "0016")
    with engine.begin() as conn:
        assert conn.scalar(
            text(
                "SELECT title_words @@ to_tsquery('simple','equipe') AND 'ref-4200'=ANY(title_ids) FROM documents WHERE id=:doc"
            ),
            keys,
        )
        assert conn.scalar(
            text(
                "SELECT words @@ to_tsquery('simple','echeance') AND 'doc-4201'=ANY(identifiers) FROM passages WHERE document_id=:doc"
            ),
            keys,
        )
    command.downgrade(config, "0015")
    with engine.begin() as conn:
        assert not conn.scalar(
            text(
                "SELECT 'doc-4201'=ANY(identifiers) FROM passages WHERE document_id=:doc"
            ),
            keys,
        )
        assert (
            previous
            == conn.execute(
                text(
                    "SELECT id,embedding::text FROM passages WHERE document_id=:doc ORDER BY id"
                ),
                keys,
            ).all()
        )
    command.upgrade(config, "0016")
    command.upgrade(config, "0017")
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE versions SET format='xls' WHERE document_id=:doc AND number=2"
            ),
            keys,
        )
    with pytest.raises(DBAPIError, match="XLS files remain"):
        command.downgrade(config, "0016")
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE versions SET format='txt' WHERE document_id=:doc AND number=2"
            ),
            keys,
        )
    command.downgrade(config, "0016")
    command.upgrade(config, "0017")
    command.upgrade(config, "0018")
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE versions SET format='msg' WHERE document_id=:doc AND number=2"
            ),
            keys,
        )
    with pytest.raises(DBAPIError, match="extended publications remain"):
        command.downgrade(config, "0017")
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE versions SET format='txt' WHERE document_id=:doc AND number=2"
            ),
            keys,
        )
    command.downgrade(config, "0017")
    command.upgrade(config, "0018")
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE documents SET tags=ARRAY['urgent'] WHERE id=:doc"), keys
        )
        conn.execute(
            text(
                "UPDATE search_checks SET state='miss', checked=now() WHERE org_id=:org"
            ),
            keys,
        )
    command.upgrade(config, "0019")
    with engine.begin() as conn:
        assert conn.scalar(text("SELECT tags FROM documents WHERE id=:doc"), keys) == [
            "urgent"
        ]
        conn.execute(
            text("UPDATE documents SET tags=ARRAY['priority'] WHERE id=:doc"), keys
        )
        assert (
            conn.scalar(text("SELECT state FROM search_checks WHERE org_id=:org"), keys)
            == "pending"
        )
    command.downgrade(config, "0018")
    with engine.begin() as conn:
        assert conn.scalar(text("SELECT tags FROM documents WHERE id=:doc"), keys) == [
            "priority"
        ]
    command.upgrade(config, "0019")
    with TestClient(app) as client:
        response = client.get("/api/v1/health")
        assert response.status_code == 503 and response.json() == {
            "status": "unavailable"
        }
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO folders(org_id,name) VALUES(:org,'Root')"), keys)
    command.upgrade(config, "0020")
    with engine.begin() as conn:
        assert conn.scalar(
            text("""SELECT r.root FROM documents d JOIN folders r
          ON (d.org_id,d.folder_id)=(r.org_id,r.id)
          JOIN folders f ON (f.org_id,f.parent_id)=(r.org_id,r.id)
          WHERE d.id=:doc AND f.name='Root' AND r.audience='o'"""),
            keys,
        )
        conn.execute(
            text("""UPDATE conversations SET folder_id=(SELECT folder_id FROM documents WHERE id=:doc)
             WHERE id=:scoped"""),
            keys,
        )
    with pytest.raises(DBAPIError, match="root restrictions"):
        command.downgrade(config, "0019")
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE conversations SET folder_id=NULL WHERE id=:scoped"), keys
        )
    command.downgrade(config, "0019")
    with engine.begin() as conn:
        assert conn.scalar(
            text("SELECT folder_id IS NULL FROM documents WHERE id=:doc"), keys
        )
        assert conn.scalar(
            text("SELECT parent_id IS NULL FROM folders WHERE org_id=:org"), keys
        )
        conn.execute(
            text("DELETE FROM folders WHERE org_id=:org AND name='Root'"), keys
        )
    command.upgrade(config, "0020")
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 503
    command.upgrade(config, "0021")
    with engine.begin() as conn:
        assert conn.scalar(
            text("SELECT language IS NULL FROM documents WHERE id=:doc"), keys
        )
        conn.execute(text("UPDATE documents SET language='fr' WHERE id=:doc"), keys)
    with pytest.raises(DBAPIError, match="language declarations"):
        command.downgrade(config, "0020")
    with engine.begin() as conn:
        conn.execute(text("UPDATE documents SET language=NULL WHERE id=:doc"), keys)
    command.downgrade(config, "0020")
    command.upgrade(config, "0021")
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 503
    keys.update(batch=uuid4())
    with engine.begin() as conn:
        conn.execute(
            text("""INSERT INTO import_batches(org_id,id,user_id,request_id,fingerprint,source)
                         VALUES(:org,:batch,:user,gen_random_uuid(),sha256('file'),'files')"""),
            keys,
        )
        conn.execute(
            text("""INSERT INTO import_items(org_id,batch_id,position,path,title,size,digest,state)
                         VALUES(:org,:batch,1,'file.txt','file',4,sha256('file'),'waiting')"""),
            keys,
        )
    command.upgrade(config, "0022")
    with engine.begin() as conn:
        conn.execute(
            text(
                """INSERT INTO upload_sessions(org_id,batch_id,position) VALUES(:org,:batch,1)"""
            ),
            keys,
        )
    with pytest.raises(DBAPIError, match="binary uploads"):
        command.downgrade(config, "0021")
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM import_batches WHERE id=:batch"), keys)
        assert not conn.scalar(text("SELECT 1 FROM upload_sessions"))
    command.downgrade(config, "0021")
    command.upgrade(config, "0022")
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 503
    command.upgrade(config, "0023")
    with engine.begin() as conn:
        conn.execute(
            text(
                """UPDATE organizations SET import_limits=jsonb_build_object('file_mib',64) WHERE id=:org"""
            ),
            keys,
        )
    with pytest.raises(DBAPIError, match="private binary versions"):
        command.downgrade(config, "0022")
    with engine.begin() as conn:
        conn.execute(
            text("""UPDATE organizations SET import_limits='{}' WHERE id=:org"""), keys
        )
    command.downgrade(config, "0022")
    command.upgrade(config, "0023")
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 503
    command.upgrade(config, "0024")
    with engine.begin() as conn:
        conn.execute(
            text("""INSERT INTO import_batches(org_id,id,user_id,request_id,source,fingerprint)
                VALUES(:org,:batch,:user,gen_random_uuid(),'files',sha256('file'))"""),
            keys,
        )
        conn.execute(
            text("""INSERT INTO import_confirmations(org_id,batch_id,user_id,request_id,fingerprint)
                VALUES(:org,:batch,:user,gen_random_uuid(),sha256('file'))"""),
            keys,
        )
    with pytest.raises(DBAPIError, match="import confirmations"):
        command.downgrade(config, "0023")
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM import_batches WHERE id=:batch"), keys)
        assert not conn.scalar(text("SELECT 1 FROM import_confirmations"))
    command.downgrade(config, "0023")
    command.upgrade(config, "0024")
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 503
    with engine.begin() as conn:
        conn.execute(
            text("""INSERT INTO import_batches(org_id,id,user_id,request_id,source,fingerprint)
                VALUES(:org,:batch,:user,gen_random_uuid(),'files',sha256('file'))"""),
            keys,
        )
    command.upgrade(config, "0025")
    with engine.begin() as conn:
        assert (
            conn.scalar(
                text("SELECT last_position FROM import_batches WHERE id=:batch"), keys
            )
            == 500
        )
        conn.execute(
            text("""INSERT INTO import_additions(org_id,batch_id,user_id,request_id,fingerprint)
                VALUES(:org,:batch,:user,gen_random_uuid(),sha256('file'))"""),
            keys,
        )
    with pytest.raises(DBAPIError, match="import additions"):
        command.downgrade(config, "0024")
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM import_batches WHERE id=:batch"), keys)
        assert not conn.scalar(text("SELECT 1 FROM import_additions"))
    command.downgrade(config, "0024")
    command.upgrade(config, "0025")
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 503
    command.upgrade(config, "0026")
    with engine.begin() as conn:
        assert not conn.scalar(
            text(
                "SELECT bool_or(extraction_reused) FROM versions WHERE document_id=:doc"
            ),
            keys,
        )
        conn.execute(
            text("""INSERT INTO extraction_checkpoints(org_id,document_id,version,profile,checksum,payload,elapsed_ms)
            VALUES(:org,:doc,3,sha256('profile'),sha256('record'),'record',15)"""),
            keys,
        )
    command.downgrade(config, "0025")
    with engine.begin() as conn:
        assert (
            conn.scalar(
                text(
                    "SELECT pending FROM versions WHERE document_id=:doc AND number=3"
                ),
                keys,
            )
            == queued
        )
    command.upgrade(config, "0026")
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 503
    command.upgrade(config, "0027")
    with engine.begin() as conn:
        assert not conn.scalar(
            text("SELECT 1 FROM versions WHERE embedding_progress IS NOT NULL")
        )
        conn.execute(
            text("""INSERT INTO embedding_batches(org_id,document_id,version,first_window,entries,
             profile,checksum,payload) VALUES(:org,:doc,3,0,1,sha256('input'),sha256('vector'),'12345678')"""),
            keys,
        )
    command.downgrade(config, "0026")
    with engine.begin() as conn:
        assert (
            conn.scalar(
                text(
                    "SELECT pending FROM versions WHERE document_id=:doc AND number=3"
                ),
                keys,
            )
            == queued
        )
    command.upgrade(config, "0027")
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 503
    command.upgrade(config, "0028")
    with engine.begin() as conn:
        assert not conn.scalar(
            text("SELECT 1 FROM passages WHERE block_id IS NOT NULL")
        )
        conn.execute(
            text("""INSERT INTO source_blocks(org_id,document_id,version,id,position,kind,method,
            source_text,normalized,transformations)
            VALUES(:org,:doc,1,gen_random_uuid(),1,'paragraph','native','Source','Source','{}')"""),
            keys,
        )
    with pytest.raises(DBAPIError, match="source blocks"):
        command.downgrade(config, "0027")
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM source_blocks WHERE document_id=:doc"), keys)
    command.downgrade(config, "0027")
    command.upgrade(config, "0028")
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 503
    command.upgrade(config, "0029")
    with engine.begin() as conn:
        assert not conn.scalar(text("SELECT 1 FROM pdf_pages"))
        conn.execute(
            text("""INSERT INTO pdf_pages(org_id,document_id,version,number,total,status,
            scanned,passages,characters,low_confidence,elapsed_ms,profile)
            VALUES(:org,:doc,3,1,1,'blank',false,0,0,false,1,sha256('input'))"""),
            keys,
        )
    with pytest.raises(DBAPIError, match="PDF page reports"):
        command.downgrade(config, "0028")
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM pdf_pages WHERE document_id=:doc"), keys)
    command.downgrade(config, "0028")
    command.upgrade(config, "0029")
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 503
    command.upgrade(config, "0030")
    with engine.begin() as conn:
        conn.execute(
            text("""INSERT INTO pdf_pages(org_id,document_id,version,number,total,status,
            scanned,passages,characters,low_confidence,elapsed_ms,profile,layer_warning)
            VALUES(:org,:doc,3,1,1,'blank',false,0,0,false,1,sha256('input'),'hidden')"""),
            keys,
        )
    with pytest.raises(DBAPIError, match="PDF layer warnings"):
        command.downgrade(config, "0029")
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM pdf_pages WHERE document_id=:doc"), keys)
    command.downgrade(config, "0029")
    command.upgrade(config, "0030")
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 503
    command.upgrade(config, "0031")
    with engine.begin() as conn:
        assert not conn.scalar(text("SELECT 1 FROM ocr_corrections"))
        conn.execute(
            text("""INSERT INTO ocr_corrections(org_id,document_id,version,revision,audience,
            digest,position,page,location,previous_text,revised_text,reason,author_id,author_name)
            SELECT :org,:doc,3,2,'o',sha256,1,1,jsonb_build_object('kind','region'),
            'I5','15','number',:user,'Atlas' FROM versions WHERE document_id=:doc AND number=3"""),
            keys,
        )
    with pytest.raises(DBAPIError, match="OCR correction history"):
        command.downgrade(config, "0030")
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM ocr_corrections WHERE document_id=:doc"), keys)
    command.downgrade(config, "0030")
    command.upgrade(config, "0031")
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 503
    with engine.begin() as conn:
        conn.execute(
            text("""INSERT INTO pdf_pages(org_id,document_id,version,number,total,status,
            scanned,passages,characters,low_confidence,elapsed_ms,profile,layer_warning)
            VALUES(:org,:doc,3,1,1,'blank',false,0,0,false,1,sha256('input'),'hidden')"""),
            keys,
        )
    command.upgrade(config, "0032")
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 503
    command.upgrade(config, "0033")
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 503
    command.upgrade(config, "0034")
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 503
    command.upgrade(config, "0035")
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 503
    command.upgrade(config, "0036")
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 503
    command.upgrade(config, "0037")
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 503
    command.upgrade(config, "0038")
    keys["receipt"] = uuid4()
    with engine.begin() as conn:
        assert not conn.scalar(text("SELECT 1 FROM draft_creations"))
        assert not conn.scalar(
            text("SELECT 1 FROM article_drafts WHERE creation_hash IS NOT NULL")
        )
        with pytest.raises(DBAPIError), conn.begin_nested():
            conn.execute(
                text("""INSERT INTO draft_creations(org_id,user_id,request_id,draft_id)
                VALUES(:org,:user,:receipt,gen_random_uuid())"""),
                keys,
            )
        conn.execute(
            text("""INSERT INTO draft_creations(org_id,user_id,request_id)
            VALUES(:org,:user,:receipt)"""),
            keys,
        )
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 503
    command.upgrade(config, "0039")
    with engine.begin() as conn:
        assert (
            conn.scalar(
                text("SELECT operation FROM draft_creations WHERE request_id=:receipt"),
                keys,
            )
            == "create"
        )
        conn.execute(
            text("""INSERT INTO draft_creations(org_id,user_id,operation,request_id)
            VALUES(:org,:user,'copy',:receipt)"""),
            keys,
        )
        with pytest.raises(DBAPIError), conn.begin_nested():
            conn.execute(
                text("""INSERT INTO draft_creations(org_id,user_id,operation,request_id)
                VALUES(:org,:user,'copy',:receipt)"""),
                keys,
            )
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 503
    command.upgrade(config, "0040")
    with engine.begin() as conn:
        assert not conn.scalar(
            text("SELECT 1 FROM versions WHERE article_layout IS NOT NULL")
        )
        assert (
            conn.scalar(
                text("SELECT count(*) FROM article_drafts WHERE article_layout IS NULL")
            )
            == 1
        )
        with pytest.raises(DBAPIError), conn.begin_nested():
            conn.execute(
                text("UPDATE article_drafts SET article_layout='{}' WHERE org_id=:org"),
                keys,
            )
        conn.execute(
            text("""UPDATE article_drafts SET article_layout=jsonb_build_object(
            'schema_version',1,'blocks',jsonb_build_array(),'checksum',repeat('0',64)) WHERE org_id=:org"""),
            keys,
        )
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 503
    command.upgrade(config, "0041")
    with engine.begin() as conn:
        assert not conn.scalar(
            text("SELECT 1 FROM passages WHERE article_index IS NOT NULL")
        )
        with pytest.raises(DBAPIError), conn.begin_nested():
            conn.execute(text("UPDATE passages SET article_index=-1"))
        conn.execute(
            text("""INSERT INTO source_blocks(org_id,document_id,version,id,position,kind,method,
            source_text,normalized,transformations)
            VALUES(:org,:doc,1,gen_random_uuid(),1,'paragraph','article','legacy','legacy','{}')"""),
            keys,
        )
        conn.execute(
            text("""UPDATE passages p SET block_id=b.id,source_start=0,source_end=6,article_index=0
        FROM source_blocks b WHERE (b.org_id,b.document_id,b.version)=(p.org_id,p.document_id,p.version)
        AND p.document_id=:doc"""),
            keys,
        )
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 503
    command.upgrade(config, "0042")
    with engine.begin() as conn:
        conn.execute(
            text("""INSERT INTO draft_creations(org_id,user_id,operation,request_id)
            VALUES(:org,:user,'markdown',:receipt)"""),
            keys,
        )
        with pytest.raises(DBAPIError), conn.begin_nested():
            conn.execute(
                text("""INSERT INTO draft_creations(org_id,user_id,operation,request_id)
            VALUES(:org,:user,'other',:receipt)"""),
                keys,
            )
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 503
    command.upgrade(config, "0043")
    with engine.begin() as conn:
        assert not conn.scalar(
            text("SELECT 1 FROM versions WHERE submitted_draft IS NOT NULL")
        )
        with pytest.raises(DBAPIError), conn.begin_nested():
            conn.execute(
                text("UPDATE versions SET submitted_revision=1 WHERE document_id=:doc"),
                keys,
            )
        with pytest.raises(DBAPIError), conn.begin_nested():
            conn.execute(
                text("""INSERT INTO article_publications(org_id,user_id,request_id,document_id,version)
             VALUES(:org,:user,:receipt,:doc,9999)"""),
                keys,
            )
        conn.execute(
            text("""INSERT INTO article_publications(org_id,user_id,request_id)
            VALUES(:org,:user,:receipt)"""),
            keys,
        )
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 503
    command.upgrade(config, "0044")
    with engine.begin() as conn:
        assert conn.scalar(
            text("SELECT link_ref<>id FROM documents WHERE id=:doc"), keys
        )
        with pytest.raises(DBAPIError), conn.begin_nested():
            conn.execute(text("UPDATE documents SET link_ref=id WHERE id=:doc"), keys)
        conn.execute(text("UPDATE documents SET article=true WHERE id=:doc"), keys)
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 503
    command.upgrade(config, "0045")
    with engine.begin() as conn:
        assert not conn.scalar(text("SELECT 1 FROM article_reviews"))
        with pytest.raises(DBAPIError), conn.begin_nested():
            conn.execute(
                text("""INSERT INTO article_reviews(org_id,author_id,reviewer_id,draft_id,revision)
             SELECT org_id,user_id,user_id,id,revision FROM article_drafts WHERE org_id=:org"""),
                keys,
            )
        conn.execute(
            text("""INSERT INTO review_actions(org_id,user_id,action,request_id)
            VALUES(:org,:user,'review',:receipt)"""),
            keys,
        )
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 503
    command.upgrade(config, "0046")
    with engine.begin() as conn:
        assert not conn.scalar(text("SELECT 1 FROM article_attachments"))
        assert not conn.scalar(
            text("SELECT 1 FROM article_drafts WHERE attachment_count<>0")
        )
        with pytest.raises(DBAPIError), conn.begin_nested():
            conn.execute(
                text("""INSERT INTO article_attachments(org_id,document_id,version,filename,name_key,size,digest,downloadable)
                VALUES(:org,:doc,1,'Atlas.txt','atlas.txt',1,sha256('a'),false)"""),
                keys,
            )
        conn.execute(
            text("""INSERT INTO attachment_keys(org_id,user_id,action,request_id)
            VALUES(:org,:user,'reserve',:receipt)"""),
            keys,
        )
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 503
    command.upgrade(config, "0047")
    with engine.begin() as conn:
        assert not conn.scalar(
            text(
                "SELECT 1 FROM passages WHERE attachment_id IS NOT NULL OR attachment_position IS NOT NULL"
            )
        )
        with pytest.raises(DBAPIError), conn.begin_nested():
            conn.execute(
                text(
                    "UPDATE passages SET attachment_position=1 WHERE document_id=:doc"
                ),
                keys,
            )
        with pytest.raises(DBAPIError), conn.begin_nested():
            conn.execute(
                text(
                    "UPDATE passages SET article_index=NULL,attachment_id=gen_random_uuid(),attachment_position=1 WHERE document_id=:doc"
                ),
                keys,
            )
        conn.execute(
            text("""INSERT INTO article_attachments(org_id,document_id,version,filename,name_key,size,digest,downloadable,state,preview,checksum)
            VALUES(:org,:doc,1,'Atlas.txt','atlas.txt',6,sha256('legacy'),false,'ready','[]',sha256('[]'))"""),
            keys,
        )
        conn.execute(
            text("""UPDATE passages p SET article_index=NULL,attachment_id=a.id,attachment_position=1
            FROM article_attachments a WHERE (p.org_id,p.document_id,p.version)=(a.org_id,a.document_id,a.version) AND p.document_id=:doc"""),
            keys,
        )
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 503
    command.upgrade(config, "0048")
    with engine.begin() as conn:
        assert not conn.scalar(
            text(
                "SELECT 1 FROM versions WHERE note_revision IS NOT NULL OR change_note IS NOT NULL"
            )
        )
        with pytest.raises(DBAPIError), conn.begin_nested():
            conn.execute(
                text("UPDATE versions SET change_note='Legacy' WHERE document_id=:doc"),
                keys,
            )
        conn.execute(
            text(
                "UPDATE versions SET change_note='Legacy',note_revision=gen_random_uuid() WHERE document_id=:doc"
            ),
            keys,
        )
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 503
    command.upgrade(config, "0049")
    with engine.begin() as conn:
        assert not conn.scalar(text("SELECT 1 FROM versions WHERE preview_only"))
        with (
            pytest.raises(DBAPIError, match="Immutable preview policy"),
            conn.begin_nested(),
        ):
            conn.execute(
                text("UPDATE versions SET preview_only=true WHERE document_id=:doc"),
                keys,
            )
        conn.execute(
            text("""INSERT INTO import_batches(org_id,user_id,request_id,source,fingerprint,preview_only)
                VALUES(:org,:user,gen_random_uuid(),'files',sha256('file'),true)"""),
            keys,
        )
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 503
    command.upgrade(config, "0050")
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 503
    command.upgrade(config, "0051")
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 503
    command.upgrade(config, "0052")
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 503
    command.upgrade(config, "0053")
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 503
    command.upgrade(config, "0054")
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 503
    command.upgrade(config, "0055")
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 503
    command.upgrade(config, "0055a")
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 503
    command.upgrade(config, "0056")
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 503
    command.upgrade(config, "0057")
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 503
    command.upgrade(config, "0058")
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 503
    command.upgrade(config, "0059")
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 503
    command.upgrade(config, "0060")
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 503
    command.upgrade(config, "0061")
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 503
    command.upgrade(config, "0062")
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 503
    command.upgrade(config, "0063")
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 503
    markdown = b"# Atlas\n<!-- MASKED -->\nPublic"
    md = {
        "org": org,
        "doc": uuid4(),
        "user": user,
        "storage": uuid4(),
        "size": len(markdown),
        "digest": hashlib.sha256(markdown).digest(),
    }
    with engine.begin() as conn:
        conn.execute(
            text("""INSERT INTO documents(org_id,id,title,latest,published)
                   VALUES(:org,:doc,'Markdown',1,1)"""),
            md,
        )
        conn.execute(
            text("""INSERT INTO versions(org_id,document_id,number,author,format,size,
                         state,profile,storage,sha256) VALUES
            (:org,:doc,1,:user,'md',:size,'ready','fixture',:storage,:digest)"""),
            md,
        )
    with pytest.raises(RuntimeError, match="private volume"):
        command.upgrade(config, "0064")
    fixture = Path(os.environ["FILES_DIR"]) / str(md["storage"])
    fixture.write_bytes(markdown.replace(b"Atlas", b"Wrong"))
    with pytest.raises(RuntimeError, match="private volume"):
        command.upgrade(config, "0064")
    fixture.write_bytes(markdown)
    command.upgrade(config, "0064")
    with engine.begin() as conn:
        assert conn.scalar(
            text("""SELECT d.published IS NULL AND v.state='failed'
            AND v.error='document_review' AND v.disk_original
            FROM documents d JOIN versions v ON (d.org_id,d.id)=(v.org_id,v.document_id)
            WHERE d.id=:doc"""),
            md,
        )
    with pytest.raises(DBAPIError, match="Markdown"):
        command.downgrade(config, "0063")
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM documents WHERE id=:doc"), md)
    fixture.unlink()
    command.downgrade(config, "0063")
    command.upgrade(config, "0064")
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 503
    page_bytes = b"<h1>Atlas</h1><p hidden>MASKED</p>Public"
    web_doc = {
        "org": org,
        "doc": uuid4(),
        "user": user,
        "storage": uuid4(),
        "size": len(page_bytes),
        "digest": hashlib.sha256(page_bytes).digest(),
    }
    with engine.begin() as conn:
        conn.execute(
            text("""INSERT INTO documents(org_id,id,title,latest,published)
                   VALUES(:org,:doc,'HTML',1,1)"""),
            web_doc,
        )
        conn.execute(
            text("""INSERT INTO versions(org_id,document_id,number,author,format,size,
                         state,profile,storage,sha256) VALUES
            (:org,:doc,1,:user,'html',:size,'ready','fixture',:storage,:digest)"""),
            web_doc,
        )
    with pytest.raises(RuntimeError, match="private volume"):
        command.upgrade(config, "0065")
    fixture = Path(os.environ["FILES_DIR"]) / str(web_doc["storage"])
    fixture.write_bytes(page_bytes.replace(b"Atlas", b"Wrong"))
    with pytest.raises(RuntimeError, match="private volume"):
        command.upgrade(config, "0065")
    fixture.write_bytes(page_bytes)
    command.upgrade(config, "0065")
    with engine.begin() as conn:
        assert conn.scalar(
            text("""SELECT d.published IS NULL AND v.state='failed'
            AND v.error='document_review' AND v.disk_original
            FROM documents d JOIN versions v ON (d.org_id,d.id)=(v.org_id,v.document_id)
            WHERE d.id=:doc"""),
            web_doc,
        )
    with pytest.raises(DBAPIError, match="HTML"):
        command.downgrade(config, "0064")
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM documents WHERE id=:doc"), web_doc)
    fixture.unlink()
    command.downgrade(config, "0064")
    command.upgrade(config, "0065")
    for parent_rev, revision, reason, ext, data in (
        ("0065", "0066", "AsciiDoc", "adoc", b"= Atlas\n\n// MASKED\nPublic"),
        ("0066", "0067", "structured data", "yaml", b"support: Atlas # MASKED\n"),
        ("0067", "0068", "source code files", "py", b"title = 'Atlas' # MASKED\n"),
        (
            "0068",
            "0069",
            "XML files",
            "xml",
            b"<guide><title>Atlas<draft-comment>MASKED</draft-comment></title></guide>",
        ),
        (
            "0069",
            "0070",
            "DITA files",
            "dita",
            b'<topic id="t"><title>Atlas</title><body><p conref="other.dita">MASKED</p></body></topic>',
        ),
    ):
        check_reader_upgrade(config, org, user, parent_rev, revision, reason, ext, data)
    command.upgrade(config, "0071")
    with engine.begin() as conn:
        assert not conn.scalar(text("SELECT count(*) FROM dita_files"))
        conn.execute(
            text("""INSERT INTO dita_files(org_id,document_id,version,batch_id,position,address,members)
            VALUES(:org,:doc,2,gen_random_uuid(),1,ARRAY[repeat('0',64),repeat('1',64)],ARRAY[1])"""),
            keys,
        )
    with pytest.raises(DBAPIError, match="DITA references"):
        command.downgrade(config, "0070")
    with engine.begin() as conn:
        conn.execute(
            text("DELETE FROM dita_files WHERE org_id=:org AND document_id=:doc"), keys
        )
    command.downgrade(config, "0070")
    command.upgrade(config, "0071")
    check_reader_upgrade(
        config,
        org,
        user,
        "0071",
        "0072",
        "EML files",
        "eml",
        b"Subject: Atlas\r\n\r\nDelivery",
    )
    check_reader_upgrade(
        config, org, user, "0072", "0073", "MSG files", "msg", b"Atlas old message"
    )
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 503
    command.upgrade(config, "0074")
    with engine.begin() as conn:
        old_mbox_format = conn.scalar(
            text("SELECT format FROM versions WHERE document_id=:doc AND number=2"),
            keys,
        )
        conn.execute(
            text(
                "UPDATE versions SET format='mbox' WHERE document_id=:doc AND number=2"
            ),
            keys,
        )
    with pytest.raises(DBAPIError, match="MBOX"):
        command.downgrade(config, "0073")
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE versions SET format=:previous WHERE document_id=:doc AND number=2"
            ),
            {**keys, "previous": old_mbox_format},
        )
    command.downgrade(config, "0073")
    command.upgrade(config, "0074")
    command.upgrade(config, "0075")
    with engine.begin() as conn:
        assert not conn.scalar(
            text(
                "SELECT count(*) FROM import_batches WHERE expanded OR archive_format IS NOT NULL"
            )
        )
        trial = conn.execute(
            text("""INSERT INTO import_batches(org_id,user_id,request_id,source,fingerprint,archive_format)
           VALUES(:org,:user,gen_random_uuid(),'files',sha256('container'),'zip') RETURNING id"""),
            keys,
        ).scalar_one()
    command.upgrade(config, "0076")
    command.upgrade(config, "0077")
    command.upgrade(config, "0078")
    check_link_counts(config, org, user)
    receipt = uuid4()
    with engine.begin() as conn:
        assert not conn.scalar(text("SELECT count(*) FROM move_previews"))
        conn.execute(
            text("""INSERT INTO move_confirmations(org_id,user_id,request_id,fingerprint,selection,audiences,summary)
             VALUES(:org,:user,:key,sha256('input'),sha256('selected'),'[]','{}')"""),
            {**keys, "key": receipt},
        )
    with pytest.raises(DBAPIError, match="move confirmations"):
        command.downgrade(config, "0077")
    with engine.begin() as conn:
        conn.execute(
            text("DELETE FROM move_confirmations WHERE request_id=:key"),
            {"key": receipt},
        )
    command.downgrade(config, "0077")
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE import_batches SET archive_format='7z' WHERE id=:id"),
            {"id": trial},
        )
    with pytest.raises(DBAPIError, match="7z archives"):
        command.downgrade(config, "0076")
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE import_batches SET archive_format='tgz' WHERE id=:id"),
            {"id": trial},
        )
    command.downgrade(config, "0076")
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE import_batches SET archive_format='tar.gz' WHERE id=:id"),
            {"id": trial},
        )
    with pytest.raises(DBAPIError, match="tar and gzip archives"):
        command.downgrade(config, "0075")
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE import_batches SET archive_format='zip' WHERE id=:id"),
            {"id": trial},
        )
    command.downgrade(config, "0075")
    with pytest.raises(DBAPIError, match="binary archives"):
        command.downgrade(config, "0074")
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM import_batches WHERE id=:id"), {"id": trial})
    command.downgrade(config, "0074")
    with engine.begin() as conn:
        old_tex_format = conn.scalar(
            text("SELECT format FROM versions WHERE document_id=:doc AND number=2"),
            keys,
        )
        conn.execute(
            text(
                "UPDATE versions SET format='tex' WHERE document_id=:doc AND number=2"
            ),
            keys,
        )
    with pytest.raises(DBAPIError, match="LaTeX"):
        command.downgrade(config, "0062")
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE versions SET format=:previous WHERE document_id=:doc AND number=2"
            ),
            {**keys, "previous": old_tex_format},
        )
    command.downgrade(config, "0062")
    with engine.begin() as conn:
        old_vsdx_format = conn.scalar(
            text("SELECT format FROM versions WHERE document_id=:doc AND number=2"),
            keys,
        )
        conn.execute(
            text(
                "UPDATE versions SET format='vsdx' WHERE document_id=:doc AND number=2"
            ),
            keys,
        )
    with pytest.raises(DBAPIError, match="VSDX"):
        command.downgrade(config, "0061")
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE versions SET format=:previous WHERE document_id=:doc AND number=2"
            ),
            {**keys, "previous": old_vsdx_format},
        )
    command.downgrade(config, "0061")
    with engine.begin() as conn:
        old_drawio_format = conn.scalar(
            text("SELECT format FROM versions WHERE document_id=:doc AND number=2"),
            keys,
        )
        conn.execute(
            text(
                "UPDATE versions SET format='drawio' WHERE document_id=:doc AND number=2"
            ),
            keys,
        )
    with pytest.raises(DBAPIError, match="Draw.io"):
        command.downgrade(config, "0060")
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE versions SET format=:previous WHERE document_id=:doc AND number=2"
            ),
            {**keys, "previous": old_drawio_format},
        )
    command.downgrade(config, "0060")
    with engine.begin() as conn:
        old_svg_format = conn.scalar(
            text("SELECT format FROM versions WHERE document_id=:doc AND number=2"),
            keys,
        )
        conn.execute(
            text(
                "UPDATE versions SET format='svg' WHERE document_id=:doc AND number=2"
            ),
            keys,
        )
    with pytest.raises(DBAPIError, match="SVG"):
        command.downgrade(config, "0059")
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE versions SET format=:previous WHERE document_id=:doc AND number=2"
            ),
            {**keys, "previous": old_svg_format},
        )
    command.downgrade(config, "0059")
    with engine.begin() as conn:
        old_pages_format = conn.scalar(
            text("SELECT format FROM versions WHERE document_id=:doc AND number=2"),
            keys,
        )
        conn.execute(
            text(
                "UPDATE versions SET format='pages' WHERE document_id=:doc AND number=2"
            ),
            keys,
        )
    with pytest.raises(DBAPIError, match="Pages"):
        command.downgrade(config, "0058")
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE versions SET format=:previous WHERE document_id=:doc AND number=2"
            ),
            {**keys, "previous": old_pages_format},
        )
    command.downgrade(config, "0058")
    with engine.begin() as conn:
        old_doc_format = conn.scalar(
            text("SELECT format FROM versions WHERE document_id=:doc AND number=2"),
            keys,
        )
        conn.execute(
            text(
                "UPDATE versions SET format='doc' WHERE document_id=:doc AND number=2"
            ),
            keys,
        )
    with pytest.raises(DBAPIError, match="binary Word"):
        command.downgrade(config, "0057")
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE versions SET format=:previous WHERE document_id=:doc AND number=2"
            ),
            {**keys, "previous": old_doc_format},
        )
    command.downgrade(config, "0057")
    with engine.begin() as conn:
        old_rtf_format = conn.scalar(
            text("SELECT format FROM versions WHERE document_id=:doc AND number=2"),
            keys,
        )
        conn.execute(
            text(
                "UPDATE versions SET format='rtf' WHERE document_id=:doc AND number=2"
            ),
            keys,
        )
    with pytest.raises(DBAPIError, match="RTF"):
        command.downgrade(config, "0056")
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE versions SET format=:previous WHERE document_id=:doc AND number=2"
            ),
            {**keys, "previous": old_rtf_format},
        )
    command.downgrade(config, "0056")
    with engine.begin() as conn:
        old_word_format = conn.scalar(
            text("SELECT format FROM versions WHERE document_id=:doc AND number=2"),
            keys,
        )
        conn.execute(
            text(
                "UPDATE versions SET format='docx' WHERE document_id=:doc AND number=2"
            ),
            keys,
        )
    with pytest.raises(DBAPIError, match="Word or Writer"):
        command.downgrade(config, "0055a")
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE versions SET format=:previous WHERE document_id=:doc AND number=2"
            ),
            {**keys, "previous": old_word_format},
        )
    command.downgrade(config, "0055a")
    with engine.begin() as conn:
        old = conn.execute(
            text("""SELECT format,restored_from FROM versions
                WHERE document_id=:doc AND number=2"""),
            keys,
        ).one()
        conn.execute(
            text("""UPDATE versions SET format='pptx',restored_from=1,
            review_copy_id=gen_random_uuid(),copy_actor=:user,copy_request=gen_random_uuid(),
            copy_audience='test' WHERE document_id=:doc AND number=2"""),
            keys,
        )
    with pytest.raises(DBAPIError, match="Office review copies"):
        command.downgrade(config, "0055")
    with engine.begin() as conn:
        conn.execute(
            text("""UPDATE versions SET format=:previous,restored_from=:source,
            review_copy_id=NULL,copy_actor=NULL,copy_request=NULL,copy_audience=NULL
            WHERE document_id=:doc AND number=2"""),
            {**keys, "previous": old.format, "source": old.restored_from},
        )
    command.downgrade(config, "0055")
    with engine.begin() as conn:
        old_format = conn.scalar(
            text("SELECT format FROM versions WHERE document_id=:doc AND number=2"),
            keys,
        )
        conn.execute(
            text(
                "UPDATE versions SET format='heic' WHERE document_id=:doc AND number=2"
            ),
            keys,
        )
    with pytest.raises(DBAPIError, match="GIF or HEIF"):
        command.downgrade(config, "0054")
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE versions SET format=:previous WHERE document_id=:doc AND number=2"
            ),
            {**keys, "previous": old_format},
        )
    command.downgrade(config, "0054")
    with engine.begin() as conn:
        old_format = conn.scalar(
            text("SELECT format FROM versions WHERE document_id=:doc AND number=2"),
            keys,
        )
        conn.execute(
            text(
                "UPDATE versions SET format='key' WHERE document_id=:doc AND number=2"
            ),
            keys,
        )
    with pytest.raises(DBAPIError, match="Keynote"):
        command.downgrade(config, "0053")
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE versions SET format=:previous WHERE document_id=:doc AND number=2"
            ),
            {**keys, "previous": old_format},
        )
    command.downgrade(config, "0053")
    with engine.begin() as conn:
        old_format = conn.scalar(
            text("SELECT format FROM versions WHERE document_id=:doc AND number=2"),
            keys,
        )
        conn.execute(
            text(
                "UPDATE versions SET format='ppt' WHERE document_id=:doc AND number=2"
            ),
            keys,
        )
    with pytest.raises(DBAPIError, match="binary PowerPoint"):
        command.downgrade(config, "0052")
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE versions SET format=:previous WHERE document_id=:doc AND number=2"
            ),
            {**keys, "previous": old_format},
        )
    command.downgrade(config, "0052")
    with engine.begin() as conn:
        old_format = conn.scalar(
            text("SELECT format FROM versions WHERE document_id=:doc AND number=2"),
            keys,
        )
        conn.execute(
            text(
                "UPDATE versions SET format='odp' WHERE document_id=:doc AND number=2"
            ),
            keys,
        )
    with pytest.raises(DBAPIError, match="presentation data"):
        command.downgrade(config, "0051")
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE versions SET format=:previous WHERE document_id=:doc AND number=2"
            ),
            {**keys, "previous": old_format},
        )
    command.downgrade(config, "0051")
    with engine.begin() as conn:
        old_format = conn.scalar(
            text("SELECT format FROM versions WHERE document_id=:doc AND number=2"),
            keys,
        )
        assert old_format and old_format != "numbers"
        conn.execute(
            text(
                "UPDATE versions SET format='numbers' WHERE document_id=:doc AND number=2"
            ),
            keys,
        )
    with pytest.raises(DBAPIError, match="Numbers tables"):
        command.downgrade(config, "0050")
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE versions SET format=:previous WHERE document_id=:doc AND number=2"
            ),
            {**keys, "previous": old_format},
        )
    command.downgrade(config, "0050")
    with engine.begin() as conn:
        old_format = conn.scalar(
            text("SELECT format FROM versions WHERE document_id=:doc AND number=2"),
            keys,
        )
        assert old_format and old_format != "xlsb"
        conn.execute(
            text(
                "UPDATE versions SET format='xlsb' WHERE document_id=:doc AND number=2"
            ),
            keys,
        )
    with pytest.raises(DBAPIError, match="binary workbooks"):
        command.downgrade(config, "0049")
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE versions SET format=:previous WHERE document_id=:doc AND number=2"
            ),
            {**keys, "previous": old_format},
        )
    command.downgrade(config, "0049")
    with pytest.raises(DBAPIError, match="preview restrictions"):
        command.downgrade(config, "0048")
    with engine.begin() as conn:
        conn.execute(
            text("DELETE FROM import_batches WHERE org_id=:org AND preview_only"), keys
        )
    command.downgrade(config, "0048")
    with pytest.raises(DBAPIError, match="version notes"):
        command.downgrade(config, "0047")
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE versions SET change_note=NULL,note_revision=NULL WHERE document_id=:doc"
            ),
            keys,
        )
    command.downgrade(config, "0047")
    with pytest.raises(DBAPIError, match="attachment anchors"):
        command.downgrade(config, "0046")
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE passages SET attachment_position=NULL,attachment_id=NULL,article_index=0 WHERE document_id=:doc"
            ),
            keys,
        )
        conn.execute(
            text("DELETE FROM article_attachments WHERE document_id=:doc"), keys
        )
    command.downgrade(config, "0046")
    with pytest.raises(DBAPIError, match="article attachments"):
        command.downgrade(config, "0045")
    with engine.begin() as conn:
        conn.execute(
            text(
                "DELETE FROM attachment_keys WHERE org_id=:org AND request_id=:receipt"
            ),
            keys,
        )
    command.downgrade(config, "0045")
    with pytest.raises(DBAPIError, match="private reviews"):
        command.downgrade(config, "0044")
    with engine.begin() as conn:
        conn.execute(
            text(
                "DELETE FROM review_actions WHERE org_id=:org AND request_id=:receipt"
            ),
            keys,
        )
    command.downgrade(config, "0044")
    with pytest.raises(DBAPIError, match="document link references"):
        command.downgrade(config, "0043")
    with engine.begin() as conn:
        conn.execute(text("UPDATE documents SET article=false WHERE id=:doc"), keys)
    command.downgrade(config, "0043")
    with pytest.raises(DBAPIError, match="article publication receipts"):
        command.downgrade(config, "0042")
    with engine.begin() as conn:
        conn.execute(
            text(
                "DELETE FROM article_publications WHERE org_id=:org AND request_id=:receipt"
            ),
            keys,
        )
    command.downgrade(config, "0042")
    with pytest.raises(DBAPIError, match="Markdown import receipts"):
        command.downgrade(config, "0041")
    with engine.begin() as conn:
        conn.execute(
            text(
                "DELETE FROM draft_creations WHERE org_id=:org AND operation='markdown'"
            ),
            keys,
        )
    command.downgrade(config, "0041")
    with pytest.raises(DBAPIError, match="article citation targets"):
        command.downgrade(config, "0040")
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE passages SET block_id=NULL,source_start=NULL,source_end=NULL,article_index=NULL WHERE document_id=:doc"
            ),
            keys,
        )
        conn.execute(text("DELETE FROM source_blocks WHERE document_id=:doc"), keys)
    command.downgrade(config, "0040")
    with pytest.raises(DBAPIError, match="article block identities"):
        command.downgrade(config, "0039")
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE article_drafts SET article_layout=NULL WHERE org_id=:org"),
            keys,
        )
    command.downgrade(config, "0039")
    with pytest.raises(DBAPIError, match="draft copy receipts"):
        command.downgrade(config, "0038")
    with engine.begin() as conn:
        conn.execute(
            text(
                "DELETE FROM draft_creations WHERE org_id=:org AND request_id=:receipt AND operation='copy'"
            ),
            keys,
        )
    command.downgrade(config, "0038")
    with pytest.raises(DBAPIError, match="draft creation receipts"):
        command.downgrade(config, "0037")
    with engine.begin() as conn:
        conn.execute(
            text(
                "DELETE FROM draft_creations WHERE org_id=:org AND request_id=:receipt"
            ),
            keys,
        )
    command.downgrade(config, "0037")
    with engine.begin() as conn:
        with pytest.raises(DBAPIError), conn.begin_nested():
            conn.execute(
                text(
                    """UPDATE versions SET revision=1,working_copy='[]' WHERE document_id=:doc AND number=3"""
                ),
                keys,
            )
        conn.execute(
            text("""UPDATE versions SET state='review',format='pdf',revision=1,working_copy='[]'
                WHERE document_id=:doc AND number=3"""),
            keys,
        )
        with pytest.raises(DBAPIError), conn.begin_nested():
            conn.execute(
                text(
                    """UPDATE versions SET state='pending',reviewer=author WHERE document_id=:doc AND number=3"""
                ),
                keys,
            )
    with pytest.raises(DBAPIError, match="unread reviews"):
        command.downgrade(config, "0036")
    with engine.begin() as conn:
        conn.execute(
            text("""UPDATE versions SET state='pending',format='txt',revision=0,working_copy=NULL
            WHERE document_id=:doc AND number=3"""),
            keys,
        )
    command.downgrade(config, "0036")
    with engine.begin() as conn:
        assert not conn.scalar(
            text("SELECT 1 FROM versions WHERE review_copy_id IS NOT NULL")
        )
        with pytest.raises(DBAPIError), conn.begin_nested():
            conn.execute(
                text("""UPDATE versions SET review_copy_id=gen_random_uuid()
                WHERE document_id=:doc AND number=3"""),
                keys,
            )
        conn.execute(
            text("""UPDATE versions SET review_copy_id=gen_random_uuid(),copy_actor=author,
            copy_request=gen_random_uuid(),copy_audience='scope',format='pdf',restored_from=2
            WHERE document_id=:doc AND number=3"""),
            keys,
        )
    with pytest.raises(DBAPIError, match="transcription reviews"):
        command.downgrade(config, "0035")
    with engine.begin() as conn:
        conn.execute(
            text("""UPDATE versions SET review_copy_id=NULL,copy_actor=NULL,
            copy_request=NULL,copy_audience=NULL,format='txt',restored_from=NULL
            WHERE document_id=:doc AND number=3"""),
            keys,
        )
    command.downgrade(config, "0035")
    with engine.begin() as conn:
        assert not conn.scalar(text("SELECT 1 FROM ocr_runs"))
        conn.execute(
            text("""INSERT INTO ocr_runs(org_id,document_id,version,audience,digest,actor,request_id,
              revision,total,pages,mode,language,policy,state)
            SELECT org_id,document_id,number,'scope',sha256,author,gen_random_uuid(),
              1,1,'{1}','auto','fr','{}','expired' FROM versions WHERE document_id=:doc AND number=3"""),
            keys,
        )
    with pytest.raises(DBAPIError, match="OCR decisions"):
        command.downgrade(config, "0034")
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM ocr_runs WHERE document_id=:doc"), keys)
    command.downgrade(config, "0034")
    with engine.begin() as conn:
        assert conn.scalar(
            text(
                "SELECT bool_and(automatic_language IS NULL AND cardinality(recognized_languages)=0) FROM extraction_pages"
            )
        )
        conn.execute(
            text(
                """UPDATE organizations SET capture_settings=capture_settings||jsonb_build_object('automatic_language',true) WHERE id=:org"""
            ),
            keys,
        )
    with pytest.raises(DBAPIError, match="automatic OCR"):
        command.downgrade(config, "0033")
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE organizations SET capture_settings=capture_settings-'automatic_language' WHERE id=:org"
            ),
            keys,
        )
    command.downgrade(config, "0033")
    with engine.begin() as conn:
        assert conn.scalar(text("SELECT bool_and(excluded_pages='{}') FROM versions"))
        for pages in ([2, 1], [0], [1, 1], [301], [None]):
            with pytest.raises(DBAPIError), conn.begin_nested():
                conn.execute(
                    text(
                        "UPDATE versions SET excluded_pages=:pages WHERE document_id=:doc AND number=3"
                    ),
                    {**keys, "pages": pages},
                )
        conn.execute(
            text(
                "UPDATE versions SET excluded_pages='{1}' WHERE document_id=:doc AND number=3"
            ),
            keys,
        )
    with pytest.raises(DBAPIError, match="excluded pages"):
        command.downgrade(config, "0032")
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE versions SET excluded_pages='{}' WHERE document_id=:doc AND number=3"
            ),
            keys,
        )
    command.downgrade(config, "0032")
    with engine.begin() as conn:
        assert (
            conn.scalar(
                text(
                    "SELECT layer_warning FROM extraction_pages WHERE document_id=:doc"
                ),
                keys,
            )
            == "hidden"
        )
    with pytest.raises(DBAPIError, match="image page reports"):
        command.downgrade(config, "0031")
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM extraction_pages WHERE document_id=:doc"), keys)
    command.downgrade(config, "0031")
    with engine.begin() as conn:
        assert not conn.scalar(text("SELECT 1 FROM pdf_pages"))
    command.upgrade(config, "head")
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 200
    with engine.begin() as conn:
        assert conn.scalar(text("SELECT 1 FROM search_checks WHERE org_id=:org"), keys)
        digests = conn.scalars(
            text("SELECT sha256 FROM versions WHERE document_id=:doc ORDER BY number"),
            keys,
        ).all()
        assert digests == [
            hashlib.sha256(original).digest(),
            None,
            hashlib.sha256(queued).digest(),
        ]
        assert (
            conn.scalar(text("SELECT published FROM documents WHERE id=:doc"), keys)
            == 1
        )
        assert path.read_bytes() == original
        conn.execute(text("DELETE FROM documents WHERE id=:doc"), keys)
        assert not conn.scalar(
            text("SELECT 1 FROM conversations WHERE id=:scoped"), keys
        )
        assert not conn.scalar(
            text("SELECT 1 FROM search_checks WHERE org_id=:org"), keys
        )
        conn.execute(text("DELETE FROM conversations WHERE id=:chat"), keys)
        conn.execute(text("DELETE FROM memberships WHERE user_id=:user"), keys)
        conn.execute(text("DELETE FROM users WHERE id=:user"), keys)
    path.unlink()
    print("0004 originals, queued bytes, superseded jobs and rollback verified.")


def verify_target() -> None:
    assert os.environ["DB_HOST"] == "127.0.0.1"
    if os.environ["DB_PORT"] == "55484":
        assert os.environ["BASE_URL"] == "http://127.0.0.1:18521"
        assert os.environ["ENVIRONMENT"] == "local"
        with engine.connect() as conn:
            identifier = conn.scalar(
                text("SELECT system_identifier FROM pg_control_system()")
            )
            assert identifier and str(identifier) == os.environ["INCIDENT_DB_SYSTEM_ID"]
        return
    assert os.environ["DB_PORT"] == "55483"


def upgrade() -> None:
    verify_target()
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
    upgrade_originals(org)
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
