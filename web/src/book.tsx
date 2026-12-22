import {
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";
import {
  ArrowLeft,
  ArrowRight,
  BookOpen,
  ChevronRight,
  List,
} from "lucide-react";
import { Brand } from "./status";
import { useText } from "./i18n";
import { SearchBox } from "./shared";
import { normalize } from "./guide-search";
import "./guide.css";
const copy = {
  fr: {
    public: "Accès public",
    clear: "Effacer la recherche",
    noResults: "Aucune rubrique trouvée.",
    signed: "Compte connecté",
    previous: "Précédent",
    next: "Suivant",
    application: "Application",
    toc: "Sommaire",
    topics: "thèmes",
    guide: "Guide",
  },
  en: {
    public: "Public access",
    clear: "Clear search",
    noResults: "No matching section.",
    signed: "Signed-in account",
    previous: "Previous",
    next: "Next",
    application: "Application",
    toc: "Contents",
    topics: "topics",
    guide: "Guide",
  },
};

export type Chapter = {
  id: string;
  title: string;
  role: string;
  terms: string;
  group?: string;
  method?: string;
  // Nested procedures have a separate anchor to preserve the chapter on reload.
  navigation?: "start" | "chapter" | "step";
  ordinal?: number;
};

type Props = {
  api?: boolean;
  chapters: Chapter[];
  children: (chapter: Chapter, role: (value: string) => string) => ReactNode;
};

export function Book({ api = false, chapters, children }: Props) {
  const { lang, t, number } = useText(),
    c = copy[lang];
  const [expanded, expand] = useState(!location.hash);
  const toggle = useRef<HTMLButtonElement>(null);
  const start = chapters.find((item) => item.navigation === "start");
  const [query, search] = useState(""),
    [hash, change] = useState(location.hash.slice(1));
  useEffect(() => {
    const event = () => {
      expand(false);
      change(location.hash.slice(1));
      search("");
    };
    window.addEventListener("hashchange", event);
    return () => window.removeEventListener("hashchange", event);
  }, []);
  const nav = useRef<HTMLElement>(null);
  const title = useRef<HTMLHeadingElement>(null);

  function revealLink() {
    const list = nav.current;
    const link = list?.querySelector("[aria-current]");
    if (list && link) {
      // Only scroll the contents pane itself, even when it sits above a mobile article.
      const bounds = list.getBoundingClientRect(),
        selected = link.getBoundingClientRect();
      if (selected.bottom > bounds.bottom || selected.top < bounds.top)
        list.scrollTop +=
          selected.top - bounds.top - (bounds.height - selected.height) / 2;
    }
  }

  function reveal() {
    revealLink();
    title.current?.focus({ preventScroll: true });
    title.current?.closest("article")?.scrollIntoView({ block: "start" });
  }

  useLayoutEffect(() => {
    if (hash) reveal();
  }, [hash]);

  useLayoutEffect(() => {
    if (expanded) revealLink();
  }, [expanded]);

  const words = normalize(query.trim()).split(/\s+/);
  const results = chapters
    .map((item, i) => ({ item, i }))
    .filter(({ item }) => {
      if (!query.trim())
        return !item.navigation || item.navigation === "chapter";
      if (item.navigation === "step") return false;
      const text = normalize(item.title + " " + item.terms);
      return words.every((word) => text.includes(word));
    });
  const index = Math.max(
      0,
      chapters.findIndex((x) => x.id === hash),
    ),
    chapter = chapters[index];
  if (!chapter) return null;
  const previous = chapters[index - 1],
    next = chapters[index + 1];
  function role(r: string) {
    if (r === "owner_or_operator") return t.ownerOrOperator;
    if (r === "servicenow") return "ServiceNow";
    if (r === "guide") return c.guide;
    if (r === "contributor") return t.contributor;
    return r === "public"
      ? c.public
      : r === "signed"
        ? c.signed
        : r === "owner"
          ? t.ownerFull
          : r === "operator"
            ? t.operator
            : r === "admin"
              ? t.admin
              : t.member;
  }
  const sections: { name: string; entries: typeof results }[] = [];
  if (!query.trim()) {
    for (const entry of results) {
      const current = sections.at(-1);
      const name = entry.item.group;
      if (name || !current)
        sections.push({ name: name ?? c.toc, entries: [entry] });
      else current.entries.push(entry);
    }
  }
  function renderLink({ item, i }: (typeof results)[number]) {
    return (
      <a
        key={item.id}
        aria-current={
          index === i
            ? "page"
            : hash.startsWith(item.id + "/")
              ? "location"
              : undefined
        }
        href={"#" + item.id}
        onClick={() => {
          if (hash === item.id) {
            expand(false);
            search("");
            requestAnimationFrame(reveal);
          }
        }}
      >
        {item.method ? (
          <span className="guideMethod">{item.method}</span>
        ) : (
          item.ordinal && number(item.ordinal) + ". "
        )}
        {item.title}
      </a>
    );
  }
  const other = lang === "fr" ? "en" : "fr";
  return (
    <div className="book">
      <header>
        <Brand />
        <nav>
          <a href="/">{c.application}</a>
          <a href={(api ? "/aide" : "/docs/api") + "?lang=" + lang}>
            {api ? t.help : t.api}
          </a>
          <a href={"?lang=" + other + "#" + chapter.id} lang={other}>
            {other === "fr" ? "Français" : "English"}
          </a>
        </nav>
      </header>
      <main>
        <aside
          onKeyDown={(event) => {
            if (
              event.key === "Escape" &&
              expanded &&
              toggle.current?.offsetWidth
            ) {
              expand(false);
              toggle.current.focus();
            }
          }}
        >
          <button
            className="bookToggle"
            ref={toggle}
            aria-expanded={expanded}
            aria-controls="bookMenu"
            onClick={() => expand(!expanded)}
          >
            <List aria-hidden="true" />
            {c.toc}
            <ChevronRight aria-hidden="true" />
          </button>
          <div id="bookMenu">
            <div className="bookHeading">
              <h2>{api ? t.api : t.help}</h2>
              {!query.trim() && (
                <span>
                  {number(sections.length)} {c.topics}
                </span>
              )}
            </div>
            {api && <a href="/api/v1/openapi.json">OpenAPI</a>}
            {start && (
              <a
                className="bookStart"
                href={"#" + start.id}
                aria-current={
                  chapter.id === start.id
                    ? "page"
                    : chapter.navigation
                      ? "location"
                      : undefined
                }
                onClick={() => {
                  if (chapter.id === start.id) {
                    expand(false);
                    search("");
                    requestAnimationFrame(reveal);
                  }
                }}
              >
                <BookOpen size={16} aria-hidden="true" />
                {start.title}
              </a>
            )}
            <SearchBox label={t.search} value={query} change={search} />
            <nav ref={nav} aria-label={c.toc}>
              {!results.length && (
                <div className="bookEmpty">
                  <p role="status">{c.noResults}</p>
                  <button
                    onClick={() => {
                      search("");
                      nav.current
                        ?.closest("aside")
                        ?.querySelector("input")
                        ?.focus();
                    }}
                  >
                    {c.clear}
                  </button>
                </div>
              )}
              {query.trim()
                ? results.map(renderLink)
                : sections.map(({ name, entries }) => (
                    <details
                      key={name + ":" + hash}
                      open={
                        !!hash &&
                        entries.some(
                          ({ item }) =>
                            item.id === chapter.id ||
                            chapter.id.startsWith(item.id + "/"),
                        )
                      }
                    >
                      <summary>
                        <ChevronRight size={16} aria-hidden="true" />
                        {name}
                        <span>{number(entries.length)}</span>
                      </summary>
                      {entries.map(renderLink)}
                    </details>
                  ))}
            </nav>
          </div>
        </aside>
        <article
          onFocus={() => expand(false)}
          className="box"
          id={chapter.id}
          key={chapter.id}
        >
          <span className="pill">{role(chapter.role)}</span>
          <h1 ref={title} tabIndex={-1}>
            {chapter.ordinal && number(chapter.ordinal) + ". "}
            {chapter.title}
          </h1>
          {children(chapter, role)}
          <footer className="row split">
            {previous ? (
              <a href={"#" + previous.id}>
                <ArrowLeft />
                {c.previous}
              </a>
            ) : (
              <span />
            )}
            {next && (
              <a href={"#" + next.id}>
                {c.next}
                <ArrowRight />
              </a>
            )}
          </footer>
        </article>
      </main>
    </div>
  );
}
