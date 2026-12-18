# DEV-08 · Signalement des corrections de quantité

**Décision de conception ADR-018**

Applications et mobilité · Sacha Nguyen · 10 décembre 2026

> Au-delà de 20 pièces corrigées sur un bon déjà transmis, Escale demande le motif et avertit la personne chargée du compte.

Le 10 décembre 2026 marque une étape décisive pour notre outil de gestion des retours de vaisselle. Nous quittons la phase de tolérance générale pour entrer dans une logique de traçabilité stricte. Cette décision de conception répond à une problématique récurrente observée sur nos sites de Rezé et Cesson. Les écarts de quantité entre les bons de sortie et les retours réels généraient une masse de données bruitées, rendant difficile l’identification des fuites réelles de matériel.

L’objectif n’est pas de pénaliser les équipes de terrain, mais de fiabiliser les indicateurs de perte et de casse pour optimiser notre parc réemployable. Le système Escale va désormais distinguer les erreurs de saisie mineures des anomalies significatives, en appliquant un seuil de tolérance de vingt unités. Tout écart supérieur déclenchera un processus d’alerte et de justification obligatoire. Cette évolution repose sur une analyse fine des flux logistiques et des habitudes de saisie de nos chauffeurs et réceptionnistes.

## Contexte terrain et problématique des écarts

Depuis le début de l’année 2026, nous avons analysé plus de 15 000 bons de retour traités sur les deux sites. Les données révèlent que 85 % des écarts de quantité sont inférieurs à cinq pièces. Il s’agit souvent de verres oubliés dans les coulisses ou de couverts non rangés dans les plateaux. Ces petites variations sont normales dans le contexte d’une restauration collective ou d’événements dynamiques. En revanche, 15 % des bons présentent des écarts supérieurs à vingt pièces.

Ces cas représentent une part significative de notre coût de renouvellement. L’exemple type est celui du restaurant Le Gourmet à Nantes, où un bon de 500 assiettes a été retourné avec 470 pièces. L’écart de 30 unités a été classé comme erreur de saisie pendant six mois, alors qu’il s’agissait d’une perte réelle liée à une casse massive lors du chargement. Sans signalement spécifique, ces pertes restaient invisibles dans nos rapports mensuels. Nous devions donc ajuster manuellement les stocks, ce qui prenait du temps et introduisait des biais. La solution retenue consiste à automatiser la détection des écarts critiques et à forcer leur qualification.

## Mécanique du seuil à vingt unités

Le choix du seuil de vingt unités n’est pas arbitraire. Il découle de l’analyse statistique des volumes moyens par type d’établissement. Une cantine scolaire moyenne utilise environ 300 à 400 couverts par service. Un écart de moins de 5 % est considéré comme acceptable pour la gestion du stock tampon. Au-delà, l’impact financier devient perceptible. Pour un assiette en porcelaine réemployable d’une valeur de 4,50 euros, une perte de vingt pièces représente 90,00 euros.

Sur un mois, si dix bons présentent ce type d’écart non justifié, cela représente 900,00 euros de matériel non exploitable. Le système Escale va donc traiter deux cas distincts. Pour un écart de moins de vingt unités, l’ajustement est immédiat et silencieux. Le stock est mis à jour, et le bon est clôturé. Aucune action supplémentaire n’est demandée à l’utilisateur. Pour un écart de vingt unités ou plus, le système bloque la clôture du bon. Une fenêtre de dialogue apparaît, demandant une justification textuelle et la sélection d’une catégorie d’incident. Cette distinction permet de ne pas surcharger les utilisateurs avec des formalités pour des erreurs mineures, tout en garantissant la rigueur pour les anomalies majeures.

## Parcours clavier et accessibilité écran

L’interface de saisie a été repensée pour respecter les standards d’accessibilité et d’efficacité. Le parcours clavier est optimisé pour les terminaux de poche utilisés par nos équipes mobiles. La touche Entrée valide la quantité initiale. La flèche directionnelle droite bascule sur le champ de correction. La saisie du nombre de pièces corrigées se fait via le pavé numérique. La touche Tab permet de naviguer entre les champs sans utiliser la souris.

Pour les utilisateurs de lecteurs d’écran, chaque étape est annoncée clairement. Le message « Écart détecté de 25 pièces. Veuillez saisir un motif » est lu à voix haute. Les boutons sont dotés de libellés explicites. Le bouton « Valider la correction » est distinct du bouton « Annuler ». Le retour visuel est immédiat. Un halo vert entoure le champ de saisie lorsqu’une justification est complète. Un halo rouge apparaît si le champ est vide ou si la catégorie n’est pas sélectionnée. Cette rétroaction visuelle et auditive réduit les erreurs de validation. Les tests utilisateurs effectués en novembre 2026 avec trois chauffeurs et deux réceptionnistes de Cesson ont confirmé que le parcours est intuitif après deux utilisations.

## Cas de figure et exemples concrets

Considérons le cas d’un événement de mariage à Angers. Le bon de sortie porte 800 verres à eau. Au retour, le comptage donne 780 verres. L’écart est de 20 unités. Le système détecte que l’écart atteint le seuil critique. L’opérateur doit saisir le motif. Il sélectionne « Casse lors du lavage » et indique « 20 verres brisés dans le bac 4 ». Le bon est clôturé avec un statut « Anomalie justifiée ». Ces données alimentent notre tableau de bord des pertes par cause.

Un autre cas concerne un restaurant à Saint-Nazaire. L’écart est de 15 unités. Le système ajuste le stock sans demander de motif. Le bon est clôturé avec un statut « Écart mineur ». Cette différence de traitement permet de suivre la tendance des pertes. Si le nombre de « Casse lors du lavage » augmente sur le site de Rezé, nous pourrons investiguer le matériel de lavage. Si les « Écarts mineurs » augmentent, nous pourrons revoir les procédures de comptage. La précision de ces données est essentielle pour notre plan d’investissement 2027.

## Effets de bord sur les anciens bons

L’application de cette nouvelle règle ne concerne que les bons créés à partir du 1er janvier 2027. Les bons antérieurs ne seront pas modifiés. Il n’y aura pas de réécriture de l’historique. Cependant, les rapports comparatifs devront prendre en compte ce changement de méthodologie. Les écarts inférieurs à vingt unités sur les anciens bons étaient parfois justifiés manuellement dans les commentaires libres. Ces commentaires ne seront pas migrés dans le nouveau champ structuré.

Nous devons donc accepter une discontinuité dans la qualité des métadonnées. Pour atténuer cet effet, nous avons ajouté une note dans les rapports mensuels indiquant la date de bascule. Les équipes commerciales ne devront pas comparer directement les taux de perte entre décembre 2026 et janvier 2027 sans cette nuance. Les anciens bons restants en cours de traitement au moment de la mise en ligne seront gérés selon les anciennes règles. Cette transition est prévue sur une période de deux semaines pour éviter les conflits de version.

## Mesure d’adoption et points de vigilance

La mesure d’adoption sera suivie via trois indicateurs clés. Le taux de bons clôturés sans justification sur les écarts critiques doit être inférieur à 2 %. Le temps moyen de saisie de la justification doit rester inférieur à 30 secondes. Le taux d’annulation du bon après ouverture de la fenêtre de justification doit être inférieur à 5 %. Nous surveillerons aussi les retours des utilisateurs. Une enquête de satisfaction sera menée à la fin du premier mois d’exploitation.

Les points de vigilance concernent la fatigue de saisie. Si les opérateurs trouvent le processus trop lourd, ils risquent de saisir des motifs génériques inutiles. Nous devrons donc former les équipes sur la valeur ajoutée de ces informations. La formation se déroulera le 20 décembre 2026 à Rezé et le 22 décembre 2026 à Cesson. Les supports de formation sont disponibles sur l’intranet. Les managers de site sont responsables du suivi de l’application. En cas de blocage technique, l’équipe Applications et mobilité est joignable par le canal interne de support. La mise en production est fixée au 1er janvier 2027 à 0 h. Le test final de non-régression est prévu le 28 décembre 2026.

## Responsabilités et échéances finales

Sacha Nguyen, responsable Applications et mobilité, supervise le développement et les tests. Marie Lefort, responsable Logistique à Rezé, valide les scénarios de lavage. Jean Dupont, responsable Commercial, s’assure que les équipes terrain sont informées. La date limite pour la validation du cahier des charges est le 15 décembre 2026. La date limite pour la formation des équipes est le 23 décembre 2026. La date de mise en production est le 1er janvier 2027.

Après la mise en production, une période de suivi renforcé de trois mois est prévue. Les rapports d’incidents seront analysés chaque semaine. Les ajustements de l’interface seront possibles si des problèmes majeurs sont détectés. Cette discipline de suivi garantit la stabilité de l’outil et la fiabilité des données. Le succès de cette initiative repose sur la collaboration de toutes les parties prenantes. La précision des données de perte est un levier direct pour la rentabilité de la PME. Nous y parviendrons par une exécution rigoureuse et une écoute constante du terrain. Le premier rapport d’activité complet sera disponible le 31 janvier 2027.
