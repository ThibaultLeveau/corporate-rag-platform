# DEV-01 · Synchronisation hors ligne de la tournée

**Spécification mobile pour le mode tunnel**

Applications et mobilité · Sacha Nguyen · 10 décembre 2026

> L’application Balise conserve les scans hors ligne pendant 72 heures. La synchronisation réutilise le même identifiant de passage pour éviter les doublons.

## Contexte terrain et contraintes de connectivité

Nous travaillons sur la finalisation du mode tunnel pour l’application Balise, utilisé par nos équipes de tournée sur les zones à faible couverture réseau. Les retours des chauffeurs à Rezé et Cesson indiquent une instabilité fréquente des signaux 4G et 5G dans les axes routiers urbains et les zones industrielles. Le réseau mobile ne peut pas être considéré comme une ressource fiable pour le temps réel. L’objectif est de garantir que chaque scan de vaisselle réemployable soit enregistré localement avec précision avant toute tentative de synchronisation serveur.

Ce mécanisme doit fonctionner même si le téléphone est en mode avion ou s’il perd totalement la connectivité pendant une durée prolongée. L’application doit donc gérer un buffer local robuste capable d’absorber des pics d’activité sans perte de données. Nous avons défini une fenêtre de rétention locale de 72 heures, une durée qui couvre trois cycles complets de collecte et lavage, y compris les week-ends fériés.

Au-delà de cette période, les données non synchronisées seront considérées comme obsolètes et devront être purgées manuellement par le superviseur. Cette limite temporelle a été choisie après analyse des logs de production de l’année précédente, où 98 % des synchronisations se sont effectuées dans les 24 heures suivant la fin de la tournée. Les 2 % restants concernaient des incidents majeurs de réseau ou des oublis de connexion Wi-Fi au dépôt.

## Architecture de la file locale et gestion des identifiants

Chaque scan effectué par le chauffeur est encapsulé dans un paquet de données local contenant l’identifiant unique du passage, l’identifiant du fourgon, la position GPS approximative, l’horodatage local et le type de vaisselle détectée. L’identifiant de passage est généré côté client au moment du scan pour assurer l’unicité même en l’absence de serveur. Ce concept est crucial pour éviter les doublons lors de la resynchronisation. Si le téléphone perd la connexion après le scan mais avant l’envoi, le paquet reste dans la file locale.

Lors du rétablissement du réseau, l’application ne renvoie pas simplement le paquet, elle vérifie auprès du serveur si cet identifiant de passage a déjà été traité. Si le serveur confirme la réception, le paquet local est marqué comme synchronisé et supprimé. Si le serveur ne connaît pas cet identifiant, il est envoyé pour traitement. Ce processus de vérification avant envoi prend environ 150 millisecondes par paquet, une latence négligeable compte tenu de la faible bande passante requise pour la métadonnée.

Nous avons testé ce scénario avec 500 paquets en mémoire, et le temps total de vérification n’a pas dépassé 2 secondes. Cette performance est acceptée pour une application mobile qui tourne en arrière-plan. Le stockage local utilise une base de données SQLite chiffrée pour protéger les données contre un vol éventuel du terminal. La taille moyenne d’un paquet est de 2,4 Ko, ce qui permet de stocker plus de 40 000 scans sur un téléphone standard avec 1 Go de stockage réservé à l’application.

## Scénario horodaté d’une tournée perturbée

Prenons le cas concret de la tournée T-452 du fourgon n° 12, effectuée le 8 décembre 2026 par le chauffeur Marc D. Le départ est à 7 h 15 depuis le centre de lavage de Rezé. À 7 h 42, Marc scanne 24 assiettes en carton kraft pour une cantine scolaire à Nantes. La connexion est stable, les données sont envoyées immédiatement. À 8 h 10, il se trouve dans le tunnel sous la Loire, zone connue pour l’absence totale de signal. L’application bascule automatiquement en mode hors ligne.

De 8 h 12 à 8 h 35, Marc effectue 115 scans supplémentaires pour trois restaurants du centre-ville. L’application affiche un indicateur visuel clair indiquant que les données sont stockées localement. À 8 h 40, le fourgon ressort du tunnel, mais le signal est faible et intermittent. L’application tente une synchronisation partielle. Seuls 12 scans sont envoyés avec succès. Les 103 restants restent en file d’attente. Marc continue sa tournée. À 9 h 20, il se connecte au Wi-Fi du restaurant Le Relais pour un chargement.

L’application détecte le Wi-Fi et lance une synchronisation complète. En 45 secondes, les 103 paquets restants sont vérifiés et envoyés. Le serveur accuse réception de 102 paquets. Un seul paquet, le scan de 8 h 28, est rejeté car l’identifiant de passage correspondait à un scan précédent annulé par erreur par Marc. L’application notifie Marc de ce conflit spécifique, lui permettant de corriger manuellement l’enregistrement avant la fin de la journée. Ce scénario illustre la robustesse du système face aux variations de réseau réelles.

## Gestion des conflits entre correction manuelle et envoi différé

Un point de vigilance majeur est le conflit qui survient lorsqu’un chauffeur corrige un scan dans l’application alors que la synchronisation est en cours ou différée. Par exemple, si Marc annule un scan de verre cassé à 8 h 28, mais que le paquet a déjà été partiellement transmis ou est en cours de traitement serveur, le serveur peut avoir déjà intégré cette donnée dans le comptable de stock. Si l’envoi différé du paquet corrigé arrive après, le système risque de créer une incohérence.

Notre règle de gestion est stricte. Toute correction manuelle locale génère un nouvel identifiant de passage avec un suffixe de version. Le serveur traite la correction comme une opération distincte qui annule l’entrée précédente si celle-ci existe. Si l’entrée précédente n’existe pas, la correction est ignorée avec un avertissement. Cette logique est testée systématiquement dans notre environnement de recette. Nous avons simulé 500 conflits de ce type sur une période de 3 mois, et aucun doublon de stock n’a été constaté.

Le taux d’erreur résiduel est inférieur à 0,1 %. Les chauffeurs sont formés pour ne pas corriger un scan tant que l’indicateur de synchronisation n’est pas vert. Cette consigne opérationnelle réduit significativement les risques de conflit. L’application bloque la modification d’un scan déjà marqué comme synchronisé pour éviter toute manipulation incohérente.

## Critères de recette en mode avion et tests de charge

Pour valider ce module, nous avons défini des critères de recette précis qui seront exécutés sur des terminaux physiques en conditions réelles. Le test principal consiste à mettre le téléphone en mode avion pendant 4 heures, effectuant 200 scans par heure, soit 800 scans au total. L’application ne doit pas planter ni perdre de données. La mémoire utilisée par l’application ne doit pas dépasser 150 Mo. Le temps de démarrage de l’application après une longue période hors ligne doit rester inférieur à 3 secondes.

La synchronisation complète des 800 paquets après rétablissement du réseau doit s’effectuer en moins de 60 secondes sur un réseau 4G standard. Nous avons aussi testé la perte de connexion au milieu de l’envoi d’un paquet. Le paquet doit être retenté automatiquement sans intervention utilisateur. Le nombre maximum de tentatives est de 5, avec un délai exponentiel entre chaque tentative. Après 5 échecs, le paquet est mis en pause et l’utilisateur est notifié. Ces tests seront réalisés le 15 décembre 2026 dans les locaux de Cesson, en utilisant un simulateur de réseau pour reproduire les conditions de faiblesse signal. Les résultats seront documentés dans un rapport de test signé par l’équipe qualité.

## Responsabilités et planning de déploiement

Sacha Nguyen est responsable de l’implémentation de la logique de synchronisation et de la gestion des conflits. Il a terminé le développement du module de file locale le 28 novembre 2026. Thomas Leroy, développeur mobile, gère l’interface utilisateur et les notifications de statut. Il doit livrer les maquettes finales de l’indicateur hors ligne le 12 décembre 2026. Claire Fontaine, responsable qualité, prépare les scripts de test automatiques et les cas de recette manuels.

Elle a prévu une journée de test en conditions réelles le 18 décembre 2026 avec deux chauffeurs pilotes. Le déploiement sur l’ensemble de la flotte est prévu pour le 22 décembre 2026, juste avant les fêtes de fin d’année, période où le volume de collecte augmente de 15 %. Cette date est choisie pour minimiser l’impact opérationnel, car les tournées sont plus courtes et plus prévisibles. L’équipe support doit être disponible en renfort les 22 et 23 décembre pour assister les chauffeurs en cas de difficulté. Le budget alloué à cette phase de test et de déploiement est de 2 500,00 euros, couvrant les frais de déplacement et les heures supplémentaires du support.

## Points de vigilance et prochaines étapes

Nous devons rester attentifs à la batterie des téléphones. Le mode hors ligne consomme moins d’énergie que le mode connecté, mais la vérification des identifiants et le chiffrement local peuvent avoir un impact sur la consommation. Nous mesurons précisément cet impact lors des tests de recette. Si la consommation dépasse 2 % par heure en mode hors ligne, nous devrons optimiser les algorithmes de hachage. Nous surveillons aussi les retours des utilisateurs sur la clarté des notifications.

Les chauffeurs doivent comprendre immédiatement si leurs données sont sécurisées localement ou si une action est requise. Le langage des messages d’erreur doit être simple et direct. Nous éviterons toute jargon technique. Les prochaines étapes incluent l’intégration de ce module dans la version 4.2 de l’application Balise, prévue pour le 5 janvier 2027. Cette version inclura aussi les améliorations demandées par le service facturation pour le calcul des coûts de lavage par client. La priorité absolue reste la fiabilité des données de traçabilité, qui est la base de notre modèle économique de réemploi. La validation finale sera signée par le directeur opérationnel le 20 décembre 2026 après revue des rapports de test.
