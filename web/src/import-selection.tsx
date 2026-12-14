import { useState, useRef } from "react";
import { CloudUpload, X } from "lucide-react";
import { api, Failure, read, useWork, type Model } from "./client";
import { PickFiles } from "./import-controls";
import {
  dropped,
  evaluateFiles,
  manifest,
  pastedImage,
  type LocalSet,
  type SelectionPolicy,
} from "./import-files";
import { useText, message } from "./i18n";
import { Actions, Feedback, Form, Modal, type Close } from "./shared";

export function useSelection(policy: SelectionPolicy, initial?: LocalSet) {
  const [selection, pick] = useState<LocalSet>(
    () => initial ?? { files: [], archive: false },
  );
  // Several inputs can arrive before React renders the previous selection.
  const latest = useRef(selection);
  const [id, renew] = useState(() => crypto.randomUUID());
  const reset = () => renew(crypto.randomUUID());
  function update(value: LocalSet) {
    latest.current = value;
    pick(value);
    reset();
  }
  return {
    selection,
    current: () => latest.current,
    update,
    id,
    reset,
    review: evaluateFiles(selection, policy),
    policy,
  };
}

type Input = ReturnType<typeof useSelection>;

export function Selection({
  input,
  work,
  append = false,
  existing = [],
}: {
  input: Input;
  work: ReturnType<typeof useWork>;
  append?: boolean;
  existing?: string[];
}) {
  const { t, number, fileSize } = useText();
  const [dragging, drag] = useState(false);
  const zone = useRef<HTMLDivElement>(null);
  const {
    selection,
    review,
    update,
    policy: {
      limits,
      inline_mib: inline,
      large_formats: largeFormats,
      archives,
      archive_mib: archiveLimit,
    },
  } = input;
  function choose(readSelection: () => LocalSet) {
    if (work.busy) return;
    work.clear();
    try {
      add(readSelection());
    } catch (e) {
      work.report(e);
    }
  }
  function add(incoming: LocalSet) {
    const selection = input.current();
    if (
      (incoming.archive && (append || selection.files.length > 0)) ||
      selection.archive
    )
      throw new Failure("separateArchive");
    if (selection.files.length + incoming.files.length > 500)
      throw new Failure("import_limit");
    update({
      files: [...selection.files, ...incoming.files],
      archive: incoming.archive,
    });
    if (incoming.archive) zone.current?.focus();
  }
  const count = review.accepted.files.length;
  const hasSelection = selection.files.length > 0;
  const archive = selection.archive && hasSelection;
  return (
    <>
      <div
        className={"batchDrop" + (dragging ? " selected" : "")}
        role="group"
        aria-label={t.fileZone}
        tabIndex={0}
        ref={zone}
        onPaste={(e) => {
          if (work.busy || !e.clipboardData.files.length) return;
          e.preventDefault();
          const files = Array.from(e.clipboardData.files);
          choose(() =>
            pastedImage(files, [
              ...existing,
              ...input.current().files.map((f) => f.path),
            ]),
          );
        }}
        onDragOver={(e) => {
          e.preventDefault();
          drag(true);
        }}
        onDragLeave={() => drag(false)}
        onDrop={(e) => {
          e.preventDefault();
          drag(false);
          if (!work.busy)
            void work.run(async () => add(await dropped(e.dataTransfer)));
        }}
      >
        {!archive && (
          <>
            <CloudUpload size={27} aria-hidden="true" />
            <strong>
              {append || hasSelection ? t.addSelection : t.batchDrop}
            </strong>
            {(!hasSelection || append) && <span>{t.pasteHint}</span>}
            <PickFiles
              onPick={(value) => choose(() => value)}
              disabled={work.busy}
              archives={archives}
              resume={append || hasSelection}
            />
            <small>
              {number(limits.batch_files)}{" "}
              {limits.batch_files === 1 ? t.batchFile : t.batchFiles} ·{" "}
              {number(limits.batch_mib)} {t.mib} {t.perBatch} ·{" "}
              {number(limits.file_mib)} {t.mib} {t.perFile}
              {limits.file_mib > inline && (
                <>
                  {" "}
                  ({largeFormats.join(", ").toUpperCase()})<br />
                  {t.otherFileLimit} · {number(inline)} {t.mib}
                </>
              )}
            </small>
          </>
        )}
        {!append && (!hasSelection || archive) && (
          <small>
            {archives.join(", ").toUpperCase()} · {number(archiveLimit)} {t.mib}{" "}
            · {number(limits.batch_mib)} {t.mib} {t.expandedLimit} ·{" "}
            {number(limits.batch_files)}{" "}
            {limits.batch_files === 1 ? t.batchFile : t.batchFiles}
          </small>
        )}
      </div>
      {selection.files.length > 0 && (
        <div className="batchSelection">
          <div className="row split">
            <strong aria-live="polite">
              {number(count)} {count === 1 ? t.batchFile : t.batchFiles} ·{" "}
              {fileSize(review.size)}
            </strong>
            <button
              type="button"
              disabled={work.busy}
              className="textButton"
              onClick={() => {
                update({ files: [], archive: false });
                work.clear();
                zone.current?.focus();
              }}
            >
              {t.clearLocal}
            </button>
          </div>
          {(review.hidden > 0 || review.invalid > 0) && (
            <div className="ignoredRows" role="status">
              {review.hidden > 0 && (
                <span>
                  {t.hiddenEntries} · {number(review.hidden)}
                </span>
              )}
              {review.invalid > 0 && (
                <span>
                  {t.unsafeEntries} · {number(review.invalid)}
                </span>
              )}
            </div>
          )}
          {review.rows.length > 0 && (
            <ul>
              {review.rows.map(({ item, index, issue, extension }) => (
                <li key={index}>
                  <div>
                    <strong>{item.path}</strong>
                    <small>
                      {extension?.toUpperCase()} · {fileSize(item.file.size)}
                    </small>
                    {issue && (
                      <small className="batchIssue">
                        {t.skippedItem} · {message(t, issue)}
                      </small>
                    )}
                  </div>
                  <button
                    type="button"
                    disabled={work.busy}
                    className="icon"
                    aria-label={t.removeLocal + " · " + item.path}
                    onClick={() => {
                      update({
                        archive: false,
                        files: selection.files.filter((_, i) => i !== index),
                      });
                      work.clear();
                      zone.current?.focus();
                    }}
                  >
                    <X size={16} />
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </>
  );
}

export function AddFiles({
  batch,
  path,
  policy,
  close,
  complete,
}: {
  batch: Model["BatchDetails"];
  path: { org_id: string; batch_id: string };
  policy: SelectionPolicy;
  close: Close;
  complete: (updated: Model["BatchDetails"], local: LocalSet) => void;
}) {
  const { t } = useText();
  const input = useSelection(policy);
  const work = useWork();
  const chosen = input.review.accepted;
  async function submit() {
    const files = await manifest(chosen.files, policy.limits);
    const updated = await read(
      api.POST("/api/v1/organizations/{org_id}/imports/{batch_id}/items", {
        params: { path, header: { "Idempotency-Key": input.id } },
        body: { files },
      }),
    );
    complete(updated, chosen);
  }
  return (
    <Modal title={t.addSelection} busy={work.busy} close={close}>
      <Form submit={() => work.run(submit)}>
        <Selection
          input={input}
          work={work}
          append
          existing={batch.items.map((i) => i.path)}
        />
        <Feedback work={work} />
        <Actions close={close} busy={work.busy} disabled={!chosen.files.length}>
          {t.addToBatch}
        </Actions>
      </Form>
    </Modal>
  );
}
