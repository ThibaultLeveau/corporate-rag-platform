# DAT-03 · Prévision des pics de rentrée

**Cahier de modélisation des cantines**

Données et pilotage · Noémie Vidal · 10 décembre 2026

> Pour la semaine du 4 janvier 2027, la prévision centrale des cantines est de 28 600 couverts. Le scénario haut atteint 31 200.

## Rappels méthodologiques et cadre de référence

Nous sommes le 10 décembre 2026. L’objectif de cette note est de figer la méthode de prévision des volumes de vaisselle réemployable pour la période critique de la rentrée scolaire de janvier 2027. Cette phase est souvent sous-estimée par l’ensemble des équipes de production car elle survient après les congés de Noël et avant les vacances de février. Elle concentre toutefois une demande très spécifique liée à la reprise des ryth scolaires et à l’absence de vacances dans certaines communes de la métropole nantaise et rennaise.

Le périmètre concerné couvre exclusivement les contrats de restauration collective. Nous excluons ici les événements privés et les restaurants à emporter dont les logiques de pic sont différentes et gérées par l’outil de planification hebdomadaire. Les deux sites de lavage de Rezé et Cesson ont des capacités maximales distinctes. Le site de Rezé traite 18 500 couverts par heure en régime nominal tandis que Cesson en traite 15 200. La somme de ces capacités théoriques est de 33 700 couverts par heure. Cependant, nous travaillons avec un taux de disponibilité machine de 94 % pour anticiper les pannes mineures et les temps de change de bac. La capacité opérationnelle réelle est donc fixée à 31 678 couverts par heure pour l’ensemble du réseau.

Les données sources proviennent de notre système d’information de gestion de flotte. Nous utilisons les historiques de collectes sur trois ans glissants. Les variables d’entrée sont le nombre de couverts collectés par client et par jour. Nous pondérons ces données par le coefficient d’occupation des établissements scolaires. Ce coefficient est fourni par les directions de cantines partenaires et validé manuellement par nos chefs de secteur. Il reflète la présence effective des élèves et du personnel. Une absence scolaire due à une grève ou à une intempérie modifie ce coefficient en temps réel.

## Analyse comparative moyenne glissante et calendrier scolaire

La première étape de la modélisation consiste à comparer la moyenne glissante sur 28 jours avec le calendrier officiel des écoles. Cette comparaison permet d’identifier les décalages structurels. En septembre 2025, la moyenne glissante avait montré une reprise brutale dès le 2 septembre alors que le calendrier officiel indiquait une reprise progressive sur deux jours. Ce décalage de 48 heures a provoqué un dépassement de capacité localisé à Rezé.

Pour janvier 2027, le calendrier scolaire de l’académie de Nantes et de Rennes prévoit une reprise générale le lundi 4 janvier. Cependant, nous savons par expérience que 15 % des établissements scolaires de la zone d’influence choisissent une reprise décalée ou un dispositif d’accueil différent. Nous avons donc croisé la moyenne glissante des collectes de janvier 2024 et janvier 2025 avec les déclarations de nos 420 clients actifs. Les résultats montrent une concentration de 85 % des flux sur le lundi 4 et le mardi 5 janvier. Le mercredi 6 janvier reste stable mais le jeudi 7 connaît une légère baisse due aux absences post-vacances.

La moyenne glissante actuelle, calculée sur les 28 derniers jours, s’établit à 24 150 couverts par jour en moyenne. Ce chiffre est bas car il inclut les jours fériés de fin d’année et les fermetures administratives. Pour la prévision de la semaine du 4 janvier, nous devons isoler le signal de la reprise. Nous appliquons un coefficient de rebond de 1,18 basé sur les années précédentes. Ce coefficient transforme la moyenne de fin décembre en une estimation de début janvier. Le calcul donne 24 150 multiplié par 1,18 soit 28 497 couverts. Nous arrondissons à 28 500 pour la prévision basse.

## Rétrotest de septembre et validation des modèles

Pour valider la robustesse de notre modèle, nous avons effectué un rétrotest sur les données de septembre 2026. Nous avons simulé la prévision du pic de rentrée de septembre en utilisant les données disponibles au 15 août 2026. Le modèle a prédit un pic de 30 400 couverts pour la semaine du 7 septembre. La réalité observée a été de 31 800 couverts. L’écart est de 1 400 couverts soit 4,4 % d’erreur relative.

Cette erreur s’explique par deux facteurs principaux. D’une part, une grève des transports en commun le mardi 8 septembre a réduit les collectes de 800 couverts sur le secteur de Rezé. D’autre part, une erreur de saisie dans le coefficient d’occupation de trois grandes cantines universitaires a sous-estimé la demande de 600 couverts. Ces deux événements étaient imprévisibles au 15 août. En les excluant, l’erreur du modèle serait de 200 couverts soit 0,6 %. Ce niveau de précision est acceptable pour notre dimensionnement.

Nous avons également testé la sensibilité du modèle aux variations de météo. Une semaine de pluie continue réduit la collecte de 3 % en moyenne car les cantines privilégient le service à emporter ou réduisent le nombre de couverts servis. Nous intégrons donc une variable météo dans le scénario haut. Si la semaine du 4 janvier 2027 est pluvieuse, nous ajustons la prévision à la baisse. Si elle est sèche, nous maintenons la prévision centrale.

## Hypothèses autour des menus et impact sur les volumes

Le type de menu servi influence directement le nombre de couverts collectés. Un menu traditionnel avec assiette, bol et verre génère trois couverts. Un menu assiette unique génère un seul couvert mais avec un lavage plus intensif. Nous avons analysé les menus déclarés par les 100 plus gros clients pour la semaine du 4 janvier.

60 % des clients annoncent un menu traditionnel à trois couverts. 30 % proposent un menu assiette unique. 10 % offrent un menu mixte avec une option de salade. Le menu assiette unique implique un volume de vaisselle plus compact mais un temps de lavage plus long par unité. Nous devons donc convertir les couverts en unités de lavage standard. Un couvert traditionnel pèse 0,45 kg. Un assiette unique pèse 0,65 kg. La différence de poids impacte la charge des bacs et la consommation d’eau.

Nous supposons que la part des menus assiette unique restera stable par rapport à 2026. L’impact sur le volume total de couverts est neutre mais l’impact sur la capacité de lavage est positif de 5 %. Nous ajoutons donc 5 % à la charge de travail des machines pour le calcul de la capacité requise. Cela signifie que pour 28 600 couverts prévus, nous devons dimensionner la production comme si nous lavions 29 930 couverts équivalents.

De plus, les événements privés qui se tiennent dans les centres de congrès de Nantes et Rennes pendant cette semaine représentent environ 1 200 couverts supplémentaires. Ces couverts sont gérés séparément mais ils transite par nos sites de lavage. Nous les intégrons dans la capacité totale. Le total des couverts à traiter est donc de 28 600 pour les cantines plus 1 200 pour les événements soit 29 800 couverts.

## Estimation de l’erreur absolue et scénarios

Nous définissons trois scénarios pour la semaine du 4 janvier 2027. Le scénario central est le plus probable. Le scénario haut est une situation de tension. Le scénario bas est une situation de sous-activité.

Le scénario central repose sur une reprise scolaire normale et une météo clémente. Il prévoit 28 600 couverts pour les cantines. L’erreur absolue estimée est de 500 couverts. Cela signifie que la demande réelle sera comprise entre 28 100 et 29 100 couverts avec une probabilité de 90 %.

Le scénario haut intègre une météo sèche et un taux d’occupation scolaire maximal. Il prévoit 31 200 couverts. L’erreur absolue est de 800 couverts. Ce scénario se déclenche si plus de 20 % des écoles font du service à emporter ou si des événements supplémentaires sont annulés et remplacés par des services en salle.

Le scénario bas intègre une météo pluvieuse et des absences scolaires importantes. Il prévoit 26 500 couverts. L’erreur absolue est de 400 couverts. Ce scénario est peu probable mais il permet de tester la flexibilité de nos équipes.

Le tableau suivant résume ces scénarios.

| Scénario | Couverts Cantines | Couverts Événements | Total | Erreur Absolue |
| :--- | :--- | :--- | :--- | :--- |
| Bas | 26 500 | 1 000 | 27 500 | 400 |
| Central | 28 600 | 1 200 | 29 800 | 500 |
| Haut | 31 200 | 1 500 | 32 700 | 800 |

## Proposition au planning et affectation des ressources

Sur la base du scénario central, nous proposons un planning de production spécifique pour la semaine du 4 au 8 janvier 2027. Nous devons augmenter la capacité de lavage de 12 % par rapport à une semaine normale. Cela implique de programmer trois équipes de nuit supplémentaires sur le site de Rezé et deux sur le site de Cesson.

Le lundi 4 janvier est le jour critique. Nous prévoyons 8 200 couverts ce jour-là. La capacité normale est de 6 500 couverts par jour par site. Nous devons donc doubler les heures de lavage. Nous proposons de lancer les machines à 22 h00 la veille et de les arrêter à 14 h00 le lendemain. Cela permet de traiter 8 500 couverts sur le site de Rezé.

Le mardi 5 janvier est également chargé avec 7 800 couverts prévus. Nous maintenons le planning renforcé. Le mercredi 6 janvier redescend à 6 200 couverts. Nous pouvons réduire les heures de nuit. Le jeudi 7 et le vendredi 8 sont plus calmes avec 5 900 et 5 600 couverts respectivement.

Nous demandons au service logistique de préparer 1 500 kits de vaisselle supplémentaires pour couvrir l’erreur absolue du scénario haut. Ces kits seront stockés dans les entrepôts de Rezé et Cesson à partir du 28 décembre 2026. Nous demandons également au service maintenance de réaliser une inspection complète des convoyeurs et des bacs de lavage le week-end du 26 et 27 décembre.

Les chefs de secteur doivent valider les prévisions client par client le 20 décembre 2026. Ils doivent contacter les 50 plus grands clients pour confirmer leurs menus et leurs volumes. Les retours seront compilés par l’équipe Données et pilotage le 22 décembre 2026.

## Points de vigilance et prochaines étapes

Plusieurs points de vigilance doivent être surveillés. Le premier est le taux de retour de la vaisselle. En période de pic, le taux de retour chute souvent de 5 % à cause des fuites de stock chez les clients.
