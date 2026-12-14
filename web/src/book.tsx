import {
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { ArrowLeft, ArrowRight, BookOpen } from "lucide-react";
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
  const start = chapters.find((item) => item.navigation === "start");
  const [query, search] = useState(""),
    [hash, change] = useState(location.hash.slice(1));
  useEffect(() => {
    const event = () => {
      change(location.hash.slice(1));
      search("");
    };
    window.addEventListener("hashchange", event);
    return () => window.removeEventListener("hashchange", event);
  }, []);
  const nav = useRef<HTMLElement>(null);
  const title = useRef<HTMLHeadingElement>(null);

  function reveal() {
    const list = nav.current;
    const link = list?.querySelector('[aria-current="page"]');
    if (list && link) {
      // Only scroll the contents pane itself, even when it sits above a mobile article.
      const bounds = list.getBoundingClientRect(),
        selected = link.getBoundingClientRect();
      if (selected.bottom > bounds.bottom || selected.top < bounds.top)
        list.scrollTop +=
          selected.top - bounds.top - (bounds.height - selected.height) / 2;
    }
    title.current?.focus({ preventScroll: true });
    title.current?.closest("article")?.scrollIntoView({ block: "start" });
  }

  useLayoutEffect(() => {
    if (hash) reveal();
  }, [hash]);

  const words = normalize(query.trim()).split(/\s+/);
  const results = chapters
    .map((item, i) => ({ item, i }))
    .filter(({ item }) => {
      if (!query.trim()) return !item.navigation;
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
        <aside>
          <h2>{api ? t.api : t.help}</h2>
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
            {results.map(({ item, i }) => (
              <div key={item.id}>
                {item.group && !query.trim() && (
                  <strong className="bookGroup">{item.group}</strong>
                )}
                <a
                  aria-current={index === i ? "page" : undefined}
                  href={"#" + item.id}
                  onClick={() => {
                    if (hash === item.id) {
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
              </div>
            ))}
          </nav>
        </aside>
        <article className="box" id={chapter.id} key={chapter.id}>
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
