import { useState } from "react";
import { ChevronDown, ChevronRight, Link2 } from "lucide-react";
import { api, read, useLoad, type Model } from "./client";
import { useText } from "./i18n";
import { Pager, Passage, useRefresh } from "./knowledge";
import { Loading } from "./shared";

type Context = {
  org: string;
  source: string;
  scope: Model["Selection"];
};

function useReferences({ org, source, scope }: Context, page: number) {
  const links = useLoad(
    () =>
      read(
        api.POST(
          "/api/v1/organizations/{org_id}/citations/{passage_id}/references",
          {
            params: {
              path: { org_id: org, passage_id: source },
              query: { offset: page * 10 },
            },
            body: scope,
          },
        ),
      ),
    JSON.stringify([org, source, scope, page]),
  );
  useRefresh(links.reload);
  return links;
}

export function DitaLinks(context: Context) {
  const { t, number } = useText();
  const [page, move] = useState(0);
  const [active, expand] = useState("");
  const links = useReferences(context, page);
  if (!links.value) return links.error ? <Loading state={links} /> : null;
  if (!links.value.total) return null;
  return (
    <section className="ditaLinks" aria-label={t.ditaLinks}>
      <h4>
        <Link2 size={16} aria-hidden="true" />
        {t.ditaLinks}
      </h4>
      {links.value.items.map((item) => {
        const open = active === item.id;
        const Icon = open ? ChevronDown : ChevronRight;
        return (
          <div key={item.id}>
            <button
              type="button"
              className="link"
              aria-expanded={open}
              onClick={() => expand(open ? "" : item.id)}
            >
              <Icon size={16} aria-hidden="true" />
              <span>{item.title}</span>
              <small>
                {t.version} {number(item.version)}
                {item.preview_only && " · " + t.previewOnly}
              </small>
            </button>
            {open && <Target {...context} page={page} target={item.id} />}
          </div>
        );
      })}
      <Pager
        page={page}
        move={(n) => {
          expand("");
          move(n);
        }}
        more={links.value.total > (page + 1) * 10}
      />
    </section>
  );
}

function Target({
  page,
  target,
  ...context
}: Context & { page: number; target: string }) {
  // The target may have moved or expired since the list was displayed.
  // Refresh the complete link in its scope before revealing the text.
  const links = useReferences(context, page);
  if (!links.value) return <Loading state={links} />;
  const source = links.value.items.find((item) => item.id === target);
  if (!source) return null;
  return <Passage value={source} orgId={context.org} />;
}
