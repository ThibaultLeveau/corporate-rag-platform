"""Private import history and live collisions, both confined to the exact audience."""

from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from service import diagnostics, folders, quotas
from service.blocks import INLINE_SIZE, LARGE_FORMATS
from service.errors import Problem
from service.formats import available_archives
from service.manifest import (
    FORMATS,
    BatchDetails,
    BatchInfo,
    ImportFilter,
    ImportItem,
    ImportPage,
    excluded,
)
from service.schemas import Scope, can_retry
from service.visibility import AUDIENCE, CURRENT, EDITABLE, Visibility

# Filter before counting. A transferred item is also purged by the migration
# trigger so that moving it back cannot resurrect an obsolete receipt.
VISIBLE_BATCHES = (
    """WITH RECURSIVE batches AS (
    SELECT d.*,
     CASE WHEN d.team_id IS NOT NULL THEN 't'||d.team_id::text
          WHEN d.branch_id IS NOT NULL THEN 'b'||d.branch_id::text ELSE 'o' END AS audience
    FROM import_batches d WHERE """
    + AUDIENCE
    + " AND "
    + EDITABLE
    + """ AND d.user_id=:user AND d.created>=now()-interval '30 days'
    AND (CAST(:batch AS uuid) IS NULL OR d.id=:batch)
    AND (d.folder_id IS NULL OR EXISTS (SELECT FROM folders f WHERE
        (f.org_id,f.id)=(d.org_id,d.folder_id) AND f.archive_root IS NULL
        AND (f.branch_id,f.team_id) IS NOT DISTINCT FROM (d.branch_id,d.team_id)))
), items AS (
    SELECT b.org_id,b.id AS batch_id,b.audience,b.folder_id,i.position,i.path,i.title,i.size,
       (b.archive_format IS NOT NULL AND NOT b.expanded) AS container,
       i.digest,i.document_id,i.version,i.admission,i.submission,
       CASE WHEN i.state='waiting' AND b.created>=now()-interval '24 hours' THEN u.id END AS upload_id,
       CASE WHEN i.state IN ('sent','staged') THEN i.size
            WHEN u.id IS NOT NULL AND b.created>=now()-interval '24 hours'
            THEN (SELECT coalesce(sum(p.size),0) FROM upload_parts p WHERE (p.org_id,p.upload_id)=(u.org_id,u.id))
            ELSE 0 END AS received_bytes,
       CASE WHEN i.state IN ('waiting','staged') AND b.created<now()-interval '24 hours' THEN 'skipped'
            WHEN i.state='waiting' AND u.verified THEN 'staged'
            WHEN i.state<>'sent' THEN i.state
            WHEN d.latest<>i.version THEN 'superseded'
            WHEN v.state='failed' AND v.error='import_cancelled' THEN 'skipped' ELSE v.state END AS state,
       CASE WHEN d.latest=i.version THEN v.error ELSE i.error END AS error
    FROM batches b JOIN import_items i ON (i.org_id,i.batch_id)=(b.org_id,b.id)
    LEFT JOIN upload_sessions u ON (u.org_id,u.batch_id,u.position)=(i.org_id,i.batch_id,i.position)
    LEFT JOIN documents d ON (d.org_id,d.id)=(i.org_id,i.document_id)
    LEFT JOIN versions v ON (v.org_id,v.document_id,v.number)=(i.org_id,i.document_id,i.version)
    WHERE i.document_id IS NULL OR (d.audience=b.audience AND NOT d.archived AND i.version>=d.first_visible AND """
    + CURRENT
    + """)
)"""
)

SUMMARY = (
    VISIBLE_BATCHES
    + """, totals AS (
    SELECT b.id,b.created,b.source,b.archive_format,b.expanded,b.branch_id,b.team_id,b.folder_id,b.preview_only,
      (array_agg(i.path ORDER BY i.position))[1] AS first_path,
      count(*) AS total,
      count(*) FILTER(WHERE i.state IN ('waiting','staged')) AS remaining,
      count(*) FILTER(WHERE i.state IN ('pending','indexing')) AS processing,
      count(*) FILTER(WHERE i.state='ready') AS ready,
      count(*) FILTER(WHERE i.state='review') AS review,
      count(*) FILTER(WHERE i.state IN ('failed','rejected')) AS failed,
      count(*) FILTER(WHERE i.state IN ('skipped','superseded')) AS skipped
    FROM batches b JOIN items i ON i.batch_id=b.id
    GROUP BY b.id,b.created,b.source,b.archive_format,b.expanded,b.branch_id,b.team_id,b.folder_id,b.preview_only
), reports AS (
    SELECT *,CASE WHEN remaining>0 THEN 'receiving' WHEN processing>0 THEN 'processing'
                  WHEN review+failed>0 THEN 'attention' ELSE 'completed' END AS status FROM totals
)"""
)

# Walk an existing relative path without creating empty folders at preview time.
# Until every component is resolved no existing document is a match.
DETAILS = (
    VISIBLE_BATCHES
    + """, paths(position,components,depth,parent_id,audience) AS (
    SELECT i.position,string_to_array(i.path,'/'),0,i.folder_id,i.audience
    FROM items i WHERE NOT i.container AND i.state IN ('waiting','staged') AND (CAST(:position AS integer) IS NULL OR i.position=:position)
    UNION ALL
    SELECT p.position,p.components,p.depth+1,f.id,p.audience FROM paths p JOIN folders f
      ON f.org_id=:org AND f.audience=p.audience AND f.archive_root IS NULL
       AND f.parent_id IS NOT DISTINCT FROM p.parent_id AND lower(f.name)=lower(p.components[p.depth+1])
      WHERE p.depth<cardinality(p.components)-1
)
SELECT run.phase, run.timings, run.quality,
   (i.state IN ('pending','indexing') AND run.author=:user) AS cancellable,
   i.position,i.path,i.title,i.size,i.upload_id,i.received_bytes,encode(i.digest,'hex') AS sha256,i.state,i.error,i.document_id,i.version,
   CASE WHEN m.identical THEN 'duplicate' WHEN m.names>1 THEN 'ambiguous'
        WHEN m.id IS NOT NULL THEN 'title' WHEN earlier.path IS NOT NULL THEN 'batch' END AS collision,
   m.id AS existing_document,m.latest AS existing_version,m.title AS existing_title,
   coalesce(NOT m.article AND ((m.names=1 AND m.same_title) OR (m.identical AND m.names=0)) AND m.state IN ('ready','failed'),false) AS replaceable,
   coalesce(m.identical OR earlier.identical,false) AS identical,
   p.parent_id AS target_folder, m.policy_revision AS target_revision,
   earlier.path AS related_path
FROM items i
LEFT JOIN versions run ON (run.org_id,run.document_id,run.number)=(i.org_id,i.document_id,i.version)
LEFT JOIN paths p ON p.position=i.position AND p.depth=cardinality(p.components)-1
LEFT JOIN LATERAL (
   SELECT d.id,d.title,d.latest,v.state,d.article,d.policy_revision,
       (v.sha256=i.digest AND v.state<>'failed' OR pub.sha256=i.digest) IS TRUE AS identical,
       lower(d.title)=lower(i.title) AS same_title,
       count(*) FILTER(WHERE lower(d.title)=lower(i.title)) OVER() AS names
   FROM documents d JOIN versions v ON (v.org_id,v.document_id,v.number)=(d.org_id,d.id,d.latest)
   LEFT JOIN versions pub ON (pub.org_id,pub.document_id,pub.number)=(d.org_id,d.id,d.published)
   WHERE d.org_id=:org AND d.audience=p.audience AND d.folder_id IS NOT DISTINCT FROM p.parent_id AND NOT d.archived
     AND """
    + CURRENT
    + """
     AND (lower(d.title)=lower(i.title) OR (v.sha256=i.digest AND v.state<>'failed') OR pub.sha256=i.digest)
   ORDER BY same_title DESC,identical DESC,d.id LIMIT 1
) m ON true
LEFT JOIN LATERAL (
   SELECT e.path,e.digest=i.digest AS identical FROM items e WHERE e.position<i.position
   AND (e.digest=i.digest OR lower(e.title)=lower(i.title))
   AND lower(left(e.path,length(e.path)-length(split_part(e.path,'/',-1))))
       =lower(left(i.path,length(i.path)-length(split_part(i.path,'/',-1))))
   AND i.state IN ('waiting','staged') AND e.state NOT IN ('rejected','skipped','superseded','failed')
   ORDER BY identical DESC,e.position LIMIT 1
) earlier ON true
WHERE CAST(:position AS integer) IS NULL OR i.position=:position ORDER BY i.position"""
)


def listing(
    db: Session,
    rights: Visibility,
    offset: int,
    limit: int,
    status: ImportFilter | None,
) -> ImportPage:
    policy = quotas.limits(db, rights.org)
    params = {
        **rights.filter(db, Scope()),
        "batch": None,
        "status": status,
        "limit": limit,
        "offset": offset,
    }
    source = (
        SUMMARY
        + """ SELECT * FROM reports WHERE CAST(:status AS text) IS NULL OR status=:status"""
    )
    total = db.scalar(text("SELECT count(*) FROM (" + source + ") AS selected"), params)
    rows = db.execute(
        text(source + " ORDER BY created DESC,id LIMIT :limit OFFSET :offset"), params
    ).mappings()
    return ImportPage(
        formats=sorted(FORMATS),
        archives=available_archives(),
        archive_mib=min(policy.file_mib, policy.batch_mib),
        large_formats=sorted(LARGE_FORMATS),
        inline_mib=min(policy.file_mib, INLINE_SIZE // quotas.MIB),
        items=[BatchInfo.model_validate(r) for r in rows],
        total=total,
        limits=quotas.BatchLimits(
            batch_files=policy.batch_files,
            batch_mib=policy.batch_mib,
            file_mib=policy.file_mib,
        ),
    )


def summary(db: Session, rights: Visibility, batch: UUID) -> BatchInfo:
    params = {**rights.filter(db, Scope()), "batch": batch}
    # Serialize reads and submissions with the retention worker. It skips
    # busy batches instead of reclaiming ZIP bytes halfway through a PUT.
    db.execute(
        text(
            """SELECT id FROM import_batches WHERE org_id=:org AND user_id=:user AND id=:batch FOR UPDATE"""
        ),
        params,
    )
    result = (
        db.execute(text(SUMMARY + " SELECT * FROM reports"), params)
        .mappings()
        .one_or_none()
    )
    if not result:
        raise Problem()
    info = BatchInfo.model_validate(result)
    folders.destination(db, rights, info, info.folder_id)
    return info


def items(
    db: Session, rights: Visibility, batch: UUID, position: int | None = None
) -> list[ImportItem]:
    params = {**rights.filter(db, Scope()), "batch": batch, "position": position}
    values: list[ImportItem] = []
    for row in db.execute(text(DETAILS), params).mappings():
        fields = dict(row)
        phase, timings, quality = (
            fields.pop(name) for name in ("phase", "timings", "quality")
        )
        item = ImportItem.model_validate(fields)
        item.retryable = can_retry(item.state, item.error)
        if phase:
            item.progress = diagnostics.progress(
                phase,
                diagnostics.Durations.model_validate(timings),
                diagnostics.Quality.model_validate(quality) if quality else None,
            )
        values.append(item)
    if not values:
        raise Problem()
    for value in values:
        if value.state == "skipped" and excluded(value.path):
            value.excluded = True
    return values


def details(db: Session, rights: Visibility, batch: UUID) -> BatchDetails:
    info = summary(db, rights, batch)
    appendable = (
        info.source == "files"
        and info.archive_format is None
        and info.remaining > 0
        and bool(
            db.scalar(
                text(
                    "SELECT last_position < 500 FROM import_batches WHERE org_id=:org AND id=:batch"
                ),
                {"org": rights.org, "batch": batch},
            )
        )
    )
    return BatchDetails(
        **info.model_dump(), items=items(db, rights, batch), appendable=appendable
    )
