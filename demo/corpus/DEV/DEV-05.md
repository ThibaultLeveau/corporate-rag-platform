# DEV-05 · Contrat d’échange des bons de retour

**Note d’architecture du flux Marée**

Applications et mobilité · Sacha Nguyen · 10 décembre 2026

> Le flux Marée attend un fichier UTF-8 chaque soir à 22 h 15. Le couple site et numéro de bon doit être unique sur l’exercice.

Le flux Marée représente l’articulation vitale entre nos opérations terrain et notre comptabilité. Il s’agit de l’interface par laquelle les camions de collecte transmettent les données de retours de vaisselle réemployable aux deux centres de lavage de Rezé et Cesson. Depuis la migration du système legacy en mars 2025, nous avons stabilisé les volumes, mais la complexité des données exige une rigueur absolue. Cette note détaille l’architecture technique du flux, les règles de validation, la gestion des anomalies et les mécanismes de surveillance mis en place pour garantir l’intégrité des données de fin d’exercice.

## Structure du fichier et schéma des champs

Le fichier échangé chaque soir doit être encodé en UTF-8 sans BOM. Le format est CSV délimité par des points-virgules pour éviter les conflits avec les adresses postales contenant des virgules. L’en-tête est fixe et ne doit jamais être modifié. La première colonne, `code_site`, identifie le lieu de collecte. Deux valeurs sont acceptées, `REZE` pour le centre de Rezé et `CESSON` pour celui de Cesson. La deuxième colonne, `num_bon`, contient le numéro unique du bon de retour généré par l’application mobile des chauffeurs.

Ce numéro est un entier de huit chiffres, préfixé par l’année en cours, par exemple `26001234`. La troisième colonne, `quantite`, indique le nombre de pièces retournées, un entier positif ou nul. La quatrième, `type_vaisselle`, précise la catégorie, avec les valeurs `ASSIETTE`, `VERRE`, `COUVER` ou `MIXTE`. La cinquième colonne, `statut_retour`, est un flag binaire, `1` pour un retour validé et `0` pour un retour annulé ou refusé à la réception. Enfin, la sixième colonne, `horodatage`, suit le format ISO 8601, `YYYY-MM-DDTHH:MM:SS`.

Le couple `code_site` et `num_bon` constitue la clé primaire logique du fichier. Cette unicité est vérifiée au niveau de la base de données cible. Toute tentative d’insertion d’un doublé déclenche une erreur d’intégrité et bloque la ligne concernée. Nous avons observé en 2025 que 12 % des erreurs de production provenaient de doublons causés par des retransmissions réseau. L’application mobile a donc été patchée pour verrouiller l’envoi après la première confirmation, mais le contrôle serveur reste le filet de sécurité final.

## Exemples de lignes valides et refusées

Pour illustrer la conformité, voici des lignes types. Une ligne valide pour le centre de Rezé serait `REZE;26001501;45;ASSIETTE;1;2026-12-10T18:30:00`. Cette ligne indique un retour de 45 assiettes validé à 18 h 30. Une autre ligne valide pour Cesson est `CESSON;26001502;120;VERRE;1;2026-12-10T19:15:00`. Elle représente 120 verres retournés.

En revanche, plusieurs cas de refus sont fréquents. Une ligne avec un code site inconnu, comme `NANTES;26001503;10;MIXTE;1;2026-12-10T18:00:00`, est rejetée car `NANTES` n’est pas un centre de lavage actif. Une ligne avec un horodatage invalide, `REZE;26001504;20;COUVER;1;2026/12/10 18:00`, est refusée car le format ne respecte pas l’ISO 8601. De même, une ligne avec une quantité négative, `CESSON;26001505;-5;ASSIETTE;1;2026-12-10T18:45:00`, est rejetée car les quantités ne peuvent pas être négatives. Enfin, un doublé sur le couple clé, si la ligne `REZE;26001501;45;ASSIETTE;1;2026-12-10T18:30:00` apparaît deux fois, entraîne le rejet de la seconde occurrence. Ces rejets sont loggués dans le fichier d’erreur généré automatiquement.

## Gestion des accusés de traitement partiel

L’envoi du fichier n’est pas atomique. Le serveur de traitement peut accepter certaines lignes et en rejeter d’autres. Pour chaque fichier reçu, un accusé de réception est généré et stocké dans le dossier `logs/maree/`. Cet accusé contient le nom du fichier source, la date de traitement, le nombre total de lignes, le nombre de lignes acceptées, le nombre de lignes rejetées et le détail des rejets.

Le format de l’accusé est également CSV. La première ligne est un en-tête `fichier_source;lignes_total;lignes_acceptees;lignes_rejetees;detail_rejets`. Une ligne d’accusé typique est `maree_20261210.csv;1500;1485;15;REZE;26001501;doublé;CESSON;26001505;quantité négative`. Le champ `detail_rejets` est un champ texte libre qui liste les motifs d’erreur séparés par des points-virgules. Si aucune erreur n’est détectée, ce champ est vide.

L’équipe opérationnelle consulte cet accusé chaque matin à 07 h 00. Si le nombre de lignes rejetées dépasse 1 % du total, une alerte est envoyée par mail au responsable d’exploitation et à l’équipe Applications. En décembre 2025, nous avons traité 1 200 fichiers avec un taux de rejet moyen de 0,4 %. Le pic maximal a été de 3,2 % lors de la panne réseau du 14 novembre. Cette surveillance permet de détecter rapidement les problèmes de qualité des données à la source, c’est-à-dire dans les applications mobiles ou les interfaces de saisie manuelle.

## Correction des retours annulés et refusés

Les retours marqués avec `statut_retour` égal à `0` ne sont pas comptabilisés dans les volumes lavés. Ils correspondent à des vaisselles cassées, souillées ou non conformes, ou à des erreurs de saisie. Ces lignes restent dans le fichier pour traçabilité mais n’impactent pas la facturation.

Si un retour est annulé par erreur, par exemple si un chauffeur a marqué `0` alors que la vaisselle a été lavée, une procédure de correction est nécessaire. Le responsable d’exploitation crée un fichier de correction `correction_YYYYMMDD.csv` contenant les lignes à modifier. Ce fichier suit le même schéma que le fichier principal. La colonne `statut_retour` est mise à `1`. Un champ supplémentaire, `motif_correction`, est ajouté en septième colonne pour justifier la modification, par exemple `erreur saisie` ou `vaisselle récupérée`.

Le traitement des fichiers de correction est effectué manuellement par l’équipe Applications via un script spécifique. Ce script vérifie que le couple `code_site` et `num_bon` existe déjà dans la base de données. Si la ligne existe, la mise à jour est appliquée. Sinon, une erreur est levée. En 2026, nous avons traité 45 corrections, soit une moyenne de 3,75 par mois. Le temps moyen de traitement d’une correction est de 15 minutes, incluant la vérification et l’exécution du script.

## Surveillance du retard et alertes de non-réception

Le flux Marée attend un fichier chaque soir à 22 h 15. Ce créneau est strict. Si le fichier n’est pas reçu à 22 h 30, une alerte de retard est déclenchée. Cette alerte est envoyée à l’équipe Applications et au responsable d’exploitation. Le message d’alerte indique le site concerné, l’heure limite dépassée et le dernier fichier reçu pour ce site.

Si le fichier n’est toujours pas reçu à 23 h 00, une escalade est mise en place. Le directeur opérationnel est notifié. La raison la plus fréquente du retard est la panne du réseau mobile dans les zones de collecte. En décembre 2025, nous avons enregistré 12 retards de plus de 30 minutes. Dans 8 cas, le fichier a été reçu entre 23 h 00 et 00 h 00. Dans 4 cas, la collecte a été reportée au lendemain, ce qui a impacté la planification du lavage.

Pour améliorer la ponctualité, l’application mobile envoie désormais un ping de connexion toutes les 10 minutes. Si le ping échoue trois fois consécutivement, l’application met en cache les données localement et retente l’envoi dès que la connexion est rétablie. Ce mécanisme a réduit les retards de 40 % depuis son déploiement en juin 2026. La surveillance est effectuée par un cron job qui vérifie la présence du fichier dans le dossier de réception. Si le fichier est absent, le script d’alerte est exécuté. Les logs de ces vérifications sont archivés pendant trois ans pour audit.

## Échéances et responsabilités

La responsabilité de la qualité des données à la source incombe aux chauffeurs et aux responsables de site. Ils doivent vérifier la saisie avant l’envoi. La responsabilité du traitement et de la correction incombe à l’équipe Applications et Mobilité, dont je fais partie. Le responsable d’exploitation valide les corrections et gère les escalades.

Les échéances clés sont les suivantes. Le fichier doit être généré à 22 h 00 au plus tard. Il doit être transmis à 22 h 15. Le traitement est effectué à 22 h 30. L’accusé de réception est disponible à 22 h 45. La consultation par l’exploitation se fait à 07 h 00 le lendemain. Les corrections doivent être soumises avant 12 h 00 pour être traitées dans la journée.

Nous devons maintenir un taux de disponibilité de 99,5 % pour le flux Marée. Cela signifie que nous pouvons tolérer 4 h 36 de dysfonctionnement par mois. En 2026, notre disponibilité moyenne est de 99,8 %. Le principal risque reste la qualité des données saisies sur le terrain. La formation des chauffeurs est un levier essentiel. Nous prévoyons une session de recyclage en janvier 2027 pour toutes les équipes de collecte.

Le fichier du 10 décembre 2026 a été traité avec succès à 22 h 32, avec 1 250 lignes acceptées et 2 lignes rejetées pour doublons, ce qui confirme la stabilité du système cette nuit.
