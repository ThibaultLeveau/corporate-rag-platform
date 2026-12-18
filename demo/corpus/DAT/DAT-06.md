# DAT-06 · Indice de saturation des casiers

**Définition et validation de la jauge**

Données et pilotage · Noémie Vidal · 10 décembre 2026

> La jauge passe à l’orange à 75 % d’occupation et au rouge à 90 %. Un casier condamné est retiré de la capacité utile.

## Le contexte opérationnel et la définition de la capacité

Nous avons besoin de clarifier immédiatement la manière dont nous calculons l’occupation réelle de nos parcs de vaisselle. Depuis le début de l’année, les retours des équipes de collecte à Rezé et Cesson indiquent une hausse significative des incertitudes sur l’état physique des unités de stockage. Nous ne parlons pas ici de l’usure normale des assiettes ou des verres, mais de l’intégrité des casiers eux-mêmes qui servent à acheminer et ranger le linge propre ou sale. Un casier endommagé, dont une charnière est cassée ou dont une paroi est perforée, compromet l’hygiène du transport et la traçabilité des lots. Il ne peut donc plus être comptabilisé dans la capacité exploitable du site.

La jauge de saturation que nous validons aujourd’hui repose sur une définition stricte de la capacité utile. Pour un site donné, la capacité théorique est le nombre total de cases prévu par la conception de la station de lavage. À Rezé, nous opérons sur une station principale de 40 cases. À Cesson, la configuration est identique pour la ligne standard, bien que la ligne événementielle dispose d’une extension mobile de 15 cases supplémentaires.

La capacité utile, qui est la seule qui compte pour notre indicateur, est égale à la capacité théorique moins le nombre de casiers condamnés. Un casier est considéré comme condamné dès le moment où un technicien de maintenance ou un opérateur de tri signale une anomalie structurelle. Il est alors retiré physiquement de la zone active et placé en attente de réparation ou de remplacement. Ce retrait est immédiat et définitif jusqu’à réintégration validée. Nous ne tolérons plus la pratique consistant à utiliser un casier fêlé en le scotchant temporairement pour un seul cycle. Cette marge de manœuvre a disparu car elle fausseait nos données de saturation et exposait nos clients à des risques sanitaires inacceptables.

## Méthodologie de calcul et gestion des cas limites

Le calcul de l’indice de saturation est une opération arithmétique simple mais dont la rigueur est cruciale. L’indice se calcule en divisant le nombre de casiers occupés par la capacité utile, puis en multipliant le résultat par 100. L’occupation d’un casier est définie par sa présence dans la zone de stockage active, qu’il soit vide, rempli de vaisselle propre ou rempli de vaisselle sale en attente de lavage. Un casier vide mais présent dans la zone active compte pour un casier occupé car il prend de la place physique et bloque un emplacement.

Nous devons traiter spécifiquement les situations de cas manquants ou d’état inconnu. Il arrive, notamment lors des pics d’activité ou des mouvements de personnel, qu’un casier ne soit pas localisable à l’issue d’un cycle de lavage. Dans ce scénario, nous ne pouvons pas le considérer comme disponible. La règle est la suivante. Si un casier est manquant au moment du comptage, il est présumé condamné par défaut pour le calcul de la saturation du jour.

Il est retiré de la capacité utile tant qu’il n’est pas retrouvé et inspecté. Cette approche prudente évite de surcharger les flux en supposant à tort qu’un équipement défaillant est encore opérationnel. De même, si l’état d’un casier est inconnu parce qu’il est resté dans une zone tampon sans contrôle visuel pendant plus de deux heures, il est exclu du calcul. Cette exclusion systématique des cas incertains garantit que notre indicateur reflète toujours une réalité opérationnelle fiable et non une estimation optimiste.

## Fréquence de remontée et intégration au tableau de bord

La collecte de ces données ne doit plus être un exercice ponctuel effectué à la fin de la semaine. Nous passons à une fréquence de remontée horaire pour les deux centres. Les opérateurs de tri sont responsables de la saisie initiale de l’état de chaque casier au moment du passage sur la chaîne. Cette saisie est automatisée via les terminaux tactiles installés aux points de contrôle. Les données sont agrégées en temps réel par le logiciel de pilotage. Le responsable de site valide les chiffres à la fin de chaque quart de travail, soit trois fois par jour en continu, soit à la fermeture pour les équipes en journée.

La fréquence de mise à jour du tableau de bord est de dix minutes. Cela signifie que l’indice de saturation affiché sur les écrans de supervision à Rezé et Cesson évolue toutes les dix minutes. Cette granularité permet de détecter les goulots d’étranglement naissants avant qu’ils ne deviennent critiques. Par exemple, si une machine de lavage tombe en panne, le flux de casiers sales s’accumule rapidement. Avec une remontée horaire, nous n’aurions vu la saturation atteindre le seuil d’alerte que plusieurs heures trop tard.

Avec une actualisation toutes les dix minutes, l’équipe de conduite peut réagir en déplaçant des ressources ou en ajustant les plannings de collecte chez les clients. Les données brutes sont stockées dans notre base interne pour une durée de conservation de cinq ans, conformément à nos exigences de traçabilité sanitaire et contractuelle.

## Seuil d’alerte et action du régulateur

L’alerte est déclenchée automatiquement par le système lorsque l’indice dépasse les seuils définis. Le premier seuil, le niveau orange, est fixé à 75 % de la capacité utile. Le second seuil, le niveau rouge, est fixé à 90 %. Ces valeurs ne sont pas arbitraires. Elles ont été déterminées après une analyse de nos historiques de production sur les douze derniers mois. À 75 %, nous observons généralement un ralentissement du flux de sortie des casiers propres. Les temps de manutention augmentent de 15 % en moyenne. À 90 %, le risque de blocage total est élevé. Le personnel est saturé, les erreurs de tri augmentent et la qualité de service envers nos clients est compromise.

Lorsque le seuil orange est franchi, le régulateur de site doit intervenir. Son rôle est de comparer les alertes générées par le système avec la situation réelle sur le terrain. Il doit vérifier si l’alerte est due à une panne de machine, à un afflux exceptionnel de commandes ou à une erreur de saisie. Il dispose d’une fenêtre de 30 minutes pour analyser la situation. S’il identifie une cause réversible, comme une panne électrique mineure, il coordonne la réparation. S’il s’agit d’un afflux de volume, il doit activer la procédure de délestage. Cela implique de contacter les clients prioritaires pour reporter certaines collectes ou de mobiliser le personnel de la ligne événementielle pour venir en renfort.

Lorsque le seuil rouge est atteint, la situation est critique. Le régulateur ne cherche plus à optimiser, mais à sécuriser. Il doit immédiatement stopper l’entrée de nouveaux casiers sales dans la zone de stockage si cela est possible sans pénaliser les contrats en cours. Il peut demander l’activation des casiers de réserve stockés dans le local annexe. Ces casiers de réserve ne sont pas comptés dans la capacité utile standard, mais ils peuvent être débloqués en urgence. Le régulateur doit documenter chaque décision prise pendant cette phase critique. Cette documentation servira de base pour l’analyse post-incident et pour justifier d’éventuels retards auprès de nos clients.

## Exemples chiffrés et scénarios types

Pour illustrer la mécanique, prenons le cas de la station de Rezé avec ses 40 cases théoriques. Supposons qu’au matin du 10 décembre, trois casiers sont signalés comme condamnés à cause de charnières brisées. La capacité utile est donc de 37 cases. Si 28 casiers sont occupés dans la zone active, l’indice de saturation est de 28 divisé par 37, soit 75,7 %. Nous sommes donc au-dessus du seuil orange. L’alerte se déclenche. Le régulateur vérifie les flux.

Il constate que deux camions de collecte ont retourné un volume supérieur à la moyenne. Il décide de doubler l’équipe de tri pour accélérer le passage des casiers à la machine de lavage. Vingt minutes plus tard, les casiers propres sont extraits et renvoyés en circulation. L’indice redescend à 70 %. La situation est stabilisée.

Considérons maintenant un scénario plus complexe à Cesson. La capacité théorique est de 55 cases (40 standard + 15 extension). Aucun casier n’est condamné ce jour-là. La capacité utile est donc de 55. Cependant, lors du comptage, cinq casiers ne sont pas localisables. Ils sont présumés condamnés par défaut. La capacité utile effective devient 50. Si 46 casiers sont occupés, l’indice est de 46 divisé par 50, soit 92 %. Nous sommes au niveau rouge.

Le régulateur constate que les casiers manquants sont probablement coincés dans le tunnel de séchage. Il ne peut pas les extraire sans arrêter la machine. Il décide donc d’activer les 10 casiers de réserve du local annexe. En les ajoutant à la zone active, la capacité utile passe à 60. L’indice recalcule à 46 divisé par 60, soit 76,7 %. Nous sommes de retour au niveau orange. Le régulateur organise alors la recherche des casiers perdus pendant que le flux continue à un rythme soutenu. Cet exemple montre l’importance de la flexibilité de la capacité et de la réactivité du régulateur.

## Comparaison entre alertes automatiques et déplacement manuel

Il est essentiel de distinguer l’alerte automatique du système et l’action manuelle du régulateur. L’alerte est un signal brut basé sur des chiffres. Elle ne connaît pas le contexte. Elle peut être faussement positive si une erreur de saisie fait apparaître un casier occupé alors qu’il est vide. Elle peut aussi être faussement négative si un casier est manquant mais n’a pas été signalé comme tel. Le déplacement du régulateur, c’est-à-dire son intervention physique et décisionnelle, est la réponse nuancée à ce signal.

Le régulateur doit toujours croiser l’alerte avec les informations qualitatives. Par exemple, si l’alerte indique une saturation à 80 %, mais que le responsable de maintenance signale une panne de presseur qui va libérer de la place rapidement, le régulateur peut choisir de ne pas activer la procédure de délestage. Il attend la résolution de la panne. Inversement, si l’alerte indique 70 %, mais que le régulateur voit que les casiers sont mal empilés et que le risque de chute est élevé, il peut décider d’intervenir avant même d’atteindre le seuil orange.

Cette marge d’appréciation est nécessaire car les chiffres ne capturent pas toujours la dynamique réelle du flux. L’objectif est d’harmoniser la rigidité des seuils avec la souplesse de la gestion humaine.

## Points de vigilance et prochaines échéances

Nous devons rester vigilants sur la qualité de la saisie des données. Une erreur de marquage d’un casier comme condamné alors qu’il est sain réduit artificiellement la capacité utile et fausse l’indice. Une erreur inverse, en ne signalant pas un casier endommagé, surestime la capacité et crée un risque sanitaire. Les audits de conformité seront renforcés pour vérifier la cohérence entre les casiers physiquement isolés et les casiers marqués comme condamnés dans le système.
