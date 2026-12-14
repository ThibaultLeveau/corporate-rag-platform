import { CoverageNotice } from "./coverage";
import { useEffect, useRef, useState } from "react";
import {
  ArrowUp,
  BookOpenText,
  Files,
  History,
  LoaderCircle,
  MessageSquare,
  PenLine,
  SlidersHorizontal,
  Trash2,
} from "lucide-react";
import {
  api,
  read,
  useLoad,
  useWork,
  useRequestKey,
  type Model,
  type Org,
} from "./client";
import { Feedback, Loading, Modal, Confirm, type Close } from "./shared";
import {
  Pager,
  ScopeSelect,
  Source,
  scopeKey,
  scopeOf,
  useRefresh,
  useScopes,
} from "./knowledge";
import { useText } from "./i18n";
import { useFolders, type Focus } from "./folders";
import { DocumentScope } from "./document-scope";

export function Assistant({
  org,
  settings,
  initial,
}: {
  org: Org;
  settings: Close;
  initial?: Focus;
}) {
  const { t, number } = useText();
  const { access, options } = useScopes(org);
  const [scope, choose] = useState(initial?.scope ?? "");
  const [selected, setSelected] = useState<string[]>(initial?.selected ?? []);
  const [folder, chooseFolder] = useState(initial?.folder ?? "");
  const [recursive, include] = useState(initial?.recursive ?? false);
  const folders = useFolders(org, scope, true);
  const currentFolder = folders.value?.find((n) => n.id === folder);
  const restricted = !!(selected.length || folder);
  const [selecting, select] = useState(false);
  const [chat, setChat] = useState<Model["Transcript"]>();
  const [draft, write] = useState("");
  const [history, show] = useState(false);
  const [source, open] = useState("");
  const input = useRef<HTMLTextAreaElement>(null);
  const log = useRef<HTMLDivElement>(null);
  const work = useWork();
  const id = chat?.id;
  const allowed =
    options.some((o) => o.key === scope) && (!folder || !!currentFolder);
  const current = useRef("");
  const revision = useRef(0);
  const conversation = useRef(0);
  const recover = useRequestKey();

  function reset(key: string) {
    conversation.current++;
    current.current = "";
    revision.current++;
    setChat(undefined);
    choose(key);
    write("");
    open("");
    work.clear();
    input.current?.focus();
  }
  function display(data: Model["Transcript"]) {
    current.current = data.id;
    setChat(data);
    choose(scopeKey(data));
    setSelected(data.document_ids ?? []);
    chooseFolder(data.folder_id ?? "");
    include(data.include_subfolders ?? false);
  }
  useEffect(() => {
    if (log.current) log.current.scrollTop = log.current.scrollHeight;
  }, [id, chat?.turns.length, work.busy]);
  useEffect(() => {
    if (
      (!allowed && (!folder || folders.value || folders.error)) ||
      access.error
    ) {
      revision.current++;
      current.current = "";
      setChat(undefined);
      open("");
    }
  }, [allowed, access.error, folder, folders.value, folders.error]);
  useRefresh(() => {
    if (!id || work.busy) return;
    const version = revision.current;
    void read(
      api.GET(
        "/api/v1/organizations/{org_id}/conversations/{conversation_id}",
        { params: { path: { org_id: org.id, conversation_id: id } } },
      ),
    )
      .then((result) => {
        if (current.current === id && revision.current === version)
          setChat(result);
      })
      .catch(() => {
        if (current.current === id && revision.current === version) {
          setChat(undefined);
          open("");
          current.current = "";
        }
      });
  }, 5000);
  const selection: Model["Selection"] = {
    ...scopeOf(scope),
    folder_id: folder || undefined,
    include_subfolders: !!folder && recursive,
    document_ids: selected.length ? selected : undefined,
  };
  function ask() {
    if (!allowed || !org.ready || !draft.trim() || work.busy) return;
    // Keep focus while waiting, without pulling it back from a new citation.
    input.current?.focus();
    const version = ++revision.current;
    void work.run(async () => {
      const path = { org_id: org.id };
      const body = {
        ...selection,
        conversation_id: id,
        question: draft.trim(),
      };
      const result = await recover(
        "answer",
        { path, body, conversation: conversation.current },
        (header) =>
          read(
            api.POST("/api/v1/organizations/{org_id}/answers", {
              params: { path, header },
              body,
            }),
          ),
      );
      if (version !== revision.current) return;
      display(result);
      write("");
    });
  }
  if (!access.value) return <Loading state={access} />;
  return (
    <section className={"chat" + (!chat && !work.busy ? " startChat" : "")}>
      <header className="chatHeader">
        <h1>{t.assistant}</h1>
        <div className="row">
          <button
            disabled={work.busy}
            onClick={() => show(true)}
            aria-label={t.past}
            title={t.past}
          >
            <History />
            <span>{t.past}</span>
          </button>
          {!!(chat || draft) && (
            <button
              disabled={work.busy}
              aria-label={t.newChat}
              title={t.newChat}
              onClick={() => reset(scope)}
            >
              <PenLine />
              <span>{t.newChat}</span>
            </button>
          )}
        </div>
      </header>
      <div className="chatLog" role="log" ref={log}>
        {!chat && !work.busy ? (
          <div className="askTitle">
            <BookOpenText />
            <h2>{t.askTitle}</h2>
          </div>
        ) : null}
        {chat?.turns.map((turn) => (
          <div className="exchange" key={turn.id}>
            <div className="question" aria-label={t.you}>
              {turn.question}
            </div>
            <div className="reply">
              <h3>
                <BookOpenText size={18} />
                {t.assistant}
              </h3>
              <Answer turn={turn} open={open} />
              {turn.partial_sources?.map((source) => (
                <CoverageNotice
                  key={source.document_id}
                  title={source.title + " · v" + number(source.version)}
                  parts={source.logical_parts}
                  pages={source.excluded_pages}
                />
              ))}
            </div>
          </div>
        ))}
        {work.busy && (
          <div className="exchange">
            <div className="question">{draft}</div>
            <p className="row" role="status">
              <LoaderCircle className="spin" />
              {t.asking}
            </p>
          </div>
        )}
      </div>
      <div className="composerArea">
        {!org.ready &&
          (org.role === "owner" ? (
            <button className="setup" onClick={settings}>
              <SlidersHorizontal />
              {t.setup}
            </button>
          ) : (
            <p className="info">{t.missingMember}</p>
          ))}
        {restricted &&
        (work.error === "not_found" || (!allowed && !!folders.value)) ? (
          <p className="error" role="alert">
            {t.invalidSelection}
          </p>
        ) : (
          <Feedback work={work} />
        )}
        <form
          className="composer"
          onSubmit={(e) => {
            e.preventDefault();
            ask();
          }}
        >
          {folder && (
            <button
              type="button"
              className="folderSummary"
              disabled={work.busy}
              onClick={() => select(true)}
            >
              <Files />
              <span>
                {currentFolder?.root && !scopeKey(currentFolder)
                  ? t.commonOnly
                  : (currentFolder?.name ??
                    (folders.value ? t.not_found : t.loading))}
              </span>
              <small>{recursive ? t.withChildren : t.directOnly}</small>
            </button>
          )}
          <textarea
            aria-label={t.question}
            placeholder={chat ? t.followup : t.prompt}
            rows={2}
            maxLength={1500}
            value={draft}
            ref={input}
            disabled={!org.ready}
            readOnly={work.busy}
            onChange={(e) => write(e.target.value)}
            onKeyDown={(e) => {
              if (
                e.key === "Enter" &&
                !e.shiftKey &&
                !e.nativeEvent.isComposing
              ) {
                e.preventDefault();
                ask();
              }
            }}
          />
          <div className="scopeControls">
            <ScopeSelect
              items={options}
              value={scope}
              disabled={work.busy || restricted}
              change={(key) => {
                const text = draft;
                reset(key);
                write(text);
              }}
            />
            <button
              type="button"
              className="docPicker"
              aria-label={
                t.chooseDocuments +
                (selected.length ? " (" + number(selected.length) + ")" : "")
              }
              title={t.chooseDocuments}
              aria-haspopup="dialog"
              data-active={restricted}
              disabled={work.busy || (!allowed && !restricted)}
              onClick={() => select(true)}
            >
              <Files />
              <span>{t.documents}</span>
              {!!selected.length && <strong>{number(selected.length)}</strong>}
            </button>
            <button
              type="submit"
              className="primary"
              aria-label={t.send}
              title={t.send}
              disabled={!org.ready || !allowed || !draft.trim() || work.busy}
            >
              <ArrowUp />
            </button>
          </div>
        </form>
      </div>
      {selecting && (
        <DocumentScope
          org={org}
          scope={scope}
          options={options}
          selected={selected}
          folders={folders}
          initialFolder={folder}
          initialRecursive={recursive}
          close={() => select(false)}
          apply={(ids, next, descendants) => {
            select(false);
            if (
              folder !== next ||
              recursive !== descendants ||
              ids.length !== selected.length ||
              ids.some((id, i) => id !== selected[i])
            ) {
              reset(scope);
              write(draft);
              setSelected(ids);
              chooseFolder(next);
              include(descendants);
            }
          }}
        />
      )}
      {history && (
        <ChatHistory
          org={org}
          close={() => show(false)}
          load={(result) => {
            reset(scopeKey(result));
            display(result);
            show(false);
          }}
          removed={(key) => {
            if (id === key) reset(scope);
          }}
        />
      )}
      {source && (
        <Source
          org={org}
          id={source}
          scope={selection}
          close={() => open("")}
        />
      )}
    </section>
  );
}

export function Answer({
  turn,
  open,
}: {
  turn: Model["Turn"];
  open: (id: string) => void;
}) {
  const { t } = useText();
  return (
    <div className="answer">
      {turn.answer.split(/(\[\d+\])/g).map((text, index) => {
        const n = Number(text.slice(1, -1));
        const id = turn.citations[n - 1];
        return index % 2 && id ? (
          <button
            key={index}
            className="cite"
            aria-label={t.seeSource + " " + n}
            onClick={() => open(id)}
          >
            {text}
          </button>
        ) : (
          text
        );
      })}
    </div>
  );
}

function ChatHistory({
  org,
  close,
  load,
  removed,
}: {
  org: Org;
  close: Close;
  load: (v: Model["Transcript"]) => void;
  removed: (id: string) => void;
}) {
  const { t, date, number } = useText();
  const [page, move] = useState(0);
  const [deleting, confirm] = useState<Model["Conversation"]>();
  const work = useWork();
  const state = useLoad(
    () =>
      read(
        api.GET("/api/v1/organizations/{org_id}/conversations", {
          params: {
            path: { org_id: org.id },
            query: { offset: page * 15, limit: 16 },
          },
        }),
      ),
    String(page),
  );
  useRefresh(state.reload, 5000);
  return (
    <Modal title={t.private} close={close} panel>
      <Feedback work={work} />
      {!state.value ? (
        <Loading state={state} />
      ) : (
        <>
          {!state.value.length && <p>{t.emptyHistory}</p>}
          <div>
            {state.value.slice(0, 15).map((chat) => (
              <div className="historyItem" key={chat.id}>
                <button
                  disabled={work.busy}
                  onClick={() =>
                    work.run(async () =>
                      load(
                        await read(
                          api.GET(
                            "/api/v1/organizations/{org_id}/conversations/{conversation_id}",
                            {
                              params: {
                                path: {
                                  org_id: org.id,
                                  conversation_id: chat.id,
                                },
                              },
                            },
                          ),
                        ),
                      ),
                    )
                  }
                >
                  <MessageSquare />
                  <span>
                    {chat.preview}
                    <small>
                      {date(chat.updated)}
                      {chat.folder_id && " · " + t.folderLabel}
                      {chat.document_ids &&
                        " · " +
                          t.selection +
                          " (" +
                          number(chat.document_ids.length) +
                          ")"}
                    </small>
                  </span>
                </button>
                <button
                  className="icon"
                  aria-label={t.delete + " · " + chat.preview}
                  onClick={() => confirm(chat)}
                >
                  <Trash2 />
                </button>
              </div>
            ))}
          </div>
          <Pager page={page} move={move} more={state.value.length > 15} />
        </>
      )}
      {deleting && (
        <Confirm
          title={t.removeChat}
          description={deleting.preview}
          label={t.delete}
          close={() => confirm(undefined)}
          submit={async () => {
            await read(
              api.DELETE(
                "/api/v1/organizations/{org_id}/conversations/{conversation_id}",
                {
                  params: {
                    path: { org_id: org.id, conversation_id: deleting.id },
                  },
                },
              ),
            );
            removed(deleting.id);
            confirm(undefined);
            state.reload();
          }}
        />
      )}
    </Modal>
  );
}
