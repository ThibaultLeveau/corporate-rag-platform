# DEV-02 · Incident des doubles consignes

**Retour d’incident INC-427**

Applications et mobilité · Sacha Nguyen · 10 décembre 2026

> Pendant l’incident INC-427 du 6 novembre, entre 12 h 08 et 12 h 44, Balise a affiché deux fois 63 consignes. Aucun débit bancaire supplémentaire n’a eu lieu.

## Détection et alerte initiale

Le 6 novembre 2026, la journée démarre normalement au centre de lavage de Rezé. L’équipe logistique est en pleine rotation des conteneurs destinés aux cantines scolaires du quartier des Boulognes. À 12 h 08, l’application mobile Balise, utilisée par nos chauffeurs et nos équipes de collecte, affiche une anomalie visible sur l’écran principal du terminal de bord du véhicule. Au restaurant Le Port, Marc consulte le détail d’une collecte et reconnaît deux fois le même lot de six gobelets. Les deux lignes ont la même heure de remise. Le deuxième exemplaire porte encore la mention « en attente ». La feuille de route papier ne comporte qu’une seule ligne pour ce mouvement.

Marc appelle l’assistance. Il lit le numéro de passage et le dernier identifiant de caisse à l’écran. La personne de permanence retrouve le retour dans le portail Escale, avec la bonne quantité. Elle suspend la clôture de la tournée le temps de comparer les autres bons. Le problème se reproduit sur les retours du matin pour deux autres établissements. La somme des lignes en double atteint 63 consignes. Un restaurant peut donc être concerné par plusieurs pièces sur un seul passage.

## Analyse du cache d’affichage

L’équipe technique analyse les logs du terminal de bord de Marc. Nous constatons que l’application Balise n’est pas une application entièrement offline. Elle fonctionne en mode hybride. Elle met en cache les données de consignes pour permettre la saisie même en zone blanche de réseau. Le problème provient d’une mise à jour poussée la veille au soir. Cette mise à jour visait à optimiser la vitesse d’affichage des listes de collecte. Nous avons introduit un nouveau mécanisme de pré-chargement des données de stock.

Ce mécanisme suppose que le stock local est à jour avec le serveur. Or, une interruption de connexion réseau de 300 millisecondes s’est produite lors de la synchronisation de 11 h 55. Le serveur avait accepté le lot du restaurant et rendu le numéro de reçu. Le terminal, privé de la réponse, a gardé son mouvement local dans la liste des opérations à synchroniser. Au retour du réseau, il a reçu une seconde représentation du même mouvement, issue de la liste des reçus. Le composant chargé de construire l’écran de tournée a juxtaposé ces deux listes.

Pour vérifier cette explication, nous avons enregistré un retour sur un terminal de recette en interrompant la connexion juste après l’écriture côté serveur. Un seul reçu apparaît dans Escale. À la réouverture de la tournée, Balise montre le reçu et la saisie locale. La seconde ligne disparaît après reconstruction du cache. La date de modification et l’état de synchronisation diffèrent entre les deux représentations, tandis que l’identifiant de passage et le numéro de ligne restent identiques.

## Les 36 minutes d’incident

| Heure du 6 novembre | Décision | Observation |
| --- | --- | --- |
| 12 h 08 | Ouverture par la permanence | Premier signalement à Rezé |
| 12 h 13 | Contrôle du bordereau papier | Un seul mouvement pour le restaurant |
| 12 h 19 | Extension du contrôle aux deux autres sites | 63 consignes affichées en double au total |
| 12 h 25 | Suspension du préchargement sur la tournée | Aucun nouveau doublon sur la collecte suivante |
| 12 h 34 | Reconstruction de la liste depuis les reçus | Les saisies en attente de confirmation restent visibles |
| 12 h 44 | Relecture avec Marc et reprise des clôtures | Accord entre les trois bons et le détail mobile |

Le temps le plus long a été consacré à vérifier qu’aucun mouvement en attente ne serait effacé avec les données d’affichage. La liste de collecte sert aussi de mémoire au chauffeur dans les zones sans réseau. Effacer l’ensemble du stockage du terminal aurait fait disparaître les saisies locales intervenues après le dernier accusé. L’équipe a conservé la file locale et a recalculé uniquement la vue de consultation.

## Rapprochement avec les encaissements

La comptabilité a rapproché les pièces par numéro de passage, puis par ligne de consigne. Les trois bons couvrent respectivement 6, 25 et 32 pièces. À chaque ligne adressée au journal de caisse correspond une seule référence de règlement. Les lignes en attente visibles sur le terminal ne portent aucune référence financière distincte. La deuxième extraction, à la fermeture de la journée, donne les mêmes quantités. Le relevé du prestataire de paiement reçu le lendemain ne contient aucune écriture à rembourser.

Le service clients a rappelé les trois établissements avec leur propre décompte. Le responsable du Port a demandé pourquoi il avait vu douze gobelets alors qu’il n’en avait remis que six. Nous lui avons adressé la copie de son reçu de six pièces et l’heure du rapprochement. L’assistance a laissé le ticket ouvert jusqu’à la fin du service pour recueillir d’éventuels signalements venant des équipes de l’après-midi.

## Correction et critères de recette

La version corrective regroupe les lignes sur la paire formée par l’identifiant de passage et le numéro de ligne. Quand un reçu existe, sa quantité est celle affichée dans le total confirmé. Un mouvement local sans reçu reste dans la liste d’attente. Deux retours de même quantité enregistrés à la même minute sur des lignes différentes doivent continuer à apparaître séparément. Le test de non-régression utilise précisément deux lots successifs de six gobelets afin qu’un regroupement naïf par heure et quantité soit détecté.

Nous avons rejoué quatre séquences sur les terminaux de Rezé et de Cesson. Elles couvrent l’acquittement reçu normalement, la réponse perdue, la reprise après fermeture de l’application et le retour du réseau pendant l’ouverture de la fiche. Pour chaque séquence, la permanence a comparé le total mobile, le détail des reçus et la file en attente. L’équipe a ensuite refait la vérification à partir d’une tournée comprenant des corrections de quantité.

Le préchargement a été réactivé le 12 novembre sur deux véhicules puis le 16 novembre sur le reste du parc. Jusqu’au 4 décembre, le rapprochement de fin de tournée a porté sur tous les passages synchronisés après une coupure. Aucun nouvel écart de cette nature n’a été observé. La fiche de diagnostic conserve maintenant deux champs distincts pour le nombre de lignes affichées et le nombre de références de caisse, afin que la permanence puisse orienter le prochain appel dès le premier échange.
