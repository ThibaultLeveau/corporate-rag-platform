# DEV-04 · Lecture des codes sur couvercles transparents

**Cahier de recette des terminaux de Cesson**

Applications et mobilité · Sacha Nguyen · 10 décembre 2026

> Le profil Photo-B lit 193 marquages sur 200 au premier essai. La cible de réception est de 198 lectures réussies.

## Conditions d’éclairage et impact sur le contraste

Le problème central de notre site de Cesson n’est pas la qualité du code, mais la nature même du support. Les couvercles en polycarbonate transparent que nous lavons pour les cantines scolaires et les restaurants d’affaires de Rennes présentent une réflexion spéculaire forte. Lorsque la lumière du jour pénètre par les grandes baies vitrées du quai de déchargement, elle se réfléchit directement dans l’objectif des terminaux. Ce phénomène crée un voile lumineux qui réduit drastiquement le contraste entre le code barres imprimé en noir et le fond translucide.

Nos mesures effectuées le 4 décembre dernier ont confirmé que l’éclairement moyen sur les palettes atteignait 12 500 lux en fin de matinée. À ce niveau, la lisibilité des codes DataMatrix de petite dimension, ceux de 15 mm de côté, chute de 40 % par rapport à des conditions contrôlées. Nous avons donc décidé d’imposer un éclairage artificiel complémentaire uniquement sur les zones de réception et de retour. Des projecteurs LED de 50 watts, orientés à 45 degrés, ont été installés au-dessus des deux tables de tri.

Cette configuration permet de créer un contre-jour doux qui accentue les arêtes du code sans saturer les pixels de la caméra. Le coût de l’installation s’élève à 240,00 euros pour les ampoules et les supports, un investissement qui se justifie par la réduction immédiate des erreurs de lecture.

Il est crucial de comprendre que la lumière naturelle est variable. Nous ne pouvons pas compter sur elle. Les opérateurs doivent vérifier le bon fonctionnement des projecteurs à chaque changement de poste. Si la luminosité extérieure dépasse 10 000 lux, les projecteurs doivent être activés manuellement, même si la consigne standard est de les laisser en veille automatique. Cette action simple évite les blocages en fin de journée lorsque le soleil bas se couche derrière les bâtiments voisins et projette des ombres longues et dures sur les palettes.

## Différence de performance entre terminaux portables et table TC-11

Nous utilisons deux types d’équipements distincts qui ne répondent pas aux mêmes contraintes physiques. Les terminaux portables, de modèle Zebra TC57, sont utilisés par les caristes et les agents de tri qui se déplacent dans les allées. Leur caméra est intégrée dans un boîtier robuste, mais la distance de focalisation optimale est courte. Pour lire un code sur un couvercle transparent posé à plat, l’opérateur doit maintenir l’appareil à moins de 15 centimètres de la surface. Toute vibration ou tremblement de main à cette distance provoque un flou de mouvement qui rend le code illisible.

En revanche, la table TC-11, installée en bout de chaîne de lavage, est un système fixe avec une caméra haute résolution montée sur un rail vertical. Cette caméra peut focaliser sur des codes situés entre 20 et 80 centimètres. Elle est beaucoup plus tolérante aux angles de vision. Cependant, elle souffre d’un autre défaut. Le capteur est exposé aux projections d’eau et de détergent qui se déposent sur la lentille. Une fine pellicule de calcaire, accumulée sur trois semaines, suffit à diffuser la lumière et à brouiller les codes les plus fins.

Le tableau suivant résume les performances moyennes relevées sur une semaine de test avec le profil Photo-B.

| Équipement | Distance moyenne | Taux de réussite 1er essai | Taux de réussite 2e essai |
| :--- | :--- | :--- | :--- |
| Terminal portable TC57 | 12 cm | 82,5 % | 94,0 % |
| Table TC-11 fixe | 45 cm | 96,5 % | 99,0 % |

Les chiffres montrent clairement que la table TC-11 est plus fiable si elle est maintenue propre. Mais le portable reste indispensable pour les palettes qui ne peuvent pas être déchargées sur la table en raison de leur encombrement. La stratégie consiste donc à orienter les flux. Les palettes standard de 50 couvercles passent obligatoirement par la table TC-11. Seules les palettes exceptionnelles, comme celles des événements temporaires avec des formats non standards, sont traitées au portable.

## Défauts de contraste et marqueurs de référence

Nous avons identifié trois types de défauts de contraste qui affectent la lecture. Le premier est le voile de condensation. Après le lavage, les couvercles sortent de la cabine de séchage avec une humidité résiduelle. Si le séchage est incomplet, une fine buée se forme sur la face interne du couvercle. Cette buée agit comme un filtre qui adoucit les bêtes noires du code. Nous avons mesuré que si l’humidité relative du local dépasse 85 %, le taux de lecture au premier essai diminue de 15 points de pourcentage.

Le second défaut est l’usure du marquage. Certains clients réutilisent les mêmes jeux de vaisselle depuis plus de deux ans. Le code, imprimé par transfert thermique, s’estompe. Sur les couvercles anciens, le contraste peut tomber sous le seuil minimal de 0,4. Nous avons établi un seuil de rejet. Si l’opérateur doit faire trois essais pour lire un code, il doit marquer le couvercle comme « faible contraste ». Ces pièces sont mises de côté pour un ré-marquage manuel ou un remplacement. Nous comptons environ 2 % des retours qui tombent dans cette catégorie.

Le troisième problème est l’ombre portée. Lorsque les couvercles sont empilés, le couvercle du dessus peut projeter une ombre sur le code du couvercle du dessous si l’éclairage n’est pas bien réparti. C’est pour cela que nous imposons un espacement minimal de 2 centimètres entre les pièces lors du pré-tri avant la lecture. Cette manipulation manuelle prend du temps, mais elle évite les fausses lectures qui bloquent la chaîne de tri.

## Procédure de relevé par lot et traçabilité

Chaque lot de retour est identifié par un code unique de 12 caractères. La lecture du code individuel de chaque couvercle est liée à ce code de lot dans notre application mobile. Cette association est critique pour la facturation et le suivi des stocks. Si un couvercle n’est pas lu, il est considéré comme perdu. Le client est facturé pour la perte, sauf si nous prouvons que la lecture a échoué faute de lisibilité.

La procédure impose que la lecture soit effectuée immédiatement après le séchage, avant le stockage. Les opérateurs disposent de 30 secondes par couvercle. Au-delà, l’alarme sonore du terminal s’active. Cette contrainte de temps est stricte. Elle nous a permis d’augmenter la cadence de traitement de 15 % par rapport à l’année dernière. Nous passons de 180 à 208 couvercles par heure par agent.

L’application enregistre l’horodatage, l’identifiant de l’agent et le type de terminal utilisé. Ces données sont exportées chaque nuit vers notre serveur local. Nous analysons ces journaux pour détecter les anomalies. Par exemple, si un agent présente un taux d’échec supérieur à 10 % sur une journée, nous vérifions son terminal. Il peut s’agir d’une caméra encrassée ou d’un mauvais réglage de la lumière. Nous avons découvert ainsi que deux des quatre terminaux portables avaient une lentille collée par de la poussière de détergent. Le nettoyage a ramené leur taux d’échec à la normale.

## Critères de la prochaine campagne de lavage

La prochaine campagne de lavage démarre le 15 janvier 2027. Elle concernera les retours des événements de fin d’année. Nous anticipons un volume de 45 000 couvercles sur trois semaines. C’est un pic de charge important. Nous devons être prêts.

Premièrement, nous allons réviser les tables TC-11. Le nettoyage des lentilles sera effectué par le technicien de maintenance, Marc, le 12 décembre. Il utilisera une solution antistatique et un chiffon en microfibre. Cette intervention est planifiée pour 2 heures.

Deuxièmement, nous allons former les nouveaux agents. Trois personnes rejoignent l’équipe de Cesson en janvier. Ils recevront une formation de 4 heures sur la manipulation des terminaux et la gestion des défauts de contraste. La formation se déroulera le 18 et 19 décembre. Je serai présent pour assurer cette session.

Troisièmement, nous allons ajuster les paramètres du profil Photo-B. Nous allons augmenter la sensibilité de la caméra de 10 % pour compenser les codes estompés. Ce réglage est testé en laboratoire. Il doit être appliqué sur les terminaux en production avant le 10 janvier. Si le test échoue, nous reverrons la stratégie.

## Vigilance et rôles des équipes

La vigilance est partagée. Les opérateurs de tri sont les premiers maillons. Ils doivent signaler tout défaut de marquage ou tout problème d’éclairage. Ils ne doivent jamais forcer une lecture. Si le code est illisible, ils le marquent comme tel.

Les chefs d’équipe, Sophie et David, vérifient les rapports journaliers. Ils s’assurent que le taux de réussite global reste au-dessus de 95 %. S’il descend en dessous, ils doivent contacter l’équipe Applications. Nous, les développeurs et techniciens, sommes disponibles pour le support à distance. Nous pouvons reconfigurer les terminaux à distance via le réseau Wi-Fi du site.

Le responsable de site, Jean-Luc, valide les anomalies de stock. Il décide des remplacements de couvercles défectueux. Il s’assure que les litiges avec les clients sont traités rapidement.

Les échéances sont fixées. Le nettoyage des lentilles le 12 décembre. La formation des nouveaux agents le 18 et 19 décembre. La mise à jour des paramètres le 10 janvier. Le démarrage de la campagne le 15 janvier.

## Point de contrôle final

Nous devons mesurer l’efficacité de ces actions. Le 20 janvier, nous ferons un point de situation. Nous comparerons les taux de lecture de la campagne de janvier avec ceux de la campagne de décembre. Si le taux de réussite au premier essai n’atteint pas 96 %, nous devrons revoir notre approche. Peut-être devrons-nous investir dans des caméras de meilleure qualité ou modifier l’éclairage du site.

L’objectif est clair. Nous voulons éliminer les erreurs de lecture qui causent des retards et des litiges. La précision de la lecture est la base de notre service. Si nous ne savons pas ce que nous avons lavé, nous ne pouvons pas le facturer ni le restocker. La transparence du couvercle est un défi technique, mais nous avons les outils pour le surmonter.

Le 10 décembre, nous avons lancé la mise à jour du firmware sur les terminaux. Elle est terminée. Les tests préliminaires sont encourageants. Nous attendons maintenant les retours du terrain pour valider la nouvelle configuration. La prochaine étape est la formation des équipes. C’est là que la théorie rencontre la réalité. Les mains des opérateurs, la lumière du quai, la buée sur les plastiques. Tout est connecté. Nous surveillons les indicateurs en temps réel.
