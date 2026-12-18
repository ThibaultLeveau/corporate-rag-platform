# DAT-04 · Retard des données de quai le lundi

**Diagnostic du tableau des stocks**

Données et pilotage · Noémie Vidal · 10 décembre 2026

> L’alimentation du tableau Jetée a pris 52 minutes le lundi 7 décembre, contre une cible de 20 minutes. Les exports du samedi ont été lus deux fois.

## Contexte opérationnel et impact sur les équipes

Le lundi matin est le moment critique pour notre activité de location et de lavage. Les équipes de Rezé et de Cesson doivent connaître l’état exact des stocks disponibles pour planifier les livraisons de la semaine et les enlèvements des retours. Le tableau « Jetée », qui synthétise les niveaux de stock par type de vaisselle et par site, est la référence unique pour les chargements. Or, depuis trois semaines, la mise à jour de ce tableau se fait avec un décalage important.

Le lundi 7 décembre, l’alimentation complète du tableau a nécessité 52 minutes de traitement automatique, alors que notre cible interne est de 20 minutes. Ce retard ne signifie pas que les données sont fausses, mais qu’elles arrivent trop tard. Les conducteurs de quai à Rezé ont dû attendre 9 h 45 pour avoir la liste définitive des palettes à charger pour les restaurants de Nantes, au lieu de 9 h 15. Cette attente de 30 minutes a créé une friction visible.

Les équipes de quai ont dû faire des allers-retours supplémentaires pour vérifier les étiquettes manuellement car le système de guidage n’était pas encore synchronisé. À Cesson, la situation a été moins critique car le volume de sorties est plus faible, mais les préparateurs ont signalé une incertitude sur les stocks de verres en plexiglas, menaçant une commande pour un mariage à Saint-Malo.

La conséquence directe de ce retard est une perte d’efficacité humaine et un risque d’erreur humaine. Quand le système n’est pas prêt à temps, les opérateurs basculent en mode manuel. Ils consultent les tablettes de pointage qui ne sont pas toujours à jour en temps réel. Ce mode dégradé augmente le taux d’erreur de chargement. Le mois dernier, nous avons enregistré 4 incidents de mauvaise livraison dus à une désynchronisation entre le stock théorique et le stock physique.

Ce problème n’est pas nouveau, mais il s’est accentué avec la croissance du portefeuille clients. Nous avons ajouté 12 nouveaux comptes en novembre, ce qui a augmenté le volume de transactions de 18 % sur la période. Le système actuel n’a pas été dimensionné pour cette montée en charge. Il faut donc agir maintenant pour éviter que ce retard ne devienne structurel et ne dégrade notre promesse de service auprès des clients.

## Chronologie détaillée de l’exécution du 7 décembre

Pour comprendre la source du retard, il faut dérouler la chronologie technique de la nuit du dimanche 6 au lundi 7 décembre. Le processus commence à 23 h avec la fermeture des sessions de pointage dans les entrepôts. À cette heure, les opérateurs finalisent leurs saisies sur les terminaux mobiles. Le système central commence la consolidation des données à 23 h 15. Cette étape de préparation se termine en 3 minutes. Le problème survient ensuite, lors de la lecture des fichiers d’export générés par les applications mobiles des conducteurs. Ces fichiers contiennent les confirmations de retour de vaisselle effectuées le samedi et le dimanche.

Le samedi 5 décembre, le volume de retours a été exceptionnellement élevé. Nous avons traité 1 450 palettes, soit 25 % de plus que la moyenne hebdomadaire. Les fichiers d’export générés par les 14 véhicules de la flotte étaient volumineux. L’algorithme de lecture a tenté de traiter ces fichiers en une seule passe. Cette première lecture a échoué après 23 minutes de calcul, car certains fichiers contenaient des doublons de scan causés par des connexions instables des box 4G dans les zones rurales.

L’algorithme a automatiquement relancé la lecture, ce qui a pris 21 minutes supplémentaires. La somme de ces deux lectures a atteint 44 minutes. Ce temps de calcul a bloqué la consolidation finale. La publication s’est terminée à 0 h 07 le lundi.

Il est important de noter que les données finales étaient correctes. Aucun stock n’était erroné. Le système a bien identifié les 1 450 palettes retournées et a mis à jour les compteurs. Le problème est purement temporel. L’écart à la cible atteint 32 minutes. Cette redondance de lecture est une sécurité prévue pour éviter les pertes de données, mais elle devient un goulet d’étranglement quand le volume augmente. Nous devons séparer clairement le temps de lecture des fichiers bruts du temps de consolidation des stocks.

Actuellement, ces deux étapes sont couplées dans un même script. Si la lecture est lente, la consolidation attend. Il faut découpler ces opérations pour permettre à la consolidation de démarrer avec les données déjà validées, sans attendre la fin de la lecture des fichiers restants.

## Isolation des temps de traitement

L’analyse des logs système permet d’isoler précisément les deux phases problématiques. La phase de lecture des exports mobiles représente 44 minutes sur les 52 minutes totales du processus nocturne. La phase de consolidation des stocks, qui consiste à mettre à jour la base de données centrale avec les nouveaux mouvements, ne prend que 3 minutes. Le temps de génération du tableau final pour l’affichage est de 5 minutes. En temps normal, le processus devrait se terminer à 23 h 35. Le dépassement provient exclusivement de la phase de lecture.

Pourquoi la lecture est-elle si lente ? Les fichiers d’export ne sont pas optimisés. Ils contiennent des métadonnées inutiles pour notre calcul de stock. Chaque scan de vaisselle génère une ligne avec l’horodatage, le numéro de matricule, le type d’article, la quantité, et le statut GPS. Le statut GPS est inutile pour le calcul du stock, mais il est présent dans 80 % des lignes. En supprimant cette colonne lors de la lecture, nous réduisons la taille des fichiers de 15 %.

De plus, les fichiers sont traités séquentiellement. Le système lit le fichier du véhicule 1, puis le 2, puis le 3. Il n’y a pas de parallélisation. Avec 14 véhicules, cela crée une file d’attente artificielle. Si nous traitons les fichiers en parallèle sur les 4 cœurs du serveur, nous pouvons diviser le temps de lecture par 4. Le calcul théorique donne 11 minutes de lecture au lieu de 44 en supposant une répartition parfaite.

Le relevé du 7 décembre permet de comparer chaque étape à sa cible.

| Phase | Durée observée | Durée cible | Écart |
| :--- | :--- | :--- | :--- |
| Lecture exports mobiles | 44 min | 12 min | +32 min |
| Consolidation stocks | 3 min | 3 min | 0 min |
| Génération tableau | 5 min | 5 min | 0 min |
| Total | 52 min | 20 min | +32 min |

La colonne « Écart » montre que tout le retard vient de la lecture. La consolidation est robuste et rapide. Il n’y a pas besoin de toucher à la logique métier de mise à jour des stocks. Il faut optimiser la couche d’ingestion des données. Cette distinction est cruciale pour le plan d’action. Nous ne devons pas réécrire le moteur de calcul de stock, qui est fiable, mais seulement la manière dont nous ingérons les données des véhicules.

## Plan de réduction des délais

Le plan d’action se concentre sur trois actions concrètes à mener dans les deux prochaines semaines. La première action est la parallélisation de la lecture des fichiers. Nous allons modifier le script Python qui gère l’ingestion pour utiliser la bibliothèque concurrent.futures. Cela permettra de traiter les 14 fichiers de véhicules simultanément. Le serveur dispose de 16 Go de RAM et de 4 cœurs CPU, largement suffisants pour cette tâche. Cette modification ne coûte rien en matériel. Elle nécessite seulement un développement de 4 heures par le développeur externe qui nous accompagne déjà.

La deuxième action est le nettoyage des fichiers d’export. Nous allons demander aux développeurs de l’application mobile de supprimer la colonne GPS des fichiers d’export hebdomadaires. Cette donnée est utile pour le suivi de flotte, mais elle ne doit pas être traitée par le module de stock. Nous pouvons créer un fichier séparé pour le suivi GPS, plus léger, et un fichier de stock, minimaliste. Cette séparation réduit la charge de calcul. Nous estimons une réduction supplémentaire de 10 % du temps de lecture grâce à cette optimisation de la taille des données.

La troisième action est la préparation des fichiers déjà clos avant 23 h. Les véhicules encore en tournée rejoindront la file dès la fermeture des saisies. Le début du calcul des stocks reste fixé à 23 h 15 pour inclure les derniers retours du dimanche.

Ces trois actions combinées devraient ramener le temps total de traitement à 25 minutes en moyenne. La cible de 20 minutes sera atteinte dès que le volume de retour se stabilisera sous la barre des 1 200 palettes. Pour les pics de volume, la marge de 22 h nous protège. Ce plan est simple, peu coûteux et rapide à mettre en œuvre. Il ne nécessite pas de refonte de l’architecture. Il corrige un problème d’ingénierie logiciel classique.

## Test de contrôle et validation

Avant de déployer ces changements en production le lundi suivant, nous devons effectuer un test de contrôle strict. Nous ne pouvons pas risquer de retarder la mise à jour du tableau pour la semaine prochaine. Le test se déroulera le vendredi 11 décembre. Nous allons simuler un volume de 1 500 palettes, légèrement supérieur au pic du 7 décembre. Nous utiliserons les données anonymisées des véhicules pour alimenter le nouveau script en parallèle.

Le test mesurera trois indicateurs. Le premier est le temps total de traitement. Il doit être inférieur à 25 minutes. Le deuxième est la cohérence des données. Nous comparerons le stock final généré par le nouveau script avec le stock final généré par l’ancien script. Ils doivent être identiques à l’unité près. Si une seule palette diffère, le test est échoué. Le troisième indicateur est la stabilité du serveur. Nous vérifierons que la charge CPU ne dépasse pas 80 % pendant le traitement. Si le serveur est saturé, il pourrait impacter d’autres services comme la facturation.

Nous avons besoin de la participation de deux personnes pour ce test. Marc, le développeur, devra mettre en place le script de parallélisation sur l’environnement de staging. Je supervise la comparaison des résultats. Nous aurons besoin de 2 heures de temps machine. Le test se fera hors heures ouvrées, entre 18 h et 20 h, pour ne pas perturber les opérations du jour. Si le test est réussi, nous déploierons les changements le samedi 12 décembre à minuit. Le lundi 14 décembre sera le premier jour de production avec le nouveau processus.

## Points de vigilance et rôles

Il y a des points de vigilance à respecter pour que ce plan fonctionne. Le premier est la qualité des données à la source.
