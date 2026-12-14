import { useState } from "react";
import { HardDrive, FileArchive, FolderOpen, Files } from "lucide-react";
import {
  api,
  params,
  read,
  useLoad,
  useWork,
  type Org,
  type Model,
} from "./client";
import { Feedback, Loading, Form, Submit } from "./shared";
import { useText } from "./i18n";
import { archiveExtensions } from "./contract";
import { asFiles, archiveExtension, type LocalSet } from "./import-files";
import "./imports.css";

const endpoint = "/api/v1/organizations/{org_id}/import-limits";
const fields = [
  ["storage_mib", "limitStorage", 1048576],
  ["file_mib", "limitFile", 64],
  ["batch_files", "limitCount", 500],
  ["batch_mib", "limitBatch", 1024],
] as const;

export function ImportPolicy({ org }: { org: Org }) {
  const { t, number } = useText();
  const state = useLoad(
    () => read(api.GET(endpoint, { params: params(org.id) })),
    org.id,
  );
  const work = useWork();
  const [draft, set] = useState<Model["ImportLimits"]>();
  const saved = state.value;
  if (!saved) return <Loading state={state} />;
  const value = draft ?? saved.limits;
  const usage = saved.used_bytes / 1048576;
  return (
    <section className="box padded storagePolicy">
      <h2 className="row">
        <HardDrive />
        {t.limitTitle}
      </h2>
      <Form
        submit={() =>
          void work.run(async () => {
            state.setValue(
              await read(
                api.PUT(endpoint, { params: params(org.id), body: value }),
              ),
            );
            set(undefined);
            work.setNotice("saved");
          })
        }
      >
        <div className="quotaUsage">
          <div className="row split">
            <strong>{t.limitUsage}</strong>
            <span>
              {number(usage)} / {number(saved.limits.storage_mib)} {t.mib}
            </span>
          </div>
          <progress
            value={usage}
            max={saved.limits.storage_mib}
            aria-label={t.limitUsage}
          />
          <small>
            {t.limitStaged} · {number(saved.staged_bytes / 1048576)} {t.mib}
          </small>
        </div>
        <div className="two">
          {fields.map(([key, label, maximum]) => (
            <label key={key}>
              {t[label]}
              <input
                type="number"
                value={value[key] || ""}
                min={1}
                required
                max={maximum}
                step={1}
                disabled={work.busy}
                onChange={(event) => {
                  set({ ...value, [key]: Number(event.target.value) });
                  work.clear();
                }}
              />
            </label>
          ))}
        </div>
        {value.file_mib > 8 && <small>{t.extendedPolicy}</small>}
        <small>
          {usage > value.storage_mib ? (
            <span role="alert" className="error">
              {t.limitWarn}
            </span>
          ) : (
            t.limitHelp
          )}
        </small>
        <div className="row split">
          <Feedback work={work} />
          <div className="end">
            <Submit busy={work.busy} disabled={!draft}>
              {t.saveLimits}
            </Submit>
          </div>
        </div>
      </Form>
    </section>
  );
}

export function PickFiles({
  onPick,
  disabled,
  resume = false,
  archives = archiveExtensions,
}: {
  onPick: (selection: LocalSet) => void;
  disabled: boolean;
  resume?: boolean;
  archives?: readonly string[];
}) {
  const { t } = useText();
  return (
    <div className="pickSources">
      {(
        [
          ["files", Files, t.browse],
          ["directory", FolderOpen, t.pickDirectory],
          ["archive", FileArchive, t.pickArchive],
        ] as const
      ).map(([type, Icon, label]) =>
        (type === "archive" && resume) ||
        (type === "directory" &&
          !("webkitdirectory" in HTMLInputElement.prototype)) ? null : (
          <label key={type} className="pickSource">
            <Icon size={17} />
            {label}
            <input
              aria-label={label}
              type="file"
              disabled={disabled}
              multiple={type !== "archive"}
              accept={
                type === "archive"
                  ? archives.map((ext) => "." + ext).join(",")
                  : undefined
              }
              ref={(node) => {
                if (node && type === "directory")
                  node.setAttribute("webkitdirectory", "");
              }}
              onChange={(e) => {
                const files = asFiles(Array.from(e.target.files ?? []));
                if (files.length)
                  onPick({
                    files,
                    archive:
                      type === "archive" ||
                      (files.length === 1 &&
                        type === "files" &&
                        Boolean(archiveExtension(files[0]?.path ?? ""))),
                  });
                e.target.value = "";
              }}
            />
          </label>
        ),
      )}
    </div>
  );
}
