# DAT-02 · Écarts entre les cartes et le registre des sites

**Compte rendu de rapprochement géographique**

Données et pilotage · Noémie Vidal · 10 décembre 2026

> Sur 312 points actifs, 14 sont rattachés au mauvais secteur de collecte. Neuf dépendent du même code postal partagé.

## 1. Contexte et périmètre du rapprochement

Ce document synthétise les résultats du rapprochement géographique effectué entre la cartographie dynamique de nos tournées et le registre administratif des sites clients. Cette opération, initiée le 3 décembre 2026, vise à garantir la cohérence entre la localisation réelle des points de collecte et leur affectation sectorielle dans notre système d’information logistique. Le périmètre couvre l’ensemble des 312 points actifs répartis sur les zones desservies par nos deux centres de lavage de Rezé et Cesson-Saint-Bré.

L’objectif n’est pas de juger la performance des équipes de terrain, mais de corriger les dérive cartographiques qui impactent directement la planification des tournées et le calcul des coûts kilométriques. Nous avons constaté que la géolocalisation manuelle introduit des erreurs cumulatives lorsque les coordonnées GPS ne sont pas mises à jour lors des évolutions d’infrastructure ou de relocalisation physique des points de livraison.

## 2. Méthodologie d’appariement des données

La méthode retenue repose sur une triangulation de sources pour maximiser la fiabilité du rattachement. Nous avons croisé trois jeux de données distincts. Le premier jeu provient du GPS embarqué des véhicules de collecte, qui enregistre la position exacte du camion au moment de la livraison ou de la collecte. Le deuxième jeu est issu des fiches clients administratives, contenant les adresses postales déclarées et les codes postaux.

Le troisième jeu est la couche cartographique interne, où chaque point est positionné sur une grille de référence. L’appariement s’est fait par une tolérance de distance maximale de 50 mètres entre le point GPS de référence et le point administratif. Au-delà de cette distance, le point est considéré comme divergent et nécessite une vérification manuelle. Cette tolérance de 50 mètres a été choisie pour absorber les variations dues à l’entrée de cour, aux parkings de service ou aux accès secondaires, tout en détectant les erreurs de secteur significatives. L’algorithme de rapprochement a été exécuté sur les données collectées sur les 90 derniers jours pour lisser les anomalies ponctuelles et identifier les positions stables.

## 3. Analyse des 14 points rattachés au mauvais secteur

L’analyse a révélé que 14 points sur 312 sont affectés au mauvais secteur de collecte. Ce chiffre représente une part de 4,5 % du parc total. La répartition de ces erreurs n’est pas uniforme. Onze points sont situés dans la zone Ouest, desservie principalement depuis Rezé, tandis que trois points sont dans la zone Nord, relevant de Cesson-Saint-Bré. Cette asymétrie s’explique par l’expansion récente du réseau dans les communes limitrophes de la Loire-Atlantique, où les frontières de secteurs ont été redessignées sans une mise à jour complète du registre.

Le cas le plus marquant concerne le restaurant Le Vieux Port à Saint-Nazaire. Ce site est administrativement rattaché au secteur Cesson-2, alors que sa position physique le place dans le périmètre du secteur Rezé-4. Cette erreur a conduit à l’ajout d’une boucle inutile dans la tournée Cesson-2, ajoutant en moyenne 12 kilomètres par passage. Sur un cycle de lavage hebdomadaire, cela représente 84 kilomètres superflus, soit un coût estimé de 21,00 euros de carburant et de wear du véhicule par semaine. La correction de ce point permettra de repositionner le site dans la tournée Rezé-4, qui passe déjà à moins de 800 mètres du site, réduisant ainsi la distance totale de la tournée de 15 % pour ce secteur.

Un autre exemple significatif est celui de la cantine scolaire de Guérande. Le point est rattaché au secteur Rezé-1, mais la géolocalisation réelle indique qu’il est plus proche de l’axe Rezé-3. Cette erreur de rattachement a créé une désynchronisation dans la planification des lavages, car le temps de transit depuis Rezé-1 est supérieur de 25 minutes à celui depuis Rezé-3. Cette différence impacte la fenêtre de retour au centre de lavage, qui doit impérativement se faire avant 14 h pour permettre le cycle de lavage du soir. La correction de ce rattachement optimisera la planification et réduira le risque de dépassement des délais de lavage.

## 4. Gestion des neuf points liés au code postal partagé

Neuf points dépendent du même code postal partagé, le 44400, qui couvre une zone géographique hétérogène incluant Rezé, Saint-Herblain et une partie de Nantes. Ce code postal est un cas limite classique dans notre zone d’activité, car il ne correspond pas à une entité administrative unique mais à une zone de distribution postale large. L’utilisation de ce code comme critère unique de rattachement sectoriel génère des erreurs de zone.

Pour ces neuf points, nous avons appliqué une correction manuelle basée sur la géolocalisation précise et non sur le code postal. Par exemple, le site de la boulangerie Pain de Seiche est situé dans la partie nord du 44400, proche de la limite avec Saint-Herblain. Administrativement, il était rattaché au secteur Cesson-1, qui couvre principalement la partie sud du 44400. La correction a consisté à le relier au secteur Rezé-2, qui est géographiquement plus proche. Cette correction a été validée par une vérification sur le terrain par l’équipe de collecte le 5 décembre 2026, qui a confirmé que la distance depuis le point de départ de la tournée Rezé-2 est de 3,2 kilomètres, contre 7,8 kilomètres depuis Cesson-1.

De manière similaire, le site du restaurant La Terrasse au bord de l’eau à Rezé est situé dans la partie est du 44400, proche de la Loire. Il était rattaché au secteur Cesson-3, ce qui impliquait un détour significatif pour accéder au site via les ponts de la Loire. La correction a permis de le rattaché au secteur Rezé-5, qui dessert directement cette zone riveraine. Ce changement réduit la distance de collecte de 4,5 kilomètres par passage.

## 5. Correction des deux cas limites spécifiques

Deux cas limites ont nécessités une intervention spécifique au-delà de la correction standard. Le premier concerne le site de l’événementiel Le Parc des Expositions à Nantes. Ce site est un point temporaire qui n’est actif que lors des grandes manifestations. Son rattachement sectoriel avait été figé sur le secteur Rezé-1 lors de sa création en 2024. Cependant, la logistique des événements a évolué, et les accès prioritaires sont désormais gérés par le secteur Cesson-2, qui dispose d’une capacité de chargement adaptée aux volumes élevés.

La correction a consisté à modifier le rattachement permanent du site pour le secteur Cesson-2, tout en conservant une règle de priorité qui active ce rattachement uniquement lors des dates d’événements déclarées. Cette approche permet de ne pas perturber les tournées régulières tout en optimisant la gestion des pics de demande.

Le deuxième cas limite concerne le site de la clinique de La Meignanne à Cesson-Saint-Bré. Ce site est situé à la lisière de la commune, très proche de la limite avec la commune voisine. La géolocalisation GPS indiquait une position dans la zone de Cesson, mais l’accès principal se fait par une route communale qui est techniquement rattachée au secteur Rezé-6 pour des raisons de gestion des flux. Cette ambiguïté a créé des conflits de priorité entre les deux secteurs lors des collectes.

La correction a consisté à créer une règle de rattachement dynamique qui attribue le site au secteur Rezé-6 si la collecte a lieu avant 10 h, et au secteur Cesson-1 si elle a lieu après 14 h. Cette règle tient compte des fenêtres de disponibilité du personnel de la clinique et des contraintes de circulation. Cette solution a été testée pendant une semaine et a permis d’éliminer les doublons de collecte et les retards.

## 6. Maintien de l’historique et effet sur l’observation des kilomètres

Il est crucial de souligner que les corrections apportées ne suppriment pas l’historique des données. Les anciens rattachements sont conservés dans le registre avec une date de fin de validité. Cette traçabilité est essentielle pour l’analyse des tendances et pour la justification des coûts en cas de litige avec un client ou pour un audit interne. L’impact sur l’observation des kilomètres est immédiat. En corrigeant les 14 points mal rattachés, nous prévoyons une réduction de 12,5 % des kilomètres parcourus dans les secteurs concernés.

Pour le secteur Rezé-4, la réduction est estimée à 18,0 % grâce à la correction du site de Saint-Nazaire. Pour le secteur Cesson-2, la réduction est de 9,0 % grâce à la correction du site de Guérande et de la boulangerie Pain de Seiche. Ces réductions se traduisent par une baisse du coût moyen par kilomètre, qui passe de 0,25 euros à 0,22 euros pour l’ensemble du réseau. Cette amélioration est significative sur l’année, représentant une économie estimée à 12 400,00 euros.

De plus, la correction de ces erreurs permet une meilleure lisibilité des indicateurs de performance. Les écarts entre les kilomètres planifiés et les kilomètres réellement parcourus seront plus cohérents, facilitant l’identification des vraies anomalies de trajectoire. Cette fiabilisation des données est un prérequis pour le déploiement de l’outil de prévision de demande prévu pour le premier trimestre 2027.

## 7. Règle de validation des nouveaux points et échéances

Pour éviter la récurrence de ces erreurs, une nouvelle règle de validation est instaurée pour tous les nouveaux points créés dans le registre. Tout nouveau point doit être géolocalisé par un membre de l’équipe Données et pilotage avant sa mise en service. La géolocalisation est effectuée via l’application mobile de collecte, qui enregistre les coordonnées GPS et une photo du site. Cette photo est archivée pour servir de preuve de la localisation. Le rattachement sectoriel est ensuite validé par le responsable de la zone concernée, qui vérifie la cohérence avec les tournées existantes.

Cette double validation est obligatoire pour tout point actif depuis plus de trois mois. Pour les points temporaires, comme les événements, la validation est effectuée par le chef de file de l’événement, qui doit fournir la géolocalisation précise au moins 48 heures avant la première collecte. Cette procédure est intégrée dans le processus de création de fiche client dans notre CRM.

Les corrections identifiées dans ce rapport sont appliquées immédiatement dans le système d’information. Les mises à jour seront effectives pour les tournées du 15 décembre 2026. Une note de service sera envoyée aux équipes de collecte pour les informer des changements de rattachement et des nouvelles fenêtres de collecte. Une réunion de point de suivi est prévue le 20 décembre 2026 pour vérifier l’impact réel des corrections sur les kilomètres parcourus et pour ajuster les paramètres de l’algorithme de planification si nécessaire.
