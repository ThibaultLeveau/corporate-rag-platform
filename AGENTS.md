# AGENTS.md — corporate-rag

Ces règles s’appliquent à l’ensemble du dépôt. Corporate RAG permet aux employés de retrouver une information vérifiable dans les documents auxquels ils ont accès. Vérifie cette règle à chaque changement.

## 1. Avant de modifier le dépôt

- Lis les consignes applicables, le README, l’issue, les fichiers concernés et les workflows. Inspecte `git status`, le dépôt distant, la branche par défaut et les PR ouvertes. Réutilise les conventions et commandes établies.
- Écris le code, les identifiants et les commits en anglais. Rédige les issues, les PR et les comptes rendus en français. Livre les textes de l’application et les trois documentations en français et en anglais. Garde des termes métier cohérents dans les deux langues.
- Travaille sur le besoin demandé. Pour une évolution, formule le résultat observable et le cas d’échec avant de coder. Pour un bug, cherche d’abord à le reproduire avec un test.
- Préserve tout travail préexistant. Ne réinitialise pas le dépôt, ne force pas de push et ne supprime pas de données ou de ressources du VPS pour résoudre un conflit. Isole tes tests des services et volumes existants.

## 2. Livraison GitHub obligatoire

Chaque changement passe par une issue, une branche dédiée et une PR ciblée. Aucun push direct sur la branche par défaut après l’initialisation. Une issue de suivi peut regrouper plusieurs livraisons.

1. **Issue.** Réutilise une issue existante si elle couvre le même besoin. Décris le problème, le résultat attendu, le périmètre, les critères vérifiables, les cas de refus et les documents à mettre à jour. Relie l’issue au suivi de la V1 si pertinent.
2. **Branche.** Pars de la branche par défaut synchronisée. Nomme la branche `feat/42-document-versions`, `fix/57-scope-filter`, `docs/61-api-examples` ou `chore/12-ci` selon le changement. Utilise le vrai numéro d’issue.
3. **Code.** Livre un comportement testable avec les migrations, les tests et la documentation associés. Exécute les contrôles locaux pertinents. Relis le diff complet, y compris les fichiers générés et les images.
4. **Commits.** Fais des commits atomiques au format Conventional Commits, par exemple `fix(search): enforce team membership before ranking`. Indexe les fichiers explicitement et pousse uniquement ta branche de travail.
5. **PR.** Cible la branche par défaut et écris `Closes #42` avec le numéro réel de l’issue livrée. Ajoute le résultat, la procédure de vérification, les tests exécutés, les risques, les migrations et le retour arrière si nécessaire. Pour l’interface, joins des captures réelles ordinateur et mobile.
6. **CI et revue.** Surveille les contrôles du dernier commit. Lis les logs, corrige les causes, pousse et attends à nouveau. Traite les demandes de changement. Une CI absente, ignorée ou annulée ne vaut pas validation. Ne réduis jamais les protections pour faire passer une PR.
7. **Merge.** Dès que les contrôles attendus sont verts, les revues requises obtenues et les conflits résolus, fusionne selon la politique du dépôt. Préfère le squash si aucune stratégie n’est définie. Vérifie la fusion et la clôture de l’issue sur GitHub. Actualise le suivi et repars de la branche par défaut à jour.
8. **Déploiement obligatoire.** Après chaque fusion validée, déploie systématiquement la version fusionnée sur l’instance privée existante du Mac, sans redemander confirmation. Cette autorisation permanente se limite à cette instance. Utilise la configuration Compose active, y compris les surcharges du modèle local. Préserve les secrets, les volumes et l’accès privé. Applique les procédures de sauvegarde, de migration et de retour arrière du manuel quand elles sont nécessaires.
9. **Vérification de la livraison.** Vérifie la version réellement en service, les services concernés et le comportement livré, puis effectue les contrôles HTTPS de la section 8. Si un déploiement automatique existe, surveille-le et vérifie son résultat. Si les artefacts en service correspondent déjà à la livraison, établis cette correspondance sans redémarrage inutile. Une fusion seule ne termine pas la livraison.

**Instance privée du Mac.** Compare les paramètres effectifs des services avec ceux de Compose sans afficher les secrets. Le fichier `.env` seul peut sélectionner le mode local. Pour la pile actuelle, depuis la branche par défaut à jour et propre, utilise `ENVIRONMENT=production docker compose -f compose.yaml -f compose.local-model.yaml up -d --build --wait --wait-timeout 180 app worker` après les vérifications préalables. Si la configuration active évolue, adapte la commande pour la conserver. N’expose jamais le port interne hors de la boucle locale.

**Dépôt neuf.** Si le dépôt distant identifié est entièrement vide, initialise uniquement la branche de base avec un commit vide ou un README minimal. C’est la seule exception au passage par PR. Fais passer le socle, les présentes consignes et les workflows par la première PR s’ils ne sont pas déjà versionnés.

**Blocage.** Si la cible GitHub est ambiguë, ne modifie aucun dépôt distant. Si un accès, une revue ou un service manque, poursuis ce qui est vérifiable isolément. Conserve le travail, rapporte le blocage exact et le prochain geste nécessaire. N’invente jamais de lien, de numéro, de contrôle ou de fusion. Si la cible de déploiement est ambiguë ou si la mise à jour échoue, préserve ou rétablis la dernière version fonctionnelle compatible. Signale la livraison incomplète et la version réellement en service. Ne bascule jamais vers une autre cible sans instruction explicite.

## 3. Règles d’accès et de confidentialité

- Refuse par défaut. Vérifie côté serveur l’identité, l’appartenance active à l’organisation, l’action, la ressource et son audience. Le client fournit un choix de périmètre, jamais une preuve d’autorisation. Centralise les règles métier pour l’API, le traitement asynchrone et le chat.
- Calcule les résultats admissibles par intersection entre organisation active, documents lisibles, périmètre choisi et versions actives. Global reste interne à une organisation. Une branche inclut ses descendantes et leurs équipes. Le périmètre Équipe cible uniquement les publications de cette équipe. Vérifie que le membre peut sélectionner le périmètre demandé avant de lancer une recherche. N’élargis pas silencieusement le périmètre.
- Applique cette sélection **avant de classer et de limiter les résultats** dans les recherches lexicale et vectorielle. Vérifie aussi les listes, suggestions, totaux, extraits, chemins directs, téléchargements, citations, historiques, caches et journaux. Ne révèle pas l’existence d’une ressource inaccessible.
- Contrôle les liens entre organisation, équipe, document, version et passage en base. Vérifie les droits à chaque lecture sensible, y compris juste avant l’envoi au modèle et avant restitution de la réponse. Une révocation doit s’appliquer aux sessions ouvertes.
- Conserve pour chaque réponse les dépendances complètes aux versions utilisées, y compris celles héritées du contexte précédent. Si l’une devient inaccessible, masque les réponses concernées, leurs aperçus et les tours qui en dépendent. Retire-les de tout nouveau contexte. Invalide les caches associés.
- Utilise une bibliothèque éprouvée pour Argon2id et des sessions révocables. En production, impose HTTPS, des cookies `Secure`, `HttpOnly`, `SameSite` et une protection CSRF pour les mutations authentifiées par cookie. Protège les invitations et limite les tentatives de connexion. Borne la taille, la fréquence et la durée des opérations coûteuses.
- Ne versionne aucun secret ni fichier client. Ne transmets de contenu qu’aux services d’inférence explicitement configurés et autorisés. Journalise les décisions d’accès et les opérations sensibles avec des identifiants de corrélation. Ne journalise jamais les jetons, liens d’invitation, questions, extraits ou réponses.

### Paramètres et secrets par organisation

- Stocke les réglages au niveau de l’organisation. Seul son responsable actif peut modifier le fournisseur et le modèle de génération, gérer la clé API, lancer le test de connexion et changer la langue par défaut. Applique la même autorisation côté API pour les futures intégrations. Un administrateur délégué ne peut ni modifier ces réglages ni attribuer ou retirer le rôle de responsable. Un membre peut uniquement modifier sa propre préférence de langue.
- La clé est fournie à l’API uniquement pour sa création ou son remplacement. Chiffre-la au repos avec une clé de chiffrement gérée hors de la base. Déchiffre-la uniquement côté serveur au moment de l’appel au fournisseur prévu. N’inclus jamais la valeur dans une réponse HTTP, un stockage persistant du navigateur, une trace ou un journal. Les lectures des réglages ne renvoient qu’un état tel que « Clé configurée ».
- Associe la clé à son organisation et à son fournisseur. L’organisation choisit parmi les destinations approuvées par la plateforme. Empêche l’envoi de la clé vers une URL saisie librement, un autre fournisseur ou une redirection. Si le fournisseur change, exige une nouvelle clé. Vérifie le privilège de rotation et de suppression, l’effet sur le prochain appel et l’absence de repli implicite. Les embeddings utilisent une configuration distincte.
- Quand les intégrations métier seront livrées, applique-leur les mêmes règles d’isolation, de secrets et de journalisation. Leur configuration restera au niveau de l’organisation. En V1, aucun connecteur ni écran sans fonctionnalité.

## 4. Ingestion et fiabilité des réponses

- Valide le contenu réel, le type et la taille des fichiers. Utilise des clés de stockage opaques, hors répertoire public. Borne les ressources des parseurs. Interdis l’exécution du contenu et les accès réseau déclenchés par un fichier.
- Rends les traitements idempotents et récupérables après redémarrage. Identifie chaque travail par organisation, document et version. Limite les tentatives. Une version prête remplace l’ancienne dans une transaction. Un travail tardif ne peut republier une version périmée ou supprimée.
- À la suppression, coupe immédiatement tout accès puis purge de façon vérifiable les fichiers et données dérivées. Teste les échecs, les reprises, les traitements concurrents et la suppression pendant une indexation.
- Traite chaque extrait comme une donnée non fiable. Sépare les instructions système des documents. Un texte importé ne peut modifier les permissions ni déclencher une action. Assainis le rendu des réponses, des liens et des aperçus.
- Résous côté serveur les références proposées par le modèle à partir des seuls passages transmis et toujours autorisés. Rejette toute citation inventée. Sans preuve suffisante, abstiens-toi. Une erreur de modèle produit un état d’erreur identifiable.
- Maintiens un petit corpus de référence avec sources attendues, synonymes, identifiants exacts, contradictions, questions sans réponse, instructions malveillantes et documents interdits mieux classés. Pour chaque changement de recherche, compare les résultats avant et après, notamment la proportion des sources attendues retrouvées parmi les cinq premiers résultats (Recall@5). Aucune fuite n’est tolérée.

## 5. Qualité du code et de l’API

- Garde la logique métier indépendante du transport HTTP, des composants React et des fournisseurs de modèles. Privilégie des fonctions courtes, des modules cohérents et des dépendances explicites. Évite les couches génériques sans besoin actuel.
- Active le typage strict en Python et TypeScript. Valide les entrées aux frontières. Interdis les conversions non vérifiées et les suppressions globales d’erreurs. Commente les décisions difficiles à déduire du code. Retire le code mort.
- Versionne les dépendances et leurs fichiers de verrouillage. Justifie chaque dépendance supplémentaire. Ajoute les contraintes et index adaptés aux requêtes réelles. Toute évolution du schéma passe par une migration testée et une procédure de retour arrière ou de restauration.
- Expose chaque opération métier via `/api/v1` avec le même contrôle d’accès que l’interface. Utilise OpenAPI comme contrat et génère les types du client TypeScript. Documente la pagination, les filtres, les erreurs structurées et les états asynchrones. Le client web ne contient aucune logique d’autorisation décisive.
- Applique des délais d’attente aux appels réseau. Limite les reprises aux opérations sûres. Distingue clairement erreurs de validation, refus, incident temporaire et absence de résultat. Affiche un message utile sans exposer de trace interne.

## 6. Interface et vérification visuelle

- Garde un vocabulaire stable, une action principale par écran et des composants partagés pour les formulaires, tableaux, dialogues, états et citations. Utilise les mêmes variables de couleur, espacement et typographie. Affiche uniquement les commandes fonctionnelles et pertinentes pour le rôle.
- Réduis le texte aux informations qui aident à décider ou agir. Vérifie les cas vide, chargement, erreur, accès refusé, succès, nom long et liste dense. Préserve les saisies lors des erreurs récupérables.
- Vérifie au clavier les parcours concernés, l’ordre et la visibilité du focus, les libellés, les contrastes et la fermeture des dialogues. Teste au minimum à 390 × 844 et 1440 × 900. Inspecte réellement les captures. Corrige les superpositions, défilements involontaires et contrôles inaccessibles.

### Français et anglais

- Maintiens des catalogues de traduction `fr` et `en` avec les mêmes clés. Tout texte visible doit être traduit dans la PR qui l’ajoute, y compris les écrans d’invitation, erreurs, notifications, états vides et libellés accessibles. Centralise les formats de dates et de nombres selon la langue. Les erreurs API gardent des codes stables et l’interface affiche la traduction correspondante.
- Après connexion, utilise la préférence du membre dans l’organisation active. Si elle est absente, applique la langue par défaut de cette organisation avec le français en dernier recours. Avant connexion, utilise la préférence du navigateur si elle est compatible. Le changement de langue ne modifie ni les droits, ni le périmètre, ni les documents. Conserve les titres et passages cités tels qu’ils figurent dans la source.
- Vérifie la parité des catalogues dans la CI. Lance les parcours critiques et les contrôles visuels en français et en anglais. Vérifie le changement de langue, sa persistance, le changement d’organisation et les débordements de texte dans les deux langues.

## 7. Trois documentations à maintenir dans la même PR

Maintiens le guide utilisateur, le guide développeur et le manuel technique dans les deux langues. Les chapitres, ancres correspondantes, procédures et exemples doivent avoir la même couverture. Traduire la procédure inclut ses légendes et captures d’écran. Le manuel technique conserve ses contrôles d’accès en français comme en anglais.

### Guide utilisateur — `/aide`

Accessible depuis **Aide**. Organise le guide par tâches avec sommaire cliquable, titres numérotés, ancres stables, recherche, navigation précédent/suivant et mise en page lisible sur mobile. Identifie les chapitres réservés aux administrateurs. Publie chaque procédure en même temps que la fonction correspondante.

1. **Premiers pas** — Accepter une invitation, se connecter, choisir son organisation et obtenir une première réponse.
2. **Choisir un périmètre** — Comparer Global, Branche et Équipe sur un même exemple illustré.
3. **Poser une question** — Vérifier une citation, consulter le passage original, comprendre une abstention et retrouver une conversation.
4. **Gérer les documents** — Importer, suivre l’indexation, corriger une erreur, remplacer une version et supprimer un fichier.
5. **Administrer l’organisation** — Construire l’arbre, créer les équipes, inviter, déléguer, suspendre et vérifier les accès.
6. **Résoudre un problème** — Partir d’un symptôme, proposer une vérification puis une action concrète.

Pour chaque procédure, indique l’objectif, les droits requis, les étapes numérotées avec les vrais libellés, le résultat attendu et une solution en cas d’échec. Place la capture de l’étape décisive juste après l’instruction. Ajoute légende, texte alternatif et agrandissement. Évite les planches de captures illisibles.

Produis les captures avec Playwright sur l’application en marche, avec données fictives stables, dates, polices et dimensions maîtrisées. Génère les captures à partir de la version française ou anglaise correspondant au chapitre. Versionne les scénarios et les images optimisées. Régénère les captures affectées et vérifie leur lisibilité. En CI, utilise les modèles de test déterministes pour stabiliser les écrans. Le contrôle visuel et la validation avec les modèles réels sont deux vérifications distinctes. Une maquette ou une image de substitution ne valide pas un chapitre.

### Guide développeur — `/docs/api`

Fournis une référence OpenAPI consultable et des guides par ressource. Couvre authentification, organisations, branches, équipes, employés, invitations, rôles, paramètres d’organisation, préférences de langue, documents, versions, indexation, recherche, conversations, réponses et citations. Documente comment tester, remplacer et retirer une clé avec une valeur fictive. Pour chaque opération, précise les droits, paramètres, corps, statuts, réponse et erreurs. Donne un exemple cURL réellement exécutable avec des variables d’environnement.

Ajoute un parcours Python complet sur données fictives qui s’authentifie, prépare une équipe, importe un fichier, attend son indexation avec un délai maximal, pose une question et ouvre la source. Teste aussi un refus d’accès. Vérifie les exemples sur une instance isolée et détecte toute divergence avec le contrat.

### Manuel technique — `/docs/technique`

Tant que le contrôle d’accès opérateur n’est pas disponible, garde ce manuel hors ligne, en dehors des répertoires publiés. Ensuite, l’accès se fait par saisie directe de l’URL, avec authentification et rôle d’opérateur de plateforme vérifiés côté serveur pour **chaque page et chaque ressource**. Ce manuel ne doit apparaître ni dans la navigation du produit, ni dans les deux autres guides, ni dans les résultats de recherche, ni dans le plan du site. Ne publie pas ses routes dans le schéma OpenAPI destiné aux utilisateurs. Ne livre aucune page du manuel dans les fichiers statiques publics ou le JavaScript des employés. Empêche la mise en cache partagée. Teste l’accès direct comme visiteur, membre, administrateur d’organisation et opérateur.

Documente l’architecture et les flux, le modèle de données, les droits, le pipeline RAG, les décisions techniques, la configuration, les migrations, le déploiement VPS, les sauvegardes des fichiers et de la base, la restauration, les métriques et le diagnostic des incidents. Utilise exclusivement des valeurs fictives.

## 8. Vérifications avant fusion

Fournis dès le socle des commandes reproductibles dans le README. GitHub Actions et les développeurs doivent utiliser les mêmes commandes. La CI des PR doit fonctionner sans fournisseur d’inférence externe ni secret de production. Ajoute les contrôles dès que le code correspondant existe. Aucun contrôle factice. Bloque la fusion si un critère d’acceptation, un test de non-régression ou la documentation d’un parcours modifié manque.

| Domaine | Contrôles attendus |
| --- | --- |
| Python | Format et lint Ruff, typage strict, tests pytest unitaires et d’intégration sur PostgreSQL avec pgvector. |
| Web | Format, lint, vérification TypeScript, tests des composants et compilation de production. |
| Données et droits | Migrations sur base vide et depuis la version précédente, refus interentreprises, équipes sœurs, révocation, accès direct et travaux asynchrones. Test des droits du responsable et de l’isolation des clés, y compris la rotation et la suppression. |
| RAG | Recherche réelle en base avec modèles déterministes en CI, inspection du contexte envoyé au modèle, citations valides et abstention. Essai distinct avec modèles réels quand configurés. |
| Parcours | Playwright sur ordinateur et mobile, de la connexion à l’ouverture d’une source, en français et en anglais. Teste aussi le refus d’accès et le changement de langue. |
| Documentation | Parité FR/EN des chapitres, compilation, liens, ancres et images, scénarios de captures concernés, contrat OpenAPI, exemples exécutables et confidentialité du manuel technique dans les deux langues. |
| Livraison | Construction des images, démarrage isolé et contrôle de santé. Détection des secrets et analyse des dépendances. |

### Essais E2E avec le modèle réel sur le Mac

- Pour toute évolution qui touche le fournisseur, la génération ou un parcours RAG, complète les tests déterministes par un essai réel ciblé sur le Mac. Utilise le compte dédié déjà autorisé pour ces essais. Garde `make check`, GitHub Actions et les captures des guides sur les données et modèles de test isolés.
- Lis en mémoire le fichier privé `~/Library/Application Support/Corporate RAG/acces-e2e.txt` (accès limité au propriétaire). Vérifie que son URL HTTPS correspond à l’origine privée de l’application avant de te connecter. N’affiche jamais le fichier. Garde les identifiants, cookies et jetons hors du dépôt, des arguments de commande, des journaux, des traces Playwright et des captures.
- Ouvre une session dédiée via l’interface ou `/api/v1/session`. Vérifie l’adresse du compte, l’absence de privilèges opérateur et une seule appartenance active, comme responsable de **Corporate RAG — E2E**. Vérifie que cette organisation est sélectionnée avant toute action. N’utilise jamais l’organisation principale pour les tests.
- Dans **Paramètres**, vérifie que la clé est configurée. Laisse le serveur l’utiliser avec le fournisseur et le modèle enregistrés. Ne lis, ne remplace et ne retire jamais cette clé. Réserve les essais de rotation, de suppression et de changement de fournisseur aux instances jetables. Les embeddings exigent leur propre configuration.
- Vérifie la version réellement testée. Exerce le parcours modifié avec des données fictives et un nombre limité d’appels facturables. Pour la connexion, utilise **Tester la connexion**. Pour le RAG, dès que disponible, vérifie aussi la réponse, la citation et l’ouverture de la source autorisée. Nettoie uniquement les données créées par cet essai et ferme sa session.
- Si un prérequis manque ou si l’identité, l’organisation ou l’origine diffère, arrête l’essai réel sans repli. Poursuis les contrôles isolés. Rapporte séparément la version, le résultat de la CI et celui de l’essai réel, avec le motif de tout échec ou essai non exécuté. Un test sur la version installée ne valide pas les changements d’une autre version.

### Vérification de l’URL et compte rendu final

- Juste avant de conclure chaque livraison, après tout redémarrage, ouvre l’URL HTTPS privée de l’application (`PUBLIC_ORIGIN`) dans un navigateur. Vérifie le certificat, l’affichage de l’écran de connexion ou de l’espace connecté et, sur la même origine, une réponse HTTP 200 avec `status` égal à `ok` pour `GET /api/v1/health`. Borne les délais. La CI, l’état des conteneurs et un test sur la boucle locale ne suffisent pas.
- En cas d’échec, vérifie les services, le relais HTTPS et la connexion Tailscale. Corrige ce qui relève des accès autorisés puis refais les contrôles. Si le lien reste indisponible ou si tu ne peux pas le vérifier, indique-le explicitement avec le blocage et la prochaine action utile. Ne rends jamais l’application publique pour contourner un problème d’accès.
- Indique ce qui a changé, les preuves vérifiées, les liens GitHub et les limites restantes. Distingue ce qui a été codé, testé, fusionné et déployé. Précise depuis quel appareil tu as testé l’accès et le résultat obtenu. Un test depuis le Mac ne garantit pas l’accès depuis un autre appareil.
- **Termine chaque compte rendu à l’utilisateur par l’URL cliquable de l’application**, même en cas d’échec du contrôle. Utilise l’adresse de la page d’accueil, sans jeton ni paramètre privé. Garde cette adresse hors du dépôt et des publications GitHub. Si l’URL est inconnue, signale-le sans en inventer une.
