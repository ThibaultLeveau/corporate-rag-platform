import { consumeCallback, LinkCallback } from "./servicenow";
import { Source } from "./knowledge";
import { useState } from "react";
import { Evaluations } from "./evaluations";
import { Brand } from "./status";
import { useText } from "./i18n";
import type { Focus } from "./folders";
import { Assistant } from "./assistant";
import { Documents } from "./documents";
import { EmbeddingSettings } from "./knowledge";

import {
  api,
  read,
  useWork,
  type Org,
  type Profile,
  type Update,
  params,
} from "./client";
import { Platform } from "./auth";
import { Directory, type Section } from "./directory";
import { Account, MyAccess, Settings } from "./settings";
import { Avatar, Feedback, Modal } from "./shared";
import {
  ChartNoAxesCombined,
  Building2,
  CircleHelp,
  FolderTree,
  MessageSquare,
  Files,
  Layers,
  Users,
  Mail,
  SlidersHorizontal,
  LogOut,
  Menu,
  ChevronDown,
  ChevronRight,
  UserRoundCheck,
} from "lucide-react";

type Page =
  | Section
  | "assistant"
  | "documents"
  | "evaluations"
  | "embeddings"
  | "organizations"
  | "settings"
  | "account"
  | "access";

export function Workspace({
  profile,
  org,
  update,
}: {
  profile: Profile;
  org?: Org;
  update: Update;
}) {
  const { t, lang } = useText(),
    work = useWork();
  const [callback, finish] = useState(consumeCallback);
  const [citation, dismiss] = useState(() =>
    /^#citation=[0-9a-f-]{36}$/.test(location.hash)
      ? location.hash.slice(10)
      : "",
  );
  const manage = org && org.role !== "member";
  const canEvaluate = profile.operator || org?.role === "owner";
  const start = org
    ? "assistant"
    : profile.operator
      ? "organizations"
      : "access";
  const [page, navigate] = useState<Page>(start),
    [drawer, open] = useState(false);
  const [background, keep] = useState<Page>(start);
  const [focus, requestFocus] = useState<Focus>();
  function go(target: Page) {
    if (target !== "account") requestFocus(undefined);
    if (target !== "account") keep(target);

    open(false);
    navigate(target);
    window.scrollTo(0, 0);
  }
  function switchOrg(id: string) {
    void work.run(async () => {
      update(
        await read(
          api.POST("/api/v1/organizations/{org_id}/select", {
            params: params(id),
          }),
        ),
      );
      open(false);
    });
  }
  function item(target: Page, Icon: typeof Building2) {
    return (
      <button
        aria-current={page === target ? "page" : undefined}
        onClick={() => go(target)}
      >
        <Icon />
        {t[target]}
      </button>
    );
  }
  const menu = (
    <div className="sidebar">
      <div className="brandPlacement">
        <Brand />
      </div>
      {org && (
        <label className="switch">
          <Building2 />
          <select
            aria-label={t.choose}
            onChange={(event) => switchOrg(event.target.value)}
            value={org.id}
            disabled={work.busy}
          >
            {profile.organizations.map((group) => (
              <option key={group.id} value={group.id}>
                {group.name}
              </option>
            ))}
          </select>
          <ChevronDown />
        </label>
      )}
      <nav aria-label={t.organization}>
        {org && item("assistant", MessageSquare)}
        {org && item("documents", Files)}
        {profile.operator && item("organizations", Building2)}
        {profile.operator && item("embeddings", Layers)}
        {canEvaluate && item("evaluations", ChartNoAxesCombined)}
        {org && <div className="navTitle">{t.organization}</div>}
        {manage && (
          <>
            {item("structure", FolderTree)}
            {item("members", Users)}
            {item("invitations", Mail)}
          </>
        )}
        {org?.role === "owner" && item("settings", SlidersHorizontal)}
        {org && item("access", UserRoundCheck)}
      </nav>
      <div className="bottom">
        <nav>
          <a href={"/aide?lang=" + lang}>
            <CircleHelp />
            {t.help}
          </a>
        </nav>
        <div className="user">
          <button
            className="userInfo"
            aria-label={t.account}
            aria-current={page === "account" ? "page" : undefined}
            onClick={() => go("account")}
          >
            <Avatar name={profile.name} />
            <span className="grow">
              <strong>{profile.name}</strong>
              <small>{t.account}</small>
            </span>
          </button>
          <button
            className="icon"
            title={t.signOut}
            aria-label={t.signOut}
            disabled={work.busy}
            onClick={() =>
              work.run(async () => {
                await read(api.DELETE("/api/v1/session"));
                update(null);
              })
            }
          >
            <LogOut />
          </button>
        </div>
      </div>
    </div>
  );
  if (callback && org)
    return (
      <LinkCallback
        org={org}
        callback={callback}
        close={() => {
          finish(null);
          go("account");
        }}
      />
    );
  return (
    <div className="shell">
      {citation && org && (
        <Source
          org={org}
          id={citation}
          scope={{}}
          close={() => {
            dismiss("");
            history.replaceState(null, "", "/");
          }}
        />
      )}
      <aside className="desktop">{menu}</aside>
      {drawer && (
        <Modal title={t.menu} close={() => open(false)} drawer>
          {menu}
        </Modal>
      )}
      <div className="stage">
        <div className="topline">
          <button
            className="icon menuButton"
            aria-label={t.menu}
            onClick={() => open(true)}
          >
            <Menu />
          </button>
          <div className="crumb">
            <Building2 />
            <span>{org?.name ?? "Corporate RAG"}</span>
            <ChevronRight />
            <span>{t[page]}</span>
          </div>
          <span className="pill roleBadge">
            {page === "evaluations" && profile.operator
              ? t.operator
              : org
                ? org.role === "owner"
                  ? t.ownerFull
                  : t[org.role]
                : profile.operator
                  ? t.operator
                  : t.account}
          </span>
        </div>
        <main
          className={
            "content" + (page === "assistant" ? " assistantContent" : "")
          }
        >
          {org && background === "assistant" && (
            <div className="chatHolder" hidden={page !== "assistant"}>
              <Assistant
                org={org}
                initial={focus}
                settings={() => go("settings")}
              />
            </div>
          )}
          {org && background === "documents" && (
            <div className="docHolder" hidden={page !== "documents"}>
              <Documents
                org={org}
                ask={(choice) => {
                  go("assistant");
                  requestFocus(choice);
                }}
              />
            </div>
          )}
          <Feedback work={work} />
          {page === "account" ? (
            <Account profile={profile} org={org} update={update} />
          ) : page === "organizations" && profile.operator ? (
            <Platform />
          ) : profile.operator && page === "embeddings" ? (
            <EmbeddingSettings />
          ) : canEvaluate && page === "evaluations" ? (
            org ? (
              <Evaluations key={org.id} org={org} />
            ) : (
              <p className="info">{t.evNoOrg}</p>
            )
          ) : page === "assistant" || page === "documents" ? null : !org ? (
            <p className="info">{t.noAccess}</p>
          ) : page === "settings" && org.role === "owner" ? (
            <Settings profile={profile} org={org} update={update} />
          ) : manage &&
            (page === "structure" ||
              page === "members" ||
              page === "invitations") ? (
            <Directory
              key={page}
              org={org}
              me={profile.id}
              page={page}
              go={go}
            />
          ) : (
            <MyAccess org={org} />
          )}
        </main>
      </div>
    </div>
  );
}
