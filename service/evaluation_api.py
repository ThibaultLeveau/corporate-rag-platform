"""Private evaluations for the selected organization's owner and member operators."""

from uuid import UUID

from fastapi import APIRouter
from sqlalchemy import text

from service import evaluation_models as m
from service import evaluation_store as store
from service import schemas as s
from service.api import Db, User, org
from service.errors import Problem

router = APIRouter()
sets = org + "/evaluations"
item = sets + "/{set_id}"
job = item + "/jobs/{job_id}"


@router.get(sets)
def list_evaluations(org_id: UUID, db: Db, user: User) -> list[m.EvaluationSet]:
    return store.list_sets(db, org_id, user)


@router.post(sets, status_code=201)
def generate_evaluation(
    org_id: UUID, data: m.EvaluationPlan, db: Db, user: User
) -> m.EvaluationSet:
    return store.create(db, org_id, user, data)


@router.post(sets + "/import", status_code=201)
def import_evaluation(
    org_id: UUID, data: m.EvaluationFile, db: Db, user: User
) -> m.EvaluationSet:
    return store.create(db, org_id, user, data.plan(), data)


@router.get(item)
def export_evaluation(
    org_id: UUID, set_id: UUID, db: Db, user: User
) -> m.EvaluationExport:
    current = store.load(db, org_id, user, set_id)
    if len(current.questions) != current.plan.total:
        raise Problem("evaluation_busy", 409)
    return current.export()


@router.delete(item)
def delete_evaluation(org_id: UUID, set_id: UUID, db: Db, user: User) -> s.Done:
    store.load(db, org_id, user, set_id)
    db.execute(
        text("DELETE FROM evaluation_sets WHERE " + store.SET_KEY),
        store.params(org_id, user.id, set_id),
    )
    return s.Done()


@router.post(item + "/jobs", status_code=201)
def start_evaluation(
    org_id: UUID, set_id: UUID, data: m.EvaluationStart, db: Db, user: User
) -> m.EvaluationJob:
    current = store.load(db, org_id, user, set_id, exact=True)
    if len(current.questions) != current.plan.total:
        raise Problem("evaluation_busy", 409)
    return store.start(db, org_id, user, set_id, data.mode, data.label)


@router.get(job)
def evaluation_report(
    org_id: UUID, set_id: UUID, job_id: UUID, db: Db, user: User
) -> m.EvaluationReport:
    return store.report(db, org_id, user, set_id, job_id)


@router.post(job + "/stop")
def stop_evaluation(
    org_id: UUID, set_id: UUID, job_id: UUID, db: Db, user: User
) -> m.EvaluationReport:
    return store.report(db, org_id, user, set_id, job_id, stop=True)


@router.put(job + "/review")
def review_evaluation(
    org_id: UUID,
    set_id: UUID,
    job_id: UUID,
    data: m.EvaluationReview,
    db: Db,
    user: User,
) -> m.EvaluationReport:
    return store.report(db, org_id, user, set_id, job_id, review=data)


@router.post(job + "/resume")
def resume_evaluation(
    org_id: UUID, set_id: UUID, job_id: UUID, db: Db, user: User
) -> m.EvaluationJob:
    return store.resume(db, org_id, user, set_id, job_id)
