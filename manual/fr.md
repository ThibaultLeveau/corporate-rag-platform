# Exploitation

<!-- architecture -->
## Architecture et flux

Le navigateur charge React depuis FastAPI. Les requêtes JSON passent par /api/v1. SQLAlchemy ouvre une transaction par requête sur PostgreSQL 17 avec pgvector. L’image sert le client compilé et garde le manuel hors du répertoire statique. Le volume /private-files est privé. Le service worker partage le code, la base et le volume avec l’API. Aucune clé de génération ne sert aux embeddings.

<!-- data -->
## Données et concurrence

Un compte users a une adresse unique. memberships porte le rôle, la suspension et la langue par organisation. sessions conserve l’empreinte d’un identifiant aléatoire pendant 12 h, la sélection et la protection CSRF. invitations contient une empreinte et expire en 48 h. La consommation et la création de l’appartenance sont atomiques. Une tentative échouée ne consomme pas le lien. attempts limite les essais par fenêtre d’une minute.

Les clés étrangères composées de branches, teams, assignments et grants garantissent le cloisonnement. Les mutations verrouillent l’organisation avant de relire le rôle. La prévisualisation calcule la différence des ancêtres de toutes les équipes de chaque membre actif. Un changement des effets invalide la confirmation. Les cycles et suppressions d’éléments utilisés sont refusés.

<!-- rights -->
## Contrôles d’accès

Le premier opérateur est créé une seule fois en local. Il crée les organisations et invite leur premier responsable, sans accès métier implicite. Ce manuel est réservé à sa session sur l’URL directe /docs/technique?lang=fr ou ?lang=en. Le serveur vérifie le rôle à chaque lecture et interdit le cache partagé. Aucune ressource externe.

Le responsable actif gère les modèles, les connexions, les clés, la langue et le nom de sa seule organisation active. Un administrateur gère membres, délégations, invitations, branches et équipes sans pouvoir modifier le rôle de responsable. Un membre voit ses accès et règle sa langue. La suspension laisse ses autres organisations intactes. L’accès effectif à une branche exige une équipe rattachée ou descendante. Un rôle élevé ou une délégation n’ouvre aucune équipe restreinte. Les sessions restent soumises aux contrôles serveur.

En cas de refus, relevez `X-Request-ID` et le statut HTTP. Rapprochez-les des champs `request`, `status` et `reason` du journal sans recueillir le cookie ni le jeton. Vérifiez la session pour `401 unauthorized`, le couple cookie et jeton pour `403 csrf` et le rôle pour `403 forbidden`. Conservez le même périmètre après `404 not_found`.

Sur une instance jetable, `make check` compare le contrat servi à la référence et rejoue les requêtes privées sans session et après déconnexion. Il vérifie aussi les écritures sans jeton et les appels vers une autre organisation avec les identifiants des exemples. Chaque refus doit avoir un identifiant distinct et interdire la mise en cache.

<!-- config -->
## Configuration et secrets

Exécuter `make init` une fois. Protéger .env en mode 600. DB_PASSWORD protège la base dédiée. ENCRYPTION_KEY est une valeur hexadécimale de 32 octets générée hors base. La sauvegarder dans un coffre distinct. AES-256-GCM lie chaque clé à l’organisation, au fournisseur et à son adresse exacte. Ne pas régénérer ce secret sur une installation existante. Si l’adresse change ou si le secret est perdu, le responsable doit remplacer la clé. Un retrait désactive la génération dès le prochain appel.

Après sauvegarde, exécuter `make enable-providers` si les trois services sont autorisés, puis redémarrer l’API et le worker avec la même configuration. La commande complète uniquement les variables absentes. AI_PROVIDERS accepte une liste JSON de noms parmi OpenAI, Mistral et Claude. OpenAI et Mistral utilisent Chat Completions et Embeddings. Claude utilise Messages avec les en-têtes x-api-key et anthropic-version et ne propose ici que la génération. Les adresses officielles sont fixes. Une entrée personnalisée du même nom dans GENERATION_PROVIDERS reste prioritaire pour la génération. Limiter la liste des modèles selon les contrats souscrits.

La migration 0004 conserve les colonnes provider, model et sealed_key de la clé de génération active et leurs données authentifiées. Un changement de fournisseur déplace uniquement le chiffré, dans la même transaction, vers ou depuis provider_keys. Chaque connexion est liée à une organisation, un usage et une destination. Le worker reçoit EMBEDDING_ENCRYPTION_KEY (32 octets hexadécimaux distincts), jamais ENCRYPTION_KEY. Sauvegarder les deux hors base. Après un retrait, l’usage concerné reste bloqué sans repli. Pour vérifier ou renouveler une connexion, le responsable ouvre Paramètres → Fournisseurs.

GENERATION_PROVIDERS est un objet JSON vide par défaut. Définir les adresses HTTPS complètes et les identifiants de modèles acceptés par chaque fournisseur compatible Chat Completions. Le champ token_field vaut max_tokens ou max_completion_tokens. Les redirections et les proxys d’environnement sont désactivés. Le délai total du test est de 12 s. Aucun repli. Exemple fictif dans .env.example.

À l’ouverture des paramètres ou après enregistrement, le responsable déclenche POST generation/models, limité à 12 appels par minute par organisation. Le serveur remplace le suffixe /chat/completions, /messages ou /embeddings par /models à la même adresse HTTPS et effectue un GET avec la clé liée. Limites de 12 s et 1 Mio. Il conserve les identifiants approuvés présents dans data, sauf incompatibilité explicite avec le chat. Si la liste est inaccessible, le catalogue local reste disponible avec un avertissement. La détection ne modifie aucun réglage. Le test de génération reste distinct, limité à 6 appels par minute. En cas de 424, vérifier le code interne reason du journal pour distinguer authentification, droits, région, modèle, quota et fréquence. Ne jamais collecter la réponse brute.

<!-- ingestion -->
## Bibliothèque et indexation

Chaque version conserve dans `versions.sha256` l’empreinte des octets reçus. Le navigateur calcule aussi la sienne avant l’encodage. Une différence à la réception produit `checksum_mismatch` (422) sans création de version. Les anciens clients restent compatibles. Ne jamais journaliser les empreintes des fichiers.

Le worker contrôle la taille et l’empreinte avant extraction, puis vérifie la file sous verrou avant publication. Il synchronise le fichier temporaire privé, le relit et le renomme sur le même volume avant de valider la transaction. Un bail repris efface la copie partielle. La purge retire les deux chemins. En cas de `integrity_failed`, remplacer le fichier à partir d’une copie vérifiée. Une relance à l’identique est refusée (409). Le téléchargement autorisé vérifie à nouveau les octets et refuse toute différence (503). Comparer la base et le volume à la dernière sauvegarde fiable, sans recalculer la référence sur le fichier suspect.

La migration 0003 ajoute documents, versions, passages et la file de purge. Les clés étrangères composées limitent les rattachements à une organisation. Une audience sans identifiant signifie organisation. Un seul identifiant de branche ou d’équipe peut être renseigné. La contribution exige une délégation sur cette audience et sa lecture effective, sauf pour la gestion des publications communes par les administrateurs.

L’import historique accepte un fichier de 8 Mio maximum encodé en base64 par requête. Après validation initiale, la transaction conserve temporairement le contenu dans versions.pending. Le processus worker réclame une version par FOR UPDATE SKIP LOCKED et vérifie l’auteur. Un sous-processus isolé sans réseau lit la couche texte du PDF, les conteneurs bureautiques et les formats textuels. Il refuse les fichiers chiffrés, les XML avec DTD et les fichiers sans texte exploitable. Limites de 300 pages ou diapositives, 160 000 caractères indexés, 1 200 passages, 8 s de CPU et 12 s au total hors PDF et images, 768 Mio sous Linux. Les passages de 550 caractères au maximum respectent les titres, les paragraphes et les fins de phrase. En cas de coupe forcée, le recouvrement reste limité à 55 caractères à l’intérieur du même bloc.

Le bail expire après trois minutes. Le traitement vérifie les droits avant chaque lot, borne les tentatives automatiques à trois et rejette un bail périmé. Sous verrou, il écrit le fichier sous un UUID opaque, insère les passages et publie le numéro de version en une transaction. Une erreur laisse l’ancienne publication en place. La suppression enlève les lignes dérivées et les tours dépendants dans la transaction et alimente file_purges. Le worker retire les fichiers avant de valider la purge. Vérifier la file et le volume après un incident.

<!-- imports -->
## Centre d’import, sécurité des archives et quotas

Un lot appartient à un membre, une organisation et une audience. L’API vérifie à chaque lecture ou mutation la session, l’organisation sélectionnée, les droits de lecture et de publication, le dossier et ses parents. La liste s’appuie sur les mêmes filtres avant les compteurs. Seul l’auteur retrouve son suivi. Une attribution du même rôle à un autre compte ne donne pas les reçus de l’auteur. La suppression d’une version retire son reçu. Le transfert d’audience purge les lignes liées et les lots ancrés au dossier transféré. Un dossier archivé et ses lots restent invisibles pendant l’archivage.

Depuis 0025, les sélections locales, y compris une image collée, passent par le contrôle des chemins avant lecture. Le serveur normalise en NFC et exclut aussi dans un ZIP les éléments masqués, les fichiers de verrouillage, les copies temporaires et les métadonnées de répertoire. Vérifier `skipped` et `excluded`. Une extension admise reste soumise au contrôle du type réel.

`import_batches` distingue désormais les identifiants de création par source, auteur et organisation. Sur un lot de fichiers en réception, `import_additions` conserve l’empreinte des ajouts par clé et par auteur jusqu’à la purge du lot. L’édition vérifie le droit courant et le chemin sous verrou, puis invalide la simulation. Un retrait libère la réservation et planifie la purge du fichier, sans réutiliser sa position. Vérifier le nombre de tâches de purge en attente si le volume reste occupé. Sur 409 ou 413, relire le lot et les limites. Au bout de 24 h ou de 500 positions cumulées, créer un autre lot.

Avant 0025, arrêter les écritures et le worker, sauvegarder les deux volumes ensemble et exécuter `alembic upgrade head`. Redémarrer à version identique et contrôler la santé, la reprise et un ajout sur un nouveau lot. Les lots existants restent reprenables avec `last_position=500` car des positions ont pu disparaître. `alembic downgrade 0024` refuse de perdre les reçus d’ajout ou de fusionner deux identifiants de création identiques entre sources. Dans ces cas, restaurer la paire sauvegardée et la version précédente.

Depuis 0024, l’auteur d’un lot peut simuler les décisions d’un sous-ensemble après un dépôt privé, sans appeler de modèle. La recherche d’une collision confronte l’audience exacte, le dossier et la publication accessible. Un titre commun à deux extensions du même dossier déclenche un choix. Le contenu d’un fichier n’est jamais déduit du titre. Le plan distingue OCR probable sur une image et besoin à examiner page par page sur un PDF. L’aperçu ne préjuge ni du résultat du parseur ni de la revue.

Une ligne de `import_previews` par lot porte un UUID aléatoire valable dix minutes et l’empreinte des décisions, de l’auteur, du chemin, des limites, des octets vérifiés et des cibles versionnées. Une nouvelle simulation remplace la précédente. Pendant la confirmation, le verrou d’organisation protège la relecture des droits, des correspondances et des quotas, la consommation de cet aperçu, la création des dossiers et la mise en file. Un refus tardif annule l’ensemble. `import_confirmations` lie la clé d’idempotence à l’auteur et à l’organisation. Le retrait du lot efface aussi ces reçus. Une requête identique conserve ses identifiants, même si les états ont progressé. Elle contrôle encore la visibilité de chaque ligne.

En cas de réponse perdue, rejouer la même confirmation avec la même clé ou relire le lot avec le compte de l’auteur. Sur 409, vérifier si une autre simulation ou version existe et relire le quota. Sur 503, contrôler l’intégrité du volume avant tout nouvel envoi. Ne jamais journaliser chemins, clés, contenu ou aperçu. `tests/test_import_preview.py` altère le deuxième fichier et vérifie que le premier reste privé, sans dossier créé. `make measure-imports` simule le lot de cent fichiers, contrôle la collision « Notice », confirme puis rejoue la confirmation et compare les identifiants. Les mesures de la révision 0023 décrivent la soumission par ligne.

Avant 0024, suspendre les écritures et le worker, sauvegarder les deux volumes ensemble et lancer `alembic upgrade head`. Redémarrer les services de la même version. Vérifier la santé et une simulation avec le compte de test. `alembic downgrade 0023` invalide les simulations et refuse toute perte de reçu. En présence de reçus, restaurer les sauvegardes appariées avec la version antérieure.

En 0023, `versions.disk_original` identifie une version qui possède déjà son fichier sur le volume privé. Une confirmation réussie transfère la clé de stockage et sa réservation dans la transaction de création. Le changement d’état libère le dépôt sans purger ce fichier. Les octets de ces originaux ne passent pas par `pending`. Une version de remplacement invalide le traitement précédent et place son éventuel fichier inachevé en purge. Restaurer une version donne une clé indépendante. Le worker copie et vérifie les blocs de 1 Mio sous le verrou de publication. Les téléchargements contrôlent le SHA-256 avant les en-têtes puis chaque bloc avec la session et la version courantes. Une perte de droit interrompt le flux. Elle ne rappelle pas les octets déjà reçus.

Le plafond d’organisation peut atteindre 64 Mio dans le centre d’import pour les PDF et les images PNG, JPEG, TIFF, BMP ou WebP. Les parseurs utilisent l’entrée standard repositionnable du processus isolé. Les autres formats et l’API historique restent limités à 8 Mio par fichier. Les plafonds de pages, pixels et caractères restent actifs. En cas de refus, comparer `limits.file_mib`, `inline_mib` et `large_formats` de la liste des imports, puis le quota et le diagnostic de la version. Vérifier la file de purge et la place physique avant toute augmentation.

Pour migrer, arrêter les écritures et le worker, sauvegarder ensemble PostgreSQL et les fichiers privés, puis appliquer `alembic upgrade head`. Après redémarrage, soumettre un PDF de test et vérifier la source, la relecture et le téléchargement. À la restauration, inclure les originaux sur disque en attente, en revue et en échec, ainsi que les dépôts incomplets. `alembic downgrade 0022` est bloqué si une version ou une ligne dépasse 8 Mio, si une version sur disque reste non publiée ou si un plafond dépasse 8 Mio. Restaurer alors les deux volumes avec le code précédent.

En 0022, `upload_sessions` réserve la taille de chaque dépôt auprès d’une seule ligne de manifeste. Chaque opération reprend le verrou d’organisation, vérifie l’auteur, les droits et la durée de vie du lot. Le volume privé contient un fichier opaque de mode 0600. Les parties occupent des intervalles fixes de 1 Mio, sauf la dernière. Le serveur compare les empreintes, synchronise le fichier et son répertoire sur disque puis valide le reçu dans `upload_parts`. Le navigateur attend au plus trois réponses à la fois. Seuls les octets acquittés comptent. La vérification finale relit le flux et bloque un type incohérent avant tout appel d’inférence. Seule la confirmation crée une version, sous le quota courant.

En cas d’interruption, relire les parties manquantes via l’API du compte d’essai, comparer le compteur à la somme des tailles acquittées et renvoyer uniquement ces parties manquantes. Contrôler que le relais conserve Content-Length et X-Part-SHA256. Le corps binaire doit arriver en 25 s et ne peut dépasser 1 Mio. Pour une erreur disque, vérifier l’espace libre, les droits du volume et la file de purge. Après une erreur d’intégrité, conserver les versions publiées et demander à l’auteur d’effacer le dépôt puis de rattacher l’original. Vérifier la libération de la réservation et le passage du worker sur `file_purges`. Ne jamais modifier les reçus à la main.

Avant 0022, arrêter les écritures et le worker. Sauvegarder base et volume privé au même instant, lancer `alembic upgrade head`, redémarrer les services de la même version et tester une interruption sur un lot fictif. Une restauration inclut les fichiers incomplets et leurs reçus. Un dépôt sans partie peut ne pas avoir de fichier. Pour revenir à 0021, finir ou abandonner les dépôts, attendre la purge et arrêter les services. Vérifier que `SELECT count(*) FROM upload_sessions` renvoie zéro avant `alembic downgrade 0021`. Sinon restaurer les deux sauvegardes avec le code antérieur.

Pour vérifier un rapport, comparez `items`, `report.json` et `report.csv` sur un lot fictif stable avec le même `view`. Relisez le filtre après un transfert. L’API recalcule les droits à chaque lecture, filtre avant pagination, limite les deux exports ensemble à 30 par compte et par minute et ne stocke aucune copie. Les compteurs de pages excluent les pages sans texte. Le temps porte sur les phases mesurées de la version. Un changement d’état entre requêtes peut expliquer une différence. Pour enquêter, utilisez le numéro de corrélation sans joindre de chemin ni de rapport au journal.

Pour limiter le risque de [formules dans un fichier CSV](https://owasp.org/www-community/attacks/CSV_Injection), seul le chemin accepte du texte libre. Le préfixe `./` empêche un caractère de formule en tête et l’encodage pour cent protège les séparateurs. Les autres champs sont numériques ou issus de listes fermées. Ne réinjectez pas le chemin décodé dans un tableur. En cas d’incident, retirez les copies téléchargées des espaces partagés. Une révocation ne peut pas les rappeler.

En cas d’arrêt d’un worker, examiner le signal de vie, les droits et la file. Un travail en indexation conserve son bail trois minutes. Après expiration, un autre worker peut le reprendre. Vérifier `runs`, la phase et la présence d’une seule version publiée. Une nouvelle prise invalide l’ancien bail. Un envoi confirmé ne doit jamais être dupliqué. Après trois tentatives interrompues, corriger la cause et relancer explicitement la seule ligne récupérable.

Une annulation avec `include_processing=true` libère les dépôts privés en attente et retire le bail des versions en cours de l’auteur. La version passe en échec `import_cancelled` et le lot compte la ligne comme ignorée. L’original conservé permet une relance ciblée et continue d’occuper le quota. Un fichier protégé ou illisible exige une version corrigée. Ne jamais modifier les baux en exploitation. La version précédente du service ne distingue pas ces motifs d’arrêt. Terminer ou reprendre les traitements avant de revenir au logiciel précédent.

`make check` lance `tests.import_drill` uniquement dans le projet Compose éphémère. Le test coupe une session après 1 Mio du scan, la rouvre puis bloque l’insertion après OCR. Il vérifie l’identité du conteneur de test avant de l’arrêter brutalement. Seule l’échéance du bail synthétique est avancée en base avant le redémarrage. Vérifier deux prises du scan, la lecture de « 15 minutes », les deux homonymes, une reprise séparée, un doublon ignoré et deux refus de relance. Les deux exports doivent contenir sept lignes et les six originaux confirmés une seule version chacun.

`import_batches` associe request_id à l’empreinte de la demande, par auteur et organisation. Les envois directs V1 produisent aussi un reçu personnel. `import_items` lie chaque position au chemin NFC, à la taille et au SHA-256. Une position ne peut créer qu’une version. Le verrou d’organisation sérialise quota, choix du dossier et ajout de version. Les collisions sont cherchées dans le dossier et l’audience exacts. L’identifiant et le numéro de version attendus doivent encore correspondre pour un remplacement. Une erreur de quota annule aussi la création des sous-dossiers.

`unpack.py` ouvre uniquement les octets transmis, en mode Python isolé, sans déployer l’archive sur le système de fichiers. Deux processus au plus par instance API, 4 secondes CPU, 8 secondes au total, 256 Mio d’espace virtuel sous Linux. ZIP non chiffré, compression Deflate ou stockage simple, 8 Mio à réception, 32 Mio après décompression, 1 500 entrées dont au plus 500 fichiers. Au-delà de 64 Kio, refuser une expansion supérieure à 200 fois la taille compressée par fichier. Refuser les redirections de chemin, les liens, les noms ambigus et les chemins au-delà de douze niveaux de dossiers. La lecture contrôle le CRC. Un ZIP interne ordinaire ne devient pas un document. Les paquets bureautiques passent leur propre analyse isolée. Conserver les protections des parseurs lors des mises à jour.

Seul le responsable actif règle `organizations.import_limits`. Par défaut, 8 Mio par fichier, 250 fichiers et 256 Mio par lot, 5 120 Mio par organisation. Le compteur logique additionne les tailles déclarées et vérifiées des versions, y compris versions remplacées, échouées et archivées, et les octets des membres ZIP valides en attente. Les fichiers locaux sont réservés dès l’ouverture du dépôt. La réservation du dépôt ou du ZIP est libérée dans la transaction qui crée la version. Prévoir séparément l’espace physique pour PostgreSQL, les vecteurs, les journaux de transactions, les fichiers temporaires et les sauvegardes. Une réduction sous l’usage courant bloque les prochains dépôts et les restaurations qui créent une version. Elle ne supprime rien.

Le worker délaisse les lots verrouillés et reprend le nettoyage au passage suivant. Les lignes en attente expirent après 24 h, le suivi après 30 jours. L’API refuse la reprise hors délai même si le worker est arrêté. Les lots ne sont jamais publiés en bloc à l’insu du contributeur. Les documents déjà envoyés conservent leur travail indépendant. Pour diagnostiquer une saturation, consulter les agrégats suivants sur l’instance autorisée, vérifier le battement du worker et corréler les identifiants de requête. Ne recopier ni nom, ni chemin, ni contenu, ni empreinte dans les journaux.

```sql
SELECT state, count(*), sum(size) FROM import_items GROUP BY state;
SELECT count(*) FROM import_batches WHERE created < now() - interval '30 days';
```

En cas de 409, vérifier les quotas et actualiser la cible en cas de conflit. Après un incident, relire les positions du lot avant renvoi. Après restauration, vérifier les deux agrégats, les empreintes des éléments repris, l’accès de l’auteur et le refus depuis une équipe sœur.

<!-- articles -->
## Articles, brouillons et illustrations

Le client charge Tiptap à l’ouverture de l’éditeur ou du lecteur. Les extensions de base, de table, d’image et de Markdown s’appuient sur ProseMirror pour les sélections et l’historique de saisie. Elles sont verrouillées ensemble dans le client. Le serveur réutilise markdown-it-py pour contrôler la structure et Pillow pour décoder et réencoder les images sans métadonnées. Le navigateur colle du texte brut et ne résout que des références media/ suivies d’une empreinte de 64 chiffres hexadécimaux vers les routes authentifiées de la ressource active. Aucun brouillon ni contenu d’image n’est écrit dans le stockage local du navigateur.

`article_drafts` lie l’organisation, l’auteur, l’audience, le dossier et éventuellement le document avec sa version de base. Contrôler les droits de lecture et de publication, y compris pour le responsable. Une révision personnelle par document, 100 brouillons par personne et organisation. Les mises à jour portent un numéro de révision. Une répétition exacte après perte de réponse rend l’état déjà enregistré. Une révision divergente entraîne un conflit. Une autre version déposée entre-temps empêche la soumission. Le client garde le texte local en cas de coupure et propose de recharger après un conflit. Une révocation arrête les lectures suivantes. L’archivage masque les brouillons associés. Un déplacement du document dans la même audience suit le dossier, un changement d’audience purge ses révisions privées. Les brouillons de nouveaux articles d’un dossier transféré ou supprimé reviennent à la racine de leur audience initiale. Vérifier la destination avant de soumettre.

`draft_images` stocke jusqu’à 12 PNG par brouillon. Une entrée PNG, JPEG ou WebP respecte 2 Mio, 12 millions de pixels et 12 000 pixels par côté. Le processus isolé refuse les animations, applique l’orientation puis réduit le grand côté à 1 920 pixels au maximum. Le résultat est limité à 2 Mio. Deux validations simultanées par instance API, 8 s CPU et 768 Mio d’espace virtuel sous Linux, délais réels de 10 s pour la conversion et 12 s pour l’article. Ne jamais journaliser texte, empreinte ou chemin d’image. Les octets de Markdown et les PNG, même retirés du texte, restent décomptés jusqu’à l’abandon ou la soumission. Contrôler le volume des brouillons sans en extraire le contenu.

```sql
SELECT count(*),sum(octet_length(markdown)) FROM article_drafts;
SELECT count(*),sum(octet_length(content)) FROM draft_images;
```

La publication incorpore les images présentes dans le Markdown. L’original vérifié passe par la file des versions. La libération du brouillon, de ses images et de leur quota est transactionnelle avec la mise en file. Sur refus de validation humaine, un contributeur de l’audience peut reprendre le texte soumis via Modifier l’article. Le worker extrait les titres, le texte alternatif et les cellules, sans intégrer le contenu binaire aux passages. La restauration utilise les mêmes octets. Vérifier la publication active à chaque lecture, y compris pour l’image et la citation. Après restauration des volumes, rouvrir l’édition publiée et le brouillon de son auteur, vérifier l’empreinte des deux images et les refus depuis une autre équipe.

<!-- structured -->
## Extraction structurée

Les modules packages, ooxml et odf ouvrent uniquement les parties nécessaires en mémoire. Les archives sont limitées à 1 500 entrées et 32 Mio décompressés, sans doublons de noms, chemins relatifs sortants, liens symboliques, projets VBA ni contrôles ActiveX. Les relations internes déterminent les feuilles et l’ordre des diapositives. Les répétitions vides ODS déplacent les coordonnées sans produire de texte. Seule la valeur enregistrée de la cellule est lue. Aucune formule n’est recalculée. Les notes de présentation et les feuilles Excel déclarées masquées sont ignorées à l’indexation. Ces exclusions ne protègent pas un secret dans l’original, que tout lecteur autorisé peut télécharger.

Les textes utilisent UTF-8 ou UTF-16 et UTF-32 avec marque d’ordre des octets. La normalisation NFC s’applique après décodage. Les tableaux CSV et TSV exigent des lignes de largeur constante. L’indexeur conserve les en-têtes et le libellé de ligne avec chaque valeur. EML sélectionne le corps texte ou HTML, sans pièce jointe. Le lecteur HTML ignore scripts, formulaires et styles. XML et DITA ne résolvent ni entités externes ni références distantes. JSON, JSONL, TOML et INI sont validés avant découpage. Les journaux, le code et YAML sont lus comme du texte. Les types supportés sont définis dans `service/blocks.py`, contrôlés par OpenAPI et exercés dans `tests/test_formats.py`.

La colonne JSONB nullable `passages.location` est attachée à la même version et à la même audience que le texte. Les coordonnées commencent à 1 et identifient la feuille et la cellule, la diapositive ou l’intervalle de lignes. Les anciens passages restent inchangés. Pour un mauvais repère, comparer le fichier téléchargé et la citation de la version courante sur l’instance de test. Vérifier la feuille, l’ordre et la dernière valeur enregistrée avant remplacement. Pour `parser_limit`, fractionner le contenu. Aucun détail du document ne doit figurer dans le journal.

<!-- publications -->
## Manuels et correspondance

La migration 0018 ajoute quatre formats aux versions. Le parseur isolé applique toujours les plafonds de taille, de durée, de mémoire et de passages. Aucun lien externe n’est ouvert. Pour un texte UTF-16 ou UTF-32, la marque d’ordre des octets est obligatoire. Une séquence invalide entraîne un refus. Les contenus déjà publiés doivent passer par une nouvelle version pour changer d’extraction.

- Pour DITA et DITAMAP, vérifier la racine et le titre. Une déclaration publique OASIS usuelle est retirée avant analyse. Aucune DTD n’est chargée. Les entités déclarées, les sous-ensembles internes et une profondeur supérieure à 64 sont refusés. Les étapes et blocs de code gardent leur ordre. Les renvois vers d’autres sujets restent sans résolution. Importer les sujets dans le périmètre approprié.
- Pour EPUB, vérifier le type en tête du ZIP, le conteneur, le manifeste et l’ordre de lecture. Un seul livre et jusqu’à 500 références de lecture. Le lecteur suit seulement les chapitres XHTML locaux et linéaires. Il exclut la navigation et refuse les entrées chiffrées et les chemins sortants. Un titre de chapitre identifie la section. Un document XHTML autonome doit porter l’espace de noms XHTML. Le lecteur statique exclut les scripts et objets.
- Pour MSG, `olefile` ouvre le conteneur OLE en mémoire. Le lecteur vérifie les propriétés du message IPM.Note et ignore les stockages enfants, notamment les pièces jointes. Limites de 2 048 flux, 64 Kio de propriétés et 1 Mio par champ lu. Priorité au corps Unicode ou ANSI puis HTML. Un message S/MIME ou uniquement en RTF compressé exige un export autorisé en texte lisible. Vérifier la section et le corps avec `tests/test_publications.py`.
- Pour RTF 1, le lecteur retient le texte, les sauts de ligne et les échappements Unicode avec une profondeur maximale de 128. Il ignore les champs, objets, images, suppressions et groupes masqués usuels. Les jeux de caractères ANSI 1252 et 1250, Latin-1 et Mac Roman sont pris en charge. Exporter un fichier atypique en UTF-8. Les exclusions à l’indexation ne suppriment aucun contenu de l’original téléchargeable.

<!-- excel -->
## Classeurs Excel

La migration 0017 accepte les fichiers XLS à signature OLE. Le lecteur `xlrd` vérifie le flux Workbook ou Book en mémoire, dans le processus isolé avec les mêmes plafonds de calcul, de durée et de mémoire que les autres textes. Il ignore les formules sans résultat, les erreurs, feuilles, lignes et colonnes masquées. Un flux chiffré, un répertoire VBA identifié, un fichier corrompu ou un type incohérent échoue avant publication. Le fichier original reste accessible aux lecteurs autorisés. Retirer les secrets avant l’import. `xlwt` est une dépendance de développement pour fabriquer les exemples de contrôle. Le worker n’utilise aucun logiciel bureautique.

Pour chaque nouvelle extraction, `service/excel.py` normalise les valeurs usuelles XLS et XLSX à la seconde, sans conversion de fuseau. Le calendrier 1904 est pris en charge. Le jour fictif 60 du calendrier 1900 est refusé pour les dates. Les formats usuels de pourcentage et de monnaie explicite sont arrondis au nombre de décimales du style. Les codes entiers de 2 à 32 zéros conservent leur largeur. Les cellules masquées par un format vide à quatre sections sont ignorées. Les formats conditionnels, symboles régionaux implicites et motifs complexes peuvent laisser la valeur enregistrée sans son habillage. Comparer les chiffres sensibles à l’original. Si nécessaire, exporter des valeurs explicites en CSV. Tester `tests/test_excel.py` et le scénario navigateur sur Tarifs.xls avec la cellule B2 à 15 %.

<!-- capture -->
## OCR local et contrôle humain

Pillow lit les images identifiées par signature, corrige l’orientation EXIF et limite chaque vue à 24 millions de pixels et 16 000 pixels par côté avant réduction à 2 600 pixels. Les images animées sont refusées. TIFF accepte plusieurs pages. PDFium lit les rectangles du texte natif et produit un rendu en niveaux de gris sans annotation ni formulaire. Avec l’OCR actif, le worker examine jusqu’à 1 024 placements d’image par page, répétitions comprises. Il regroupe les bandes de même largeur qui se touchent sur toute leur longueur, puis fait de même sur l’autre axe pour les grilles régulières. Une zone ainsi reconstituée doit couvrir au moins 1,5 % de la page. Une page compte une seule fois dans le quota OCR. Sans texte natif, il traite la page entière en une passe. Sur une page mixte, il masque les zones déjà lues et traite les images restantes. Au-delà de dix régions candidates ou de 1 024 placements sur une page, l’extraction échoue avec `parser_limit`. Les petites images isolées et les caractères trop pâles peuvent être omis. Vérifier les chiffres sur l’original. Si un PDF existant ne présente que son en-tête, lancer une nouvelle extraction par remplacement du fichier. La seule reconstruction des vecteurs ne relit pas les images. Pour contrôler le correctif, exécuter `make check` et vérifier la ligne de 15 minutes avec les PDF de 16 et 80 bandes dans `tests/ocr_checks.py` et `web/tests/ocr.spec.ts`.

Le sous-processus de confiance ne transmet que des pixels PGM sur l’entrée standard de Tesseract. Les langues françaises et anglaises sont locales. Aucun chemin ni argument ne provient du fichier. La projection horizontale corrige les inclinaisons jusqu’à cinq degrés. Si nécessaire, comparer quatre orientations avec un score combinant confiance et longueur. Les coordonnées sont ramenées à la vue initiale. La confiance est la moyenne des scores des mots de la ligne, sans garantie statistique. Les lignes dépourvues de caractères alphanumériques ou sous 12 points sont écartées. Le rendu d’une preuve vérifie le SHA-256, dessine le cadre sur les pixels et renvoie exclusivement un PNG privé, sans stockage intermédiaire. Vérifier les droits, la version et le volume sur 404 ou 503. Le compte dispose de 60 lectures de zone et de 90 décisions par minute.

Seul le responsable actif configure `organizations.capture_settings`. Par défaut, OCR bilingue activé, 30 pages à reconnaître (1 à 100), contrôle si un score est inférieur à 80 sur 100. Le mode `scans` exige une validation pour tous les textes reconnus et `all` pour toute extraction. Une modification attend la fin des traitements en cours. Les contrôles existants restent en attente. L’état `review` interrompt le bail avant les embeddings. La copie JSONB `versions.working_copy` et le fichier reçu restent privés. Chaque correction vérifie le droit de contribution et la révision. En conflit, relire la copie. Le refus efface le texte de travail. L’approbation remet le traitement en file, avec vérification de l’auteur et du validateur à chaque lot et à la publication. La reprise manuelle d’une copie approuvée en échec nécessite une nouvelle validation. Le remplacement ou la suppression élimine la copie. Vérifier `ocr_count`, `corrected_count`, les états et les codes d’erreur sans journaliser le contenu.

Pour `ocr_missing` ou `ocr_failed`, vérifier les deux langues dans l’image du worker et exécuter `tests/ocr_checks.py` via `make test` sur l’instance jetable. Pour `parser_limit`, vérifier les dimensions, le nombre de pages et les délais, puis fractionner le fichier. Chaque appel OCR est limité à 10 secondes. Le traitement visuel dispose de 42 secondes CPU et 55 secondes au total, un aperçu de 8 secondes. L’OCR ne modifie jamais l’original.

Si la touche Entrée rouvre le centre d’import en revenant aux documents, vérifier la restitution du focus dans `useReturnFocus`. La navigation restaure le bouton dès le retour. Le test `web/tests/ocr.spec.ts` déplace immédiatement le focus vers le document et contrôle l’ouverture de la bonne zone au clavier. Vérifier également l’accès en lecture de la version et l’état `review`.

<!-- versions -->
## Comparaison et restauration

Seul un contributeur avec accès en lecture peut comparer deux versions prêtes du même document. L’API aligne les textes des passages dans l’ordre avec `SequenceMatcher`, sans ignorer les répétitions. Elle vérifie aussi la page et la section. La pagination suit le filtrage des différences. Les totaux par type portent sur la comparaison entière. Les anciennes citations et les téléchargements restent bloqués. Limite de 60 comparaisons par minute et par compte.

La restauration verrouille l’organisation, vérifie l’accès, la précondition `expected_latest`, l’absence d’indexation en cours et l’intégrité de l’original. La file reçoit les octets vérifiés avec une nouvelle clé opaque et `restored_from`. Le worker recrée les identifiants après extraction. Pour une version avec corrections, il reprend les passages corrigés après vérification de l’empreinte et applique le contrôle actuel. Le remplacement de la publication reste atomique. Un conflit nécessite une relecture. Une intégrité douteuse nécessite une copie vérifiée.

Pour un même profil d’embedding, seuls les textes identiques de la publication courante ou de la source de restauration du même document et de la même organisation peuvent fournir des vecteurs. Le worker déduplique aussi les textes du lot puis rétablit l’ordre complet. Vérifier les dimensions et le profil en cas d’échec. `passage_count - reused_count` donne le nombre de nouveaux textes encodés lors de l’import réussi. Les versions antérieures à la mesure gardent des compteurs nuls au sens SQL. Un changement de modèle reconstruit l’index actif séparément.

<!-- folders -->
## Dossiers, classement et archives

En 0021, le catalogue limite les lignes par `Visibility.filter` et `VISIBLE` avant les comptages et la pagination. Le paramètre `audience_root_id` intersecte les racines autorisées avant de parcourir les dossiers. Pour `query`, vérifier la jointure de `passages` sur `(org_id, document_id, published)`, le pliage `search_fold` et le GIN `passage_words`. Le type, la date de réception et l’auteur portent sur `coalesce(published, latest)`. Les index `version_author`, `version_created` et `document_language` permettent de filtrer ces champs sans indexer les valeurs de langue absentes. Une langue déclarée ne change pas les réglages OCR. La liste des contributeurs actifs de chaque audience borne les étiquettes nominatives et les recherches par identifiant. Les lecteurs ne reçoivent ni erreur interne ni nombre de vecteurs réutilisés.

Avant 0021, arrêter les écritures et le worker et sauvegarder base et fichiers ensemble. Prévoir le temps de création des index, appliquer `alembic upgrade head` puis redémarrer l’API et le worker de même révision. Vérifier la santé (503 sur 0020, 200 sur 0021), le dépôt d’un fichier, la recherche de son texte, la déclaration de langue et la disparition des noms après révocation avec `tests/test_catalogue.py`. Un conflit de révision nécessite une nouvelle lecture des droits et de la fiche. Si une valeur manque dans un filtre, contrôler la publication, la date UTC et la délégation encore valable pour l’audience. Ne pas élargir automatiquement la requête. À l’arrêt, `alembic downgrade 0020` est possible uniquement sans déclaration. Sinon restaurer la sauvegarde et les images précédentes.

En 0008, `folders` utilise une clé composite d’organisation, d’identifiant et d’audience. L’audience calculée distingue organisation, branche et équipe sans colonne nulle. Les clés étrangères différées imposent la même audience à tous les descendants et aux documents, y compris au terme d’un transfert. Jusqu’en 0019, `folder_id` était nul à la racine. Les documents existants restent visibles avec des étiquettes vides. Les fils existants n’incluent aucune restriction de dossier. Le filtre récursif débute sur une racine accessible dans le périmètre, avant les deux classements. Les tags sont issus des seules lignes autorisées. Les fils vérifient à nouveau le dossier, les descendants, la sélection et chaque dépendance avant toute réutilisation.

En 0020, `audience_root` garantit au plus une racine par audience dans l’organisation. `maintain_root` suit les créations et suppressions dans l’annuaire. `place_at_root` rattache les documents, brouillons, manifestes et dossiers sans parent, y compris les écritures V1. La racine ne compte pas dans les 12 niveaux. Son libellé et le chemin suivent l’annuaire. Ni le nom ni le chemin n’accordent un accès. Un filtre commun porte sur la seule racine d’organisation et ses descendants. Une racine devenue inaccessible produit 404, jamais un retour à Global.

Pour passer de 0019 à 0020, arrêter les écritures et le worker, sauvegarder ensemble la base et les fichiers, puis appliquer les migrations avec le nouvel exécutable. Vérifier que le nombre de racines correspond au total des organisations, branches et équipes et que les documents ont conservé leurs identifiants. Redémarrer les deux services de même version. Vérifier le contrôle de santé, l’ouverture d’une citation existante et le traitement d’un document témoin. Une base 0019 sous l’API 0020 renvoie 503. Le retour par `alembic downgrade 0019` rétablit les rattachements nuls et refuse de supprimer un filtre de racine utilisé par un fil ou une question témoin. En cas de refus, conserver la base, restaurer la sauvegarde coordonnée dans des volumes vierges et relancer la version précédente.

Le verrou sur l’organisation sérialise la simulation finale avec les changements de l’annuaire. Seuls les comptes actifs comptent. Les gains et pertes dénombrent des personnes distinctes concernées par au moins un élément. L’empreinte couvre l’acteur, la source, la cible, les versions et les lecteurs, y compris à effectif constant. Ne jamais journaliser ces listes ni les étiquettes. Un transfert d’audience relève `first_visible` à la version publiée, qui doit aussi être la dernière. Vérifier ce seuil si une ancienne comparaison disparaît. Les versions précédentes restent privées jusqu’à suppression. Contrôler les erreurs 409 de simulation, de doublon et de traitement en cours. Les limites sont 12 niveaux, 50 fichiers sélectionnés directement ou un arbre de 1 000 dossiers et 1 000 fichiers.

L’archivage déplace le pointeur `published` vers `archived_version` et le met à null en une transaction. Les lots d’indexation en cours bloquent la mutation. Le contenu archivé ne participe ni à la génération ni aux reconstructions en ligne ou hors ligne. Seules les métadonnées des racines archivées sont listées pour les contributeurs. Un groupe se rétablit par sa racine. Désarchiver les éléments déjà archivés avant de regrouper leur parent. En cas de modèle incompatible, `archive_reindex` impose une confirmation. Le worker copie alors chaque original vérifié à la prise de son bail, contrôle la délégation et publie une nouvelle version. Sur échec, vérifier `latest.error` et l’intégrité du volume avant de réessayer.

<!-- maintenance -->
## Révision des contenus et expiration

La migration 0014 ajoute aux documents deux échéances timestamptz, un responsable de contenu, la dernière vérification de version et une révision de fiche. Les clés étrangères composées limitent les personnes et la version à la même organisation et au même document. L’attribution n’accorde aucun droit. Les collaborateurs proposés sont recalculés avec les règles de lecture et les délégations de publication. Les noms d’anciens contributeurs ne sont plus renvoyés après retrait de leurs droits. Un transfert d’audience efface l’attribution et la dernière vérification, garde les dates et invalide les fiches ouvertes. La révision de la fiche change également lors d’une publication, d’une mise en file, d’un changement de titre, d’un déplacement ou d’un archivage.

L’heure de PostgreSQL fait foi. Synchroniser les horloges, vérifier UTC et superviser la dérive. La révision signale un contrôle en attente sans retirer la publication. La condition d’expiration utilise `clock_timestamp()` pour tenir compte du temps écoulé dans une transaction. Elle intervient avant classement, pagination et génération, juste avant envoi et après réponse, ainsi que dans la consultation des dépendances, des illustrations et des reçus. Aucun worker n’est nécessaire pour la coupure. Seule la fiche de suivi reste accessible aux contributeurs, y compris pour les archives expirées. Le client actualise les vues actives et les contrôle à la reprise de focus. Une copie déjà reçue ne peut être retirée à son lecteur. Aucune purge automatique du contenu à l’expiration, qui continue de compter dans les quotas. Une suppression définitive exige la révision courante et suit la procédure de purge des documents.

```sql
SELECT count(*) FILTER (WHERE expires_at<=clock_timestamp()) AS expired,
       count(*) FILTER (WHERE NOT archived AND review_at<=clock_timestamp()
         AND (expires_at IS NULL OR expires_at>clock_timestamp())) AS due
FROM documents;
```

Si le contenu expire pendant le traitement, contrôler l’état d’échec `content_expired`. Après renouvellement volontaire, relancer la version si nécessaire. Une réindexation en ligne ignore les publications expirées et écarte leurs vecteurs en attente au basculement. Une réindexation hors ligne s’annule si une échéance active passe pendant l’opération. Relancer sur le périmètre à jour. Le renouvellement d’une publication compatible rend à nouveau visibles les réponses dont toutes les dépendances sont lisibles. En cas de modèle incompatible, le document attend une nouvelle publication. Le serveur restaure l’original vérifié dans une nouvelle version, sauf si une édition plus récente existe déjà. Traiter celle-ci depuis les documents. Une archive doit ensuite être rétablie séparément. Vérifier après restauration des volumes les échéances en UTC, le responsable, la version révisée et le refus du fichier expiré, depuis un lecteur et un contributeur.

<!-- monitoring -->
## Suivi et diagnostic de l’indexation

Chaque prise de bail incrémente `versions.runs`, y compris une reprise après validation. Les mesures en millisecondes reposent sur l’horloge de PostgreSQL. Le changement de phase et son horodatage sont liés à la même écriture sous bail. Une reprise réinitialise les mesures, sauf l’extraction conservée pour la copie relue. L’attente humaine est exclue. Les temps comprennent les accès à la base et la contention pendant la phase. Une restauration d’une copie corrigée peut ne pas exécuter le parseur. Un traitement antérieur à 0015 n’a pas de chronométrage rétroactif.

Le contrôle d’intégrité couvre la reprise de l’original et les vérifications initiales. L’extraction inclut le parseur isolé, l’OCR local éventuel et la normalisation. Le calcul vectoriel couvre le découpage pour le modèle, la recherche des vecteurs réutilisables et les calculs nécessaires. La publication comprend l’index lexical, les vecteurs, les vérifications de droits et l’écriture du fichier avant le basculement atomique. Les mesures concernent l’import d’une version. Un changement de modèle global ne les réécrit pas.

Seuls les contributeurs habilités accèdent aux diagnostics de leur périmètre. Les compteurs de qualité indiquent les caractères des passages, y compris les chevauchements, les répétitions exactes au-delà de la première occurrence et les caractères de remplacement U+FFFD. Un doublon peut être légitime. Les pages et diapositives ne comptent que les numéros distincts ayant produit du texte. Les scores OCR sont ceux des passages d’origine et le seuil celui de la politique appliquée lors du calcul. Les mesures ne contiennent ni extrait, ni identité, ni jeton de travail. Elles disparaissent avec la version.

```sql
SELECT count(*) FILTER (WHERE state='pending' AND available < now()-interval '3 minutes') AS waiting,
       count(*) FILTER (WHERE state='indexing' AND available<=now()) AS overdue,
       count(*) FILTER (WHERE state='review') AS reviewing
FROM versions;
SELECT count(*) AS deferred, min(created) AS oldest, max(failures) AS attempts
FROM file_purges WHERE failures>0;
```

En cas de retard, vérifier le worker, sa dernière pulsation, la charge de la file, l’espace disque, PostgreSQL puis la destination d’embedding. Consulter uniquement le code et l’identifiant de corrélation. Une reprise automatique intervient au bout de cinq secondes pour une erreur temporaire et au plus trois essais par cycle. Un bail abandonné redevient éligible après trois minutes. Une suppression en échec conserve sa demande et réessaie après une minute, sans bloquer les autres fichiers. Un avertissement `purge deferred` ne contient que la référence de l’événement et le type d’erreur. Corriger les droits du volume et surveiller la disparition de la demande. Ne jamais vider la file à la main.

<!-- retrieval -->
## Recherche, génération et confidentialité

La migration 0006 ajoute `conversation_documents`. Ses deux clés étrangères composées imposent la même organisation. `selected_count` vaut zéro pour les fils existants. Un écart entre le nombre mémorisé et les liens privés rend le fil invisible. La liste, les deux classements et le contexte appliquent le même filtre SQL. Un seul document choisi hors audience ou sans publication invalide toute la sélection (1 à 50 UUID uniques), y compris pour un tour sans citation. La réponse et l’historique revalident aussi les documents non classés. Une suppression efface dans la transaction les fils restreints qui incluent le document. Une révocation les masque. Ne jamais journaliser la liste.

Le périmètre Global reste interne à l’organisation. Les branches comprennent les descendants accessibles, les équipes uniquement leurs publications. Le serveur vérifie la sélection, la session et les appartenances, puis matérialise les passages des seules versions publiées et lisibles avant de classer. Les 30 premiers résultats du plein texte simple et les 30 premiers voisins par distance cosinus inférieure à 0,79 sont fusionnés par somme de 1/(60 + rang). Huit passages distincts au maximum partent vers le modèle avec au plus trois tours privés. Les données non fiables sont séparées des instructions. Les références sont reconstruites à partir d’extraits exacts. L’insuffisance des preuves produit une abstention. Une réponse de fournisseur invalide produit une erreur.

conversations lie le compte et le périmètre. dependencies conserve toutes les versions du contexte et des tours hérités. Les droits sont recalculés avant génération, avant restitution et à chaque lecture. Une version remplacée, retirée ou devenue inaccessible masque les tours concernés et leurs aperçus. Aucun cache de réponse partagé. Par minute et par compte, jusqu’à 30 imports ou relances, 30 recherches, 15 questions et 60 téléchargements. Ne jamais journaliser de contenu documentaire ou de requête.

<!-- relevance -->
## Références et preuves chiffrées

La migration 0016 normalise les mots courants du titre, de la section et du corps en NFC et réduit les accents latins avec `search_fold`. La section a le poids C. Le titre et le corps ont le poids D de PostgreSQL. Les identifiants techniques conservent leurs séparateurs. L’ensemble admissible matérialisé précède les deux classements et le bonus par référence exacte. Le classement réunit les 30 premiers résultats de chaque méthode avec des poids réciproques de 1 / (60 + rang), ajoute un point par code distinct retrouvé et garde huit passages. Un changement de titre affecte immédiatement la recherche et réveille les questions témoins sur la source. Il ne recalcule aucun vecteur.

Pour une réponse, un code technique contenant un tiret, un soulignement ou une barre oblique exige une correspondance exacte. Si un code demandé manque, le serveur s’abstient avant la génération. Seuls les passages correspondant à un code demandé et les identifiants déjà saisis sont transmis avec la question et le contexte autorisé. Les titres restent hors du message. Les droits, les versions et les correspondances sont vérifiés de nouveau avant l’appel et à la restitution. Une référence disparue pendant l’appel provoque un refus générique.

Le serveur vérifie les chiffres dans la citation littérale et leur association aux identifiants au sein du même énoncé. Un titre court ou une ligne d’en-tête sans quantité peut introduire la valeur suivante si elle n’a pas d’autre identifiant. Il conserve le signe, les décimales et les séparateurs de milliers. Les unités reconnues incluent les durées, les pourcentages et des mesures courantes de masse, distance, volume, puissance, énergie et température en français et en anglais. La citation doit couvrir aussi le signe et la devise, y compris devant le montant. `£50` peut justifier `50 GBP`. Un symbole `$` ou `¥` isolé ne suffit pas à établir un code monétaire précis. Vérifier les unités spécialisées ou composées dans l’original. Une reformulation ou un calcul peut être refusé. Ce contrôle ne prouve ni le sens d’une phrase ni une conversion d’unités. Vérifier manuellement la source. Dans `tests/test_relevance.py`, les deux recherches sur titre et section avec quarante références proches passent de 0 à 1 en Recall@5. Contrôler aussi les refus, la modification du titre en cours d’appel et l’absence de correspondance.

Dans `service/evidence.py`, les séparateurs de colonnes et les conjonctions entre couples libellé et valeur permettent de distinguer plusieurs entrées sur la même ligne. Le serveur compare les identifiants alphanumériques demandés et cités. S’il en trouve plusieurs de la même forme, comme P1 et P2, il exige une attribution vérifiable par affirmation. Une quantité sans sujet identifiable, un nombre tronqué ou une association incompatible entraîne une abstention pour toute la réponse. Les phrases complexes peuvent exiger une question plus précise. Exécuter `tests/test_evidence.py` pour contrôler les deux ordres, l’historique et la révocation. Aucun changement de base. Les tours déjà enregistrés restent inchangés.

<!-- vocabulary -->
## Vocabulaire des équipes

La migration 0019 relance les questions témoins d’une publication après modification effective des étiquettes, y compris si un travail plus ancien est en cours. Les contrôles inchangés ne sont pas relancés. Ces appels au modèle d’embedding peuvent être facturés. Les vecteurs des passages sont conservés.

Le serveur compare les étiquettes des seuls documents admissibles aux mots de la question avec la configuration PostgreSQL simple. Les accents latins et la casse sont neutralisés, l’ordre et la proximité immédiate des mots comptent. Il ne faut pas utiliser une étiquette pour affirmer une valeur métier. Elle n’entre ni dans les références techniques vérifiées ni dans les extraits transmis au modèle. Une étiquette fréquente peut rapprocher des documents sans rapport. Demander des termes précis aux contributeurs et tester avec des questions témoins.

Le classement additionne un seul score supplémentaire par publication correspondante. Le rang lexical reste prioritaire pour ce choix. En l’absence de correspondance lexicale, un premier passage PDF en page 1 comportant au plus trois termes distincts et aucun chiffre passe après les autres candidats du document. La distance vectorielle et la position départagent ensuite les passages. Cette heuristique peut sous-estimer un texte très court en page 1. Elle ne retire aucun passage des recherches lexicale, vectorielle ou par identifiant. Tester séparément la recherche du titre et la citation de la page suivante dans `tests/test_tag_search.py`. Ce réglage ne demande ni migration ni réindexation. Pour l’annuler, rétablir les images précédentes de l’API et du worker de même révision de base. Les trente premiers, ordonnés d’abord par spécificité de l’expression, apportent 1 / (60 + rang) chacun. Contrôler `tests/test_tag_search.py` et les exemples de recherche avec SEARCH_TERM. Sauvegarder la base et les fichiers, suspendre les écritures, appliquer Alembic et remplacer les images de l’API et du worker. Pour revenir en arrière, arrêter les traitements, exécuter `alembic downgrade 0018` et rétablir les deux images précédentes. Les étiquettes sont conservées.

<!-- retrieval-checks -->
## Questions témoins et découpage

La migration 0011 conserve l’UUID du passage. Sa première représentation reste dans `passages`, les suivantes dans `passage_parts`. Une question ou un passage dense produit jusqu’à 32 segments. MiniLM les compte avec son tokenizer sans troncature, à 128 tokens maximum, jetons spéciaux compris. Pour les modèles distants, renseigner `EMBEDDING_WINDOW_BYTES='{"private-embed":512}'` dans l’environnement commun à l’API et au worker. La limite vaut 1 024 octets UTF-8 par défaut, de 256 à 4 096 par nom de modèle. Il s’agit d’un budget en octets. Vérifier la capacité du service et diminuer la limite en cas de rejet. Une réponse invalide ne doit jamais provoquer de troncature ni de changement de fournisseur.

Chaque segment reste dans sa page, section, cellule, diapositive ou zone. Le découpage privilégie les fins de phrase et les sauts de ligne. Les coupures forcées reprennent quelques mots. La réutilisation exige le même document, le même texte et le même espace vectoriel. Pour les groupes, le nombre de vecteurs et l’empreinte des entrées doivent correspondre. La distance d’un passage est la plus petite distance entre ses segments et ceux de la question. Un passage n’obtient qu’un seul rang par méthode. Une référence technique complète telle que REF-7421 ajoute un point par identifiant distinct avant la limite finale. Elle contient au moins quatre caractères, une lettre et un chiffre. Les séparateurs internes point, tiret, barre oblique et soulignement font partie de la référence. Seule la casse est ignorée. Contrôler le Recall@5 avec `tests/test_probes.py` et le corpus de référence.

`search_checks` garde la question et la référence d’origine du contributeur. Les documents sélectionnés figurent dans `check_documents`. Le serveur vérifie leur nombre, les versions publiées, les droits et le périmètre avant affichage, avant appel et à la restitution. Une publication ou un changement de titre du document témoin ou une bascule d’index invalide le bail et reprogramme la vérification. La suppression d’un document sélectionné supprime le contrôle. Le nouveau passage doit conserver texte, section, type et adresse de cellule. Le worker privilégie le même repère puis la position la plus proche. Seul le rang de 1 à 5 est enregistré. Ne jamais journaliser la question, le texte ni les documents concurrents.

Surveiller `SELECT state,count(*) FROM search_checks GROUP BY state`. Le bail dure 90 secondes. Une interruption ou erreur d’embedding permet trois tentatives au total, espacées de cinq secondes. En cas de failed, vérifier la connexion, les droits et les limites, puis relancer le contrôle dans Documents. Un état changed demande de choisir un nouveau passage. Un état miss invite à contrôler l’extraction et le périmètre. Chaque vérification peut entraîner un coût d’embedding, sans appel de génération.

<!-- embeddings -->
## Modèle d’embedding et réindexation

Le responsable peut choisir un modèle d’embedding dédié à l’organisation. Le retour au modèle de la plateforme suit le même processus. En présence de documents publiés, confirmer la réindexation. La file embedding_jobs bloque les nouveaux imports et remplacements de cette organisation. Le worker vérifie le responsable et le bail de 90 secondes, traite au plus 16 passages publiés par lot et dépose les vecteurs dans staged_vectors. Il vérifie de nouveau le bail et la destination avant de publier les vecteurs, les empreintes et le modèle dans une seule transaction. Une suppression de passage supprime son vecteur temporaire en cascade.

Suivre l’état dans Paramètres ou avec GET /api/v1/organizations/{org_id}/embeddings. Un lot interrompu est repris au plus trois fois, tentative initiale comprise. En cas d’échec, vérifier le code du travail, les droits du responsable, la disponibilité du modèle et la clé dédiée. Corriger puis relancer le changement. Une annulation ou un échec conserve l’ancien modèle et purge les vecteurs temporaires. La procédure hors ligne ci-dessous concerne uniquement les organisations qui utilisent le modèle de la plateforme.

Aucun service externe par défaut. Avec `make local-model`, le script vérifie les SHA-256 du tokenizer et des poids ONNX quantifiés de paraphrase-multilingual-MiniLM-L12-v2, montés en lecture seule. Le démarrage calcule un vecteur de 384 dimensions sur un texte fictif dans chacun des deux conteneurs. Si /models est vide, placer le projet dans un dossier partagé avec le moteur Docker et relancer la commande. Un contrôle HTTP réussi vérifie la base et la migration, sans garantir que ces fichiers sont visibles. Pour les commandes Compose suivantes, ajouter `-f compose.yaml -f compose.local-model.yaml` juste après `docker compose` ou définir COMPOSE_FILE avec ces deux chemins séparés par un deux-points.

Pour un service distant autorisé, définir EMBEDDING_ENDPOINT (URL HTTPS complète /v1/embeddings), EMBEDDING_MODELS (tableau JSON), EMBEDDING_KEY (secret dédié) et éventuellement EMBEDDING_MODEL (sélection initiale). Protéger ces variables hors dépôt. Le service reçoit les questions et passages par lots de 16 maximum et doit renvoyer data avec index et embedding, de taille stable entre 1 et 4 096. Aucun repli sur la génération. Avant le premier document, l’opérateur choisit le modèle dans Modèle d’embedding. Ce choix enregistré prime sur la valeur initiale. Un changement d’adresse ou de modèle impose une réindexation.

Pour changer d’espace vectoriel, terminer les travaux, bloquer les écritures, sauvegarder et garder les deux configurations disponibles. Exécuter sur l’instance concernée, en remplaçant le modèle fictif. La commande traite uniquement les passages publiés, sépare les organisations et annule la transaction en cas d’erreur. En cas d’échec, rétablir les paramètres précédents avant le redémarrage.

```sh
docker compose stop worker app
docker compose run --rm --no-deps app python -m service.reindex private-embed
docker compose up --wait
```

Contrôler le compteur des travaux, l’âge du plus ancien bail et la file de purge. Surveiller les redémarrages et les échecs par code. Si des travaux restent en attente, contrôler le worker, le volume, la disponibilité du modèle puis relancer les échecs temporaires depuis Documents. Un scan exige une version texte.

```sh
docker compose ps
docker compose logs --tail 30 worker
docker compose exec db psql -U corporate -c "SELECT state,count(*),min(available) FROM versions GROUP BY state"
docker compose exec db psql -U corporate -c "SELECT count(*),min(created) FROM file_purges"
```

<!-- deployment -->
## Installation Linux et migrations

Pour 0017 vers 0018, terminer les travaux et arrêter les écritures. Sauvegarder la base et les originaux. Appliquer Alembic et remplacer les images de l’API et du worker ensemble. Tester un message et un livre. Pour revenir en arrière, `alembic downgrade 0017` refuse les versions et les éléments en attente ou préparés au format MSG, EPUB, RTF ou XHTML. Dans ce cas restaurer les deux volumes de la sauvegarde en isolation avant de rétablir les services 0017.

Pour 0016 vers 0017, suspendre les écritures et sauvegarder base et originaux. Appliquer Alembic et mettre à niveau l’API et le worker ensemble. Les anciennes extractions restent inchangées. Importer à nouveau une version pour appliquer le nouveau lecteur, une reconstruction vectorielle seule réutilise les passages existants. Pour revenir en arrière, `alembic downgrade 0016` refuse la présence d’une version XLS, même en échec, ou d’un XLS en attente ou préparé dans un lot. Dans ce cas restaurer la sauvegarde cohérente en isolation avant de rétablir les services 0016. Ne supprimer aucune version pour permettre le retour.

Pour 0015 vers 0016, arrêter les écritures et laisser finir les traitements. Sauvegarder la base et les originaux ensemble. Prévoir sur PostgreSQL 17 un verrou exclusif et un espace temporaire suffisant pour la réécriture des colonnes générées et des index. Migrer, mettre à jour l’API et le worker ensemble et vérifier une recherche par titre et la liste des contrôles. Les passages et vecteurs sont conservés. Pour revenir en arrière, arrêter les deux services, exécuter `alembic downgrade 0015` dans les mêmes conditions puis réinstaller les deux versions précédentes. Les contrôles relancés peuvent demander une nouvelle exécution.

Pour 0014 vers 0015, terminer les travaux actifs, arrêter les écritures et sauvegarder ensemble la base et le volume des originaux. Appliquer Alembic et mettre à niveau l’API et le worker ensemble. Contrôler une extraction, les durées, une reprise de bail et les purges. Avec les écritures arrêtées, `alembic downgrade 0014` retire les mesures et les compteurs d’échecs. Les demandes de purge subsistent. Revenir aux images 0014. Pour préserver les diagnostics, restaurer les deux volumes compatibles sur une instance isolée et vérifier les mesures et les refus.

Pour 0013 vers 0014, terminer les indexations, arrêter les écritures et sauvegarder ensemble base et fichiers. Appliquer Alembic puis mettre à niveau l’API et le worker ensemble. Contrôler la révision 0014 et l’absence d’échéance sur un document existant. Avant utilisation, revenir avec `alembic downgrade 0013` et les images précédentes. Après programmation ou confirmation, le retour arrière refuse de perdre le suivi. Restaurer la sauvegarde et les images correspondantes en isolation puis vérifier l’expiration avant réouverture.

Pour 0012 vers 0013, arrêter les écritures et sauvegarder les deux volumes. Appliquer la migration et reconstruire ensemble l’API et le worker avant d’accepter les articles. Vérifier la révision 0013 et la lecture d’un fichier Markdown antérieur. Avant création de brouillons ou d’articles, revenir avec `alembic downgrade 0012` et les images précédentes. Après utilisation, restaurer les deux volumes sauvegardés et les images correspondantes dans un projet isolé.

Pour 0011 vers 0012, geler les écritures, sauvegarder la base et les fichiers ensemble, puis appliquer la migration et reconstruire API et worker. Tester un dépôt, la reprise et la suppression du suivi sur la copie isolée. Le retour par `alembic downgrade 0011` est disponible en l’absence de reçus et de limites personnalisées. Sinon, restaurer les deux volumes sauvegardés avec les images correspondantes. Toute restauration de base peut réintroduire des réservations encore valides. Les sauvegardes contiennent des octets privés et exigent la même protection que les originaux.

Pour 0010 vers 0011, terminer ou annuler les réindexations, arrêter les écritures et sauvegarder base et fichiers. Prévoir le temps de calcul et l’espace pour la colonne générée des identifiants. Appliquer Alembic, vérifier 0011 et l’accès à une citation existante. Les vecteurs antérieurs restent actifs. Dans Paramètres, demander Réindexer les documents pour couvrir aussi la fin des anciens passages denses. Vérifier la même citation et une question témoin. En l’absence de contrôles, de vecteurs supplémentaires et de réindexation active, utiliser `docker compose run --rm --no-deps app alembic downgrade 0010` et les images 0010. Sinon, restaurer les deux volumes et images antérieurs dans un projet isolé.

Pour 0009 vers 0010, arrêter les écritures et sauvegarder les deux volumes. Reconstruire les deux images et vérifier la révision 0010, l’ouverture des anciennes citations et l’absence de copies de travail avant les nouveaux imports. Avant le premier changement de réglage, contrôle ou repère de zone, revenir avec `docker compose run --rm --no-deps app alembic downgrade 0009` puis les images 0009. Les réglages, images, copies, validations et zones persistées bloquent ce retour. Restaurer alors ensemble les volumes et images antérieurs sur une instance isolée et réconcilier les changements.

Pour 0008 vers 0009, sauvegarder la base et les originaux ensemble, geler les écritures et suivre la séquence ci-dessous. Contrôler 0009, les anciennes citations et l’ouverture de la cellule B2 de l’exemple. Avant ingestion de nouveaux formats ou repères, utiliser `docker compose run --rm --no-deps app alembic downgrade 0008` puis les images 0008. Ensuite, le retour est bloqué. Restaurer les deux volumes et images antérieurs dans un projet isolé.

Pour 0007 vers 0008, sauvegarder les deux volumes, geler les écritures et suivre la séquence ci-dessous. Contrôler la révision 0008, les documents à la racine, les restrictions de conversations et les refus interéquipes. Avant toute utilisation des dossiers, `docker compose run --rm --no-deps app alembic downgrade 0007` avec l’image 0008 permet de rétablir les images 0007. En présence de dossiers, d’étiquettes, de restrictions de versions, d’archives ou de travaux différés, le retour est bloqué. Restaurer les deux volumes et images antérieurs dans un projet isolé et réconcilier les changements.

Pour 0006 vers 0007, suivre la même séquence de sauvegarde et d’arrêt des écritures, puis contrôler la révision 0007, les publications et les liens de sélection. Avant restauration d’un document, utiliser `docker compose run --rm --no-deps app alembic downgrade 0006` avec l’image 0007 pour revenir aux images 0006. Les compteurs sont alors perdus. Une référence de restauration bloque le retour. Restaurer dans ce cas la sauvegarde vérifiée et les images précédentes sur une instance isolée et contrôler les écarts.

Pour passer de 0005 à 0006, sauvegarder les deux volumes, arrêter les écritures et utiliser la séquence de mise à jour ci-dessous. Vérifier la révision 0006 et la réouverture d’une conversation existante. Avant reprise, `docker compose run --rm --no-deps app alembic downgrade 0005` avec l’image 0006 permet de revenir aux images 0005. Une sélection persistée bloque ce retour pour empêcher un élargissement de périmètre. Dans ce cas, restaurer la sauvegarde antérieure dans un projet isolé et évaluer les écritures à réconcilier.

Pour passer de 0004 à 0005, arrêter les écritures, sauvegarder et vérifier les sommes de contrôle comme indiqué au chapitre suivant. Garder l’API et le worker arrêtés pendant la migration. Monter le volume privé correspondant dans le conteneur de migration. La migration lit chaque original prêt, y compris les versions remplacées, et les contenus en attente. Prévoir le temps de lecture du volume entier. Elle établit la référence à cette date. Une modification antérieure de taille identique ne peut être détectée sans manifeste de confiance. Les travaux déjà écartés sans octets restent sans empreinte.

Sur l’installation sauvegardée, avec l’image de la nouvelle révision et le montage habituel, lancer les commandes suivantes.

```sh
docker compose stop worker app
docker compose build app worker
docker compose run --rm --no-deps app alembic upgrade head
docker compose up --wait
docker compose exec -T app alembic current
```

Si un original manque ou que sa taille diffère, la migration est annulée. Vérifier le montage, restaurer la paire base et fichiers vérifiée puis relancer. Pour revenir à 0004 avant la reprise des écritures, exécuter `docker compose run --rm --no-deps app alembic downgrade 0004` avec l’image 0005, puis redémarrer les images 0004. Cette opération retire les empreintes. Après reprise, privilégier la restauration isolée et vérifier les écarts avant toute bascule.

Sur un hôte Linux isolé avec Docker Compose, Make et OpenSSL, suivre le README. Réserver un port local libre, définir APP_PORT et PUBLIC_ORIGIN sans barre finale. Pour le HTTPS privé, utiliser Tailscale Serve et l’origine exacte, par exemple https://machine.example.ts.net:8417. Ne jamais activer Funnel. ENVIRONMENT=production exige une origine HTTPS. La terminaison TLS doit être assurée en amont. Utiliser uniquement le port local et ne pas publier PostgreSQL.

`make up` construit l’image, attend PostgreSQL, applique Alembic et vérifie /api/v1/health. 0001 active vector, 0002 crée les comptes et les accès, 0003 installe la bibliothèque, l’index et les conversations, 0004 ajoute les connexions et la réindexation par organisation. Le retour à 0003 est bloqué si une connexion supplémentaire, une sélection dédiée ou un travail existe. Sur une installation existante, sauvegarder avant cette migration additive et vérifier que les deux services utilisent la même révision. Vérifier `docker compose exec app alembic current`. En cas de retour arrière sur une base peuplée, restaurer la sauvegarde et l’image précédente dans un projet distinct. Sur la base jetable uniquement, `alembic downgrade 0001` détruit toutes les données d’administration. `alembic downgrade base` retire aussi vector sans cascade.

<!-- backup -->
## Sauvegarde et restauration

Prévenir les utilisateurs, bloquer les nouveaux imports et vérifier la fin des traitements et des purges. Depuis un répertoire privé hors dépôt, définir COMPOSE_FILE avec les chemins absolus, charger la configuration privée de l’installation et contrôler le projet avec `docker compose ps`. Arrêter les deux services qui écrivent avant la copie. Si une commande échoue, écarter la sauvegarde incomplète et rétablir les services d’origine.

Chiffrer les archives et conserver le manifeste de confiance, la révision applicative, le modèle et les deux clés de chiffrement applicatives séparément. Pour la restauration, ouvrir une session distincte sur une installation isolée de même révision. Préparer des volumes neufs, un autre port local et les secrets de chiffrement d’origine. Désactiver les destinations réelles dans un exercice. Vérifier les sommes avant la restauration. Les commandes de suppression des sessions et invitations visent exclusivement la copie.

```sh
set -eu
umask 077
docker compose stop worker app
docker compose exec -T db pg_dump -U corporate -Fc corporate > data.dump
docker compose run --rm --no-deps -T app tar -czf - -C /private-files . > files.tgz
docker compose run --rm --no-deps -T app sh -c 'cd /private-files && find . -type f -exec sha256sum {} +' > documents.sha256
sha256sum data.dump files.tgz documents.sha256 > SHA256SUMS
docker compose start app worker
```

Sur l’hôte de récupération, contrôler le nom de projet avant de poursuivre.

```sh
set -eu
sha256sum -c SHA256SUMS
export COMPOSE_PROJECT_NAME=corporate-recovery APP_PORT=18427
export PUBLIC_ORIGIN=http://127.0.0.1:18427 ENVIRONMENT=local
docker compose ps -a
docker compose up --wait db
docker compose exec -T db pg_restore -U corporate -d corporate --exit-on-error --no-owner < data.dump
docker compose exec -T db psql -U corporate -d corporate -v ON_ERROR_STOP=1 -c 'DELETE FROM sessions; DELETE FROM invitations;'
docker compose build app worker
docker compose run --rm --no-deps -T app tar -xzf - -C /private-files < files.tgz
if test -s documents.sha256; then
  docker compose run --rm --no-deps -T app sh -c 'cd /private-files && sha256sum -c -' < documents.sha256
fi
docker compose up --wait
curl -fsS --max-time 10 http://127.0.0.1:18427/api/v1/health
```

Après restauration, contrôler la révision, le nombre de comptes, les appartenances, les documents et les passages. Comparer les tailles et empreintes des fichiers. Reconnecter un compte autorisé, ouvrir sa conversation, sa citation puis le fichier. Avec un autre compte exclu de l’équipe, vérifier l’absence de titre et le refus 404 sur les mêmes URL. `make test` reproduit cet exercice avec deux projets jetables et des modèles déterministes. Si un contrôle échoue, garder la copie isolée et reprendre depuis une sauvegarde vérifiée.

<!-- incident -->
## Contrôles et incidents

Avant toute réouverture, invalider sessions et invitations restaurées, contrôler les suspensions et les délégations depuis la sauvegarde et vérifier sur un compte fictif les refus interentreprises. Pour une restauration d’exercice, conserver la copie isolée sans fournisseur réel.

Suivre la santé, le nombre de 401, 403, 429 et 5xx, les redémarrages et les temps de réponse. Contrôler `docker compose ps`, puis `docker compose logs --tail 50 app`. Rapprocher X-Request-ID du journal d’accès. Aucun mot de passe, clé, token ou lien ne doit être copié dans un ticket. En cas de 503, vérifier la révision, l’espace, la base et la disponibilité du secret. En cas de 424 ou 502, contrôler modèle et adresse approuvée puis faire tester le responsable.

<!-- compatibility -->
## Compatibilité des clients

Après une modification de contrat, lancer `make contract` puis contrôler le diff de `web/src/reference.json`. Chaque entrée de `inputs` précise son emplacement, son type OpenAPI et sa présence obligatoire. Un champ facultatif et un champ admettant `null` ont des significations distinctes. Les liens de `topics` dans `web/src/guides.tsx` associent chaque opération à au moins une rubrique. Exécuter `make check` pour vérifier la concordance avec le contrat servi, les exemples et les refus. Ne jamais intégrer de procédures d’exploitation dans ces fichiers publics.

La version 1.3 du contrat conserve les chemins /api/v1 et les requêtes de la version 1.2. Avant mise à niveau, exécuter `make check` avec un clone contenant la révision dd68192247b986197e18221edb157b23ea82455b. Les tests comparent les deux contrats, les rôles et les paramètres des 52 opérations initiales. Le parcours de référence couvre la session, un TXT sans classement, la recherche, la conversation, la citation, le téléchargement et la déconnexion. Les scénarios de docs/validation/acceptance-fr.md sur données fictives complètent le contrôle.

Sur une instance isolée, tester chaque client avant d’introduire de nouvelles valeurs dans une organisation. Prévoir les formats supplémentaires, l’état review et les champs facultatifs dans les réponses. Les valeurs vides de classement ou de sélection peuvent être absentes. Une restriction active figure toujours dans la conversation. Arrêter la reprise du fil si le client ne sait pas la reproduire. En cas de refus, relever le chemin sans paramètres, le statut et l’identifiant de corrélation. Régénérer le client avec le contrat courant. Aucun changement de base pour cette révision. Pour un retour, restaurer les images précédentes compatibles avec la migration 0018 sans modifier les données.
