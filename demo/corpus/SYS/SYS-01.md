# SYS-01 · Qui décide de la définition d’un indicateur

**Accord de fonctionnement entre applications et données**

Systèmes et produit · Sacha Nguyen · 10 décembre 2026

> Toute modification de définition passe devant la revue du deuxième jeudi du mois. La coexistence des deux calculs dure quatre semaines.

## L’origine du problème dans les allées de Rezé

Le dernier incident majeur est survenu le 28 novembre 2026 au centre de Rezé. Les rapports journaliers indiquaient un taux de saturation des casiers à 68 %. Cette donnée semblait rassurante pour la planification des tournées de collecte. Cependant, les opérateurs de terrain signalaient des retards récurrents lors du chargement des véhicules. En effectuant une vérification physique sur site, l’équipe Systèmes a constaté que le logiciel de gestion des stocks comptait uniquement les vaisselles retournées et non celles encore en attente de tri.

La réalité physique des casiers affichait en réalité une occupation de 82 %. Cette divergence de 14 points de pourcentage a provoqué l’arrêt temporaire de deux lignes de lavage pour éviter la casse. Ce n’est pas un problème technique de code, mais un désaccord sur ce que signifie la notion de saturation. Si l’application A considère un casier plein lorsqu’il contient dix plateaux, et que l’application B le considère plein lorsqu’il en contient douze, les indicateurs divergent inévitablement. Cette situation illustre la nécessité impérieuse de figer la définition avant tout développement logiciel.

## La distinction entre application et donnée

Il est fréquent de confondre la logique métier d’une application avec la vérité factuelle de la donnée. L’application de réservation des événements gère la disponibilité des kits pour les mariages à Nantes. Elle déduit le stock disponible en soustrayant les commandes actives du stock total. L’application de traçabilité des flux, utilisée par le centre de Cesson, calcule la disponibilité en se basant sur la date de retour physique estimée.

Pour un même lot de 500 assiettes, la première application affichait 100 unités disponibles, la seconde n’en affichait que 40. La différence provenait du traitement des retours anticipés. L’application de réservation ignorait les signaux GPS des camions qui signalaient un retour plus rapide que prévu. Cette incohérence a failli conduire à la double réservation d’un lot critique pour un événement de 1 200 couverts le 15 décembre. La donnée brute, c’est-à-dire la position du camion et l’état du casier, doit être la source unique de vérité. Les applications doivent se contenter de transformer cette donnée selon des règles strictes et partagées.

## Le cas des seuils de saturation à 75 et 90 %

La procédure de gestion des casiers repose sur deux seuils critiques. Le seuil de 75 % déclenche une alerte préventive pour les équipes de collecte. Le seuil de 90 % déclenche une action corrective immédiate avec réaffectation des tournées. Avant l’accord de ce mois, le seuil de 75 % était calculé sur la base de la capacité théorique des casiers. Cette capacité théorique varie selon le modèle de vaisselle. Un casier standard pour assiettes rondes a une capacité nominale de 40 pièces.

Un casier pour assiettes carrées a une capacité de 35 pièces à cause de la géométrie. L’ancien calcul utilisait une moyenne pondérée de 38 pièces pour tous les casiers. Cette simplification artificielle masquait les points de friction réels. Les nouveaux calculs distinguent désormais chaque type de casier. Pour le casier rond, le seuil de 75 % correspond à 30 pièces. Pour le casier carré, il correspond à 26 pièces. Cette précision a permis de réduire les erreurs de prévision de collecte de 12 % sur le mois de novembre. Les opérateurs de Cesson ont confirmé que cette granularité leur permet d’anticiper les congestions dans les zones de stockage.

## La compatibilité des exports et les formats de données

La diffusion des changements aux centres de lavage dépend de la qualité des exports. Les équipes de Rezé et de Cesson reçoivent des fichiers CSV et PDF chaque matin à 6 h. Ces fichiers alimentent les tablettes des conducteurs et les écrans de pilotage des chefs d’équipe. Un incident récent a montré l’importance de la compatibilité des formats. L’ancien export Excel utilisait des cellules fusionnées pour les totaux de casiers. Le nouveau format JSON structure les données par objet individuel.

Cette transition a posé problème aux scripts de conversion locaux utilisés par certains chefs d’équipe expérimentés. Ces scripts ne savaient pas interpréter la nouvelle arborescence. Pour éviter la rupture de service, nous avons maintenu un double export pendant trois semaines. Le fichier CSV classique reste disponible pour les outils tiers. Le fichier JSON est destiné aux nouvelles interfaces. Les montants facturés pour les événements sont désormais exprimés en euros avec une virgule décimale dans tous les exports. L’ancienne norme utilisait le point décimal, ce qui causait des erreurs d’importation dans les logiciels comptables des clients. Cette uniformisation a évité une erreur de facturation estimée à 4 500 € pour le mois de décembre.

## Qui fait quoi et les rôles des équipes

La gouvernance des indicateurs repose sur une répartition claire des responsabilités. L’équipe Systèmes et produit, dont je fais partie, est responsable de la spécification technique des calculs. Nous écrivons les règles de transformation de la donnée. Les équipes opérationnelles de Rezé et de Cesson sont responsables de la validation terrain. Elles testent les nouveaux calculs sur une semaine pilote avant le déploiement général. Le service commercial valide l’impact financier des changements.

Par exemple, la modification du seuil de saturation affecte directement le taux de service des clients. Si le seuil est trop bas, nous dépêchons des camions inutiles et augmentons les coûts. Si le seuil est trop haut, nous risquons de ne pas récupérer la vaisselle à temps pour le prochain service. Le tableau ci-dessous résume les acteurs et leurs livrables pour la prochaine mise à jour.

| Rôle | Responsabilité | Livrable | Échéance |
| :--- | :--- | :--- | :--- |
| Systèmes et produit | Spécification des règles de calcul | Document de spécification | 18 décembre 2026 |
| Opérations Rezé | Test terrain et retour d’expérience | Rapport de test | 25 décembre 2026 |
| Opérations Cesson | Test terrain et retour d’expérience | Rapport de test | 25 décembre 2026 |
| Commercial | Validation de l’impact sur le taux de service | Accord écrit | 2 janvier 2027 |
| Direction | Arbitrage final en cas de conflit | Décision signée | 8 janvier 2027 |

Cette répartition garantit que chaque point de vue est entendu. Les développeurs ne décident pas seuls de la logique métier. Les opérateurs ne modifient pas les règles sans validation technique. Le commercial s’assure que les changements ne pénalisent pas la satisfaction client. Cette collaboration est essentielle pour maintenir la confiance des partenaires.

## Les points de vigilance et les risques résiduels

Malgré cette procédure rigoureuse, des risques persistent. Le premier risque est la dérive des données sources. Si les capteurs de remplissage des casiers se dérèglent, les calculs seront faux même avec les meilleures règles. Nous avons instauré un contrôle croisé hebdomadaire. Les opérateurs comptent manuellement 5 % des casiers aléatoirement et comparent le résultat avec le système. L’écart toléré est de 2 %. En cas de dépassement, le capteur est recalibré. Le second risque est la résistance au changement.

Certains chefs d’équipe sont attachés à leurs méthodes de calcul historiques. Ils peuvent contourner le nouveau système en utilisant des tableaux Excel personnels. Nous devons accompagner ces changements par une formation pratique. La formation aura lieu le 5 janvier 2027 dans les deux centres. Elle durera deux heures et sera animée par les responsables de chaque site. Le troisième risque est la complexité excessive. Si les règles deviennent trop nombreuses, elles seront mal comprises. Nous limitons le nombre d’indicateurs critiques à cinq par processus. Les indicateurs secondaires sont archivés et ne sont plus diffusés. Cette sobriété est un choix stratégique pour préserver la clarté de la décision.

## La mise en œuvre des prochaines étapes

La prochaine étape est la validation des nouveaux calculs de saturation pour les casiers de type carré. Ce test se déroulera du 1er au 15 janvier 2027. Les résultats seront analysés par l’équipe Systèmes le 18 janvier. Le déploiement général est prévu pour le 20 janvier 2027. La période de coexistence entre l’ancien et le nouveau calcul durera quatre semaines, soit jusqu’au 17 février 2027. Pendant cette période, les deux valeurs seront affichées côte à côte dans les interfaces.

Les utilisateurs pourront comparer les écarts et signaler toute anomalie. Cette période est cruciale pour rassurer les équipes terrain. Elle permet de vérifier que la nouvelle logique est stable et fiable. Le bilan final sera présenté lors de la revue du deuxième jeudi de février, le 11 février 2027. Cette revue décidera de l’archivage définitif de l’ancien calcul. La précision des indicateurs est la clé de notre efficacité opérationnelle. Nous devons maintenir cette discipline pour continuer à servir nos clients dans l’Ouest de la France avec la même qualité. La prochaine réunion de coordination se tiendra le 15 décembre 2026 à 14 h pour valider le planning détaillé de cette migration.
