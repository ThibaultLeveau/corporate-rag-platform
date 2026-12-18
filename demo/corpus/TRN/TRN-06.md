# TRN-06 · Capacité des caisses navettes

**Méthode de calcul du chargement d’un fourgon court**

Tournées et quais · Lila Morel · 10 décembre 2026

> Le fourgon court prend 48 caisses N4. On réserve six places aux reprises imprévues, soit 42 places planifiables.

## Le cadre physique du chargement

La base de notre calcul repose sur la géométrie stricte du plateau du fourgon court, modèle standard de notre flotte depuis la modernisation de 2024. La zone de chargement utile mesure 2,40 mètres de longueur, 1,60 mètre de largeur et 1,80 mètre de hauteur sous plafond. La caisse navette N4, standardisée pour l’Ouest, présente des dimensions extérieures de 60 cm de long, 40 cm de large et 50 cm de haut. Ces chiffres ne sont pas des approximations mais des constantes de notre outil de travail.

Chaque caisse pèse 3,5 kg à vide et peut contenir jusqu’à 180 couverts complets, ce qui représente environ 12 kg de vaisselle propre. Le poids total d’une caisse chargée avoisine donc 15,5 kg. La charge maximale admissible du fourgon court est de 1 200 kg, une limite qui n’est jamais atteinte en pratique car la contrainte dominante reste le volume et non le poids. Nous vérifions régulièrement cette donnée lors des contrôles d’entrée au centre de Rezé. La densité moyenne de chargement reste stable, ce qui simplifie la prévision des tournées.

## La grille de calcul standard

Pour déterminer le nombre de caisses qu’un véhicule peut transporter, nous divisons le volume utile par le volume unitaire d’une caisse. Le volume utile du fourgon est de 6,912 mètres cubes. Le volume d’une caisse N4 est de 0,12 mètre cube. En divisant 6,912 par 0,12, on obtient théoriquement 57,6 caisses. Cependant, cette valeur théorique ignore les contraintes de manutention et de fixation. En réalité, nous disposons les caisses en empilements de trois niveaux.

Sur la longueur de 2,40 m, on place quatre caisses côte à côte (4 x 60 cm = 240 cm). Sur la largeur utile de 1,60 m, le plan du véhicule compte quatre emplacements de 40 cm. À raison de trois niveaux, on obtient 4 × 4 × 3, soit 48 emplacements. L’espace au-dessus du troisième niveau ne permet pas de réserver un étage supplémentaire. C’est pourquoi le logiciel doit compter les emplacements du plan et ignorer la capacité théorique calculée en mètres cubes.

## La réserve de flexibilité opérationnelle

Sur ces 48 places maximales, nous déduisons systématiquement six places. Cette réserve de six caisses n’est pas une perte mais un outil de gestion des aléas. Les cantines scolaires et les restaurants de quartier ont des volumes de retours variables. Une reprise imprévue, due à un retard de livraison ou à une erreur de tri à l’arrivée, doit pouvoir être accommodée sans bloquer la tournée. Les six places réservées absorbent ces chocs. Ainsi, la capacité planifiable effective est de 42 caisses.

Cette règle est appliquée uniformément sur les centres de Rezé et Cesson. Les chauffeurs ne doivent jamais charger plus de 42 caisses au départ du dépôt. Les six places restantes sont laissées vides ou utilisées pour des caisses de remplacement en cas de casse constatée lors du chargement. Cette discipline garantit que la tournée peut se clôturer avec le retour de toutes les caisses lavées, y compris celles qui n’étaient pas prévues dans le planning initial.

## Démonstration sur trois points de livraison

Considérons une tournée type du matin sur la zone de Rezé. Le véhicule part avec 42 caisses chargées. Le premier arrêt est la cantine du Lycée Jules Verne, qui a commandé 15 caisses. Le deuxième arrêt est le restaurant Le Port de Loire, qui en a commandé 12. Le troisième arrêt est l’événementiel de la salle des fêtes de Saint-Nazaire, qui en a commandé 15. La somme des commandes est de 15 + 12 + 15, soit 42 caisses. Le chargement est complet au départ. À l’arrivée au Lycée, on décharge 15 caisses.

Il reste 27 caisses dans le véhicule. Au restaurant, on décharge 12 caisses. Il reste 15 caisses. À la salle des fêtes, on décharge les 15 dernières. Le véhicule est vide à la fin de la distribution. Cette configuration est idéale car elle utilise toute la capacité planifiable sans excès. Les chauffeurs doivent vérifier que les caisses sont bien étiquetées avant le départ pour éviter les confusions entre les sites.

## Variante en ordre inverse des arrêts

Le régulateur envisage un deuxième circuit en sens inverse, réservé aux reprises. Le fourgon quitte le dernier point de livraison à vide. La salle des fêtes lui confie 15 caisses. Le restaurant en ajoute 12 et le lycée 15. Le retour au dépôt est ainsi de 42 caisses. Les six places de réserve sont encore libres. Un appel de la cantine pour reprendre quatre bacs oubliés la veille porte le chargement à 46, ce qui laisse deux places.

La différence devient importante si le régulateur fusionne les deux circuits. À la salle des fêtes, le déchargement libère 15 places. Les 15 reprises les occupent aussitôt. Au restaurant, la remise et la reprise de 12 unités se compensent de la même façon. Le fourgon transporte donc 42 caisses à la sortie du restaurant, dont 27 de retour et 15 en attente de livraison. Reporter seulement le cumul des reprises dans la colonne « à bord » ferait apparaître quinze places libres de trop. Le contrôle consiste à reconstituer le chargement après chaque arrêt.

## Points de vigilance et responsabilités

Le chargement est réalisé par les équipes de quais sous la supervision du chef de quart. Lila Morel, responsable des tournées, valide le plan de chargement la veille au soir. Les chiffres doivent correspondre aux commandes enregistrées dans le logiciel de gestion. Une divergence de plus de deux caisses entre le plan et le réel doit être signalée immédiatement. Les caisses endommagées ne sont pas chargées. Elles sont mises de côté pour réparation ou remplacement. Le coût d’une caisse N4 est de 45,00 euros.

La perte de six caisses représenterait une perte de 270,00 euros, un montant significatif pour une PME. Les chauffeurs sont responsables de l’intégrité des caisses pendant le transport. Ils doivent vérifier les sangles à chaque arrêt. Le centre de Cesson applique les mêmes règles que Rezé. Les données de chargement sont transmises chaque semaine à la direction pour ajuster les prévisions de lavage.

## Échéances et suivi mensuel

Le suivi de la capacité est fait mensuellement. Le premier du mois, les chiffres de la capacité utilisée sont comparés aux commandes. Le taux de remplissage cible est de 85 % sur la capacité planifiable de 42 caisses. Un taux inférieur à 70 % indique un problème de prévision ou de logistique. Le taux supérieur à 95 % déclenche une alerte de surcharge potentielle. Les rapports sont archivés dans le dossier interne. La prochaine revue de cette méthode est prévue pour le 15 janvier 2027.

Les chauffeurs doivent signaler toute difficulté de manutention lors du chargement. L’objectif est de maintenir une efficacité de 95 % sur les tournées sans excéder les capacités physiques du véhicule. La précision dans le calcul du volume est la clé de la fiabilité de nos services. Chaque caisse compte pour la satisfaction de nos clients et la rentabilité de l’entreprise.
