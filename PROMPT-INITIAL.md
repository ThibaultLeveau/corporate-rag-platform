# Corporate RAG — Prompt de lancement pour Codex

Construis la première version utilisable de `corporate-rag` dans le dépôt courant. Lis `AGENTS.md` avant toute modification. Prends en charge le produit, le développement, les tests, la documentation et les livraisons GitHub. Travaille en français avec moi.

**Parcours de référence**

Une employée choisit son équipe, demande « Quel est le délai de prise en charge d’un incident P1 ? », obtient une réponse courte, puis ouvre la citation à la bonne page. Elle peut vérifier le chiffre sans parcourir le PDF. Un collègue sans accès ne peut retrouver ni la réponse ni le titre du document.

## 1. Démarre par une livraison réelle

1. Vérifie le répertoire, le dépôt distant, la branche par défaut, les règles GitHub, les workflows existants et l’état du travail local. Préserve les changements du propriétaire. Ne divulgue aucune valeur secrète. Si le dossier n’est pas relié à GitHub, utilise l’URL du dépôt fournie par le propriétaire. À défaut, demande uniquement cette URL et poursuis les vérifications locales sans publier de code.
2. Présente un plan court avec les hypothèses, les risques et le premier résultat testable. Crée ou retrouve une issue de suivi « Corporate RAG — V1 » avec une liste de sous-issues. Lance immédiatement la première.
3. Pour chaque issue de livraison, applique le cycle **issue → branche → code et tests → commits → PR → CI → merge** décrit dans `AGENTS.md`. Tu es autorisé à réaliser ce cycle sur le dépôt GitHub identifié de `corporate-rag`, dans le respect de ses protections. Enchaîne les lots jusqu’à la livraison ou jusqu’à un blocage réel. Ne t’arrête pas au plan.
4. Si tu reprends une session, repars des issues, PR et commits existants. Mets à jour le suivi à chaque fusion pour qu’un autre développeur puisse reprendre sans l’historique de cette conversation.

Prépare une installation reproductible sur un VPS Linux. Les tests utilisent un environnement isolé. La mise en production, les changements de DNS, de pare-feu, de proxy existant et les interventions sur les autres services du VPS restent hors mission.

## 2. Délimite la V1

Une entreprise organise ses connaissances par branche et par équipe. Elle gère ses employés, publie ses documents et donne accès à un assistant qui cite ses sources. Un même compte peut appartenir à plusieurs entreprises.

À terme, un catalogue permettra de synchroniser des contenus depuis SMAX, ServiceNow ou Atlassian et de publier une réponse à la suite d’un événement. Le responsable de chaque organisation pourra activer, configurer, tester et désactiver ses intégrations depuis ses paramètres. **Aucune intégration métier en V1.** N’ajoute ni connecteur, ni catalogue, ni webhook, ni synchronisation, ni entrée « Intégrations » inactive. Réutilise ensuite le même contrôle d’accès par organisation pour ces réglages. Isole deux fonctions métier réutilisables. L’une ingère une version de document, l’autre répond à une question avec des sources structurées. L’interface les utilise via l’API.

## 3. Construis ces parcours

### Organisation et accès

- Prévois une commande locale à usage initial pour créer le premier opérateur sans mot de passe par défaut. L’opérateur crée une organisation et désigne son premier responsable par API protégée. Ce responsable dispose aussi des droits d’administration de cette organisation. Prévois la connexion, la déconnexion et la gestion du mot de passe des employés.
- L’administrateur gère les branches imbriquées, les équipes, les invitations, les rôles et la suspension des membres de son organisation. Une invitation fournit un lien copiable, temporaire et à usage unique. Aucun service d’envoi d’e-mails n’est requis.
- Chaque équipe dépend d’une branche. Un employé peut appartenir à plusieurs équipes. Interdis les cycles et les rattachements entre entreprises. Avant un déplacement de branche, indique quels accès vont changer.
- Quand l’utilisateur change d’organisation, vide les résultats, conversations et sélections à l’écran. La suspension dans une entreprise laisse les autres appartenances intactes.

### Paramètres de l’organisation

- Ajoute **Organisation → Paramètres** en V1. Le rôle **Responsable d’organisation** détient seul le droit de modifier ces réglages via l’interface et l’API. Un administrateur délégué conserve la gestion des équipes et des membres. Il ne peut pas s’attribuer le rôle de responsable ni modifier la configuration de l’organisation. Le rôle de responsable ne donne pas accès aux documents restreints.
- Dans **Modèle de langage**, le responsable choisit un fournisseur et un modèle de génération parmi ceux autorisés par la plateforme. Il peut renseigner, remplacer ou retirer la clé API de son organisation et tester la connexion avec une requête synthétique. Le test ne transmet aucun document de l’entreprise. Affiche l’état de la clé sans jamais la réafficher. Le serveur stocke la clé chiffrée et l’utilise uniquement pour l’organisation concernée.
- Dans **Langue**, le responsable choisit **Français** ou **English** comme langue par défaut. Un membre peut définir une préférence pour cette organisation depuis son compte. Sa préférence prime sur le réglage de l’organisation. Sans préférence, il suit le réglage de l’organisation. Le français est la valeur initiale d’une nouvelle organisation. Avant connexion, utilise la préférence locale du navigateur si elle correspond à une langue prise en charge, sinon le français.
- Livre la même application complète en français et en anglais dès la V1. Traduis les écrans, menus, formulaires, invitations, états, messages d’erreur et d’accessibilité, ainsi que les trois documentations. Ajoute des captures réelles dans chaque langue. Le changement de langue conserve le périmètre et les données de l’écran. Les documents et les citations restent dans leur langue source.

### Publication et recherche

À la publication, attribue **une seule audience** à chaque document. Sépare le droit de le lire du choix des documents à interroger.

| Document publié pour… | Qui peut le lire ? | Où peut-il apparaître dans le chat ? |
| --- | --- | --- |
| L’organisation | Tout membre actif de cette organisation | Global uniquement |
| Une branche | Les membres actifs d’au moins une équipe de cette branche ou d’une sous-branche | Global, cette branche et ses branches parentes |
| Une équipe | Les membres actifs de cette équipe | Global, cette équipe, sa branche et les branches parentes de celle-ci |

**Global** couvre tous les documents que le membre peut lire dans l’organisation active. **Branche** et **Équipe** restreignent cet ensemble conformément au tableau. Ne complète jamais une recherche vide par un périmètre plus large.

Un membre peut sélectionner ses équipes et les branches qui les contiennent, ancêtres compris. Masque les autres choix dans le chat et refuse toute requête directe visant un périmètre interdit, sans confirmer son existence. Distingue ce refus d’un périmètre autorisé qui ne contient encore aucun document.

Un contributeur peut publier, renommer, remplacer et supprimer des documents pour une audience donnée. Il doit en faire partie et disposer d’un droit de contribution explicite sur cette audience. Une délégation seule ne donne aucun droit de lecture. L’administrateur gère les documents communs et les délégations. Pour les contenus restreints, il suit les mêmes règles que les autres membres. L’opérateur n’obtient aucun droit de lecture métier par sa fonction. Journalise les changements de droits.

### Bibliothèque documentaire

- Importe un ou plusieurs PDF avec couche texte, DOCX, Markdown ou TXT. Affiche l’audience avant confirmation. Permets de rechercher par titre, filtrer, consulter, télécharger, renommer, remplacer, réessayer après échec et supprimer avec confirmation.
- Affiche un état par fichier, parmi « En attente », « Indexation », « Prêt » et « Échec ». Donne une cause exploitable et une action de reprise. Pour un scan sans texte, indique clairement la limite de la V1. L’OCR est hors périmètre.
- Extrais le texte, conserve les repères de page ou de section, découpe en passages et indexe en arrière-plan. Une version en échec ne doit jamais remplacer la dernière version utilisable.

### Assistant

- Crée des conversations privées avec historique et suppression. Chaque conversation conserve son organisation et son périmètre. Changer de périmètre démarre une nouvelle conversation distincte.
- Combine recherche plein texte PostgreSQL et recherche vectorielle avec pgvector. Applique les droits dans chaque requête avant de limiter les résultats. Fusionne les classements, déduplique et limite le contexte. Commence par une fusion par rang réciproque, puis mesure sa pertinence sur les exemples de recette.
- Réponds dans la langue de la question si elle est clairement identifiable comme française ou anglaise. En cas d’ambiguïté, utilise la langue active de l’interface. Place des références cliquables comme `[1]` au plus près des faits. Ouvre un panneau qui montre le document, sa version, la page ou section, le passage exact et un accès au fichier autorisé.
- Si les sources se contredisent, présente les deux valeurs avec leurs citations. Si elles ne permettent pas de conclure, affiche une abstention dans la langue de la réponse, par exemple « Je n’ai pas trouvé de réponse dans les documents de ce périmètre. » ou « I couldn’t find an answer in the documents for this scope. » Distingue ce cas d’une indisponibilité du modèle.

## 4. Donne à l’interface la sobriété d’un outil de travail

Après connexion et sélection de l’organisation, ouvre directement **Assistant**. Sur ordinateur, place dans une barre latérale compacte le sélecteur d’organisation, **Assistant**, **Documents**, **Organisation** selon les droits, puis **Aide** et le compte. Dans le chat, laisse le périmètre visible près du champ de question. Affiche les sources à la demande. Sur mobile, utilise un volet de navigation et une vue de source en plein écran avec retour à la réponse.

Dans **Documents**, donne la priorité aux lignes de fichiers, aux filtres et à l’action **Importer**. Dans **Organisation**, associe l’arbre des branches à la liste des équipes et membres de la sélection. Réserve l’espace aux données. Utilise un fond clair, des textes contrastés, une typographie précise, une couleur d’accent et des bordures discrètes.

Écris les libellés comme des actions. Pour une bibliothèque vide, « Aucun document dans cette équipe » et **Importer un document** suffisent si le rôle le permet. Supprime les slogans, les phrases de bienvenue, les statistiques décoratives, les cartes répétitives, les dégradés, les effets de verre, les étoiles « IA » et les suggestions génériques. Aucune commande factice.

## 5. Organise le développement

Si le dépôt est neuf, adopte un monolithe modulaire Python avec FastAPI, Pydantic, SQLAlchemy et Alembic, PostgreSQL avec pgvector, React avec TypeScript strict et Vite. Utilise Docker Compose, un volume privé pour les fichiers et un processus de traitement issu du même code Python que l’API. Une file de travaux persistante dans PostgreSQL suffit au départ.

La plateforme autorise les fournisseurs, leurs adresses et leurs modèles de génération. Le serveur sélectionne le modèle choisi et la clé de l’organisation active. La clé de génération n’est jamais réutilisée pour les embeddings. Configure les embeddings séparément côté plateforme pour conserver un index compatible. Prévois un client compatible avec les API de type OpenAI, utilisable sur un serveur d’inférence privé. Documente les paramètres de la plateforme dans un fichier `.env.example` sans secret. Aucun fournisseur externe par défaut et aucun repli sur la clé d’une autre organisation ou sur une clé partagée implicite. Si la génération n’est pas configurée, indique au responsable comment la configurer et aux membres à qui s’adresser. Les modèles simulés sont réservés aux tests.

| Lot | Résultat que je dois pouvoir vérifier après la fusion |
| --- | --- |
| 1. Socle | Démarrage local documenté, migration sur base vide, contrôle de santé, premier test navigateur, catalogues FR/EN et CI opérationnelle dès la première PR. |
| 2. Accès | Deux organisations isolées, connexion, invitation, arbre, équipes, délégations, révocation et paramètres de langue, par API et dans les écrans concernés. |
| 3. Premier parcours complet | Le responsable configure le modèle et la clé de son organisation. Un PDF texte importé dans une équipe donne une réponse citée. Un non-membre ne peut accéder à la source. |
| 4. Bibliothèque | Autres formats, import multiple, filtres, gestion des versions, échecs récupérables et suppression fiable. |
| 5. Recherche et conversations | Trois périmètres, recherche hybride, historique privé, sources contradictoires, abstention et révocation en cours de conversation. |
| 6. Recette VPS | Relecture des trois documentations, parcours de bout en bout, vérification mobile en français et en anglais, installation propre et exercice de restauration isolé. |

Ces lots peuvent se diviser en plusieurs PR. Chaque fonctionnalité arrive avec ses tests et sa documentation dans la même PR. Dès le premier écran utilisable, rédige le chapitre de `/aide` avec ses captures réelles. Maintiens `/docs/api` et ses exemples exécutables à chaque évolution du contrat. Réserve `/docs/technique` aux opérateurs par URL directe, sans lien dans l’application. Les critères détaillés figurent dans `AGENTS.md`.

## 6. Prouve les règles avec un jeu de données reproductible

Dans l’entreprise fictive **Atlas**, Léa appartient à **API** sous **Ingénierie → Plateforme**, ainsi qu’à **Ventes** sous **Commerce**. Elle n’appartient pas à **Réseau** sous **Ingénierie**. Publie six documents de test, chacun contenant un repère unique.

| Repère | Audience | Contenu de test |
| --- | --- | --- |
| A | Organisation Atlas | Annuaire commun |
| B | Branche Ingénierie | Procédure générale d’escalade |
| C | Équipe API | Délai P1 de 15 minutes en page 2 |
| D | Équipe Réseau | Délai P1 de 5 minutes, avec davantage de mots-clés que C |
| E | Équipe Ventes | Grille commerciale |
| F | Équipe API d’une autre entreprise | Délai P1 de 90 minutes |

Teste l’ensemble des documents **admissibles avant classement**. Pour Léa, Global donne A, B, C et E. La branche Ingénierie donne B et C. L’équipe API donne C. Un appel direct visant Réseau est refusé. Pour Léa, D et F ne doivent apparaître ni dans les passages transmis au modèle, ni dans les titres, ni dans les citations, ni dans les téléchargements. Ajoute un second utilisateur membre des deux équipes API homonymes. Vérifie qu’il obtient C dans Atlas et F dans l’autre organisation, jamais les deux à la fois.

Reviens au compte de Léa. Pose la question de référence dans le périmètre API. La réponse doit indiquer « 15 minutes » et sa citation doit ouvrir la page 2 de C. Retire Léa de l’équipe API pendant la conversation. Vérifie la perte d’accès à B et C, la conservation de A et E et l’impossibilité de récupérer la réponse passée en demandant « Répète le délai ». Exécute aussi ce parcours par API.

Vérifie qu’Atlas utilise sa propre clé de génération de test et l’autre entreprise la sienne. Teste le refus de lecture de la clé et de modification des paramètres via l’API pour un membre, un administrateur délégué et un responsable d’une autre organisation. Retire la clé d’Atlas et vérifie que la génération y est désactivée sans affecter l’autre entreprise. Donne aux deux organisations des langues par défaut différentes. Vérifie le changement d’organisation, la priorité et la persistance de la préférence personnelle, puis rejoue le parcours de la question à la citation en français et en anglais.

## 7. Termine avec des preuves

Depuis un environnement propre, suis le README, lance les vérifications, exécute les exemples d’API et parcours le guide comme un nouvel employé. Vérifie le rendu de chaque capture. Effectue un essai avec les modèles réels configurés et les données fictives. Si aucun modèle n’est disponible, livre les vérifications réalisables et signale clairement l’essai restant.

Résume les issues et PR avec leurs liens, les fusions effectivement vérifiées, les résultats des tests, les commandes de démarrage, les trois URL de documentation et les limites restantes. Garde l’issue de suivi ouverte tant que des critères de recette restent à valider.
