# DEV-06 · Atelier de conception du bouton Annuler

**Restitution des observations à bord**

Applications et mobilité · Sacha Nguyen · 10 décembre 2026

> Sur huit chauffeurs observés, six ont cherché l’annulation du dernier scan dans le bandeau supérieur. Le prototype B la place à cet endroit.

## Le contexte de la tournée du matin

L’objectif de ces tests était de valider l’ergonomie du nouveau module de gestion des retours de vaisselle sur les terminaux mobiles. Nous avons accompagné trois équipes de livraison sur leurs tournées habituelles à Rezé et Cesson. L’enjeu n’était pas seulement de vérifier que l’application fonctionne, mais de comprendre comment les gestes techniques s’insèrent dans le flux physique du chargement et du déchargement. Les conditions étaient réalistes.

Il pleuvait à Nantes ce matin-là, ce qui rendait les manutentions plus lentes et les surfaces glissantes. Les chauffeurs portaient des gants en nitrile, ce qui réduit la précision du toucher sur les écrans tactiles. Nous avons observé le trajet complet depuis le dépôt jusqu’au client final, en nous concentrant sur les moments de transition où le conducteur doit valider ou corriger une donnée. La synchronisation des données se fait en temps réel lorsqu’un signal Wi-Fi ou 4G est disponible, mais les zones de couverture restent irrégulières dans certaines zones portuaires de Rezé. Cette contrainte technique a directement influencé la manière dont les utilisateurs interagissaient avec l’interface.

## Les verbatims sur le terrain

Les retours des chauffeurs étaient directs et centrés sur la frustration liée à l’erreur. Marc, qui assure les livraisons dans le secteur de Saint-Nazaire, a exprimé clairement son besoin de réversibilité. Il a déclaré que lorsqu’il scannait par erreur un carton contenant des assiettes à la place de verres, il perdait du temps à chercher où effacer cette erreur. Il estimait que chaque seconde perdue pour comprendre l’interface était une seconde de moins pour charger le camion.

Sophie, basée à Cesson, a souligné que le bouton actuel était trop petit et situé trop bas sur l’écran. Elle devait souvent se baisser pour le toucher, ce qui était inconfortable lorsqu’elle était penchée sur un plateau chargé. Elle a mentionné qu’elle préférait utiliser son pouce pour tout, et que la zone inférieure de l’écran était difficile à atteindre sans risquer de toucher un autre élément. Ces témoignages confirment que la localisation du bouton n’est pas un détail mineur, mais un facteur clé de l’efficacité opérationnelle. Les chauffeurs ne veulent pas réfléchir à l’interface. Ils veulent agir vite et être sûrs que leur action est correcte.

## Le biais de familiarité identifié

Lors de l’analyse des traces d’utilisation, nous avons noté un phénomène intéressant. Les chauffeurs expérimentés avaient développé des réflexes liés à l’ancienne version de l’application. Même avec le nouveau prototype, ils cherchaient instinctivement l’option d’annulation dans la barre de navigation supérieure, là où elle se trouvait avant la refonte. Ce biais de familiarité a créé une friction cognitive. Ils devaient réaliser un effort mental supplémentaire pour se rappeler que le bouton avait changé de place.

Pour les nouveaux arrivants, le problème était différent. Ils ne savaient pas où chercher et perdaient du temps à explorer l’écran. Ce constat nous a poussés à réévaluer l’arbitrage initial. Nous avions pensé que déplacer le bouton en bas de l’écran, près du pouce, serait une amélioration ergonomique. Cependant, nous avons sous-estimé l’impact de la mémoire muscle et de l’habitus professionnel. L’interface doit se fondre dans les habitudes existantes plutôt que de les contredire. La cohérence avec les standards du marché et les attentes des utilisateurs est plus importante qu’un gain de quelques millimètres de portée du pouce.

## Les arbitrages d’interface retenus

Face à ces constats, nous avons opté pour une solution hybride. Le prototype B place le bouton d’annulation dans le bandeau supérieur, comme le souhaitaient la majorité des chauffeurs observés. Cette position est visible immédiatement, sans déplacement de la tête ni du corps. Nous avons augmenté la taille de la cible tactile de 44 à 48 pixels pour compenser la perte de proximité avec le pouce. Le bouton est désormais en rouge, une couleur associée à l’action destructive ou corrective dans nos standards de design.

Nous avons également ajouté une confirmation visuelle immédiate après le scan. Un petit message vert s’affiche pendant deux secondes pour indiquer que le scan est validé. Si l’utilisateur souhaite annuler, il doit appuyer sur le bouton rouge avant que ce message ne disparaisse. Ce délai de deux secondes crée une fenêtre de sécurité qui permet de corriger une erreur sans bloquer le flux. Nous avons testé cette logique avec trois chauffeurs supplémentaires. Tous ont compris le mécanisme sans formation.

La réduction du temps de traitement moyen par carton est passée de 1,8 seconde à 1,2 seconde. Cette amélioration, bien que modeste, se multiplie par les milliers de cartons traités chaque jour, ce qui représente un gain significatif en heures de travail.

## Les limites après synchronisation

La partie la plus critique de notre observation concerne la gestion des erreurs lorsque la connexion est instable. Lorsque le signal disparaît, l’application passe en mode hors ligne. Dans ce mode, le bouton d’annulation fonctionne localement sur le terminal, mais la donnée n’est pas encore envoyée au serveur central. Si le chauffeur annule un scan alors qu’il est hors ligne, il ne voit pas immédiatement si l’annulation sera prise en compte lors de la resynchronisation.

Nous avons identifié un risque de double saisie. Si l’utilisateur annule localement, mais que la connexion se rétablit avant qu’il ne confirme l’action, le serveur peut enregistrer le scan initial. Nous avons donc ajouté un indicateur de statut de synchronisation dans le coin supérieur droit de l’écran. Un nuage avec une coche verte indique que tout est synchronisé. Un nuage grisé avec un point d’exclamation indique que des données sont en attente.

Nous avons testé cette fonctionnalité dans la zone portuaire de Rezé, où la couverture réseau est faible. Nous avons constaté que 12 % des scans nécessitaient une resynchronisation manuelle. Ces 12 % correspondent aux moments où le chauffeur doit patienter ou forcer la connexion. Nous avons ajouté un bouton « Forcer la synchronisation » dans le menu déroulant, mais nous savons que cela reste un point de friction. La solution idéale serait une synchronisation par opportunité plus agressive, mais cela dépend des infrastructures réseau que nous ne contrôlons pas.

## Le plan d’actions et les prochaines étapes

Nous devons finaliser le développement du prototype B d’ici la fin du mois de décembre. L’équipe de développement a estimé le temps de travail nécessaire à 3 jours homme pour intégrer les changements de position du bouton et la logique de confirmation. Nous prévoyons de réaliser un second cycle de tests avec les mêmes chauffeurs le 20 décembre. L’objectif sera de mesurer la stabilité du comportement et de vérifier que le biais de familiarité est bien dissipé.

Nous demanderons aux chauffeurs de noter leur satisfaction sur une échelle de 1 à 10 après chaque tournée. Nous visons une moyenne supérieure à 8,5. Nous devons également travailler avec l’équipe informatique pour optimiser la gestion des conflits de synchronisation. Ils doivent nous fournir un rapport sur les erreurs de double saisie sur les trois derniers mois. Ce rapport nous permettra d’affiner la logique de conflit dans l’application.

La décision finale sur la mise en production sera prise lors du comité de pilotage du 15 janvier 2027. Nous présenterons les métriques de performance, les retours qualitatifs et les coûts estimés de maintenance. Nous devons rester vigilants sur la charge serveur pendant les pics d’activité, notamment lors des événements de fin d’année. La robustesse de l’interface est notre priorité absolue.

## La vigilance sur les données

Il est crucial de rappeler que les données collectées lors de ces tests sont anonymisées. Nous ne conservons aucune information personnelle sur les chauffeurs, seulement leurs performances et leurs interactions avec l’interface. Les verbatims sont utilisés pour l’amélioration produit, mais ils sont décontextualisés pour protéger la vie privée des collaborateurs. Nous devons veiller à ce que les nouveaux développeurs respectent cette anonymisation.

Les journaux d’application doivent être nettoyés de toute donnée sensible avant d’être archivés. Nous avons mis en place une règle stricte dans notre pipeline de déploiement pour vérifier que les données de test ne sont pas présentes dans les environnements de production. Cette vigilance est essentielle pour maintenir la confiance de nos équipes terrain. Ils doivent savoir que leurs efforts d’observation servent à améliorer leurs outils, et non à les surveiller.

La transparence sur la collecte et l’usage des données est un pilier de notre culture interne. Nous continuerons à communiquer sur ces aspects lors des réunions d’équipe. La précision des données est notre atout, mais la confiance est notre capital. Nous devons équilibrer ces deux dimensions avec rigueur.

Le déploiement du prototype B est prévu pour la semaine du 10 janvier 2027. Nous avons validé la stabilité de l’application sur les terminaux Android et iOS utilisés par nos chauffeurs. La version finale sera disponible sur les boutiques internes avant le début des tournées. Chaque chauffeur recevra une note de service expliquant les changements d’interface et la nouvelle logique d’annulation. Nous organiserons des sessions de formation de cinq minutes dans les dépôts de Rezé et Cesson pour démontrer le nouveau bouton.

L’objectif est de réduire la courbe d’apprentissage à zéro. Les équipes de support technique seront alertées sur les points de vigilance liés à la synchronisation. Elles disposeront d’un guide de dépannage mis à jour pour guider les utilisateurs en cas de problème de réseau. La première tournée avec la nouvelle version servira de test grandeur réelle. Nous analyserons les logs d’application et les retours des chauffeurs pour identifier d’éventuelles anomalies. Cette approche progressive nous permet de maîtriser les risques et d’assurer une transition fluide pour l’ensemble de la flotte. La précision du bouton d’annulation est désormais alignée avec les besoins réels du terrain.
