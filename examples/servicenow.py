"""Owner draft and denial on an isolated stack, without an external host."""

from examples.sandbox import expect, read, workspace
from service.servicenow.models import Report, ServiceNowConnection


def run() -> None:
    with workspace() as site:
        route = site.org + "/integrations"
        expect(site.reader.get(route), 403)
        draft = read(
            ServiceNowConnection,
            site.owner.post(
                route + "/servicenow",
                json={
                    "name": "Sandbox",
                    "origin": "https://sandbox.service-now.com",
                    "environment": "dev",
                    "policy": {"mode": "both"},
                },
            ),
            201,
        )
        actions = f"{route}/servicenow/{draft.id}/actions"
        request = {"action": "simulate", "revision": draft.revision}
        expect(site.reader.post(actions, json=request), 403)
        report = read(Report, site.owner.post(actions, json=request))
        assert report.estimate == 0
        request.update(action="purge", confirm=str(draft.id))
        assert read(Report, site.owner.post(actions, json=request)).connection is None
        print("ServiceNow draft, impact, access denial and removal verified.")


if __name__ == "__main__":
    run()
