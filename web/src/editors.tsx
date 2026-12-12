import { useState } from "react";
import { api, read, useWork, type Kind, type Model, type Org } from "./client";
import {
  Actions,
  Feedback,
  Form,
  field,
  Modal,
  type Close,
  Avatar,
  Confirm,
} from "./shared";
import { useText } from "./i18n";
import { pathFor } from "./settings";

type Directory = Model["Directory"];
type Editor = { org: Org; directory: Directory; close: Close; finish: Close };
export type Selection = {
  kind: Kind;
  node?: Model["NodeInfo"];
  parent: string | null;
};

export function NodeEditor({
  org,
  directory,
  selection,
  close,
  finish,
}: Editor & { selection: Selection }) {
  const { t } = useText(),
    work = useWork();
  const { kind, node, parent } = selection,
    team = kind === "teams";
  const [target, setTarget] = useState(
    node ? (node.parent_id ?? "") : (parent ?? ""),
  );
  const [preview, setPreview] = useState<Model["Preview"]>(),
    [remove, setRemove] = useState(false);
  const title = team
    ? node
      ? t.editTeam
      : t.addTeam
    : node
      ? t.editBranch
      : t.addBranch;
  const moving = node && (target || null) !== node.parent_id;
  const path = { org_id: org.id, kind, node_id: node?.id ?? "" };
  function submit(form: FormData) {
    void work.run(async () => {
      const body = { name: field(form, "name"), parent_id: target || null };
      if (!node)
        await read(
          api.POST("/api/v1/organizations/{org_id}/structure/{kind}", {
            params: { path: { kind, org_id: org.id } },
            body,
          }),
        );
      else if (moving && !preview) {
        setPreview(
          await read(
            api.POST(
              "/api/v1/organizations/{org_id}/structure/{kind}/{node_id}/preview",
              { params: { path }, body },
            ),
          ),
        );
        return;
      } else {
        try {
          await read(
            api.PUT(
              "/api/v1/organizations/{org_id}/structure/{kind}/{node_id}",
              {
                params: { path },
                body: { ...body, confirmation: preview?.confirmation },
              },
            ),
          );
        } catch (e) {
          setPreview(undefined);
          throw e;
        }
      }
      finish();
    });
  }
  return (
    <Modal title={title} close={close} busy={work.busy}>
      <Form submit={submit}>
        <label>
          {team ? t.teamName : t.branchName}
          <input
            required
            maxLength={96}
            name="name"
            defaultValue={node?.name}
          />
        </label>
        <label>
          {team ? t.branch : t.parent}
          <select
            required={team}
            value={target}
            onChange={(e) => {
              work.clear();
              setPreview(undefined);
              setTarget(e.target.value);
            }}
          >
            <option value="" disabled={team}>
              {team ? t.branch_required : t.root}
            </option>
            {directory.branches
              .filter((b) => b.id !== node?.id)
              .map((b) => (
                <option key={b.id} value={b.id}>
                  {pathFor(b.id, directory.branches)}
                </option>
              ))}
          </select>
        </label>
        {preview && (
          <section className="info stack" aria-live="polite">
            <h3>{t.impact}</h3>
            {preview.changes.length === 0 ? (
              <p>{t.noChanges}</p>
            ) : (
              preview.changes.map((change) => (
                <div key={change.email}>
                  <strong>{change.email}</strong>
                  {change.lost.length > 0 && (
                    <p className="error">
                      {t.lost} · {change.lost.join(", ")}
                    </p>
                  )}
                  {change.gained.length > 0 && (
                    <p className="ok">
                      {t.gained} · {change.gained.join(", ")}
                    </p>
                  )}
                </div>
              ))
            )}
          </section>
        )}
        <Feedback work={work} />
        <div className="row split">
          {node && (
            <button
              type="button"
              className="textDanger"
              disabled={work.busy}
              onClick={() => setRemove(true)}
            >
              {t.delete}
            </button>
          )}
          <Actions close={close} busy={work.busy}>
            {!node
              ? t.create
              : moving
                ? preview
                  ? t.confirmMove
                  : t.preview
                : t.save}
          </Actions>
        </div>
      </Form>
      {remove && node && (
        <Confirm
          title={t.deleteAsk}
          description={node.name}
          label={t.delete}
          close={() => setRemove(false)}
          submit={async () => {
            await read(
              api.DELETE(
                "/api/v1/organizations/{org_id}/structure/{kind}/{node_id}",
                { params: { path } },
              ),
            );
            finish();
          }}
        />
      )}
    </Modal>
  );
}

export function MemberEditor({
  org,
  directory,
  person,
  me,
  close,
  finish,
}: Editor & { person: Model["Member"]; me: string }) {
  const { t } = useText(),
    work = useWork();
  const locked = person.id === me || person.role === "owner";
  const [active, setActive] = useState(person.active);
  function submit(data: FormData) {
    void work.run(async () => {
      const body: Model["MemberState"] = {
        active,
        role: locked
          ? person.role
          : field(data, "role") === "admin"
            ? "admin"
            : "member",
        teams: data.getAll("teams").map(String),
        grants: {
          common: data.has("common"),
          branches: data.getAll("branches").map(String),
          teams: data.getAll("grants").map(String),
        },
      };
      await read(
        api.PUT("/api/v1/organizations/{org_id}/members/{user_id}", {
          params: { path: { org_id: org.id, user_id: person.id } },
          body,
        }),
      );
      finish();
    });
  }
  function check(
    node: Model["NodeInfo"],
    group: "teams" | "branches" | "grants",
    checked?: boolean,
  ) {
    return (
      <label className="check" key={node.id}>
        <input
          type="checkbox"
          name={group}
          value={node.id}
          defaultChecked={checked}
        />
        <span>
          {node.name}
          <small>{pathFor(node.parent_id, directory.branches)}</small>
        </span>
      </label>
    );
  }
  return (
    <Modal title={t.editMember} close={close} busy={work.busy}>
      <Form submit={submit}>
        <div className="row">
          <Avatar name={person.name} />
          <div className="grow">
            <strong>{person.name}</strong>
            <p>{person.email}</p>
          </div>
        </div>
        {!locked && (
          <>
            <div className="two">
              <label>
                {t.role}
                <select name="role" defaultValue={person.role}>
                  <option value="member">{t.member}</option>
                  <option value="admin">{t.admin}</option>
                </select>
              </label>
              <label>
                {t.status}
                <select
                  value={active ? "active" : "suspended"}
                  onChange={(e) => setActive(e.target.value === "active")}
                >
                  <option value="active">{t.active}</option>
                  <option value="suspended">{t.suspended}</option>
                </select>
              </label>
            </div>
            <p className={active ? "" : "error"}>
              {active ? t.roleInfo : t.suspendInfo}
            </p>
          </>
        )}
        <fieldset>
          <legend>{t.teams}</legend>
          {directory.teams.length === 0 ? (
            <p>{t.noTeams}</p>
          ) : (
            directory.teams.map((team) =>
              check(team, "teams", person.teams.includes(team.id)),
            )
          )}
        </fieldset>
        <details>
          <summary>{t.contribute}</summary>
          <p>{t.grantsInfo}</p>
          <label className="check">
            <input
              type="checkbox"
              name="common"
              defaultChecked={person.grants.common}
            />
            {t.common}
          </label>
          <fieldset>
            <legend>{t.branches}</legend>
            {directory.branches.map((b) =>
              check(b, "branches", person.grants.branches?.includes(b.id)),
            )}
          </fieldset>
          <fieldset>
            <legend>{t.teams}</legend>
            {directory.teams.map((team) =>
              check(team, "grants", person.grants.teams?.includes(team.id)),
            )}
          </fieldset>
        </details>
        <Feedback work={work} />
        <Actions close={close} busy={work.busy}>
          {t.save}
        </Actions>
      </Form>
    </Modal>
  );
}
