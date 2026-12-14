"""Passive HTML node names used by the article paste sanitizer."""

BLOCKS = {
    "div",
    "p",
    "li",
    "br",
    "hr",
    "section",
    "tr",
    "article",
    "pre",
    "blockquote",
    "dd",
    "dt",
}
HEADINGS = {"h1", "h2", "h3", "h4", "h5", "h6"}
IGNORE = {
    "head",
    "script",
    "style",
    "object",
    "iframe",
    "embed",
    "svg",
    "mxfile",
    "mxgraphmodel",
    "canvas",
    "template",
    "noscript",
    "form",
    "nav",
}
VOID = {
    "area",
    "base",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "param",
    "source",
    "track",
    "wbr",
}
