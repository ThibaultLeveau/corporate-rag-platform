import { useEffect, useLayoutEffect, useRef, useState } from "react";
import {
  referenceText,
  ParameterList,
  JobTracking,
  TopicPage,
  type Topic,
} from "./guide-reference";
import { ArrowLeft, ArrowRight, ZoomIn } from "lucide-react";
import { Brand } from "./status";
import { type Lang, Language, useText } from "./i18n";
import { fr, en, type Task } from "./tasks";
import { SearchBox } from "./shared";
import { normalize } from "./guide-search";
import { InterfaceMap, OperationInfo, initialMap } from "./guide-map";
import operations from "./reference.json";
import { documentFormats } from "./contract";
import "./guide.css";

const extensions = documentFormats
  .flatMap((rule) => rule.extensions)
  .join(", ");

const copy = {
  fr: {
    diagnostics: [
      "Si une réindexation ou un contrôle s’interrompt, relisez GET embeddings ou GET search-checks avec la même session. Un résultat tardif ne peut publier ni index ni rang. Après 90 secondes sans renouvellement, le travail peut être repris. Attendez la fin avant de relancer. Vérifiez le modèle actif et le rang sur la version publiée.",
      "GET ingestion exige une session dans l’organisation. Le serveur limite les totaux et les lignes aux documents actifs et modifiables. Utilisez title, branch_id ou team_id, folder_id avec recursive=true et document_ids répété par fichier, puis offset et limit (25 par défaut, 100 au maximum). view accepte all, processing, failed, ready, review ou delayed. total et items suivent ce filtre. Les compteurs par état couvrent la sélection avant view, avec la dernière version de chaque document. delayed est inclus dans processing.",
      "GET documents/{document_id}/versions/{version}/diagnostic renvoie state, phase, error, runs et timings_ms. Les mesures absentes valent null. quality compte les passages, les caractères et les emplacements. window_count compte les vecteurs produits à l’import, reused_count les passages sans recalcul. Les opérations ignorent les lots personnels. Un accès direct sans droit de contribution ou une version non visible renvoie 404. Une sélection incohérente renvoie 422.",
      "extraction_saved indique la présence d’un résultat privé de moins de 24 h. Le serveur vérifie le fichier, les réglages et l’intégrité avant toute reprise. extraction_reused indique que la tentative a utilisé ce résultat. Ces indicateurs ne donnent accès ni au texte ni au bail.",
      "embedding vaut null si aucun plan de calcul n’est connu. planned compte les entrées à traiter après déduction des réutilisations de passages publiés. completed et resumed séparent les résultats validés à cette tentative et ceux repris d’une tentative précédente. saved est le nombre encore disponible, inclus dans les résultats, puis zéro après publication. input_bytes et tokens comptent seulement les nouveaux calculs validés, avec les chevauchements. tokens vaut null sans tokenizer exact.",
      "GET documents/{document_id}/versions/{version}/pages exige un droit de contribution actif sur le PDF ou l’image (PNG, JPG, JPEG, TIF, TIFF, BMP, WebP, GIF, HEIC ou HEIF). Sans corps, avec offset à partir de 0 et limit de 1 à 100 (25 par défaut), la réponse 200 donne total (null avant la première page ou sans historique), processed et attention sur toute la version. Les items à contrôler précèdent les autres, par numéro de page dans chaque groupe. Relisez toutes les deux secondes pendant le traitement et repartez de 0 après sa fin. Hors périmètre, autre format ou version inaccessible 404, session absente 401, pagination invalide 422.",
      "Avec les fichiers de python -m tests.corpus et la validation scans, indiquez SOURCE_FORMAT=gif pour shift.gif ou heic et heif pour notice.heic et notice.heif. Définissez SOURCE_BASE64 avant upload_document. Après le 202, exportez id dans DOCUMENT_ID et attendez review dans latest.details.state de get_document avec une échéance. Pour le GIF, version_pages doit afficher trois vues dont la deuxième blank. Dans read_review, choisissez le passage de la page 3 du GIF ou 1 de la photo. Utilisez sa position dans POSITION pour show_region. Après contrôle et submit_review, vérifiez la même zone. Avec PREVIEW_ONLY=true, show_region et download renvoient 404 après publication. Retirez les variables avant l’envoi suivant.",
      "Chaque vue GIF est comptée une fois, même très brève. Le plafond de pages configuré et les 96 millions de pixels cumulés s’appliquent à l’ensemble. parser_limit impose de réduire le fichier. Les animations PNG et WebP sont refusées. HEIC et HEIF acceptent une seule photo HEVC. Pour image_sequence, exportez les vues séparément. dependency_missing nécessite une vérification des lecteurs installés.",
      "status vaut native, ocr, mixed, blank, disabled, unreadable ou failed. Dans chaque élément, languages indique les langues demandées et automatic_language la sélection automatique (null hors OCR ou si le réglage historique est inconnu). recognized_languages regroupe les choix retenus par zone et peut être vide. Pour une sélection automatique, location.ocr_languages relie la lecture au passage. Inspectez scanned, passages, characters, elapsed_ms et reused. reading_rotation donne en degrés l’angle appliqué pour la lecture lorsque toutes les zones reconnues ont la même rotation, sinon null. Sur un TIFF, le numéro de page compte les images blanches et peut différer de la position du passage. confidence_min est null sans mesure. low_confidence ou une lecture désactivée, illisible ou échouée exige une vérification. layer_warning vaut hidden pour du texte invisible, incoherent pour une lecture native suspecte, null sans anomalie détectée. Ces pages comptent dans attention et imposent une relecture même au-dessus du seuil OCR. Le rapport décrit l’extraction initiale. Il ne contient aucun passage. Un total atteint ne garantit pas une publication.",
      "has_blocks annonce le suivi des blocs. Pour une version prête, GET documents/{document_id}/versions/{version}/blocks exige un droit de contribution actif, y compris sur une ancienne version encore visible. offset commence à 0, limit vaut 10 par défaut et 20 au plus. legacy signale une version antérieure sans blocs. Une version en attente, retirée ou inaccessible renvoie 404. Un paramètre invalide renvoie 422.",
      "Chaque bloc expose text, normalized, transformations, method, kind et ses parts. Pour chaque part, start inclus et end exclu sont des indices Unicode à partir de zéro dans normalized. Une cellule garde sa valeur seule. body peut ajouter les en-têtes et le libellé de ligne. sha256 porte sur body en UTF-8. windows compte les vecteurs du passage. Les recherches et citations accessibles donnent le même origin.block_id, la méthode et les bornes, sans les autres blocs.",
      "Passez la valeur de number dans VERSION. Pour une validation, ouvrez GET review de cette version. Après retour à la liste, vérifiez de nouveau son état avant de reprendre une correction. Après correction d’un incident, POST retry?expected_latest=$VERSION renvoie 202. Le paramètre reste facultatif pour les anciens clients. Sur 409 version_conflict ou not_failed, relisez le document. Sur 409 integrity_failed, remplacez l’original. Les reprises automatiques attendent cinq puis dix secondes.",
    ],
    maintenance: [
      "Pour schedule_maintenance (PUT) et expire_document (POST), exportez un UUID neuf dans IDEMPOTENCY_KEY par décision. Après une coupure, rejouez le même document, la même révision et les mêmes champs avec cette clé facultative. Le PUT renvoie 200 et ok=true même après une nouvelle indexation. Relisez la fiche pour les valeurs actuelles. Le POST renvoie la fiche expirée sans redater le retrait, ou 409 policy_conflict si le contenu est rétabli. Une demande différente avec la même clé donne 409 conflict. Le rejeu exige un droit de contribution inchangé sur l’audience et reste limité au même compte, à la même organisation et à la même opération. Après transfert, suppression ou perte des droits, attendez 404. Pour une nouvelle décision, relisez la révision et renouvelez la clé.",
      "Avant confirm_review, exportez un nouvel UUID dans IDEMPOTENCY_KEY. Une répétition identique avec la même clé renvoie 200 et la fiche à jour sans redater la revue. Vérifiez reviewed_version et reviewed_at. Le droit de confirmation et la même publication restent nécessaires. Accès perdu ou version retirée donnent 404. Date, révision ou cible différentes donnent 409 conflict. La clé facultative est propre au compte, à l’organisation et à cette opération.",
      "Seul un contributeur de l’audience peut lire la fiche de suivi, distincte du document. GET maintenance filtre avant pagination par title et view (all, mine, due, expired ou unassigned pour les contenus sans affectation). Les archives restent hors du suivi sauf après expiration. GET documents/{document_id}/maintenance renvoie notamment steward, reassignment_needed, published, reviewed_version, due, expired et can_confirm. GET maintenance/contributors sous le document accepte name et retourne uniquement id et name des contributeurs habilités. Les deux listes acceptent offset à partir de 0 et limit de 1 à 100, par défaut 25, et renvoient items et total.",
      "Utilisez DOCUMENT_ID et relisez la fiche avant chaque écriture. Exportez POLICY_REVISION depuis .revision et USER_ID depuis le contributeur choisi. PUT remplace steward_id, review_at et expires_at. Utilisez null pour retirer l’attribution ou une date. Envoyez des dates ISO 8601 avec fuseau, par exemple 2032-03-01T10:00:00Z. La révision peut être due, l’expiration doit être future et postérieure à la révision. POST confirm requiert can_confirm, la revision et expected_version (exportez VERSION depuis .published). Le responsable désigné ou, en l’absence d’affectation, un contributeur peut confirmer. Indiquez la prochaine review_at future ou null.",
      "POST expire avec revision coupe immédiatement l’accès à la source, aux citations et aux réponses associées. Pour renouveler explicitement, exportez RENEW=true avant PUT puis désactivez cette variable. Les réponses redeviennent visibles si leurs dépendances restent accessibles. Un index incompatible exige une nouvelle publication. Vérifiez latest.state puis published. Une archive reste archivée. Pour supprimer définitivement un contenu expiré, utilisez DELETE documents/{document_id}?expired_revision=$POLICY_REVISION après vérification de la fiche.",
      "Sur 409 policy_conflict, relisez la version et les dates. Traitez 403 steward_required par une vérification de l’attribution, 404 par une vérification de l’audience et 422 invalid_deadline par une correction des dates. Le renouvellement peut rencontrer 409 index_busy ou storage_limit et 503 embedding_missing ou integrity_failed. Attendez la fin de la réindexation ou corrigez le problème avant de reprendre. Une erreur content_expired sur une version interrompue autorise une relance après renouvellement. Limites par compte et par minute, 60 planifications et 30 renouvellements partagés avec les dépôts.",
    ],
    articles: [
      "Depuis un brouillon enregistré, définissez DRAFT_ID et REVISION avec id et revision. L’auteur appelle GET reviewers avec revision. Filtres facultatifs name, offset à partir de 0 et limit de 1 à 100 (20 par défaut). Le résultat items, total ne comprend que les autres contributeurs disponibles dans cette audience. Exportez REVIEWER_ID depuis le membre choisi. POST reviews accepte reviewer_id et revision, impose un Idempotency-Key UUID et renvoie la demande (201). Exportez REVIEW_ID depuis id. Limite de 20 personnes par brouillon. Une nouvelle clé pour une personne déjà invitée donne 409 discussion_conflict.",
      "L’auteur réserve une pièce obligatoire avec declare_attachment sur la REVISION sauvegardée. Exportez ATTACHMENT_FILE sous le nom Atlas.txt, sa taille en octets dans ATTACHMENT_SIZE et son SHA-256 hexadécimal minuscule dans ATTACHMENT_SHA256. N’activez ALLOW_DOWNLOAD=true qu’après avoir contrôlé l’original. Le texte seul est le choix par défaut. Utilisez un nouvel UUID IDEMPOTENCY_KEY par déclaration et par approbation. Conservez-le et répétez la même demande en cas de coupure. Après le 201, exportez id dans ATTACHMENT_ID et revision dans REVISION. L’ajout et le retrait incrémentent cette révision et ferment les relectures.",
      "Envoyez les octets du même fichier par upload_attachment. Le PUT attend application/octet-stream et Content-Length sans compression. Suivez Location du 202 par GET attachment_status avec un délai maximal. Après waiting ou failed, renvoyez les mêmes octets. Pending et checking indiquent un traitement en cours. Review exige de parcourir le texte puis d’appeler approve_attachment. Toutes les pièces doivent être ready avant relecture, copie ou publication. Utilisez remove_attachment pour retirer une erreur et récupérez la nouvelle révision. Maximum 12 fichiers, 8 Mio cumulés, sous réserve du quota. Une taille excessive donne 413, une empreinte invalide ou un type refusé 422, une révision dépassée, un nom en double ou une pièce incomplète 409.",
      "Si origin.attachment est présent sur un passage, utilisez id pour la pièce, filename pour l’affichage et position pour le rang dans cette pièce, à partir de 1. Conservez document_id et version de la citation. Pour lire ce seul passage avec preview_attachment, ajoutez ?document_id=$DOCUMENT_ID&version=$VERSION&offset=$((POSITION - 1))&limit=1. Comparez la position et le texte avec la citation avant de placer le focus. Si downloadable vaut false, le téléchargement et le zoom sur une région renvoient 404. Pour un contributeur, version_blocks reprend le repère dans parts[].attachment.",
      "Pour preview_attachment et download_attachment, indiquez un seul contexte. Utilisez draft_id pour l’auteur, review_id pour les deux participants ou document_id et version pour un lecteur de la publication actuelle. Un choix ambigu donne 422, une pièce indisponible 404. L’aperçu renvoie file, total et items numérotés depuis 1. Utilisez offset de 0 à 1 200 et limit de 1 à 100, par défaut 20. Le GET binaire exige le partage de l’original. L’export Markdown inclut les illustrations et exclut ces fichiers.",
      "Pour les deux participants, GET article-reviews accepte REVIEW_VIEW=received (défaut) ou sent et la même pagination. GET article-reviews/{review_id} inclut markdown, structure, comments et total. Les commentaires sont paginés du plus ancien au plus récent. GET images/{digest} écrit le PNG référencé dans OUT. Exportez DIGEST depuis la référence media/ du Markdown. Ces lectures renvoient 200. L’accès direct du relecteur au brouillon reste refusé.",
      "POST comments crée une observation en texte brut sur la révision, 1 à 1 600 caractères, 100 par échange. Indiquez revision, text et éventuellement BLOCK_ID depuis structure.blocks[].id. Un bloc inconnu donne 422. Utilisez un nouvel IDEMPOTENCY_KEY par commentaire, conservez-le avec le même corps après une coupure pour retrouver la position (201). Une autre saisie avec la même clé donne 409 discussion_conflict. Une limite atteinte donne 409 review_limit. Seul l’auteur peut appeler DELETE avec revision (200, ok). Retrait, modification, abandon, soumission ou perte de délégation suppriment la discussion. 404 si inaccessible ou retirée, 409 draft_conflict si le numéro ne correspond pas. Les commentaires restent hors publication et recherche.",
      "Définissez LANGUAGE=fr ou en. GET article-templates?language=fr sans corps renvoie pour un contributeur les quatre entrées blank, procedure, faq et incident avec id, title et markdown en 200. Sans droit de contribution 403, langue absente ou invalide 422. Copiez le markdown voulu dans ARTICLE_TEXT et exportez un UUID neuf dans IDEMPOTENCY_KEY. Ces modèles ne nécessitent aucune génération.",
      "POST article-drafts accepte aussi markdown (120 000 caractères, requête JSON de 1 Mio maximum comme pour PUT). L’exemple utilise Idempotency-Key. Sans clé, chaque appel crée un brouillon. HTTP 201 renvoie le brouillon privé. Après une coupure, rejouez le même corps avec la même clé pour retrouver la révision actuelle, puis envoyez les changements suivants par PUT. Un corps différent donne 409 conflict. Un brouillon supprimé ou déjà soumis donne 404. La clé est propre à l’organisation, à l’auteur et à la création.",
      "Un contributeur ouvre un brouillon privé avec POST article-drafts, title, une audience éditable et éventuellement folder_id. Pour un article existant, POST documents/{document_id}/draft attend expected_latest et reprend le brouillon de l’auteur s’il existe. Renseignez DRAFT_ID avec .id et REVISION avec .revision. GET article-drafts accepte offset et limit comme les documents, jusqu’à 100 brouillons par personne et organisation. Les brouillons et leurs images sont décomptés du stockage. Une autre personne ne peut ni les consulter ni les publier.",
      "Définissez IDEMPOTENCY_KEY avec un nouvel UUID pour ouvrir une révision par POST documents/{document_id}/draft, envoyer une image par POST images ou déposer les octets par PUT attachments/{attachment_id}/file. Ces opérations acceptent aussi les clients sans en-tête. Une répétition identique, par le même auteur dans la même organisation, rend le brouillon actuel (200), la référence de l’image (201) ou le suivi de la pièce (202 avec Location).",
      "Une cible, une révision, une description ou des octets différents avec cette clé donnent 409 conflict. Après retrait ou révocation, la clé ne recrée rien (404). Pour une nouvelle tentative de contrôle après échec d’une pièce, relisez le brouillon et utilisez une nouvelle clé. La récupération ne remplace jamais le contrôle de revision lors de la sauvegarde.",
      "Pour le collage, envoyez POST article-drafts/{draft_id}/images avec revision et alternative en plus des champs du fichier. Décrivez l’image en 1 à 160 caractères sur une ligne, sans espaces aux extrémités, crochets, chevrons ni barre oblique inverse. La réponse 201 ajoute markdown à sha256. Insérez ce fragment, puis enregistrez par PUT. La révision reste inchangée avant le PUT. Si la réponse est perdue, répétez la même requête. En cas de conflit de révision (409), relisez le brouillon. Une description ou une paire de champs invalide renvoie 422. Sans ces deux champs, le serveur conserve la réponse avec la seule empreinte.",
      "Pour chaque illustration, envoyez les octets encodés en base64, le format png, jpg, jpeg ou webp et le SHA-256 avant encodage. Exportez DIGEST depuis .sha256 du PNG normalisé. Placez ![Texte alternatif](media/DIGEST) dans le Markdown en remplaçant DIGEST par ses 64 chiffres hexadécimaux. Limites de 12 images, 12 mégapixels, 2 Mio par image avant et après conversion. Le serveur refuse le HTML actif, les images externes et les liens sans HTTPS ou avec identifiants. Utilisez GET images/{digest} au niveau du brouillon ou de la version publiée pour lire le PNG privé.",
      "PUT envoie title, markdown (120 000 caractères maximum) et la dernière revision. Conservez le titre du document lors d’une révision. Exportez la nouvelle REVISION après chaque sauvegarde. POST publish avec revision retourne le document en 202 et consomme le brouillon. Conservez DOCUMENT_ID depuis id et suivez le numéro exact de version indiqué dans Location. Vérifiez que published correspond à cette VERSION avant de lire l’article. Le champ article de la source est vrai. GET article fournit markdown avec références d’images. Le téléchargement fournit un original Markdown autonome. DELETE du brouillon avec ?revision=$REVISION efface ses images.",
      "Pour POST publish, exportez un nouvel UUID dans IDEMPOTENCY_KEY. L’en-tête Idempotency-Key est facultatif pour les anciens clients. Rejouez le même brouillon et la même révision avec la même clé pour retrouver la version soumise. Le corps décrit le document actuel, latest peut avoir changé. Consultez le diagnostic indiqué par Location toutes les deux secondes pendant pending ou indexing. Arrêtez à ready ou failed. Pour review, attendez la décision humaine. Un contenu différent avec la même clé renvoie 409. Après perte de droit, suppression ou changement d’audience, le reçu ne donne plus accès à la version (404).",
      "Pour insérer un lien interne, un contributeur choisit une cible lisible via GET documents avec published_only=true, title, offset et limit. GET documents/{document_id}/article-link renvoie 200, reference et markdown. Insérez ce fragment sans modifier son libellé et conservez REFERENCE. Le lecteur utilise GET article-links/{reference} avec offset (0 à 1 000 000) et limit (10 par défaut, de 1 à 100). La réponse 200 contient total et items de la publication active. Chaque lecture vérifie les droits sur la cible. Comptez à partir de zéro et arrêtez à total. Cible absente ou inaccessible 404, contribution manquante 403 à la création du lien, paramètre invalide 422. Un libellé personnalisé sur une référence interne empêche la publication.",
      "POST article-paste accepte un objet JSON avec html (1 à 120 000 caractères, corps limité à 1 Mio). Le contributeur reçoit 200 et le Markdown nettoyé dans markdown. Si filtered vaut true, vérifiez les éléments retirés avant toute insertion. L’exemple parse_article_paste fonctionne sans brouillon ni modèle. Seule une sauvegarde ultérieure conserve le résultat. Une permission manquante donne 403, une organisation inaccessible 404, une sélection vide, excessive ou inutilisable 422, un corps trop grand 413, plus de 30 opérations par minute 429 et une saturation 503.",
      "Pour import_markdown, indiquez un fichier autonome MARKDOWN_FILE avec son SHA-256, l’équipe, le titre et un nouvel UUID IDEMPOTENCY_KEY. Le JSON contient format=md et content en base64. Les droits de contribution s’appliquent à la destination. Prévoyez du Markdown UTF-8 de 120 000 caractères au plus et 12 images PNG intégrées avec alternative, 2 Mio chacune. Le fichier complet est limité à 8 Mio et au plafond de l’organisation. Le retour 201 contient le brouillon privé. Après une coupure, rejouez le même fichier avec la même clé. Une divergence donne 409, une clé consommée après suppression donne 404.",
      "Pour export_markdown, donnez DRAFT_ID et REVISION de la dernière sauvegarde. Seul l’auteur habilité reçoit le fichier text/markdown dans OUT (200). Sa révision doit correspondre. En cas de 409 relisez avant de reprendre. Un original publié se télécharge par download. Import et export refusent une structure non publiable (422), une destination inaccessible (403 ou 404) ou une saturation temporaire (503). Réduisez le fichier en cas de 413 ou libérez du stockage après storage_limit.",
      "Si GET citations renvoie origin.article_block_id, utilisez document_id et version de la citation pour lire GET article dans la même organisation. Retrouvez cet UUID dans structure.blocks[].id de cette version. Il indique le bloc de départ du passage. Pour une cellule, utilisez aussi location.address et vérifiez location.value. Sans ce champ facultatif, gardez l’extrait d’origine. Un UUID ne donne aucun droit. En cas de 404, fermez la source et vérifiez les accès avant une nouvelle question.",
      "Les réponses de création, de sauvegarde et de lecture d’un brouillon ou d’un article fournissent structure à côté de markdown. Cette valeur est nulle pour les contenus antérieurs sans repères. Ne la renvoyez pas dans PUT. La version schema_version 1 décrit au plus 2 400 blocs ordonnés. Chaque entrée de blocks fournit id, kind, start inclus et end exclu en points de code Unicode, et level de 1 à 6 pour les titres. En Python, utilisez markdown[b['start']:b['end']]. L’ordre et les espaces sont conservés.",
      "Une sauvegarde conserve les identifiants des blocs reconnus. Une copie indépendante reçoit de nouveaux identifiants. GET article reste limité à la publication active et GET article-drafts/{draft_id} à son auteur habilité. Utilisez les exemples read_draft et read_article pour comparer les identifiants avant et après publication. En cas de 503 integrity_failed, arrêtez la soumission et signalez l’identifiant de requête sans contenu à l’administrateur.",
      "Sur 409 draft_conflict, gardez la saisie locale dans ARTICLE_TEXT et la révision de départ dans REVISION. POST article-drafts/{draft_id}/comparison reçoit le même corps que PUT. HTTP 200 fournit le titre, le Markdown et la révision actuels. local_changes et stored_changes décrivent les différences de texte en points de code Unicode, depuis start inclus à partir de zéro jusqu’à end exclu. Au-delà de 400 lignes, un seul intervalle par texte couvre les différences. La comparaison compte comme une sauvegarde pour la limite de débit.",
      "Pour garder les deux, exportez la REVISION renvoyée par la comparaison et un UUID IDEMPOTENCY_KEY. POST copies avec cette révision, le titre choisi et votre Markdown crée un brouillon indépendant dans le même dossier avec les illustrations référencées. Cette opération compte comme une création. HTTP 201 renvoie sa révision. Rejouez le même corps et la même clé après une coupure. Une clé de copie réutilisée avec un autre corps donne 409 conflict. Si la révision a changé, comparez à nouveau. Une image manquante ou un brouillon inaccessible donne 404 sans copie partielle.",
      "Une perte d’accès renvoie 404, une délégation manquante 403. Sur 409 draft_conflict ou draft_outdated, conservez vos changements et relisez le brouillon et le document avant de les reporter. Sur 409 article_required, passez par la révision d’article. Les limites draft_limit, image_limit et storage_limit donnent 409. Traitez 413 file_limit et 422 unsafe_article, invalid_file ou checksum_mismatch avant un nouvel envoi. Par minute et par compte, prévoyez au plus 30 créations ou reprises, 120 sauvegardes, 24 images, 30 soumissions partagées avec les dépôts et 180 lectures d’images. Après un 429, attendez une minute.",
    ],
    imports: [
      "Les lots sont personnels. Choisissez une seule audience modifiable et éventuellement folder_id. GET imports accepte offset, limit (1 à 100), status (receiving, processing, attention, completed). items et total excluent les données inaccessibles. Le responsable consulte et modifie file_mib (1 à 64), batch_files (1 à 500), batch_mib (1 à 1 024) et storage_mib (1 à 1 048 576) via import-limits. used_bytes inclut staged_bytes. Les versions et les archives comptent pour le quota.",
      "Préparez chaque lot avec un REQUEST_ID unique (UUID). POST imports accepte files, une liste de path relatifs, size en octets et sha256 en hexadécimal minuscule. POST imports/zip accepte les octets du ZIP encodés en base64 et leur empreinte. Exportez BATCH_ID depuis .id de la réponse 201, puis POSITION depuis .items[0].position. En cas de coupure, réutilisez exactement la même requête et le même identifiant. Un contenu différent sous ce numéro entraîne 409. GET imports/{batch_id} fournit les chemins, états, collisions, document_id et version de chaque ligne.",
      "Pour POST imports ou POST imports/zip (compatibilité, 8 Mio compressés et 32 Mio après ouverture), fournissez l’UUID dans Idempotency-Key ou request_id. Fournissez la même valeur si vous utilisez les deux. L’opération, l’organisation et l’auteur délimitent la clé. GET imports indique les extensions présumées dans formats. Envoyez des chemins relatifs normalisés en NFC, sans composante masquée ou temporaire. Une entrée écartée est skipped avec excluded à true.",
      "Pour une archive reprenable, contrôlez archives et archive_mib dans GET imports. ZIP, TAR, TAR.GZ, TGZ, GZ et 7Z suivent la même procédure. Pour 7Z, utilisez un seul volume non chiffré et contrôlez les chemins des homonymes. Si 7z figure dans archive_rules et manque dans archives, demandez le rétablissement du lecteur ou exportez en ZIP. L’API renvoie 503 dependency_missing tant que le lecteur est indisponible. Pour GZ seul, Notice.txt.gz donne Notice.txt indépendamment du nom dans l’en-tête. Envoyez POST imports/archives comme contributeur avec Idempotency-Key obligatoire (REQUEST_ID), la destination, preview_only et archive contenant path (nom seul), size et sha256. Aucun contenu encodé. Réponse 201 avec id, archive_format et expanded à false. Même clé et mêmes données pour reprendre. Ce lot n’accepte aucun ajout ou retrait de ligne.",
      "Utilisez l’identifiant du lot et POSITION=1 pour start_upload. Dans le bloc ci-dessous, utilisez les commandes ARCHIVE_NAME à PART_SHA256 pour envoyer chaque numéro PART manquant, puis complete_upload. Les deux variables ZIP_BASE64 et ZIP_SHA256 sont réservées au client historique. Dans les 24 heures, l’auteur encore habilité envoie PUT imports/{batch_id}/expand sans corps après vérification. La répétition renvoie l’état courant. Un succès HTTP 200 avec expanded à true remplace la ligne du conteneur par ses entrées. La session du conteneur disparaît. Contrôlez les refus dans items puis simulez.",
      "Une signature de fichier invalide ou un CRC de membre ZIP incorrect refuse l’entrée seule. Un CRC Gzip incorrect invalide tout le flux. Dans un 7Z, un défaut de CRC isolable reste sur la ligne. Un bloc illisible peut invalider le conteneur. Pour une entrée corrompue, 64 zéros signalent une empreinte indisponible. Le rapport du lot garde une seule ligne rejected si le conteneur ou ses chemins sont invalides. Contrôlez alors error avant de préparer une autre archive. Limites de 20 créations et 12 ouvertures binaires par minute. Traitez 409 upload_incomplete en vérifiant missing, 413 import_limit avec un lot plus petit, 429 et 503 par une reprise bornée. Une perte de droit donne 404.",
      "Si appendable vaut true, l’auteur habilité peut envoyer POST imports/{batch_id}/items avec files et un nouvel Idempotency-Key obligatoire. HTTP 201 renvoie le lot courant, y compris lors d’une répétition identique. Pour retirer une ligne waiting, staged ou rejected, envoyez DELETE items/{position} sous le même lot de fichiers (200). Un ajout ou retrait invalide la simulation. Les positions retirées restent réservées, avec 500 positions par lot et un délai de 24 h depuis sa création.",
      "Limite de 1 Mio par manifeste JSON. Comptez 60 ajouts et 600 retraits par minute (429). Accès ou position perdus 404, lot fermé selection_closed, dernière ligne last_item ou clé réutilisée différemment conflict (409), import_limit 413, path_conflict, clé manquante ou corps incorrect 422. Relisez le lot avant une correction. Les lots antérieurs à 0025 restent consultables et reprenables. Pour un ajout, créez un nouveau lot.",
      "Lisez limits.file_mib sur GET imports avant transfert. Les extensions de large_formats permettent le transfert binaire jusqu’à cette limite (8 Mio par défaut, au plus 64 Mio). Pour les autres fichiers et le parcours base64, respectez inline_mib, au plus 8 Mio. Au-delà du plafond de format, la ligne signale file_limit. Au-delà de 64 Mio, le manifeste est invalide (422). GET file renvoie le flux de la seule publication lisible. Vérifiez Content-Length et le SHA-256 de votre original. En cas d’interruption, vérifiez les droits avant de recommencer.",
      "Pour déposer un fichier privé, envoyez PUT items/{position}/upload sans corps à la suite du chemin du lot. Seul l’auteur encore habilité peut réserver cette ligne waiting. Exportez UPLOAD_ID depuis .id de la réponse 200. GET uploads/{upload_id} indique expires_at, part_size, size et received_bytes en octets, les numéros received et missing à partir de 1 et verified. La réservation porte sur le fichier entier pendant 24 h à compter de la création du lot.",
      "PUT parts/{part} attend application/octet-stream, Content-Length et X-Part-SHA256 en hexadécimal minuscule. Chaque partie fait 1 Mio sauf le solde exact pour la dernière. Envoyez au plus trois parties en parallèle. HTTP 200 fournit le nouvel état. Relisez missing après une interruption. Le renvoi à l’identique est sûr. Un contenu différent donne 409 conflict. Une taille ou empreinte incorrecte donne 422, un dépassement 413. Le corps doit arriver en 25 s. L’exemple ci-dessous prépare la partie 1 du fichier Atlas de cinq octets. Effacez le fichier temporaire après usage.",
      "PUT complete sans corps vérifie le SHA-256 du fichier et sa signature. HTTP 200 avec verified et la ligne staged laissent le contenu privé. Sur 409 upload_incomplete, reprenez les parties manquantes. Sur 422 checksum_mismatch, vérifiez l’original et recommencez avec un nouveau dépôt. Un refus 422 invalid_file ferme la ligne et libère la réservation. DELETE uploads/{upload_id} avant confirmation libère cet espace (200) et conserve la ligne waiting. Expiration, révocation, abandon ou envoi rendent l’URL inaccessible (404). Par minute et par compte, prévoyez 600 ouvertures, 1 200 parties, 600 vérifications et 600 abandons.",
      "Après dépôt privé ou ouverture de l’archive, l’auteur encore habilité envoie POST imports/{batch_id}/preview. Fournissez decisions avec 1 à 500 positions distinctes et action publish, skip, copy ou replace. Reprenez existing_document et existing_version dans expected_document et expected_latest pour replace uniquement si replaceable. Une cible par version. Le même titre dans un autre dossier reste indépendant. Une ligne en attente sans empreinte vérifiée ne peut être qu’ignorée. Une position absente de decisions reste intacte. Limite de 128 Kio sur les deux requêtes.",
      "HTTP 200 fournit destination, actions, titres et versions prévus, volume size en octets, limites, doublons, refus et lignes restantes. ocr vaut likely pour une image, inspect pour un PDF et none sinon. La simulation ne crée ni dossier ni version et ne lance aucun modèle. Exportez IMPORT_CONFIRMATION depuis .confirmation et générez IDEMPOTENCY_KEY, un UUID par confirmation. Seul le dernier aperçu du lot est valable pendant dix minutes.",
      "POST imports/{batch_id}/commit exige les mêmes decisions, confirmation et l’en-tête Idempotency-Key. HTTP 202 fournit le lot et Location. Relisez cette URL toutes les deux secondes pendant processing, puis vérifiez les résultats individuels. Rejouez avec la même clé et le même corps après une coupure. La clé est liée au compte, à l’organisation et à cette opération tant que le lot est conservé. Un autre corps ou lot donne 409 conflict. Sur 409 import_changed ou upload_incomplete, relisez le lot et simulez à nouveau après correction. Accès perdu 404, taille excessive 413, quota 409, corps ou en-tête invalide 422, plus de 30 simulations ou 20 confirmations par minute et par compte 429. Les contrôles tardifs annulent toute la confirmation.",
      "Définissez IDEMPOTENCY_KEY avec un UUID neuf par intention pour PUT items/{position}/upload, uploads/{upload_id}/complete, expand, items/{position} et POST cancel. Ces cinq opérations acceptent aussi les clients sans en-tête. Après une coupure, réutilisez la même clé, le même compte, la même organisation et les mêmes arguments. Les parties se rejouent avec leur numéro et X-Part-SHA256.",
      "HTTP 200 retrouve le résultat actuel sans rouvrir ni relancer le travail. La finalisation vérifie les octets à nouveau. Une autre position, un changement de contenu, d’action ou de include_processing donne 409 conflict. Après abandon du dépôt, retrait de la ligne ou perte des droits, attendez 404 not_found pour la cible concernée. Pour une nouvelle relance volontaire, changez de clé.",
      "Pour le parcours individuel, confirmez chaque position par PUT avec action publish sans content si staged. Le client historique peut joindre content en base64 si waiting sans dépôt. Un renvoi retrouve la version reçue. Une collision impose skip, copy ou replace si replaceable vaut true. Pour replace, envoyez expected_document et expected_latest copiés de existing_document et existing_version. Relisez le lot en cas de 409 import_changed. Réservez action retry sans content aux lignes où retryable vaut true. Consultez le lot toutes les deux secondes pendant 60 secondes maximum pour pending et indexing. review demande une validation, ready signale une publication, skipped et superseded une ligne ignorée ou remplacée, rejected un refus détaillé par error. POST cancel sans corps abandonne uniquement les fichiers restants. DELETE retire le suivi. Expiration des envois après 24 h et du suivi après 30 jours.",
      "Chaque ligne de GET imports/{batch_id} fournit progress quand l’étape est connue. Inspectez phase, elapsed_ms (étapes mesurées), pages_with_text et warnings. Le rapport et les exports donnent aussi retryable. Corrigez la cause avant la relance. Un original chiffré ou corrompu impose un remplacement (409 new_original_required). Sur 409 integrity_failed, faites contrôler le stockage. Sur une version périmée, rechargez le lot.",
      "POST imports/{batch_id}/cancel?include_processing=true, sans corps, libère les dépôts restants et arrête aussi les versions de l’auteur portant cancellable. La valeur par défaut false préserve les traitements déjà confirmés. La réponse 200 contient le lot courant. Sans droits, 404. Au-delà de 60 annulations par minute, 429. Les indexations arrêtées restent comptées dans le stockage et apparaissent sous skipped avec import_cancelled. Reprenez une ligne avec PUT items/{position} et action retry. Une version en relecture ou publiée reste intacte.",
      "Sous imports/{batch_id}, GET items pagine les éléments autorisés de l’auteur avec offset (0 par défaut) et limit (1 à 100, 25 par défaut). Le même filtre view vaut all par défaut ou receiving, processing, attention, ready, review, failed, skipped. attention regroupe relectures, refus et échecs. failed inclut les refus. skipped inclut les versions remplacées. HTTP 200 fournit items, total, size en octets et outcome pour tout le filtre avant pagination. Les valeurs sont empty, receiving, processing, review, with_errors, partial (éléments ignorés) et published. Une mesure absente est nulle. elapsed_ms additionne les étapes mesurées et pages_with_text compte les pages avec texte.",
      "GET report.json et GET report.csv prennent le même view sur toutes les pages. Les exemples utilisent ready après publication. Le JSON préserve les chemins. Le CSV UTF-8 avec BOM utilise la virgule, des champs entre guillemets, des codes fixes et des avertissements séparés par des espaces. Le champ path commence par ./ et encode en pourcentage le signe %, les virgules, guillemets et points-virgules. Gardez cette protection dans le tableur. Les trois lectures renvoient 404 après perte des droits ou du suivi et 422 pour un filtre inconnu. Après 30 exports par minute, attendez une minute (429).",
      "Erreurs possibles selon l’action, 403 sans délégation ou privilège, 404 hors périmètre, 409 storage_limit ou import_history_full (100 lots personnels hors dépôts unitaires), 413 file_limit ou import_limit, 422 invalid, path_conflict, checksum_mismatch, encrypted ou parser_limit. Limites par minute et utilisateur, 20 préparations de fichiers, 6 ZIP historiques, 600 décisions et 30 relances partagées avec les dépôts unitaires. Après 429, attendez une minute puis consultez le lot. Pour l’exemple ZIP, utilisez une petite archive fictive, 8 Mio au plus et 32 Mio après décompression.",
    ],
    answerRecovery:
      "Pour POST answers, définissez IDEMPOTENCY_KEY avec un UUID par question. L’en-tête est facultatif. En cas de coupure, réutilisez la même clé, le même compte et le même corps dans la même organisation. Omettez conversation_id ou conservez la valeur null pour une première question. HTTP 200 fournit au plus 100 tours autorisés jusqu’à la réponse demandée, avec ses citations ou son abstention. Lisez ensuite la conversation pour les échanges ultérieurs. Une réponse enregistrée ne déclenche plus de génération.",
    answerConflict:
      "Pour 409 answer_in_progress, attendez quelques secondes puis réessayez avec la même clé. Après un redémarrage, prévoyez jusqu’à deux minutes. Pour 409 conflict, vérifiez question, sélection et conversation. Une nouvelle demande exige une autre clé. Après retrait ou perte d’accès, attendez 404 not_found pour le tour concerné. Après un incident avant enregistrement, une nouvelle tentative peut refaire appel au fournisseur.",
    relevance:
      "search renvoie jusqu’à huit passages accessibles. Le texte, la section et le titre participent au classement. Pour question égale à P1, p1 ? ou AB2, un code isolé de deux ou trois caractères, lettres ASCII puis chiffres, doit être entier. Une étiquette identique peut faire remonter le document dans search, mais ne suffit pas pour answers. Sans preuve, le tour indique abstained. Une phrase conserve la recherche par sens. Un contrôle hit signale la présence du passage parmi les cinq premiers. Si le nouveau titre perd RH-8732, un passage proche peut rester classé alors que answers s’abstient faute de preuve portant ce code. Une étiquette complète peut améliorer le rang d’un passage par document. Sur un PDF, une courte page de garde sans chiffre ni correspondance lexicale passe après le contenu pour ce choix. Une recherche directe sur la couverture reste possible. Comparez le numéro de page du passage avec celui de la citation. Les mots doivent se suivre dans le même ordre. Utilisez PUT library/tags pour ajouter support. Exécutez export SEARCH_TERM=support avant le cURL de search puis unset SEARCH_TERM. L’étiquette reste hors du texte cité et ne valide pas une référence. Une modification relance les questions témoins de la publication. Les mots courants peuvent être saisis sans accent. Une référence exacte a priorité, mais la recherche peut aussi proposer des résultats voisins. Pour answers, chaque code demandé de quatre caractères ou plus contenant une lettre, un chiffre et un tiret, une barre oblique ou un soulignement doit figurer dans cette sélection. Conservez les séparateurs, par exemple REF-4260. Si un code manque, le dernier élément de turns dans la réponse HTTP 200 indique abstained à true avec citations vide. Une référence modifiée pendant la génération peut entraîner 404. Vérifiez le périmètre avant de relancer. Le titre repère la source. Vérifiez les chiffres dans le texte cité. Une unité reconnue incompatible ou une devise coupée dans l’extrait entraîne une abstention. Conservez le symbole monétaire de la source. Si une valeur proposée pour P1 est associée à P2 dans la même ligne, la réponse entière indique abstained à true avec citations vide. Demandez une seule priorité. Une réponse 502 indique un problème de fournisseur.",
    checks:
      "Pour create_search_check et run_search_check, exportez un nouvel UUID dans IDEMPOTENCY_KEY à chaque nouvelle intention. Sur répétition identique, la réponse 202 restitue le dernier état du contrôle sans nouvel appel d’embedding. Une demande différente avec la même clé renvoie 409 conflict. Clé facultative limitée au compte, à l’organisation et à l’opération. POST search-checks enregistre une question privée de 1 à 1 500 caractères et le passage_id d’une publication modifiable. Utilisez le même périmètre que pour search. Dans GET passages, choisissez l’id du passage et exportez PASSAGE_ID, puis exportez CHECK_ID depuis .id de la réponse 202. Pour suivre uniquement cette question, consultez GET search-checks/{check_id} avec votre session. GET search-checks accepte document_id, offset et limit. Parcourez items avec total. pending et running indiquent une attente, hit fournit rank de 1 à 5, miss signifie absent des cinq premiers, changed indique que le passage attendu a changé et failed une erreur de contrôle. Consultez la citation courante avec passage_id si disponible. checked est la date du dernier contrôle terminé. POST search-checks/{check_id}/runs sans corps relance ce contrôle. DELETE search-checks/{check_id} le supprime. Seul l’auteur peut y accéder. Un lecteur sans délégation reçoit 403 à la création, une source, une sélection ou un contrôle indisponible renvoie 404. Données invalides 422, limite de 50 questions par personne et organisation 409 check_limit, 15 créations et relances par minute 429. Les contrôles se répètent après publication, renommage, modification des étiquettes de la source ou bascule de l’index. Ils utilisent l’embedding configuré, potentiellement facturable, sans génération.",
    capture:
      "Le responsable lit et remplace les réglages GET et PUT capture. Le champ enabled active l’OCR local avec languages parmi fr, en ou fr+en. Le choix automatique demande languages=fr+en et automatic_language=true. La commande set_capture l’active si vous exportez OCR_AUTO=1. Retirez ensuite cette variable. Un choix monolingue combiné au mode automatique renvoie 422. Sans automatic_language, le choix reste fixe. enabled=false désactive les lectures. page_limit vaut de 1 à 100 pages à reconnaître (30 par défaut). Choisissez validation=uncertain pour les scores inférieurs à threshold, de 1 à 100 (80 par défaut), scans pour toute version avec texte reconnu, all pour chaque version. Un changement pendant un travail actif renvoie 409 index_busy. Pour essayer l’exemple avec un scan, exportez IMAGE_BASE64 depuis un petit PNG encodé en base64 sur une ligne avant upload_document, puis supprimez la variable. L’exemple utilise sinon du texte. Pour vérifier un petit PDF mixte, définissez SOURCE_FORMAT=pdf et SOURCE_BASE64 avec le fichier sur une ligne, puis libérez ces deux variables après l’envoi. Chaque page reconnue compte une fois, même si le scan est découpé en bandes jointives. Contrôlez page et location dans GET review ou GET passages. En cas d’échec, vérifiez ocr_disabled, ocr_missing, ocr_failed ou parser_limit dans latest.error.",
    reread: [
      "Pour corriger un PDF ou une image publiée, vérifiez can_open_review dans GET diagnostic. Le contributeur exporte VERSION et LATEST_VERSION au même numéro publié, avec un UUID neuf dans IDEMPOTENCY_KEY. POST review-copy avec expected_latest renvoie HTTP 202, id, document_id, source, version, state et Location. Réutilisez la clé avec la même demande après une coupure. Suivez Location toutes les deux secondes, puis utilisez la version renvoyée dans VERSION pour GET review. Une validation distincte reste obligatoire. Un refus 404 masque la ressource. Sur 409, relisez la dernière version et le quota. Sur 422, vérifiez le format et le rapport. Sur 503, faites contrôler l’original.",
      "Si la première lecture échoue sans passage, GET diagnostic peut renvoyer recovery avec physical_pages, pages et revision. Le contributeur exporte cette revision dans REVIEW_REVISION et choisit PAGE parmi les pages non blanches listées. Utilisez start_recognition avec un nouvel UUID, en mode auto ou force, puis la comparaison ci-dessous. Le mode disabled ou une page absente de la liste donnent 422. Un refus de sécurité, un rapport incomplet ou une révision obsolète donnent 409. Après abandon ou expiration, GET review peut rendre total=0 et recovery avec la révision actualisée. Relancez la lecture ou refusez la version. Appliquer ou valider sans aucun passage donne 422 no_text.",
      "Dans documents/{document_id}/versions/{version}, GET review donne physical_pages si le rapport est complet et recognition_id si une comparaison attend une décision. Un contributeur sur la dernière version en revue envoie POST recognitions avec revision, pages (1 à 100 numéros physiques croissants, uniques, de 1 à physical_pages), mode auto, force ou disabled, et language auto, fr, en ou fr+en. Force lit la page rendue en entier. Les réglages de cette demande ne modifient pas les plafonds de l’organisation.",
      "Exportez REVIEW_REVISION depuis review, PAGE=3 et IDEMPOTENCY_KEY avec un UUID neuf. HTTP 202 donne id, pages, state et Location. Placez id dans RUN_ID. Toutes les deux secondes, lisez GET recognitions/{run_id}?page=3 sans corps. HTTP 200 fournit processed, expires_at et state. Pendant pending, les listes sont vides. En ready, before et after contiennent les passages de la page, avec previous_status et next_status. Sans page, la première sélectionnée est utilisée. GET recognitions/{run_id}/pages/{page}/original renvoie le PNG privé de cette page pendant la comparaison.",
      "Avec la revision de la comparaison dans REVIEW_REVISION, un nouvel UUID et OCR_DECISION=apply ou discard, PUT recognitions/{run_id}/decision accepte revision et action. HTTP 200 donne applied ou discarded. Lisez la nouvelle révision avant toute validation distincte. Les états failed et expired terminent la tentative. Rouvrez la revue ou utilisez retry sur un échec récupérable.",
      "POST et PUT exigent Idempotency-Key par organisation, acteur et opération. Le même corps retrouve le suivi après contrôle. Un changement de corps ou de révision concurrent renvoie 409. Prévoyez 403 sans délégation, 404 hors périmètre, 422 pour une sélection invalide ou un résultat entièrement vide, 429 après 15 demandes, 30 décisions ou 60 rendus par compte et par minute, et 503 en cas d’erreur d’intégrité ou de rendu.",
    ],
    corrections: [
      "Lorsque location.adjustment existe, denoise indique le filtrage médian. black et white indiquent les bornes de contraste, de 0 à 255. Le serveur impose une revue. GET regions/{position} renvoie la zone PNG d’origine par défaut. Exportez ENHANCED=true pour l’exemple show_region, puis retirez la variable. Le paramètre enhanced=true affiche la vue ajustée à la même position. Il renvoie 404 si aucun ajustement n’est enregistré. Utilisez la version publiée comme lecteur ou la version en revue comme contributeur autorisé. Le téléchargement reste celui du fichier d’origine.",
      "Pour reproduire la facture du guide en environnement isolé, le responsable exporte OCR_REVIEW=uncertain et OCR_THRESHOLD=93 avant set_capture puis retire ces variables. Les valeurs par défaut de cet exemple sont scans et 80. Un contributeur importe invoice.png puis lit GET review. value_alerts énumère les passages concernés de toute la version par score croissant, avec page, position et confidence. Sur chaque chunk de la page de résultats, uncertain_values donne kind (amount, date, reference ou number), confidence et les indices Unicode start inclus et end exclu dans body. Les deux listes sont omises si elles sont vides. Le score de la ligne reste dans location.confidence. Vérifiez l’original avant toute décision.",
      "Pour corriger avec l’exemple submit_review, exportez REVIEW_ACTION=correct, REVIEW_REVISION, POSITION, CORRECTION_TEXT et CORRECTION_REASON. Choisissez number (nombre ou date), reference (identifiant), wording (mot ou ponctuation) ou spacing (espacement ou unité). Le champ reason reste facultatif pour les clients antérieurs. Seule l’action correct accepte un motif. Un texte inchangé après nettoyage renvoie 422. Vérifiez la nouvelle révision avec GET review. Après la relecture complète, retirez CORRECTION_TEXT et CORRECTION_REASON, renseignez la dernière REVIEW_REVISION puis exportez REVIEW_ACTION=approve pour valider toute la version.",
      "GET documents/{document_id}/versions/{version}/corrections, sans corps, accepte position (facultative, 1 à 1 200), offset (0) et limit (1 à 20, 20 par défaut). Le contributeur dans l’audience d’origine reçoit 200 avec total et items du plus récent au plus ancien. Chaque entrée donne revision, position, page, location, before, after, reason (null si absent), author_id, author_name et created. Exportez CORRECTION_REVISION depuis .items[0].revision pour lire GET corrections/{revision}/region. La zone PNG correspond au fichier d’origine. Un droit perdu, un fichier indisponible dans cette audience ou une révision absente renvoie 404, une valeur invalide 422 et un échec de rendu ou d’intégrité 503. Comptez 60 lectures de zone et 90 décisions par compte et par minute (429).",
      "has_corrections dans review et diagnostic signale un historique disponible sur la relecture en cours ou une version prête accessible. Un transfert d’audience masque les lectures antérieures. Un historique vide ne permet pas de déduire qu’aucune correction n’a eu lieu avant cette fonctionnalité.",
    ],
    review: [
      "Avant chaque décision submit_review, exportez un nouvel UUID dans IDEMPOTENCY_KEY. En cas de coupure, rejouez la même commande. La réponse 200 donne le document actuel sans doubler une correction ni l’indexation. Vérifiez la version et l’historique. Une décision, une liste de pages exclues, un motif ou un texte différents donnent 409 conflict. Perte d’accès ou transfert donnent 404. La clé facultative est propre au compte, à l’organisation et à cette opération.",
      "Une page disabled, unreadable ou failed est exclue en entier. Si un autre passage est utilisable, GET review renvoie excluded_pages dans l’ordre physique. Pour essayer ce cas sur une instance isolée, le responsable exporte OCR_DISABLED=1 avant set_capture puis retire la variable. Importez un PDF avec du texte en page 1, une page 2 blanche et une annexe numérisée en page 3. Rétablissez les réglages après l’essai.",
      "Après contrôle, définissez REVIEW_ACTION=approve et exportez EXCLUDED_PAGES='[3]' uniquement si cette liste correspond exactement à la révision relue. Envoyez POST review puis retirez la variable. La réponse 200 indique pending. Toute omission ou différence entraîne 409 review_conflict. Un numéro incorrect ou cette liste avec correct ou reject entraîne 422. Sans passage utilisable ou sur erreur de sécurité, aucune approbation n’est possible.",
      "La version et ses passages indiquent excluded_pages. Le document porte published_excluded_pages pour la publication active, même pendant un remplacement. Chaque tour donne dans partial_sources les limites des sources directes ou héritées. Les réponses binaires de fichier et de zone indiquent les pages exclues dans X-Excluded-Pages, séparées par une virgule. L’original reste intégral. Les champs et l’en-tête peuvent être absents pour une lecture complète.",
      "Pour latest.details.state=review, un contributeur de l’audience définit VERSION=latest.number et appelle GET review avec offset (0) et limit (20, maximum 100). Lisez items, total et revision. priorities indique les zones OCR d’une couche écartée sur toute la version. Chaque entrée donne page, reason et position à partir de 1. Lisez la zone avec offset=position−1 et limit=1. Une liste vide ne dispense pas de vérifier les autres passages. Exportez REVIEW_REVISION depuis .revision. POST review accepte revision et action. Pour correct, ajoutez position (1 à 1 200) et body (1 à 550 caractères) sur un passage OCR. Relisez la révision après chaque correction. approve remet la version en file. reject la place en échec review_rejected. Un conflit 409 review_conflict impose de relire la version. Les autres erreurs sont 403 sans délégation, 404 hors audience ou version absente, 422 pour des champs invalides. Si location.kind vaut region, exportez POSITION depuis position sur le passage, puis appelez GET regions/{position}. La réponse est une image PNG privée de la zone. La publication courante est accessible aux lecteurs et la copie en contrôle aux contributeurs. Un échec de rendu renvoie 503 preview_failed. Les limites left, top, right, bottom sont relatives au coin supérieur gauche entre 0 et 1. confidence vaut null pour le texte natif. corrected indique une correction, rotation l’angle de lecture en degrés.",
    ],
    catalogue: [
      "Dans GET documents, title conserve la recherche par sous-chaîne du titre. query accepte jusqu’à 96 caractères et compare le titre et les mots d’un passage ou d’une section de la version publiée, avec normalisation des accents latins. Les brouillons et les fichiers en cours ne fournissent aucun texte. audience_root_id désigne une racine exacte parmi celles du périmètre, par exemple la branche seule. Cumulez ces paramètres avec les filtres de dossier, tag, state, file_type (extension minuscule ou article), author_id, steward_id, language, date_from et date_to (jours UTC inclus, AAAA-MM-JJ). Le type, l’auteur et la date décrivent l’édition publiée ou le dernier dépôt en l’absence de publication. state concerne toujours la dernière tentative. Si elle diffère de la version publiée, published_editions fournit le numéro, le format et la date de publication par identifiant de document.",
      "recent=true cible les modifications des 30 derniers jours. Pour les contributeurs, attention=true regroupe les versions en contrôle ou en échec, et due=true cible les révisions échues. GET library/facets reprend les mêmes critères avec facet obligatoire parmi author, steward, file_type, language et tag. match limite les libellés. Les deux opérations renvoient items et total avant pagination (offset à partir de 0, limit de 1 à 100, 25 par défaut). Utilisez value comme filtre, label pour l’affichage et count pour le nombre de documents. Une attribution retirée ne permet plus de trouver le nom. Exemple après dépôt du texte de démonstration déplacé dans FOLDER_ID et déclaration de fr.",
      "GET documents/{document_id}/access explique audience_path, folder_path et read_via (équipes de l’acteur, liste vide pour une publication commune). write_via vaut role, grant ou null. Les coordonnées de contact et les diagnostics internes ne sont pas fournis. Pour déclarer la langue, exportez POLICY_REVISION depuis .revision et DOCUMENT_LANGUAGE=fr. PUT language exige le droit de contribuer, revision courante et language au format fr, eng ou fr-CA. Pour effacer, relisez revision et exécutez unset DOCUMENT_LANGUAGE afin d’envoyer null. Vérifiez language dans la réponse 200. Relisez la fiche sur 409 policy_conflict. Un lecteur reçoit 403 à l’écriture. Une ressource indisponible renvoie 404 et un filtre ou un code invalide 422.",
    ],
    library:
      "Pour create_folder, exportez un UUID dans IDEMPOTENCY_KEY par nouveau dossier. Rejouez le même appel après une coupure. La réponse 201 donne le même id et le nom courant. Nom, parent ou audience différents avec la même clé donnent 409 conflict. Dossier supprimé, transféré, archivé ou accès perdu donnent 404. La clé facultative reste limitée au compte, à l’organisation et à l’opération. Pour POST search et POST answers, folder_id avec include_subfolders=true suit les sous-dossiers présents au moment du classement. Si une publication choisie par document_ids quitte ce dossier, le serveur refuse la demande entière (404 not_found). Actualisez la liste et faites confirmer la nouvelle sélection. GET folders et GET library/tags paginent par offset et limit comme les documents. Filtrez par team_id ou branch_id. GET folders?roots=true liste uniquement les racines lisibles. Quand has_children vaut true, utilisez parent_id au lieu de roots pour lire les enfants directs. GET folders/{folder_id} renvoie trail de la racine au dossier et audience_path depuis l’organisation. Le filtre common_only=true de GET documents ne se combine pas avec team_id ou branch_id (422). Pour limiter une question aux publications communes, choisissez la racine sans équipe ni branche et envoyez folder_id avec include_subfolders=true. Une racine ne peut être renommée, supprimée, archivée ni déplacée (409 audience_root). Pour un sous-dossier, donnez à POST folders le même périmètre que son parent et utilisez PARENT_FOLDER_ID. Les noms sont uniques entre voisins d’une même audience. Avec PUT, seul name change. DELETE exige un dossier vide et supprime ses conversations restreintes. Exportez FOLDER_ID depuis .id. À l’import, fournissez cet identifiant et l’audience exacte. Pour les listes, les étiquettes, search et answers, ajoutez folder_id et, si nécessaire, include_subfolders=true. Toutes les restrictions se cumulent. Renvoyez ces valeurs à chaque question du fil. Une cible hors périmètre donne 404. La liste accepte aussi tag pour une étiquette exacte. PUT library/tags prend 1 à 50 document_ids distincts et les tableaux add ou remove de chaînes de 1 à 32 caractères. Maximum 20 par document, sans virgules, insensibles à la casse.",
    purge: [
      "Exportez un UUID IDEMPOTENCY_KEY par décision pour PUT library/archive. Cet en-tête facultatif permet de récupérer un succès 200 après une coupure tant que l’état et les droits restent valides. Une restauration avec reindex=true peut planifier une nouvelle version. Une répétition avec la même clé ne relance rien.",
      "Pour un essai isolé, créez un dossier de test, indiquez son FOLDER_ID et archivez-le avec ARCHIVED=true. Le contributeur appelle POST library/purges/preview avec folder_id ou document_ids pour 1 à 50 documents archivés individuellement. Vérifiez les nombres folders (dossier choisi compris) et documents. Le périmètre inclut les descendants dans la limite de 1 000 dossiers et 1 000 documents. Une racine d’audience, un dossier actif ou un extrait d’une archive sont exclus.",
      "Exportez PURGE_CONFIRMATION depuis .confirmation de la réponse 200 et un nouvel UUID IDEMPOTENCY_KEY obligatoire. Avant expires et dans les dix minutes, POST library/purges confirme la même sélection et la preuve. Cette suppression définitive retire toutes les versions, les pièces jointes et les conversations limitées aux dossiers supprimés. HTTP 200 avec ok=true confirme le retrait. La purge physique est asynchrone. Après une coupure, réutilisez exactement la même requête et la même clé.",
      "Sur 409 preview_required, refaites l’aperçu. Sur 409 archive_protected ou index_busy, vérifiez les opérations en cours avant de réessayer. Autre contenu avec la même clé, 409 conflict. Sélection ou droits perdus, 404. Données invalides, 422. Limites par minute et par membre, 30 changements d’archive, 30 aperçus et 12 confirmations. Après 429, attendez une minute.",
    ],
    filing:
      "Pour déplacer ou archiver, ciblez folder_id pour tout un arbre ou document_ids pour 1 à 50 fichiers. Une simulation POST library/moves/preview utilise source et destination. Fixez MOVE_INTENT à relocate pour classer à audience constante ou transfer pour changer d’audience. Le champ intent est facultatif pour les clients précédents. Une incohérence vaut 409. Dans destination, folder_id vaut null pour la racine. Précisez l’audience cible, omettre les deux identifiants désigne l’organisation entière. Vérifiez les nombres de dossiers, documents et membres gagnant ou perdant au moins un accès. Un changement d’audience nécessite la dernière version publiée et retire l’accès aux éditions plus anciennes. Si outgoing_links est présent, il compte les occurrences sortantes des articles et des renvois DITA rattachés au lot d’origine, sans consultation des cibles. Zéro est omis. Les références entrantes conservent leurs identifiants. Chaque ouverture exige les droits courants du lecteur. Si removed_notes est présent, la confirmation supprime ce nombre de notes privées. Vérifiez ce total avant de confirmer. Exportez MOVE_CONFIRMATION depuis .confirmation et un nouvel UUID IDEMPOTENCY_KEY par décision. Dans les dix minutes, avant expires, envoyez le même corps à POST library/moves avec confirmation et l’en-tête facultatif Idempotency-Key. Si la réponse est perdue, répétez à l’identique. Le serveur vérifie à nouveau les deux audiences et la sélection. Une clé réemployée pour un autre corps produit 409 conflict. Un conflit 409 preview_required impose une nouvelle simulation. PUT library/archive accepte la cible et archived. Exportez ARCHIVED=true pour masquer ou false pour rétablir. Les contributeurs retrouvent les racines archivées avec archived=true sur GET folders et les fichiers archivés séparément sur GET documents. Sur 409 archive_reindex, confirmer avec reindex=true, puis suivre latest.state de chaque fichier. Délégation absente 403, cible indisponible 404, cycle, nom pris, dossier non vide ou travail concurrent 409, données invalides 422.",
    notes:
      "GET versions accepte offset à partir de 0 et limit de 1 à 100 (25 par défaut). Avec include_notes=true, seul un contributeur reçoit has_note sur les éditions annotées. Sous documents/$DOCUMENT_ID/versions/$VERSION, GET note sans corps renvoie en 200 text et revision, tous deux null au départ. Exportez NOTE_REVISION avec la valeur exacte de .revision, y compris la chaîne null, et VERSION_NOTE avec 1 à 1 000 caractères de texte brut. PUT note exige ces deux champs et renvoie la note courante en 200. Pour la retirer, actualisez NOTE_REVISION et utilisez unset VERSION_NOTE afin d’envoyer text à null. Sur 409 note_conflict ou après une coupure, relisez et comparez avant toute nouvelle écriture. Sans délégation 403, édition inaccessible 404, saisie incorrecte 422. Une restauration crée une version sans note.",
    fileReplay:
      "Pour upload_document, replace_document, restore_version ou retry_index, exportez un nouvel UUID dans IDEMPOTENCY_KEY par intention. Cet en-tête reste facultatif pour la V1. Après une coupure, rejouez la même commande avec le même fichier, les mêmes options et la même clé, sous le même compte et dans la même organisation. La réponse 202 donne la fiche actuelle et Location le diagnostic de la version initiale. Une autre demande pour la même opération avec cette clé donne 409 conflict. Après retrait du droit de modification, transfert ou suppression, le reçu est inaccessible (404). Une clé invalide donne 422. Un nouvel essai voulu après échec exige une nouvelle clé. Limite partagée de 30 envois par minute et par compte.",
    versioning:
      "Dans GET versions, passage_count et reused_count indiquent le nombre de passages et de vecteurs réutilisés à l’import. Ils valent null avant traitement ou pour les versions antérieures à la mesure. restored_from identifie la source d’une restauration. Comparer ou restaurer requiert le droit de contribuer à l’audience. Utilisez deux numéros prêts du même DOCUMENT_ID, par exemple VERSION=1 et AGAINST=2. GET compare renvoie le bilan complet et une page de passages numérotés à partir de 1. changes_only=true masque les passages identiques avant total, offset et limit. POST restore exige expected_latest, le numéro latest.number du document, y compris en cas d’échec. Exportez LATEST_VERSION=2 dans cet exemple. La première réponse 202 crée la version suivante. Sur 409 version_conflict ou index_busy, relisez le document. Une source absente ou non prête renvoie 404, une lecture sans délégation 403, une comparaison avec soi-même 422 et un original altéré 503.",
    selection:
      "Pour lister les publications, utilisez published_only=true. Sur documents, library/facets, library/tags, ingestion, search, answers, search-checks et les renvois DITA, combinez folder_id et recursive=true pour inclure les sous-dossiers. Sans indicateur, seul le dossier compte. include_subfolders reste accepté et sert de nom en sortie. Évitez les paramètres de périmètre répétés. Deux indicateurs contradictoires ou une récursion sans dossier donnent 422. Chaque document fourni doit appartenir à ce périmètre. Répétez le paramètre document_ids pour chaque UUID dans l’URL. Pour POST search et answers, envoyez document_ids sous forme de tableau de 1 à 50 UUID distincts. Omettre ce champ conserve le périmètre V1. La sélection restreint Global, Branche ou Équipe avant pagination et classement. Une liste vide, un doublon ou un dépassement renvoie 422. Un seul document indisponible ou hors périmètre entraîne 404 pour toute la sélection. Réutilisez les mêmes identifiants à chaque tour, dans l’ordre de votre choix. Une conversation restreinte renvoie document_ids dans l’ordre croissant. Elle disparaît si un accès manque et est supprimée avec tout document choisi.",
    integrity:
      "À l’import ou au remplacement, sha256 est facultatif pour les clients V1. Calculez le SHA-256 des octets du fichier avant encodage, puis envoyez ses 64 chiffres hexadécimaux. Une réponse 422 invalid signale un format incorrect. Une réponse 422 checksum_mismatch rejette le transfert sans créer de version. Vérifiez le fichier avant de le renvoyer. Si latest.error vaut integrity_failed, envoyez une nouvelle version fiable. La relance de ces octets renvoie 409. Un téléchargement altéré renvoie 503 integrity_failed sans fichier. Seule la version publiée et autorisée est téléchargeable, sinon le serveur renvoie 404.",
    originalPolicy:
      "Pour POST documents, POST versions, POST imports ou POST imports/zip, utilisez le booléen preview_only. La valeur initiale false conserve l’accès à l’original. true protège tous les éléments du lot, ajouts compris. Relisez le lot avant une reprise. Un changement de choix avec la même clé renvoie 409. Les remplacements et restaurations conservent une restriction existante. Consultez published_preview_only sur le document et preview_only sur la version et le passage concernés. Ces indicateurs sont absents si faux. Vérifiez le passage via GET citations et la cellule via GET row. En aperçu seul, GET file avec ou sans original et GET regions après publication renvoient 404. La revue OCR avant publication reste réservée aux contributeurs autorisés. La politique de chaque pièce d’article reste distincte.",
    mboxParts:
      "Pour MBOX, vérifiez l’audience de tous les messages puis suivez le parcours EML avec SOURCE_FORMAT=mbox, SOURCE_FILE pointant vers support.mbox et PREVIEW_ONLY=true. Après indexation, preview_document donne 14 passages. Pour le treizième, vérifiez location.mail.message=2 et attachment.number=2. cited_section doit inclure INC-0427 et exclure INC-0008. Les rangs physiques commencent à 1. Un séparateur ambigu ou une longueur déclarée produit invalid_file. Un message protégé produit encrypted. Au-delà de 100 messages, 24 pièces par message ou 64 en tout, parser_limit impose de fractionner la boîte. Une pièce ignorée figure dans skipped pour le seul message concerné.",
    outlookParts:
      "Pour une note Outlook, suivez le parcours EML avec SOURCE_FORMAT=msg et SOURCE_FILE pointant vers support.msg. Contrôlez les deux fichiers Délais.txt dans preview_document. Pour le sixième passage, vérifiez l’auteur déclaré Léa Martin, sent en UTC le 17 mars 2026 à 8 h et attachment.number=2. cited_section doit contenir 15 minutes et INC-0427. Une pièce masquée ou liée à la présentation porte le motif attachment_hidden. Une pièce par référence, un objet ou un autre message porte unsupported_format. Le nom de ces pièces est absent. Le corps reste consultable sous les mêmes droits. Exportez séparément les pièces nécessaires avec autorisation.",
    emlParts:
      "En présence de location.mail.skipped, la version passe en review malgré un corps lisible. Vérifiez le numéro de chaque pièce et reason avec read_review, puis utilisez submit_review pour refuser ou approuver la partie lisible. Dans un article, ouvrez preview_attachment et validez avec approve_attachment uniquement si les omissions sont acceptables. Comme contributeur, exécutez python -m tests.corpus et vérifiez eml dans les capacités. Appelez upload_document avec SOURCE_FILE pointant vers support.eml, SOURCE_FORMAT=eml et PREVIEW_ONLY=true. Après publication, utilisez le PASSAGE_ID du sixième extrait de preview_document dans get_citation et cited_section. Vérifiez location.mail.message=1, part=attachment, attachment.number=2 et name=Délais.txt. Les rangs commencent à 1 et comptent les pièces écartées. Seuls leurs rangs et motifs figurent dans skipped. subject, author et sent sont déclaratifs. Une date sans décalage n’a pas de fuseau connu. Le contexte contient la réponse et INC-0427. Un membre autorisé peut lire cet extrait, mais download renvoie 404. Après suppression, la citation et son contexte répondent 404. Pour un message protégé ou une partie ambiguë, consultez latest.error et déposez un export lisible.",
    ditaLinks:
      "Pour suivre un renvoi, un membre envoie la même sélection que pour sa question à cited_references. L’exemple choisit TEAM_ID. Un objet vide demande Global. Les deux versions et toute carte de clés doivent être actives et accessibles dans cette sélection. REFERENCE_OFFSET commence à 0. Avancez par 10 jusqu’à total. Les items sont des passages dédupliqués par ordre des renvois. Origine illisible ou sans repère DITA, 404. Une cible absente ou inaccessible ne donne aucun élément ni motif. Une sélection incohérente donne 422. Sur l’instance de test, générez dita.zip avec python -m tests.corpus. Comme contributeur, transmettez son contenu et son empreinte dans ZIP_BASE64 et ZIP_SHA256 à import_zip. Exportez BATCH_ID et ZIP_STAGED=true. Appelez submit_item avec POSITION=1 puis 2. Attendez la publication et retirez ZIP_STAGED de l’environnement. Prenez PASSAGE_ID au passage 6 de la carte Guide. Vérifiez le sujet support en ligne 14, en aperçu seul. Une fois la cible supprimée, total vaut 0.",
    ditaSections:
      "Comme contributeur, exécutez python -m tests.corpus et vérifiez la capacité dita ou ditamap. Appelez upload_document avec SOURCE_FILE pointant vers support.dita ou support.ditamap, SOURCE_FORMAT=dita ou ditamap et PREVIEW_ONLY=true. Après publication, utilisez le PASSAGE_ID du sixième extrait de preview_document dans get_citation et cited_section. Vérifiez anchor.path Atlas puis France. anchor.dita.id vaut fr, anchor.dita.map distingue la carte du sujet, anchor.lines indique 14 pour le paragraphe et 11 pour le titre de navigation. topic et step précisent le sujet et le rang de l’étape à partir de 1 lorsqu’ils existent. element situe le bloc dans son parent. items inclut INC-0427. Le chemin de la cible reste privé. download renvoie 404 en aperçu seul et les deux lectures renvoient 404 après retrait. En cas de invalid_file, vérifier la racine, les identifiants en double et les entités.",
    xmlElements:
      "Pour XML, vérifiez ingestion/capabilities comme contributeur. Exécutez python -m tests.corpus et indiquez dans upload_document le chemin de support.xml dans SOURCE_FILE, SOURCE_FORMAT=xml et PREVIEW_ONLY=true. Après publication, vérifiez le sixième passage de preview_document puis utilisez son PASSAGE_ID dans get_citation et cited_section. anchor.element contient support[1], zone[3] et Q{urn:atlas:delai}delai[1]. Chaque rang part de 1 parmi les enfants de même nom et de même espace de noms, y compris les éléments masqués. Le préfixe Q délimite le nom de l’espace entre accolades. Il ne faut pas ouvrir cette adresse. anchor.path contient Atlas et France. anchor.lines couvre les lignes 12 à 13 incluses. items reste dans le même parent et sous le même titre. start et end délimitent l’extrait dans le texte normalisé, en points de code Unicode à partir de 0, fin exclue. download répond 404 en aperçu seul et les deux lectures répondent 404 après révocation. Pour invalid_file, vérifier la structure puis exporter sans DTD ni ressource liée.",
    sourceFiles:
      'Pour un fichier de code, vérifiez l’extension et la disponibilité de la grammaire dans ingestion/capabilities avec un compte contributeur. Exécutez python -m tests.corpus et indiquez le fichier support.py dans SOURCE_FILE avec SOURCE_FORMAT=py et PREVIEW_ONLY=true pour upload_document. Une fois la version publiée, cherchez INC-0427 dans preview_document et transmettez ce PASSAGE_ID à get_citation puis cited_section. Vérifiez anchor.role=code, anchor.program=py, anchor.path=["support_france"] et anchor.lines de 6 à 7 incluses. items contient seulement le bloc de code cité. Un nom inconnu donne un chemin vide. start et end délimitent l’extrait dans le bloc normalisé en points de code Unicode à partir de zéro, fin exclue. Les anciens repères lines restent consultables avec get_citation si la version est active. download répond 404 en aperçu seul. Une révocation donne 404 sur les deux lectures. Pour invalid_file, vérifiez le langage et fournissez une déclaration complète sans secrets.',
    logSources:
      "Pour un journal .log, vérifiez ingestion/capabilities comme contributeur. Exécutez python -m tests.corpus et indiquez dans upload_document le chemin de support.log dans SOURCE_FILE, SOURCE_FORMAT=log et PREVIEW_ONLY=true. Après publication, appelez preview_document avec PASSAGE_OFFSET=0. Donnez le PASSAGE_ID du deuxième passage à get_citation et cited_section. Vérifiez anchor.role=event, anchor.block=2 et les bornes inclusives 5 et 7 de anchor.lines. items contient uniquement cet événement. start et end délimitent l’extrait dans son texte normalisé, en points de code Unicode à partir de 0, fin exclue. Les anciens journaux sans ancre de section utilisent get_citation. Avec PREVIEW_ONLY, download répond 404. Après révocation ou retrait, les deux lectures répondent 404. Pour invalid_file, retirer les codes de terminal et renvoyer du texte brut sans secret.",
    structuredFiles:
      "Pour JSON, JSONL, YAML, YML, TOML ou INI, vérifiez ingestion/capabilities comme contributeur. Exécutez python -m tests.corpus et indiquez dans upload_document le chemin de support.jsonl dans SOURCE_FILE, SOURCE_FORMAT=jsonl et PREVIEW_ONLY=true. Après publication, appelez preview_document avec PASSAGE_OFFSET=0. Donnez le PASSAGE_ID du troisième passage à get_citation et cited_section. Vérifiez anchor.data.pointer=/Atlas France/Support P1, anchor.data.record=2 et les deux bornes de anchor.lines à 2. Le ticket INC-0427 relève du même parent. Les lignes et les enregistrements commencent à 1. record est présent en JSONL et pour plusieurs documents YAML. Le chemin suit JSON Pointer, avec ~0 pour un tilde, ~1 pour une barre oblique, une chaîne vide à la racine et des indices à partir de 0. Avec support.json, la ligne est 7, avec les autres extensions 6. Les valeurs sont visibles dans l’aperçu. Retirez les secrets du fichier. Un doublon ou un alias YAML donne invalid_file. Envoyez un export autonome. download répond 404 en aperçu seul et cited_section répond 404 après révocation.",
    handbookFiles:
      "Pour AsciiDoc et reStructuredText, vérifiez adoc, asciidoc et rst dans ingestion/capabilities comme contributeur. Utilisez python -m tests.corpus et indiquez dans upload_document le chemin de support.adoc, support.asciidoc ou support.rst dans SOURCE_FILE, l’extension dans SOURCE_FORMAT et PREVIEW_ONLY=true. Après publication, appelez preview_document avec PASSAGE_OFFSET=0. Donnez le PASSAGE_ID du sixième passage à get_citation et cited_section. Vérifiez anchor.block=6, anchor.path sous Atlas France puis Escalade et les deux bornes de anchor.lines à 14 pour AsciiDoc, 15 pour reStructuredText. Dans cited_row, avec le quatorzième identifiant, items[target].cell donne B2, 12 heures, ligne 30. Les numéros commencent à 1. Les bornes sont inclusives. download renvoie 404 en aperçu seul. Une inclusion ou une substitution non gérée donne invalid_file. Envoyez une copie autonome contrôlée. Pour document_review, relisez une version vérifiée avec restore_version ou renvoyez la pièce depuis le brouillon.",
    webPages:
      "Pour html, htm, xhtml ou epub, vérifiez ingestion/capabilities comme contributeur. Après python -m tests.corpus, utilisez upload_document avec SOURCE_FORMAT=epub, SOURCE_FILE pointant vers support.epub et PREVIEW_ONLY=true. Après publication, appelez preview_document avec PASSAGE_OFFSET=17 pour le deuxième chapitre. Pour une page seule, employez son extension, son fichier support et un décalage de 0. Donnez le PASSAGE_ID du sixième passage de cette page de résultats à get_citation et cited_section. Vérifiez anchor.block=6 et anchor.lines.start=11. Dans le livre, vérifiez aussi anchor.chapter=2. Passez le quatorzième identifiant à cited_row et contrôlez items[target].cell, adresse B2, valeur 12 heures, ligne 22. Chapitres, blocs et lignes commencent à 1. Les lignes sont locales au chapitre. Réinitialisez PASSAGE_OFFSET. download en aperçu seul et les deux contextes après retrait des droits donnent 404. Pour invalid_file, contrôlez les styles, les tableaux et les chemins du livre. Pour document_review, relisez une copie vérifiée par restore_version ou renvoyez la pièce depuis le brouillon.",
    markdownFiles:
      "Pour un fichier Markdown importé, vérifiez md dans ingestion/capabilities comme contributeur. Dans upload_document, réglez SOURCE_FORMAT=md, SOURCE_FILE sur le chemin de support.md créé par python -m tests.corpus et PREVIEW_ONLY=true. Après publication, utilisez le PASSAGE_ID du passage 6 de preview_document dans get_citation et cited_section. Vérifiez anchor.block=6 sous Atlas France puis Escalade et anchor.lines avec start=11 et end=11. Les lignes commencent à 1 et les bornes sont inclusives. Les rôles quote et code distinguent citation et code littéral. Passez l’identifiant du passage 16 à cited_row. Dans items[target].cell, vérifiez address=B2, value=12 heures et lines.start=30. download est refusé avec 404 en aperçu seul. Un HTML non géré entraîne invalid_file. Envoyez une copie statique vérifiée. Pour document_review, relisez l’original avec restore_version ou renvoyez la pièce depuis le brouillon de l’article.",
    plainText:
      "Pour un texte brut, vérifiez le format txt dans ingestion/capabilities comme contributeur. Dans upload_document, réglez SOURCE_FORMAT=txt, SOURCE_FILE sur le chemin de support.txt produit par python -m tests.corpus et PREVIEW_ONLY=true. Après publication, utilisez le PASSAGE_ID du sixième passage de preview_document avec get_citation et cited_section. Vérifiez anchor.block=6, anchor.heading=5 et les bornes inclusives 11 et 11 dans anchor.lines. Les lignes commencent à 1. Un paragraphe sans titre a heading=0 et path vide. start et end délimitent le surlignage en points de code Unicode dans le bloc normalisé, à partir de 0 et fin exclue. download répond 404 en aperçu seul. Après suppression, cited_section répond 404. Pour invalid_file, vérifiez l’encodage du texte et exportez en UTF-8.",
    latex:
      "Pour un document LaTeX autonome, interrogez ingestion/capabilities comme contributeur. Dans upload_document, réglez SOURCE_FORMAT=tex ou latex, SOURCE_FILE sur le chemin du fichier support.tex de python -m tests.corpus et PREVIEW_ONLY=true. Après publication, vérifiez le sixième passage de preview_document. Passez son PASSAGE_ID à get_citation puis à cited_section. Vérifiez anchor.block=6 et anchor.lines avec kind=lines, start=13 et end=14. Les lignes du bloc sont inclusives à partir de 1. Les bornes start et end de la réponse comptent les points de code Unicode du passage dans le bloc normalisé, à partir de 0 et fin exclue. items peut contenir quatre voisins de chaque côté sous le même titre. download renvoie 404 en aperçu seul. Après suppression, cited_section renvoie 404. Pour invalid_file, corrigez les commandes non gérées ou envoyez un PDF vérifié. Pour parser_limit, séparez les chapitres en documents complets.",
    visio:
      'Pour Visio, vérifiez ingestion/capabilities comme contributeur. Dans upload_document, définissez SOURCE_FORMAT=vsdx et SOURCE_FILE avec le chemin du fichier support.vsdx produit par python -m tests.corpus. Attendez la publication puis vérifiez les passages 3 et 6 de preview_document. Pour le second, passez PASSAGE_ID à get_citation et vérifiez page=2, location.kind=region, diagram=true et shape="5". Avec VERSION=1 et POSITION=6, show_region renvoie la page en PNG. Les coordonnées left, top, right, bottom sont rapportées à la page depuis le coin supérieur gauche. En aperçu seul, un lecteur reçoit 404 pour le fichier et la zone. Après suppression, la citation renvoie aussi 404. Au-delà de 8 Mio ou de 64 pages, divisez le fichier. En cas de référence ambiguë (invalid_file), vérifiez les calques et exportez les pages utiles en PDF.',
    drawio:
      "Pour Draw.io, consultez ingestion/capabilities comme contributeur, puis utilisez upload_document avec SOURCE_FORMAT=drawio et SOURCE_FILE pointant vers support.drawio créé par python -m tests.corpus. Attendez la publication. Dans preview_document, les passages 4 et 8 ont le même location.shape=response mais des valeurs différentes. Vérifiez la citation du passage 8 avec PASSAGE_ID, page=2 et location.diagram=true. Avec VERSION=1 et POSITION=8, show_region cadre le délai français sur la page 2. Original et zone sont réservés en aperçu seul (404 pour les lecteurs). Après suppression, get_citation et show_region renvoient 404. Pour une page compressée, utilisez le fichier .drawio entier sans décoder ses données. Au-delà de 64 pages ou de 8 Mio de données encodées après décompression, le traitement échoue avec parser_limit. Un graphe incohérent renvoie invalid_file. Vérifiez les références des formes ou exportez les pages en PDF.",
    diagram:
      "Vérifiez la disponibilité de svg dans les capacités d’ingestion. Comme contributeur, exécutez python -m tests.corpus sur une instance de test. Utilisez upload_document avec SOURCE_FORMAT=svg et SOURCE_FILE pointant vers support.svg dans le dossier du corpus. Limite de 8 Mio. Attendez la publication puis lisez preview_document. Pour le passage 5, get_citation avec PASSAGE_ID donne page=1, location.kind=region, diagram=true et shape=fr-escalation. Le champ shape est facultatif. Les bords left, top, right, bottom sont des fractions de la page comptées depuis le coin supérieur gauche. Avec VERSION=1 et POSITION=5, show_region renvoie la page PNG statique avec son cadre. L’aperçu seul masque cette image et l’original aux lecteurs (404). Après suppression, la citation et l’image renvoient 404. Pour une version privée d’un document lisible, un lecteur sans autorisation reçoit 403 sur la zone. Les scripts et ressources externes entraînent un refus à l’analyse. Exportez le schéma en PDF si la représentation est incompatible.",
    pdfScan:
      "Activez la validation des scans. Comme contributeur, exécutez upload_document avec SOURCE_FORMAT=pdf et SOURCE_FILE pointant vers scan-tables.pdf de python -m tests.corpus. Ce chemin local est lu par la commande cURL. Retirez SOURCE_FILE et SOURCE_FORMAT après l’envoi. Attendez review. Avec VERSION=1 et PASSAGE_OFFSET=40, appelez read_review. Pour le passage 44, vérifiez page=2 et location.grid avec table=2, row=2, column=2 et address=B2. Contrôlez les chiffres, les alertes et show_region avec POSITION=44. Après vérification des autres passages, envoyez submit_review avec REVIEW_ACTION=approve et REVIEW_REVISION égal à revision. Attendez ready. Retrouvez le passage dans preview_document, affectez son id à PASSAGE_ID et vérifiez location.region.grid dans get_citation et la ligne A2:C2 dans cited_row. Retirez PASSAGE_OFFSET. Seuls les lecteurs de la version active voient cette ligne. Une révocation doit donner 404.",
    pdfFields:
      "Sur l’instance de test, python -m tests.corpus prépare fields.pdf. Comme contributeur, appelez upload_document avec SOURCE_FORMAT=pdf et SOURCE_BASE64 puis attendez ready. Comme lecteur autorisé, trouvez 15 minutes dans preview_document. Pour get_citation, placez l’identifiant du passage dans PASSAGE_ID. Vérifiez page=2, location.page_label=S-02, location.kind=region et location.field. Les champs type, label et value indiquent le type, le libellé imprimé et la valeur. type vaut text, choice, checkbox ou radio. Pour les deux derniers, checked est un booléen et value vaut ☑ ou ☐. Pour show_region, utilisez la position du passage dans POSITION, DOCUMENT_ID et VERSION=1. Attendez 404 sur l’image en aperçu seul et sur les deux lectures après suppression ou retrait des droits. L’absence de field ne permet pas de déduire une valeur vide ou un refus.",
    pdfTables:
      'Sur l’instance de test, python -m tests.corpus produit tables.pdf. Un contributeur appelle upload_document avec SOURCE_FORMAT=pdf et SOURCE_BASE64 puis attend ready. Pour un lecteur habilité, appelez preview_document avec PASSAGE_OFFSET=40 et repérez 149 € HT. Avec son id dans PASSAGE_ID, get_citation donne page=2, location.kind=cell, table="2", address=B2. Lisez region.page_label=T-04 et les coordonnées dans location.region. Avec DOCUMENT_ID, VERSION=1 et sa position dans POSITION, show_region renvoie le PNG si le téléchargement est permis. cited_row renvoie page=2 et range=A2:C2, dans la même version, page, pièce et table. La page est facultative hors PDF. Retirez PASSAGE_OFFSET après l’essai. Après suppression, attendez 404 sur les trois lectures.',
    pdfColumns:
      "Sur une instance de test, python -m tests.corpus prépare columns.pdf. Comme contributeur, appelez upload_document avec SOURCE_FORMAT=pdf et SOURCE_BASE64, puis attendez ready. Dans preview_document, repérez INC-0427. Avec son id dans PASSAGE_ID, get_citation renvoie page=2, location.kind=region, page_label=A-12 et column=2. Ces deux derniers champs facultatifs servent à l’affichage. Le libellé du PDF peut se répéter. Utilisez toujours la page physique, à partir de 1. Les coordonnées de la zone sont relatives à la page affichée, depuis le coin supérieur gauche. Pour show_region, utilisez la position du passage dans POSITION, DOCUMENT_ID et VERSION=1. Un lecteur autorisé obtient le PNG encadré, sauf en aperçu seul. Une suppression ou une perte d’accès renvoie 404.",
    wordSection:
      "Sur l’instance de test, python -m tests.corpus produit support.docx, support.odt, support.rtf, support.doc et support.pages. Un contributeur envoie chaque fichier via upload_document, avec SOURCE_FORMAT=docx, odt, rtf, doc ou pages et SOURCE_BASE64. Attendez l’état ready. Pour un lecteur habilité, exportez PASSAGE_ID depuis le sixième élément de preview_document ou une citation de cette version. Appelez cited_section. Vérifiez anchor.block=6, heading=5 et path=[« Atlas France », « Escalade »]. Les éléments de items regroupent les paragraphes sous ce titre, au plus quatre voisins de chaque côté, sans les cellules. Isolez [start,end[ en points de code Unicode dans le texte dont block vaut 6. Contrôlez les 15 minutes et la note INC-0427. Sur une cellule, utilisez cited_row. Hors audience, après retrait ou sans ancre de section, attendez 404. Pour une ancienne version en document_review, relisez l’original avec restore_version si vous avez les droits de modification ou ouvrez le brouillon de l’article pour en revoir les pièces.",
    wordPictures:
      "Avec la validation des scans active, envoyez capture.docx, capture.odt, capture.rtf, capture.doc ou capture.pages via upload_document, avec SOURCE_FORMAT=docx, odt, rtf, doc ou pages et SOURCE_BASE64. Sur la version en revue, version_pages renvoie trois parties. Utilisez number pour les ordonner. Les parties 1 et 3 sont natives. read_review donne image_pages=[2]. Relire 1 ou 3 renvoie 422. Au passage 3, vérifiez page=2, section=Support Atlas et location.illustration=1. Les coordonnées désignent la zone visible recadrée. Utilisez POSITION=3 dans show_region avant submit_review. Après publication, vérifiez le même repère dans get_citation. Avec PREVIEW_ONLY=true, show_region et download renvoient alors 404. Pour logical_parts=true, les valeurs de page et excluded_pages désignent des parties du document. La confirmation partielle exige les numéros exacts des parties omises.",
    slidePictures:
      "Avec la validation des scans active, envoyez capture.pptx, capture.odp, capture.ppt ou capture.key via upload_document, avec SOURCE_FORMAT=pptx, odp, ppt ou key et SOURCE_BASE64. Sur la version en revue, version_pages renvoie mixed pour la première diapositive. read_review donne image_pages=[1], les seules diapositives éligibles à une comparaison OCR. Les diapositives 2 et 3 sont refusées en 422 pour cette opération. Au passage 2, vérifiez page=1, location.kind=region, slide=1 et block=2. Les coordonnées sont normalisées par rapport à la diapositive. Utilisez POSITION=2 dans show_region. Après approbation, vérifiez la même référence dans get_citation. Avec PREVIEW_ONLY=true, show_region et download renvoient alors 404. Pour une présentation déjà publiée sans ces mesures, envoyez une nouvelle version.",
    slideTable:
      "Avec python -m tests.corpus, préparez rates.pptx, rates.odp, rates.ppt et rates.key. Pour PowerPoint binaire ou Keynote, choisissez SOURCE_FORMAT=ppt ou SOURCE_FORMAT=key. Utilisez PREVIEW_ONLY=true pour envoyer preview_only=true si le fichier contient des notes privées. Dans ce cas, download renvoie 404. Retirez PREVIEW_ONLY pour le prochain fichier. Envoyez chaque fichier via upload_document, avec SOURCE_FORMAT et SOURCE_BASE64, puis attendez ready. Dans preview_document, sélectionnez la cellule B2 du bloc 3 sur la diapositive 3. Utilisez son id dans PASSAGE_ID pour cited_row. Pour rates.key, prenez B2 du bloc 2 de la diapositive 2. Vérifiez slide=2 et block=2 pour Keynote, slide=3 et block=3 pour les autres fichiers. Tous les exemples donnent range=A2:C2 et 149 € HT. block est compté à partir de 1 et peut manquer sur une diapositive simple ou ancienne. Le bloc ne désigne jamais une autre pièce jointe. Pour presentation_review sur un fichier ODP ou PPTX retiré, un contributeur peut appeler restore_version avec expected_latest. Un conflit 409 impose de relire la fiche. Pour presentation_reupload ou une pièce sans original, renvoyez les octets.",
    numbersWorkbook:
      "Pour contrôler Numbers, utilisez prices.numbers du même corpus, SOURCE_FORMAT=numbers et SOURCE_BASE64. Après indexation, fixez PASSAGE_OFFSET=20 et cherchez dans preview_document la cellule D12 de Tarifs 2026 où location.table vaut France. Avec son id dans PASSAGE_ID, vérifiez que cited_row renvoie table égal à France et une plage A12:F12 contenant 149 €. Le champ optionnel table distingue deux cellules de même adresse dans la même feuille, y compris dans les exemples d’erreur. Une source devenue inaccessible renvoie 404.",
    binaryWorkbook:
      "Pour reproduire le contrôle XLSB, générez prices.xlsb avec python -m tests.corpus sur l’instance de test. Utilisez upload_document avec SOURCE_FORMAT=xlsb et les octets en base64 dans SOURCE_BASE64. Contrôlez latest.details.format et suivez le traitement du 202 jusqu’à ready. Pour la page suivante de preview_document, fixez PASSAGE_OFFSET=20. Relevez l’id de D12 sur Tarifs 2026 dans PASSAGE_ID et appelez cited_row. Le prix enregistré est 149 € HT. La colonne C masquée manque volontairement. En cas de chiffrement (encrypted) ou de composant refusé (invalid_file), demandez un export XLSX des seules valeurs autorisées.",
    cellIssues:
      "Avec les droits de contribution sur la version, appelez version_diagnostic. Si quality.cell_issues est présent, missing compte les formules sans résultat lisible et errors les erreurs enregistrées. Les 20 premiers exemples indiquent sheet, address, reason et, pour une pièce jointe, attachment_id à rapprocher de cell_issue_files. Après unresolved_cells, remplacez le fichier par une copie corrigée. Un refus 404 peut indiquer un retrait des droits.",
    capabilities:
      "Avant de sélectionner un fichier, demandez GET ingestion/capabilities avec un compte contributeur actif (sans corps ni filtre). La réponse 200 contient le registre complet de cette organisation. Cherchez l’extension dans formats[].rule.extensions, vérifiez available, reason et ocr puis comparez la taille à direct_mib pour un envoi direct ou file_mib pour un élément de lot. Les limites cumulées de limits s’appliquent aussi. Vérifiez ocr_languages et ocr_page_limit pour les scans. Sans OCR, un PDF peut rester disponible pour le texte intégré. Les champs included, excluded et citation décrivent les limites de lecture en fr et en. Les exclusions ne masquent rien dans le fichier original. Le type MIME est indicatif, le serveur valide les octets. Une extension refusée à macros donne 422 macros_refused. Pour une archive, cherchez l’extension complète dans archive_rules, lisez reader, max_ratio, included, excluded et citation puis utilisez la route d’archive dédiée. Un article se crée depuis un brouillon.",
    formats:
      "Pour POST documents et POST versions, indiquez format en minuscules parmi " +
      extensions +
      ". Envoyez les textes en UTF-8, ou en UTF-16 ou UTF-32 avec marque d’ordre des octets. Utilisez des colonnes régulières en CSV (virgule ou point-virgule) ou TSV (tabulation). Les tableurs utilisent les valeurs enregistrées, sans exécuter les formules. Pour tester un petit classeur Excel 97–2003, définissez XLS_BASE64 avant le cURL de création. Exécutez ensuite unset XLS_BASE64. La variable a priorité sur IMAGE_BASE64. Après indexation, vérifiez location.value dans GET passages. Pour les formats usuels de XLS et XLSX, un taux peut donner 15 % et une date 2028-02-29. Les styles complexes nécessitent une comparaison avec l’original. Pour MSG et EML, vérifiez le corps, la provenance de chaque pièce lisible et les exclusions. Les champs et objets du RTF sont ignorés. Les livres EPUB doivent contenir des chapitres XHTML sans chiffrement. Les renvois DITA sont résolus à la lecture dans le lot d’origine, après contrôle des droits. Aucune ressource externe n’est chargée. Pour un petit exemple fictif, définissez SOURCE_FORMAT et SOURCE_BASE64 avant le cURL de création. Ces deux variables sont prioritaires. Consultez section et body dans GET passages après publication, puis exécutez unset SOURCE_FORMAT SOURCE_BASE64. Un conteneur incohérent peut être refusé immédiatement avec 422 ou, après acceptation, par latest.error. Vérifiez invalid_file, encrypted, no_text et parser_limit avant de remplacer ou fractionner le fichier.",
    row: "Pour une cellule, GET citations/$PASSAGE_ID/row vérifie la lecture de la publication active. Sans offset, la page contient le passage cité. offset vaut de 0 à 1200, limit de 1 à 20 (5 par défaut). Le statut 200 renvoie sheet, row, range, target, total, offset et items. target donne la position du passage dans la ligne à partir de zéro. total compte les segments visibles. Chaque élément contient passage_id, cell, segment (à partir de 1) et segments. Entre les bornes de range, des adresses peuvent manquer. Comparez les identifiants de passage en cas de cellule longue. La consultation n’envoie rien au modèle. Une cellule inaccessible, un autre type de passage ou un tableau ambigu donne 404. Vérifiez les paramètres en cas de 422. Au-delà de 90 lectures par minute et par compte, attendez après un 429.",
    locations:
      "Les passages de search, de la consultation, de la comparaison et des citations conservent page, section et body. Le champ location est facultatif. Pour kind=cell, contrôlez sheet, address, label, heading et value. Dans les exemples cURL et Python, B2 contient 15 minutes. Pour kind=slide, number suit l’ordre de la présentation. Pour kind=lines, start et end délimitent les lignes incluses. Tous les repères commencent à 1. Une référence retirée renvoie 404, même si vous connaissez son UUID.",
    public: "Accès public",
    parameters: "Paramètres et corps",
    clear: "Effacer la recherche",
    noResults: "Aucune rubrique trouvée.",
    errorLink: "Consulter les codes d’erreur",
    groups: {
      accept: "Premiers pas",
      scope: "Choisir un périmètre",
      answer: "Poser une question",
      upload: "Gérer les documents",
      "capture-policy": "Contrôler le texte reconnu",
      "file-formats": "Vérifier une source structurée",
      "probe-create": "Tester la recherche",
      "import-start": "Importer en nombre",
      "article-create": "Rédiger un article",
      "review-plan": "Planifier les révisions",
      folders: "Organiser la bibliothèque",
      "folder-scope": "Restreindre et transférer l’accès",
      compare: "Gérer les versions",
      organization: "Administrer l’organisation",
      abstention: "Résoudre un problème",
    },
    resources:
      "Publier exige l’appartenance à l’audience et sa délégation, sauf administration des documents communs. Omettez team_id et branch_id pour l’organisation, utilisez un seul identifiant pour une publication restreinte. Les mêmes champs définissent Global, Branche ou Équipe en recherche. Un changement de périmètre impose une nouvelle conversation. Sans réponse, abstained vaut true. Les repères [1] et suivants correspondent à citations[0] et suivants. Utilisez PASSAGE_ID pour la citation, DOCUMENT_ID et VERSION pour le fichier, CONVERSATION_ID pour reprendre le fil.",
    recovery:
      "Sur une route privée, 401 unauthorized exige une nouvelle session. En cas de 403 csrf, appelez GET /api/v1/session pour retrouver le jeton associé au cookie actif. Après 403 forbidden, vérifiez le rôle requis avant toute nouvelle tentative. Vérifiez l’organisation active et les équipes avec GET /api/v1/organizations/{org_id}/access, puis relisez la conversation et sa citation. Après un changement d’équipe, remplacez les anciens choix par ceux de la réponse 200. Une session passée dans une autre organisation reçoit 404 sur la précédente. Une réponse 404 not_found ne précise pas si la source existe. Effacez les aperçus locaux et évitez tout élargissement automatique du périmètre. En cas de conflit reindex_required, contactez l’opérateur.",
    async:
      "Envoyez un fichier en base64 par requête (8 Mio maximum). Après 202, lisez latest.details.state ou à défaut latest.state toutes les deux secondes pendant 60 secondes maximum. pending et indexing indiquent le travail en cours. review attend une décision, arrêtez la boucle. ready publie la version. failed conserve la précédente et expose latest.error. Corrigez un fichier invalide par remplacement et réessayez un échec temporaire. Supprimer retire immédiatement les accès. La purge physique est asynchrone.",
    signed: "Compte connecté",
    previous: "Précédent",
    next: "Suivant",
    application: "Application",
    result: "Résultat attendu",
    fix: "En cas de difficulté",
    zoom: "Agrandir",
    status: "État du service",
    setup: "Utiliser l’API",
    answer: "Réponse",
    errors: "Erreurs possibles",
    toc: "Sommaire",
    find: "Recherchez un code HTTP, un paramètre ou une route. Combinez le nom d’un champ et la fin de la route pour cibler une opération. Un champ facultatif peut être omis. Seuls les types qui incluent null acceptent explicitement cette valeur.",
    instructions:
      "Avec Bash, jq et cURL 7.82 ou ultérieur, préparez un répertoire privé et des valeurs fictives. Utilisez un compte de test existant. Les exemples d’écriture modifient réellement les données de l’instance ciblée.",
    compatibility:
      "Clients V1. La version 1.3 conserve les chemins /api/v1 et les requêtes de la version 1.2. Les documents ordinaires sans classement et les conversations sans restriction supplémentaire conservent leurs champs d’origine. Lorsque les valeurs manquent, lisez tags comme une liste vide, folder_id et document_ids comme null, article, archived et include_subfolders comme false. Pour lire le format et l’état réels, utilisez version.details ?? version dans la liste des versions et latest.details ?? latest dans le document. Une revue est en attente (pending) en V1 et porte details.state=review. Le filtre state utilise l’état réel. Par défaut, GET versions/{version}/file restitue les quatre formats V1 à l’identique (pdf, docx, md, txt). Pour les autres, format vaut txt et le téléchargement contient les passages publiés en UTF-8. Ajoutez ?original=true pour demander le fichier source. size décrit l’original, Content-Length le transfert. Une version indisponible ou en aperçu seul renvoie 404 dans les deux cas. Conservez chaque restriction renvoyée avec la conversation. Si votre client ne la comprend pas, interrompez la reprise du fil.",
    auth: "Exécutez « Ouvrir une session de 12 h », puis extrayez les variables ci-dessous. Après connexion, acceptation d’une invitation ou changement de mot de passe, conservez ensemble le cookie et la nouvelle valeur de csrf. Envoyez les deux pour chaque écriture privée, avec csrf dans l’en-tête X-CSRF-Token.",
    params:
      "Exportez les variables indiquées dans chaque commande. Les identifiants sont des UUID renvoyés par le serveur. ORG_ID doit correspondre à la sélection active, sauf pour la sélection et les opérations de plateforme. KIND vaut branches ou teams. Pour une branche racine, omettez PARENT_ID. Récupérez CONFIRMATION depuis .confirmation après la prévisualisation. TOKEN provient d’une invitation et ne doit pas être journalisé.",
    settings:
      "Dans .providers de GET generation ou embeddings, choisissez PROVIDER et MODEL pour PURPOSE (generation ou embedding). PUT providers/{purpose} ajoute la connexion sans modifier le modèle actif. Le champ connected ne contient que des noms. PUT generation accepte un fournisseur connecté sans renvoyer sa clé. Utilisez une clé factice uniquement sur une instance isolée. Pour la remplacer, modifiez DEMO_KEY puis répétez la même commande. Pour la retirer, utilisez la suppression dédiée. Après enregistrement, POST generation/models sans corps renvoie le fournisseur et les modèles approuvés visibles avec cette clé. Une liste vide conserve votre réglage. Le test exige une clé valide pour cet usage. Aucun document n’est transmis. POST test et models sous generation ou providers/{purpose} exigent une session active du responsable. En cas de rotation, de retrait ou de changement du modèle actif pendant son contrôle, 409 provider_changed écarte le résultat. Relisez les réglages avant de répéter le test potentiellement facturé. Une session fermée en cours de contrôle donne 404. PUT embeddings accepte deux valeurs null pour revenir au modèle de plateforme. Si indexed est vrai, confirmer explicitement avec reindex=true. Suivre job avec GET embeddings. Les états pending et indexing suspendent les imports. Après la bascule, job vaut null. En cas de failed, lire error puis corriger et relancer, ou effacer le travail avec DELETE embeddings/job. Un conflit index_busy exige d’attendre la fin de l’indexation.",
    lists:
      "Documents, versions et conversations acceptent offset (0) et limit (25 par défaut, 100 maximum). Filtrez les documents par title, state, branch_id ou team_id. Les passages sont paginés par 20 avec offset. La recherche hybride renvoie jusqu’à huit passages. Une conversation renvoie les 100 derniers échanges encore autorisés.",
    fail: "Les erreurs renvoient un champ code et un identifiant X-Request-ID. 400 invitation invalide, 401 session ou identifiants, 403 droits ou CSRF, 404 ressource indisponible, 409 conflit, 413 taille, 422 données, 424 refus du fournisseur (key_refused, listing_denied, generation_denied, provider_region, model_unavailable, provider_quota ou provider_limit), 429 fréquence, 502 fournisseur, 503 service. La santé répond par status.",
    articleExample: {
      title: "Python · Publier deux révisions d’un article",
      run: "Préparer deux saisies",
      setup:
        "Depuis la racine du dépôt, après make install, lancez la commande avec Docker Compose. La pile jetable exécute python -m examples.article avec BASE_URL, EMAIL et PASSWORD de son opérateur fictif. Elle vérifie le contrat et prépare une équipe API, un auteur et un lecteur sans droit de contribution.",
      resolve: "Résoudre un conflit sans écraser",
      conflict:
        "Deux onglets partent de la même révision. Le premier ajoute le délai de 15 minutes. Le second reçoit 409 draft_conflict. Le script appelle compare_draft, relit la révision courante et conserve les deux paragraphes avant de renvoyer save_draft. Pour des textes réels, présentez les deux modifications à l’auteur avant de choisir.",
      verify: "Vérifier la publication et les droits",
      publication:
        "Le lecteur obtient 15 minutes pendant que le brouillon privé indique 5 minutes. Chaque publication renvoie 202. Le script suit Location toutes les deux secondes pendant 60 secondes au plus. Une fois la version 2 prête, vérifiez les 5 minutes, l’ancre Astreinte et le passage modifié avec compare_versions. L’ancienne citation devient inaccessible.",
      retry:
        "Sur 409, relisez la révision avant de soumettre. Sur échec d’indexation, vérifiez le diagnostic et la dernière version publiée. Une fois le lecteur retiré de l’équipe, ses accès directs à l’article et à la citation renvoient 404 sans fermer sa session.",
    },
    transferExample: {
      title: "Python · Du dépôt interrompu à la citation",
      run: "Lancer sur une instance jetable",
      setup:
        "Depuis la racine du dépôt, après make install, utilisez Docker Compose et la commande ci-dessous. Elle crée des comptes fictifs, un dossier Procédures dans l’équipe API et un lot de deux fichiers. Le responsable demande la relecture des scans. L’OCR est local. Les modèles de test sont déterministes.",
      resume: "Retrouver les parties reçues",
      receipt:
        "Le contributeur se déconnecte après la première partie de Notice.png. Après reconnexion, read_upload donne received=[1] et missing=[2]. Le script envoie uniquement la deuxième partie, puis Prices.xlsx. Il vérifie les empreintes SHA-256, simule les deux créations et répète commit_import avec le même Idempotency-Key.",
      verify: "Contrôler deux sources",
      source:
        "Le script consulte Location toutes les deux secondes pendant 60 secondes au plus par attente. Le rapport passe de review à published après correction et approbation. Vérifiez la zone de la page 1, le délai de 15 minutes et la cellule D12 de Tarifs 2026 à 149 € HT. Un lecteur extérieur à l’équipe reçoit 404 sur le rapport et les preuves.",
      retry:
        "Pour rejouer examples/transfer.py sur la même pile avant son arrêt, utilisez python -m examples.transfer avec BASE_URL, EMAIL et PASSWORD de son opérateur de test. Chaque exécution crée une nouvelle organisation. Sur 409, relisez la révision. Sur 422, vérifiez la partie et son empreinte. Si le délai est dépassé, consultez le rapport et l’état du traitement.",
    },
    python:
      "Le parcours Python crée une organisation et une équipe fictives, importe, attend l’indexation, interroge le modèle et ouvre le fichier cité. Il vérifie aussi le refus du responsable non membre. make test prépare l’instance jetable et exécute ce parcours. Pour le rejouer sur celle-ci avec EMAIL et PASSWORD de son opérateur, utilisez",
  },
  en: {
    diagnostics: [
      "If a rebuild or check stalls, read GET embeddings or GET search-checks again in the same session. A late result cannot publish an index or rank. Work is eligible for recovery after 90 seconds without renewal. Wait for a terminal state before retrying. Check the active model and rank on the published version.",
      "GET ingestion requires a session in the organization. The server limits totals and rows to active, editable documents. Use title, branch_id or team_id, folder_id with recursive=true and document_ids repeated per file, then offset and limit (default 25, maximum 100). view accepts all, processing, failed, ready, review or delayed. total and items follow this filter. Per-status counts cover the selection before view and use the latest version of each document. delayed is included in processing.",
      "GET documents/{document_id}/versions/{version}/diagnostic returns state, phase, error, runs and timings_ms. Missing measurements are null. quality counts passages, characters and locations. window_count counts vectors produced at import and reused_count counts passages without recomputation. Both operations exclude personal batch details. A direct request without contribution rights or for an invisible version returns 404. An inconsistent selection returns 422.",
      "extraction_saved reports a private result less than 24 hours old. The server verifies the file, settings and integrity before resuming. extraction_reused indicates the current attempt used that result. Neither flag grants access to the text or the lease.",
      "embedding is null when no computation plan is known. planned counts inputs after deducting reuse of published passages. completed and resumed separate results validated in this attempt from those recovered from an earlier one. saved counts the subset still available and returns to zero after publication. input_bytes and tokens count only newly validated computations, including overlaps. tokens is null without the exact tokenizer.",
      "GET documents/{document_id}/versions/{version}/pages requires active contribution rights on the PDF or image (PNG, JPG, JPEG, TIF, TIFF, BMP, WebP, GIF, HEIC or HEIF). With no body, offset from 0 and limit from 1 to 100 (default 25), HTTP 200 returns total (null until the first page or without historical records), processed and attention across the version. Items requiring review come first, sorted by page number within each group. Poll every two seconds during processing and start again at 0 when it finishes. Out of scope, unsupported format or unavailable version 404, missing session 401, invalid pagination 422.",
      "With the files generated by python -m tests.corpus and scans validation, set SOURCE_FORMAT=gif for shift.gif or heic and heif for notice.heic and notice.heif. Set SOURCE_BASE64 before upload_document. After 202, set DOCUMENT_ID from id and poll latest.details.state in get_document until review with a deadline. For GIF, version_pages should report three frames with a blank second frame. In read_review, select the passage on GIF page 3 or photo page 1. Set POSITION to its position for show_region. After checking and calling submit_review, verify the same region. With PREVIEW_ONLY=true, show_region and download return 404 after publication. Unset the variables before the next upload.",
      "Each GIF frame counts once, including brief frames. The configured page limit and the 96 million combined pixel limit apply to the entire file. Reduce the file for parser_limit. Animated PNG and WebP are rejected. HEIC and HEIF accept one HEVC photo. For image_sequence, export frames separately. For dependency_missing, check installed readers.",
      "status is native, ocr, mixed, blank, disabled, unreadable or failed. On each item, languages gives the requested languages and automatic_language indicates automatic selection (null without OCR or when the historic policy is unknown). recognized_languages lists distinct selections retained across regions and may be empty. For automatic selection, location.ocr_languages connects a reading to its passage. Check scanned, passages, characters, elapsed_ms and reused. reading_rotation gives the rotation applied for reading in degrees if all recognized regions share it, otherwise null. TIFF page numbers include blank images and can differ from passage positions. confidence_min is null without a measurement. Check low_confidence, disabled, unreadable and failed readings. layer_warning is hidden for invisible text, incoherent for a suspect native reading, null when no anomaly was detected. These pages count towards attention and require review even above the OCR threshold. The report describes the initial extraction and contains no passage text. Reaching the total does not guarantee publication.",
      "has_blocks indicates tracked blocks. For a ready version, GET documents/{document_id}/versions/{version}/blocks requires active contribution rights, including for a still-visible earlier version. offset starts at 0, limit defaults to 10 and cannot exceed 20. legacy identifies an earlier version without tracked blocks. A pending, withdrawn or inaccessible version returns 404. Invalid parameters return 422.",
      "Each block includes text, normalized, transformations, method, kind and parts. For each part, start inclusive and end exclusive are zero-based Unicode code point offsets in normalized. A cell retains its own value. body may add headings and a row label. sha256 covers the UTF-8 bytes of body. windows counts passage vectors. Authorized searches and citations return the same origin.block_id, method and offsets without other blocks.",
      "Set VERSION to number. For approval, open GET review for this version. When returning to the list, check the current status before resuming a correction. After addressing an incident, POST retry?expected_latest=$VERSION returns 202. This parameter remains optional for legacy clients. On 409 version_conflict or not_failed, fetch the document again. On 409 integrity_failed, replace the original. Automatic retries wait five then ten seconds.",
    ],
    maintenance: [
      "For schedule_maintenance (PUT) and expire_document (POST), export a new UUID as IDEMPOTENCY_KEY for each decision. After a connection loss, resend the same target, revision and fields with that optional key. PUT returns 200 and ok=true even after reindexing. Read the details again for current values. POST returns the expired details without changing the retirement time, or 409 policy_conflict if the item is back in use. A different request with the same key returns 409 conflict. You must still have contribution rights for that audience. Replay is scoped to the same account, organization and operation. Expect 404 after transfer, deletion or loss of access. For a new decision read the revision again and use a fresh key.",
      "Before confirm_review, export a fresh UUID as IDEMPOTENCY_KEY. An identical request using the same key returns 200 and current details without changing the review timestamp. Check reviewed_version and reviewed_at. You still need permission to confirm the same publication. Lost access or a withdrawn version returns 404. A changed date, revision or target returns 409 conflict. The optional key is scoped to the account, organization and this operation.",
      "Only contributors to the audience can read maintenance details, separate from the document. GET maintenance filters by title and view (all, mine, due, expired or unassigned for items without an assignment) before pagination. Archived items stay out of the list unless expired. GET documents/{document_id}/maintenance returns steward, reassignment_needed, published, reviewed_version, due, expired and can_confirm. GET maintenance/contributors under a document takes name and returns only id and name for eligible contributors. Both lists accept offset from 0 and limit from 1 to 100, default 25, and return items and total.",
      "Use DOCUMENT_ID and read fresh details before each change. Export POLICY_REVISION from .revision and USER_ID from the chosen contributor. PUT replaces steward_id, review_at and expires_at. Use null to clear a date or assignment. Supply ISO 8601 timestamps with a time zone such as 2032-03-01T10:00:00Z. Reviews can be overdue. Expiry must be in the future and after the review. POST confirm requires can_confirm, revision and expected_version (export VERSION from .published). The assigned owner or, if unassigned, a contributor can confirm the review. Set the next review_at to a future time or null.",
      "POST expire with revision immediately hides the source, citations and related answers. For explicit renewal, export RENEW=true before PUT and unset it afterwards. Answers reappear if all dependencies are still accessible. An incompatible index requires a new publication. Check latest.state and then published. An archive stays archived. To permanently remove expired content, use DELETE documents/{document_id}?expired_revision=$POLICY_REVISION after checking the details.",
      "On 409 policy_conflict, read the current version and dates again. For 403 steward_required check the assignment, for 404 check the audience, and for 422 invalid_deadline fix the dates. Renewal can return 409 index_busy or storage_limit and 503 embedding_missing or integrity_failed. Wait for reindexing or resolve the underlying issue before trying again. An interrupted version marked content_expired can be retried after renewal. Per account per minute, allow at most 60 schedule updates and 30 renewals shared with uploads.",
    ],
    articles: [
      "On a saved draft, set DRAFT_ID and REVISION from id and revision. The author calls GET reviewers with revision. Optional filters are name, offset from 0 and limit from 1 to 100 (default 20). The items and total include only other available contributors to this audience. Export REVIEWER_ID from the selected member. POST reviews accepts reviewer_id and revision, requires a UUID Idempotency-Key and returns the request (201). Set REVIEW_ID from id. Limit of 20 people per draft. A new key for someone already invited gives 409 discussion_conflict.",
      "The author reserves a required file with declare_attachment on the saved REVISION. Export the path to Atlas.txt as ATTACHMENT_FILE, its byte count as ATTACHMENT_SIZE and its lowercase hexadecimal SHA-256 as ATTACHMENT_SHA256. Set ALLOW_DOWNLOAD=true only after checking the original. Text only is the default. Use a fresh IDEMPOTENCY_KEY UUID per declaration and per approval. Keep it and repeat the same request after a connection loss. After 201, export id as ATTACHMENT_ID and revision as REVISION. Adding and removing a file increments this revision and closes reviews.",
      "Send the same file bytes with upload_attachment. PUT expects application/octet-stream and Content-Length without compression. Follow the Location returned with 202 using GET attachment_status with a deadline. Resend the same bytes after waiting or failed. The pending and checking states indicate processing. For review, read the text and call approve_attachment. All files must be ready before requesting a review, copying or publishing. Use remove_attachment to remove a mistake and take the new revision. Maximum 12 files, 8 MiB combined, subject to quota. Oversized files return 413. Invalid digests and unsupported formats return 422. A stale revision, duplicate name or incomplete attachment returns 409.",
      "If a passage includes origin.attachment, use id for the file, filename for display and position for its one-based passage number inside that file. Keep the citation’s document_id and version. To read just that passage with preview_attachment, append ?document_id=$DOCUMENT_ID&version=$VERSION&offset=$((POSITION - 1))&limit=1. Check the position and text against the citation before moving focus. If downloadable is false, download and region zoom return 404. For contributors, version_blocks repeats the location in parts[].attachment.",
      "For preview_attachment and download_attachment, provide exactly one context. Use draft_id for the author, review_id for the two participants, or document_id and version for a reader of the current publication. Ambiguous choices return 422 and unavailable files return 404. The preview returns file, total and items numbered from 1. Use offset from 0 to 1,200 and limit from 1 to 100, default 20. Binary GET requires sharing the original. Markdown export includes illustrations and excludes these files.",
      "For both participants, GET article-reviews accepts REVIEW_VIEW=received (default) or sent with the same pagination. GET article-reviews/{review_id} includes markdown, structure, comments and total. Comments are paginated oldest first. GET images/{digest} writes the referenced PNG into OUT. Set DIGEST from the Markdown media/ reference. These reads return 200. The reviewer still cannot open the draft directly.",
      "POST comments adds a plain text note on the revision, 1 to 1,600 characters, up to 100 per discussion. Supply revision, text and optionally BLOCK_ID from structure.blocks[].id. An unknown block gives 422. Use a fresh IDEMPOTENCY_KEY for each comment and reuse it with the same body after a connection loss to recover its position (201). A different submission with that key gives 409 discussion_conflict. Hitting a limit gives 409 review_limit. Only the author can call DELETE with revision (200, ok). Withdrawal, editing, discarding, submitting or losing publication rights deletes the discussion. Expect 404 for withdrawn or inaccessible reviews, 409 draft_conflict for a revision mismatch. Comments stay out of publication and search.",
      "Set LANGUAGE to fr or en. GET article-templates?language=en with no body returns HTTP 200 for a contributor with four entries, blank, procedure, faq and incident, each with id, title and markdown. Missing contribution rights return 403. A missing or invalid language returns 422. Copy the desired markdown to ARTICLE_TEXT and export a fresh UUID as IDEMPOTENCY_KEY. The templates require no generation service.",
      "POST article-drafts also accepts markdown (120,000 characters, JSON request up to 1 MiB as for PUT). The example uses Idempotency-Key. Without a key, each call creates a draft. HTTP 201 returns the private draft. After an interruption, replay the same body and key to retrieve the current revision, then send later changes via PUT. A different body returns 409 conflict. A deleted or submitted draft returns 404. Keys are scoped to organization, author and creation.",
      "Contributors start a private draft with POST article-drafts, title, a writable audience and optionally folder_id. For an existing article, POST documents/{document_id}/draft takes expected_latest and resumes the author’s draft if one exists. Set DRAFT_ID from .id and REVISION from .revision. GET article-drafts takes offset and limit as for documents, up to 100 drafts per user and organization. Drafts and images count towards storage. Other people cannot read or publish them.",
      "Set IDEMPOTENCY_KEY to a fresh UUID when opening a revision with POST documents/{document_id}/draft, adding an image with POST images or submitting bytes with PUT attachments/{attachment_id}/file. Clients without the header are still accepted. Replaying the same request as the same author in the same organization returns the current draft (200), image reference (201) or attachment status (202 with Location).",
      "A changed target, revision, caption or file with that key returns 409 conflict. After removal or revocation the key cannot recreate anything (404). To request another check after attachment failure, read the draft again and use a new key. Recovery never replaces optimistic revision checks when saving.",
      "To paste an image, send POST article-drafts/{draft_id}/images with revision and alternative alongside the file fields. Describe the image in 1 to 160 characters on one line without leading or trailing whitespace, angle brackets, square brackets or backslashes. The 201 response includes markdown alongside sha256. Insert this fragment and save using PUT. The revision stays unchanged until PUT. Repeat the same request if the response is lost. For a revision conflict (409), read the draft again. Invalid descriptions or incomplete field pairs return 422. Omitting both fields preserves the digest-only response.",
      "For each illustration send base64-encoded bytes, format png, jpg, jpeg or webp and the SHA-256 before encoding. Set DIGEST from the normalized PNG response’s .sha256. Use ![Alternative text](media/DIGEST) in Markdown, replacing DIGEST with its 64 hexadecimal digits. Limits are 12 images, 12 megapixels and 2 MiB per image before and after conversion. The server rejects active HTML, external images and links with credentials or without HTTPS. Use GET images/{digest} under the draft or published version to read the private PNG.",
      "PUT takes title, markdown (up to 120,000 characters) and the last revision. Keep the document title when revising an article. Export the new REVISION after every save. POST publish with revision consumes the draft and returns the document with 202. Set DOCUMENT_ID from id and use the exact version number in Location. Check that published matches this VERSION before fetching the article. The source has article set to true. GET article provides markdown with image references. Downloading returns a self-contained Markdown original. DELETE the draft with ?revision=$REVISION to remove it and its images.",
      "For POST publish, export a fresh UUID as IDEMPOTENCY_KEY. Idempotency-Key remains optional for legacy clients. Replay the same draft and revision with the same key to recover the submitted version. The body describes the current document, so latest may have changed. Poll the diagnostic in Location every two seconds during pending or indexing. Stop at ready or failed. For review, wait for a human decision. Different input with the same key returns 409. After lost access, deletion or a change of audience the receipt no longer gives access to the version (404).",
      "For an internal link, a contributor selects a readable target using GET documents with published_only=true, title, offset and limit. GET documents/{document_id}/article-link returns 200 with reference and markdown. Insert the fragment without changing its label and save REFERENCE. Readers use GET article-links/{reference} with offset (0 to 1,000,000) and limit (default 10, range 1 to 100). The 200 response contains total and items for the active publication. Each read checks access to the target. Count from zero and stop at total. Missing or inaccessible targets return 404, a missing contribution grant returns 403 when obtaining the link and invalid parameters return 422. A custom label on an internal reference blocks publication.",
      "POST article-paste takes JSON with html (1 to 120,000 characters, 1 MiB request limit). Contributors receive 200 and sanitized Markdown in markdown. When filtered is true, check for removals before inserting. The parse_article_paste example needs no draft or inference model. Only a subsequent save persists the result. A missing grant returns 403, an inaccessible organization 404, an empty, excessive or unusable selection 422, an oversized request 413, over 30 requests per minute 429 and temporary saturation 503.",
      "For import_markdown, provide a standalone MARKDOWN_FILE with its SHA-256, the team, title and a fresh UUID as IDEMPOTENCY_KEY. The JSON uses format=md and base64 content. You need permission to contribute to the destination. Use UTF-8 Markdown up to 120,000 characters with up to 12 embedded PNG images with alt text, 2 MiB each. The complete file must meet both the 8 MiB and organization limits. The 201 response contains the private draft. After an interruption send the same file with the same key. Changes return 409 and a consumed key after deletion returns 404.",
      "For export_markdown, use DRAFT_ID and REVISION from the latest save. Only the authorized author receives text/markdown in OUT (200). The revision must match. Read it again on 409. For a published original use download. Import and export reject an unpublishable structure (422), inaccessible destination (403 or 404) or temporary saturation (503). Reduce the file after 413 or free space after storage_limit.",
      "When GET citations returns origin.article_block_id, use the citation’s document_id and version to read GET article in the same organization. Find this UUID in that edition’s structure.blocks[].id. It identifies the starting block of the passage. For a cell, also use location.address and verify location.value. If the optional field is absent, keep the original excerpt. A UUID grants no rights. On 404 close the source and verify access before asking again.",
      "Creating, saving or reading a draft and reading a published article return structure alongside markdown. Older content without anchors has a null structure. Do not send it back in PUT. With schema_version 1 there are up to 2,400 ordered blocks. Each entry in blocks provides id, kind, inclusive start and exclusive end in Unicode code points, plus level from 1 to 6 for headings. In Python use markdown[b['start']:b['end']]. Order and whitespace are preserved.",
      "Saving retains identifiers for recognized blocks. An independent copy gets new identifiers. GET article is restricted to the active publication and GET article-drafts/{draft_id} to its authorized author. Compare identifiers before and after publication with read_draft and read_article. On 503 integrity_failed, stop submission and give the administrator the request identifier without the content.",
      "On 409 draft_conflict, keep the local text in ARTICLE_TEXT and the starting revision in REVISION. POST article-drafts/{draft_id}/comparison takes the same body as PUT. HTTP 200 returns the current title, Markdown and revision. local_changes and stored_changes describe text differences in Unicode code points from zero-based start inclusive to end exclusive. Above 400 lines, one range per text covers the differences. Comparisons count as saves for rate limiting.",
      "To keep both, set REVISION to the value returned by comparison and IDEMPOTENCY_KEY to a UUID. POST copies with this revision, a chosen title and your Markdown creates an independent draft in the same folder with the referenced images. It counts as a creation. HTTP 201 returns its revision. Replay the same body and key after an interruption. Reusing the copy key with a different body returns 409 conflict. If the revision changed, compare again. A missing image or inaccessible draft returns 404 with no partial copy.",
      "Lost access returns 404, missing grant 403. On 409 draft_conflict or draft_outdated, keep your changes and read the draft and document again before applying edits. On 409 article_required, use the article revision operation. The draft_limit, image_limit and storage_limit errors return 409. Resolve 413 file_limit and 422 unsafe_article, invalid_file or checksum_mismatch before resubmitting. Per account per minute, allow at most 30 creations or resumptions, 120 saves, 24 image uploads, 30 submissions shared with file uploads and 180 image reads. After 429, wait one minute.",
    ],
    imports: [
      "Batches are private. Select one writable audience and optionally folder_id. GET imports accepts offset, limit (1–100), status (receiving, processing, attention, completed). items and total exclude inaccessible data. The owner reads and sets file_mib (1–64), batch_files (1–500), batch_mib (1–1,024) and storage_mib (1–1,048,576) using import-limits. used_bytes includes staged_bytes. Versions and archived files count towards storage.",
      "Use a unique REQUEST_ID (UUID) for each batch. POST imports takes files, a list of relative path values with size in bytes and lowercase hexadecimal sha256. POST imports/zip takes the base64-encoded ZIP bytes and checksum. Export BATCH_ID from .id of the 201 response, then POSITION from .items[0].position. After an interruption repeat the exact request with the same ID. Changing the content under that ID gives 409. GET imports/{batch_id} gives paths, states, collisions, document_id and version for each row.",
      "For POST imports or POST imports/zip (legacy, 8 MiB compressed and 32 MiB expanded), provide the UUID in Idempotency-Key or request_id. Use the same value if supplying both. Keys are scoped to the operation, organization and author. GET imports lists expected extensions in formats. Send NFC-normalized relative paths without hidden or temporary segments. Omitted entries are skipped with excluded set to true.",
      "For resumable archives, check archives and archive_mib in GET imports. ZIP, TAR, TAR.GZ, TGZ, GZ and 7Z use the same flow. For 7Z, use one unencrypted volume and check paths for identical names. If archive_rules lists 7z and archives omits it, ask for the reader to be restored or export a ZIP. The API returns 503 dependency_missing until the reader is available. For standalone GZ, Notice.txt.gz yields Notice.txt regardless of the header name. As a contributor send POST imports/archives with mandatory Idempotency-Key (REQUEST_ID), destination, preview_only and archive containing path (file name only), size and sha256. Omit file bytes. The 201 response includes id, archive_format and expanded set to false. Reuse the same key and payload to resume. Entries cannot be added or removed from this batch.",
      "Use the batch ID and POSITION=1 with start_upload. In the block below run ARCHIVE_NAME through PART_SHA256 for each missing part number PART, then complete_upload. ZIP_BASE64 and ZIP_SHA256 apply only to legacy clients. Within 24 hours the still-authorized author sends PUT imports/{batch_id}/expand without a body after verification. Repeating the request returns the current state. HTTP 200 with expanded set to true replaces the container row with individual entries. The container session disappears. Inspect rejected items before preview.",
      "A file signature or ZIP member CRC failure rejects just that entry. A Gzip CRC failure invalidates the entire stream. In a 7Z, an isolated CRC error stays on its row. An unreadable block can invalidate the container. For a damaged entry, 64 zeros indicate an unavailable digest. An invalid container or unsafe paths leave one rejected row in the batch report. Check error before preparing a new archive. Up to 20 creations and 12 binary expansions per minute. For 409 upload_incomplete check missing, for 413 import_limit split the batch, for 429 or 503 bound retries. Lost access returns 404.",
      "When appendable is true, the authorized author can POST imports/{batch_id}/items with files and a new mandatory Idempotency-Key. HTTP 201 returns the current batch, including for identical retries. To remove a waiting, staged or rejected row, send DELETE items/{position} under the same file batch (200). Adding or removing entries invalidates the preview. Removed positions stay reserved, with 500 positions per batch and 24 hours from creation.",
      "Allow 1 MiB per JSON manifest, 60 additions and 600 removals per minute (429). Lost access or position 404, closed batch selection_closed, final row last_item or changed key payload conflict (409), import_limit 413, path_conflict, missing key or invalid body 422. Read the batch again before correcting it. Batches created before 0025 remain readable and resumable. Create a new batch for additions.",
      "Read limits.file_mib on GET imports before transfer. Extensions in large_formats allow binary uploads up to this limit (8 MiB default, 64 MiB maximum). For other files and legacy base64, respect inline_mib, at most 8 MiB. Entries above the format limit show file_limit. Files over 64 MiB invalidate the manifest (422). GET file streams the readable published version only. Check Content-Length and your original SHA-256. If interrupted, check permissions before restarting.",
      "For a private upload, append PUT items/{position}/upload to the batch path with no body. Only the still-authorized author can reserve this waiting entry. Export UPLOAD_ID from .id of the 200 response. GET uploads/{upload_id} provides expires_at, part_size, size and received_bytes in bytes, one-based received and missing part numbers and verified. The reservation covers the entire file for 24 hours from batch creation.",
      "PUT parts/{part} requires application/octet-stream, Content-Length and lowercase hexadecimal X-Part-SHA256. Send 1 MiB per part except the exact remainder for the last part. Use at most three parallel requests. HTTP 200 returns the new state. Read missing after an interruption. Replaying identical bytes is safe. Different bytes give 409 conflict. Wrong length or hash gives 422, an oversized body 413. The body must arrive in 25 seconds. The snippet below prepares part 1 of the five-byte Atlas example. Remove the temporary file afterwards.",
      "PUT complete with no body checks the whole-file SHA-256 and signature. HTTP 200 with verified and a staged entry keeps the content private. On 409 upload_incomplete, send missing parts. On 422 checksum_mismatch, check the original and start a fresh upload. A 422 invalid_file rejection closes this entry and releases the reservation. DELETE uploads/{upload_id} before confirmation frees the space (200) and leaves the entry waiting. Expiry, revocation, abandonment or submission make the URL inaccessible (404). Per user per minute, allow 600 starts, 1,200 parts, 600 checks and 600 cancellations.",
      "After staging or archive expansion, the still-authorized author sends POST imports/{batch_id}/preview. Supply decisions with 1 to 500 distinct positions and action publish, skip, copy or replace. Use existing_document and existing_version as expected_document and expected_latest for replace only if replaceable. One version per target. Matching titles in other folders stay independent. A pending row without a verified digest can only be skipped. Omitted positions stay untouched. Both requests are limited to 128 KiB.",
      "HTTP 200 includes destination, planned actions, titles and versions, size in bytes, limits, duplicates, rejections and remaining rows. ocr is likely for an image, inspect for a PDF and none otherwise. Preview creates no folder or version and calls no model. Export IMPORT_CONFIRMATION from .confirmation and generate IDEMPOTENCY_KEY, one UUID per confirmation. Only the last batch preview is valid, for ten minutes.",
      "POST imports/{batch_id}/commit requires the same decisions, confirmation and the Idempotency-Key header. HTTP 202 returns the batch and Location. Poll that URL every two seconds during processing, then check individual results. Replay with the same key and body after disconnection. The key is bound to the account, organization and operation for the life of the batch. Another body or batch gives 409 conflict. For 409 import_changed or upload_incomplete, read the batch and preview again after correction. Lost access 404, oversized request 413, quota 409, invalid body or header 422, over 30 previews or 20 confirmations per account per minute 429. Late checks roll back the entire confirmation.",
      "Set IDEMPOTENCY_KEY to a fresh UUID per intent for PUT items/{position}/upload, uploads/{upload_id}/complete, expand, items/{position} and POST cancel. All five operations also accept clients without this header. After a lost reply, reuse the same key, account, organization and arguments. Replay parts by number with X-Part-SHA256.",
      "HTTP 200 retrieves the live result without reopening or restarting work. Completion checks the bytes again. A different position, content, action or include_processing returns 409 conflict. Expect 404 not_found for the affected target after abandoning an upload, removing a row or losing access. Choose a new key for a deliberate new retry.",
      "For individual submissions, confirm each position by PUT with action publish and no content for staged. Legacy clients may pass base64 content for waiting without a private upload. Repeating a submission retrieves the received version. A collision requires skip, copy or replace if replaceable is true. For replace, send expected_document and expected_latest from existing_document and existing_version. On 409 import_changed, read the batch again. Use action retry without content only when retryable is true. Poll the batch every two seconds for at most 60 seconds during pending and indexing. review requires approval, ready indicates publication, skipped and superseded indicate skipped or replaced items and rejected provides a reason in error. POST cancel without a body abandons remaining files. DELETE clears history. Pending submissions expire after 24 hours and receipts after 30 days.",
      "Each GET imports/{batch_id} entry includes progress when the processing step is known. Inspect phase, elapsed_ms (measured steps), pages_with_text and warnings. Reports and exports also provide retryable. Correct the cause before retrying. Encrypted or corrupt originals require replacement (409 new_original_required). For 409 integrity_failed, have storage checked. For outdated versions, reload the batch.",
      "POST imports/{batch_id}/cancel?include_processing=true with no body releases pending uploads and also stops the author’s versions marked cancellable. The default false preserves previously confirmed jobs. The 200 response contains the current batch. Lost access gives 404. More than 60 cancellations per minute gives 429. Stopped jobs still count towards storage and appear under skipped with import_cancelled. Resume one row with PUT items/{position} and action retry. Published versions and those awaiting review remain untouched.",
      "Under imports/{batch_id}, GET items pages through the author’s authorized entries with offset (default 0) and limit (1–100, default 25). The shared view filter accepts all by default or receiving, processing, attention, ready, review, failed, skipped. attention includes reviews, rejections and failures. failed includes rejections. skipped includes superseded versions. HTTP 200 supplies items, total, size in bytes and outcome for the full selection before pagination. Values are empty, receiving, processing, review, with_errors, partial (skipped items) and published. Missing measurements are null. elapsed_ms adds measured steps and pages_with_text counts pages with text.",
      "GET report.json and GET report.csv take the same view across all pages. The examples select ready after publication. JSON preserves paths. The UTF-8 CSV with BOM uses commas, quoted fields, stable codes and space-separated warnings. The path field starts with ./ and percent-encodes %, commas, double quotes and semicolons. Keep these protections in spreadsheets. All three reads return 404 on lost permissions or history, and 422 for unknown filters. After 30 exports per minute, wait one minute (429).",
      "Depending on the action, errors include 403 for missing grants or privileges, 404 outside scope, 409 storage_limit or import_history_full (100 personal batches excluding individual uploads), 413 file_limit or import_limit, 422 invalid, path_conflict, checksum_mismatch, encrypted or parser_limit. Per user per minute, 20 manifests, 6 legacy ZIPs, 600 decisions and 30 retries shared with individual uploads. After 429, wait a minute and reload the batch. Use a small fictional archive in the ZIP example, up to 8 MiB compressed and 32 MiB expanded.",
    ],
    answerRecovery:
      "For POST answers, set IDEMPOTENCY_KEY to a fresh UUID per question. This header is optional. After a lost response, reuse the same key, account and body within the same organization. Omit conversation_id or keep it null for a first question. HTTP 200 returns up to 100 authorized turns ending at the requested answer with its citations or abstention. Read the conversation for later exchanges. Replaying a saved answer does not run generation again.",
    answerConflict:
      "For 409 answer_in_progress, wait a few seconds then retry with the same key. Allow up to two minutes after a restart. For 409 conflict, check the question, selection and conversation. Use a new key for a new request. Expect 404 not_found for the affected turn after removal or loss of access. A failure before recording the result can lead to another provider call on retry.",
    relevance:
      "search returns up to eight accessible passages. Text, section and title contribute to ranking. For question values such as P1, p1 ? or AB2, an isolated two- or three-character code of ASCII letters followed by digits must match in full. An exact tag may surface a document in search. It cannot support answers alone. Without evidence the turn reports abstained. Full phrases retain semantic search. A hit means the expected passage ranked in the first five. If the new title drops RH-8732, a related passage can still rank while answers abstains because the evidence lacks that code. A complete tag can improve the rank of one passage per document. For this choice, a short PDF cover with no digits or lexical match ranks behind content. A direct search can still return the cover. Compare the page number in the passage with the cited page. Words must be adjacent and in order. Add support with PUT library/tags. Run export SEARCH_TERM=support before the search cURL command and unset SEARCH_TERM afterwards. A tag stays out of citation text and cannot verify a reference. Changing tags reruns the publication’s saved checks. Ordinary words can be entered without accents. Exact references take priority, but search may include similar results. For answers, each requested code with at least four characters, a letter, a digit and a hyphen, slash or underscore must appear in this selection. Keep the separators, for example REF-4260. A missing code gives HTTP 200. The last item in turns has abstained set to true and empty citations. A reference changed during generation can cause 404. Check the scope before trying again. The title identifies the source. Check figures in the quoted text. A mismatched recognized unit or a currency omitted from the quote causes abstention. Keep the currency symbol from the source. When a proposed value for P1 belongs to P2 on the same line, the entire answer has abstained set to true and empty citations. Ask about one priority at a time. HTTP 502 indicates a provider failure.",
    checks:
      "For create_search_check and run_search_check, export a fresh UUID as IDEMPOTENCY_KEY for each new action. Repeating the same request returns 202 and the current check state without another embedding call. A different request with the same key returns 409 conflict. Keys are optional and scoped to the account, organization and operation. POST search-checks saves a private question of 1–1,500 characters and the passage_id of a published document the caller can edit. Use the same scope as search. Select the passage id from GET passages and export PASSAGE_ID, then export CHECK_ID from .id of the 202 response. To track this question alone, use GET search-checks/{check_id} with your session. GET search-checks accepts document_id, offset and limit. Page through items using total. pending and running indicate progress, hit gives rank 1–5, miss means outside the top five, changed means the expected passage changed and failed indicates a check error. Open the current citation using passage_id when available. checked is the timestamp of the last completed run. POST search-checks/{check_id}/runs without a body reruns the check. DELETE search-checks/{check_id} removes it. Only the author can access it. Readers without a grant get 403 on creation. An unavailable source, selection or check gives 404. Invalid data gives 422, the limit of 50 questions per person and organization gives 409 check_limit, and exceeding 15 creates and reruns per minute gives 429. Checks run again after publication, renaming, tag changes on the source or index cutover. They use configured embeddings, which can incur charges, with no generation.",
    capture:
      "The owner reads and replaces rules with GET and PUT capture. Set enabled for local OCR and use fr, en or fr+en for languages. Automatic selection requires languages=fr+en and automatic_language=true. Export OCR_AUTO=1 for the set_capture command and unset it afterwards. A single language combined with automatic mode returns 422. Omit automatic_language for a fixed choice. Setting enabled=false disables recognition. page_limit allows 1 to 100 pages for recognition (default 30). Select validation=uncertain for scores below threshold, 1 to 100 (default 80), scans for every version with recognized text, or all for every version. A change during an active job returns 409 index_busy. To try the example with a scan, export IMAGE_BASE64 from a small PNG encoded as one line of base64 before upload_document, then unset it. Otherwise the example uses text. To test a small mixed PDF, set SOURCE_FORMAT=pdf and SOURCE_BASE64 to the file encoded on one line, then unset both after uploading. Each page processed by OCR counts once, even if the scan consists of adjacent strips. Check page and location in GET review or GET passages. On failure, check latest.error for ocr_disabled, ocr_missing, ocr_failed or parser_limit.",
    reread: [
      "To correct a published PDF or image, check can_open_review in GET diagnostic. As a contributor, set VERSION and LATEST_VERSION to the same published number and IDEMPOTENCY_KEY to a fresh UUID. POST review-copy with expected_latest returns HTTP 202, id, document_id, source, version, state and Location. Replay an interrupted request with the same key and payload. Poll Location every two seconds, then set VERSION to the returned version for GET review. Separate approval is required. A 404 hides the resource. On 409, check the latest version and quota. On 422, check the format and report. On 503, have the original checked.",
      "If the initial reading fails without a passage, GET diagnostic may return recovery with physical_pages, pages and revision. As a contributor, export that revision as REVIEW_REVISION and choose PAGE from the nonblank pages listed. Use start_recognition with a fresh UUID, mode auto or force, then follow the comparison below. Mode disabled or a page outside the list returns 422. A security refusal, incomplete report or stale revision returns 409. After discard or expiry, GET review may return total=0 and recovery with a new revision. Reread pages or reject the version. Applying or approving without any passages returns 422 no_text.",
      "Under documents/{document_id}/versions/{version}, GET review returns physical_pages for a complete report and recognition_id for a comparison awaiting a decision. A contributor on the latest version in review sends POST recognitions with revision, pages (1 to 100 unique ascending physical numbers, from 1 to physical_pages), mode auto, force or disabled, and language auto, fr, en or fr+en. Force reads the entire rendered page. These request settings preserve organization limits.",
      "Export REVIEW_REVISION from review, PAGE=3 and a fresh UUID as IDEMPOTENCY_KEY. HTTP 202 returns id, pages, state and Location. Set RUN_ID to id. Every two seconds, read GET recognitions/{run_id}?page=3 without a body. HTTP 200 returns processed, expires_at and state. During pending both lists are empty. In ready, before and after contain passages from that page, with previous_status and next_status. Omitting page selects the first requested page. GET recognitions/{run_id}/pages/{page}/original returns a private PNG of the page during comparison.",
      "Use the comparison revision in REVIEW_REVISION, a fresh UUID and OCR_DECISION=apply or discard. PUT recognitions/{run_id}/decision takes revision and action. HTTP 200 returns applied or discarded. Read the updated revision before separate approval. The failed and expired states end the attempt. Reopen review or use retry for a recoverable failure.",
      "POST and PUT require Idempotency-Key per organization, actor and operation. Repeating the same body retrieves the status after access checks. A changed body or concurrent revision returns 409. Expect 403 without a contribution grant, 404 outside scope, 422 for invalid selections or a completely empty result, 429 after 15 starts, 30 decisions or 60 renders per account per minute, and 503 on integrity or rendering failure.",
    ],
    corrections: [
      "When location.adjustment exists, denoise indicates median filtering. black and white give the contrast bounds from 0 to 255. The server requires review. GET regions/{position} returns the original PNG region by default. Export ENHANCED=true for the show_region example and unset it afterwards. The enhanced=true parameter shows the adjusted view at the same position. It returns 404 if no adjustment is recorded. Use the published version as a reader or the version in review as an authorized contributor. The download remains the original file.",
      "To reproduce the guide invoice in an isolated environment, the owner exports OCR_REVIEW=uncertain and OCR_THRESHOLD=93 before set_capture and unsets both afterwards. The example defaults to scans and 80. A contributor uploads invoice.png and calls GET review. value_alerts lists passages across the version by ascending score with page, position and confidence. On each chunk in the current result page, uncertain_values gives kind (amount, date, reference or number), confidence and Unicode code point offsets start inclusive and end exclusive in body. Both lists are omitted when empty. The line score remains in location.confidence. Check the original before deciding.",
      "To correct a passage with the submit_review example, export REVIEW_ACTION=correct, REVIEW_REVISION, POSITION, CORRECTION_TEXT and CORRECTION_REASON. Choose number (number or date), reference (identifier), wording (word or punctuation) or spacing (spacing or unit). The reason field remains optional for earlier clients. Only correct accepts a reason. Text left unchanged after cleaning returns 422. Check the new revision with GET review. After reviewing all passages, unset CORRECTION_TEXT and CORRECTION_REASON, set the latest REVIEW_REVISION, then export REVIEW_ACTION=approve to approve the entire version.",
      "GET documents/{document_id}/versions/{version}/corrections has no body. It takes position (optional, 1 to 1,200), offset (0) and limit (1 to 20, default 20). A contributor in the original audience receives 200 with total and items, newest first. Entries include revision, position, page, location, before, after, reason (null if absent), author_id, author_name and created. Export CORRECTION_REVISION from .items[0].revision to read GET corrections/{revision}/region. The PNG region comes from the original file. Lost access, a file unavailable in this audience or a missing revision returns 404, invalid values return 422 and rendering or integrity failures return 503. Allow 60 region reads and 90 decisions per account per minute (429).",
      "has_corrections in review and diagnostic indicates available history during current review or on an accessible ready version. A transfer across audiences hides earlier readings. An empty history cannot rule out corrections made before the feature became available.",
    ],
    review: [
      "Before each submit_review decision, export a fresh UUID as IDEMPOTENCY_KEY. After a disconnect, replay the same command. The 200 response gives the current document without repeating the correction or indexing. Verify the version and history. A changed decision, excluded page list, reason or text returns 409 conflict. Loss of access or an audience transfer returns 404. The optional key is scoped to the account, organization and this operation.",
      "A disabled, unreadable or failed page is excluded in full. When another passage is usable, GET review returns excluded_pages in physical order. To try it on an isolated instance, the owner exports OCR_DISABLED=1 before set_capture and then unsets the variable. Upload a PDF with text on page 1, a blank page 2 and a scanned appendix on page 3. Restore the settings after the test.",
      "After inspection, set REVIEW_ACTION=approve and export EXCLUDED_PAGES='[3]' only if this list exactly matches the revision you reviewed. Send POST review, then unset the variable. The 200 response indicates pending. An omitted or different list returns 409 review_conflict. An invalid number or this list with correct or reject returns 422. Approval is unavailable without a usable passage or after a security failure.",
      "The version and its passages report excluded_pages. The document carries published_excluded_pages for the active publication even during replacement. Each turn reports direct and inherited source limitations in partial_sources. File and region responses identify excluded pages in the comma-separated X-Excluded-Pages header. The original is complete. These fields and header may be absent for a complete reading.",
      "For latest.details.state=review, an audience contributor sets VERSION=latest.number and calls GET review with offset (0) and limit (20, up to 100). Read items, total and revision. priorities lists OCR regions for discarded layers across the version. Each entry gives page, reason and a one-based position. Read a region with offset=position−1 and limit=1. An empty list does not remove the need to inspect other passages. Export REVIEW_REVISION from .revision. POST review accepts revision and action. For correct, include position (1 to 1,200) and body (1 to 550 characters) for an OCR passage. Fetch the revision after every correction. approve queues indexing. reject fails the version with review_rejected. A 409 review_conflict requires a fresh read. Other errors include 403 for missing grants, 404 for inaccessible or missing versions and 422 for invalid fields. If location.kind is region, export POSITION from the passage’s position and call GET regions/{position}. The response is a private PNG of the region. Readers can access the current publication and contributors can access a copy in review. Rendering errors return 503 preview_failed. The left, top, right and bottom bounds are relative to the upper left corner and range from 0 to 1. confidence is null for native text. corrected flags a correction and rotation is the reading angle in degrees.",
    ],
    catalogue: [
      "On GET documents, title keeps substring matching on the title. query accepts up to 96 characters and matches the title and words within a published passage or section, folding Latin accents. Drafts and pending uploads provide no text. Set audience_root_id to an exact root in scope, for example the branch alone. Combine this with folder filters, tag, state, file_type (lowercase extension or article), author_id, steward_id, language, date_from and date_to (inclusive UTC days, YYYY-MM-DD). Type, author and date describe the published edition or, if none has been published, the latest upload. state always describes the latest attempt. When it differs from the publication, published_editions supplies the published version number, format and date by document ID.",
      "recent=true selects updates from the past 30 days. For contributors, attention=true combines reviews of extraction with failed files. due=true selects overdue reviews. GET library/facets accepts the same criteria with required facet of author, steward, file_type, language or tag. Use match to narrow labels. Both operations return items and the total before pagination (offset from 0, limit 1–100, default 25). Filter by value, display label and read count for the document count. A withdrawn assignment can no longer identify a person. The example uses the sample text after moving it to FOLDER_ID and declaring fr.",
      "GET documents/{document_id}/access explains audience_path, folder_path and read_via (the caller’s teams, empty for an organization-wide publication). write_via is role, grant or null. Contact details and internal diagnostics are excluded. To declare a language, export POLICY_REVISION from .revision and DOCUMENT_LANGUAGE=fr. PUT language requires contribution rights, current revision and language in a form such as fr, eng or fr-CA. To clear the value, read revision again and run unset DOCUMENT_LANGUAGE to send null. Verify language in the 200 response. On 409 policy_conflict, fetch current details. A reader receives 403 on writes. Unavailable resources return 404 and invalid filters or codes return 422.",
    ],
    library:
      "For create_folder, export a UUID as IDEMPOTENCY_KEY for each new folder. Replay the same request after a disconnect. The 201 response gives the same id and the current name. A different name, parent or audience with the same key returns 409 conflict. Deletion, transfer, archive or loss of access returns 404. The optional key is scoped to the account, organization and operation. For POST search and POST answers, folder_id with include_subfolders=true follows the subfolders present at ranking time. If a publication selected by document_ids leaves this folder, the server rejects the entire request (404 not_found). Refresh the list and ask the user to confirm the new selection. GET folders and GET library/tags use the same offset and limit as documents. Filter by team_id or branch_id. GET folders?roots=true lists only readable roots. When has_children is true, use parent_id instead of roots to read direct children. GET folders/{folder_id} returns trail from root to folder and audience_path starting at the organization. GET documents rejects common_only=true combined with team_id or branch_id (422). For organization-wide publications only, select the root with no team or branch and send its folder_id with include_subfolders=true. Roots cannot be renamed, deleted, archived or moved (409 audience_root). For a subfolder, give POST folders the same audience as its parent and set PARENT_FOLDER_ID. Sibling names are unique in each audience. PUT changes name only. DELETE requires an empty folder and deletes its restricted conversations. Export FOLDER_ID from .id. Uploads require this ID and the exact audience when targeting a folder. For lists, tags, search and answers, add folder_id and optionally include_subfolders=true. Restrictions intersect. Resend these values with every turn. An out-of-scope target returns 404. Lists also accept tag for exact matches. PUT library/tags takes 1–50 distinct document_ids and add or remove arrays of strings of 1–32 characters. Use up to 20 case-insensitive tags per document without commas.",
    purge: [
      "Export a fresh UUID as IDEMPOTENCY_KEY per PUT library/archive decision. This optional header recovers a 200 response after a disconnect while the state and permissions are still valid. Restoring with reindex=true may schedule a new version. A replay with the same key never schedules it twice.",
      "For an isolated test, create a test folder, set FOLDER_ID and archive it with ARCHIVED=true. As a contributor, call POST library/purges/preview with folder_id or document_ids for 1–50 individually archived documents. Verify the counts in folders (including the selected folder) and documents. The tree includes descendants up to 1,000 folders and 1,000 documents. Audience roots, active folders and subsets of an archive are excluded.",
      "Export PURGE_CONFIRMATION from .confirmation in the 200 response and a fresh required UUID as IDEMPOTENCY_KEY. Before expires and within ten minutes, use POST library/purges with the same selection and proof. This permanent deletion removes all versions, attachments and conversations restricted to deleted folders. HTTP 200 with ok=true confirms removal. Physical cleanup runs asynchronously. If disconnected, repeat the exact request with the same key.",
      "On 409 preview_required, preview again. On 409 archive_protected or index_busy, check work in progress before trying again. A different payload with the same key gives 409 conflict. Lost selection or permissions give 404. Invalid data gives 422. Per member per minute, 30 archive changes, 30 previews and 12 confirmations. Wait a minute after 429.",
    ],
    filing:
      "Move or archive a tree with folder_id or 1–50 files with document_ids. POST library/moves/preview accepts source and destination. Set MOVE_INTENT to relocate within one audience or transfer to change audience. Earlier clients may omit intent. A mismatch returns 409. Use folder_id=null in destination for the root. Supply the target audience. Omitting both audience IDs means the entire organization. Review the counts of folders, documents and members gaining or losing at least one access. An audience change requires the latest version to be published and closes access to earlier editions. When present, outgoing_links counts outgoing occurrences in articles and DITA references bound to the original batch without looking up any target. Zero is omitted. Incoming references keep their identifiers. Every read requires current reader access. If removed_notes is present, confirming deletes that many private notes. Check this count before you confirm. Export MOVE_CONFIRMATION from .confirmation and a fresh UUID as IDEMPOTENCY_KEY for each decision. Within ten minutes, before expires, send the same body to POST library/moves with confirmation and the optional Idempotency-Key header. If the reply is lost, repeat the exact request. The server checks both audiences and the selection again. Reusing the key with a different body returns 409 conflict. A 409 preview_required requires a new preview. PUT library/archive accepts the selection and archived. Export ARCHIVED=true to hide or false to reinstate. Contributors can retrieve archived roots using archived=true on GET folders and separately archived files on GET documents. For 409 archive_reindex, confirm with reindex=true, then monitor each file’s latest.state. Missing grant 403, unavailable target 404, cycle, duplicate name, nonempty folder or concurrent job 409, invalid input 422.",
    notes:
      "GET versions accepts offset from 0 and limit from 1 to 100 (default 25). With include_notes=true only a contributor receives has_note on annotated editions. Under documents/$DOCUMENT_ID/versions/$VERSION, GET note without a body returns 200 with text and revision, both initially null. Set NOTE_REVISION to the exact .revision value, including the string null, and VERSION_NOTE to 1–1,000 plain-text characters. Export both variables. PUT note requires both fields and returns the current note with 200. To clear it, update NOTE_REVISION and run unset VERSION_NOTE to send null for text. On 409 note_conflict or after a connection loss, read and compare before writing again. A missing grant returns 403, an unavailable edition 404 and invalid input 422. Restoration creates a version without a note.",
    fileReplay:
      "For upload_document, replace_document, restore_version or retry_index, export a fresh UUID as IDEMPOTENCY_KEY for each new action. This header stays optional for V1. After a disconnect, repeat the command with the same file, options and key, using the same account and organization. The 202 response provides the current document and Location gives the original version diagnostic. A different request with the same key for the same operation returns 409 conflict. Losing edit rights, an audience transfer or deletion makes the receipt unavailable (404). An invalid key returns 422. A deliberate new attempt after failure needs a fresh key. The shared limit is 30 uploads per minute per account.",
    versioning:
      "In GET versions, passage_count and reused_count give the passage and reused vector counts at import. Both are null before processing or for older unmeasured versions. restored_from identifies the source of a restoration. Compare and restore require contribution rights for the audience. Use two ready numbers for the same DOCUMENT_ID, for example VERSION=1 and AGAINST=2. GET compare returns the complete summary and a page of passages numbered from 1. changes_only=true hides identical passages before total, offset and limit. POST restore requires expected_latest, the document’s latest.number even if it failed. Export LATEST_VERSION=2 in this example. The first 202 response creates the next version. On 409 version_conflict or index_busy, fetch the document again. A missing or unready source returns 404, a reader without a grant gets 403, comparing a version with itself returns 422 and a damaged original returns 503.",
    selection:
      "List published documents with published_only=true. For documents, library/facets, library/tags, ingestion, search, answers, search-checks and DITA references, combine folder_id and recursive=true to include subfolders. Omitting both flags selects only the folder. include_subfolders remains accepted and is the output field. Avoid repeated scope parameters. Conflicting flags or recursion without a folder return 422. Each supplied document must belong to this selection. Repeat the document_ids query parameter for each UUID. For POST search and answers, send document_ids as an array of 1–50 unique UUIDs. Omitting it keeps the V1 scope. The selection narrows Global, Branch or Team before pagination and ranking. An empty array, duplicate or oversized list returns 422. One unavailable or out-of-scope document returns 404 for the entire selection. Resend the same IDs in any order for every turn. A restricted conversation returns document_ids in ascending order. It is hidden if any access is lost and deleted with any selected document.",
    integrity:
      "On upload or replacement, sha256 is optional for V1 clients. Compute SHA-256 over the file bytes before encoding and send its 64 hexadecimal digits. A 422 invalid response indicates a malformed value. A 422 checksum_mismatch rejects the transfer without creating a version. Verify the file before sending it again. If latest.error is integrity_failed, submit a trusted replacement. Retrying these bytes returns 409. A damaged download returns 503 integrity_failed without a file. Only an authorized, published version can be downloaded. Other versions return 404.",
    originalPolicy:
      "For POST documents, POST versions, POST imports or POST imports/zip, use the boolean preview_only. The initial false value keeps access to the original. true protects all batch items, including additions. Read the batch again before resuming. Changing the option with the same key returns 409. Replacements and restorations preserve existing restrictions. Read published_preview_only on the document and preview_only on the relevant version and passage. These flags are absent when false. Check the passage via GET citations and the cell via GET row. In preview-only mode GET file with or without original and GET regions after publication return 404. OCR review before release remains restricted to authorized contributors. Each article attachment has its own policy.",
    mboxParts:
      "For MBOX check the audience of every message and follow the EML flow with SOURCE_FORMAT=mbox, SOURCE_FILE pointing to support.mbox and PREVIEW_ONLY=true. After indexing, preview_document returns 14 passages. For the thirteenth verify location.mail.message=2 and attachment.number=2. cited_section must include INC-0427 and exclude INC-0008. Physical positions start at 1. An ambiguous separator or declared length produces invalid_file. A protected message produces encrypted. Over 100 messages, 24 attachments per message or 64 overall, parser_limit requires splitting the mailbox. A skipped file appears in skipped only for its own message.",
    outlookParts:
      "For an Outlook note follow the EML flow with SOURCE_FORMAT=msg and SOURCE_FILE pointing to support.msg. Check both Délais.txt files in preview_document. For the sixth passage verify declared author Léa Martin, sent at 08:00 UTC on March 17, 2026 and attachment.number=2. cited_section should include 15 minutes and INC-0427. Hidden or layout attachments return attachment_hidden. Reference attachments, objects and other messages return unsupported_format. The names of these files are absent. The body remains available with the same permissions. Export needed attachments separately with authorization.",
    emlParts:
      "With location.mail.skipped, the version enters review even if the body is readable. Check each attachment number and reason with read_review, then use submit_review to reject or approve the readable portion. In an article, open preview_attachment and call approve_attachment only if the omissions are acceptable. As a contributor run python -m tests.corpus and check eml in capabilities. Call upload_document with SOURCE_FILE pointing to support.eml, SOURCE_FORMAT=eml and PREVIEW_ONLY=true. After publication pass the PASSAGE_ID of the sixth preview_document excerpt to get_citation and cited_section. Verify location.mail.message=1, part=attachment, attachment.number=2 and name=Délais.txt. Positions start at 1 and include skipped files. Only their positions and reasons appear in skipped. subject, author and sent come from the message. A date without an offset has an unknown time zone. The context includes the answer and INC-0427. An authorized member can read this excerpt, but download returns 404. After deletion both the citation and its context return 404. For a protected message or ambiguous part check latest.error and upload a readable export.",
    ditaLinks:
      "To follow a reference a member sends the same selection as the question to cited_references. The example uses TEAM_ID. An empty object requests Global. Both versions and any key map must be active and accessible in that selection. REFERENCE_OFFSET starts at 0. Advance by 10 until total. The items are deduplicated passages in reference order. An unreadable origin or missing DITA anchor returns 404. An absent or inaccessible target produces no item or reason. Inconsistent selections return 422. On the test instance generate dita.zip with python -m tests.corpus. As a contributor pass its contents and checksum in ZIP_BASE64 and ZIP_SHA256 to import_zip. Export BATCH_ID and ZIP_STAGED=true. Call submit_item with POSITION=1 then 2. Wait for publication and unset ZIP_STAGED. Set PASSAGE_ID to passage 6 in the Guide map. Verify topic support at line 14, in preview-only mode. After target deletion total is 0.",
    ditaSections:
      "As a contributor run python -m tests.corpus and check the dita or ditamap capability. Call upload_document with SOURCE_FILE pointing to support.dita or support.ditamap, SOURCE_FORMAT=dita or ditamap and PREVIEW_ONLY=true. After publication use the PASSAGE_ID of the sixth preview_document excerpt in get_citation and cited_section. Check anchor.path for Atlas then France. anchor.dita.id is fr, anchor.dita.map distinguishes a map from a topic and anchor.lines shows 14 for the paragraph and 11 for the navigation title. Where available, topic and step give the topic and the one-based step position. element locates the block in its parent. items includes INC-0427. The destination path stays private. download returns 404 for preview only and both reads return 404 after withdrawal. For invalid_file, check the root, duplicate identifiers and entities.",
    xmlElements:
      "For XML, check ingestion/capabilities as a contributor. Run python -m tests.corpus and supply the path to support.xml in SOURCE_FILE, SOURCE_FORMAT=xml and PREVIEW_ONLY=true for upload_document. After publication check the sixth preview_document passage and use its PASSAGE_ID in get_citation and cited_section. anchor.element contains support[1], zone[3] and Q{urn:atlas:delai}delai[1]. Each position starts at 1 among siblings sharing a name and namespace, counting hidden elements. The Q prefix marks the namespace name in braces. Do not open this address. anchor.path contains Atlas and France. anchor.lines spans lines 12 through 13 inclusive. items stays under the same parent and heading. start and end delimit the excerpt within the normalized text in zero-based Unicode code points with an exclusive end. download returns 404 for preview only and both reads return 404 after revocation. For invalid_file, check the structure and export without DTDs or linked resources.",
    sourceFiles:
      'For a source file, check the extension and grammar availability in ingestion/capabilities as a contributor. Run python -m tests.corpus and set SOURCE_FILE to support.py with SOURCE_FORMAT=py and PREVIEW_ONLY=true for upload_document. After publication find INC-0427 in preview_document and use its PASSAGE_ID in get_citation and cited_section. Check anchor.role=code, anchor.program=py, anchor.path=["support_france"] and anchor.lines from 6 to 7 inclusive. Only the cited code block appears in items. An unknown name has an empty path. start and end delimit the excerpt within the normalized block in zero-based Unicode code points with an exclusive end. Use get_citation for older lines anchors on active versions. download returns 404 for preview only. Revocation returns 404 on both reads. For invalid_file, check the language and supply a complete declaration with secrets removed.',
    logSources:
      "For a .log file check ingestion/capabilities as a contributor. Run python -m tests.corpus and call upload_document with SOURCE_FILE pointing to support.log, SOURCE_FORMAT=log and PREVIEW_ONLY=true. After publication call preview_document with PASSAGE_OFFSET=0. Use the PASSAGE_ID of the second passage in get_citation and cited_section. Verify anchor.role=event, anchor.block=2 and inclusive anchor.lines bounds 5 and 7. Only this event appears in items. start and end identify the excerpt in its normalized text as zero-based Unicode code points with an exclusive end. Use get_citation for older logs without a section anchor. With PREVIEW_ONLY download returns 404. Both reads return 404 after revocation or withdrawal. For invalid_file remove terminal codes and resubmit plain text without secrets.",
    structuredFiles:
      "For JSON, JSONL, YAML, YML, TOML or INI check ingestion/capabilities as a contributor. Run python -m tests.corpus and call upload_document with SOURCE_FILE pointing to support.jsonl, SOURCE_FORMAT=jsonl and PREVIEW_ONLY=true. After publication call preview_document with PASSAGE_OFFSET=0. Use the PASSAGE_ID of the third passage in get_citation and cited_section. Verify anchor.data.pointer=/Atlas France/Support P1, anchor.data.record=2 and both bounds of anchor.lines at 2. Ticket INC-0427 shares the same parent. Lines and records start at 1. record appears in JSONL and multi-document YAML. Paths follow JSON Pointer, with ~0 for a tilde, ~1 for a slash, an empty string at the root and zero-based indices. The line is 7 for support.json and 6 for the remaining extensions. Values are visible in previews. Remove secrets from the file. A duplicate key or YAML alias gives invalid_file. Submit a standalone export. download returns 404 in preview-only mode and cited_section returns 404 after revocation.",
    handbookFiles:
      "For AsciiDoc and reStructuredText check adoc, asciidoc and rst in ingestion/capabilities as a contributor. Run python -m tests.corpus and use upload_document with SOURCE_FILE pointing to support.adoc, support.asciidoc or support.rst, SOURCE_FORMAT set to its extension and PREVIEW_ONLY=true. After publication call preview_document with PASSAGE_OFFSET=0. Use the PASSAGE_ID of the sixth passage in get_citation and cited_section. Verify anchor.block=6, anchor.path under Atlas France then Escalade and both bounds of anchor.lines at 14 for AsciiDoc or 15 for reStructuredText. With the fourteenth ID in cited_row, items[target].cell gives B2, 12 heures, line 30. Numbers start at 1. Both bounds are inclusive. In preview-only mode download returns 404. Unsupported includes or substitutions give invalid_file. Submit a verified standalone copy. For document_review, reread a checked version with restore_version or resubmit the attachment from the draft.",
    webPages:
      "For html, htm, xhtml or epub check ingestion/capabilities as a contributor. After python -m tests.corpus use upload_document with SOURCE_FORMAT=epub, SOURCE_FILE pointing to support.epub and PREVIEW_ONLY=true. Once published call preview_document with PASSAGE_OFFSET=17 for the second chapter. For a single page use its extension, matching support file and offset 0. Pass the PASSAGE_ID of the sixth passage on this results page to get_citation and cited_section. Check anchor.block=6 and anchor.lines.start=11. In the book also verify anchor.chapter=2. Pass the fourteenth ID to cited_row and check items[target].cell for address B2, value 12 heures and line 22. Chapters, blocks and lines start at 1. Lines are local to the chapter. Reset PASSAGE_OFFSET. Expect 404 for download in preview-only mode and for both context requests after revocation. For invalid_file check styles, tables and book paths. For document_review reread a verified copy through restore_version or resubmit the attachment from the draft.",
    markdownFiles:
      "For an imported Markdown file check md in ingestion/capabilities as a contributor. In upload_document set SOURCE_FORMAT=md, SOURCE_FILE to the path of support.md created by python -m tests.corpus and PREVIEW_ONLY=true. After publication use the PASSAGE_ID of passage 6 from preview_document in get_citation and cited_section. Check anchor.block=6 under Atlas France then Escalade and anchor.lines with start=11 and end=11. Lines start at 1 and both limits are inclusive. The quote and code roles identify quoted and literal code blocks. Pass the ID of passage 16 to cited_row. In items[target].cell check address=B2, value=12 heures and lines.start=30. Preview-only mode denies download with 404. Unsupported HTML causes invalid_file. Submit a verified static copy. For document_review, reread the original using restore_version or resubmit the attachment from the article draft.",
    plainText:
      "For plain text check the txt format in ingestion/capabilities as a contributor. In upload_document set SOURCE_FORMAT=txt, SOURCE_FILE to the path of support.txt from python -m tests.corpus and PREVIEW_ONLY=true. Once published, use the PASSAGE_ID of the sixth passage in preview_document with get_citation and cited_section. Check anchor.block=6, anchor.heading=5 and inclusive limits 11 and 11 in anchor.lines. Lines start at 1. A paragraph without a heading has heading=0 and an empty path. The start and end fields locate the highlight in Unicode code points within the normalized block, starting at 0 with an exclusive end. In preview-only mode download returns 404. After deletion cited_section returns 404. For invalid_file, check the text encoding and export as UTF-8.",
    latex:
      "For a standalone LaTeX document check ingestion/capabilities as a contributor. In upload_document set SOURCE_FORMAT=tex or latex, SOURCE_FILE to the path of support.tex from python -m tests.corpus and PREVIEW_ONLY=true. After publication check the sixth passage in preview_document. Pass its PASSAGE_ID to get_citation and then cited_section. Check anchor.block=6 and anchor.lines with kind=lines, start=13 and end=14. Block line numbers start at 1 and include both ends. The response fields start and end count Unicode code points of the passage within the normalized block, starting at 0 with an exclusive end. The items list can include four neighbors on each side under the same heading. In preview-only mode download returns 404. After deletion cited_section returns 404. For invalid_file, correct unsupported commands or submit a verified PDF. For parser_limit, split chapters into separate complete documents.",
    visio:
      'For Visio, check ingestion/capabilities as a contributor. In upload_document set SOURCE_FORMAT=vsdx and set SOURCE_FILE to the path of support.vsdx from python -m tests.corpus. Wait for publication and check passages 3 and 6 in preview_document. For the latter, pass PASSAGE_ID to get_citation and check page=2, location.kind=region, diagram=true and shape="5". With VERSION=1 and POSITION=6, show_region returns the page as a PNG. Coordinates left, top, right, bottom are normalized to the page from its top left. In preview-only mode readers receive 404 for the file and region. After deletion the citation also returns 404. Split files exceeding 8 MiB or 64 pages. For an ambiguous reference (invalid_file), check the layers and export the relevant pages as PDF.',
    drawio:
      "For Draw.io check ingestion/capabilities as a contributor, then use upload_document with SOURCE_FORMAT=drawio and SOURCE_FILE pointing to support.drawio created by python -m tests.corpus. Wait for publication. In preview_document, passages 4 and 8 have the same location.shape=response with different values. Check the citation for passage 8 with PASSAGE_ID, page=2 and location.diagram=true. With VERSION=1 and POSITION=8, show_region outlines the French response time on page 2. Original and region are restricted in preview-only mode (404 for readers). After deletion get_citation and show_region return 404. For compressed pages submit the complete .drawio file without decoding its data. Exceeding 64 pages or 8 MiB of encoded data after inflation leads to parser_limit. Inconsistent graphs return invalid_file. Check shape references or export the pages as PDF.",
    diagram:
      "Check that svg is available in ingestion capabilities. As a contributor, run python -m tests.corpus on a test instance. Use upload_document with SOURCE_FORMAT=svg and SOURCE_FILE pointing to support.svg in the corpus directory. The limit is 8 MiB. Wait for publication and read preview_document. For passage 5, get_citation with PASSAGE_ID returns page=1, location.kind=region, diagram=true and shape=fr-escalation. The shape field is optional. Edges left, top, right, bottom are fractions of the page measured from the top left. With VERSION=1 and POSITION=5, show_region returns the static PNG page with its outline. Preview only hides this picture and the original from readers (404). After deletion both the citation and the image return 404. For a private version of a readable document, an unauthorized reader gets 403 on the region. Scripts and external resources cause rejection during analysis. Export the diagram as a PDF if the representation is incompatible.",
    pdfScan:
      "Enable scan approval. As a contributor, run upload_document with SOURCE_FORMAT=pdf and SOURCE_FILE pointing to scan-tables.pdf from python -m tests.corpus. The cURL command reads this local path. Unset SOURCE_FILE and SOURCE_FORMAT after upload. Wait for review. With VERSION=1 and PASSAGE_OFFSET=40, call read_review. For passage 44 verify page=2 and location.grid with table=2, row=2, column=2 and address=B2. Check digits, alerts and show_region with POSITION=44. After checking other passages, send submit_review with REVIEW_ACTION=approve and REVIEW_REVISION set to revision. Wait for ready. Find the passage in preview_document, set PASSAGE_ID to its id and verify location.region.grid in get_citation and row A2:C2 in cited_row. Unset PASSAGE_OFFSET. Only readers of the active version can see this row. Revocation must return 404.",
    pdfFields:
      "On a test instance, python -m tests.corpus produces fields.pdf. As a contributor call upload_document with SOURCE_FORMAT=pdf and SOURCE_BASE64 and wait for ready. As an authorized reader, find 15 minutes in preview_document. Set PASSAGE_ID to the passage identifier for get_citation. Check page=2, location.page_label=S-02, location.kind=region and location.field. Its type, label and value describe the control, printed label and value. The type can be text, choice, checkbox or radio. For the last two, checked is a boolean and value is ☑ or ☐. For show_region, supply the passage position in POSITION, DOCUMENT_ID and VERSION=1. Expect 404 for images in preview-only mode and for both reads after deletion or loss of access. A missing field property does not imply a blank or a negative answer.",
    pdfTables:
      'On a test instance, python -m tests.corpus produces tables.pdf. A contributor calls upload_document with SOURCE_FORMAT=pdf and SOURCE_BASE64 then waits for ready. As an authorized reader, call preview_document with PASSAGE_OFFSET=40 and find 149 € HT. Using its id in PASSAGE_ID, get_citation gives page=2, location.kind=cell, table="2", address=B2. Read region.page_label=T-04 and the coordinates in location.region. With DOCUMENT_ID, VERSION=1 and its position in POSITION, show_region returns the PNG when downloads are allowed. cited_row gives page=2 and range=A2:C2 within the same version, page, attachment and table. The page is optional outside PDF. Unset PASSAGE_OFFSET after the test. After deletion, expect 404 on all three reads.',
    pdfColumns:
      "On a test instance, python -m tests.corpus creates columns.pdf. As a contributor call upload_document with SOURCE_FORMAT=pdf and SOURCE_BASE64, then wait for ready. Find INC-0427 in preview_document. Using its id in PASSAGE_ID, get_citation returns page=2, location.kind=region, page_label=A-12 and column=2. The last two fields are optional display hints. PDF labels can repeat. Always use the one-based physical page. Region coordinates are relative to the displayed page, from its top left corner. For show_region, supply the passage position in POSITION, DOCUMENT_ID and VERSION=1. An authorized reader receives the highlighted PNG unless the source is preview only. Deletion or loss of access returns 404.",
    wordSection:
      "In the test instance, python -m tests.corpus produces support.docx, support.odt, support.rtf, support.doc and support.pages. A contributor sends each file with upload_document using SOURCE_FORMAT=docx, odt, rtf, doc or pages and SOURCE_BASE64. Wait for ready. As an authorized reader, export PASSAGE_ID from the sixth preview_document item or a citation of this version. Call cited_section. Verify anchor.block=6, heading=5 and path=[“Atlas France”, “Escalade”]. Each item holds a text block under that heading with up to four neighbors on each side excluding cells. Select Unicode code points from start inclusive to end exclusive in the text at block 6. Check the 15 minutes and the INC-0427 note. Use cited_row for a cell. Expect 404 outside the audience, after withdrawal or without a section anchor. For an older version with document_review, use restore_version with edit rights to read the original again or open the article draft to review its attachments.",
    wordPictures:
      "With scan approval enabled, submit capture.docx, capture.odt, capture.rtf, capture.doc or capture.pages through upload_document with SOURCE_FORMAT=docx, odt, rtf, doc or pages and SOURCE_BASE64. In review, version_pages returns three parts. Sort by number. Parts 1 and 3 contain native text. read_review returns image_pages=[2]. Requesting a new reading of part 1 or 3 returns 422. For passage 3 check page=2, section=Support Atlas and location.illustration=1. Coordinates refer to the visible cropped area. Set POSITION=3 for show_region before submit_review. After publication check the same reference in get_citation. With PREVIEW_ONLY=true, show_region and download then return 404. When logical_parts=true, page and excluded_pages refer to parts of the document. Partial approval requires the exact numbers of the omitted parts.",
    slidePictures:
      "With scan approval enabled, submit capture.pptx, capture.odp, capture.ppt or capture.key via upload_document with SOURCE_FORMAT=pptx, odp, ppt or key and SOURCE_BASE64. In review, version_pages reports mixed for the first slide. read_review returns image_pages=[1], the only slide eligible for an OCR comparison. Requesting this operation for slide 2 or 3 returns 422. For passage 2, check page=1, location.kind=region, slide=1 and block=2. Coordinates are normalized relative to the slide. Set POSITION=2 for show_region. After approval, check the same reference in get_citation. With PREVIEW_ONLY=true, show_region and download then return 404. For an earlier presentation without these measurements, upload a new version.",
    slideTable:
      "Use python -m tests.corpus to prepare rates.pptx, rates.odp, rates.ppt and rates.key. For binary PowerPoint or Keynote, select SOURCE_FORMAT=ppt or SOURCE_FORMAT=key. Set PREVIEW_ONLY=true to send preview_only=true for files with private notes. In that case download returns 404. Unset PREVIEW_ONLY before the next file. Submit each file via upload_document with SOURCE_FORMAT and SOURCE_BASE64 and wait for ready. In preview_document, select B2 of block 3 on slide 3. Put its id in PASSAGE_ID for cited_row. For rates.key, select B2 of block 2 on slide 2. Check slide=2 and block=2 for Keynote, slide=3 and block=3 for the others. All four should give range=A2:C2 and 149 € HT. block is one-based and can be absent on a simple or legacy slide. A block never refers to another attachment. For presentation_review on a withdrawn ODP or PPTX file, a contributor can call restore_version with expected_latest. After a 409 conflict, read the document again. For presentation_reupload or an attachment with no original, resend the bytes.",
    numbersWorkbook:
      "For Numbers, use prices.numbers from the same corpus, SOURCE_FORMAT=numbers and SOURCE_BASE64. After indexing, set PASSAGE_OFFSET=20 and find cell D12 on Tarifs 2026 where location.table is France in preview_document. With its id in PASSAGE_ID, verify that cited_row returns table equal to France and range A12:F12 containing 149 €. The optional table field distinguishes cells with identical addresses on the same sheet, including error samples. A source that is no longer accessible returns 404.",
    binaryWorkbook:
      "Generate prices.xlsb with python -m tests.corpus in the test instance. Run upload_document with SOURCE_FORMAT=xlsb and the base64 bytes in SOURCE_BASE64. Check latest.details.format and follow the 202 response until ready. For the next page of preview_document set PASSAGE_OFFSET=20. Set PASSAGE_ID to the id for D12 on Tarifs 2026 and run cited_row. The saved price is 149 € HT. Hidden column C is intentionally absent. For encrypted or unsupported content (encrypted or invalid_file), request an XLSX export containing only permitted values.",
    cellIssues:
      "With contribution rights on the version, call version_diagnostic. If quality.cell_issues is present, missing counts formulas with no readable result and errors counts stored errors. The first 20 samples give sheet, address, reason and, for an attachment, attachment_id to look up in cell_issue_files. After unresolved_cells, replace the file with a corrected copy. A 404 may indicate loss of access.",
    capabilities:
      "Before selecting a file, call GET ingestion/capabilities as an active contributor (no body or filters). The 200 response contains the full registry for this organization. Find the extension in formats[].rule.extensions, check available, reason and ocr, then compare the size to direct_mib for direct uploads or file_mib for a batch item. The totals in limits also apply. Check ocr_languages and ocr_page_limit for scans. A PDF may remain available for embedded text without OCR. Read included, excluded and citation in fr or en for coverage. Exclusions do not redact the original file. MIME types are indicative. The server checks the bytes. A rejected macro extension returns 422 macros_refused. For archives, look up the full extension in archive_rules, read reader, max_ratio, included, excluded and citation and use the dedicated archive endpoint. Create native articles from drafts.",
    formats:
      "For POST documents and POST versions use a lowercase format from " +
      extensions +
      ". Use UTF-8 for text, or UTF-16 or UTF-32 with a byte-order mark. CSV (comma or semicolon) and TSV (tab) require consistent column counts. Spreadsheets use saved values without executing formulas. To test a small Excel 97–2003 workbook, set XLS_BASE64 before running the upload cURL command. Then run unset XLS_BASE64. It takes precedence over IMAGE_BASE64. Check location.value in GET passages after indexing. With common XLS and XLSX formats a rate may read 15 % and a date 2028-02-29. Compare complex styles with the original. For MSG and EML, check the body, the source of each readable attachment and any omissions. RTF fields and objects are ignored. EPUB books require unencrypted XHTML chapters. DITA references resolve within the original batch after access checks at read time. No external resources are fetched. For a small synthetic example, set SOURCE_FORMAT and SOURCE_BASE64 before running the upload cURL command. They take precedence over other inputs. After publication check section and body in GET passages, then run unset SOURCE_FORMAT SOURCE_BASE64. A mismatched container can fail immediately with 422 or asynchronously through latest.error. Check invalid_file, encrypted, no_text and parser_limit before replacing or splitting the file.",
    row: "For a cell, GET citations/$PASSAGE_ID/row checks read access to the current publication. Omit offset to open the page containing the citation. offset accepts 0 to 1200 and limit accepts 1 to 20 (default 5). A 200 response includes sheet, row, range, target, total, offset and items. target is the zero-based passage position across the row. total counts visible segments. Each item includes passage_id, cell, segment (starting at 1) and segments. The range can contain gaps. Compare passage IDs for long cells. Viewing a row sends nothing to the model. Inaccessible cells, other passage types and ambiguous tables return 404. Check parameters on 422. Above 90 reads per minute per account, wait after a 429.",
    locations:
      "Passages from search, preview, comparison and citations retain page, section and body. The location field is optional. For kind=cell, check sheet, address, label, heading and value. The cURL and Python examples retrieve 15 minutes in B2. For kind=slide, number follows presentation order. For kind=lines, start and end are inclusive. All positions start at 1. A withdrawn reference returns 404 even with a known UUID.",
    public: "Public access",
    parameters: "Parameters and body",
    clear: "Clear search",
    noResults: "No matching section.",
    errorLink: "Look up error codes",
    groups: {
      accept: "Getting started",
      scope: "Choose a scope",
      answer: "Ask a question",
      upload: "Manage documents",
      "capture-policy": "Review recognized text",
      "file-formats": "Verify a structured source",
      "probe-create": "Test search",
      "import-start": "Import in bulk",
      "article-create": "Write an article",
      "review-plan": "Schedule content reviews",
      folders: "Organize the library",
      "folder-scope": "Narrow and transfer access",
      compare: "Manage versions",
      organization: "Manage your organization",
      abstention: "Troubleshooting",
    },
    resources:
      "Publishing requires audience membership and a matching grant, except for administrators managing common documents. Omit team_id and branch_id for the organization or supply one identifier for a restricted publication. The same fields select Global, Branch or Team for retrieval. A different scope requires a new conversation. For abstentions, abstained is true. Markers [1] and up match citations[0] and up. Use PASSAGE_ID for the citation, DOCUMENT_ID and VERSION for the file, CONVERSATION_ID to resume the conversation.",
    recovery:
      "On a private endpoint, sign in again after 401 unauthorized. For 403 csrf, use GET /api/v1/session to retrieve the token for the current cookie. For 403 forbidden, check the required role before retrying. Verify the active organization and teams with GET /api/v1/organizations/{org_id}/access, then fetch the conversation and citation again. After a team change, replace the previous choices with those in the 200 response. If the session has switched organizations, the previous organization returns 404. A 404 not_found response does not reveal whether the source exists. Clear local previews and never widen the scope automatically. For a reindex_required conflict, contact the operator.",
    async:
      "Send one base64 file per request (up to 8 MiB). After 202, poll latest.details.state or fall back to latest.state every two seconds for at most 60 seconds. pending and indexing indicate ongoing work. Stop polling if review requires a decision. ready publishes the version. failed preserves the previous version and exposes latest.error. Replace an invalid file or retry a temporary failure. Deletion revokes access immediately. Physical purging is asynchronous.",
    signed: "Signed-in account",
    previous: "Previous",
    next: "Next",
    application: "Application",
    result: "Expected result",
    fix: "Troubleshooting",
    zoom: "Enlarge",
    status: "Service status",
    setup: "Use the API",
    answer: "Response",
    errors: "Possible errors",
    toc: "Contents",
    find: "Search for a status code, parameter or route. Combine a field name and the end of a route to narrow the results. You can omit optional fields. Only types that include null accept it as an explicit value.",
    instructions:
      "Using Bash, jq and cURL 7.82 or later, prepare a private directory and fictitious values. Use an existing test account. Write examples modify data on your chosen instance.",
    compatibility:
      "V1 clients. Version 1.3 keeps the /api/v1 paths and requests from version 1.2. Ordinary unfiled documents and conversations without extra restrictions keep their original fields. Treat absent tags as an empty list, folder_id and document_ids as null, and article, archived and include_subfolders as false. For the actual format and state use version.details ?? version in the version list and latest.details ?? latest in a document. A review is pending in V1 and has details.state=review. The state filter uses the actual state. GET versions/{version}/file returns identical bytes by default for the four V1 formats (pdf, docx, md, txt). Other formats report txt and download as published UTF-8 passages. Add ?original=true to request the source file. size refers to the original and Content-Length to the transfer. An unavailable or preview-only version returns 404 for both. Preserve every scope restriction returned with a conversation. If a client cannot interpret one, stop before resuming the conversation.",
    auth: "Run “Start a 12-hour session” and extract the variables below. After signing in, accepting an invitation or changing your password, keep the cookie and new csrf value together. Send both with every private write, using the X-CSRF-Token header for csrf.",
    params:
      "Export the variables in each command. Identifiers are UUIDs returned by the server. ORG_ID must match the active selection except for selection and platform operations. KIND is branches or teams. Omit PARENT_ID for a root branch. Obtain CONFIRMATION from .confirmation after previewing a move. TOKEN comes from an invitation and must never be logged.",
    settings:
      "Choose PROVIDER and MODEL from .providers in GET generation or embeddings for PURPOSE (generation or embedding). PUT providers/{purpose} adds a connection without changing the active model. The connected field contains names only. PUT generation accepts a connected provider without resubmitting its key. Use a dummy key only on an isolated instance. To replace it, change DEMO_KEY and repeat the same command. To remove it, use the dedicated deletion request. After saving, POST generation/models without a body returns the provider and approved models visible to this key. An empty list preserves your setting. The test requires a valid key for this purpose. No documents are sent. POST test and models under generation or providers/{purpose} require an active owner session. A key rotation, removal or change to the active model under test discards the result with 409 provider_changed. Read settings again before repeating a potentially billable test. Signing out during the check returns 404. PUT embeddings accepts two null values to restore the platform model. If indexed is true, explicitly confirm with reindex=true. Monitor job with GET embeddings. The pending and indexing states pause uploads. After cutover, job is null. For failed, read error and correct the problem before retrying or clear the job with DELETE embeddings/job. On index_busy, wait for indexing to finish.",
    lists:
      "Documents, versions and conversations accept offset (0) and limit (25 by default, at most 100). Filter documents by title, state, branch_id or team_id. Passages use offset with pages of 20. Hybrid search returns up to eight passages. A conversation returns the last 100 exchanges the member can still access.",
    fail: "Errors return a code field and an X-Request-ID. 400 invalid invitation, 401 session or credentials, 403 permission or CSRF, 404 unavailable resource, 409 conflict, 413 size, 422 data, 424 provider refusal (key_refused, listing_denied, generation_denied, provider_region, model_unavailable, provider_quota or provider_limit), 429 rate, 502 provider, 503 service. Health returns status.",
    articleExample: {
      title: "Python · Publish two article revisions",
      run: "Prepare two edits",
      setup:
        "From the repository root, after make install, run the command with Docker Compose. The disposable stack runs python -m examples.article with the test operator’s BASE_URL, EMAIL and PASSWORD. It checks the contract and creates an API team, an author and a reader without contribution rights.",
      resolve: "Resolve a conflict without overwriting changes",
      conflict:
        "Two tabs start on the same revision. The first adds a 15-minute response time. The second receives 409 draft_conflict. The script calls compare_draft, reads the current revision and retains both paragraphs before sending save_draft again. For real content, show both changes to the author before making a decision.",
      verify: "Check publication and access",
      publication:
        "The reader gets 15 minutes while the private draft says 5 minutes. Each publication returns 202. The script polls Location every two seconds for at most 60 seconds. Once version 2 is ready, check the 5-minute response time, the Astreinte anchor and the changed passage with compare_versions. The old citation is no longer available.",
      retry:
        "On 409, read the current revision before submitting. If indexing fails, check the diagnostic and the last published version. After removing the reader from the team, direct access to the article and citation returns 404 in the same session.",
    },
    transferExample: {
      title: "Python · From interrupted upload to citation",
      run: "Run on a disposable instance",
      setup:
        "From the repository root, after make install, use Docker Compose and the command below. It creates sample accounts, a Procédures folder for the API team and a batch of two files. The owner requires review of scans. OCR runs locally. The test models are deterministic.",
      resume: "Find the accepted parts",
      receipt:
        "The contributor signs out after the first part of Notice.png. After sign-in, read_upload shows received=[1] and missing=[2]. The script sends only the second part, then Prices.xlsx. It checks SHA-256 digests, previews both creations and repeats commit_import with the same Idempotency-Key.",
      verify: "Check two sources",
      source:
        "The script polls Location every two seconds for at most 60 seconds per wait. The report goes from review to published after correction and approval. Check the region on page 1, the 15-minute response time and cell D12 of Tarifs 2026 at 149 € HT. A reader outside the team receives 404 for the report and the evidence.",
      retry:
        "To repeat examples/transfer.py on the same stack before shutdown, run python -m examples.transfer with the test operator’s BASE_URL, EMAIL and PASSWORD. Each run creates a new organization. For 409, read the current revision. For 422, check the part and its digest. On timeout, check the report and processing status.",
    },
    python:
      "The Python walkthrough creates a sample organization and team, uploads, waits for indexing, asks a question and opens the cited file. It also checks denial for the owner outside the team. make test starts the disposable instance and runs the example. To repeat on that instance with its operator EMAIL and PASSWORD, run",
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

export function topics(lang: Lang): Topic[] {
  const c = copy[lang],
    s = referenceText[lang];
  return [
    {
      id: "setup",
      title: c.setup,
      sections: [
        {
          heading: s.prepare,
          text: [c.find, c.instructions],
          code: `umask 077
export BASE_URL=http://127.0.0.1:8417
export JAR=$(mktemp) OUT=$(mktemp)
export EMAIL=operator@example.com
export OWNER_EMAIL=owner@example.com MEMBER_EMAIL=member@example.com
read -rs PASSWORD && export PASSWORD`,
        },
        {
          heading: s.credentials,
          text: [c.auth],
          code: `export CSRF=$(jq -r '.csrf' "$OUT")
export ORG_ID=$(jq -r '.selected' "$OUT")`,
        },
        {
          heading: s.python,
          text: [c.python],
          code: "BASE_URL=http://127.0.0.1:18417 uv run --frozen python examples/administration.py",
        },
      ],
      links: [
        "health",
        "login",
        "session",
        "logout",
        "password",
        "preview_invitation",
        "accept",
        "access",
      ],
    },
    {
      id: "guide-interface",
      title: s.interfaceMap,
      sections: [{ text: [s.mapText] }],
      links: [],
    },
    {
      id: "guide-transfer-python",
      title: c.transferExample.title,
      sections: [
        {
          heading: c.transferExample.run,
          text: [c.transferExample.setup],
          code: "make example-transfer",
        },
        {
          heading: c.transferExample.resume,
          text: [c.transferExample.receipt],
        },
        {
          heading: c.transferExample.verify,
          text: [c.transferExample.source, c.transferExample.retry],
        },
      ],
      links: [
        "create_folder",
        "set_capture",
        "create_import",
        "start_upload",
        "read_upload",
        "upload_part",
        "complete_upload",
        "preview_import",
        "commit_import",
        "get_import",
        "import_report_json",
        "read_review",
        "show_region",
        "submit_review",
        "ask",
        "get_citation",
        "cited_row",
      ],
    },
    {
      id: "guide-article-python",
      title: c.articleExample.title,
      sections: [
        {
          heading: c.articleExample.run,
          text: [c.articleExample.setup],
          code: "make example-article",
        },
        {
          heading: c.articleExample.resolve,
          text: [c.articleExample.conflict],
        },
        {
          heading: c.articleExample.verify,
          text: [c.articleExample.publication, c.articleExample.retry],
        },
      ],
      links: [
        "create_draft",
        "read_draft",
        "save_draft",
        "compare_draft",
        "publish_article",
        "edit_article",
        "version_diagnostic",
        "read_article",
        "ask",
        "get_citation",
        "compare_versions",
        "update_member",
      ],
    },
    {
      id: "guide-errors",
      title: s.errors,
      sections: [{ text: [c.recovery, c.fail] }],
      links: ["session", "access", "health", "get_document", "get_citation"],
    },
    {
      id: "guide-client",
      title: s.client,
      sections: [{ text: [c.compatibility, c.lists] }],
      links: ["list_documents", "list_versions", "list_conversations"],
    },
    {
      id: "guide-access",
      title: s.access,
      sections: [{ text: [c.params, c.resources, c.selection] }],
      links: [
        "organizations",
        "create_organization",
        "renew_owner_invitation",
        "choose",
        "preference",
        "access",
        "read_directory",
        "create_node",
        "preview_move",
        "update_node",
        "delete_node",
        "invite",
        "revoke",
        "update_member",
        "defaults",
        "list_documents",
        "search",
        "ask",
        "list_conversations",
        "get_conversation",
        "delete_conversation",
        "delete_document",
      ],
    },
    {
      id: "guide-models",
      title: s.providers,
      sections: [
        {
          text: [c.settings],
          code: "export PROVIDER=Alpha MODEL=alpha PURPOSE=generation DEMO_KEY=fictional-value",
        },
      ],
      links: [
        "generation_settings",
        "configure",
        "discover_models",
        "test_connection",
        "remove_key",
        "connect_provider",
        "provider_models",
        "test_provider",
        "disconnect_provider",
        "organization_index",
        "change_index",
        "cancel_index",
        "embedding_options",
        "choose_embedding",
      ],
    },
    {
      id: "guide-folders",
      title: s.folders,
      sections: [{ text: [c.library, ...c.catalogue, c.filing, ...c.purge] }],
      links: [
        "list_folders",
        "folder_path",
        "create_folder",
        "rename_folder",
        "delete_folder",
        "list_tags",
        "document_access",
        "set_document_language",
        "list_facets",
        "update_tags",
        "preview_transfer",
        "move_resources",
        "update_archive",
        "preview_purge",
        "purge_archive",
        "list_documents",
        "upload_document",
        "search",
        "ask",
      ],
    },
    {
      id: "guide-files",
      title: s.files,
      sections: [
        {
          text: [c.capabilities, c.originalPolicy, c.formats],
          code: `export XLS_BASE64=$(openssl base64 -A -in Tarifs.xls)`,
        },
        {
          text: [c.integrity, c.cellIssues],
          code: `export SOURCE_FORMAT=msg
export SOURCE_BASE64=$(openssl base64 -A -in Support.msg)`,
        },
      ],
      links: [
        "upload_document",
        "replace_document",
        "retry_index",
        "preview_document",
        "download",
      ],
    },
    {
      id: "guide-imports",
      title: s.imports,
      sections: [
        {
          text: c.imports,
          code: `export REQUEST_ID=$(python3 -c 'from uuid import uuid4; print(uuid4())')
export PART=1
export PART_FILE=$(mktemp)
printf %s Atlas > "$PART_FILE"
export PART_SHA256=$(openssl dgst -sha256 -r "$PART_FILE" | cut -d ' ' -f1)
export ZIP_BASE64=$(openssl base64 -A -in Support.zip)
export ZIP_SHA256=$(openssl dgst -sha256 -r Support.zip | cut -d ' ' -f1)`,
        },
        {
          text: [
            lang === "fr"
              ? "Archive binaire · exécutez les trois dernières commandes pour chaque partie manquante. Commencez à 1."
              : "Binary archive · run the last three commands for each missing part. Start at 1.",
          ],
          code: `export REQUEST_ID=$(python3 -c 'from uuid import uuid4; print(uuid4())')
export PART=1 POSITION=1
export ARCHIVE_NAME=Atlas.tar.gz
export ARCHIVE_BYTES=$(wc -c < "$ARCHIVE_NAME" | tr -d ' ')
export ARCHIVE_SHA256=$(openssl dgst -sha256 -r "$ARCHIVE_NAME" | cut -d ' ' -f1)
export PART_FILE=$(mktemp)
dd if="$ARCHIVE_NAME" of="$PART_FILE" bs=1048576 skip=$((PART-1)) count=1
export PART_SHA256=$(openssl dgst -sha256 -r "$PART_FILE" | cut -d ' ' -f1)`,
        },
      ],
      links: [
        "get_import_limits",
        "set_import_limits",
        "ingestion_capabilities",
        "list_imports",
        "create_import",
        "create_archive_import",
        "expand_archive",
        "import_zip",
        "get_import",
        "add_import_items",
        "remove_import_item",
        "list_import_items",
        "import_report_json",
        "import_report_csv",
        "start_upload",
        "read_upload",
        "upload_part",
        "complete_upload",
        "abandon_upload",
        "preview_import",
        "commit_import",
        "submit_item",
        "cancel_import",
        "forget_import",
      ],
    },
    {
      id: "guide-ocr",
      title: s.recognition,
      sections: [
        { text: [c.capture, ...c.review, ...c.corrections, ...c.reread] },
      ],
      links: [
        "get_capture",
        "set_capture",
        "read_review",
        "show_region",
        "submit_review",
        "open_review_copy",
        "start_recognition",
        "compare_recognition",
        "recognition_original",
        "decide_recognition",
        "list_corrections",
        "correction_region",
        "upload_document",
        "replace_document",
        "get_citation",
        "get_document",
        "list_versions",
      ],
    },
    {
      id: "guide-articles",
      title: s.articles,
      sections: [
        {
          text: c.articles,
          code: `export MARKDOWN_FILE=Atlas.md
export MARKDOWN_SHA256=$(openssl dgst -sha256 -r "$MARKDOWN_FILE" | cut -d ' ' -f1)
export IMAGE_BASE64=$(openssl base64 -A -in Atlas.png)
export IMAGE_SHA256=$(openssl dgst -sha256 -r Atlas.png | cut -d ' ' -f1)`,
        },
      ],
      links: [
        "list_article_templates",
        "parse_article_paste",
        "document_reference",
        "resolve_reference",
        "list_drafts",
        "create_draft",
        "import_markdown",
        "export_markdown",
        "read_draft",
        "upload_illustration",
        "draft_illustration",
        "save_draft",
        "declare_attachment",
        "upload_attachment",
        "attachment_status",
        "preview_attachment",
        "download_attachment",
        "approve_attachment",
        "remove_attachment",
        "list_reviewers",
        "request_review",
        "list_reviews",
        "read_article_review",
        "review_illustration",
        "comment_article",
        "close_article_review",
        "compare_draft",
        "copy_draft",
        "publish_article",
        "read_article",
        "article_illustration",
        "edit_article",
        "discard_draft",
      ],
    },
    {
      id: "guide-index",
      title: s.index,
      sections: [{ text: [c.async, c.fileReplay, ...c.diagnostics] }],
      links: [
        "ingestion_queue",
        "version_diagnostic",
        "version_blocks",
        "version_pages",
        "retry_index",
        "get_document",
        "upload_document",
        "replace_document",
      ],
    },
    {
      id: "guide-versions",
      title: s.versions,
      sections: [{ text: [c.versioning, c.fileReplay, c.notes] }],
      links: [
        "list_versions",
        "read_version_note",
        "update_version_note",
        "compare_versions",
        "restore_version",
        "replace_document",
        "delete_document",
      ],
    },
    {
      id: "guide-reviews",
      title: s.reviews,
      sections: [{ text: c.maintenance }],
      links: [
        "list_maintenance",
        "read_maintenance",
        "list_contributors",
        "schedule_maintenance",
        "confirm_review",
        "expire_document",
        "delete_document",
      ],
    },
    {
      id: "guide-search",
      title: s.retrieval,
      sections: [
        {
          text: [
            c.relevance,
            c.answerRecovery,
            c.answerConflict,
            c.locations,
            c.mboxParts,
            c.outlookParts,
            c.emlParts,
            c.ditaLinks,
            c.ditaSections,
            c.xmlElements,
            c.sourceFiles,
            c.logSources,
            c.structuredFiles,
            c.handbookFiles,
            c.webPages,
            c.markdownFiles,
            c.plainText,
            c.latex,
            c.visio,
            c.drawio,
            c.diagram,
            c.pdfScan,
            c.pdfFields,
            c.pdfTables,
            c.pdfColumns,
            c.row,
            c.binaryWorkbook,
            c.numbersWorkbook,
            c.wordSection,
            c.slideTable,
            c.slidePictures,
            c.wordPictures,
          ],
        },
        { heading: s.checks, text: [c.checks] },
      ],
      links: [
        "search",
        "ask",
        "get_citation",
        "cited_section",
        "cited_references",
        "cited_row",
        "create_search_check",
        "list_search_checks",
        "get_search_check",
        "run_search_check",
        "delete_search_check",
        "rename_document",
        "change_index",
        "preview_document",
        "compare_versions",
        "list_conversations",
        "get_conversation",
        "delete_conversation",
      ],
    },
  ];
}

type Chapter = {
  id: string;
  title: string;
  role: string;
  terms: string;
  group?: string;
  method?: string;
};

function apiChapters(lang: Lang, guides: Topic[]): Chapter[] {
  const labels = referenceText[lang],
    groups = new Map(Object.entries(labels.operationGroups));
  return [
    ...guides.map(({ id, title, sections }, i) => ({
      id,
      title,
      role: "guide",
      group: i === 0 ? labels.topics : undefined,
      terms: sections.flatMap((s) => [s.heading, ...s.text, s.code]).join(" "),
    })),
    ...operations.map((op) => ({
      id: op.id,
      title: op[lang],
      role: op.role,
      group: groups.get(op.id),
      method: op.route.split(" ")[0],
      // Common error statuses are explained in guide-errors. Indexing the same
      // list on every endpoint would drown out that explanation.
      terms: [
        op.id,
        op.operationId,
        op.route,
        ...op.inputs.map((field) => field.name),
        op.output,
        op.status,
        op.status === "202" ? labels.tracking + " Location Retry-After" : "",
      ].join(" "),
    })),
  ];
}

function Book({ api }: { api: boolean }) {
  const { lang, t, number } = useText(),
    c = copy[lang],
    tasks = lang === "fr" ? fr : en;
  const [map, filterMap] = useState(initialMap);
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
  const guides = api ? topics(lang) : [];
  const groups = new Map(Object.entries(c.groups));
  const chapters: Chapter[] = api
    ? apiChapters(lang, guides)
    : tasks.map((item) => ({
        ...item,
        terms: Object.values(item).join(" "),
        group: groups.get(item.id),
      }));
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
    next = chapters[index + 1],
    task = tasks.find((x) => x.id === chapter.id),
    topic = guides.find((x) => x.id === chapter.id),
    op = operations.find((x) => x.id === chapter.id);
  function role(r: string) {
    if (r === "guide") return referenceText[lang].guide;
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
                    !api && number(i + 1) + ". "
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
            {!api && number(index + 1) + ". "}
            {chapter.title}
          </h1>
          {api ? (
            op ? (
              <>
                <code>{op.route}</code>
                {op.inputs.length > 0 && (
                  <>
                    <h3 id="parameters">{c.parameters}</h3>
                    <ParameterList operation={op} />
                  </>
                )}
                <h3>cURL</h3>
                <pre>{op.curl}</pre>
                <h3>{c.answer}</h3>
                <code>
                  {op.status} · {op.output}
                </code>
                {op.status === "202" && <JobTracking operation={op} />}
                <OperationInfo operation={op} />
                <h3>{c.errors}</h3>
                <p>
                  {op.errors.join(", ")} ·{" "}
                  <a href="#guide-errors">{c.errorLink}</a>
                </p>
                <h3>{referenceText[lang].topics}</h3>
                <ul className="guideLinks">
                  {guides
                    .filter(
                      (guide) =>
                        guide.id !== "guide-errors" &&
                        guide.links.includes(op.id),
                    )
                    .map((guide) => (
                      <li key={guide.id}>
                        <a href={"#" + guide.id}>{guide.title}</a>
                      </li>
                    ))}
                </ul>
              </>
            ) : topic?.id === "guide-interface" ? (
              <InterfaceMap role={role} filter={map} update={filterMap} />
            ) : (
              topic && <TopicPage topic={topic} />
            )
          ) : task ? (
            <Procedure task={task} />
          ) : null}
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

export function Guide({ api, lang }: { api: boolean; lang: Lang }) {
  return (
    <Language.Provider value={lang}>
      <Book api={api} />
    </Language.Provider>
  );
}
