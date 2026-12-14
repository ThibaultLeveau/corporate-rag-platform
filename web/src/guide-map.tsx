import { useRef } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { useText, type Lang } from "./i18n";
import { SearchBox } from "./shared";
import { normalize } from "./guide-search";
import { interfaceLabel, replay } from "./guide-actions";
import { referenceText, type Operation } from "./guide-reference";
import operations from "./reference.json";

const fr = {
  query: "Écran, action ou opération",
  filter: "Déclenchement",
  all: "Tous les appels",
  action: "Action utilisateur",
  automatic: "Automatique",
  api: "API uniquement",
  task: "Écran et action",
  operation: "Opération",
  access: "Accès et reprise",
  of: "sur",
  empty: "Aucune opération ne correspond à ces critères.",
  clear: "Effacer les filtres",
  conditions: "Déclenchement et reprise",
  read: [
    "Consultation",
    "Vous pouvez répéter la demande. Les droits et le résultat peuvent évoluer entre deux appels.",
  ],
  check: [
    "Vérifier l’état",
    "Après une interruption, vérifiez l’état de la ressource et les préconditions de l’opération avant toute nouvelle demande.",
  ],
  required: [
    "Clé obligatoire",
    "Idempotency-Key est obligatoire. Utilisez un UUID par action. Après une coupure, conservez la même clé et les mêmes données avec le même compte.",
  ],
  optional: [
    "Clé facultative",
    "Fournissez un UUID dans Idempotency-Key dès le premier appel pour permettre une reprise. Conservez la clé, les données et le compte après une coupure.",
  ],
  either: [
    "Clé ou request_id",
    "Fournissez un UUID dans Idempotency-Key ou request_id. Les deux valeurs doivent être identiques. Pour reprendre, répétez la même demande avec le même compte et le même UUID.",
  ],
  part: [
    "Partie identique",
    "Relisez missing. Renvoyez la partie manquante avec le même numéro, les mêmes octets et la même empreinte X-Part-SHA256.",
  ],
  revision: [
    "Dernière révision",
    "Renvoyez la dernière sauvegarde à l’identique, révision comprise. Après une autre modification, relisez le brouillon et comparez les textes avant de sauvegarder.",
  ],
} as const;

const copy = {
  fr,
  en: {
    query: "Screen, action or operation",
    filter: "Trigger",
    all: "All calls",
    action: "User action",
    automatic: "Automatic",
    api: "API only",
    task: "Screen and action",
    operation: "Operation",
    access: "Access and retry",
    of: "of",
    empty: "No operations match these filters.",
    clear: "Clear filters",
    conditions: "Trigger and retry",
    read: [
      "Read",
      "You can repeat this request. Access and results may change between calls.",
    ],
    check: [
      "Check state",
      "After an interruption, check the resource state and operation preconditions before sending another request.",
    ],
    required: [
      "Key required",
      "Idempotency-Key is required. Use one UUID per action. After an interruption, keep the same key, data and account.",
    ],
    optional: [
      "Optional key",
      "Supply a UUID in Idempotency-Key on the first request to support retries. Keep the same key, data and account after an interruption.",
    ],
    either: [
      "Key or request_id",
      "Supply a UUID in Idempotency-Key or request_id. If you send both they must match. Retry the same request with the same account and UUID.",
    ],
    part: [
      "Identical part",
      "Check missing. Resend the missing part with the same number, bytes and X-Part-SHA256 digest.",
    ],
    revision: [
      "Last revision",
      "Resend the most recent save unchanged, including the revision. After another edit, read the draft and compare the text before saving.",
    ],
  },
} satisfies Record<
  Lang,
  {
    [K in keyof typeof fr]: (typeof fr)[K] extends string
      ? string
      : readonly [string, string];
  }
>;

function describe(op: Operation, { lang, t }: ReturnType<typeof useText>) {
  const { mode, area, labels } = interfaceLabel(op, t);
  const c = copy[lang];
  const controls = labels.filter((label) => label !== area).join(" · ");
  return {
    mode,
    area: area || c.api,
    action: controls || op[lang],
    rule: c[replay(op)],
  };
}

export function OperationInfo({ operation }: { operation: Operation }) {
  const language = useText();
  const c = copy[language.lang];
  const row = describe(operation, language);
  return (
    <section className="operationInfo" aria-labelledby="retry-heading">
      <h3 id="retry-heading">{c.conditions}</h3>
      <span className="guideType">operationId · {operation.operationId}</span>
      <p>
        {row.mode === "api" ? (
          c.api
        ) : (
          <>
            {c[row.mode]} · {row.area} › {row.action}
          </>
        )}
      </p>
      <p>{row.rule[1]}</p>
      <a href="#guide-interface">{referenceText[language.lang].interfaceMap}</a>
    </section>
  );
}

const modes = ["all", "action", "automatic", "api"] as const;
type Filter = { query: string; mode: (typeof modes)[number]; page: number };
export const initialMap: Filter = { query: "", mode: "all", page: 0 };
const pageSize = 10;

export function InterfaceMap({
  role,
  filter,
  update,
}: {
  role: (value: string) => string;
  filter: Filter;
  update: (value: Filter) => void;
}) {
  const language = useText();
  const { lang, t, number } = language;
  const c = copy[lang];
  const intro = referenceText[lang];
  const box = useRef<HTMLDivElement>(null);
  const words = normalize(filter.query.trim()).split(/\s+/);
  const matches = operations.flatMap((op) => {
    const row = describe(op, language);
    if (filter.mode !== "all" && filter.mode !== row.mode) return [];
    const access = role(op.role);
    const text = normalize(
      [
        op[lang],
        op.id,
        op.operationId,
        op.route,
        op.status,
        ...op.inputs.map((input) => input.name),
        access,
        row.area,
        row.action,
        c[row.mode],
        row.rule[0],
      ].join(" "),
    );
    return words.every((word) => text.includes(word))
      ? [{ op, ...row, access }]
      : [];
  });
  const start = filter.page * pageSize;
  const page = matches.slice(start, start + pageSize);

  return (
    <>
      <p>{intro.mapText}</p>
      <div
        className="mapFilters"
        ref={box}
        onKeyDown={(event) => {
          if (
            event.key === "Enter" &&
            event.target instanceof HTMLInputElement &&
            matches.length === 1 &&
            matches[0]
          ) {
            event.preventDefault();
            location.hash = matches[0].op.id;
          }
        }}
      >
        <SearchBox
          label={c.query}
          value={filter.query}
          change={(query) => update({ ...filter, query, page: 0 })}
          maxLength={240}
        />
        <select
          aria-label={c.filter}
          value={filter.mode}
          onChange={(event) => {
            const mode = modes.find((value) => value === event.target.value);
            if (mode) update({ ...filter, mode, page: 0 });
          }}
        >
          {modes.map((value) => (
            <option value={value} key={value}>
              {c[value]}
            </option>
          ))}
        </select>
      </div>
      {page.length ? (
        <>
          <div className="mapPages">
            <span role="status">
              {number(start + 1)}–{number(start + page.length)} {c.of}{" "}
              {number(matches.length)}
            </span>
            {matches.length > pageSize && (
              <>
                <button
                  aria-label={t.previous}
                  disabled={!filter.page}
                  onClick={() => update({ ...filter, page: filter.page - 1 })}
                >
                  <ChevronLeft />
                </button>
                <button
                  aria-label={t.next}
                  disabled={start + pageSize >= matches.length}
                  onClick={() => update({ ...filter, page: filter.page + 1 })}
                >
                  <ChevronRight />
                </button>
              </>
            )}
          </div>
          <table className="actionMap" aria-label={intro.interfaceMap}>
            <thead>
              <tr>
                <th scope="col">{c.task}</th>
                <th scope="col">{c.operation}</th>
                <th scope="col">{c.access}</th>
              </tr>
            </thead>
            <tbody>
              {page.map(({ op, access, mode, action, area, rule }) => (
                <tr key={op.id}>
                  <th scope="row">
                    <small>
                      {area}
                      {mode === "automatic" && " · " + c.automatic}
                    </small>
                    <a href={"#" + op.id}>{action}</a>
                  </th>
                  <td>
                    <span className="guideMethod">
                      {op.route.split(" ")[0]}
                    </span>
                    <span className="guideType">{op.id}</span>
                  </td>
                  <td>
                    {access}
                    <small>{rule[0]}</small>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      ) : (
        <div className="bookEmpty">
          <p role="status">{c.empty}</p>
          <button
            onClick={() => {
              update(initialMap);
              box.current?.querySelector("input")?.focus();
            }}
          >
            {c.clear}
          </button>
        </div>
      )}
    </>
  );
}
