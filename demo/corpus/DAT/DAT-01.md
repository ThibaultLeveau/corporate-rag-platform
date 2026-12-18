# DAT-01 · Calcul du taux de retour à trente jours

**Dictionnaire des indicateurs de parc**

Données et pilotage · Noémie Vidal · 10 décembre 2026

> Le taux R30 de la cohorte d’octobre s’élève à 96,4 % avec 48 200 pièces revenues sous trente jours pour 50 000 sorties éligibles.

## Rattachement des retours à la sortie d’origine

Le calcul du taux de retour à trente jours repose sur une logique stricte de traçabilité entre la sortie d’une pièce du parc et son réentrée physique dans nos centres de lavage de Rezé ou de Cesson. Chaque pièce réemployable, qu’il s’agisse d’un gobelet en polypropylène, d’une assiette en mélamine ou d’un verre en verre technique, porte un identifiant unique scanné lors de la remise au client. Cet identifiant crée un lien indissoluble avec la date et l’heure précises de la sortie. Le point de bascule n’est pas la date de commande ou la date de livraison, mais le moment exact où la pièce quitte notre zone de contrôle qualité pour rejoindre le véhicule de transport ou le point de retrait du client.

Lorsqu’un client restitue une pièce, le système de gestion de parc attribue automatiquement cette action à la sortie la plus récente pour laquelle la pièce n’a pas encore été clôturée par un retour complet. Si une pièce a fait l’objet de plusieurs sorties successives sans retour intermédiaire, ce qui arrive rarement mais doit être géré, le rattachement se fait à la dernière sortie validée. Cette règle évite de compter une pièce plusieurs fois pour un seul cycle ou d’ignorer un retour partiel. La cohérence de cette attribution est vérifiée chaque nuit par le script de consolidation des données issues des scanners optiques et des saisies manuelles sur les tablettes des chauffeurs.

## Définition des sorties éligibles et exclusions

Pour déterminer le dénominateur de notre indicateur, il est impératif de définir ce qui constitue une sortie éligible au calcul du taux R30. Sont exclus de ce périmètre les pièces utilisées en interne pour les tests de lavage, les pièces destinées à la démonstration commerciale ou les pièces en cours de réparation ou de remplacement. Ces cas représentent environ 2 % de l’activité totale, un volume non négligeable qui fausserait l’analyse si intégré sans distinction.

Les sorties effectuées par des clients en situation de litige commercial ou de suspension d’activité sont également écartées du calcul principal. Cette décision a été prise lors de la revue de processus de septembre dernier car ces situations créent des distorsions temporelles imprévisibles. De même, les pièces sorties lors d’événements ponctuels de moins de vingt-quatre heures sont traitées dans un module spécifique de gestion des flux courts, distinct du parc réemployable standard. Ce module permet de séparer les cycles ultra-rapides des cycles de cantines scolaires ou de restaurants qui s’étalent sur plusieurs semaines.

## Traitement des retours partiels et des lots mixtes

La réalité du terrain impose de gérer des retours qui ne correspondent jamais parfaitement aux sorties initiales. Un client livre un lot de vaisselle qui contient des pièces issues de sorties différentes ou qui a été complété par des pièces neuves non tracées. Le système applique alors une règle de pro-rata basée sur les quantités par type de référence. Par exemple, si un client restitue cinquante gobelets identiques et que son historique montre deux sorties récentes de trente et vingt pièces respectivement, le retour est affecté intégralement à la sortie la plus récente jusqu’à épuisement de la quantité, puis le reliquat est imputé sur la sortie antérieure.

Cette approche simplifiée, validée par l’équipe logistique, privilégie la rapidité de traitement par rapport à une traçabilité pièce par pièce qui serait techniquement impossible à cette échelle. Nous acceptons une marge d’erreur estimée à moins de 0,5 % sur la globalité du parc. En cas de retour partiel, où le client ne restitue qu’une fraction des pièces sorties, le taux R30 est calculé sur la base de la quantité effectivement revenue. Si un client sort 100 pièces et n’en restitue que 80 dans les trente jours, le taux pour cette cohorte spécifique sera de 80 %, indépendamment des pertes définitives qui seront comptabilisées plus tard dans le bilan de perte de parc.

## Distinction avec le taux brut mensuel

Il est fréquent de confondre le taux R30 avec le taux brut de retour observé sur un mois calendaire. Le taux brut est un indicateur de flux qui mesure la quantité de pièces revenues divisée par la quantité de pièces sorties pendant la même période. Il est influencé par le calendrier, les ponts fériés et les pics d’activité saisonniers. Le taux R30, lui, est un indicateur de performance de cohorte qui suit un groupe de pièces sur une durée fixe de trente jours après leur sortie, quel que soit le mois de référence.

La différence entre ces deux mesures peut être significative. En novembre dernier, le taux brut a chuté à 91,2 % à cause d’un volume de sorties très élevé en fin de mois, dont les retours se sont étalés sur les premiers jours de décembre. Le taux R30 de la cohorte de fin novembre, calculé en décembre, a montré une tendance plus stable car il lisse l’effet de bord temporel. Utiliser le taux brut pour piloter la performance de fidélisation du client serait une erreur d’interprétation majeure, car il ne reflète pas la capacité réelle du client à restituer sa vaisselle dans les délais contractuels.

## Pièges de fin de période et cohérence des cohortes

Le calcul du taux R30 présente une difficulté technique majeure liée aux cohortes incomplètes. Une cohorte est dite complète trente jours après la date de sortie. Pour la cohorte du 10 décembre, le taux ne pourra être figé et analysé de manière fiable que le 9 janvier 2027. Jusqu’à cette date, les valeurs affichées sur le tableau de bord sont estimatives et doivent être lues avec prudence. Les pièces sorties le 25 décembre, par exemple, ne seront éligibles au calcul final du taux R30 que début janvier, ce qui crée un décalage naturel entre la date de sortie et la date de mesure.

Nous devons éviter de comparer des cohortes de dates différentes sans ajustement saisonnier. La cohorte de début décembre, qui englobe les fêtes de fin d’année, présente des comportements de retour différents de celle de début janvier. Les délais de restitution s’allongent souvent de trois à cinq jours durant les périodes de vacances scolaires et de congés. Nos modèles de prévision intègrent ces facteurs saisonniers pour ajuster les objectifs de taux R30. L’objectif standard reste fixé à 95 %, mais pour les périodes de forte affluence touristique ou de fêtes, un seuil de 93 % est considéré comme acceptable, sous réserve d’une explication documentée par le responsable commercial.

## Répartition des responsabilités et échéances

La production de cet indicateur est une tâche partagée entre l’équipe Données et pilotage, que je dirige, et les responsables logistiques des sites de Rezé et de Cesson. Les équipes terrain sont responsables de la qualité des données à la source, c’est-à-dire de la saisie rigoureuse des sorties et des retours via les terminaux portables. Elles doivent signaler immédiatement toute anomalie de scan ou toute pièce introuvable dans les vingt-quatre heures suivant la collecte.

Ma responsabilité consiste à valider les scripts de calcul, à vérifier la cohérence des données agrégées et à produire le rapport mensuel consolidé. Le rapport est diffusé le troisième jour ouvrable de chaque mois pour la cohorte de l’mois précédent. Par exemple, le rapport de la cohorte de novembre sera disponible le 5 décembre. Les responsables commerciaux disposent de ce rapport pour mener leurs entretiens de suivi avec les clients ayant un taux R30 inférieur à 90 % sur trois mois consécutifs.

## Analyse de la cohorte d’octobre et points de vigilance

La cohorte d’octobre 2026 affiche un taux R30 de 96,4 %, un résultat supérieur à l’objectif annuel. Sur 50 000 sorties éligibles, 48 200 pièces sont revenues dans les délais. Les 1 800 pièces non revenues à ce stade sont en cours de recensement. L’analyse par site montre que le site de Rezé a un taux de 97,1 % tandis que Cesson s’établit à 95,8 %. Cette différence s’explique par la présence d’un client majeur à Cesson qui a connu des difficultés de stockage en fin de mois.

Nous avons identifié trois points de vigilance pour la période à venir. Premièrement, la météo hivernale peut ralentir les tournées de collecte, ce qui impacte les délais de retour. Deuxièmement, la saturation des flux de lavage en décembre pourrait créer des bouchons qui retardent la validation des retours dans le système informatique, faussant temporairement les chiffres. Troisièmement, l’arrivée de nouveaux clients dans le secteur des événements ponctuels nécessite une attention particulière sur la qualité de la formation à la restitution.

L’analyse détaillée des 1 800 pièces non revenues indique que 120 pièces sont perdues définitivement et seront remplacées par le stock tampon. Les 1 680 restantes sont attendues dans les quinze jours suivant la date limite. Le suivi de ces pièces est assuré par le service recouvrement qui envoie des relances automatisées. Le taux final de la cohorte d’octobre sera mis à jour le 9 novembre 2026 pour inclure ces retours tardifs, mais la valeur de 96,4 % reste la référence officielle pour le pilotage mensuel.

Le prochain point de contrôle aura lieu le 15 décembre lors de la réunion hebdomadaire des opérations, où nous examinerons les premiers retours de la cohorte de décembre pour anticiper les éventuels dérives liées aux fêtes de fin d’année.
