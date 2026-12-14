import { useState } from "react";
import {
  Archive,
  FolderInput,
  FolderPlus,
  PenLine,
  Trash2,
  UsersRound,
} from "lucide-react";
import {
  api,
  params,
  read,
  useRequestKey,
  useWork,
  type Org,
  type Model,
  Failure,
  reason,
} from "./client";
import {
  Actions,
  Confirm,
  Feedback,
  Form,
  Loading,
  Modal,
  type Close,
} from "./shared";
import {
  FolderChoice,
  folderTrail,
  useFolders,
  type Directory,
  type Option,
} from "./folders";
import { ScopeSelect, scopeKey, scopeOf } from "./knowledge";
import { useText } from "./i18n";

export type Batch =
  | { docs: Model["Document"][]; folder?: never }
  | { folder: Directory; docs?: never };
export type Filing =
  | { action: "folder" | "rename" | "delete"; node: Directory }
  | { action: "new"; parent?: Directory }
  | { action: "archive" | "release"; batch: Batch }
  | { action: "tags"; docs: Model["Document"][] }
  | { action: "move" | "transfer"; batch: Batch; target?: Directory };

export function audiences(batch: Batch) {
  return new Set((batch.folder ? [batch.folder] : batch.docs).map(scopeKey));
}

type Props = {
  org: Org;
  editors: Option[];
  scope: string;
  close: Close;
  finish: (notice: string, folder?: string) => void;
};
const folderRoute = "/api/v1/organizations/{org_id}/folders/{folder_id}";
const source = (batch: Batch): Model["ResourceBatch"] =>
  batch.folder
    ? { folder_id: batch.folder.id }
    : { document_ids: batch.docs.map((d) => d.id) };

function Selection({ batch }: { batch: Batch }) {
  const { t, number } = useText();
  if (batch.folder) return <strong>{batch.folder.name}</strong>;
  return (
    <div className="selectedTitles">
      <strong>
        {t.documents} · {number(batch.docs.length)}
      </strong>
      <p>{batch.docs.map((d) => d.title).join(", ")}</p>
    </div>
  );
}

export function FilingDialog({
  value,
  set,
  ...props
}: Props & { value: Filing; set: (newValue: Filing) => void }) {
  const { t } = useText(),
    work = useWork();
  const { org, scope, editors, close, finish } = props;
  const createFolder = useRequestKey();
  const parent = value.action === "new" ? value.parent : undefined;
  const [audience, choose] = useState(
    parent
      ? scopeKey(parent)
      : scope.startsWith("t") && editors.some((o) => o.key === scope)
        ? scope
        : "-",
  );
  const writable = editors.some((o) => o.key === audience);
  if (value.action === "move" || value.action === "transfer")
    return (
      <Transfer
        {...props}
        transfer={value.action === "transfer"}
        batch={value.batch}
        target={value.target}
      />
    );
  if (value.action === "release" || value.action === "archive")
    return (
      <Archiving
        {...props}
        batch={value.batch}
        archived={value.action === "archive"}
      />
    );
  if (value.action === "tags") {
    const tags = (data: FormData, key: string) =>
      String(data.get(key) ?? "")
        .split(",")
        .map((token) => token.trim())
        .filter(Boolean);
    return (
      <Modal title={t.editTags} close={close} busy={work.busy}>
        <Form
          submit={(data) =>
            work.run(async () => {
              const add = tags(data, "add"),
                remove = tags(data, "remove");
              if (!add.length && !remove.length) throw new Failure("invalid");
              await read(
                api.PUT("/api/v1/organizations/{org_id}/library/tags", {
                  params: params(org.id),
                  body: {
                    document_ids: value.docs.map((d) => d.id),
                    add,
                    remove,
                  },
                }),
              );
              finish("tagsEdited");
            })
          }
        >
          <Selection batch={{ docs: value.docs }} />
          <label>
            {t.addTags}
            <input name="add" maxLength={660} />
          </label>
          <label>
            {t.removeTags}
            <input name="remove" maxLength={660} list="existingTags" />
          </label>
          <datalist id="existingTags">
            {[...new Set(value.docs.flatMap((d) => d.tags ?? []))].map(
              (tag) => (
                <option key={tag}>{tag}</option>
              ),
            )}
          </datalist>
          <small>{t.tagHelp}</small>
          <Feedback work={work} />
          <Actions busy={work.busy} close={close}>
            {t.save}
          </Actions>
        </Form>
      </Modal>
    );
  }
  if (value.action === "folder") {
    const node = value.node;
    return (
      <Modal title={node.name} close={close}>
        <div className="docActions">
          <button onClick={() => set({ action: "new", parent: node })}>
            <FolderPlus />
            {t.newFolder}
          </button>
          <button onClick={() => set({ action: "rename", node })}>
            <PenLine />
            {t.renameFolder}
          </button>
          <button
            onClick={() => set({ action: "move", batch: { folder: node } })}
          >
            <FolderInput />
            {t.transfer}
          </button>
          {editors.some((o) => o.key !== scopeKey(node)) && (
            <button
              onClick={() =>
                set({ action: "transfer", batch: { folder: node } })
              }
            >
              <UsersRound />
              {t.changeAudience}
            </button>
          )}
          <button
            onClick={() => set({ action: "archive", batch: { folder: node } })}
          >
            <Archive />
            {t.archiveItems}
          </button>
          <button
            className="textDanger"
            onClick={() => set({ action: "delete", node })}
          >
            <Trash2 />
            {t.delete}
          </button>
        </div>
      </Modal>
    );
  }
  if (value.action === "delete") {
    const node = value.node;
    return (
      <Confirm
        title={t.deleteFolder}
        label={t.delete}
        description={node.name}
        close={close}
        submit={async () => {
          await read(
            api.DELETE(folderRoute, {
              params: { path: { org_id: org.id, folder_id: node.id } },
            }),
          );
          finish("folderDeleted", node.parent_id ?? "");
        }}
      />
    );
  }
  const editing = value.action === "rename" ? value.node : undefined;
  return (
    <Modal
      title={editing ? t.renameFolder : t.newFolder}
      close={close}
      busy={work.busy}
    >
      <Form
        submit={(data) =>
          work.run(async () => {
            const name = String(data.get("name") ?? "").trim();
            if (editing) {
              await read(
                api.PUT(folderRoute, {
                  params: { path: { org_id: org.id, folder_id: editing.id } },
                  body: { name },
                }),
              );
              finish("folderSaved");
            } else {
              if (!writable) throw new Failure("invalid");
              const body = {
                name,
                parent_id: parent?.id,
                ...scopeOf(audience),
              };
              const added = await createFolder(org.id, body, (header) =>
                read(
                  api.POST("/api/v1/organizations/{org_id}/folders", {
                    params: { ...params(org.id), header },
                    body,
                  }),
                ),
              );
              finish("folderCreated", added.id);
            }
          })
        }
      >
        <label>
          {t.folderName}
          <input
            name="name"
            required
            maxLength={96}
            defaultValue={editing?.name}
          />
        </label>
        {!editing && (
          <div className="stack">
            <strong>{t.audience}</strong>
            <ScopeSelect
              items={editors}
              value={audience}
              change={choose}
              publishing
              disabled={!!parent || work.busy}
            />
            <small>{t.folderHint}</small>
            <p>
              {t.destination} ·{" "}
              {parent && !parent.root ? parent.name : t.rootFolder}
            </p>
          </div>
        )}
        <Feedback work={work} />
        <Actions
          busy={work.busy}
          close={close}
          disabled={!editing && !writable}
        >
          {t.save}
        </Actions>
      </Form>
    </Modal>
  );
}

function Transfer({
  org,
  batch,
  target,
  transfer,
  editors,
  close,
  finish,
}: Props & { transfer: boolean; batch: Batch; target?: Directory }) {
  const { t, number } = useText(),
    work = useWork(),
    folders = useFolders(org);
  const sourceKeys = audiences(batch);
  const from = editors.filter((o) => sourceKeys.has(o.key));
  const options = transfer
    ? editors.filter((o) => sourceKeys.size !== 1 || !sourceKeys.has(o.key))
    : from;
  const [audience, choose] = useState(
    target ? scopeKey(target) : transfer ? "-" : (from[0]?.key ?? "-"),
  );
  const valid = options.some((o) => o.key === audience);
  const [folder, select] = useState(target?.root ? "" : (target?.id ?? ""));
  const [plan, set] = useState<{ impact: Model["MoveImpact"]; key: string }>();
  const preview = plan?.impact;
  const choices = (folders.value ?? []).filter(
    (f) =>
      f.editable &&
      scopeKey(f) === audience &&
      !folderTrail(folders.value ?? [], f.id).some(
        (p) => p.id === batch.folder?.id,
      ),
  );
  const current = choices.find((f) => f.id === folder);
  const destination = { ...scopeOf(audience), folder_id: folder || null };
  function reset() {
    set(undefined);
    work.clear();
  }
  return (
    <Modal
      title={transfer ? t.changeAudience : t.transfer}
      close={close}
      busy={work.busy}
    >
      <Form
        submit={() =>
          work.run(async () => {
            if (!valid || (folder && !current)) throw new Failure("not_found");
            const body: Model["Move"] = {
              intent: transfer ? "transfer" : "relocate",
              source: source(batch),
              destination,
            };
            if (!plan) {
              set({
                key: crypto.randomUUID(),
                impact: await read(
                  api.POST(
                    "/api/v1/organizations/{org_id}/library/moves/preview",
                    { params: params(org.id), body },
                  ),
                ),
              });
              return;
            }
            try {
              await read(
                api.POST("/api/v1/organizations/{org_id}/library/moves", {
                  params: {
                    ...params(org.id),
                    header: { "Idempotency-Key": plan.key },
                  },
                  body: { ...body, confirmation: plan.impact.confirmation },
                }),
              );
              finish(transfer ? "audienceChanged" : "moved", "");
            } catch (error) {
              // Keep the original proof and retry key when the reply is lost.
              if (!["unavailable", "rate_limit"].includes(reason(error)))
                set(undefined);
              throw error;
            }
          })
        }
      >
        <Selection batch={batch} />
        <div className="stack">
          <small className="audiencePath">
            {t.sourceAudience} · {from.map((o) => o.label).join(", ")}
          </small>
          <strong>{t.destination}</strong>
          {transfer && (
            <ScopeSelect
              items={options}
              value={audience}
              publishing
              disabled={work.busy}
              change={(value) => {
                choose(value);
                select("");
                reset();
              }}
            />
          )}
          {valid &&
            (folders.value ? (
              <FolderChoice
                items={choices}
                folder={folder}
                disabled={work.busy}
                change={(id) => {
                  select(id);
                  reset();
                }}
                root={t.rootFolder}
              />
            ) : (
              <Loading state={folders} />
            ))}
        </div>
        {preview && (
          <div role="status" className="impact">
            <p>
              {t.folders} · {number(preview.folders)}　{t.documents} ·{" "}
              {number(preview.documents)}
            </p>
            <dl>
              <div>
                <dt>{t.gainAccess}</dt>
                <dd>{number(preview.gained)}</dd>
              </div>
              <div>
                <dt>{t.loseAccess}</dt>
                <dd>{number(preview.lost)}</dd>
              </div>
            </dl>
            {!!preview.removed_notes && (
              <p className="error">
                {t.noteChanges} · {number(preview.removed_notes)}
              </p>
            )}
            {!!preview.attachments && (
              <p>
                {t.attachmentsTitle} · {number(preview.attachments)}　
                {t.attachmentOriginals} · {number(preview.originals ?? 0)}
              </p>
            )}
            {!!preview.outgoing_links && (
              <p>
                {t.outgoingLinks} · {number(preview.outgoing_links)}.{" "}
                {t.separateAccess}
              </p>
            )}
            <p>{preview.changes_audience ? t.moveWarning : t.scopeUnchanged}</p>
            {preview.changes_audience && <p>{t.incomingLinks}</p>}
            <small>{t.planUntil}</small>
          </div>
        )}
        <Feedback work={work} />
        {folders.value && (
          <Actions busy={work.busy} close={close} disabled={!valid}>
            {preview
              ? transfer
                ? t.confirmAudience
                : t.confirmMove
              : t.previewAccess}
          </Actions>
        )}
      </Form>
    </Modal>
  );
}
function Archiving({
  org,
  batch,
  archived,
  close,
  finish,
}: Props & { batch: Batch; archived: boolean }) {
  const { t, number } = useText(),
    work = useWork();
  const [reindex, allow] = useState(false);
  const [plan, setPlan] = useState<Model["PurgeImpact"]>();
  const [accepted, accept] = useState(false);
  const send = useRequestKey();
  const selection = source(batch);
  if (plan)
    return (
      <Modal
        key="purge"
        title={t.permanentDeletion}
        close={close}
        busy={work.busy}
      >
        <Form
          submit={() => {
            if (!accepted) return;
            void work.run(async () => {
              const body = { ...selection, confirmation: plan.confirmation };
              try {
                await send("purge", body, (header) =>
                  read(
                    api.POST("/api/v1/organizations/{org_id}/library/purges", {
                      params: { ...params(org.id), header },
                      body,
                    }),
                  ),
                );
                finish("archivePurged", "");
              } catch (error) {
                if (reason(error) === "preview_required") {
                  setPlan(undefined);
                  accept(false);
                  throw new Failure("purgeExpired");
                }
                throw error;
              }
            });
          }}
        >
          <div className="impact">
            <Selection batch={batch} />
            <dl>
              <div>
                <dt>{t.folders}</dt>
                <dd>{number(plan.folders)}</dd>
              </div>
              <div>
                <dt>{t.documents}</dt>
                <dd>{number(plan.documents)}</dd>
              </div>
            </dl>
            <small>{t.planUntil}</small>
          </div>
          <p>{t.purgeWarning}</p>
          <label className="check">
            <input
              type="checkbox"
              required
              disabled={work.busy}
              checked={accepted}
              onChange={(event) => accept(event.target.checked)}
            />
            {t.purgeCheck}
          </label>
          <Feedback work={work} />
          <Actions busy={work.busy} close={close} danger disabled={!accepted}>
            {t.purgeConfirm}
          </Actions>
        </Form>
      </Modal>
    );
  return (
    <Modal
      title={archived ? t.archiveTitle : t.archiveActions}
      close={close}
      busy={work.busy}
    >
      <Form
        submit={() =>
          work.run(async () => {
            try {
              const body = { ...selection, archived, reindex };
              await send("archive", body, (header) =>
                read(
                  api.PUT("/api/v1/organizations/{org_id}/library/archive", {
                    params: { ...params(org.id), header },
                    body,
                  }),
                ),
              );
              finish(archived ? "archiveSaved" : "archiveReleased", "");
            } catch (e) {
              if (e instanceof Failure && e.message === "archive_reindex")
                allow(true);
              throw e;
            }
          })
        }
      >
        <Selection batch={batch} />
        <p>{archived ? t.archiveHint : t.releaseHint}</p>
        <Feedback work={work} />
        <Actions busy={work.busy} close={close}>
          {archived
            ? t.archiveItems
            : reindex
              ? t.reindexArchive
              : t.releaseItems}
        </Actions>
      </Form>
      {!archived && (
        <div className="divider">
          <button
            type="button"
            className="textDanger"
            disabled={work.busy}
            onClick={() =>
              work.run(async () => {
                setPlan(
                  await read(
                    api.POST(
                      "/api/v1/organizations/{org_id}/library/purges/preview",
                      {
                        params: params(org.id),
                        body: selection,
                      },
                    ),
                  ),
                );
              })
            }
          >
            <Trash2 />
            {t.reviewDeletion}
          </button>
        </div>
      )}
    </Modal>
  );
}
