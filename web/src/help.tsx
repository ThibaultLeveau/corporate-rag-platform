import { useState } from "react";
import { ChevronRight, ZoomIn } from "lucide-react";
import { Book, type Chapter } from "./book";
import { useText, type Lang } from "./i18n";
import { fr, en, type Task } from "./tasks";
const copy = {
  fr: {
    groups: {
      accept: "Premiers pas",
      scope: "Choisir un périmètre",
      answer: "Poser une question",
      upload: "Gérer les documents",
      "capture-policy": "Contrôler le texte reconnu",
      "dita-links": "Manuels, code et données",
      "diagram-vsdx": "Diagrammes",
      "pdf-scan-review": "Documents PDF",
      "file-formats": "Vérifier une source structurée",
      "sheet-issues": "Tableurs",
      "word-section": "Traitement de texte",
      "slide-source": "Présentations et illustrations",
      "topic-source": "Livres et courriels",
      servicenow: "Intégrations",
      "evaluation-access": "Évaluer le RAG",
      "probe-create": "Tester la recherche",
      "import-start": "Importer en nombre",
      ingestion: "Suivre l’indexation",
      "slide-capture-review": "Contrôler les images extraites",
      "import-limits": "Limites d’import",
      "article-create": "Rédiger un article",
      "article-attach-add": "Pièces jointes des articles",
      "article-review": "Réviser et publier un article",
      "review-plan": "Planifier les révisions",
      "audience-roots": "Organiser la bibliothèque",
      "folder-scope": "Restreindre et transférer l’accès",
      "version-note": "Gérer les versions",
      account: "Mon compte",
      organization: "Administrer l’organisation",
      abstention: "Résoudre un problème",
    },
    result: "Résultat attendu",
    fix: "En cas de difficulté",
    zoom: "Agrandir",
    status: "État du service",
    start: "Bibliothèque et ingestion",
    intro:
      "Choisissez un parcours. Chaque étape indique les droits requis et montre le résultat dans l’application.",
    chapters: "Tous les parcours",
    choice:
      "Choisissez l’entrée qui correspond à votre dossier ou à votre archive. Après le transfert, passez à « Confirmer un dépôt privé ».",

    step: "Étape",
    of: "sur",
  },
  en: {
    groups: {
      accept: "Getting started",
      scope: "Choose a scope",
      answer: "Ask a question",
      upload: "Manage documents",
      "capture-policy": "Review recognized text",
      "dita-links": "Manuals, code and data",
      "diagram-vsdx": "Diagrams",
      "pdf-scan-review": "PDF documents",
      "file-formats": "Verify a structured source",
      "sheet-issues": "Spreadsheets",
      "word-section": "Word processing",
      "slide-source": "Slides and illustrations",
      "topic-source": "Books and email",
      servicenow: "Integrations",
      "evaluation-access": "Evaluate RAG",
      "probe-create": "Test search",
      "import-start": "Import in bulk",
      ingestion: "Track indexing",
      "slide-capture-review": "Review extracted images",
      "import-limits": "Import limits",
      "article-create": "Write an article",
      "article-attach-add": "Article attachments",
      "article-review": "Review and publish an article",
      "review-plan": "Schedule content reviews",
      "audience-roots": "Organize the library",
      "folder-scope": "Narrow and transfer access",
      "version-note": "Manage versions",
      account: "My account",
      organization: "Manage your organization",
      abstention: "Troubleshooting",
    },
    result: "Expected result",
    fix: "Troubleshooting",
    zoom: "Enlarge",
    status: "Service status",
    start: "Library and ingestion",
    intro:
      "Choose a chapter. Each step lists the required permissions and shows what to expect in the application.",
    chapters: "All chapters",
    choice:
      "Start with the entry for your folder or archive. Once transferred, continue with “Confirm a private upload”.",

    step: "Step",
    of: "of",
  },
};
function Procedure({ task }: { task: Task }) {
  const { lang } = useText(),
    c = copy[lang];
  const mobile = "/guide/" + task.id + "-" + lang + "-mobile.png",
    desktop = "/guide/" + task.id + "-" + lang + "-desktop.png";
  const [fullSize, enlarge] = useState(desktop);
  return (
    <>
      <ol>
        <li>
          {task.first}{" "}
          {task.id === "status" && <a href="/status">{c.status}</a>}
        </li>
        <li>{task.second}</li>
      </ol>
      <figure>
        <a href={fullSize} target="_blank" rel="noreferrer">
          <picture>
            <source media="(max-width:640px)" srcSet={mobile} />
            <img
              src={desktop}
              alt={task.caption}
              onLoad={(event) =>
                enlarge(new URL(event.currentTarget.currentSrc).pathname)
              }
            />
          </picture>
        </a>
        <figcaption>
          {task.caption}{" "}
          <a href={fullSize} target="_blank" rel="noreferrer">
            <ZoomIn />
            {c.zoom}
          </a>
        </figcaption>
      </figure>
      <h3>{c.result}</h3>
      <p>{task.result}</p>
      <h3>{c.fix}</h3>
      <p>{task.fix}</p>
    </>
  );
}

const home = "library-ingestion";
export const paths = [
  {
    id: "library-organize",
    fr: {
      title: "Ranger ses contenus",
      goal: "Créer des dossiers et distinguer l’audience de publication du périmètre de la question.",
    },
    en: {
      title: "Organize your content",
      goal: "Create folders and distinguish the publication audience from the scope of a question.",
    },
    steps: [
      "audience-roots",
      "folders",
      "tags",
      "filter-library",
      "library-pages",
      "folder-scope",
    ],
  },
  {
    id: "library-access",
    fr: {
      title: "Vérifier les accès",
      goal: "Simuler un transfert d’équipe vers une branche et vérifier qui pourra lire les documents.",
    },
    en: {
      title: "Check access",
      goal: "Preview a move from a team to a branch and check who will be able to read the documents.",
    },
    steps: ["permissions", "catalogue-access", "transfer", "transfer-links"],
  },
  {
    id: "library-import",
    fr: {
      title: "Importer un répertoire",
      goal: "Déposer un dossier ou une archive, puis arbitrer les doublons avant de confirmer.",
    },
    en: {
      title: "Import a directory",
      goal: "Transfer a folder or archive and resolve duplicates before confirming.",
    },
    steps: [
      "import-start",
      "archive-transfer",
      "archive-paths",
      "archive-seven",
      "import-stage",
      "import-conflicts",
      "import-preview",
    ],
  },
  {
    id: "library-resume",
    fr: {
      title: "Suivre et reprendre",
      goal: "Retrouver un lot interrompu et relancer uniquement les fichiers concernés.",
    },
    en: {
      title: "Track and resume",
      goal: "Find an interrupted batch and retry only the affected files.",
    },
    steps: [
      "import-resume",
      "import-recovery",
      "ingestion",
      "ingestion-metrics",
      "import-monitor",
      "diagnostic-retry",
      "import-report",
    ],
  },
  {
    id: "library-scan",
    fr: {
      title: "Corriger un scan",
      goal: "Repérer une page douteuse, vérifier le montant dans l’image et valider la correction.",
    },
    en: {
      title: "Correct a scan",
      goal: "Find a questionable page, check the amount in the image and approve the correction.",
    },
    steps: [
      "diagnostic-pages",
      "mixed-pdf",
      "uncertain-value",
      "scan-adjusted",
      "scan-review",
      "correction-history",
      "scan-source",
      "review-copy",
    ],
  },
  {
    id: "library-article",
    fr: {
      title: "Écrire un article",
      goal: "Préparer un brouillon avec une pièce jointe, le faire relire et publier une révision.",
    },
    en: {
      title: "Write an article",
      goal: "Prepare a draft with an attachment, request a review and publish a revision.",
    },
    steps: [
      "article-create",
      "article-image",
      "article-attach-add",
      "article-attach",
      "article-review",
      "article-comment",
      "article-conflict",
      "article-publish",
      "article-edit",
      "article-publication",
      "compare",
      "restore",
    ],
  },
  {
    id: "library-answer",
    fr: {
      title: "Obtenir une réponse vérifiable",
      goal: "Limiter une question à un dossier ou à quelques fichiers et ouvrir la preuve à son emplacement d’origine.",
    },
    en: {
      title: "Get a verifiable answer",
      goal: "Limit a question to a folder or a few files and open the evidence at its original location.",
    },
    steps: [
      "folder-scope",
      "selection",
      "answer",
      "source",
      "sheet-source",
      "sheet-row",
      "abstention",
    ],
  },
  {
    id: "library-maintain",
    fr: {
      title: "Maintenir les connaissances",
      goal: "Suivre les échéances, renouveler une publication ou la retirer des recherches.",
    },
    en: {
      title: "Maintain knowledge",
      goal: "Track review dates, renew a publication or remove it from search results.",
    },
    steps: [
      "review-plan",
      "review-queue",
      "review-confirm",
      "review-expire",
      "review-renew",
      "archive",
      "archive-purge",
      "restore",
    ],
  },
  {
    id: "library-settings",
    fr: {
      title: "Paramétrer et dépanner",
      goal: "Régler l’OCR, contrôler les formats et trouver la cause d’un échec d’indexation.",
    },
    en: {
      title: "Configure and troubleshoot",
      goal: "Configure OCR, check supported formats and identify the cause of an indexing failure.",
    },
    steps: [
      "capture-policy",
      "import-limits",
      "file-formats",
      "format-coverage",
      "failure",
      "diagnostic",
      "ingestion-attempt",
      "probe-published",
      "diagnostic-ocr",
      "slide-recovery",
      "status",
    ],
  },
];

export function helpChapters(lang: Lang): Chapter[] {
  const tasks = lang === "fr" ? fr : en;
  const c = copy[lang];
  const groups = new Map(Object.entries(c.groups));
  const byId = new Map(tasks.map((task) => [task.id, task]));
  const chapters: Chapter[] = tasks.map((task, index) => ({
    id: task.id,
    title: task.title,
    role: task.role,
    terms: Object.values(task).join(" "),
    group: groups.get(task.id),
    ordinal: index + 1,
  }));
  chapters.push({
    id: home,
    role: "guide",
    title: c.start,
    terms: c.intro,
    navigation: "start",
  });
  paths.forEach((path, index) => {
    const text = path[lang];
    chapters.push({
      id: path.id,
      role: "guide",
      title: text.title,
      terms: text.goal,
      group: index === 0 ? c.start : undefined,
      ordinal: index + 1,
      navigation: "chapter",
    });
    for (const id of path.steps) {
      const task = byId.get(id);
      if (!task) throw Error("Unknown guide step: " + id);
      chapters.push({
        id: path.id + "/" + id,
        role: task.role,
        title: task.title,
        terms: "",
        navigation: "step",
      });
    }
  });
  return chapters;
}

function Contents() {
  const { lang, number } = useText();
  return (
    <>
      <p>{copy[lang].intro}</p>
      <ol className="librarySteps">
        {paths.map((path, i) => (
          <li key={path.id}>
            <a href={"#" + path.id}>
              <span aria-hidden="true">{number(i + 1)}</span>
              <div>
                <strong>{path[lang].title}</strong>
                <small>{path[lang].goal}</small>
              </div>
              <ChevronRight size={16} aria-hidden="true" />
            </a>
          </li>
        ))}
      </ol>
    </>
  );
}

type Path = (typeof paths)[number];

function Steps({ path, role }: { path: Path; role: (name: string) => string }) {
  const { lang, number } = useText();
  const tasks = lang === "fr" ? fr : en;
  return (
    <>
      <a className="bookBack" href={"#" + home}>
        {copy[lang].chapters}
      </a>
      <p>
        {path.id === "library-import" ? copy[lang].choice : path[lang].goal}
      </p>
      <ol className="librarySteps">
        {path.steps.map((id, i) => {
          const task = tasks.find((task) => task.id === id);
          if (!task) return null;
          return (
            <li key={id}>
              <a href={"#" + path.id + "/" + id}>
                <span aria-hidden="true">{number(i + 1)}</span>
                <div>
                  <strong>{task.title}</strong>
                  <small>{role(task.role)}</small>
                </div>
                <ChevronRight size={16} aria-hidden="true" />
              </a>
            </li>
          );
        })}
      </ol>
    </>
  );
}

export function Help() {
  const { lang, number } = useText();
  const tasks = lang === "fr" ? fr : en;
  const c = copy[lang];
  return (
    <Book chapters={helpChapters(lang)}>
      {(chapter, role) => {
        if (chapter.id === home) return <Contents />;
        const [page, step] = chapter.id.split("/");
        const path = paths.find((item) => item.id === page);
        if (path && !step) return <Steps path={path} role={role} />;
        const task = tasks.find((item) => item.id === (step ?? page));
        if (!task) return null;
        return (
          <>
            {path && (
              <div className="bookTrail">
                <a href={"#" + path.id}>{path[lang].title}</a>
                <span>
                  {c.step} {number(path.steps.indexOf(task.id) + 1)} {c.of}{" "}
                  {number(path.steps.length)}
                </span>
              </div>
            )}
            <Procedure task={task} />
          </>
        );
      }}
    </Book>
  );
}
