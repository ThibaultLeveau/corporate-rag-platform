"""Build the bilingual API reference and executable cURL snippets from OpenAPI."""

import hashlib
import json
import re
from pathlib import Path
from typing import Any


def example_file(fmt: str, content: str) -> str:
    digest = hashlib.sha256(content.encode()).hexdigest()
    return f'format:"{fmt}",content:({json.dumps(content)}|@base64),sha256:"{digest}"'


# Access level, French task, English task, jq expression for a fictitious payload.
operations = {
    "health": (
        "public",
        "Vérifier PostgreSQL et pgvector",
        "Check PostgreSQL and pgvector",
        "",
    ),
    "login": (
        "public",
        "Ouvrir une session de 12 h",
        "Start a 12-hour session",
        "{email:env.EMAIL,password:env.PASSWORD}",
    ),
    "session": (
        "signed",
        "Lire son profil et les organisations actives",
        "Read profile and active organizations",
        "",
    ),
    "logout": ("signed", "Fermer la session courante", "End current session", ""),
    "password": (
        "signed",
        "Changer son mot de passe et révoquer les autres sessions",
        "Change password and revoke other sessions",
        "{current:env.PASSWORD,password:env.NEXT_PASSWORD}",
    ),
    "organizations": (
        "operator",
        "Lister les organisations et leurs responsables",
        "List organizations and owners",
        "",
    ),
    "create_organization": (
        "operator",
        "Créer une organisation et inviter son responsable",
        "Create an organization and invite its owner",
        '{name:"Atlas",email:env.OWNER_EMAIL}',
    ),
    "renew_owner_invitation": (
        "operator",
        "Renouveler une invitation de responsable en attente",
        "Renew a pending owner invitation",
        "",
    ),
    "preview_invitation": (
        "public",
        "Vérifier une invitation privée",
        "Preview a private invitation",
        "{token:env.TOKEN}",
    ),
    "accept": (
        "public",
        "Accepter une invitation avec le mot de passe choisi ou existant",
        "Accept an invitation with a new or existing password",
        '{token:env.TOKEN,name:"Camille Durand",password:env.PASSWORD}',
    ),
    "choose": (
        "member",
        "Sélectionner une organisation active",
        "Select an active organization",
        "",
    ),
    "preference": (
        "member",
        "Changer sa langue ou rétablir la valeur par défaut avec null",
        "Set personal language or restore default with null",
        '{language:"en"}',
    ),
    "access": (
        "member",
        "Vérifier ses équipes, branches et délégations effectives",
        "Check effective teams, branches and grants",
        "",
    ),
    "read_directory": (
        "admin",
        "Lire branches, équipes, membres et invitations",
        "Read branches, teams, members and invitations",
        "",
    ),
    "create_node": (
        "admin",
        "Créer une branche ou une équipe. Une équipe exige une branche",
        "Create a branch or team. A team requires a branch",
        "{name:env.NAME,parent_id:(env.PARENT_ID // null)}",
    ),
    "preview_move": (
        "admin",
        "Prévisualiser les effets avant déplacement",
        "Preview the impact before moving",
        "{name:env.NAME,parent_id:(env.PARENT_ID // null)}",
    ),
    "update_node": (
        "admin",
        "Renommer ou déplacer avec la confirmation de prévisualisation",
        "Rename or move with the preview confirmation",
        "{name:env.NAME,parent_id:(env.PARENT_ID // null),confirmation:env.CONFIRMATION}",
    ),
    "delete_node": (
        "admin",
        "Supprimer une branche ou une équipe vide",
        "Delete an empty branch or team",
        "",
    ),
    "invite": (
        "admin",
        "Inviter un membre ou renouveler son lien de 48 h",
        "Invite a member or renew their 48-hour link",
        '{email:env.MEMBER_EMAIL,role:"member"}',
    ),
    "revoke": (
        "admin",
        "Révoquer une invitation en attente",
        "Revoke a pending invitation",
        "",
    ),
    "update_member": (
        "admin",
        "Remplacer le rôle, l’état, les équipes et les délégations. Responsable protégé",
        "Replace role, status, teams and grants. Owner protected",
        '{role:"member",active:true,teams:[env.TEAM_ID],grants:{common:false,branches:[],teams:[env.TEAM_ID]}}',
    ),
    "defaults": (
        "owner",
        "Renommer et définir la langue par défaut",
        "Rename and set the default language",
        '{name:"Atlas",language:"fr"}',
    ),
    "generation_settings": (
        "owner",
        "Lister les modèles autorisés et vérifier la présence de la clé",
        "List approved models and check key status",
        "",
    ),
    "configure": (
        "owner",
        "Choisir la génération. Omettre key pour conserver la clé du fournisseur connecté",
        "Choose generation. Omit key to keep the connected provider’s key",
        "{provider:env.PROVIDER,model:env.MODEL,key:env.DEMO_KEY}",
    ),
    "discover_models": (
        "owner",
        "Détecter les modèles approuvés visibles avec la clé actuelle. Liste vide si aucun ne correspond. Réglages modifiés en cours de lecture, 409",
        "Discover approved models visible to the current key. An empty list means no match. Changed settings during discovery give 409",
        "",
    ),
    "test_connection": (
        "owner",
        "Tester la connexion avec un message synthétique potentiellement facturé. Changement en cours de test, 409",
        "Test with a potentially billable synthetic message. Changes during the test give 409",
        "",
    ),
    "remove_key": (
        "owner",
        "Retirer la clé et désactiver la génération",
        "Remove the key and disable generation",
        "",
    ),
    "connect_provider": (
        "owner",
        "Connecter ou renouveler une clé pour un fournisseur et un usage sans changer de modèle",
        "Connect or rotate a key for one provider and purpose without switching models",
        "{provider:env.PROVIDER,key:env.DEMO_KEY}",
    ),
    "provider_models": (
        "owner",
        "Lister les modèles approuvés accessibles pour cet usage. Clé modifiée pendant la lecture, 409",
        "List approved models visible for this purpose. Key changes during discovery give 409",
        "{provider:env.PROVIDER}",
    ),
    "test_provider": (
        "owner",
        "Tester un modèle connecté sans document avant de le sélectionner. Clé modifiée pendant le test, 409",
        "Test a connected model without documents before selecting it. Key changes during the test give 409",
        "{provider:env.PROVIDER,model:env.MODEL}",
    ),
    "disconnect_provider": (
        "owner",
        "Retirer une clé par fournisseur et usage, sans bascule automatique",
        "Remove a provider key for one purpose without automatic fallback",
        "",
    ),
    "organization_index": (
        "owner",
        "Lire les modèles d’embedding, les connexions et le changement en cours",
        "Read embedding models, connections and pending index changes",
        "",
    ),
    "change_index": (
        "owner",
        "Choisir l’embedding de cette organisation. Autoriser la réindexation avec reindex",
        "Choose this organization’s embedding model. Set reindex to approve reindexing",
        "{provider:env.PROVIDER,model:env.MODEL,reindex:false}",
    ),
    "cancel_index": (
        "owner",
        "Annuler la réindexation et conserver l’index actuel",
        "Cancel reindexing and keep the current index",
        "",
    ),
    "embedding_options": (
        "operator",
        "Lister les modèles d’embedding et l’état de l’index",
        "List embedding models and index status",
        "",
    ),
    "choose_embedding": (
        "operator",
        "Choisir un modèle approuvé avant la première indexation",
        "Choose an approved model before first indexing",
        "{model:env.EMBEDDING_MODEL}",
    ),
    "integrations": (
        "owner",
        "Ouvrir le catalogue et les connexions ServiceNow",
        "Open the catalogue and ServiceNow connections",
        "",
    ),
    "install_servicenow": (
        "owner",
        "Préparer une instance sans secret ni accès",
        "Prepare an instance without credentials or access",
        '{name:"Sandbox",origin:"https://sandbox.service-now.com",environment:"dev",policy:{mode:"both"}}',
    ),
    "update_servicenow": (
        "owner",
        "Modifier une connexion à révision connue. Les secrets omis sont conservés",
        "Update a known revision. Omitted credentials are kept",
        '{name:"Sandbox",origin:"https://sandbox.service-now.com",environment:"dev",revision:(env.SN_REVISION|tonumber),policy:{mode:"search"}}',
    ),
    "manage_servicenow": (
        "owner",
        "Simuler, tester, activer, interrompre ou purger une connexion",
        "Simulate, test, activate, pause or purge a connection",
        '{revision:(env.SN_REVISION|tonumber),action:(env.SN_ACTION // "simulate"),confirm:(if env.SN_ACTION=="purge" then env.CONNECTION_ID else null end)}',
    ),
    "servicenow_accounts": (
        "member",
        "Voir ses associations ServiceNow",
        "View personal ServiceNow links",
        "",
    ),
    "link_servicenow": (
        "member",
        "Associer ou dissocier son compte ServiceNow",
        "Link or unlink your ServiceNow account",
        '{action:"unlink"}',
    ),
    "dispatch_servicenow": (
        "servicenow",
        "Réclamer une demande unique via le profil REST serveur",
        "Claim exactly one request using the server REST profile",
        "{installation:env.CONNECTION_ID, request_id:env.SN_REQUEST}",
    ),
    "get_import_limits": (
        "owner",
        "Consulter les quotas, le stockage et les octets réservés",
        "Read quotas, storage use and reserved bytes",
        "",
    ),
    "set_import_limits": (
        "owner",
        "Définir les plafonds des dépôts, lots et versions",
        "Set file, batch and version storage limits",
        "{file_mib:8,batch_mib:256,batch_files:250,storage_mib:5120}",
    ),
    "ingestion_capabilities": (
        "contributor",
        "Vérifier les formats, les limites et les langues OCR disponibles avant l’envoi",
        "Check available formats, limits and OCR languages before upload",
        "",
    ),
    "list_imports": (
        "member",
        "Suivre ses propres lots encore autorisés",
        "Track your own accessible batches",
        "",
    ),
    "create_import": (
        "contributor",
        "Préparer un dossier avec ses chemins et empreintes",
        "Prepare a directory with paths and checksums",
        '{request_id:env.REQUEST_ID,team_id:env.TEAM_ID,files:[{path:"Equipe/Guide.txt",size:5,sha256:"'
        + hashlib.sha256(b"Atlas").hexdigest()
        + '"}]}',
    ),
    "create_archive_import": (
        "contributor",
        "Préparer le transfert binaire d’une archive en aperçu seul",
        "Prepare a binary archive transfer in preview-only mode",
        "{team_id:env.TEAM_ID,preview_only:true,archive:{path:env.ARCHIVE_NAME,size:(env.ARCHIVE_BYTES|tonumber),sha256:env.ARCHIVE_SHA256}}",
    ),
    "expand_archive": (
        "contributor",
        "Ouvrir son archive vérifiée et contrôler chaque entrée avant simulation",
        "Open your verified archive and check each entry before preview",
        "",
    ),
    "import_zip": (
        "contributor",
        "Importer un ZIP en base64 en aperçu seul (compatibilité)",
        "Import a base64 ZIP in preview-only mode (legacy)",
        "{request_id:env.REQUEST_ID,team_id:env.TEAM_ID,preview_only:true,content:env.ZIP_BASE64,sha256:env.ZIP_SHA256}",
    ),
    "add_import_items": (
        "contributor",
        "Ajouter des fichiers à son lot en cours de réception",
        "Append files to a batch that is still receiving items",
        '{files:[{path:"Equipe/Second.txt",size:5,sha256:"'
        + hashlib.sha256(b"Other").hexdigest()
        + '"}]}',
    ),
    "remove_import_item": (
        "contributor",
        "Retirer une ligne avant confirmation du dépôt",
        "Remove an entry before confirming the upload",
        "",
    ),
    "list_import_items": (
        "contributor",
        "Consulter ses éléments par état, avec taille, temps et avertissements",
        "Read your items by state, with size, timing and warnings",
        "",
    ),
    "import_report_json": (
        "contributor",
        "Exporter tout le filtre du lot en JSON selon ses droits actuels",
        "Export all matching items as JSON under current permissions",
        "",
    ),
    "import_report_csv": (
        "contributor",
        "Exporter le même filtre en CSV avec chemins protégés pour le tableur",
        "Export the same selection as CSV with spreadsheet-safe paths",
        "",
    ),
    "get_import": (
        "contributor",
        "Relire les fichiers, conflits et statuts du lot",
        "Read batch files, conflicts and live states",
        "",
    ),
    "start_upload": (
        "contributor",
        "Réserver ou retrouver le dépôt privé de cette ligne",
        "Reserve or resume this entry’s private upload",
        "",
    ),
    "read_upload": (
        "contributor",
        "Lire les octets reçus et les parties manquantes",
        "Read received byte counts and missing parts",
        "",
    ),
    "upload_part": (
        "contributor",
        "Transférer ou rejouer une partie avec son empreinte SHA-256",
        "Send or replay a part with its SHA-256 checksum",
        "application/octet-stream",
    ),
    "complete_upload": (
        "contributor",
        "Vérifier le fichier complet avant publication",
        "Verify the whole file before publication",
        "",
    ),
    "abandon_upload": (
        "contributor",
        "Abandonner ce dépôt temporaire et libérer sa réservation",
        "Abandon this temporary upload and release its reservation",
        "",
    ),
    "preview_import": (
        "contributor",
        "Simuler les décisions du lot privé sans publier",
        "Preview private batch decisions before publishing",
        '{decisions:[{position:(env.POSITION|tonumber),action:"publish"}]}',
    ),
    "commit_import": (
        "contributor",
        "Confirmer la simulation et suivre le lot dans Location",
        "Confirm the preview and track the batch using Location",
        '{confirmation:env.IMPORT_CONFIRMATION,decisions:[{position:(env.POSITION|tonumber),action:"publish"}]}',
    ),
    "submit_item": (
        "contributor",
        "Envoyer un fichier manquant ou décider d’une action",
        "Send a missing file or select an action",
        '{action:"publish"} + (if env.UPLOAD_ID or env.ZIP_STAGED=="true" then {} else {content:("Atlas"|@base64)} end)',
    ),
    "cancel_import": (
        "contributor",
        "Abandonner les dépôts et, sur demande, arrêter ses indexations en cours",
        "Discard pending uploads and optionally stop your running indexing jobs",
        "",
    ),
    "forget_import": (
        "contributor",
        "Retirer le suivi sans supprimer les documents reçus",
        "Remove tracking while keeping submitted documents",
        "",
    ),
    "get_capture": (
        "owner",
        "Lire les règles de reconnaissance et de contrôle",
        "Read recognition and review rules",
        "",
    ),
    "set_capture": (
        "owner",
        "Définir l’OCR local et le contrôle avant publication",
        "Set local OCR and pre-publication review",
        '{enabled:(env.OCR_DISABLED!="1"),automatic_language:(env.OCR_AUTO=="1"),languages:"fr+en",threshold:((env.OCR_THRESHOLD // "80")|tonumber),page_limit:30,validation:(env.OCR_REVIEW // "scans")}',
    ),
    "read_review": (
        "contributor",
        "Repérer les valeurs incertaines, les passages prioritaires et la révision",
        "Find uncertain values, priority passages and the revision",
        "",
    ),
    "submit_review": (
        "contributor",
        "Corriger un passage ou valider la révision relue",
        "Correct a passage or approve the reviewed revision",
        '{revision:(env.REVIEW_REVISION|tonumber)} + (if env.REVIEW_ACTION=="correct" then {action:"correct",position:(env.POSITION|tonumber),body:env.CORRECTION_TEXT,reason:env.CORRECTION_REASON} elif env.REVIEW_ACTION=="approve" and (env.CORRECTION_TEXT|not) then {action:"approve"} + (if env.EXCLUDED_PAGES then {excluded_pages:(env.EXCLUDED_PAGES|fromjson)} else {} end) else error("REVIEW_ACTION") end)',
    ),
    "start_recognition": (
        "contributor",
        "Relire des pages en revue ou récupérer un scan sans texte",
        "Reread pages in review or recover a scan with no text",
        '{pages:[(env.PAGE|tonumber)],mode:"force",language:"auto",revision:(env.REVIEW_REVISION|tonumber)}',
    ),
    "compare_recognition": (
        "contributor",
        "Suivre la lecture et comparer une page avant et après",
        "Track the reading and compare one page before and after",
        "",
    ),
    "recognition_original": (
        "contributor",
        "Afficher une page sélectionnée de l’original pendant la comparaison",
        "Inspect a selected page of the original during comparison",
        "",
    ),
    "decide_recognition": (
        "contributor",
        "Appliquer ou écarter la nouvelle lecture sans publier",
        "Apply or discard the new reading without publishing",
        "{action:env.OCR_DECISION,revision:(env.REVIEW_REVISION|tonumber)}",
    ),
    "list_corrections": (
        "contributor",
        "Comparer les corrections d’un passage dans son audience d’origine",
        "Compare revisions of a passage in its original audience",
        "",
    ),
    "correction_region": (
        "contributor",
        "Ouvrir la zone d’origine associée à une correction",
        "Open the original region for a correction",
        "",
    ),
    "show_region": (
        "member",
        "Ouvrir la zone d’origine, y compris un champ PDF vérifié, ou sa vue de lecture si disponible",
        "Open the original region, including a verified PDF field, or its adjusted view when available",
        "",
    ),
    "list_folders": (
        "member",
        "Lister les dossiers accessibles, par audience ou dans les archives",
        "List readable folders by audience or in the archive",
        "",
    ),
    "folder_path": (
        "member",
        "Lire le fil d’Ariane et le chemin complet de l’audience",
        "Read the breadcrumb and the full audience path",
        "",
    ),
    "create_folder": (
        "contributor",
        "Créer un dossier de la même audience que son parent",
        "Create a folder with the same audience as its parent",
        '{name:"Support",team_id:env.TEAM_ID,parent_id:(env.PARENT_FOLDER_ID // null)}',
    ),
    "rename_folder": (
        "contributor",
        "Renommer le dossier sans changer son emplacement",
        "Rename a folder in place",
        '{name:"Operations"}',
    ),
    "delete_folder": (
        "contributor",
        "Supprimer un dossier vide et ses conversations restreintes",
        "Delete an empty folder and its restricted conversations",
        "",
    ),
    "list_tags": (
        "member",
        "Lister les étiquettes des documents lisibles",
        "List tags on readable documents",
        "",
    ),
    "update_tags": (
        "contributor",
        "Ajouter et retirer des étiquettes sur plusieurs documents",
        "Add and remove tags on multiple documents",
        '{document_ids:[env.DOCUMENT_ID],add:["support"],remove:["draft"]}',
    ),
    "preview_transfer": (
        "contributor",
        "Vérifier les lecteurs, les liens et les pièces avant transfert pendant dix minutes",
        "Review readers, links and attachments before a transfer for ten minutes",
        '{intent:(env.MOVE_INTENT // "relocate"),source:{document_ids:[env.DOCUMENT_ID]},destination:{folder_id:env.FOLDER_ID,team_id:env.TEAM_ID}}',
    ),
    "move_resources": (
        "contributor",
        "Déplacer le dossier ou la sélection après simulation",
        "Move a folder or document selection after preview",
        '{intent:(env.MOVE_INTENT // "relocate"),source:{document_ids:[env.DOCUMENT_ID]},destination:{folder_id:env.FOLDER_ID,team_id:env.TEAM_ID},confirmation:env.MOVE_CONFIRMATION}',
    ),
    "preview_purge": (
        "contributor",
        "Compter les dossiers et documents de l’archive avant suppression définitive",
        "Count folders and documents in the archive before permanent deletion",
        "{folder_id:env.FOLDER_ID}",
    ),
    "purge_archive": (
        "contributor",
        "Supprimer définitivement la sélection archivée après vérification de l’aperçu",
        "Permanently delete the archived selection after reviewing the preview",
        "{folder_id:env.FOLDER_ID,confirmation:env.PURGE_CONFIRMATION}",
    ),
    "update_archive": (
        "contributor",
        "Archiver ou rétablir un dossier ou des documents",
        "Archive or reinstate a folder or documents",
        "{folder_id:env.FOLDER_ID,archived:(env.ARCHIVED|fromjson)}",
    ),
    "list_documents": (
        "member",
        "Rechercher par titre et texte publié et cumuler les filtres",
        "Search titles and published text and combine filters",
        "",
    ),
    "upload_document": (
        "contributor",
        "Publier un fichier encodé en base64 dans une équipe",
        "Publish a base64-encoded file to a team",
        '{title:"Incident P1",team_id:env.TEAM_ID} + (if env.SOURCE_FILE or env.SOURCE_BASE64 then {format:env.SOURCE_FORMAT,content:(if env.SOURCE_FILE then . else env.SOURCE_BASE64 end),preview_only:((env.PREVIEW_ONLY // "false")|fromjson)} elif env.XLS_BASE64 then {format:"xls",content:env.XLS_BASE64} elif env.IMAGE_BASE64 then {format:"png",content:env.IMAGE_BASE64} else {'
        + example_file("txt", "Incident P1 : 15 minutes.")
        + "} end)",
    ),
    "list_facets": (
        "member",
        "Compter les valeurs de filtre sur les documents accessibles",
        "Count filter values across accessible documents",
        "",
    ),
    "document_access": (
        "member",
        "Comprendre son accès et lire la langue du document",
        "Explain your access and read the document language",
        "",
    ),
    "set_document_language": (
        "contributor",
        "Déclarer ou effacer la langue du document",
        "Declare or clear the document language",
        "{revision:(env.POLICY_REVISION|tonumber),language:(env.DOCUMENT_LANGUAGE // null)}",
    ),
    "get_document": (
        "member",
        "Suivre l’indexation et identifier la version publiée",
        "Track indexing and find the published version",
        "",
    ),
    "rename_document": (
        "contributor",
        "Renommer le document sans changer son audience",
        "Rename the document without changing its audience",
        '{title:"Support P1 · REF-4260"}',
    ),
    "delete_document": (
        "contributor",
        "Supprimer le document, les versions et les réponses dépendantes",
        "Delete document, versions and dependent answers",
        "",
    ),
    "ingestion_queue": (
        "contributor",
        "Suivre l’indexation des versions les plus récentes dans un périmètre",
        "Monitor processing of the latest versions in a scope",
        "",
    ),
    "version_pages": (
        "contributor",
        "Vérifier la couverture, les rotations et les alertes par page de PDF ou d’image",
        "Inspect coverage, rotations and warnings for PDF and image pages",
        "",
    ),
    "version_blocks": (
        "contributor",
        "Inspecter les blocs sources et les segments d’une version prête",
        "Inspect source blocks and segments for a ready version",
        "",
    ),
    "version_diagnostic": (
        "contributor",
        "Contrôler le traitement, la qualité et les cellules indisponibles, y compris dans un XLSB",
        "Inspect processing, extraction quality and unavailable cells, including XLSB",
        "",
    ),
    "list_maintenance": (
        "contributor",
        "Retrouver les contenus à réviser ou à renouveler",
        "Find content due for review or renewal",
        "",
    ),
    "read_maintenance": (
        "contributor",
        "Vérifier le responsable et les échéances",
        "Read the content steward and deadlines",
        "",
    ),
    "list_contributors": (
        "contributor",
        "Rechercher les responsables habilités pour cette audience",
        "Find eligible stewards for this audience",
        "",
    ),
    "schedule_maintenance": (
        "contributor",
        "Attribuer le contenu et gérer les échéances",
        "Assign the content and manage deadlines",
        '{revision:(env.POLICY_REVISION|tonumber),steward_id:env.USER_ID,review_at:"2098-01-01T10:00:00Z",expires_at:"2099-01-01T10:00:00Z",renew:(env.RENEW=="true")}',
    ),
    "confirm_review": (
        "contributor",
        "Confirmer la révision de la version publiée et fixer la prochaine date",
        "Confirm review of the published version and set the next date",
        '{revision:(env.POLICY_REVISION|tonumber),expected_version:(env.VERSION|tonumber),review_at:"2098-06-01T10:00:00Z"}',
    ),
    "expire_document": (
        "contributor",
        "Faire expirer immédiatement le contenu",
        "Expire content immediately",
        "{revision:(env.POLICY_REVISION|tonumber)}",
    ),
    "list_versions": (
        "member",
        "Consulter les états et les causes d’échec des versions",
        "Read version status and failure details",
        "",
    ),
    "read_version_note": (
        "contributor",
        "Lire la note privée d’une version et sa révision",
        "Read a private version note and its revision",
        "",
    ),
    "update_version_note": (
        "contributor",
        "Enregistrer, corriger ou retirer une note de version",
        "Save, edit or clear a version note",
        '{revision:(env.NOTE_REVISION | if . == "null" then null else . end),text:env.VERSION_NOTE}',
    ),
    "compare_versions": (
        "contributor",
        "Comparer les passages de deux versions prêtes",
        "Compare passages in two ready versions",
        "",
    ),
    "open_review_copy": (
        "contributor",
        "Préparer une revue depuis la transcription publiée",
        "Start a review from the published transcript",
        "{expected_latest:(env.LATEST_VERSION|tonumber)}",
    ),
    "restore_version": (
        "contributor",
        "Restaurer un original dans une nouvelle version",
        "Restore a previous original as a new version",
        "{expected_latest:(env.LATEST_VERSION|tonumber)}",
    ),
    "document_reference": (
        "contributor",
        "Obtenir le lien interne opaque d’une publication accessible",
        "Get an opaque internal link to a readable publication",
        "",
    ),
    "resolve_reference": (
        "member",
        "Ouvrir les passages actuels du document lié",
        "Open current passages from the linked document",
        "",
    ),
    "parse_article_paste": (
        "contributor",
        "Nettoyer le HTML du presse-papiers sans créer de brouillon",
        "Clean clipboard HTML without creating a draft",
        '{html:"<h2>Support</h2><p><strong>P1</strong> · 15 minutes</p><img src=outside>"}',
    ),
    "list_article_templates": (
        "contributor",
        "Consulter les quatre modèles de départ dans la langue souhaitée",
        "Read the four starting templates in the requested language",
        "",
    ),
    "list_drafts": (
        "contributor",
        "Lister ses brouillons accessibles",
        "List your accessible drafts",
        "",
    ),
    "create_draft": (
        "contributor",
        "Créer un brouillon privé avec une première saisie",
        "Create a private draft with the initial text",
        '{title:"Support",team_id:env.TEAM_ID,markdown:(env.ARTICLE_TEXT // "")}',
    ),
    "import_markdown": (
        "contributor",
        "Créer un brouillon depuis un fichier Markdown autonome",
        "Start a draft from a standalone Markdown file",
        "multipart/form-data",
    ),
    "export_markdown": (
        "contributor",
        "Exporter la révision sauvegardée et ses illustrations dans OUT",
        "Export the saved revision and its illustrations to OUT",
        "",
    ),
    "read_draft": (
        "contributor",
        "Relire son brouillon et sa révision",
        "Read your draft and its revision",
        "",
    ),
    "upload_illustration": (
        "contributor",
        "Nettoyer une image et obtenir sa référence Markdown pour cette révision",
        "Normalize an image and obtain its Markdown reference for this revision",
        "multipart/form-data",
    ),
    "draft_illustration": (
        "contributor",
        "Lire une image privée du brouillon dans OUT",
        "Read a private draft image into OUT",
        "",
    ),
    "declare_attachment": (
        "contributor",
        "Réserver une pièce requise sur la révision sauvegardée",
        "Reserve a required attachment on the saved revision",
        '{filename:"Atlas.txt",size:(env.ATTACHMENT_SIZE|tonumber),sha256:env.ATTACHMENT_SHA256,revision:(env.REVISION|tonumber),downloadable:(env.ALLOW_DOWNLOAD=="true")}',
    ),
    "upload_attachment": (
        "contributor",
        "Envoyer la pièce déclarée et suivre sa validation via Location",
        "Upload the declared file and track validation via Location",
        "application/octet-stream",
    ),
    "attachment_status": (
        "contributor",
        "Vérifier la réception et l’état de la pièce",
        "Check receipt and validation status",
        "",
    ),
    "approve_attachment": (
        "contributor",
        "Approuver la transcription de la pièce après vérification",
        "Approve the attachment transcript after checking it",
        "{revision:(env.REVISION|tonumber)}",
    ),
    "remove_attachment": (
        "contributor",
        "Supprimer la pièce et incrémenter la révision",
        "Remove an attachment and increment the revision",
        "",
    ),
    "preview_attachment": (
        "member",
        "Consulter les passages de la pièce dans le contexte autorisé",
        "Read attachment passages in the authorized context",
        "",
    ),
    "download_attachment": (
        "member",
        "Télécharger dans OUT un original explicitement partagé",
        "Download an explicitly shared original into OUT",
        "",
    ),
    "list_reviewers": (
        "contributor",
        "Trouver les contributeurs disponibles pour relire cette révision",
        "Find eligible peers to review the saved revision",
        "",
    ),
    "request_review": (
        "contributor",
        "Demander à un contributeur de relire une révision",
        "Invite a contributor to review one revision",
        "{revision:(env.REVISION|tonumber),reviewer_id:env.REVIEWER_ID}",
    ),
    "list_reviews": (
        "contributor",
        "Lister les relectures reçues ou envoyées",
        "List received or sent review requests",
        "",
    ),
    "read_article_review": (
        "contributor",
        "Lire la révision partagée et ses commentaires privés",
        "Read the shared revision and its private comments",
        "",
    ),
    "review_illustration": (
        "contributor",
        "Télécharger une illustration de cette révision dans OUT",
        "Download an illustration of this revision into OUT",
        "",
    ),
    "comment_article": (
        "contributor",
        "Commenter la révision ou un bloc précis",
        "Comment on the revision or a specific block",
        '{revision:(env.REVISION|tonumber),text:"Atlas P1 OK",block_id:env.BLOCK_ID}',
    ),
    "close_article_review": (
        "contributor",
        "Retirer sa demande et supprimer les commentaires",
        "Withdraw your request and delete its comments",
        "",
    ),
    "save_draft": (
        "contributor",
        "Enregistrer le texte et vérifier la révision",
        "Save the text and check the revision",
        r'{title:"Support",revision:(env.REVISION|tonumber),markdown:("# Atlas\n\nIncident P1. 15 minutes.\n\n![Atlas](media/"+env.DIGEST+")")}',
    ),
    "compare_draft": (
        "contributor",
        "Comparer une saisie locale au brouillon privé actuel",
        "Compare local text with the current private draft",
        '{title:"Support",revision:(env.REVISION|tonumber),markdown:env.ARTICLE_TEXT}',
    ),
    "compare_publication": (
        "contributor",
        "Comparer sa révision enregistrée à la publication active",
        "Compare your saved revision with the active publication",
        "",
    ),
    "copy_draft": (
        "contributor",
        "Garder la saisie locale dans un autre brouillon privé",
        "Keep local text in a separate private draft",
        '{title:"Support bis",revision:(env.REVISION|tonumber),markdown:env.ARTICLE_TEXT}',
    ),
    "publish_article": (
        "contributor",
        "Valider et envoyer le brouillon en indexation",
        "Validate and submit a draft for indexing",
        "{revision:(env.REVISION|tonumber)}",
    ),
    "read_article": (
        "member",
        "Lire le Markdown de la publication active",
        "Read the active publication as Markdown",
        "",
    ),
    "article_illustration": (
        "member",
        "Ouvrir une image publiée dans OUT",
        "Open a published image in OUT",
        "",
    ),
    "edit_article": (
        "contributor",
        "Préparer ou reprendre une révision privée de l’article",
        "Start or resume a private article revision",
        "{expected_latest:(env.LATEST_VERSION|tonumber)}",
    ),
    "discard_draft": (
        "contributor",
        "Abandonner la révision de son brouillon et ses images",
        "Discard the specified revision of your draft and its images",
        "",
    ),
    "replace_document": (
        "contributor",
        "Indexer une nouvelle version avant publication",
        "Index a replacement before publishing",
        "{"
        + example_file("csv", "Service,Response time\nIncident P1,15 minutes")
        + "}",
    ),
    "retry_index": (
        "contributor",
        "Relancer la dernière version après un échec récupérable",
        "Retry the latest version after a recoverable failure",
        "",
    ),
    "preview_document": (
        "member",
        "Lire les passages de la version publiée",
        "Read passages in the published version",
        "",
    ),
    "download": (
        "member",
        "Télécharger le fichier publié dans OUT si l’original est autorisé",
        "Download the published file into OUT when originals are permitted",
        "",
    ),
    "search": (
        "member",
        "Chercher des passages par recherche hybride",
        "Find passages with hybrid search",
        '{question:(env.SEARCH_TERM // "Incident P1 REF-4260"),team_id:env.TEAM_ID,folder_id:env.FOLDER_ID,recursive:true,document_ids:[env.DOCUMENT_ID]}',
    ),
    "create_search_check": (
        "contributor",
        "Enregistrer une question témoin personnelle pour un passage publié",
        "Save a private test question for a published passage",
        '{question:"Incident P1",passage_id:env.PASSAGE_ID,team_id:env.TEAM_ID,folder_id:env.FOLDER_ID,include_subfolders:true,document_ids:[env.DOCUMENT_ID]}',
    ),
    "list_search_checks": (
        "contributor",
        "Suivre ses contrôles dans les périmètres toujours accessibles",
        "Track personal checks in scopes that are still accessible",
        "",
    ),
    "get_search_check": (
        "contributor",
        "Lire sa question témoin et le rang du passage attendu",
        "Read a personal search check and the rank of the expected passage",
        "",
    ),
    "run_search_check": (
        "contributor",
        "Relancer son contrôle sans changer le périmètre",
        "Run a personal check again with the same scope",
        "",
    ),
    "delete_search_check": (
        "contributor",
        "Supprimer sa question et arrêter le contrôle",
        "Delete a personal test question and stop its check",
        "",
    ),
    "get_research": (
        "member",
        "Suivre sa recherche et lire le résultat vérifié",
        "Track your research and read the verified result",
        "",
    ),
    "cancel_research": (
        "member",
        "Annuler sa recherche encore active",
        "Cancel your active research",
        "",
    ),
    "ask": (
        "member",
        "Poser une question en mode Fast, Auto ou Deep Think",
        "Ask in Fast, Auto or Deep Think mode",
        '{mode:(env.ANSWER_MODE // "fast"),question:"Quel délai pour un incident P1 REF-4260 ?",team_id:env.TEAM_ID,folder_id:env.FOLDER_ID,recursive:true,document_ids:[env.DOCUMENT_ID],conversation_id:(env.CONVERSATION_ID // null)}',
    ),
    "cited_section": (
        "member",
        "Ouvrir le bloc cité avec au plus quatre voisins de chaque côté sous le même titre",
        "Open the cited block with up to four neighbors on each side under the same heading",
        "",
    ),
    "cited_references": (
        "member",
        "Suivre les renvois DITA autorisés du bloc dans le lot initial, par dix",
        "Follow the block’s authorized DITA references within the original batch, ten at a time",
        "{team_id:env.TEAM_ID}",
    ),
    "cited_row": (
        "member",
        "Lire une ligne du même tableau, sur la même feuille, page ou diapositive, par segments",
        "Read a row of the same table, sheet, page or slide in segments",
        "",
    ),
    "list_evaluations": (
        "owner_or_operator",
        "Lister ses jeux et scores dans l’organisation active",
        "List private sets and scores in the selected organization",
        "",
    ),
    "generate_evaluation": (
        "owner_or_operator",
        "Générer un jeu sur les publications lisibles",
        "Generate a set from readable publications",
        '{title:"Atlas",language:"fr",total:4,direct:1,multi:1,reasoning:1,abstention:1}',
    ),
    "import_evaluation": (
        "owner_or_operator",
        "Importer un jeu avec titres et empreintes des versions actives",
        "Import a set matching active titles and digests",
        "evaluation.json",
    ),
    "export_evaluation": (
        "owner_or_operator",
        "Télécharger le jeu terminé en JSON",
        "Download the finished JSON set",
        "",
    ),
    "start_evaluation": (
        "owner_or_operator",
        "Rejouer les questions indépendamment en arrière-plan",
        "Replay independent questions in the background",
        '{label:"Atlas",mode:"auto"}',
    ),
    "evaluation_report": (
        "owner_or_operator",
        "Lire les réponses et le détail de la notation",
        "Read answers and grading details",
        "",
    ),
    "resume_evaluation": (
        "owner_or_operator",
        "Reprendre une mesure ou génération interrompue",
        "Resume a stopped run or generation",
        "",
    ),
    "stop_evaluation": (
        "owner_or_operator",
        "Arrêter la génération ou la mesure en cours",
        "Stop the active generation or run",
        "",
    ),
    "review_evaluation": (
        "owner_or_operator",
        "Corriger un verdict ou rétablir le score automatique avec null",
        "Override a verdict or restore automatic scoring with null",
        '{question_id:"Q001",correct:true}',
    ),
    "delete_evaluation": (
        "owner_or_operator",
        "Supprimer le jeu et ses mesures",
        "Delete a set and all its runs",
        "",
    ),
    "get_citation": (
        "member",
        "Vérifier le passage cité et son éventuel repère dans l’article",
        "Check the cited passage and its optional article target",
        "",
    ),
    "list_conversations": (
        "member",
        "Lister ses conversations privées encore lisibles",
        "List private conversations still readable",
        "",
    ),
    "get_conversation": (
        "member",
        "Relire les tours encore accessibles",
        "Read turns that are still accessible",
        "",
    ),
    "delete_conversation": (
        "member",
        "Effacer sa conversation et les réponses",
        "Delete your conversation and answers",
        "",
    ),
}


def input_type(schema: dict[str, Any], schemas: dict[str, Any]) -> str:
    """Render the OpenAPI types used by the API without losing nullability."""
    if "anyOf" in schema:
        return " | ".join(input_type(item, schemas) for item in schema["anyOf"])
    if "$ref" in schema:
        # A named scalar may conceal a nullable type, such as Deadline.
        name = str(schema["$ref"]).rsplit("/", 1)[1]
        target = schemas[name]
        return name if target.get("type") == "object" else input_type(target, schemas)
    if schema["type"] == "array":
        return input_type(schema["items"], schemas) + "[]"
    return str(schema.get("format", schema["type"]))


def inputs(op: dict[str, Any], schemas: dict[str, Any]) -> list[dict[str, object]]:
    parameters = []
    for field in op.get("parameters", []):
        assert field["in"] in {"path", "query", "header"}
        parameters.append(
            {
                "name": field["name"],
                "source": field["in"],
                "type": input_type(field["schema"], schemas),
                "required": field.get("required", False),
            }
        )
    if "requestBody" in op:
        media = op["requestBody"]["content"]
        if "application/octet-stream" in media:
            assert media["application/octet-stream"]["schema"]["format"] == "binary"
            parameters.append(
                {
                    "name": "application/octet-stream",
                    "source": "binary",
                    "type": "binary",
                    "required": op["requestBody"]["required"],
                }
            )
            return parameters
        if "multipart/form-data" in media:
            form = media["multipart/form-data"]["schema"]
            for name, schema in form["properties"].items():
                parameters.append(
                    {
                        "name": name,
                        "source": "form",
                        "type": input_type(schema, schemas),
                        "required": name in form["required"],
                    }
                )
        body = media["application/json"]["schema"]
        shape = schemas[body["$ref"].rsplit("/", 1)[1]]
        required = set(shape.get("required", []))
        for name, schema in shape["properties"].items():
            parameters.append(
                {
                    "name": name,
                    "source": "body",
                    "type": input_type(schema, schemas),
                    "required": name in required,
                }
            )
    return parameters


def generate() -> None:
    spec = json.loads(Path("openapi.json").read_text())
    routes = {
        op["operationId"].split("_api_v1_")[0]: (verb.upper(), path, op)
        for path, methods in spec["paths"].items()
        for verb, op in methods.items()
    }
    assert routes.keys() == operations.keys()
    reference = []
    for action, (role, fr, en, body) in operations.items():
        verb, path, op = routes[action]
        assert ("requestBody" in op) == bool(body)
        status = next(code for code in op["responses"] if code.startswith("2"))
        content = op["responses"][status]["content"]
        if "image/png" in content:
            output = "image/png"
        elif "text/markdown" in content:
            output = "text/markdown"
        elif "text/csv" in content:
            output = "text/csv"
        elif "application/octet-stream" in content:
            output = "application/octet-stream"
        else:
            schema = content["application/json"]["schema"]
            payload = schema.get("items", schema)["$ref"].split("/")[-1]
            fields = spec["components"]["schemas"][payload]["properties"]
            output = (
                payload
                + ("[]" if "items" in schema else "")
                + " · "
                + ", ".join(fields)
            )
        url = re.sub(r"{(\w+)}", lambda m: "$" + str(m.group(1)).upper(), str(path))
        if action == "disconnect_provider":
            url += "?provider=$PROVIDER"
        if action == "cancel_import":
            url += "?include_processing=true"
        if action == "retry_index":
            url += "?expected_latest=$VERSION"
        if action == "ingestion_queue":
            url += "?team_id=$TEAM_ID&folder_id=$FOLDER_ID&recursive=true&document_ids=$DOCUMENT_ID&view=ready&offset=0&limit=20"
        if action == "list_maintenance":
            url += "?view=mine&offset=0&limit=20"
        if action == "list_contributors":
            url += "?offset=0&limit=20"
        if action == "resolve_reference":
            url += "?offset=0&limit=10"
        if action == "list_article_templates":
            url += "?language=$LANGUAGE"
        if action == "list_drafts":
            url += "?offset=0&limit=20"
        if action in ("upload_attachment", "remove_attachment"):
            url += "?revision=$REVISION"
        if action == "preview_attachment":
            url += "?draft_id=$DRAFT_ID&offset=0&limit=20"
        if action == "download":
            url += "?original=true"
        if action == "download_attachment":
            url += "?draft_id=$DRAFT_ID"
        if action == "list_reviewers":
            url += "?revision=$REVISION&offset=0&limit=20"
        if action == "list_reviews":
            url += "?view=${REVIEW_VIEW:-received}&offset=0&limit=20"
        if action == "read_article_review":
            url += "?offset=0&limit=20"
        if action in (
            "discard_draft",
            "export_markdown",
            "close_article_review",
            "compare_publication",
        ):
            url += "?revision=$REVISION"
        if action == "list_import_items":
            url += "?view=ready&offset=0&limit=25"
        if action in ("import_report_csv", "import_report_json"):
            url += "?view=ready"
        if action == "list_imports":
            url += "?status=receiving&limit=20&offset=0"
        if action == "list_documents":
            url += "?batch_ids=$DOCUMENT_ID&folder_id=$FOLDER_ID&recursive=true&tag=support&limit=50"
        if action == "list_facets":
            url += "?facet=author&folder_id=$FOLDER_ID&recursive=true&query=minutes&file_type=txt&language=fr&limit=20"
        if action == "list_search_checks":
            url += "?document_id=$DOCUMENT_ID&offset=0&limit=20"
        if action == "compare_recognition":
            url += "?page=$PAGE"
        if action == "show_region":
            url += "?enhanced=${ENHANCED:-false}"
        if action == "list_corrections":
            url += "?position=$POSITION&offset=0&limit=20"
        if action == "correction_region":
            url = url.replace("$REVISION", "$CORRECTION_REVISION")
        if action == "read_review":
            url += "?offset=${PASSAGE_OFFSET:-0}&limit=20"
        if action == "preview_document":
            url += (
                "?offset=${PASSAGE_OFFSET:-0}&limit=20"
                "${PASSAGE_FOLDER_ID:+&folder_id=$PASSAGE_FOLDER_ID&recursive=true}"
                "${PASSAGE_SELECTION:+&document_ids=$PASSAGE_SELECTION}"
            )
        if action == "cited_references":
            url += "?offset=${REFERENCE_OFFSET:-0}"
        if action == "cited_row":
            url += "?limit=5"
        if action == "list_versions":
            url += "?include_notes=true&offset=0&limit=25"
        if action == "compare_versions":
            url += "?against=$AGAINST&changes_only=true&offset=0&limit=10"
        command = f'curl -sS --fail-with-body --max-time 35 -X {verb} "$BASE_URL{url}" -o "$OUT"'
        if "202" in op["responses"]:
            assert {"Location", "Retry-After"} <= op["responses"]["202"][
                "headers"
            ].keys()
            command += ' -D "$OUT.headers"'
        if role == "servicenow":
            command += ' --netrc-file "$SN_NETRC"'
        elif role != "public" or action in ("login", "accept"):
            command += ' -b "$JAR" -c "$JAR"'
        if role not in ("public", "servicenow") and verb != "GET":
            command += ' -H "X-CSRF-Token: $CSRF"'
        if action in ("create_import", "import_zip", "create_archive_import"):
            command += ' -H "Idempotency-Key: $REQUEST_ID"'
        if action in (
            "start_upload",
            "complete_upload",
            "expand_archive",
            "submit_item",
            "cancel_import",
            "edit_article",
            "upload_illustration",
            "upload_attachment",
            "ask",
            "commit_import",
            "create_folder",
            "create_search_check",
            "run_search_check",
            "submit_review",
            "confirm_review",
            "schedule_maintenance",
            "expire_document",
            "upload_document",
            "replace_document",
            "retry_index",
            "restore_version",
            "move_resources",
            "update_archive",
            "purge_archive",
            "add_import_items",
            "start_recognition",
            "decide_recognition",
            "open_review_copy",
            "create_draft",
            "import_markdown",
            "copy_draft",
            "publish_article",
            "request_review",
            "comment_article",
            "declare_attachment",
            "approve_attachment",
        ):
            command += ' -H "Idempotency-Key: $IDEMPOTENCY_KEY"'
        if action == "upload_attachment":
            command += ' -H "Content-Type: application/octet-stream" --data-binary "@$ATTACHMENT_FILE"'
        elif body == "evaluation.json":
            command += ' --json "@$EVALUATION_FILE"'
        elif body == "application/octet-stream":
            command += ' -H "Content-Type: application/octet-stream" -H "X-Part-SHA256: $PART_SHA256" --data-binary "@$PART_FILE"'
        elif action == "upload_document":
            command = (
                'if [ -n "${SOURCE_FILE:-}" ]; then openssl base64 -A -in "$SOURCE_FILE"; fi | '
                + f"jq -Rsc '{body}' | "
                + command
                + " --json @-"
            )
        elif action == "import_markdown":
            command += (
                ' --form-string "title=Support" --form-string "team_id=$TEAM_ID"'
                ' --form-string "format=md" --form-string "sha256=$MARKDOWN_SHA256"'
                ' -F "content=@$MARKDOWN_FILE;type=application/octet-stream;filename=blob"'
            )
        elif action == "upload_illustration":
            command += (
                ' --form-string "format=png" --form-string "sha256=$IMAGE_SHA256"'
                ' --form-string "revision=$REVISION" --form-string "alternative=Atlas"'
                ' -F "content=@$IMAGE_FILE;type=application/octet-stream;filename=blob"'
            )
        elif body:
            command = f"jq -nc '{body}' | " + command + " --json @-"
        reference.append(
            {
                "id": action,
                "operationId": op["operationId"],
                "role": role,
                "fr": fr,
                "en": en,
                "route": verb + " " + path,
                "status": status,
                "output": output + (" / 202 · ResearchRun" if action == "ask" else ""),
                "inputs": inputs(op, spec["components"]["schemas"]),
                "errors": [key for key in op["responses"] if not key.startswith("2")],
                "curl": command,
            }
        )
    Path("web/src/reference.json").write_text(
        json.dumps(reference, ensure_ascii=False, indent=2) + "\n"
    )


if __name__ == "__main__":
    generate()
