"""Validate the generated SDK archive, including endpoints, roles and opt-in defaults."""

import hashlib
import json
import re
from pathlib import Path
from xml.etree import ElementTree as xml
from zipfile import ZipFile

from service.servicenow.models import VERSION

ROOT = Path("servicenow")
ROUTES = {
    "member": {"me", "check"},
    "sync": {"probe", "inventory", "window", "verify"},
    "worker": {"ping", "claim", "progress", "deliver"},
    "diagnose": {"diagnose"},
    "interactive": {"panel"},
}


def verify() -> None:
    assert json.loads((ROOT / "package.json").read_text())["version"] == VERSION
    archive = (
        ROOT
        / "target"
        / ("corporate_rag_servicenow_" + VERSION.replace(".", "_") + ".zip")
    )
    with ZipFile(archive) as package:
        assert package.testzip() is None

        def records(table: str) -> list[xml.Element]:
            names = [
                name
                for name in package.namelist()
                if re.fullmatch(table + r"_[a-f0-9]{32}\.xml", Path(name).name)
            ]
            assert names, table
            return [xml.fromstring(package.read(name)) for name in names]

        (app,) = records("sys_app")
        assert app.findtext(".//version") == VERSION
        assert app.findtext(".//scope") == "x_crag_bridge"
        acls = records("sys_security_acl")
        private = [
            item for item in acls if item.findtext(".//name") == "x_crag_bridge_request"
        ]
        assert {item.findtext(".//operation") for item in private} == {
            "read",
            "create",
            "delete",
            "write",
        }
        for acl in private:
            assert acl.findtext(".//admin_overrides") == "false"
            assert acl.findtext(".//script") == "answer = false;"
        restricted = {
            acl.findtext(".//name"): acl.findtext(".//sys_id")
            for acl in acls
            if acl.findtext(".//operation") == "execute"
        }
        resources = records("sys_ws_operation")
        assert len(resources) == sum(map(len, ROUTES.values()))
        for group, routes in ROUTES.items():
            rule = restricted["x_crag_bridge." + group]
            assert rule
            for name in routes:
                (route,) = [r for r in resources if r.findtext(".//name") == name]
                assert (
                    route.findtext(".//operation_uri")
                    == "/api/x_crag_bridge/bridge/" + name
                )
                assert route.findtext(".//http_method") == "POST"
                assert route.findtext(".//requires_authentication") == "true"
                assert route.findtext(".//requires_acl_authorization") == "true"
                assert route.findtext(".//enforce_acl") == rule
        assert [
            r.findtext(".//table")
            for r in records("sys_ui_action")
            if r.findtext(".//active") == "true"
        ] == ["incident"]
        assert {r.findtext(".//endpoint") for r in records("sys_ui_page")} == {
            "x_crag_bridge_diagnostics.do",
            "x_crag_bridge_panel.do",
        }
        for table in ("sys_script", "sys_hub_action_type_definition"):
            optional = records(table)
            assert len(optional) == 4 and all(
                r.findtext(".//active") == "false" for r in optional
            )
        (bridge,) = records("sys_script_include")
        assert f"this.version = '{VERSION}'" in (bridge.findtext(".//script") or "")
    print(archive.name, hashlib.sha256(archive.read_bytes()).hexdigest())


if __name__ == "__main__":
    verify()
