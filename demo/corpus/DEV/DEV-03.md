# DEV-03 · Version 4.7 du portail partenaires

**Dossier de mise en production**

Applications et mobilité · Sacha Nguyen · 10 décembre 2026

> La version 4.7 du portail Escale sera ouverte à 12 établissements pilotes le 15 décembre à 9 h. Le retour en arrière se décide avant 11 h.

## Contexte et périmètre de la livraison

Nous abordons la dernière ligne droite avant l’ouverture du portail Escale en version 4.7. Cette mise à jour n’est pas un simple rafraîchissement cosmétique mais une refonte profonde de trois parcours critiques pour nos utilisateurs. L’objectif est de réduire la friction administrative qui freine la collecte des vaisselles réemployables dans nos zones de Rezé et Cesson. Nous avons travaillé sur la simplification des demandes de lavage, la visualisation des stocks disponibles en temps réel et la gestion des litiges liés aux retours de casse.

Le périmètre concerne exclusivement les établissements pilotes qui ont accepté de tester ces nouveaux flux. Il s’agit de douze sites répartis entre la métropole nantaise et le sud de la Loire-Atlantique. Ces sites représentent un volume de 15 000 articles traités par semaine, ce qui constitue un échantillon statistiquement pertinent pour valider la stabilité des serveurs. L’infrastructure technique a été dimensionnée pour supporter un pic de connexions de 500 utilisateurs simultanés, soit trois fois le volume actuel. Nous avons prévu une montée en charge automatique si le trafic dépasse 80 % de cette capacité.

L’équipe Applications et mobilité a pris en charge le développement des interfaces mobiles et web. L’équipe DevOps assure le déploiement conteneurisé et la surveillance des logs. L’équipe Qualité a piloté les tests fonctionnels et de non-régression. Ma responsabilité est de garantir que l’expérience utilisateur reste fluide sur les terminaux anciens encore présents dans certaines cuisines professionnelles. Nous avons testé spécifiquement sur des tablettes Android version 9 et des navigateurs Safari version 14, car ce sont les équipements les plus répandus chez nos clients bouchers et traiteurs.

## Refonte du parcours de demande de lavage

Le premier changement majeur concerne la création d’une demande de lavage. Auparavant, l’utilisateur devait remplir un formulaire de douze champs avec des validations complexes. Nous avons réduit ce processus à quatre étapes simples. L’utilisateur sélectionne d’abord le type de vaisselle via une grille visuelle avec des icônes claires. Ensuite, il saisit la quantité estimée. Troisièmement, il choisit la date de collecte souhaitée parmi les créneaux disponibles. Enfin, il valide le bon de commande.

Cette simplification s’appuie sur une intelligence artificielle légère qui prédit les besoins habituels de chaque établissement. Si un restaurant a toujours demandé 200 assiettes le vendredi, le système propose cette quantité par défaut. L’utilisateur n’a qu’à confirmer ou modifier. Les tests montrent que ce paramétrage pré-rempli est accepté dans 85 % des cas. Le temps moyen de saisie est passé de 4 minutes à 45 secondes. Cette économie de temps est significative pour les chefs de rang qui gèrent les commandes en début de service.

Nous avons également intégré une alerte de stock en temps réel. Si l’utilisateur demande plus d’articles que le stock disponible dans le centre de lavage le plus proche, le système bloque la validation et propose automatiquement le centre alternatif. Par exemple, si le stock de Rezé est épuisé pour les verres, le système oriente la demande vers Cesson avec un calcul automatique du supplément de transport éventuel. Cette logique de repli évite les ruptures de service et les appels téléphoniques inutiles.

## Visualisation des stocks et gestion des créneaux

Le deuxième parcours modifié est la consultation des stocks et la réservation des créneaux de collecte. Nous avons remplacé la liste textuelle par un tableau de bord interactif. L’utilisateur voit désormais une carte de la région avec les deux centres de lavage. Chaque centre affiche son taux de remplissage actuel par catégorie de vaisselle. Une couleur vert, orange ou rouge indique la disponibilité.

Le créneau de collecte est affiché sous forme de calendrier horizontal. Les jours passés sont grisés. Les jours disponibles sont en bleu. Les jours saturés sont en gris foncé avec une mention « Complet ». L’utilisateur peut cliquer sur un jour pour voir les heures de passage restantes. Cette interface permet de visualiser instantanément les contraintes logistiques. Nous avons ajouté un fil d’information qui notifie l’utilisateur si un créneau est annulé ou décalé pour cause de problème de transport.

La précision des données de stock est cruciale pour la fiabilité de ce parcours. Nous avons synchronisé la base de données du portail avec le système de gestion d’entrepôt toutes les 15 minutes. En cas de décalage supérieur à 2 %, une alerte est envoyée à l’équipe logistique pour vérification manuelle. Les tests ont révélé que la synchronisation automatique est fiable à 99,8 %. Les 0,2 % restants concernent les articles en cours de lavage qui ne sont pas encore comptabilisés dans le stock disponible. Nous avons choisi d’afficher un stock « théorique » légèrement inférieur au stock réel pour garantir la disponibilité lors de la collecte.

## Gestion simplifiée des litiges de casse

Le troisième changement concerne la déclaration des casses et la gestion des litiges. C’est le parcours le plus sensible car il implique des facturations et des relations commerciales. Nous avons créé un module dédié accessible directement depuis l’historique des collectes. L’utilisateur peut photographier l’article cassé et joindre la photo à son dossier. Il sélectionne ensuite la cause supposée de la casse parmi une liste déroulante.

Le système analyse la photo et la compare aux photos de référence des articles standards. Si la casse est visible et conforme aux critères de dégradation, le système propose une déduction automatique sur la prochaine facture. Si la casse est douteuse, le dossier est transmis à un agent de support humain. Ce agent dispose d’une interface de validation avec accès aux vidéos de lavage si disponibles. Le délai de traitement est de 48 heures.

Nous avons introduit une notion de tolérance. Chaque établissement bénéficie d’un quota de casse gratuit mensuel calculé sur son volume de vaisselle. Pour un volume de 1 000 articles, la tolérance est de 1 % soit 10 articles. Au-delà de ce quota, la facturation s’applique. Cette approche réduit les micro-litiges qui encombraient le support téléphonique. Les tests montrent que 70 % des déclarations de casse sont résolues automatiquement sans intervention humaine. Le taux de contestation des déductions automatiques est passé de 12 % à 3 %.

## Matrice des essais et résultats chiffrés

Nous avons mené une campagne de tests intensifs sur trois semaines. Voici la synthèse des essais effectués et leurs résultats.

| Parcours testé | Nombre de tests | Taux de réussite | Temps moyen | Anomalies bloquantes |
| :--- | :--- | :--- | :--- | :--- |
| Création de demande | 500 | 98 % | 45 s | 0 |
| Consultation stock | 300 | 99 % | 12 s | 0 |
| Réservation créneau | 400 | 97 % | 30 s | 2 |
| Déclaration casse | 200 | 95 % | 90 s | 1 |
| Reprise de session | 100 | 100 % | 5 s | 0 |

Les deux anomalies bloquantes sur la réservation de créneau concernaient un conflit de dates lors de la mise à jour du calendrier hebdomadaire. Nous avons corrigé la logique de verrouillage des dates. L’anomalie sur la déclaration de casse concernait un format de photo non supporté. Nous avons ajouté un convertisseur automatique dans le backend. Toutes les anomalies ont été corrigées et re-testées avec succès.

Les performances de charge ont été testées avec un outil de simulation. Nous avons généré 500 connexions simultanées pendant 30 minutes. Le temps de réponse moyen de l’API est resté sous 200 ms. Le taux d’erreur HTTP 500 est resté à 0 %. La mémoire serveur n’a pas dépassé 60 % de la capacité allouée. Ces chiffres confirment la robustesse de l’application pour le volume de trafic attendu.

## Critères d’arrêt et plan de retour arrière

Nous avons défini des critères d’arrêt clairs pour la mise en production du 15 décembre. Si l’un de ces critères est atteint avant 11 heures, nous déclencherons le retour arrière vers la version 4.6. Le retour arrière sera effectué en moins de 15 minutes grâce à notre infrastructure de conteneurs.

Le premier critère est un taux d’erreur des transactions supérieur à 2 % sur la première heure. Le deuxième critère est un temps de réponse moyen supérieur à 1 seconde. Le troisième critère est l’impossibilité pour les utilisateurs pilotes de se connecter ou de créer une demande. Le quatrième critère est une défaillance du service de synchronisation des stocks.

Si un critère est atteint, l’équipe DevOps bascule le trafic sur la version 4.6. Les données saisies dans la version 4.7 pendant la période de test seront conservées et migrées manuellement si nécessaire. Nous avons prévu une procédure de bascule automatique si le monitoring détecte une anomalie critique. Cette procédure a été testée deux fois avec succès. Elle permet de restaurer la stabilité du service en quelques minutes.

L’équipe de support sera renforcée le 15 décembre. Six agents supplémentaires seront disponibles pour traiter les incidents. Ils disposeront d’une console de supervision en temps réel. Ils pourront forcer la bascule manuelle si nécessaire. Un canal de communication dédié sera ouvert avec les douze établissements pilotes pour recueillir leurs retours en direct.

## Information des partenaires et échéances

Les douze établissements pilotes ont été informés de la date de mise en production le 1er décembre. Nous avons organisé trois sessions de formation à distance pour leurs équipes de gestion. Chaque session a duré 45 minutes. Nous avons fourni un guide utilisateur simplifié de 6 pages. Ce guide est accessible depuis le portail et contient des captures d’écran des nouveaux parcours.

Nous avons demandé à chaque établissement de désigner un référent qui sera disponible le 15 décembre entre 9 heures et 11 heures. Ce référent aura pour rôle de tester les parcours principaux et de nous signaler toute anomalie. Nous avons reçu les noms des douze référents. Ils ont confirmé leur disponibilité.

L’échéance de la validation finale est fixée au 12 décembre à 17 heures. À cette date, nous terminerons les derniers tests de non-régression. Nous clôturerons les tickets de bug ouverts. Nous vérifierons la configuration des environnements de production. Le 13 et 14 décembre, nous resterons en veille technique. Aucun changement de code ne sera accepté après le 12 décembre.

Le 15 décembre à 8 heures 30, l’équipe DevOps effectuera le dernier déploiement des conteneurs. À 9 heures, le portail sera ouvert aux pilotes. Nous surveillerons les métriques en continu. À 11 heures, nous prendrons la décision de maintenir ou de revenir en arrière. Cette décision sera communiquée aux pilotes et à la direction par téléphone. Nous enverrons un e-mail de confirmation dans les 10 minutes suivant la décision.

Nous tenons à remercier les équipes qui ont travaillé sur cette version. La collaboration a été étroite et efficace. Nous avons résolu les problèmes techniques avec pragmatisme. Nous sommes confiants dans la qualité de la livraison. La version 4.7 devrait améliorer la satisfaction de nos clients et réduire la charge de travail de nos équipes opérationnelles. Nous resterons vigilants pendant les deux premières semaines de production pour ajuster les paramètres si nécessaire. La stabilité du service est notre priorité absolue. Nous ferons le bilan complet de cette mise en production le 22 décembre lors du comité de pilotage.
