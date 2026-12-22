"""Both ranking arms operate on exactly the same materialized authorized set."""

import json
import re
import unicodedata
from collections.abc import Callable, Iterable
from itertools import zip_longest
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from service import embeddings, identity, quantities, windows
from service.errors import Problem
from service.library import ACTIVE, ACTIVE_FROM, PASSAGE
from service.schemas import Passage, Scope, Search, SearchCheck
from service.visibility import (
    AUDIENCE_AND_DOCUMENTS,
    FOLDER_SCOPE,
    VISIBLE,
    Visibility,
    visibility,
)


def short_code(question: str) -> str:
    """Only letter-first codes shorter than the indexed technical IDs."""
    match = re.fullmatch(
        r"([a-z][0-9]{1,2}|[a-z]{2}[0-9])\s*[?!.]?",
        question.strip(),
        re.ASCII | re.IGNORECASE,
    )
    return match[1].lower() if match else ""


def short_pattern(question: str) -> str:
    # Boundaries mirror technical_ids. A dangling period is punctuation,
    # whereas a dot between alphanumerics belongs to the identifier.
    code = short_code(question)
    if not code:
        return ""
    return (
        r"(?<![[:alnum:]])(?<![[:alnum:]][._/-])"
        + code
        + r"(?![[:alnum:]]|[._/-][[:alnum:]])"
    )


# Use a small, explicit vocabulary only for a table's heading. Never expand
# the content, the embedded question, identifiers, labels or quoted text.
HEADER_WORDS = {
    word: "(" + " | ".join(group) + ")"
    for group in (
        ("delai", "delay"),
        ("duree", "duration"),
        ("taux", "rate"),
        ("remise", "discount"),
        ("tarif", "prix", "price"),
        ("montant", "amount"),
        ("quantite", "quantity"),
    )
    for word in group
}


def cell_terms(tokens: list[str]) -> dict[str, str]:
    headings: list[str] = []
    coordinates: list[str] = []
    for token in tokens:
        key = token.replace("é", "e")
        if key in HEADER_WORDS:
            headings.append(key)
        else:
            coordinates.append(token)
    if not coordinates or not headings:
        return {
            "column_terms": "",
            "column_variants": "",
            "dimensions": "",
            "row_terms": "",
        }
    return {
        "column_terms": " & ".join(headings),
        "column_variants": " & ".join(dict.fromkeys(HEADER_WORDS[h] for h in headings)),
        "dimensions": " & ".join(coordinates),
        "row_terms": " | ".join(coordinates),
    }


# A subtree can change during an embedding call. Resolve its membership in
# the same snapshot as the ranking, even when the caller's grants are stable.
TREE_VISIBLE = (
    AUDIENCE_AND_DOCUMENTS + " AND d.folder_id IN (SELECT id FROM selected_tree)"
)


# Section and cell evidence require at least two distinct terms. Keep
# projections, ranking and votes together so simple queries skip all three.
STRUCTURED_FIELDS = """        CASE WHEN p.location->>'kind'='cell' THEN p.location END AS cell,
        CASE WHEN p.location->>'kind'='section' AND p.location->>'role'<>'heading'
          THEN ts_filter(p.words,'{D}') END AS paragraph,
        CASE WHEN p.location->>'kind'='section'
          THEN ts_filter(p.words,'{C}') END AS path_words,
"""
STRUCTURED_MATCHES = """), section_matches AS (
 -- A heading can identify the subject without answering the question.
 -- Require a distinct query term on each side. Do not count the title
 -- or any neighboring passage as evidence for this paragraph.
 SELECT id,row_number() OVER (ORDER BY ts_rank_cd(paragraph || path_words,query) DESC,id) AS position
 FROM eligible,q
 WHERE paragraph IS NOT NULL AND path_words IS NOT NULL AND numnode(query)>1
   AND ts_delete(paragraph,tsvector_to_array(path_words)) @@ query
   AND ts_delete(path_words,tsvector_to_array(paragraph)) @@ query
 ORDER BY position LIMIT 30
), cell_matches AS (
 -- A price and a date on the same row share a product and year. Require
 -- support from both axes, with all query terms in this cell's context.
 -- Do not let a workbook title or another cell supply a missing term.
 SELECT id,row_number() OVER (ORDER BY ts_rank_cd(words,required) DESC,id) AS position
 FROM eligible,q
 WHERE cell IS NOT NULL AND numnode(required)>1
   AND to_tsvector('simple',search_fold(cell->>'label')) @@ query
   AND to_tsvector('simple',search_fold(cell->>'heading')) @@ query
   AND to_tsvector('simple',search_fold(concat_ws(' ',cell->>'sheet',cell->>'table',cell->>'label',
       cell->>'heading',cell->>'value'))) @@ required
 ORDER BY position LIMIT 30
), column_matches AS (
 -- Match translated words only in the heading, with an independent row
 -- term and all other coordinates in this same cell's visible metadata.
 -- A numeric value cannot stand in for the requested year.
 SELECT id,heading @@ native AS literal,
   row_number() OVER (ORDER BY (heading @@ native) DESC,ts_rank_cd(words,query) DESC,id) AS position
 FROM eligible,q,
   LATERAL (SELECT to_tsvector('simple',search_fold(cell->>'heading')) AS heading,
      to_tsquery('simple',search_fold(NULLIF(:column_terms,''))) AS native) h
 WHERE :column_terms<>'' AND cell IS NOT NULL AND words IS NOT NULL
   AND heading @@ to_tsquery('simple',search_fold(NULLIF(:column_variants,'')))
   AND to_tsvector('simple',search_fold(cell->>'label')) @@ to_tsquery('simple',search_fold(NULLIF(:row_terms,'')))
   AND to_tsvector('simple',search_fold(concat_ws(' ',cell->>'sheet',cell->>'table',
       cell->>'label',cell->>'heading'))) @@ to_tsquery('simple',search_fold(NULLIF(:dimensions,'')))
 ORDER BY position LIMIT 30
"""
STRUCTURED_VOTES = """   UNION ALL SELECT id,1.0/(60+position) FROM section_matches
   UNION ALL SELECT id,1.0/(60+position) FROM cell_matches
   -- A fully specified column can be absent from both top-30 lists
   -- on a wide row. Prefer it to two general votes, with literal labels
   -- ahead of translated headings. Exact technical IDs still dominate.
   UNION ALL SELECT id,(CASE WHEN literal THEN 6.0 ELSE 3.0 END)/(60+position) FROM column_matches
"""


def candidates(*, folder: bool, structured: bool = True) -> str:
    start = "WITH "
    if folder:
        start += "selected_tree AS MATERIALIZED (" + FOLDER_SCOPE + "), "
    return (
        start
        + """allowed AS MATERIALIZED (
 SELECT d.org_id,d.id,d.published,d.title,d.title_words,d.title_ids,d.tags,v.format
 FROM documents d JOIN versions v ON
 (v.org_id,v.document_id,v.number)=(d.org_id,d.id,d.published)
 WHERE """
        + (TREE_VISIBLE if folder else VISIBLE)
        + """ AND v.profile=:profile
), q AS (SELECT to_tsquery('simple',search_fold(:terms)) AS query,technical_ids(:question) AS ids,
                 to_tsquery('simple',search_fold(:required)) AS required,
                 to_tsquery('simple',search_fold(NULLIF(:plurals,''))) AS variants,
                 tsvector_to_array(to_tsvector('simple',search_fold(:terms))) AS keywords,
                 to_tsvector('simple',search_fold(:question)) AS question_words
), eligible AS MATERIALIZED (
 SELECT p.org_id,p.document_id,p.id,p.position,
        -- Keep a tag-only row available to the one-per-document vote.
        -- It contributes to neither lexical nor vector ranking on its own.
        CASE WHEN :pattern='' OR concat_ws(' ',d.title,p.section,p.body) ~* :pattern
             THEN p.words||d.title_words END AS words,
        -- The stored vector separates body (D) from section (C). Reuse it
        -- rather than tokenizing every passage again for each sub-question.
        CASE WHEN :long_question='yes' THEN ts_filter(p.words,'{D}') END AS content_words,
        -- For a short lookup, repeated mentions of one word should not bury
        -- a paragraph containing all terms together. A title, heading or tag
        -- cannot supply the missing part of the match.
        CASE WHEN :long_question='no' AND cardinality(q.keywords)>1 AND p.words @@ q.required
             THEN ts_rank_cd(ts_filter(p.words,'{D}'),q.required) ELSE 0 END AS proximity,
        -- Keep a complete literal match ahead of a regular plural variant.
        -- The latter also requires every term in the body of this passage.
        CASE WHEN q.variants IS NOT NULL AND cardinality(q.ids)=0 AND p.words @@ q.variants
             THEN ts_rank_cd(ts_filter(p.words,'{D}'),q.variants) ELSE 0 END AS variant,
        p.identifiers||d.title_ids AS identifiers,CASE WHEN :hybrid THEN p.embedding END AS embedding,
"""
        + (STRUCTURED_FIELDS if structured else "")
        + """        CASE WHEN d.format='pdf' AND cardinality(d.tags)>0 AND p.position=0 AND p.page=1
           THEN length(p.words)<=3 AND p.body !~ '[[:digit:]]'
           ELSE false END AS possible_cover
 FROM allowed d JOIN passages p ON (p.org_id,p.document_id,p.version)=(d.org_id,d.id,d.published)
 CROSS JOIN q
), exact_matches AS (
 SELECT id,count(*) AS hits,array_agg(term) AS codes FROM eligible,q,
   LATERAL unnest(q.ids) AS term WHERE term=ANY(identifiers) GROUP BY id
), occurrences AS (
 -- Count each matching word once per eligible passage. An uncommon
 -- subject identifies a row better than repeated words from the heading.
 SELECT id,token,count(*) OVER (PARTITION BY token) AS frequency
 FROM eligible,q,LATERAL unnest(tsvector_to_array(content_words)) AS token
 WHERE :long_question='yes' AND words @@ query AND token=ANY(keywords)
), overlap AS (
 SELECT id,count(*) AS matches,sum(1.0/ln(1+frequency)) AS rarity FROM occurrences GROUP BY id
), lexical AS (
 SELECT id,coalesce(matches,0) AS matches,greatest(proximity,variant) AS proximity,
        row_number() OVER (ORDER BY rarity DESC NULLS LAST,proximity DESC,variant DESC,
        ts_rank_cd(coalesce(content_words,words),query) DESC,id) AS position
 FROM eligible LEFT JOIN overlap USING(id),q
 WHERE words @@ query OR variant>0 ORDER BY position LIMIT 30
"""
        + (STRUCTURED_MATCHES if structured else "")
        + """), vectors AS (
 SELECT id,embedding FROM eligible WHERE words IS NOT NULL
 UNION ALL
 SELECT e.id,x.embedding FROM eligible e JOIN passage_parts x
    ON (e.org_id,e.id)=(x.org_id,x.passage_id) WHERE e.words IS NOT NULL
), query_vectors AS MATERIALIZED (
 -- Decode each query window once. Doing this inside the aggregate would
 -- parse the same vector again for every eligible passage and part.
 SELECT CAST(value AS vector) AS embedding
 FROM jsonb_array_elements_text(CAST(:vectors AS jsonb)) WHERE :hybrid
), distances AS (
 SELECT v.id,min(v.embedding <=> qv.embedding) AS distance
 FROM query_vectors qv CROSS JOIN vectors v
 GROUP BY v.id
), semantic AS (
 -- Equal distances are common with repeated procedures. Break ties with
 -- lexical evidence from the very same authorized set before taking 30.
 SELECT d.id,row_number() OVER (ORDER BY d.distance,l.position,d.id) AS position
 FROM distances d LEFT JOIN lexical l ON l.id=d.id
 WHERE d.distance < 0.79 ORDER BY position LIMIT 30
), tagged AS MATERIALIZED (
 SELECT d.id AS document_id,max(numnode(phrase)) AS specificity
 FROM allowed d CROSS JOIN q CROSS JOIN LATERAL
   (SELECT phraseto_tsquery('simple',search_fold(label)) AS phrase FROM unnest(d.tags) label
    WHERE :compact='' OR lower(label)=:compact) aliases
 WHERE q.question_words @@ phrase GROUP BY d.id
), representatives AS (
 -- A large tagged manual must not take all the slots. Prefer a passage
 -- with lexical support. When only the tag identifies the document, prefer
 -- content over a short opening label. All other ranking arms keep the
 -- original passage, including a direct match on the cover itself.
 SELECT DISTINCT ON (e.document_id) e.id,t.specificity,l.position AS lexical_rank,v.distance
 FROM tagged t JOIN eligible e USING(document_id)
 LEFT JOIN lexical l ON l.id=e.id LEFT JOIN distances v ON v.id=e.id
 ORDER BY e.document_id,l.position,e.possible_cover,v.distance,e.position
), vocabulary AS (
 SELECT id,row_number() OVER (ORDER BY specificity DESC,lexical_rank,distance,id) AS position
 FROM representatives ORDER BY position LIMIT 30
), ranked AS (
 SELECT id,sum(score) AS score FROM (
   -- A strong literal leader can sit outside the nearest 30 vectors.
   -- Back it with one extra vote without lifting the whole lexical tail.
   SELECT id,CASE WHEN :long_question='yes'
                  THEN (CASE WHEN position=1 AND matches>=4 THEN 2.0 ELSE 1.0 END)/(20+position)
                  ELSE (CASE WHEN position=1 AND proximity>0 THEN 2.0 ELSE 1.0 END)/(60+position)
             END AS score FROM lexical
   UNION ALL SELECT id,CASE WHEN :long_question='yes' THEN 1.5/(20+position)
                            ELSE 1.0/(60+position) END FROM semantic
"""
        + (STRUCTURED_VOTES if structured else "")
        + """   UNION ALL SELECT id,1.0/(60+position) FROM vocabulary
   UNION ALL SELECT id,hits FROM exact_matches
 ) results GROUP BY id
), reference_leaders AS (
 -- Reserve the best fused hit per explicit reference before taking
 -- repeated hits for one code. Keep the existing score between leaders.
 SELECT DISTINCT ON (code) m.id FROM exact_matches m JOIN ranked USING(id),q,
    LATERAL unnest(m.codes) AS code
 WHERE cardinality(q.ids)>1 AND code ~ '[-_/]'
 ORDER BY code,score DESC,m.id
)
"""
    )


# Only SQL text is shared across requests. Bind the configuration and the
# visible profiles in a single snapshot. An empty selection needs no model.
SEARCH_SPACE = text(
    """WITH profiles AS MATERIALIZED (
    SELECT array_agg(DISTINCT v.profile) AS fingerprints
    FROM documents d JOIN versions v ON
    (v.org_id,v.document_id,v.number)=(d.org_id,d.id,d.published)
    WHERE """
    + VISIBLE
    + """) SELECT binding.*,profiles.fingerprints
        FROM profiles CROSS JOIN ("""
    + embeddings.BINDING
    + ") binding WHERE profiles.fingerprints IS NOT NULL"
)

# Use the fused score for the first two hits from a repeated heading.
# A numbered template should not occupy the whole page ahead of a
# paragraph from another source. Keep literal identifier votes intact.
DIVERSIFIED_SCORE = """
 r.score * CASE WHEN p.location->>'role'='heading' AND r.score<1
     AND row_number() OVER (
       PARTITION BY p.document_id,
         CASE WHEN p.location->>'role'='heading'
              THEN regexp_replace(lower(p.body),'[0-9]+','#','g') END
       ORDER BY r.score DESC,p.id
     ) > 2 THEN 0.25 ELSE 1 END"""


# A single unsplit request may cover several subjects. A repeated procedure
# can occupy all 30 slots in both rankings. Reuse the authorized occurrences
# from before those cutoffs, without querying or embedding a guessed clause.
COMPLEMENT = """
), page AS (
 SELECT initial.*,row_number() OVER (ORDER BY leader DESC,score DESC,id) AS position FROM initial
), covered AS MATERIALIZED (
 -- Compute coverage once. A nested loop can otherwise repeat this
 -- aggregate for every occurrence in a lexical-only search.
 -- Require a cluster from one publication, not just a single match.
 SELECT array_agg(token) AS terms FROM (
    SELECT token,count(*) AS hits FROM page JOIN occurrences USING(id)
    WHERE position<=5 GROUP BY token
 ) tally
 HAVING count(*) FILTER (WHERE hits>=4 AND token ~ '^[[:alpha:]]{4,}$')>=2
    AND (SELECT count(DISTINCT document_id) FROM page WHERE position<=4)=1
    AND (SELECT cardinality(ids) FROM q)=0
), complement AS (
 -- Two uncovered words must co-occur in one body. Prefer the strongest
 -- match, then the original fused order. Titles and tags do not count.
 SELECT o.id FROM covered c CROSS JOIN occurrences o LEFT JOIN ranked r USING(id)
 WHERE o.token<>ALL(c.terms) AND o.token ~ '^[[:alpha:]]{4,}$'
 GROUP BY o.id HAVING count(*)>=2
 ORDER BY count(*) DESC,sum(1.0/ln(1+o.frequency)) DESC,max(r.score) DESC NULLS LAST,o.id
 LIMIT 1
), selected AS (
 SELECT id,min(position) AS position FROM (
   SELECT id,position FROM page
   -- Keep every distinct top-five fact. Ignore repeated paragraph
   -- offsets, but preserve cell coordinates, message and section paths.
   UNION ALL SELECT id,CASE WHEN EXISTS(
     SELECT FROM page a JOIN page b USING(document_id,body)
     WHERE a.position<5 AND b.position=5
       AND a.page IS NOT DISTINCT FROM b.page AND a.section IS NOT DISTINCT FROM b.section
       AND a.attachment_id IS NOT DISTINCT FROM b.attachment_id
       AND (a.location IS NOT DISTINCT FROM b.location OR (
         a.location->>'kind'='section' AND a.location-ARRAY['block','heading','lines']
                                          =b.location-ARRAY['block','heading','lines']))
   ) THEN 4.5 ELSE 5.5 END FROM complement
 ) choices GROUP BY id
)
"""


def ranking(*, folder: bool, structured: bool, complement: bool) -> str:
    visible = TREE_VISIBLE if folder else VISIBLE
    base = candidates(folder=folder, structured=structured)
    source = ACTIVE_FROM + " JOIN ranked r ON r.id=p.id WHERE " + visible
    leader = "p.id IN (SELECT id FROM reference_leaders)"
    if not complement:
        return (
            base
            + "SELECT "
            + PASSAGE
            + source
            + " ORDER BY "
            + leader
            + " DESC,"
            + DIVERSIFIED_SCORE
            + " DESC,p.id LIMIT :hit_limit"
        )
    return (
        base
        + ", initial AS (SELECT p.id,p.document_id,p.body,p.page,p.section,p.attachment_id,p.location,"
        + leader
        + " AS leader,"
        + DIVERSIFIED_SCORE
        + " AS score "
        + source
        + " ORDER BY leader DESC,score DESC,p.id LIMIT :hit_limit"
        + COMPLEMENT
        + "SELECT "
        + PASSAGE
        + ACTIVE_FROM
        + " JOIN selected s ON s.id=p.id WHERE "
        + visible
        + " ORDER BY s.position LIMIT :hit_limit"
    )


RANKING = {
    (subtree, structured, complement): text(
        ranking(folder=subtree, structured=structured, complement=complement)
    ).bindparams(hit_limit=8)
    for subtree in (False, True)
    for structured, complement in ((False, False), (True, False), (True, True))
}

STOP = {
    "a",
    "au",
    "aux",
    "avec",
    "ce",
    "ces",
    "cela",
    "quel",
    "quels",
    "quelle",
    "quelles",
    "est",
    "la",
    "le",
    "les",
    "un",
    "une",
    "des",
    "du",
    "de",
    "dans",
    "en",
    "que",
    "qui",
    "pour",
    "et",
    "sur",
    "il",
    "l",
    "d",
    "how",
    "what",
    "when",
    "why",
    "which",
    "is",
    "are",
    "at",
    "of",
    "to",
    "on",
    "for",
    "and",
    "the",
    "in",
    "an",
    "can",
    "i",
    "do",
    "does",
}


# PostgreSQL's simple dictionary keeps dotted versions and decimal
# measurements as single lexemes. A trailing full stop is punctuation.
WORDS = re.compile(r"\b[0-9]+(?:\.[0-9]+)+\b|[^\W_]+")


def keywords(value: str) -> list[str]:
    return list(
        dict.fromkeys(
            word
            for word in WORDS.findall(unicodedata.normalize("NFC", value.lower()))
            if word not in STOP and len(word.encode()) <= 256
        )
    )


def subject_terms(value: str) -> set[str]:
    return {word for word in keywords(value) if len(word) >= 4 and word.isalpha()}


# Generic determiners cannot distinguish two labels. Preserve them in the
# original text submitted for ranking and generation.
GENERIC_LABELS = {
    "our",
    "your",
    "their",
    "other",
    "another",
    "this",
    "that",
    "these",
    "those",
    "nos",
    "vos",
    "leurs",
    "notre",
    "votre",
    "leur",
    "autre",
    "autres",
    "cet",
    "cette",
}


def label_words(value: str) -> set[str]:
    return {
        word
        for word in keywords(value)
        if word.isalpha() and len(word) >= 3 and word not in GENERIC_LABELS
    }


def plural_phrases(question: str, tokens: list[str]) -> str:
    """Alternate only a final plural s in a short, all-word lookup."""
    if not 2 <= len(tokens) <= 4 or re.search(r"[-_/]", question):
        return ""
    alternatives: dict[str, str] = {}
    for word in tokens:
        if not word.isalpha():
            return ""
        stem = word.removesuffix("s")
        if len(stem) < 4 or word.endswith(("ss", "is", "us")):
            alternatives[word] = word
        else:
            alternatives[stem] = f"({stem} | {stem}s)"
    # A singular and its plural in the request are not two distinct terms.
    if len(alternatives) != len(tokens) or not any(
        "|" in part for part in alternatives.values()
    ):
        return ""
    return " & ".join(alternatives.values())


def query_terms(question: str) -> dict[str, str]:
    tokens = keywords(question)
    return {
        "question": question,
        "long_question": "yes" if len(tokens) >= 5 else "no",
        "compact": short_code(question),
        "pattern": short_pattern(question),
        "terms": " | ".join(tokens),
        "required": " & ".join(tokens),
        "plurals": plural_phrases(question, tokens),
        **cell_terms(tokens),
    }


def needs_structure(terms: str) -> bool:
    # Only skip these votes when the simple dictionary cannot produce
    # multiple nodes. Keep the full plan for non-ASCII and compound input.
    return bool(terms) and not (terms.isascii() and terms.isalnum())


# Split only coordinated questions, never a simple list of names. Keep the
# full request for generation and for resolving the requested identifiers.
COORDINATION = re.compile(
    r"(?:(?<=,)\s+(?:et|puis|and|then),?\s+(?=[^,?!]{0,32}\b(?:quel(?:le)?s?|combien|what|how)\b)"
    r"|\s+(?:et|puis|ainsi que|mais|and|then),?\s+"
    r"(?=(?:(?:dans|selon|pour|en|sur|à|au|de|avec|sous|for|in|by|at|from|under)\b.{0,70}?\b)?"
    r"(?:quel(?:le)?s?|quand|comment|combien|où|qui|que|qu[’']|pourquoi|"
    r"faut-il|dois-je|peut-on|what|which|how|where|why|when|who|should|can)\b))",
    re.IGNORECASE,
)


def probes(question: str) -> list[str]:
    clauses = COORDINATION.split(question, maxsplit=1)
    if len(clauses) == 2 and all(len(c.strip()) >= 25 for c in clauses):
        return clauses
    return [question]


# An implicit decision may name the actual event in one clause and its
# constraint in another. Keep the full query first and use both clauses
# only for additional evidence, never for relaxing a requested identifier.
BOUNDARY = re.compile(
    r"(?<=[.,?!;])\s+|\s+(?=(?:et|mais|si|alors|tout en|and|but|when|while|if|given|"
    r"avec|sachant|compte tenu|puisque|pour que|avant|après|sous réserve|before|after|"
    r"including|without|selon|sans)\b)",
    re.IGNORECASE,
)

# Split at a comparison before considering a comma in the shared preamble.
COMPARISON = re.compile(
    r"\s+(?=(?P<link>par rapport à|au lieu de|plutôt que|compared (?:to|with)|"
    r"diff[èe]r(?:e|ent)(?:-t-(?:il|elle)|-(?:ils|elles))? (?:du|des|de)|"
    r"differs? (?:from|between)|compares? (?:to|with)|"
    rf"than(?!\s+(?:[+-]?\d|{quantities.PART}))|versus|vs|instead of|"
    r"(?P<que>que) (?:le|la|les|l['’]|celui|celle|ceux|celles))\b)",
    re.IGNORECASE,
)
COMPARE_REQUEST = re.compile(
    r"^(?:(?:please|veuillez)\s+)?compare(?:z|r)?\b", re.IGNORECASE
)
COMPARE_PAIR = re.compile(r"\s+(?=(?P<link>et|avec|and|with|to)\b)", re.IGNORECASE)
COMPARATIVE = re.compile(
    r"\b(?:plus|moins|davantage|autant|aussi|mieux|pire|meilleur\w*)\b[^.,;?!]*$",
    re.IGNORECASE,
)
CONJUNCTION_PREFIX = re.compile(
    r"\b(?:dès|tant|alors|avant|après|pour|sans|bien|est-ce|pendant|tandis|afin)$",
    re.IGNORECASE,
)
INTERVAL = re.compile(
    r"\b(?:entre|between)\s+\d[^,;!?]{0,32}?(?P<join>\s+)(?:et|and)\s+\d",
    re.IGNORECASE,
)


def context_probes(question: str) -> list[str]:
    short = len(question) < 110

    def useful(part: str) -> bool:
        if len(part) >= 34:
            return True
        if len(part) < 20:
            return False
        # A short location or closing condition can identify an independent
        # subject. A conjunction or a single repeated name cannot.
        terms = query_terms(part)["terms"].split(" | ")
        return sum(len(term) >= 4 for term in terms) >= 2

    def distinct(match: re.Match[str]) -> bool:
        # A short comparison needs a distinct subject on each side.
        # Ignore the connector itself, e.g. "compared with".
        subjects = (
            COMPARE_REQUEST.sub("", question[: match.start()]),
            question[match.end("link") :],
        )
        left, right = map(label_words, subjects)
        # A shared label (e.g. "vol nord" and "vol sud") needs just one
        # distinguishing word per side. Otherwise require two strong terms.
        if left & right:
            return bool(left - right and right - left)
        return all(sum(len(word) >= 4 for word in side) >= 2 for side in (left, right))

    # Keep both ends of a numeric interval in the same lookup. A French
    # conjunction such as "dès que" also belongs to the triggering condition.
    joins = {m.start("join") for m in INTERVAL.finditer(question)}
    patterns = [COMPARISON]
    if COMPARE_REQUEST.search(question):
        patterns.append(COMPARE_PAIR)
    if not short:
        patterns.append(BOUNDARY)
    for pattern in patterns:
        boundaries = [
            match
            for match in pattern.finditer(question)
            if match.start() not in joins
            and (
                distinct(match)
                if short
                else useful(question[: match.start()])
                and useful(question[match.end() :])
            )
            and (
                pattern is not COMPARISON
                or not match.group("que")
                or (
                    COMPARATIVE.search(question[: match.start()])
                    and not CONJUNCTION_PREFIX.search(question[: match.start()])
                )
            )
        ]
        if boundaries:
            split = min(boundaries, key=lambda m: abs(2 * m.start() - len(question)))
            return [question[: split.start()], question[split.end() :]]
    return []


def search_parts(request: str) -> list[str]:
    """Return possible evidence needs, not necessarily separate questions."""
    parts = probes(request)
    return parts if len(parts) > 1 else context_probes(request)


def mission_probe(
    request: str, lookup: str, *, peers: Iterable[str] = (), decision: bool = False
) -> str | None:
    """Keep the employee's wording even when missions are reordered or paraphrased."""
    parts = search_parts(request)
    if not parts:
        return None

    shared = len(request) < 110 and bool(label_words(parts[0]) & label_words(parts[1]))
    words = label_words if shared else subject_terms

    def terms(value: str) -> set[str]:
        return words(value) | {
            t for t in keywords(value) if any(c.isdigit() for c in t)
        }

    # A planner may copy one option's project or date into both lookups.
    # Compare their distinctive terms before choosing an original clause.
    groups = [terms(lookup), *map(terms, peers)]
    sides = [terms(p) for p in parts]

    def match(index: int) -> str | None:
        unique = groups[index].difference(*groups[:index], *groups[index + 1 :])
        left, right = (len(unique & side) for side in sides)
        if left == right:
            return None
        return parts[0] if left > right else parts[1]

    selected = match(0)
    # Even distinct keywords can direct all missions to the same clause.
    # Fall back to the full decision so the other side gets a ranking too.
    if (
        decision
        and len(groups) > 1
        and all(match(i) == selected for i in range(1, len(groups)))
    ):
        return None
    return selected


def interleave(groups: list[list[Passage]], limit: int = 8) -> list[Passage]:
    unique: dict[UUID, Passage] = {}
    for row in zip_longest(*groups):
        for hit in row:
            if hit is not None:
                unique.setdefault(hit.id, hit)
                if len(unique) == limit:
                    return list(unique.values())
    return list(unique.values())


def interactive(
    db: Session,
    rights: Visibility,
    actor: identity.Actor,
    query: Search,
    *,
    before_read: Callable[[], None] | None = None,
    alternatives: tuple[str, ...] = (),
    for_answer: bool = False,
) -> list[Passage]:
    def authorize() -> None:
        if before_read:
            before_read()
        current = visibility(db, rights.org, actor)
        if current != rights:
            raise Problem()
        current.filter(db, query)

    return search(
        db,
        rights,
        query,
        guard=authorize,
        alternatives=alternatives,
        for_answer=for_answer,
    )


def search(
    db: Session,
    rights: Visibility,
    query: Search,
    *,
    hybrid: bool = True,
    guard: Callable[[], None] | None = None,
    alternatives: tuple[str, ...] = (),
    for_answer: bool = False,
) -> list[Passage]:
    params = rights.filter(db, query)
    status = db.execute(SEARCH_SPACE, params).mappings().one_or_none()
    if status is None:
        return []
    model = embeddings.Binding.model_validate(status).space()
    if status["fingerprints"] != [model.fingerprint()]:
        raise Problem("reindex_required", 409)

    def encode(inputs: list[str]) -> embeddings.Vectors:
        if guard is not None:
            guard()
        if embeddings.configured(db, rights.org) != model:
            raise Problem("reindex_required", 409)
        # Interactive and scheduled requests use a dedicated read session.
        # Release it before I/O, then reauthorize before any candidate query.
        return embeddings.encode(
            db,
            rights.org,
            model,
            inputs,
            finish_read=guard is not None,
            lane="worker" if isinstance(query, SearchCheck) else "interactive",
        )

    questions = (
        list(dict.fromkeys([query.question, *alternatives]))
        if alternatives
        else probes(query.question)
    )
    supplemental = (
        context_probes(query.question)
        if not alternatives and len(questions) == 1
        else []
    )
    # A single explicit reference must keep its priority. Multiple named
    # references can compete for slots, but all still bind in answer_sources.
    if supplemental and len(requested_references(db, query.question)) == 1:
        supplemental = []
    questions.extend(supplemental)
    inputs = [windows.split(model, q) for q in questions] if hybrid else []
    # Keep both optional sides or neither. An oversized batch should cost
    # no more calls than the original request alone.
    if supplemental and sum(map(len, inputs)) > windows.BATCH_SIZE:
        questions, inputs, supplemental = questions[:1], inputs[:1], []
    # Each research attempt reserves one embedding call. Keep complete
    # queries only, dropping optional hints first if a window is small.
    if alternatives:
        while len(inputs) > 1 and sum(map(len, inputs)) > windows.BATCH_SIZE:
            inputs.pop()
            questions.pop()
    groups = windows.encode(inputs, encode) if hybrid else [[] for _ in questions]
    if guard is not None:
        guard()
        if embeddings.configured(db, rights.org) != model:
            raise Problem("reindex_required", 409)
    if params["sn_allowed"]:
        params.update(rights.filter(db, query))
    subtree = query.folder_id is not None
    if subtree:
        params.update(
            folder=query.folder_id, include_subfolders=query.include_subfolders
        )
    results = []
    for question, vectors in zip(questions, groups, strict=True):
        terms = query_terms(question)
        params.update(
            vectors=json.dumps(vectors),
            profile=model.fingerprint(),
            hybrid=hybrid,
            hit_limit=16 if for_answer and terms["long_question"] == "yes" else 8,
            **terms,
        )
        structured = needs_structure(terms["terms"])
        complement = len(questions) == 1 and terms["long_question"] == "yes"
        rows = db.execute(RANKING[subtree, structured, complement], params)
        hits = [Passage.model_validate(row) for row in rows.mappings()]
        if for_answer and len(questions) > 1 and not supplemental:
            # One request may name a ticket and ask a separate policy question.
            # Bind each explicit identifier within its own lookup. A hit from
            # the other clause cannot make a missing reference valid.
            references = requested_references(db, question)
            if references:
                matched = reference_matches(db, rights, query, hits, references)
                if not matched:
                    return []
                hits = [p for p in hits if p.id in matched]
        results.append(hits)
    if supplemental:
        # Keep the first five stable. A repeated main subject must not
        # fill the remaining slots before a second hit for each constraint.
        whole = results[0]
        leaders = [group[0] for group in results if group]
        primary = list({p.id: p for p in (*leaders, *whole)}.values())
        # Don't promote a new publication on a weak clause match alone.
        subjects = {p.document_id for p in primary[:5]}
        supporting = [
            group[1]
            for group in results[1:]
            if len(group) > 1 and group[1].document_id in subjects
        ]
        ordered = [
            *primary[:5],
            *supporting,
            *primary[5:],
            *interleave(results[1:], 16),
        ]
        return list({p.id: p for p in ordered}.values())[: 32 if for_answer else 8]
    return interleave(results, 16 * len(questions) if for_answer else 8)


def neighbors(
    db: Session, rights: Visibility, scope: Search, hits: list[Passage], limit: int
) -> list[Passage]:
    """Recover a missing caption, adjacent paragraph or cells of the same row.

    Every neighbor keeps its own citation. Never concatenate evidence across
    entries or expand from a document that left the authorized selection.
    """
    if not hits or query_terms(scope.question)["long_question"] != "yes":
        return hits
    # Give each subject a chance to recover the surrounding text. Otherwise
    # several high-scoring cells from one row crowd out the second document.
    structured = [
        p for p in hits[:16] if p.location and p.location.kind in ("section", "cell")
    ]
    first: dict[UUID, Passage] = {}
    for passage in structured:
        first.setdefault(passage.document_id, passage)
    seeds = interleave([list(first.values()), structured])
    if not seeds:
        return hits
    rows = db.execute(
        text(
            """WITH seeds AS MATERIALIZED (
            SELECT p.document_id,p.version,p.position,p.section,p.location,p.attachment_id,p.block_id,
                   array_position(CAST(:seeds AS uuid[]),p.id) AS priority"""
            + ACTIVE
            + """ AND p.id=ANY(CAST(:seeds AS uuid[]))
        ), nearby AS (
            SELECT p.id,min(s.priority+abs(p.position-s.position)) AS distance,
                   bool_or(p.block_id=s.block_id AND abs(p.position-s.position)=1) AS continuation"""
            + ACTIVE_FROM
            + """ JOIN seeds s ON (p.document_id,p.version)=(s.document_id,s.version)
                AND p.position BETWEEN s.position-5 AND s.position+5
                AND p.attachment_id IS NOT DISTINCT FROM s.attachment_id
                AND p.location->'mail' IS NOT DISTINCT FROM s.location->'mail'
            WHERE """
            + VISIBLE
            + """
            AND NOT (p.id=ANY(CAST(:hits AS uuid[]))) AND (
                (s.location->>'kind'='section' AND p.location->>'kind'='section'
                    AND (abs(p.position-s.position)<=1 OR (
                        abs(p.position-s.position)<=3 AND (
                            p.location->>'role'='heading' OR p.section=s.section))))
                OR (s.location->>'kind'='cell' AND p.location->>'kind'='cell'
                    AND p.section IS NOT DISTINCT FROM s.section
                    AND p.location->>'label'=s.location->>'label'
                    AND p.location->>'table' IS NOT DISTINCT FROM s.location->>'table'
                    AND p.location->>'sheet' IS NOT DISTINCT FROM s.location->>'sheet'
                    AND substring(p.location->>'address' FROM '[0-9]+$') =
                        substring(s.location->>'address' FROM '[0-9]+$')))
            GROUP BY p.id
        ) SELECT """
            + PASSAGE
            + ACTIVE_FROM
            + " JOIN nearby n ON n.id=p.id WHERE "
            + VISIBLE
            + " ORDER BY n.continuation DESC NULLS LAST,n.distance,p.id LIMIT :limit"
        ),
        {
            **rights.filter(db, scope),
            "seeds": [p.id for p in seeds],
            "hits": [p.id for p in hits],
            "limit": limit,
        },
    )
    return hits + [Passage.model_validate(row) for row in rows.mappings()]


def requested_references(db: Session, question: str) -> list[str]:
    if code := short_code(question):
        return [code]
    # Embedded short words and number-first terms such as 24h and 2026Q1
    # are still ranking hints in natural language questions.
    if "_" not in question and (
        not any(ch.isdigit() for ch in question) or not re.search(r"[-/]", question)
    ):
        return []
    return list(
        db.scalars(
            text("""SELECT code FROM unnest(technical_ids(:question)) code
                   WHERE code ~ '[-_/]' ORDER BY code"""),
            {"question": question},
        )
    )


def reference_matches(
    db: Session,
    rights: Visibility,
    scope: Search,
    passages: list[Passage],
    references: list[str],
) -> dict[UUID, list[str]]:
    # Keep mutable titles out of the model payload. Send only identifiers
    # already present in the question, independently checked on each read.
    if not references or not passages:
        return {}
    rows = db.execute(
        text(
            """SELECT p.id,ARRAY(
         SELECT code FROM unnest(CAST(:references AS text[])) code
         WHERE CASE WHEN :pattern<>'' THEN concat_ws(' ',d.title,p.section,p.body) ~* :pattern
                    ELSE code=ANY(p.identifiers) OR code=ANY(d.title_ids) END ORDER BY code
        ) AS matches"""
            + ACTIVE
            + " AND p.id=ANY(CAST(:passages AS uuid[]))"
        ),
        {
            **rights.filter(db, scope),
            "references": references,
            "pattern": short_pattern(scope.question),
            "passages": [p.id for p in passages],
        },
    )
    found = {row.id: row.matches for row in rows if row.matches}
    if set(references) != {code for codes in found.values() for code in codes}:
        return {}
    return found


def focus(hits: list[Passage]) -> list[Passage]:
    """Keep broad coverage without repeatedly quoting peripheral publications."""
    primary = {p.document_id for p in hits[:4]}
    selected = hits[:20]
    seen = {p.document_id for p in selected}
    for passage in hits[20:]:
        if passage.document_id in primary or passage.document_id not in seen:
            selected.append(passage)
            seen.add(passage.document_id)
    return selected


def continuation(seed: Passage, part: Passage) -> bool:
    return bool(
        seed.origin
        and seed.origin.kind in ("section", "paragraph")
        and part.origin
        and seed.position
        and part.position
        and part.document_id == seed.document_id
        and part.version == seed.version
        and part.origin.block_id == seed.origin.block_id
        and abs(part.position - seed.position) == 1
    )


def with_continuations(hits: list[Passage]) -> list[Passage]:
    """Keep the leading hits and bring their split paragraphs into the selector."""
    leaders = hits[:5]
    paired: dict[UUID, Passage] = {}
    for seed in leaders:
        for part in hits[5:]:
            if continuation(seed, part):
                paired[part.id] = part
    return [*leaders, *paired.values(), *(p for p in hits[5:] if p.id not in paired)]


def balanced_context(question: str, passages: list[Passage]) -> list[Passage]:
    """Recover a clause leader that fusion left outside the selector's eight slots."""
    if len(passages) <= 8 or not (parts := search_parts(question)):
        return passages
    left, right = map(subject_terms, parts)
    sides = (left - right, right - left)
    if max(map(len, sides)) < 2:
        return passages

    # Break ties with the other subject, then keep the original ranking.
    # This can bring forward a passage that supplies a condition shared by
    # both subjects. Never displace the first five hits or their continuations.
    words = {p.id: subject_terms(p.body) for p in passages}
    strongest: dict[UUID, Passage] = {}
    for primary, secondary in (sides, sides[::-1]):
        if len(primary) < 2:
            continue
        best = max(
            passages,
            key=lambda p: (
                len(words[p.id] & primary),
                len(words[p.id] & secondary),
            ),
        )
        if len(words[best.id] & primary) >= 2:
            strongest[best.id] = best

    present = {p.id for p in passages[:8]}
    missing = [p for p in strongest.values() if p.id not in present]
    if not missing:
        return passages

    # Keep an existing leader even if it occupies the eighth slot.
    protected = [
        p
        for p in passages[5:8]
        if p.id in strongest or any(continuation(seed, p) for seed in passages[:5])
    ]
    promoted = [*protected, *missing[: 3 - len(protected)]]
    chosen = {p.id for p in promoted}
    return [*passages[:5], *promoted, *(p for p in passages[5:] if p.id not in chosen)]


def answer_sources(
    db: Session, rights: Visibility, query: Search, hits: list[Passage]
) -> tuple[list[Passage], list[str], dict[UUID, list[str]]]:
    # Keep a bounded context even when a compound request retrieves two
    # sets of long passages. Never truncate a quote or lose its identity.
    passages = []
    remaining = 27200
    references = requested_references(db, query.question)
    if not references:
        hits = focus(hits)
    nearby = neighbors(db, rights, query, hits, 8)
    if not references:
        nearby = balanced_context(query.question, with_continuations(nearby))
    for hit in nearby:
        if len(hit.body) <= remaining:
            passages.append(hit)
            remaining -= len(hit.body)
    matches = reference_matches(db, rights, query, passages, references)
    if references:
        if not matches:
            return [], references, {}
        clauses = probes(query.question)
        # Keep independent policy evidence only when a distinct part of
        # the request can actually be answered without a named reference.
        if len(clauses) == 1 or all(requested_references(db, c) for c in clauses):
            passages = [p for p in passages if p.id in matches]
    return passages, references, matches


type Dependency = tuple[UUID, int]


def verify(
    db: Session, rights: Visibility, scope: Scope, used: set[Dependency]
) -> None:
    params = rights.filter(db, scope)
    if used:
        rows = db.execute(
            text(
                "SELECT d.id,d.published FROM documents d WHERE "
                + VISIBLE
                + " AND d.id=ANY(CAST(:ids AS uuid[]))"
            ),
            {**params, "ids": [d for d, _ in used]},
        )
        if used != {(r.id, r.published) for r in rows}:
            raise Problem()
