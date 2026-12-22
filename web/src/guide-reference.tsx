import { useText } from "./i18n";
import operations from "./reference.json";

export const referenceText = {
  fr: {
    topics: "Guides pratiques",
    library: "Parcours illustrés · Bibliothèque et ingestion",
    interfaceMap: "Interface et API",
    mapText:
      "Retrouvez l’opération d’un écran ou d’une commande. Ouvrez sa fiche pour vérifier les paramètres, les conditions de reprise et l’exemple cURL.",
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
    tracking: "Suivre le traitement",
    follow:
      "Lisez Location dans $OUT.headers. Attendez 2 secondes (Retry-After) entre deux GET avec la même session, sur la même origine. Arrêtez après 5 minutes et conservez le chemin pour reprendre. Un 404 met fin au suivi.",
    acceptedVersion:
      "Le diagnostic reste lié au numéro accepté. Attendez pendant pending ou indexing. Avec review, contrôlez les passages. Avec failed, vérifiez error. Avec ready, vérifiez les pages exclues et comparez number à published avant d’utiliser la version.",
    acceptedCheck:
      "Attendez pendant pending ou running. Le résultat hit donne le rang de 1 à 5. Avec miss, le passage ne figure pas dans les cinq premiers. Avec changed, choisissez un nouveau passage. Avec failed, vérifiez l’index. Seul l’auteur peut lire le contrôle.",
    acceptedBatch:
      "Terminez les envois si status vaut receiving. Attendez pendant processing. Avec attention, filtrez le rapport sur les éléments en échec ou à vérifier. Avec completed, comparez ready, skipped et total. Une ligne ignorée ne crée aucune version.",
    acceptedRecognition:
      "Attendez pendant pending. Avec ready, comparez les zones et validez ou écartez le résultat avant son expiration. Les états applied, discarded, failed et expired terminent la demande.",
    acceptedAttachment:
      "Avec waiting, vérifiez l’envoi. Attendez pendant pending ou checking. Seul ready permet de publier. Avec review ou failed, vérifiez le fichier et remplacez-le ou retirez-le.",
    related: "Opérations associées",
    path: "Chemin",
    query: "Requête",
    body: "Corps JSON",
    header: "En-tête",
    binary: "Corps binaire",
    form: "Formulaire multipart",
    formChoice:
      "Envoyez un seul corps. Utilisez multipart/form-data pour le fichier binaire. Les clients existants peuvent envoyer du JSON avec content en base64.",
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
      integrations: "Intégrations",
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
      list_evaluations: "Évaluation RAG",
      get_citation: "Citations et conversations",
    },
  },
  en: {
    topics: "Practical guides",
    library: "Illustrated workflows · Library and ingestion",
    interfaceMap: "Interface and API",
    mapText:
      "Find the operation behind a screen or control. Open its entry to check parameters, retry conditions and the cURL example.",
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
    tracking: "Track progress",
    follow:
      "Read Location in $OUT.headers. Wait 2 seconds (Retry-After) between GET requests with the same session on the same origin. Stop after 5 minutes and keep the path to resume. Stop on 404.",
    acceptedVersion:
      "The diagnostic tracks the accepted version number. Wait during pending or indexing. For review, check the passages. For failed, inspect error. For ready, check excluded pages and compare number with published before using this version.",
    acceptedCheck:
      "Wait during pending or running. A hit includes a rank from 1 to 5. A miss means the passage is outside the top five. For changed, choose another passage. For failed, check the index. Only the author can read the check.",
    acceptedBatch:
      "Finish uploads if status is receiving. Wait during processing. For attention, filter the report to see failures and items awaiting review. For completed, compare ready, skipped and total. Skipped entries produce no new version.",
    acceptedRecognition:
      "Wait during pending. For ready, compare regions and accept or discard the result before it expires. The request ends with applied, discarded, failed or expired.",
    acceptedAttachment:
      "For waiting, check the upload. Wait during pending or checking. Only ready allows publication. For review or failed, check the file and replace or remove it.",
    related: "Related operations",
    path: "Path",
    query: "Query",
    body: "JSON body",
    header: "Header",
    binary: "Binary body",
    form: "Multipart form",
    formChoice:
      "Send one request body. Use multipart/form-data for the binary file. Existing clients can send JSON with base64 content.",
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
      integrations: "Integrations",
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
      list_evaluations: "RAG evaluation",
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

export function JobTracking({ operation }: { operation: Operation }) {
  const { lang } = useText(),
    c = referenceText[lang];
  const result = () => {
    switch (operation.id) {
      case "commit_import":
        return c.acceptedBatch;
      case "upload_attachment":
        return c.acceptedAttachment;
      case "start_recognition":
        return c.acceptedRecognition;
      case "create_search_check":
      case "run_search_check":
        return c.acceptedCheck;
      default:
        return c.acceptedVersion;
    }
  };
  return (
    <section aria-labelledby="job-tracking" className="guideSection">
      <h3 id="job-tracking">{c.tracking}</h3>
      <p>{c.follow}</p>
      <p>{result()}</p>
    </section>
  );
}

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
        {(topic.id === "setup" || topic.id === "guide-imports") && (
          <a href={"/aide?lang=" + lang + "#library-ingestion"}>{c.library}</a>
        )}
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
      {operation.inputs.some((field) => field.source === "form") && (
        <caption>{c.formChoice}</caption>
      )}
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
                      : source === "form"
                        ? c.form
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
