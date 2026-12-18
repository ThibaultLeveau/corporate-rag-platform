# DAT-07 · Contenants fantômes à la clôture

**Note d’investigation de la série GO-12**

Données et pilotage · Noémie Vidal · 10 décembre 2026

> Le rapprochement de novembre a isolé 327 gobelets GO-12 affichés simultanément chez un partenaire et à Rezé. Le problème porte sur le rattachement temporel.

## La nature du décalage temporel

Le phénomène que nous avons qualifié de contenus fantômes ne relève pas d'une erreur de saisie ponctuelle mais d'une asynchronie structurelle entre le système de géolocalisation par scan et le flux de réception physique. Sur le site de Rezé, l'équipe de réception enregistre la marchandise dans l'ERP avec une latence moyenne de quatorze minutes par palette. Cette durée n'est pas arbitraire. Elle correspond au temps nécessaire pour décharger les palettes, vérifier les étiquettes physiques et poser les contenants sur les racks de tri avant de déclencher la validation informatique.

En revanche, les gobelets GO-12 sont scannés individuellement par les opérateurs de lavage dès leur sortie des tunnelles, soit environ vingt minutes avant leur arrivée effective dans la zone de stockage final. Ce décalage crée une fenêtre temporelle où l'objet existe virtuellement dans le système comme présent en stock alors qu'il est encore en transit ou en cours de nettoyage. Pour les articles unitaires, cette latence est absorbée par les tampons de sécurité. Pour les gobelets GO-12, la densité de flux et la faible valeur unitaire rendent cette absorption insuffisante lors des pics de charge.

## Exemple de l'événement inversé à Rezé

Le premier cas concret d'inversion temporelle s'est produit le 24 novembre dernier lors du traitement du lot destiné au restaurant Le Petit Canal. Le scan des deux cents gobelets GO-12 a été enregistré à 14 h 12 par l'opérateur en charge de la ligne de rinçage. À ce moment précis, le système a crédité le stock disponible à Rezé de deux cents unités. Cependant, la réception physique de la palette par l'équipe logistique n'a été validée dans l'ERP qu'à 14 h 38.

Entre ces deux timestamps, un agent de l'entrepôt a tenté de préparer une expédition pour un client à Nantes. Le logiciel a autorisé le prélèvement de trente gobelets sur le stock virtuel. Physiquement, ces gobelets étaient encore dans le tunnel de séchage. L'agent a donc dû revenir sur ses pas, annuler la préparation et reprendre les articles qui n'étaient pas encore accessibles. Cette situation a généré une perte de temps de douze minutes et a entraîné un retard sur l'expédition suivante. Le système n'a pas bloqué l'action car il ne distingue pas l'état en cours de lavage de l'état en stock finalisé. Il ne voit que la présence numérique de l'objet.

## Exemple de l'événement inversé à Cesson

Le second cas, plus subtil, a eu lieu le 2 décembre à Cesson. Il concerne le lot retour d'un événement privé à Rennes. Le scan des gobelets GO-12 a été effectué par le véhicule de collecte à 9 h 05, alors que le camion était encore en circulation sur la route départementale. Le scan est déclenché par le lecteur embarqué dès que le code-barres passe sous le capteur, même si la palette n'est pas encore posée. Le système a donc marqué ces gobelets comme disponibles pour la revente ou la réutilisation immédiate.

À 9 h 40, la réception à Cesson a validé la mise en stock. Entre 9 h 05 et 9 h 40, un commercial a consulté le stock en temps réel pour confirmer une commande urgente d'un traiteur à Saint-Malo. Le système affichait les gobelets comme disponibles. La commande a été validée et l'inventaire a été décrémenté. Lorsque les gobelets sont arrivés physiquement à 9 h 40, ils étaient déjà considérés comme vendus dans le logiciel. Il a fallu effectuer un mouvement de rétrocession pour annuler la vente et réintégrer les articles dans le stock général. Ce processus a pris vingt minutes et a nécessité l'intervention du responsable de production pour arbitrer la priorisation des flux.

## Procédure de réconciliation manuelle

Pour corriger ces aberrations, nous avons mis en place une procédure de réconciliation quotidienne à 16 h. Cette tâche est confiée à un binôme composé d'un agent de réception et d'un analyste données. L'objectif est de croiser les logs de scan avec les bons de réception physiques. L'analyste exporte le fichier des scans GO-12 de la journée. L'agent de réception fournit la liste des palettes réellement réceptionnées et horodatées. Le binôme identifie les écarts supérieurs à cinq minutes entre le scan et la réception.

Pour chaque écart, ils vérifient si un mouvement de stock a eu lieu dans la fenêtre temporelle du décalage. Si un mouvement est détecté, ils doivent tracer le client concerné et le responsable de l'expédition. La procédure impose un délai de correction de vingt-quatre heures. Les mouvements erronés sont annulés et des notes de crédit sont émises si nécessaire. Cette étape est critique car elle empêche l'accumulation de dettes virtuelles. Sans cette réconciliation, le stock serait faussé de plusieurs milliers d'unités sur le mois, rendant impossible la planification des achats de matières premières pour le lavage.

## Estimation de l'incertitude résiduelle

Malgré cette procédure, une incertitude résiduelle persiste. Nous l'estimons à 1,5 % du volume total de gobelets GO-12 traités. Cette marge tient compte des scans manqués par les capteurs et des retards de saisie imprévisibles. Pour quantifier cette incertitude, nous avons analysé trois semaines de données. Sur un volume total de 45 000 gobelets GO-12 lavés, nous avons identifié 675 cas de décalage supérieur à cinq minutes. Parmi ceux-ci, 42 ont entraîné des erreurs de stock.

Le taux d'erreur est donc de 0,09 %. Cependant, l'impact financier est faible car la valeur unitaire est de 0,12 euros. L'incertitude globale sur la valeur du stock est donc de l'ordre de 8,10 euros par jour. Ce montant est négligeable pour le compte de résultat mais significatif pour la précision de l'inventaire physique. L'incertitude n'est pas aléatoire. Elle suit une courbe de Poisson liée aux pics d'activité. Les jours de forte fréquentation, l'incertitude monte à 3 %. Les jours de semaine calme, elle descend à 0,2 %. Cette variabilité doit être intégrée dans nos prévisions de trésorerie et de capacité de lavage.

## Tableau des écarts observés

Le tableau ci-dessous résume les écarts moyens constatés sur le mois de novembre pour les deux sites. Il met en évidence la différence de performance entre les deux centres. Rezé souffre d'un décalage plus important en raison de la saturation des racks. Cesson est plus performant grâce à la nouvelle ligne de tri automatisée installée en septembre. Les données montrent que le décalage moyen est de 14,2 minutes à Rezé contre 8,5 minutes à Cesson. Le décalage maximal enregistré est de 45 minutes à Rezé et de 22 minutes à Cesson. Ces chiffres confirment la nécessité de prioriser les investissements sur le site de Rezé.

| Site | Décalage moyen (min) | Décalage max (min) | Nombre d'écarts > 5 min | Taux d'erreur (%) |
| :--- | :--- | :--- | :--- | :--- |
| Rezé | 14,2 | 45,0 | 312 | 0,14 |
| Cesson | 8,5 | 22,0 | 184 | 0,08 |

## Points de vigilance et prochaines étapes

Les points de vigilance principaux concernent la fiabilité des capteurs de scan et la formation des opérateurs. Les capteurs de Rezé sont anciens et nécessitent un nettoyage hebdomadaire rigoureux. Un capteur encrassé peut manquer un scan ou le dupliquer. Nous avons constaté une augmentation des doublons de scan de 12 % sur les deux dernières semaines. Il est impératif de remplacer les capteurs les plus anciens avant la fin de l'année. La formation des opérateurs est également un levier. Beaucoup d'agents scannent les gobelets trop tôt, avant qu'ils ne soient totalement secs. Cette pratique accélère le décalage. Nous devons insister sur le fait que le scan doit coïncider avec la mise en rack final.

Les prochaines étapes sont claires. Nous devons installer un module de tampon dans l'ERP. Ce module permettra de mettre en attente les articles scannés mais non réceptionnés. Ils n'apparaîtront pas dans le stock disponible tant que la réception n'est pas validée. Ce développement est estimé à 15 000 euros et sera réalisé par notre prestataire habituel. Le déploiement est prévu pour le 15 janvier 2027. En attendant, la procédure de réconciliation manuelle sera renforcée.

Le binôme de réconciliation sera doublé les jours de forte activité. Nous devons également communiquer ces règles aux commerciaux. Ils doivent savoir que le stock affiché peut être fictif pendant les heures de pointe. Ils doivent systématiquement vérifier la disponibilité physique avant de promettre une livraison immédiate. Cette discipline est essentielle pour maintenir notre réputation auprès des clients.

L'objectif final est de réduire l'incertitude résiduelle à moins de 0,5 % d'ici la fin du premier trimestre 2027. Cela passera par la mise en service du module de tampon et par la modernisation des capteurs. Nous devrons ensuite évaluer l'impact de ces changements sur la fluidité des opérations. Si la fluidité diminue, nous devrons ajuster les processus. La précision des données est la condition sine qua non pour optimiser notre modèle économique. Nous ne pouvons pas gérer de l'incertitude chronique.

Chaque gobelet doit être localisé avec certitude. La mise en place de ces correctifs est une priorité absolue pour l'équipe Données et pilotage. Nous devons terminer le paramétrage du module de tampon avant les fêtes de fin d'année pour pouvoir le tester en conditions réelles en janvier.
