import { useText } from "./i18n";
import operations from "./reference.json";

export const referenceText = {
  fr: {
    topics: "Guides pratiques",
    prepare: "Préparer les exemples",
    credentials: "Ouvrir une session",
    errors: "Comprendre un refus",
    python: "Tester le parcours en Python",
    client: "Compatibilité et pagination",
    access: "Organisations et périmètres",
    providers: "Modèles et clés",
    folders: "Dossiers et déplacements",
    files: "Formats et intégrité des fichiers",
    imports: "Imports par lot",
    recognition: "OCR et validation",
    articles: "Brouillons et articles",
    index: "Indexation et diagnostic",
    versions: "Comparer et restaurer",
    reviews: "Révision et expiration",
    retrieval: "Recherche et citations",
    checks: "Questions témoins",
    related: "Opérations associées",
    guide: "Guide",
    path: "Chemin",
    query: "Requête",
    body: "Corps JSON",
    header: "En-tête",
    binary: "Corps binaire",
    field: "Champ",
    type: "Type",
    source: "Emplacement",
    presence: "Présence",
    required: "Obligatoire",
    optional: "Facultatif",
    operationGroups: {
      health: "Session et disponibilité",
      organizations: "Organisations et accès",
      defaults: "Paramètres et modèles",
      get_import_limits: "Quotas et imports",
      get_capture: "OCR et validation",
      list_folders: "Bibliothèque",
      list_documents: "Documents",
      ingestion_queue: "Indexation",
      list_maintenance: "Révisions",
      list_versions: "Versions",
      list_article_templates: "Articles",
      replace_document: "Publication et sources",
      search: "Recherche et réponses",
      get_citation: "Citations et conversations",
    },
  },
  en: {
    topics: "Practical guides",
    prepare: "Prepare the examples",
    credentials: "Start a session",
    errors: "Understand a denial",
    python: "Test the Python workflow",
    client: "Compatibility and pagination",
    access: "Organizations and scopes",
    providers: "Models and keys",
    folders: "Folders and moves",
    files: "File formats and integrity",
    imports: "Batch imports",
    recognition: "OCR and review",
    articles: "Drafts and articles",
    index: "Indexing and diagnostics",
    versions: "Compare and restore",
    reviews: "Reviews and expiry",
    retrieval: "Search and citations",
    checks: "Test questions",
    related: "Related operations",
    guide: "Guide",
    path: "Path",
    query: "Query",
    body: "JSON body",
    header: "Header",
    binary: "Binary body",
    field: "Field",
    type: "Type",
    source: "Location",
    presence: "Presence",
    required: "Required",
    optional: "Optional",
    operationGroups: {
      health: "Session and availability",
      organizations: "Organizations and access",
      defaults: "Settings and models",
      get_import_limits: "Quotas and imports",
      get_capture: "OCR and review",
      list_folders: "Library",
      list_documents: "Documents",
      ingestion_queue: "Indexing",
      list_maintenance: "Reviews",
      list_versions: "Versions",
      list_article_templates: "Articles",
      replace_document: "Publishing and sources",
      search: "Search and answers",
      get_citation: "Citations and conversations",
    },
  },
};

export type Topic = {
  id: string;
  title: string;
  sections: { heading?: string; text: string[]; code?: string }[];
  links: string[];
};

export type Operation = (typeof operations)[number];

export function TopicPage({ topic }: { topic: Topic }) {
  const { lang } = useText(),
    c = referenceText[lang];
  return (
    <>
      {topic.sections.map((part) => (
        <section key={part.heading ?? part.text[0]} className="guideSection">
          {part.heading && <h2>{part.heading}</h2>}
          {part.text.map((p) => (
            <p key={p}>{p}</p>
          ))}
          {part.code && <pre>{part.code}</pre>}
        </section>
      ))}
      <section className="guideSection">
        <h2>{c.related}</h2>
        <ul className="guideLinks">
          {topic.links.map((id) => {
            const op = operations.find((item) => item.id === id);
            return (
              op && (
                <li key={id}>
                  <a href={"#" + id}>{op[lang]}</a>
                </li>
              )
            );
          })}
        </ul>
      </section>
    </>
  );
}

export function ParameterList({ operation }: { operation: Operation }) {
  const { lang } = useText(),
    c = referenceText[lang];
  return (
    <table className="guideInputs" aria-labelledby="parameters">
      <thead>
        <tr>
          <th scope="col">{c.field}</th>
          <th scope="col">{c.type}</th>
          <th scope="col">{c.source}</th>
          <th scope="col">{c.presence}</th>
        </tr>
      </thead>
      <tbody>
        {operation.inputs.map(({ name, type, required, source }) => (
          <tr key={source + ":" + name} data-field={name}>
            <th scope="row">{name}</th>
            <td className="guideType">{type}</td>
            <td>
              {source === "path"
                ? c.path
                : source === "query"
                  ? c.query
                  : source === "header"
                    ? c.header
                    : source === "binary"
                      ? c.binary
                      : c.body}
            </td>
            <td className={required ? "guideRequired" : undefined}>
              {required ? c.required : c.optional}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
