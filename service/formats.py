"""Static declarations shared by the isolated parsers and OpenAPI clients."""

from typing import Literal, get_args

from pydantic import BaseModel, ConfigDict

from service import seven_zip

ProgramType = Literal[
    "py",
    "js",
    "ts",
    "tsx",
    "jsx",
    "sql",
    "java",
    "sh",
    "css",
    "go",
    "rs",
    "c",
    "cpp",
    "h",
    "cs",
    "php",
    "rb",
]
GRAMMARS: dict[ProgramType, str] = {
    "py": "python",
    "js": "javascript",
    "ts": "typescript",
    "tsx": "typescript",
    "jsx": "javascript",
    "sql": "sql",
    "java": "java",
    "sh": "bash",
    "css": "css",
    "go": "go",
    "rs": "rust",
    "c": "c",
    "cpp": "cpp",
    "h": "c",
    "cs": "c_sharp",
    "php": "php",
    "rb": "ruby",
}

FileType = Literal[
    "svg",
    "drawio",
    "vsdx",
    "pdf",
    "docx",
    "doc",
    "pages",
    "xlsx",
    "xlsb",
    "numbers",
    "xls",
    "pptx",
    "ppt",
    "key",
    "odt",
    "ods",
    "odp",
    "md",
    "txt",
    "csv",
    "tsv",
    "html",
    "htm",
    "eml",
    "msg",
    "mbox",
    "epub",
    "xhtml",
    "rtf",
    "xml",
    "dita",
    "ditamap",
    "json",
    "jsonl",
    "yaml",
    "yml",
    "toml",
    "ini",
    "log",
    ProgramType,
    "tex",
    "latex",
    "rst",
    "adoc",
    "asciidoc",
    "png",
    "jpg",
    "jpeg",
    "webp",
    "tif",
    "tiff",
    "bmp",
    "gif",
    "heic",
    "heif",
]

REFUSED = ("docm", "xlsm", "pptm")
# A migration may withdraw a historical reading without destroying its
# original. Restoration must build a new version or recheck a draft copy.
REVIEW_DOCUMENTS: tuple[FileType, ...] = (
    *GRAMMARS,
    "eml",
    "msg",
    "docx",
    "odt",
    "rtf",
    "xml",
    "dita",
    "ditamap",
    "md",
    "html",
    "htm",
    "xhtml",
    "epub",
    "adoc",
    "rst",
    "json",
    "jsonl",
    "yaml",
    "yml",
    "toml",
    "ini",
)
REVIEW_PRESENTATIONS: tuple[FileType, ...] = ("odp", "pptx")


class Label(BaseModel):
    model_config = ConfigDict(frozen=True)
    fr: str
    en: str


class Coverage(BaseModel):
    model_config = ConfigDict(frozen=True)
    included: Label
    excluded: Label
    citation: Label


class FormatRule(Coverage):
    extensions: tuple[FileType, ...]
    group: Literal["office", "diagram", "image", "web", "text", "code"]
    adapter: Literal[
        "svg",
        "drawio",
        "visio",
        "pdf",
        "ooxml",
        "ppt",
        "keynote",
        "rtf",
        "doc",
        "pages",
        "xls",
        "xlsb",
        "numbers",
        "odf",
        "delimited",
        "image",
        "html",
        "xhtml",
        "mail",
        "msg",
        "epub",
        "xml",
        "dita",
        "latex",
        "markdown",
        "asciidoc",
        "rst",
        "data",
        "log",
        "plain",
        "program",
    ]
    media_type: str
    container: Literal["text", "message", "package", "ole", "pdf", "rtf", "image"]
    preview: Literal["cell", "slide", "region", "text", "lines"]
    dependencies: tuple[str, ...]
    supports_ocr: bool


def describe(fr: str, en: str) -> Label:
    return Label(fr=fr, en=en)


class ArchiveRule(Coverage):
    extensions: tuple[str, ...]
    media_type: str
    reader: str
    preview: Literal["entries"] = "entries"
    supports_ocr: bool = False
    max_ratio: int = 200


ENTRY_POINTER = describe(
    "Chemin relatif puis repère du fichier publié. La lecture des scans dépend de chaque fichier.",
    "Relative path, then the published file’s own location. Scan support depends on each file.",
)
EXCLUDED_ENTRIES = describe(
    "Liens, chiffrement et fichiers spéciaux interdits. Pas d’ouverture des sous-archives.",
    "Links, encryption and special files are forbidden. Nested archives stay closed.",
)
ARCHIVE_RULES = (
    ArchiveRule(
        extensions=("zip",),
        media_type="application/zip",
        reader="zipfile",
        included=describe(
            "Dossiers et fichiers stockés ou compressés avec Deflate.",
            "Folders and files stored directly or compressed with Deflate.",
        ),
        excluded=EXCLUDED_ENTRIES,
        citation=ENTRY_POINTER,
    ),
    ArchiveRule(
        extensions=("tar",),
        media_type="application/x-tar",
        reader="tarfile",
        max_ratio=1,  # Ordinary TAR has no compression or sparse expansion.
        included=describe(
            "Fichiers ordinaires TAR, y compris les noms longs GNU ou PAX.",
            "Regular TAR files, including GNU and PAX long names.",
        ),
        excluded=EXCLUDED_ENTRIES,
        citation=ENTRY_POINTER,
    ),
    ArchiveRule(
        extensions=("tar.gz", "tgz"),
        media_type="application/gzip",
        reader="zlib + tarfile",
        included=describe(
            "Un flux Gzip contenant une archive TAR avec ses chemins.",
            "One Gzip stream containing a TAR archive with its paths.",
        ),
        excluded=EXCLUDED_ENTRIES,
        citation=ENTRY_POINTER,
    ),
    ArchiveRule(
        extensions=("gz",),
        media_type="application/gzip",
        reader="zlib",
        included=describe(
            "Un fichier sous le nom choisi sans le suffixe .gz, par exemple Notice.txt.",
            "One file using the selected name without .gz, such as Notice.txt.",
        ),
        excluded=describe(
            "Nom d’en-tête ignoré. Flux multiples et sous-archives refusés.",
            "Header name ignored. Multiple streams and nested archives rejected.",
        ),
        citation=ENTRY_POINTER,
    ),
    ArchiveRule(
        extensions=("7z",),
        media_type="application/x-7z-compressed",
        reader="libarchive",
        included=describe(
            "Fichiers et dossiers d’un seul volume 7Z, y compris les blocs solid.",
            "Files and folders from one 7Z volume, including solid blocks.",
        ),
        excluded=describe(
            "Liens, chiffrement et archives en plusieurs volumes refusés. Une erreur de bloc peut empêcher la lecture du lot.",
            "Links, encryption and split archives are rejected. A block failure can prevent reading the batch.",
        ),
        citation=ENTRY_POINTER,
    ),
)
ARCHIVES = tuple(ext for rule in ARCHIVE_RULES for ext in rule.extensions)


def available_archives() -> list[str]:
    return [ext for ext in ARCHIVES if ext != "7z" or seven_zip.available()]


DATA = Coverage(
    included=describe(
        "Clés, indices et valeurs. Un repère par valeur, avec le chemin et les lignes.",
        "Keys, indices and values. Each value has a path and source lines.",
    ),
    excluded=describe(
        "Commentaires et interpolation. Doublons, alias et balises YAML refusés. Les valeurs sensibles restent visibles.",
        "Comments and interpolation. Duplicate keys, aliases and YAML tags are rejected. Sensitive values remain visible.",
    ),
    citation=describe(
        "Enregistrement, chemin de la valeur et lignes",
        "Record, value path and lines",
    ),
)


PDF = Coverage(
    included=describe(
        "PDF et PDF/A, texte visible, colonnes, tableaux natifs ou numérisés à grille complète, champs AcroForm vérifiables et zones OCR reconnues",
        "PDF and PDF/A, visible text, columns, native or scanned tables with a complete grid, verifiable AcroForm fields and recognized OCR regions",
    ),
    excluded=describe(
        "Commentaires, champs cachés ou protégés, valeurs sans libellé imprimé ou sans apparence fiable, XFA. Pas d’adresse de cellule pour une grille ambiguë ou un scan sans valeur unique par case.",
        "Comments, hidden or protected fields, values without a printed label or reliable appearance, XFA. No cell addresses for ambiguous grids or scans without exactly one value per cell.",
    ),
    citation=describe(
        "Page physique, libellé et colonne si disponibles, zone, champ et valeur ou tableau et cellule",
        "Physical page, label and column when available, region, field and value or table and cell",
    ),
)
DOCUMENT = Coverage(
    included=describe(
        "Titres, listes, paragraphes, notes appelées, cellules et images PNG ou JPEG alignées sur le texte",
        "Headings, lists, paragraphs, referenced notes, cells and inline PNG or JPEG images",
    ),
    excluded=describe(
        "Champs, commentaires et texte masqué par un style. Images flottantes, liées ou à géométrie incertaine refusées.",
        "Fields, comments and text hidden by style. Floating, linked or ambiguous pictures are rejected.",
    ),
    citation=describe(
        "Section, bloc, cellule ou zone d’illustration",
        "Section, block, cell or illustration region",
    ),
)
WORKBOOK = Coverage(
    included=describe(
        "Valeurs enregistrées, libellés, dates et unités usuelles",
        "Saved values, labels, dates and common units",
    ),
    excluded=describe(
        "Éléments masqués, formules sans résultat, erreurs et graphiques",
        "Hidden content, unresolved formulas, errors and charts",
    ),
    citation=describe("Feuille, cellule et ligne", "Sheet, cell and row"),
)
ODS = Coverage(
    included=describe(
        "Texte des cellules et valeurs numériques ou dates enregistrées",
        "Cell text and saved numbers or dates",
    ),
    excluded=describe(
        "Formules sans résultat, erreurs, feuilles masquées et styles complexes",
        "Unresolved formulas, errors, hidden sheets and complex styles",
    ),
    citation=describe("Feuille, cellule et ligne", "Sheet, cell and row"),
)
SLIDE_PICTURES = Coverage(
    included=describe(
        "Texte, tableaux et reconnaissance des captures intégrées. Jusqu’à 10 images fixes rectangulaires par diapositive.",
        "Text, tables and recognition of embedded screenshots. Up to 10 still rectangular pictures per slide.",
    ),
    excluded=describe(
        "Notes, masques, diapositives et formes cachées, zones rognées ou recouvertes. Exportez en PDF les images liées ou à effets complexes.",
        "Notes, masters, hidden slides and shapes, cropped or covered areas. Export linked pictures or complex effects to PDF.",
    ),
    citation=describe(
        "Diapositive, bloc, cellule ou zone de l’image.",
        "Slide, block, cell or picture region.",
    ),
)
TABLE = Coverage(
    included=describe(
        "Lignes avec un nombre constant de colonnes",
        "Rows with a consistent column count",
    ),
    excluded=describe(
        "Interprétation des formules et de la mise en forme",
        "Formula evaluation and styling",
    ),
    citation=describe("Cellule et ligne", "Cell and row"),
)
IMAGE = Coverage(
    included=describe(
        "Texte reconnu après orientation", "Text recognized after orientation"
    ),
    excluded=describe(
        "Vues supplémentaires des images animées, fichier refusé",
        "Animated files with multiple frames are rejected",
    ),
    citation=describe("Image et zone OCR", "Image and OCR region"),
)
HEIF = Coverage(
    included=describe(
        "Photo HEIC ou HEIF fixe en HEVC, orientée avant lecture.",
        "Single HEIC or HEIF photo in HEVC, oriented before reading.",
    ),
    excluded=describe(
        "Métadonnées, miniatures et images auxiliaires. Les collections et séquences sont refusées.",
        "Metadata, thumbnails and auxiliary images. Collections and sequences are rejected.",
    ),
    citation=IMAGE.citation,
)
TIFF = Coverage(
    included=describe(
        "Texte reconnu sur chaque page après orientation",
        "Text recognized on each page after orientation",
    ),
    excluded=describe(
        "Pages au-delà de la limite OCR, fichier refusé",
        "Files exceeding the OCR page limit are rejected",
    ),
    citation=describe("Page et zone OCR", "Page and OCR region"),
)
HTML = Coverage(
    included=describe(
        "Texte statique, listes, citations et tableaux simples",
        "Static text, lists, quotes and simple tables",
    ),
    excluded=describe(
        "Blocs masqués reconnus, scripts et images. Styles externes ou ambigus refusés",
        "Recognized hidden blocks, scripts and images. External or ambiguous styles rejected",
    ),
    citation=describe(
        "Section, bloc, lignes et cellule", "Section, block, lines and cell"
    ),
)
MAIL = Coverage(
    included=describe(
        "Objet, auteur, date, corps texte ou HTML nettoyé et pièces lisibles avec leurs propres repères",
        "Subject, author, date, plain or cleaned HTML body and readable attachments with their own anchors",
    ),
    excluded=describe(
        "Destinataires, ressources liées, autres variantes, archives et courriers imbriqués. Vérifiez les pièces écartées et les données privées de l’original.",
        "Recipients, related resources, other alternatives, archives and nested mail. Check skipped files and private details in the original.",
    ),
    citation=describe(
        "Message, partie, numéro et nom de la pièce, puis repère interne",
        "Message, part, attachment number and name, then the source location",
    ),
)
EPUB = Coverage(
    included=describe(
        "Chapitres XHTML dans l’ordre de lecture, tableaux simples et styles locaux déclarés",
        "XHTML chapters in reading order, simple tables and declared local styles",
    ),
    excluded=describe(
        "Navigation, annexes hors séquence, images et contenu chiffré",
        "Navigation, non-linear supplements, images and encrypted content",
    ),
    citation=describe(
        "Chapitre, section, bloc, lignes et cellule",
        "Chapter, section, block, lines and cell",
    ),
)
XML = Coverage(
    included=describe(
        "Texte et titres des éléments XML, espaces de noms et rang des éléments répétés.",
        "XML element text and headings, namespaces and repeated element positions.",
    ),
    excluded=describe(
        "Métadonnées, commentaires, éléments masqués et schémas incorporés. DTD, styles complexes et inclusions refusés.",
        "Metadata, comments, hidden elements and embedded drawings. DTDs, complex styles and inclusions rejected.",
    ),
    citation=describe(
        "Chemin de l’élément, titre et lignes physiques",
        "Element path, heading and physical lines",
    ),
)
DITA = Coverage(
    included=describe(
        "Sujets, titres, étapes, code, libellés de carte et renvois autorisés du lot.",
        "Topics, headings, steps, code, map labels and authorized batch references.",
    ),
    excluded=describe(
        "Brouillons, métadonnées, cibles externes et ressources annexes. Pas de transclusion.",
        "Drafts, metadata, external targets and auxiliary resources. No transclusion.",
    ),
    citation=describe(
        "Sujet ou entrée de carte, étape, chemin et lignes physiques",
        "Topic or map entry, step, path and physical lines",
    ),
)
MD = Coverage(
    included=describe(
        "Markdown statique, titres, listes, citations, code littéral et cellules de tableaux à barres verticales",
        "Static Markdown, headings, lists, quotations, literal code and pipe table cells",
    ),
    excluded=describe(
        "En-tête YAML ou TOML, commentaires, images, texte barré et destinations de liens. HTML actif ou ambigu refusé.",
        "YAML or TOML front matter, comments, images, struck text and link targets. Active or ambiguous HTML is rejected.",
    ),
    citation=describe(
        "Chemin des titres, bloc ou cellule et lignes de la source",
        "Heading path, block or cell and source lines",
    ),
)
TXT = Coverage(
    included=describe(
        "Texte par paragraphe et titres soulignés de signes = ou -",
        "Plain text paragraphs and headings underlined with = or -",
    ),
    excluded=describe("Mise en forme et pièces jointes", "Styling and attachments"),
    citation=describe(
        "Chemin des titres, numéro de bloc et lignes de la source",
        "Heading path, block number and source lines",
    ),
)
PROGRAM = Coverage(
    included=describe(
        "Code statique et chaînes de caractères, par déclaration lorsque la structure le permet.",
        "Static code and string literals, split by declaration when the structure allows.",
    ),
    excluded=describe(
        "Commentaires, syntaxe non reconnue, exécution et dépendances externes.",
        "Comments, unrecognized syntax, execution and external dependencies.",
    ),
    citation=describe(
        "Lignes physiques et nom de la déclaration si disponible",
        "Physical lines and declaration name when available",
    ),
)


RULES = (
    FormatRule(
        extensions=("vsdx",),
        group="diagram",
        adapter="visio",
        media_type="application/vnd.ms-visio.drawing",
        container="package",
        preview="region",
        dependencies=("defusedxml", "pillow", "resvg_py"),
        supports_ocr=False,
        included=describe(
            "Visio, jusqu’à 64 pages. Libellés latins des formes simples, groupes et gabarits internes avec valeurs enregistrées. Aperçu PNG avec la police Inter.",
            "Visio, up to 64 pages. Latin labels on basic shapes, groups and internal masters with stored values. PNG preview using Inter.",
        ),
        excluded=describe(
            "Calques masqués, texte caché et pages de fond exclus. Macros, liens externes, champs dynamiques et tracés complexes refusés. Exportez en PDF si nécessaire.",
            "Hidden layers, hidden text and background pages excluded. Macros, external links, dynamic fields and complex paths rejected. Export to PDF if needed.",
        ),
        citation=describe(
            "Page, identifiant de forme Visio et zone surlignée.",
            "Page, Visio shape ID and highlighted region.",
        ),
    ),
    FormatRule(
        extensions=("drawio",),
        group="diagram",
        adapter="drawio",
        media_type="application/vnd.jgraph.mxfile",
        container="text",
        preview="region",
        dependencies=("defusedxml", "pillow", "resvg_py"),
        supports_ocr=False,
        included=describe(
            "Jusqu’à 64 pages XML ou compressées. Libellés latins des formes simples, groupes et liaisons directes. Aperçu PNG avec la police Inter.",
            "Up to 64 XML or compressed pages. Latin labels on basic shapes, groups and direct connectors. PNG preview using Inter.",
        ),
        excluded=describe(
            "Calques cachés, propriétés et info-bulles ignorés. Liens, images et tracés complexes refusés. Exportez en PDF si nécessaire.",
            "Hidden layers, properties and tooltips ignored. Links, images and complex routes rejected. Export to PDF if needed.",
        ),
        citation=describe(
            "Page, identifiant de cellule Draw.io et zone surlignée.",
            "Page, Draw.io cell ID and highlighted region.",
        ),
    ),
    FormatRule(
        extensions=("svg",),
        group="diagram",
        adapter="svg",
        media_type="image/svg+xml",
        container="text",
        preview="region",
        dependencies=("defusedxml", "pillow", "resvg_py"),
        supports_ocr=False,
        included=describe(
            "Libellés latins visibles et formes vectorielles simples sur une page. Aperçu PNG avec la police Inter.",
            "Visible Latin labels and simple vector shapes on one page. PNG preview using Inter.",
        ),
        excluded=describe(
            "Scripts, liens, images, masques et styles complexes refusés. Exportez en PDF si nécessaire. Les libellés masqués ou coupés sont écartés.",
            "Scripts, links, images, masks and complex styles rejected. Export to PDF if needed. Hidden or clipped labels are omitted.",
        ),
        citation=describe(
            "Page, identifiant de forme si disponible et zone surlignée.",
            "Page, shape ID when available and highlighted region.",
        ),
    ),
    FormatRule(
        extensions=("pdf",),
        group="office",
        adapter="pdf",
        media_type="application/pdf",
        container="pdf",
        preview="region",
        dependencies=(
            "pypdf",
            "pypdfium2",
            "pillow",
        ),
        supports_ocr=True,
        **PDF.model_dump(),
    ),
    FormatRule(
        extensions=("docx",),
        group="office",
        adapter="ooxml",
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        container="package",
        preview="text",
        dependencies=("defusedxml",),
        supports_ocr=True,
        **DOCUMENT.model_dump(),
    ),
    FormatRule(
        extensions=("doc",),
        group="office",
        adapter="doc",
        media_type="application/msword",
        container="ole",
        preview="text",
        dependencies=("olefile",),
        supports_ocr=True,
        included=DOCUMENT.included,
        excluded=describe(
            "Word 97–2003 uniquement. Champs dynamiques, commentaires et texte masqué exclus. Chiffrement, macros, tableaux complexes et dessins libres refusés.",
            "Word 97–2003 only. Dynamic fields, comments and hidden text excluded. Encryption, macros, complex tables and free-floating drawings rejected.",
        ),
        citation=DOCUMENT.citation,
    ),
    FormatRule(
        extensions=("pages",),
        group="office",
        adapter="pages",
        media_type="application/vnd.apple.pages",
        container="package",
        preview="text",
        dependencies=("defusedxml",),
        supports_ocr=True,
        included=DOCUMENT.included,
        excluded=describe(
            "Pages récent en fichier unique. Commentaires et aperçus exclus. Révisions en attente, dessins flottants, effets et contenus chiffrés refusés.",
            "Modern single-file Pages. Comments and previews excluded. Pending changes, floating shapes, effects and encrypted content are rejected.",
        ),
        citation=DOCUMENT.citation,
    ),
    FormatRule(
        extensions=("rtf",),
        group="office",
        adapter="rtf",
        media_type="application/rtf",
        container="rtf",
        preview="text",
        dependencies=(),
        supports_ocr=True,
        included=DOCUMENT.included,
        excluded=describe(
            "Champs, objets, commentaires, suppressions et texte masqué. Grilles imbriquées ou fusionnées, dessins flottants et images ambiguës refusés.",
            "Fields, objects, comments, deletions and hidden text. Nested or merged grids, floating shapes and ambiguous pictures are rejected.",
        ),
        citation=DOCUMENT.citation,
    ),
    FormatRule(
        extensions=("xlsx",),
        group="office",
        adapter="ooxml",
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        container="package",
        preview="cell",
        dependencies=("defusedxml",),
        supports_ocr=False,
        **WORKBOOK.model_dump(),
    ),
    FormatRule(
        extensions=("xlsb",),
        group="office",
        adapter="xlsb",
        media_type="application/vnd.ms-excel.sheet.binary.macroEnabled.12",
        container="package",
        preview="cell",
        dependencies=("defusedxml", "olefile"),
        supports_ocr=False,
        included=WORKBOOK.included,
        excluded=describe(
            "Éléments masqués, erreurs et graphiques. Fichiers chiffrés ou avec macros détectées refusés.",
            "Hidden content, errors and charts. Encrypted files and detected macros are rejected.",
        ),
        citation=WORKBOOK.citation,
    ),
    FormatRule(
        extensions=("xls",),
        group="office",
        adapter="xls",
        media_type="application/vnd.ms-excel",
        container="ole",
        preview="cell",
        dependencies=("xlrd",),
        supports_ocr=False,
        **WORKBOOK.model_dump(),
    ),
    FormatRule(
        extensions=("numbers",),
        group="office",
        adapter="numbers",
        media_type="application/vnd.apple.numbers",
        container="package",
        preview="cell",
        dependencies=("defusedxml",),
        supports_ocr=False,
        included=describe(
            "Tableaux visibles, en-têtes, valeurs enregistrées, dates et unités courantes des fichiers Numbers récents.",
            "Visible tables, headers, saved values, dates and common units in modern Numbers files.",
        ),
        excluded=describe(
            "Éléments masqués, graphiques et commentaires. Documents chiffrés ou tableaux complexes non pris en charge.",
            "Hidden data, charts and comments. Encrypted documents and complex tables are unsupported.",
        ),
        citation=describe("Feuille, tableau et cellule.", "Sheet, table and cell."),
    ),
    FormatRule(
        extensions=("pptx",),
        group="office",
        adapter="ooxml",
        media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
        container="package",
        preview="slide",
        dependencies=("defusedxml", "pillow"),
        supports_ocr=True,
        **SLIDE_PICTURES.model_dump(),
    ),
    FormatRule(
        extensions=("ppt",),
        group="office",
        adapter="ppt",
        media_type="application/vnd.ms-powerpoint",
        container="ole",
        preview="slide",
        dependencies=("olefile", "pillow"),
        supports_ocr=True,
        included=describe(
            "PowerPoint 97–2003, textes visibles, tableaux rectangulaires et captures intégrées PNG ou JPEG de la dernière édition.",
            "PowerPoint 97–2003, visible text, rectangular tables and embedded PNG or JPEG screenshots in the latest edit.",
        ),
        excluded=describe(
            "Diapositives et formes masquées, notes, masques et objets incorporés. Grilles ambiguës, effets complexes ou images liées refusés.",
            "Hidden slides and shapes, notes, masters and embedded objects. Ambiguous grids, complex effects and linked pictures are rejected.",
        ),
        citation=SLIDE_PICTURES.citation,
    ),
    FormatRule(
        extensions=("key",),
        group="office",
        adapter="keynote",
        media_type="application/vnd.apple.keynote",
        container="package",
        preview="slide",
        dependencies=("defusedxml", "pillow"),
        supports_ocr=True,
        included=describe(
            "Keynote récent en un seul fichier, texte, cellules et captures PNG ou JPEG intégrées sans retouche.",
            "Modern single-file Keynote presentations, text, table cells and unedited embedded PNG or JPEG screenshots.",
        ),
        excluded=describe(
            "Diapositives ignorées, notes, masques, graphiques et commentaires. Documents chiffrés ou anciens, images masquées, transformées ou liées refusés.",
            "Skipped slides, notes, masters, charts and comments. Encrypted or legacy files and masked, transformed or linked pictures are rejected.",
        ),
        citation=SLIDE_PICTURES.citation,
    ),
    FormatRule(
        extensions=("odt",),
        group="office",
        adapter="odf",
        media_type="application/vnd.oasis.opendocument.text",
        container="package",
        preview="text",
        dependencies=("defusedxml",),
        supports_ocr=True,
        **DOCUMENT.model_dump(),
    ),
    FormatRule(
        extensions=("ods",),
        group="office",
        adapter="odf",
        media_type="application/vnd.oasis.opendocument.spreadsheet",
        container="package",
        preview="cell",
        dependencies=("defusedxml",),
        supports_ocr=False,
        **ODS.model_dump(),
    ),
    FormatRule(
        extensions=("odp",),
        group="office",
        adapter="odf",
        media_type="application/vnd.oasis.opendocument.presentation",
        container="package",
        preview="slide",
        dependencies=("defusedxml", "pillow"),
        supports_ocr=True,
        **SLIDE_PICTURES.model_dump(),
    ),
    FormatRule(
        extensions=("csv",),
        group="office",
        adapter="delimited",
        media_type="text/csv",
        container="text",
        preview="cell",
        dependencies=(),
        supports_ocr=False,
        **TABLE.model_dump(),
    ),
    FormatRule(
        extensions=("tsv",),
        group="office",
        adapter="delimited",
        media_type="text/tab-separated-values",
        container="text",
        preview="cell",
        dependencies=(),
        supports_ocr=False,
        **TABLE.model_dump(),
    ),
    FormatRule(
        extensions=("png",),
        group="image",
        adapter="image",
        media_type="image/png",
        container="image",
        preview="region",
        dependencies=("pillow",),
        supports_ocr=True,
        **IMAGE.model_dump(),
    ),
    FormatRule(
        extensions=(
            "jpg",
            "jpeg",
        ),
        group="image",
        adapter="image",
        media_type="image/jpeg",
        container="image",
        preview="region",
        dependencies=("pillow",),
        supports_ocr=True,
        **IMAGE.model_dump(),
    ),
    FormatRule(
        extensions=("webp",),
        group="image",
        adapter="image",
        media_type="image/webp",
        container="image",
        preview="region",
        dependencies=("pillow",),
        supports_ocr=True,
        **IMAGE.model_dump(),
    ),
    FormatRule(
        extensions=(
            "tif",
            "tiff",
        ),
        group="image",
        adapter="image",
        media_type="image/tiff",
        container="image",
        preview="region",
        dependencies=("pillow",),
        supports_ocr=True,
        **TIFF.model_dump(),
    ),
    FormatRule(
        extensions=("bmp",),
        group="image",
        adapter="image",
        media_type="image/bmp",
        container="image",
        preview="region",
        dependencies=("pillow",),
        supports_ocr=True,
        **IMAGE.model_dump(),
    ),
    FormatRule(
        extensions=("gif",),
        group="image",
        adapter="image",
        media_type="image/gif",
        container="image",
        preview="region",
        dependencies=("pillow",),
        supports_ocr=True,
        included=describe(
            "Chaque vue du GIF, même brève, dans l’ordre de la première boucle. Limite de 96 millions de pixels cumulés.",
            "Every GIF frame, even a brief one, in first-loop order. Up to 96 million pixels across frames.",
        ),
        excluded=describe(
            "Commentaires et boucles répétées. Au-delà des limites, le fichier entier est refusé.",
            "Comments and repeated loops. Exceeding a limit rejects the entire file.",
        ),
        citation=describe("Vue et zone OCR", "Frame and OCR region"),
    ),
    FormatRule(
        extensions=("heic",),
        group="image",
        adapter="image",
        media_type="image/heic",
        container="image",
        preview="region",
        dependencies=("pillow", "pillow_heif"),
        supports_ocr=True,
        **HEIF.model_dump(),
    ),
    FormatRule(
        extensions=("heif",),
        group="image",
        adapter="image",
        media_type="image/heif",
        container="image",
        preview="region",
        dependencies=("pillow", "pillow_heif"),
        supports_ocr=True,
        **HEIF.model_dump(),
    ),
    FormatRule(
        extensions=(
            "html",
            "htm",
        ),
        group="web",
        adapter="html",
        media_type="text/html",
        container="text",
        preview="text",
        dependencies=("defusedxml", "tinycss2"),
        supports_ocr=False,
        **HTML.model_dump(),
    ),
    FormatRule(
        extensions=("xhtml",),
        group="web",
        adapter="xhtml",
        media_type="application/xhtml+xml",
        container="text",
        preview="text",
        dependencies=("defusedxml", "tinycss2"),
        supports_ocr=False,
        **HTML.model_dump(),
    ),
    FormatRule(
        extensions=("eml",),
        group="web",
        adapter="mail",
        media_type="message/rfc822",
        container="message",
        preview="text",
        dependencies=("defusedxml", "tinycss2"),
        supports_ocr=True,
        **MAIL.model_dump(),
    ),
    FormatRule(
        extensions=("msg",),
        group="web",
        adapter="msg",
        media_type="application/vnd.ms-outlook",
        container="ole",
        preview="text",
        dependencies=("olefile", "defusedxml", "tinycss2"),
        supports_ocr=True,
        **MAIL.model_dump(),
    ),
    FormatRule(
        extensions=("mbox",),
        group="web",
        adapter="mail",
        media_type="application/mbox",
        container="message",
        preview="text",
        dependencies=("defusedxml", "tinycss2"),
        supports_ocr=True,
        included=describe(
            "MBOX avec séparateurs From, jusqu’à 100 messages, 24 pièces par message et 64 au total. Objet, auteur, date, corps et pièces lisibles.",
            "MBOX with From separators, up to 100 messages, 24 attachments per message and 64 overall. Subject, author, date, body and readable attachments.",
        ),
        excluded=describe(
            "Enveloppes de transport et destinataires exclus. Boîtes à longueur déclarée ou séparateurs ambigus refusés. Exportez en EML en cas de doute.",
            "Transport envelopes and recipients excluded. Length-based mailboxes and ambiguous separators rejected. Export as EML when unsure.",
        ),
        citation=MAIL.citation,
    ),
    FormatRule(
        extensions=("epub",),
        group="web",
        adapter="epub",
        media_type="application/epub+zip",
        container="package",
        preview="text",
        dependencies=("defusedxml", "tinycss2"),
        supports_ocr=False,
        **EPUB.model_dump(),
    ),
    FormatRule(
        extensions=("xml",),
        group="web",
        adapter="xml",
        media_type="application/xml",
        container="text",
        preview="lines",
        dependencies=("defusedxml",),
        supports_ocr=False,
        **XML.model_dump(),
    ),
    FormatRule(
        extensions=(
            "dita",
            "ditamap",
        ),
        group="web",
        adapter="dita",
        media_type="application/xml",
        container="text",
        preview="lines",
        dependencies=("defusedxml",),
        supports_ocr=False,
        **DITA.model_dump(),
    ),
    FormatRule(
        extensions=("txt",),
        group="text",
        adapter="plain",
        media_type="text/plain",
        container="text",
        preview="lines",
        dependencies=(),
        supports_ocr=False,
        **TXT.model_dump(),
    ),
    FormatRule(
        extensions=("md",),
        group="text",
        adapter="markdown",
        media_type="text/markdown",
        container="text",
        preview="lines",
        dependencies=("markdown_it",),
        supports_ocr=False,
        **MD.model_dump(),
    ),
    FormatRule(
        extensions=("tex", "latex"),
        group="text",
        adapter="latex",
        media_type="application/x-latex",
        container="text",
        preview="lines",
        dependencies=(),
        supports_ocr=False,
        included=describe(
            "LaTeX autonome, titres, paragraphes, listes, notes et formules en texte statique.",
            "Standalone LaTeX, headings, paragraphs, lists, footnotes and static formula text.",
        ),
        excluded=describe(
            "Préambule et commentaires exclus. Commandes dynamiques, fichiers liés et extensions non gérées refusés. Fournir un PDF vérifié si nécessaire.",
            "Preamble and comments excluded. Dynamic commands, linked files and unsupported packages rejected. Supply a verified PDF if needed.",
        ),
        citation=describe(
            "Section, bloc et lignes de la source.",
            "Section, block and source lines.",
        ),
    ),
    FormatRule(
        extensions=("adoc", "asciidoc"),
        group="text",
        adapter="asciidoc",
        media_type="text/asciidoc",
        container="text",
        preview="lines",
        dependencies=(),
        supports_ocr=False,
        included=describe(
            "AsciiDoc statique, sections, listes, citations, code littéral et tableaux simples.",
            "Static AsciiDoc, sections, lists, quotes, literal code and simple tables.",
        ),
        excluded=describe(
            "Commentaires, attributs et cibles de liens exclus. Inclusions, conditions et substitutions non résolues refusées.",
            "Comments, attributes and link targets excluded. Includes, conditions and unresolved substitutions rejected.",
        ),
        citation=describe(
            "Section, bloc, lignes et cellule", "Section, block, lines and cell"
        ),
    ),
    FormatRule(
        extensions=("rst",),
        group="text",
        adapter="rst",
        media_type="text/x-rst",
        container="text",
        preview="lines",
        dependencies=(),
        supports_ocr=False,
        included=describe(
            "reStructuredText statique, sections, listes, citations, code littéral et tableaux simples.",
            "Static reStructuredText, sections, lists, quotes, literal code and simple tables.",
        ),
        excluded=describe(
            "Commentaires et cibles de liens exclus. Inclusions, directives actives et substitutions refusées.",
            "Comments and link targets excluded. Includes, active directives and substitutions rejected.",
        ),
        citation=describe(
            "Section, bloc, lignes et cellule", "Section, block, lines and cell"
        ),
    ),
    FormatRule(
        extensions=("log",),
        group="text",
        adapter="log",
        media_type="text/plain",
        container="text",
        preview="lines",
        dependencies=(),
        supports_ocr=False,
        included=describe(
            "Événements et lignes de continuation indentées. Les valeurs sont visibles dans l’aperçu.",
            "Events and indented continuations. Values are visible in previews.",
        ),
        excluded=describe(
            "Aucune exécution. Séquences de contrôle refusées. Retirez les secrets avant l’import.",
            "No execution. Control sequences rejected. Remove secrets before import.",
        ),
        citation=describe(
            "Événement et lignes physiques",
            "Event and physical lines",
        ),
    ),
    FormatRule(
        extensions=("json",),
        group="text",
        adapter="data",
        media_type="application/json",
        container="text",
        preview="lines",
        dependencies=(),
        supports_ocr=False,
        **DATA.model_dump(),
    ),
    FormatRule(
        extensions=("jsonl",),
        group="text",
        adapter="data",
        media_type="application/x-ndjson",
        container="text",
        preview="lines",
        dependencies=(),
        supports_ocr=False,
        **DATA.model_dump(),
    ),
    FormatRule(
        extensions=(
            "yaml",
            "yml",
        ),
        group="text",
        adapter="data",
        media_type="application/yaml",
        container="text",
        preview="lines",
        dependencies=("yaml",),
        supports_ocr=False,
        **DATA.model_dump(),
    ),
    FormatRule(
        extensions=("toml",),
        group="text",
        adapter="data",
        media_type="application/toml",
        container="text",
        preview="lines",
        dependencies=(),
        supports_ocr=False,
        **DATA.model_dump(),
    ),
    FormatRule(
        extensions=("ini",),
        group="text",
        adapter="data",
        media_type="text/plain",
        container="text",
        preview="lines",
        dependencies=(),
        supports_ocr=False,
        **DATA.model_dump(),
    ),
    *(
        FormatRule(
            extensions=(ext,),
            group="code",
            adapter="program",
            media_type="text/plain",
            container="text",
            preview="lines",
            dependencies=("tree_sitter", "tree_sitter_" + grammar),
            supports_ocr=False,
            **PROGRAM.model_dump(),
        )
        for ext, grammar in GRAMMARS.items()
    ),
)
BY_EXTENSION: dict[str, FormatRule] = {
    ext: rule for rule in RULES for ext in rule.extensions
}
if set(BY_EXTENSION) != set(get_args(FileType)) or len(BY_EXTENSION) != sum(
    len(rule.extensions) for rule in RULES
):
    raise RuntimeError("The document registry must map every file type exactly once")

IMAGE_TYPES = {
    ext: "HEIF" if ext == "heic" else rule.media_type.split("/")[1].upper()
    for ext, rule in BY_EXTENSION.items()
    if rule.adapter == "image"
}
LARGE_FORMATS = frozenset({"pdf", *IMAGE_TYPES})
COMPOUND_TYPES = frozenset(
    ext for ext, rule in BY_EXTENSION.items() if rule.container == "ole"
)
PACKAGES = frozenset(
    ext for ext, rule in BY_EXTENSION.items() if rule.container == "package"
)


def refusal(extension: str) -> str:
    return "macros_refused" if extension.lower() in REFUSED else "unsupported_format"
