import { useId, useRef, useState } from "react";
import {
  api,
  read,
  reason,
  useLoad,
  useWork,
  type Model,
  type Org,
} from "./client";
import { useText } from "./i18n";
import { useRefresh } from "./knowledge";
import {
  Actions,
  Confirm,
  Feedback,
  Form,
  Loading,
  Modal,
  type Close,
} from "./shared";

const route =
  "/api/v1/organizations/{org_id}/documents/{document_id}/versions/{version}/note";

export function VersionNote({
  org,
  doc,
  version,
  close,
  saved,
}: {
  org: Org;
  doc: Model["Document"];
  version: number;
  close: Close;
  saved: (present: boolean) => void;
}) {
  const { t, number } = useText();
  const work = useWork();
  const hint = useId();
  const input = useRef<HTMLTextAreaElement>(null);
  const [edit, write] = useState<Model["VersionNote"]>();
  const [dialog, confirm] = useState<"exit" | { clear: string | null }>();
  const params = { path: { org_id: org.id, document_id: doc.id, version } };
  const load = () => read(api.GET(route, { params }));
  const note = useLoad(load, [org.id, doc.id, version].join("/"));
  const lost = [work.error, note.error].some((code) =>
    ["unauthorized", "forbidden", "not_found"].includes(code),
  );
  useRefresh(() => {
    if (!lost && !work.busy) note.reload();
  });
  const latest = note.value;
  const text = edit?.text ?? latest?.text ?? "";
  const value = text.trim() || null;
  const dirty = !!edit && value !== latest?.text;
  const conflict = dirty && edit?.revision !== latest?.revision;
  const exit = () => {
    if (dirty && !lost) confirm("exit");
    else close();
  };
  function submit(content: string | null) {
    confirm(undefined);
    if (!latest || lost || conflict) return;
    const revision =
      typeof dialog === "object" ? dialog.clear : latest.revision;
    void work.run(async () => {
      try {
        const result = await read(
          api.PUT(route, {
            params,
            body: { revision, text: content },
          }),
        );
        saved(!!result.text);
      } catch (error) {
        // A lost response may have followed a commit. Never rebase local
        // changes until we know which revision was actually written.
        if (
          reason(error) === "note_conflict" ||
          reason(error) === "unavailable"
        ) {
          const current = await load();
          if (current.text === content) {
            saved(!!current.text);
            return;
          }
          note.setValue(current);
          if (edit && current.revision !== latest.revision && content !== null)
            return;
        }
        throw error;
      }
    });
  }
  return (
    <Modal
      title={t.versionNote + " · v" + number(version)}
      busy={work.busy}
      close={exit}
    >
      {lost ? (
        <p role="alert">{t.noteUnavailable}</p>
      ) : !latest ? (
        <Loading state={note} />
      ) : (
        <div className="versionNote">
          <Form
            submit={() => {
              if (dirty && value) submit(value);
            }}
          >
            <strong>{doc.title}</strong>
            <p id={hint}>{t.noteHint}</p>
            <label>
              {t.noteLabel}
              <textarea
                ref={input}
                rows={5}
                maxLength={1000}
                value={text}
                aria-describedby={hint}
                disabled={work.busy}
                onChange={(event) => {
                  write({
                    revision:
                      edit?.revision === undefined
                        ? latest.revision
                        : edit.revision,
                    text: event.target.value,
                  });
                  work.clear();
                }}
              />
            </label>
            {conflict && (
              <div className="currentNote">
                <strong role="alert">{t.note_conflict}</strong>
                <span>{t.noteReopen}</span>
                <b>{t.noteCurrent}</b>
                <p>{latest.text ?? t.noteEmpty}</p>
                <button
                  type="button"
                  onClick={() => {
                    write({ revision: latest.revision, text });
                    work.clear();
                    input.current?.focus();
                  }}
                >
                  {t.noteResume}
                </button>
              </div>
            )}
            <Feedback work={work} />
            <div className="noteActions">
              {latest.text && !dirty && (
                <button
                  className="textDanger"
                  type="button"
                  disabled={work.busy}
                  onClick={() => confirm({ clear: latest.revision })}
                >
                  {t.noteClear}
                </button>
              )}
              <Actions
                close={exit}
                busy={work.busy}
                disabled={!dirty || !value || conflict}
              >
                {t.save}
              </Actions>
            </div>
          </Form>
        </div>
      )}
      {!lost && dialog === "exit" && (
        <Confirm
          title={t.draftExit}
          description={t.noteLost}
          label={t.draftLeave}
          close={() => confirm(undefined)}
          submit={async () => close()}
        />
      )}
      {!lost && latest && typeof dialog === "object" && (
        <Confirm
          title={t.noteClearTitle}
          description={t.noteClearInfo}
          label={t.noteClear}
          close={() => confirm(undefined)}
          submit={async () => submit(null)}
        />
      )}
    </Modal>
  );
}
