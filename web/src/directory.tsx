import { useState, type ReactNode } from "react";
import {
  Building2,
  Folder,
  FolderOpen,
  UsersRound,
  UserPlus,
  Plus,
  Pencil,
  Mail,
  SearchX,
  FolderTree,
  Settings2,
  ChevronRight,
  ChevronDown,
  RefreshCw,
  Trash2,
} from "lucide-react";
import {
  api,
  params,
  read,
  useWork,
  useLoad,
  type Org,
  type Model,
} from "./client";
import {
  Modal,
  Actions,
  Confirm,
  Feedback,
  Form,
  field,
  Header,
  InvitationLink,
  Loading,
  SearchBox,
  Avatar,
  type Close,
} from "./shared";
import { MemberEditor, NodeEditor, type Selection } from "./editors";
import { pathFor } from "./settings";
import { useText } from "./i18n";
type Member = Model["Member"];
type Node = Model["NodeInfo"];
type Invite = Model["Invitation"];
export type Section = "structure" | "members" | "invitations";

function Tree({
  branches,
  select,
  selected,
}: {
  branches: Node[];
  select: (id: string | null) => void;
  selected: string | null;
}) {
  const { t } = useText();
  const [folded, toggle] = useState<string[]>([]);
  function items(parent: string | null): ReactNode {
    return branches
      .filter((n) => n.parent_id === parent)
      .map((branch) => {
        const children = branches.some((n) => n.parent_id === branch.id),
          open = !folded.includes(branch.id);
        return (
          <li key={branch.id}>
            <div className={branch.id === selected ? "selected" : ""}>
              {children ? (
                <button
                  className="fold"
                  aria-expanded={open}
                  aria-label={branch.name}
                  onClick={() =>
                    toggle(
                      open
                        ? [...folded, branch.id]
                        : folded.filter((id) => id !== branch.id),
                    )
                  }
                >
                  {open ? <ChevronDown /> : <ChevronRight />}
                </button>
              ) : (
                <span className="indent" />
              )}
              <button
                className="branch"
                aria-current={branch.id === selected}
                onClick={() => select(branch.id)}
              >
                {branch.id === selected ? <FolderOpen /> : <Folder />}
                <span>{branch.name}</span>
              </button>
            </div>
            {children && open && <ul>{items(branch.id)}</ul>}
          </li>
        );
      });
  }
  return (
    <>
      <div className="tree">
        <button
          className={"branch " + (selected ? "" : "selected")}
          aria-current={!selected}
          onClick={() => select(null)}
        >
          <Building2 />
          {t.all}
        </button>
        <ul>{items(null)}</ul>
      </div>
      <select
        aria-label={t.branch}
        className="treeSelect"
        value={selected ?? ""}
        onChange={(e) => select(e.target.value || null)}
      >
        <option value="">{t.all}</option>
        {branches.map((n) => (
          <option key={n.id} value={n.id}>
            {pathFor(n.id, branches)}
          </option>
        ))}
      </select>
    </>
  );
}

function People({
  list,
  teams,
  edit,
  canEditOwner,
}: {
  list: Member[];
  teams: Node[];
  edit: (person: Member) => void;
  canEditOwner: boolean;
}) {
  const { t } = useText();
  if (!list.length)
    return (
      <div className="empty">
        <SearchX />
        {t.noMembers}
      </div>
    );
  return (
    <div className="people">
      <div className="listRow headings">
        <span>{t.member}</span>
        <span>{t.teams}</span>
        <span>{t.role}</span>
        <span>{t.status}</span>
        <span />
      </div>
      {list.map((person) => (
        <div className="listRow" key={person.id}>
          <div className="row identity">
            <Avatar name={person.name} />
            <div className="grow">
              <strong>{person.name}</strong>
              <small>{person.email}</small>
            </div>
          </div>
          <span className="teamNames">
            {person.teams.length
              ? teams
                  .filter((team) => person.teams.includes(team.id))
                  .map((team) => team.name)
                  .join(", ")
              : t.noTeam}
          </span>
          <span className="role">{t[person.role]}</span>
          <span className={"pill " + (person.active ? "green" : "red")}>
            {person.active ? t.active : t.suspended}
          </span>
          <span className="control">
            {(canEditOwner || person.role !== "owner") && (
              <button
                className="icon"
                aria-label={t.editMember + " · " + person.name}
                onClick={() => edit(person)}
              >
                <Settings2 />
              </button>
            )}
          </span>
        </div>
      ))}
    </div>
  );
}
function InviteForm({
  org,
  close,
  show,
}: {
  org: Org;
  close: Close;
  show: (v: Model["Link"]) => void;
}) {
  const { t } = useText(),
    work = useWork();
  return (
    <Modal title={t.invite} close={close} busy={work.busy}>
      <Form
        submit={(data) =>
          work.run(async () =>
            show(
              await read(
                api.POST("/api/v1/organizations/{org_id}/invitations", {
                  params: params(org.id),
                  body: {
                    email: field(data, "email"),
                    role: field(data, "role") === "admin" ? "admin" : "member",
                  },
                }),
              ),
            ),
          )
        }
      >
        <label>
          {t.email}
          <input type="email" name="email" required maxLength={254} />
        </label>
        <label>
          {t.role}
          <select name="role">
            <option value="member">{t.member}</option>
            <option value="admin">{t.admin}</option>
          </select>
        </label>
        <p>{t.roleInfo}</p>
        <Feedback work={work} />
        <Actions close={close} busy={work.busy}>
          {t.newLink}
        </Actions>
      </Form>
    </Modal>
  );
}
export function Directory({
  org,
  me,
  page,
  go,
}: {
  org: Org;
  me: string;
  page: Section;
  go: (page: "settings") => void;
}) {
  const { t, number, date, lang } = useText();
  const state = useLoad(
    () =>
      read(
        api.GET("/api/v1/organizations/{org_id}/directory", {
          params: params(org.id),
        }),
      ),
    org.id,
  );
  const [query, search] = useState(""),
    [role, filter] = useState(""),
    [selected, select] = useState<string | null>(null),
    [team, focusTeam] = useState<Node>(),
    [tab, switchTab] = useState<"teams" | "members">("teams");
  const [person, edit] = useState<Member>(),
    [node, handle] = useState<Selection>(),
    [invite, setInvite] = useState(false),
    [link, setLink] = useState<Model["Link"]>(),
    [pending, ask] = useState<{ item: Invite; renew: boolean }>();
  const directory = state.value;
  if (!directory) return <Loading state={state} />;
  const { branches, teams, members, invitations } = directory;
  const branch = branches.find((b) => b.id === selected);
  const scope = branch?.id ?? null;
  function within(id: string | null): boolean {
    return (
      !scope ||
      id === scope ||
      (!!id && within(branches.find((b) => b.id === id)?.parent_id ?? null))
    );
  }
  const matches = (value: string) =>
    value
      .toLocaleLowerCase(lang)
      .includes(query.trim().toLocaleLowerCase(lang));
  const visible = teams.filter((n) => within(n.parent_id));
  const people = members.filter((m) =>
    team
      ? m.teams.includes(team.id)
      : !scope || visible.some((n) => m.teams.includes(n.id)),
  );
  const filtered = people.filter(
    (m) => matches(m.name + " " + m.email) && (!role || m.role === role),
  );
  const found = visible.filter((n) => matches(n.name));
  const close = () => {
    setInvite(false);
    handle(undefined);
    edit(undefined);
    setLink(undefined);
    ask(undefined);
  };
  const finish = () => {
    close();
    state.reload();
  };
  const show = (v: Model["Link"]) => {
    finish();
    setLink(v);
  };
  const choose = (id: string | null) => {
    select(id);
    focusTeam(undefined);
    search("");
    switchTab("teams");
  };
  const addBranch = () => handle({ kind: "branches", parent: scope });
  const addTeam = () => handle({ kind: "teams", parent: scope });
  const list = (
    <People
      list={filtered}
      teams={teams}
      edit={edit}
      canEditOwner={org.role === "owner"}
    />
  );
  return (
    <>
      <Header title={t[page]}>
        {page === "structure" ? (
          <button
            className="primary"
            onClick={branches.length ? addTeam : addBranch}
          >
            <Plus />
            {branches.length ? t.addTeam : t.addBranch}
          </button>
        ) : (
          <button className="primary" onClick={() => setInvite(true)}>
            <UserPlus />
            {t.invite}
          </button>
        )}
      </Header>
      {page === "structure" && (
        <>
          {!org.ready &&
            (org.role === "owner" ? (
              <button className="setup" onClick={() => go("settings")}>
                <Settings2 />
                {t.setup}
                <ChevronRight />
              </button>
            ) : (
              <p className="info">{t.missingMember}</p>
            ))}
          {branches.length === 0 ? (
            <section className="box empty">
              <FolderTree />
              <h2>{t.branches}</h2>
              <p>{t.noStructure}</p>
            </section>
          ) : (
            <section className="box explorer">
              <aside>
                <div className="row split">
                  <h3>{t.branches}</h3>
                  <button
                    className="icon"
                    title={t.addBranch}
                    aria-label={t.addBranch}
                    onClick={addBranch}
                  >
                    <Plus />
                  </button>
                </div>
                <Tree branches={branches} select={choose} selected={scope} />
              </aside>
              <div className="results">
                <div className="resultsTitle">
                  <div className="row split">
                    <h2>{team?.name ?? branch?.name ?? org.name}</h2>
                    {team ? (
                      <button onClick={() => choose(scope)}>{t.back}</button>
                    ) : (
                      branch && (
                        <button
                          className="icon"
                          title={t.editBranch}
                          aria-label={t.editBranch}
                          onClick={() =>
                            handle({
                              kind: "branches",
                              node: branch,
                              parent: null,
                            })
                          }
                        >
                          <Pencil />
                        </button>
                      )
                    )}
                  </div>
                  <div className="tools">
                    <div className="tabs">
                      {(
                        ["teams", "members"] satisfies ("teams" | "members")[]
                      ).map((name) => (
                        <button
                          key={name}
                          aria-pressed={tab === name}
                          onClick={() => {
                            switchTab(name);
                            focusTeam(undefined);
                            search("");
                          }}
                        >
                          {t[name]}
                          <span>
                            {number(
                              name === "teams" ? visible.length : people.length,
                            )}
                          </span>
                        </button>
                      ))}
                    </div>
                    <SearchBox
                      label={tab === "teams" ? t.searchTeams : t.searchPeople}
                      value={query}
                      change={search}
                    />
                  </div>
                </div>
                {tab === "teams" ? (
                  found.length === 0 ? (
                    <div className="empty">
                      <UsersRound />
                      {query ? t.noMatch : t.noTeams}
                    </div>
                  ) : (
                    found.map((item) => {
                      const count = members.filter(
                        (m) => m.active && m.teams.includes(item.id),
                      ).length;
                      return (
                        <div key={item.id} className="listRow teamRow">
                          <button
                            className="teamLink"
                            onClick={() => {
                              focusTeam(item);
                              switchTab("members");
                              search("");
                            }}
                          >
                            <span className="teamIcon">
                              <UsersRound />
                            </span>
                            <span className="grow">
                              <strong>{item.name}</strong>
                              <small>{pathFor(item.parent_id, branches)}</small>
                            </span>
                          </button>
                          <span className="count">
                            {number(count)}{" "}
                            {(count === 1
                              ? t.member
                              : t.members
                            ).toLocaleLowerCase(lang)}
                          </span>
                          <button
                            className="icon"
                            title={t.editTeam}
                            aria-label={t.editTeam + " · " + item.name}
                            onClick={() =>
                              handle({
                                kind: "teams",
                                node: item,
                                parent: scope,
                              })
                            }
                          >
                            <Pencil />
                          </button>
                        </div>
                      );
                    })
                  )
                ) : (
                  list
                )}
              </div>
            </section>
          )}
        </>
      )}
      {page === "members" && (
        <section className="box">
          <div className="tools filters">
            <SearchBox label={t.searchPeople} value={query} change={search} />
            <select
              aria-label={t.role}
              value={role}
              onChange={(e) => filter(e.target.value)}
            >
              <option value="">{t.allRoles}</option>
              <option value="owner">{t.owner}</option>
              <option value="admin">{t.admin}</option>
              <option value="member">{t.member}</option>
            </select>
          </div>
          {list}
        </section>
      )}
      {page === "invitations" && (
        <section className="box">
          {invitations.length === 0 ? (
            <div className="empty">
              <Mail />
              {t.noInvitations}
            </div>
          ) : (
            invitations.map((item) => (
              <div className="listRow" key={item.id}>
                <div className="grow">
                  <strong>{item.email}</strong>
                  <small>
                    {t[item.role]} · {t.expires} {date(item.expires)}
                  </small>
                </div>
                <button
                  className="icon"
                  title={t.renew}
                  aria-label={t.renew}
                  onClick={() => ask({ item, renew: true })}
                >
                  <RefreshCw />
                </button>
                <button
                  className="icon"
                  title={t.revoke}
                  aria-label={t.revoke}
                  onClick={() => ask({ item, renew: false })}
                >
                  <Trash2 />
                </button>
              </div>
            ))
          )}
        </section>
      )}
      {node && (
        <NodeEditor
          org={org}
          directory={directory}
          selection={node}
          close={close}
          finish={finish}
        />
      )}
      {person && (
        <MemberEditor
          org={org}
          directory={directory}
          me={me}
          person={person}
          close={close}
          finish={finish}
        />
      )}
      {invite && <InviteForm org={org} close={close} show={show} />}
      {link && <InvitationLink link={link} close={close} />}
      {pending && (
        <Confirm
          title={pending.renew ? t.renewAsk : t.revokeAsk}
          description={pending.item.email}
          close={close}
          label={pending.renew ? t.renew : t.revoke}
          submit={async () => {
            const { item, renew } = pending;
            if (renew)
              show(
                await read(
                  api.POST("/api/v1/organizations/{org_id}/invitations", {
                    params: params(org.id),
                    body: {
                      email: item.email,
                      role: item.role === "admin" ? "admin" : "member",
                    },
                  }),
                ),
              );
            else {
              await read(
                api.DELETE(
                  "/api/v1/organizations/{org_id}/invitations/{invitation_id}",
                  {
                    params: {
                      path: { org_id: org.id, invitation_id: item.id },
                    },
                  },
                ),
              );
              finish();
            }
          }}
        />
      )}
    </>
  );
}
