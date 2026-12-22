export type Task = {
  id: string;
  role:
    | "member"
    | "owner"
    | "admin"
    | "public"
    | "operator"
    | "owner_or_operator"
    | "contributor";
  title: string;
  first: string;
  second: string;
  caption: string;
  result: string;
  fix: string;
};
export const fr: Task[] = [
  {
    id: "accept",
    role: "public",
    title: "Accepter une invitation",
    first:
      "Ouvrez le lien privé dans les 48 heures. Vérifiez le nom de l’organisation et votre adresse.",
    second:
      "Indiquez votre nom complet et un mot de passe de 12 caractères minimum. Pour un compte existant, utilisez le mot de passe actuel. Sélectionnez Rejoindre.",
    caption: "Invitation à rejoindre Atlas",
    result: "La nouvelle organisation s’ouvre. Le lien est consommé.",
    fix: "Si le lien a expiré, demandez à l’administrateur de le renouveler. Aucun e-mail automatique n’est envoyé.",
  },
  {
    id: "login",
    role: "member",
    title: "Se connecter et choisir une organisation",
    first:
      "Ouvrez l’application. Saisissez votre adresse e-mail et votre mot de passe.",
    second:
      "Sélectionnez Se connecter. Choisissez l’organisation dans le sélecteur en haut à gauche. Sur mobile, ouvrez d’abord la navigation.",
    caption: "Connexion avec un compte existant",
    result:
      "L’écran présente uniquement l’organisation choisie. Ouvrez Mes accès pour contrôler vos équipes. Utilisez Se déconnecter sur un appareil partagé.",
    fix: "Si la session expire ou si vous avez changé votre mot de passe ailleurs, reconnectez-vous. Vérifiez l’organisation et vos équipes dans Mes accès avant de reprendre. Si une organisation manque, faites vérifier votre appartenance et l’adresse invitée.",
  },
  {
    id: "scope",
    role: "member",
    title: "Choisir un périmètre",
    first:
      "Ouvrez Assistant. Dans Périmètre, Global couvre les documents autorisés chez Atlas. Pour Léa, cela inclut l’annuaire commun, la procédure d’Ingénierie, les incidents API et la grille Ventes.",
    second:
      "Choisissez Branche · Ingénierie pour limiter la recherche à la procédure et aux incidents. Choisissez Équipe · API pour interroger seulement les publications de cette équipe.",
    caption: "Question limitée à l’équipe API de Léa",
    result:
      "Un changement de périmètre ouvre une nouvelle conversation. Le périmètre reste visible sous votre question. Léa ne voit ni les procédures de Réseau ni celles d’une autre organisation nommée Atlas. Dans la démo Boucle d’Ouest, essayez « À quelle heure part la tournée KER-17 ? » dans Équipe · Tournées et quais. Ouvrez la citation de TRN-01 pour vérifier le départ à 7 h 10.",
    fix: "Si une équipe a été déplacée, actualisez Mes accès et vérifiez sa branche. Si vous avez quitté l’équipe, une délégation seule ne donne pas accès à ses documents.",
  },
  {
    id: "selection",
    role: "member",
    title: "Interroger des documents précis",
    first:
      "Dans Assistant, choisissez Branche · Ingénierie, puis Documents sous la question. Sur mobile, touchez l’icône des deux feuilles. Seuls les documents publiés et lisibles sont proposés.",
    second:
      "Recherchez « incident », cochez Gestion des incidents, effacez la recherche et cochez Procédure d’escalade. Vérifiez les titres dans Sélection (2), puis choisissez Appliquer.",
    caption:
      "Deux documents cochés dans la branche Ingénierie, avec leur audience et leur version publiée",
    result:
      "Seules les versions publiées des documents choisis sont interrogées. La conversation mémorise jusqu’à 50 documents. Modifier la sélection conserve la question en cours et ouvre une nouvelle conversation.",
    fix: "Si un accès a changé, rouvrez Documents et choisissez Tout décocher pour recomposer la sélection. Tout le périmètre retire la restriction. Après suppression d’un document choisi, les conversations associées sont effacées.",
  },
  {
    id: "answer",
    role: "member",
    title: "Obtenir une première réponse",
    first:
      "Dans Assistant, choisissez Équipe · API. Saisissez « Quel est le délai de prise en charge d’un incident P1 ? » dans Votre question.",
    second:
      "Appuyez sur Entrée ou choisissez Envoyer la question. Pour un saut de ligne, utilisez Maj + Entrée.",
    caption: "Réponse sur le délai P1 avec référence numérotée",
    result:
      "Le délai de 15 minutes est suivi de [1]. Pour une décision, indiquez la situation et la contrainte à respecter. Pour comparer deux offres, nommez-les et précisez la mesure, par exemple « Le tarif mensuel du forfait Atelier est-il inférieur à celui du forfait Bureau ? ». Vérifiez la période et l’unité dans chaque citation. Pour une offre conditionnelle, précisez si vous remplissez la condition. Si deux références figurent dans le même extrait, lisez la ligne du code demandé. Si une version compte, indiquez son numéro complet, par exemple 12.3.8. Pour distinguer des rubriques de même nom, ajoutez leur référence exacte. Si une phrase se poursuit dans une autre citation, ouvrez les deux. Vérifiez que le seuil cité s’applique au site ou à l’équipe concernés. Quand la réponse compare plusieurs faits, ouvrez la référence de chacun. Pour choisir un créneau, vérifiez la durée des travaux puis la plage d’ouverture de la salle. Si les durées sont identiques, vérifiez si la règle autorise de finir à l’heure de fermeture. En cas de désaccord, comparez les deux valeurs et leurs références.",
    fix: "Si le modèle est indisponible, conservez la question et réessayez. Pour un modèle non configuré, contactez le responsable de l’organisation.",
  },
  {
    id: "research",
    role: "member",
    title: "Comparer des règles avec Deep Think",
    first:
      "Dans Assistant, gardez Auto pour laisser le modèle choisir. Pour une question directe, choisissez Fast. Pour recouper plusieurs documents, sélectionnez Deep Think dans Mode de réponse puis envoyez votre question.",
    second:
      "Ouvrez la ligne Deep Think avec un clic ou la touche Entrée. Consultez le plan, les tentatives de chaque agent et les sources. Annuler la recherche arrête une recherche en cours.",
    caption:
      "Deux agents vérifient les délais P1 et P2 dans le périmètre choisi.",
    result:
      "La ligne se met à jour et revient repliée après rechargement. Ouvrez [1] pour vérifier le délai P1. Pour chaque délai cité, vérifiez la publication et sa version. Si votre question contient une plage horaire ou un seuil, vérifiez que le passage cité reprend la condition complète. Pour une comparaison, indiquez le lieu, la période ou le projet à côté de chaque option. Ouvrez les citations et vérifiez que chaque condition concerne la bonne option. Vérifiez que la conclusion tient compte des exceptions. Si la réponse reste partielle, précisez la condition manquante ou ajoutez le document qui la décrit à votre sélection. Si vous demandez un seul détail et que la preuve manque, l’assistant peut s’abstenir même s’il a trouvé le bon dossier. Une recommandation publique renvoie au site de l’éditeur. Les règles internes priment.",
    fix: "Si le journal indique une reprise, laissez la recherche continuer sans renvoyer la question. Si un délai reste à vérifier, précisez la procédure ou la version recherchée. Une source publique indisponible est signalée. Si Auto ne peut pas choisir, le chat utilise Fast.",
  },
  {
    id: "reference-source",
    role: "member",
    title: "Vérifier une référence exacte",
    first:
      "Dans Assistant, choisissez le périmètre de la fiche Atlas. Saisissez « Quel délai pour REF-4260 ? » dans Votre question et appuyez sur Entrée.",
    second:
      "Ouvrez [1]. Comparez la référence complète du titre au code demandé, puis vérifiez le chiffre, son signe et son unité dans le passage. Pour un prix, vérifiez aussi la devise.",
    caption:
      "Le titre identifie la fiche REF-4260. Le passage indique 20 minutes pour un incident P1.",
    result:
      "Le titre ou la section peut porter le code. Dans le passage, vérifiez que le délai correspond à la bonne priorité. Si P1 et P2 partagent une ligne, utilisez la valeur associée à P1.",
    fix: "Après une abstention, vérifiez le code complet, le périmètre et la version. Demandez une seule priorité. Si la ligne reste ambiguë, ouvrez le fichier original dans Documents.",
  },
  {
    id: "source",
    role: "member",
    title: "Vérifier une citation",
    first:
      "Dans la réponse, repérez la référence à côté du chiffre à vérifier.",
    second:
      "Sélectionnez [1] ou placez le focus sur la référence avec Tab puis appuyez sur Entrée. Comparez le titre, la version, la page ou section et le texte du passage. Utilisez Télécharger le fichier pour obtenir l’original.",
    caption: "Passage exact de la page 2 du PDF Gestion des incidents",
    result:
      "La page 2 confirme le délai. Le mode de lecture sous le titre distingue le texte natif, la reconnaissance optique, une correction et un article quand cette information existe. Utilisez Retour sur mobile ou Échap pour revenir à la réponse.",
    fix: "Si la source est indisponible, vérifiez l’organisation et vos équipes dans Mes accès. Dans Documents, vérifiez la version publiée et reposez la question. Un accès retiré masque les réponses qui utilisaient cette source.",
  },
  {
    id: "history",
    role: "member",
    title: "Retrouver une conversation privée",
    first:
      "Ouvrez Assistant puis Historique. Les conversations de l’organisation active sont classées de la plus récente à la plus ancienne.",
    second:
      "Sélectionnez la question pour reprendre la conversation dans son périmètre. Pour l’effacer, utilisez Supprimer sur sa ligne, puis confirmez.",
    caption: "Historique privé des questions de Léa",
    result:
      "Le fil reprend le même périmètre, y compris les dossiers et les documents choisis. Si une source est remplacée ou devient inaccessible, les réponses qui en dépendent disparaissent.",
    fix: "Vérifiez l’organisation et vos équipes dans Mes accès. Si la version a changé, sélectionnez à nouveau la source dans Documents et reposez la question. Une suppression est définitive.",
  },
  {
    id: "answer-recovery",
    role: "member",
    title: "Retrouver une réponse après une coupure",
    first:
      "Dans Assistant, vérifiez le périmètre et les documents choisis. Saisissez votre question puis appuyez sur Entrée.",
    second:
      "Si la réponse manque après une coupure, laissez la question et la sélection inchangées. Attendez quelques secondes puis appuyez à nouveau sur Entrée.",
    caption:
      "La question reste dans la zone de saisie avec l’équipe et le document sélectionnés.",
    result:
      "Si la réponse avait été enregistrée, le même échange s’affiche une seule fois. Ouvrez la citation pour vérifier sa source.",
    fix: "Après avoir quitté la page, consultez Historique. Si la source n’est plus disponible, vérifiez Mes accès. Pour une nouvelle demande, choisissez Nouvelle conversation et vérifiez le périmètre.",
  },
  {
    id: "upload",
    role: "contributor",
    title: "Importer des documents",
    first:
      "Dans Documents, choisissez Importer. Sélectionnez l’audience exacte. Vous devez en faire partie et disposer du droit de contribution. Les administrateurs peuvent publier les documents communs.",
    second:
      "Ouvrez Formats acceptés et sélectionnez des fichiers de 8 Mio maximum chacun. Pour un PDF ou une image de plus de 8 Mio, ouvrez le Centre d’import. Relisez l’audience, puis choisissez Importer.",
    caption: "Deux fichiers destinés à l’équipe API",
    result:
      "Chaque fichier apparaît en attente puis en indexation. La version prête peut être interrogée.",
    fix: "Si Importer est absent, faites vérifier la délégation. En cas de transfert refusé, suivez la procédure suivante.",
  },
  {
    id: "integrity",
    role: "contributor",
    title: "Reprendre un transfert refusé",
    first:
      "Dans la fenêtre d’import, repérez le fichier refusé. Si la copie reçue diffère de l’original, ouvrez votre copie locale et vérifiez que son contenu est correct.",
    second:
      "Si votre copie est intacte, gardez la sélection et choisissez Renvoyer. Le nombre entre parenthèses indique combien de fichiers seront renvoyés. Ceux marqués Reçu sont déjà transmis.",
    caption: "Le PDF doit être renvoyé. Le fichier Markdown a été reçu.",
    result:
      "Seuls les fichiers refusés sont renvoyés. L’audience reste identique et les documents déjà reçus ne sont pas dupliqués.",
    fix: "Si le problème persiste, sélectionnez uniquement une copie fiable du fichier refusé. En cas d’échec d’intégrité pendant l’indexation ou le téléchargement, ouvrez Actions puis Remplacer le fichier. Si vous n’avez pas ce droit, contactez un contributeur.",
  },
  {
    id: "upload-recovery",
    role: "contributor",
    title: "Retrouver un envoi non confirmé",
    first:
      "Si la connexion coupe pendant Importer ou Remplacer le fichier, laissez la fenêtre ouverte. À la reconnexion, repérez Envoi non confirmé et vérifiez le nom du fichier.",
    second:
      "Choisissez Renvoyer sans refaire la sélection. Après réception, ouvrez Actions sur le document et vérifiez le numéro de version.",
    caption:
      "Le remplacement d’Astreinte.md attend une confirmation de réception",
    result:
      "Si le serveur avait reçu le fichier, vous retrouvez la même version. Sinon, le transfert reprend depuis le début et crée une seule version.",
    fix: "Si vous avez fermé la fenêtre, vérifiez les versions et le Centre d’import avant tout nouvel envoi. Après un changement d’audience, faites vérifier vos droits.",
  },
  {
    id: "library",
    role: "member",
    title: "Suivre l’indexation et consulter un document",
    first:
      "Dans Documents, recherchez un titre et filtrez par périmètre ou état. Attendez l’état Prêt. Si À vérifier apparaît, un contributeur doit d’abord valider la version.",
    second:
      "Sélectionnez un titre pour lire les passages et Télécharger le fichier. Ouvrez Actions pour voir les versions. Un contributeur peut choisir Renommer puis Enregistrer.",
    caption: "Bibliothèque Atlas avec audiences, états et versions",
    result:
      "Seules les publications accessibles apparaissent. La consultation porte sur la version publiée.",
    fix: "En cas de liste vide, effacez la recherche et vérifiez le filtre. Pour un échec, ouvrez Actions.",
  },
  {
    id: "failure",
    role: "contributor",
    title: "Réessayer ou remplacer un fichier",
    first:
      "Dans Documents, ouvrez Actions sur la ligne en échec. Pour une panne temporaire, rétablissez le service puis choisissez Réessayer.",
    second:
      "Si aucun texte n’a été détecté, vérifiez l’activation de l’OCR auprès du responsable. Sélectionnez Remplacer le fichier, choisissez un scan net ou un fichier avec texte, puis confirmez par Remplacer le fichier.",
    caption: "Échec de la version 2 et maintien de la version 1",
    result:
      "Le remplacement conserve l’audience. La nouvelle version devient consultable uniquement après indexation réussie.",
    fix: "Vérifiez le format, la taille et la couche texte. Si le service d’embeddings est indisponible, contactez l’opérateur.",
  },
  {
    id: "capture-policy",
    role: "owner",
    title: "Choisir quand relire les scans",
    first:
      "Dans Paramètres, ouvrez OCR et validation. Cochez Activer la reconnaissance locale. Dans Langues du document, choisissez Automatique, Français, English ou Français + English. Limitez les pages à traiter par fichier.",
    second:
      "Dans Validation avant publication, choisissez Toutes les versions avec OCR et cliquez sur Enregistrer les règles. Pour limiter la relecture aux cas incertains, choisissez Sous le seuil de confiance et saisissez le seuil souhaité.",
    caption:
      "Règles de reconnaissance locale et de validation enregistrées pour Atlas",
    result:
      "La règle s’applique aux prochaines extractions de l’organisation. Dans Diagnostic, ouvrez Rapport par page. Automatique puis FR+EN indique qu’une lecture bilingue a été conservée. Le seuil par défaut est de 80 sur 100. Toutes les versions inclut les fichiers sans OCR.",
    fix: "Si une indexation est en cours, attendez sa fin. Si le moteur OCR est indisponible, faites vérifier les langues par le support. Après correction, choisissez Réessayer sur la version en échec puis vérifiez les pages. Répartissez les gros scans entre plusieurs fichiers.",
  },
  {
    id: "scan-adjusted",
    role: "contributor",
    title: "Relire une image pâle ou bruitée",
    first:
      "Dans Documents, ouvrez Vérifier le texte sur Délai de réponse. Sur mobile, sélectionnez Zone d’origine. Vérifiez la page avant de comparer.",
    second:
      "Choisissez Voir la lecture. Comparez P1 et 15 minutes avec la transcription. Utilisez Voir l’original pour revenir aux pixels du fichier.",
    caption:
      "La vue de lecture renforce le contraste et réduit le bruit sans modifier l’original.",
    result:
      "Une lecture ajustée impose une revue même si le score est élevé. Vérifiez les autres passages, enregistrez les corrections nécessaires et choisissez Valider la version.",
    fix: "Si le texte reste illisible, demandez un meilleur scan. Un trait fin peut disparaître avec la réduction de bruit.",
  },
  {
    id: "scan-adjusted-source",
    role: "member",
    title: "Vérifier une citation tirée d’un scan peu lisible",
    first:
      "Dans Assistant, ouvrez la citation de Délai de réponse. Vérifiez le titre, la version, la page et la zone encadrée.",
    second:
      "Choisissez Voir la lecture puis Agrandir la zone au besoin. Comparez les 15 minutes avec le texte cité.",
    caption:
      "La citation et la vue de lecture montrent la même zone. Voir l’original rétablit l’affichage initial.",
    result:
      "Vous pouvez contrôler la valeur puis revenir à la réponse avec Échap. Télécharger le fichier conserve la qualité d’origine.",
    fix: "La commande est disponible uniquement pour les passages dont la reconnaissance a nécessité un ajustement. Si l’image ne s’ouvre plus, vérifiez votre accès et la version publiée.",
  },
  {
    id: "uncertain-value",
    role: "contributor",
    title: "Contrôler une date, un montant ou une référence",
    first:
      "Dans Documents, choisissez Vérifier le texte sur Facture Atlas. Si plusieurs passages sont signalés, utilisez Passages par score croissant. Le score de la ligne peut masquer un mot mal lu.",
    second:
      "Dans Transcription, choisissez Date 14/02/2026. Vérifiez la sélection dans Texte reconnu et comparez-la à la Zone d’origine. Sur mobile, passez d’une vue à l’autre.",
    caption:
      "La date obtient 91 sur 100 et la ligne 95. Avec un seuil de 93, la date déclenche la revue.",
    result:
      "Si le texte est exact, poursuivez la revue. Sinon, corrigez le passage, indiquez le Motif de la correction et choisissez Enregistrer la correction. Vérifiez chaque ligne avant de choisir Valider la version.",
    fix: "Si une valeur est illisible, choisissez Relire des pages ou demandez un meilleur original. Un score élevé ne garantit pas la lecture.",
  },
  {
    id: "scan-review",
    role: "contributor",
    title: "Relire et corriger un scan",
    first:
      "Dans Documents, choisissez l’état À vérifier puis Vérifier le texte. Au clavier, utilisez Tab et Entrée. Passez d’une zone à l’autre avec Suivant ou Aller au passage. Sur mobile, alternez Zone d’origine et Transcription sans perdre votre saisie.",
    second:
      "Comparez les nombres et les noms avec le scan. Modifiez le Texte reconnu, choisissez un Motif de la correction et cliquez sur Enregistrer la correction. Répétez pour les autres zones et choisissez Valider la version après relecture de tous les passages. Confirmez la décision.",
    caption:
      "Relecture du deuxième passage et enregistrement de la correction avant validation",
    result:
      "Le texte validé est indexé. L’original reste intact. L’ancienne publication reste disponible jusqu’à la fin de l’indexation.",
    fix: "Si la page est illisible, choisissez Refuser et confirmez, puis remplacez le fichier. En cas de conflit, copiez votre texte, puis choisissez Annuler la modification et comparez la dernière révision.",
  },
  {
    id: "correction-recovery",
    role: "contributor",
    title: "Retrouver une correction après une coupure",
    first:
      "Si Réponse non reçue apparaît dans Vérifier le texte, gardez la fenêtre ouverte. Vérifiez le passage, le texte saisi et le motif choisi.",
    second:
      "Sans modifier la saisie, choisissez à nouveau Enregistrer la correction. Ouvrez ensuite Historique des corrections et comparez Avant et Après.",
    caption: "Le passage 2 et son motif restent visibles après la coupure",
    result:
      "Une seule correction figure dans l’historique pour cette demande. Vous pouvez poursuivre la relecture.",
    fix: "Si une autre révision est affichée, comparez le dernier texte et l’historique avant de proposer une nouvelle modification. Ne validez la version qu’après relecture.",
  },
  {
    id: "correction-history",
    role: "contributor",
    title: "Retrouver l’origine d’une correction",
    first:
      "Après Enregistrer la correction, ouvrez Historique des corrections dans Vérifier le texte. Après publication, ouvrez Documents, Centre d’import, Suivi de l’indexation puis le diagnostic de la version et choisissez la même commande.",
    second:
      "Utilisez Correction plus ancienne ou Correction plus récente. Comparez Avant et Après avec la Zone d’origine. Agrandir la zone permet de contrôler un montant ou une référence.",
    caption:
      "Sur la page 4, Léa a rétabli l’espace avant l’unité. L’image, le motif et la date permettent de vérifier cette correction.",
    result:
      "Chaque enregistrement a sa propre révision. Échap vous ramène au passage ou au diagnostic. La citation montre le texte validé et signale la correction.",
    fix: "Si le bouton manque, vérifiez la version et votre droit de contribution dans l’audience d’origine. Les versions antérieures à l’historique ne reconstituent pas les corrections. Motif non renseigné signale une modification sans motif détaillé.",
  },
  {
    id: "scan-source",
    role: "member",
    title: "Vérifier une réponse sur le scan",
    first:
      "Dans Documents, cochez Intervention Atlas, choisissez Interroger la sélection et demandez le délai pour un incident P1. Ouvrez la citation [1].",
    second:
      "Comparez le passage et le texte encadré dans la zone d’origine. Choisissez Agrandir la zone pour vérifier les chiffres.",
    caption: "Citation corrigée, version et repère visuel de la page d’origine",
    result:
      "Le numéro de page et la zone correspondent à la version publiée. La mention Texte corrigé indique une intervention humaine.",
    fix: "En cas de doute, utilisez Télécharger le fichier pour vérifier le contexte. Si la citation a disparu, vérifiez l’organisation et les droits, puis interrogez à nouveau la version active.",
  },
  {
    id: "gif-source",
    role: "member",
    title: "Vérifier le délai affiché dans une animation GIF",
    first:
      "Dans Documents, cochez Atlas · GIF, puis choisissez Interroger la sélection et demandez « Quel délai pour P1 ? ».",
    second:
      "Choisissez Consulter la source 1. Comparez le passage avec la zone de la page 3. Utilisez Agrandir la zone au besoin.",
    caption:
      "La troisième vue affiche « P1 sous 15 minutes ». La deuxième, blanche, compte dans la numérotation.",
    result:
      "Chaque vue d’un tour du GIF possède son propre numéro de page, quelle que soit sa durée.",
    fix: "Si la zone manque, vérifiez si le fichier a été publié en aperçu seul. Demandez au contributeur de vérifier les vues dans Rapport par page.",
  },
  {
    id: "tiff-source",
    role: "member",
    title: "Retrouver une ligne dans un TIFF",
    first:
      "Dans Documents, cochez la version publiée d’Astreinte Atlas. Cliquez sur Interroger la sélection et demandez le délai P1.",
    second:
      "Ouvrez la citation [1]. Comparez les 15 minutes avec la zone encadrée de la page 3. Utilisez Agrandir la zone au besoin.",
    caption:
      "La référence ouvre la page 3 du TIFF, même si le texte correspond au deuxième passage.",
    result:
      "La zone est présentée dans le sens de lecture. Le numéro de page reste celui du fichier d’origine.",
    fix: "Si le repère manque, vérifiez la version active et la sélection. Demandez à un contributeur de contrôler le rapport du fichier.",
  },
  {
    id: "reread-mode",
    role: "contributor",
    title: "Relire une page exclue",
    first:
      "Dans Documents, ouvrez À vérifier sur Permanence API. Enregistrez toute correction en cours, puis choisissez Relire des pages.",
    second:
      "Cochez Page 3. Dans Mode de lecture, choisissez Forcer l’OCR. Sélectionnez Français sous Langues du document.",
    caption: "Seule la page 3 du PDF sera relue en français.",
    result:
      "Choisissez Lancer la lecture. Vous pouvez fermer la fenêtre. La publication en cours reste disponible et la lecture sera proposée pendant 24 h à compter de la demande.",
    fix: "Si la commande manque, la revue ou le rapport complet des pages peut manquer. Après un dépassement, choisissez Réessayer, puis demandez moins de pages ou utilisez Automatique.",
  },
  {
    id: "reread-compare",
    role: "contributor",
    title: "Comparer et choisir une transcription",
    first:
      "Lorsque À vérifier réapparaît, ouvrez la revue puis Comparer les lectures. Avec plusieurs pages, changez de page dans la liste et vérifiez chacune.",
    second:
      "Comparez Texte en revue, Nouvelle lecture et l’image. Pour la page 3, vérifiez que le texte Annexe A figure bien dans l’original.",
    caption:
      "Le texte actuel n’inclut pas la page 3. L’OCR propose Annexe À. L’original montre un A sans accent.",
    result:
      "Choisissez Appliquer la lecture puis Confirmer le choix pour remplacer le texte des pages sélectionnées, y compris leurs corrections. Les autres pages et l’historique sont conservés. Dans le passage 2, corrigez À en A, indiquez le motif puis choisissez Enregistrer la correction avant de valider la version.",
    fix: "Si le résultat est moins fiable, choisissez Garder le texte actuel puis Confirmer le choix. Une lecture sans aucun passage utilisable est refusée. Après expiration ou modification concurrente, rouvrez la revue.",
  },
  {
    id: "scan-recovery",
    role: "contributor",
    title: "Récupérer un scan sans texte",
    first:
      "Dans Documents, ouvrez Garde Atlas en échec, puis Traitement. Si l’OCR était désactivé, consultez le rapport des pages.",
    second:
      "Choisissez Relire des pages au bas du rapport. Réservez Réessayer à une reprise avec les réglages de l’organisation.",
    caption:
      "La reprise ciblée permet de choisir le mode de lecture sans changer le réglage de l’organisation.",
    result:
      "Cochez Page 1, choisissez Forcer l’OCR puis Lancer la lecture. Ouvrez Vérifier le texte puis Comparer les lectures dans les 24 h. Vérifiez les 15 minutes sur l’original, choisissez Appliquer la lecture puis Confirmer le choix. Contrôlez les passages avant de valider la version.",
    fix: "Si le texte est inutilisable, choisissez Écarter la lecture puis confirmez. Relancez la lecture avec une autre langue. Une page blanche ou un fichier refusé exige un meilleur original.",
  },
  {
    id: "review-copy",
    role: "contributor",
    title: "Corriger un document déjà publié",
    first:
      "Dans Documents, ouvrez Permanence API puis Traitement. Choisissez Corriger la transcription en bas du rapport.",
    second:
      "Vérifiez le titre et la version qui servira de base. Choisissez Préparer la revue.",
    caption:
      "La version 1 reste publiée pendant la préparation de la version 2.",
    result:
      "Ouvrez À vérifier. Comparez le texte avec l’original, corrigez les passages OCR ou choisissez Relire des pages. Validez la nouvelle version séparément. La publication change après indexation.",
    fix: "Si la commande manque, contrôlez votre droit de contribution et la dernière version. Terminez une revue déjà ouverte. Pour un fichier ancien sans rapport complet, importez une nouvelle version.",
  },
  {
    id: "partial-review",
    role: "contributor",
    title: "Valider une lecture partielle",
    first:
      "Dans Documents, choisissez À vérifier, puis comparez les passages lus avec le fichier. Repérez les pages exclues. Consultez le Rapport par page dans Diagnostic pour comprendre pourquoi elles manquent.",
    second:
      "Si les passages restent utiles sans ces pages et que tout l’original est destiné aux lecteurs, choisissez Valider la version. Vérifiez la liste et cochez la confirmation.",
    caption:
      "La page 3 reste dans le PDF et sera exclue de la recherche. La page blanche ne figure pas dans cette liste.",
    result:
      "Choisissez Valider la lecture partielle. L’ancienne publication reste utilisée jusqu’à la fin de l’indexation. La nouvelle affiche les pages exclues sur la fiche et dans les réponses.",
    fix: "Si la page manque pour comprendre le texte ou contient des données à retirer, choisissez Refuser et remplacez le fichier. Après une modification concurrente, rouvrez la revue et contrôlez les passages.",
  },
  {
    id: "partial-source",
    role: "member",
    title: "Vérifier la portée d’une réponse partielle",
    first:
      "Dans Documents, sélectionnez Permanence API et choisissez Interroger la sélection. Demandez le délai P1. Lisez la liste des pages exclues sous la réponse.",
    second:
      "Ouvrez la citation [1]. Vérifiez le délai sur la page 1. La page 3, absente de la recherche, peut contenir des précisions.",
    caption:
      "La source confirme 15 minutes sur la page 1 et signale que la page 3 reste à consulter.",
    result:
      "Choisissez Télécharger le fichier pour contrôler les pages exclues. Le fichier contient toutes les pages. L’avertissement reste visible dans la conversation.",
    fix: "Si une page absente peut changer le délai, demandez une version lisible au contributeur avant de l’appliquer.",
  },
  {
    id: "dita-links",
    role: "member",
    title: "Vérifier le sujet lié à une carte",
    first:
      "Dans Assistant, choisissez Global et demandez « Quel délai pour le support P1 France ? » après publication de la carte Guide et du sujet support dans le même lot Atlas.",
    second:
      "Choisissez Consulter la source 1. Sous Renvois du lot, ouvrez support puis choisissez Voir la section dans le sujet.",
    caption:
      "La ligne 11 de la carte indique 15 minutes. La ligne 14 du sujet confirme 15 min à côté du ticket INC-0427.",
    result:
      "Comparez les deux textes et leurs versions. Un renvoi ne modifie ni la réponse ni ses sources.",
    fix: "Si le renvoi manque, vérifiez que les deux documents font partie de la sélection. Après un remplacement, demandez au contributeur d’importer ensemble la carte et les sujets à jour.",
  },
  {
    id: "dita-map",
    role: "member",
    title: "Retrouver un délai dans une carte DITA",
    first:
      "Dans Documents, cochez Support · DITAMAP, choisissez Interroger la sélection et demandez « Quel délai pour le support P1 France ? ».",
    second:
      "Choisissez Consulter la source 1 puis Voir la section. Repérez le chemin Atlas › France, la mention Carte DITA et le repère #fr à la ligne 11.",
    caption:
      "La carte affiche un délai de 15 minutes pour la France et le ticket voisin INC-0427.",
    result:
      "La preuve porte sur le titre de navigation présent dans la carte. Vérifiez le sujet d’origine avant d’appliquer la procédure.",
    fix: "Si la carte contient seulement des chemins, demandez au contributeur d’ajouter des titres explicites ou de publier les sujets.",
  },
  {
    id: "xml-element",
    role: "member",
    title: "Vérifier une valeur XML répétée",
    first:
      "Dans Documents, cochez Support · XML, choisissez Interroger la sélection et demandez « Quel délai pour le support P1 France ? ».",
    second:
      "Choisissez Consulter la source 1 puis Voir la section. Contrôlez le titre France, le chemin qui passe par zone[3] et les lignes 12 à 13.",
    caption:
      "La troisième zone contient le délai de 15 minutes et le ticket INC-0427. Le nom entre accolades identifie l’espace de noms du délai.",
    result:
      "Comparez le numéro entre crochets au rang dans le fichier, à partir de 1. Les éléments masqués comptent pour ce rang. Leurs valeurs restent exclues de l’aperçu.",
    fix: "Si le chemin manque, demandez une nouvelle version XML au contributeur. Expurgez les données privées et exportez les valeurs sans feuille de style ni inclusion externe.",
  },
  {
    id: "source-code",
    role: "member",
    title: "Retrouver une fonction dans un fichier de code",
    first:
      "Dans Documents, cochez Support · PY et choisissez Interroger la sélection. Demandez « Quel délai pour le support P1 France ? ».",
    second:
      "Choisissez Consulter la source 1 puis Voir le code. Lisez le nom de la fonction et les lignes indiquées. Vérifiez le délai et le ticket dans le texte surligné.",
    caption:
      "La fonction support_france occupe les lignes 6 et 7. Le ticket INC-0427 correspond à un délai de 15 minutes.",
    result:
      "Choisissez Revenir à l’extrait pour vérifier la version. Les commentaires sont écartés. Le texte cité ne prouve pas qu’un programme a été exécuté.",
    fix: "Si la déclaration est absente, vérifiez l’extension et la syntaxe dans Vérifier un format. Demandez un extrait complet et expurgé des secrets avant tout nouvel import. L’original peut contenir des commentaires.",
  },
  {
    id: "log-event",
    role: "member",
    title: "Vérifier un événement dans un journal",
    first:
      "Dans Documents, cochez Support · LOG et choisissez Interroger la sélection. Demandez « Quel délai pour le support P1 France ? ».",
    second:
      "Choisissez Consulter la source 1 puis Voir l’événement. Vérifiez le ticket, la durée et l’équipe dans les lignes surlignées.",
    caption:
      "L’événement 2 couvre les lignes 5 à 7. INC-0427 indique 15 minutes pour la France et l’équipe de Lyon.",
    result:
      "Choisissez Revenir à l’extrait pour vérifier la version. Deux événements peuvent avoir le même horodatage. Comparez leurs identifiants.",
    fix: "Si la suite du message manque, contrôlez les lignes indentées dans un export texte sans couleurs. Avant l’import, retirez les secrets et les données personnelles, y compris en aperçu seul.",
  },
  {
    id: "data-record",
    role: "member",
    title: "Retrouver une valeur dans un export JSONL",
    first:
      "Dans Documents, cochez Support · JSONL et choisissez Interroger la sélection. Demandez « Quel délai pour le support P1 France ? ».",
    second:
      "Choisissez Consulter la source 1 puis Voir la section. Contrôlez Enregistrement 2 et le chemin /Atlas France/Support P1.",
    caption:
      "L’enregistrement 2 associe 15 minutes et le ticket INC-0427 à la France. Le délai belge reste dans le premier enregistrement.",
    result:
      "Choisissez Revenir à l’extrait pour vérifier la version. Dans un fichier JSON simple, suivez le chemin et la ligne. Les indices d’une liste commencent à zéro.",
    fix: "Si la clé attendue manque, vérifiez l’export et le numéro d’enregistrement. Demandez un fichier JSONL avec une valeur JSON par ligne, sans ligne vide ni clé répétée dans un objet.",
  },
  {
    id: "data-path",
    role: "member",
    title: "Vérifier une clé de configuration",
    first:
      "Dans Documents, cochez Support · YAML et choisissez Interroger la sélection. Demandez « Quel délai pour le support P1 France ? ».",
    second:
      "Choisissez Consulter la source 1 puis Voir la section. Comparez le chemin de la valeur surlignée, sa ligne et le ticket voisin.",
    caption:
      "La ligne 6 de /Atlas France/Support P1 indique 15 minutes. Le ticket de la même rubrique est INC-0427.",
    result:
      "Choisissez Revenir à l’extrait. Les fichiers YML, TOML et INI indiquent aussi le chemin et les lignes. Un segment ~1 représente une barre oblique et ~0 un tilde.",
    fix: "Si une balise ou un alias YAML empêche la lecture, demandez un export autonome. Retirez les secrets avant l’import. L’aperçu seul affiche les valeurs des clés.",
  },
  {
    id: "adoc-section",
    role: "member",
    title: "Vérifier une procédure AsciiDoc",
    first:
      "Dans Documents, cochez Support · ADOC et choisissez Interroger la sélection. Demandez « Quel délai pour le support P1 France ? ».",
    second:
      "Choisissez Consulter la source 1 puis Voir la section. Contrôlez le pays, la référence INC-0427 et les deux consignes qui suivent.",
    caption:
      "Le bloc 6 à la ligne 14 donne 15 minutes pour la France. La citation de la ligne 24 indique la durée de conservation.",
    result:
      "Choisissez Revenir à l’extrait pour vérifier la version. Les extensions .adoc et .asciidoc donnent les mêmes repères. Dans un tableau simple, vérifiez l’adresse et la ligne de la cellule.",
    fix: "Si la page dépend de fichiers inclus ou d’attributs, demandez un export autonome vérifié. Les commentaires peuvent rester dans le fichier téléchargé.",
  },
  {
    id: "rst-section",
    role: "member",
    title: "Retrouver une section reStructuredText",
    first:
      "Dans Documents, cochez Support · RST et choisissez Interroger la sélection. Demandez « Quel délai pour le support P1 France ? ».",
    second:
      "Choisissez Consulter la source 1 puis Voir la section. Vérifiez le chemin Atlas France › Escalade et la ligne surlignée.",
    caption:
      "Le délai de 15 minutes figure à la ligne 15. Le titre Escalade occupe les lignes 12 et 13 avec son soulignement.",
    result:
      "Choisissez Revenir à l’extrait pour retrouver la version. Le lien INC-0427 est affiché sous son libellé. Le code est reproduit en texte simple.",
    fix: "Si des étapes manquent, vérifiez le titre et les lignes du fichier avec le contributeur. Demandez un export vérifié pour une procédure répartie entre plusieurs fichiers.",
  },
  {
    id: "web-section",
    role: "member",
    title: "Vérifier une consigne sur une page web importée",
    first:
      "Dans Documents, cochez Support · HTML. Choisissez Interroger la sélection et demandez « Quel délai pour le support P1 France ? ».",
    second:
      "Choisissez Consulter la source 1 puis Voir la section. Vérifiez le nom du pays au-dessus du passage et lisez les deux étapes qui suivent.",
    caption:
      "Le bloc 6 à la ligne 11 donne 15 minutes pour la France. La liste et la citation de la ligne 19 se trouvent sous le même intertitre Escalade.",
    result:
      "Choisissez Revenir à l’extrait pour vérifier la version. Les pages HTM et XHTML portent les mêmes repères. Les lignes sont celles du fichier, indépendamment de la largeur de l’écran.",
    fix: "Les scripts, images et pages liées restent hors de l’aperçu. Si une consigne dépend de ces éléments ou d’une feuille de style externe, demandez une copie statique vérifiée au contributeur.",
  },
  {
    id: "epub-section",
    role: "member",
    title: "Distinguer deux chapitres d’un livre EPUB",
    first:
      "Dans Documents, cochez Support · EPUB. Choisissez Interroger la sélection puis demandez « Quel délai pour le support P1 France ? ».",
    second:
      "Ouvrez Consulter la source 1 puis Voir la section. Repérez Chapitre 2 et contrôlez la référence INC-0427 sous les 15 minutes.",
    caption:
      "Le passage surligné se trouve à la ligne 11 du deuxième chapitre. Le premier comporte le même intertitre avec une autre consigne.",
    result:
      "Choisissez Revenir à l’extrait pour vérifier le livre et sa version. Le numéro suit l’ordre des chapitres lus, en laissant de côté le sommaire de navigation et les suppléments hors séquence.",
    fix: "Si le numéro diffère de la pagination de votre liseuse, cherchez le titre et la référence dans le chapitre indiqué. En cas de doute, demandez un export paginé.",
  },
  {
    id: "markdown-section",
    role: "member",
    title: "Vérifier une consigne Markdown",
    first:
      "Dans Documents, cochez Support · MD. Choisissez Interroger la sélection et demandez « Quel délai pour le support P1 France ? ».",
    second:
      "Choisissez Consulter la source 1 puis Voir la section. Contrôlez le numéro de ligne et l’intertitre Escalade sous Atlas France.",
    caption:
      "Le délai de 15 minutes est surligné à la ligne 11. Le libellé INC-0427, les deux consignes et la citation de la ligne 19 donnent le contexte.",
    result:
      "Choisissez Revenir à l’extrait pour vérifier la version. Dans un tableau, la source donne l’adresse de la cellule et la ligne de la rangée dans le fichier.",
    fix: "Les images et destinations de liens sont écartées. Si une consigne manque, signalez au contributeur le titre et les lignes utiles. Demandez une copie vérifiée avant de partager un original contenant des commentaires.",
  },
  {
    id: "txt-section",
    role: "member",
    title: "Repérer une consigne dans un fichier texte",
    first:
      "Dans Documents, cochez Support · TXT. Choisissez Interroger la sélection et demandez « Quel délai pour le support P1 France ? ».",
    second:
      "Choisissez Consulter la source 1 puis Voir la section. Vérifiez le chemin Atlas France › Escalade et la ligne 11.",
    caption:
      "La ligne 11 mentionne les 15 minutes. La ligne 13 précise la référence INC-0427. Le chapitre belge porte le même intertitre.",
    result:
      "Utilisez Revenir à l’extrait pour isoler la consigne. Si vous avez accès au fichier, ouvrez la même version dans un éditeur avec les numéros de ligne.",
    fix: "Un bloc long peut occuper plusieurs lignes. Repérez le passage surligné. Si les numéros sont absents sur un ancien document, demandez un nouvel import au contributeur.",
  },
  {
    id: "latex-section",
    role: "member",
    title: "Retrouver les lignes d’une source LaTeX",
    first:
      "Dans Documents, cochez Support · TEX. Choisissez Interroger la sélection et demandez « Quel délai pour le support P1 France ? ».",
    second:
      "Choisissez Consulter la source 1 puis Voir la section. Vérifiez le chemin Atlas France › Escalade et le bloc 6.",
    caption:
      "Les lignes 13 et 14 donnent le délai de 15 minutes. La note de la ligne 14 précise la référence INC-0427.",
    result:
      "Choisissez Revenir à l’extrait pour isoler la phrase. Pour vérifier le fichier dans un éditeur, utilisez le numéro de version et les lignes du bloc.",
    fix: "Si vous ne pouvez pas télécharger l’original, vérifiez le texte de la section. Pour une formule non prise en charge, demandez au contributeur un PDF vérifié.",
  },
  {
    id: "diagram-vsdx",
    role: "member",
    title: "Vérifier la page et la forme dans Visio",
    first:
      "Dans Documents, cochez Atlas · VSDX. Choisissez Interroger la sélection et demandez « Quel délai pour le support P1 France ? ».",
    second:
      "Choisissez Consulter la source 1. Repérez Page 2 · Forme 5 et vérifiez le libellé sous Atlas / Support · FR.",
    caption:
      "La forme 5 indique 15 minutes en France. Sur la première page, la forme 5 indique 45 minutes en Belgique.",
    result:
      "Choisissez Agrandir la zone pour lire le délai dans son contexte. Pour retrouver la même forme, conservez la version et le numéro de page avec son identifiant.",
    fix: "Si l’aperçu est réservé, vérifiez le texte cité. Si un champ ou une forme manque, demandez au contributeur un export PDF vérifié.",
  },
  {
    id: "diagram-drawio",
    role: "member",
    title: "Comparer deux pages Draw.io",
    first:
      "Dans Documents, cochez Atlas · Draw.io. Choisissez Interroger la sélection et demandez « Quel délai pour le support P1 France ? ».",
    second:
      "Choisissez Consulter la source 1. Vérifiez Page 2 · Forme response, puis comparez le libellé encadré à l’en-tête Atlas / Support · FR.",
    caption:
      "La forme response de la page 2 donne 15 minutes. Sur la première page, le même identifiant concerne la Belgique.",
    result:
      "Utilisez Agrandir la zone pour voir la consigne. Pour partager un repère, indiquez aussi le document, la version et la page.",
    fix: "Si la page manque, demandez au contributeur de vérifier les calques visibles et de fournir un export PDF contrôlé. En aperçu seul, vérifiez la transcription publiée.",
  },
  {
    id: "diagram-svg",
    role: "member",
    title: "Retrouver une consigne dans un schéma SVG",
    first:
      "Dans Documents, cochez Atlas · SVG puis choisissez Interroger la sélection. Demandez « Quel délai pour le support P1 France ? ».",
    second:
      "Ouvrez Consulter la source 1. Repérez la forme fr-escalation sous Page 1 et vérifiez le texte encadré dans le schéma.",
    caption:
      "Le cadre indique la branche France et ses 15 minutes. La branche Belgique, juste au-dessus, indique 45 minutes.",
    result:
      "Choisissez Agrandir la zone pour lire le détail. Avec le clavier, revenez à l’image avec Maj + Tab, puis utilisez les flèches pour examiner le tracé.",
    fix: "Si l’image est réservée, vérifiez le libellé et la version cités. Si un libellé manque dans la recherche, demandez un export PDF lisible au contributeur.",
  },
  {
    id: "pdf-scan-review",
    role: "contributor",
    title: "Relire un tarif numérisé",
    first:
      "Dans Documents, importez le PDF Atlas · Scan. Si le rapport demande une validation, choisissez Vérifier le texte.",
    second:
      "Dans la liste des passages, choisissez le passage 44. Comparez le montant et la devise de la cellule B2 à la Zone d’origine. Sur mobile, passez de Transcription à Zone d’origine.",
    caption:
      "Le tableau 2 de la page 2 donne 149 € HT. La même adresse existe aussi dans les autres tableaux.",
    result:
      "Vérifiez aussi les valeurs signalées, les libellés de ligne et les en-têtes. Enregistrez chaque correction puis choisissez Valider la version et confirmez. Les corrections des libellés s’appliquent aux cellules correspondantes.",
    fix: "Si la grille reste illisible ou sans repère, demandez un scan droit et net avec les bordures et les en-têtes complets. N’approuvez pas un montant incertain.",
  },
  {
    id: "pdf-scan-price",
    role: "member",
    title: "Vérifier le montant d’un devis numérisé",
    first:
      "Dans Documents, cochez Atlas · Scan, choisissez Interroger la sélection et demandez « Quel est le tarif Pro France 2026 ? ».",
    second:
      "Ouvrez Consulter la source 1. Vérifiez la page, le tableau et l’année puis comparez 149 € HT à la zone encadrée.",
    caption:
      "La cellule B2 du tableau 2 se trouve sur la page physique 2. Le libellé T-04 figure sur les deux pages.",
    result:
      "Choisissez Voir la ligne pour vérifier que Pro France et 12 mois correspondent bien au tarif.",
    fix: "En aperçu seul, vérifiez la ligne publiée. Si les chiffres ou l’année diffèrent de l’original, indiquez au contributeur la version, la page, le tableau et la cellule.",
  },
  {
    id: "pdf-field",
    role: "member",
    title: "Lire la valeur d’un formulaire PDF",
    first:
      "Dans Documents, cochez Support Atlas. Choisissez Interroger la sélection et demandez « Quel délai pour le support P1 France ? ».",
    second:
      "Choisissez Consulter la source 1. Comparez le libellé et la valeur au champ encadré. Pour le lire en détail, choisissez Agrandir la zone.",
    caption: "La page 2, libellée S-02, indique 15 minutes pour la France.",
    result:
      "Le libellé provient du texte imprimé. Le délai belge reste sur sa propre page. Une case indique si l’option est sélectionnée.",
    fix: "Si la valeur manque, demandez au contributeur une copie PDF où les champs sont imprimés et relus. En aperçu seul, le lecteur dispose du texte. Protégez les originaux contenant des champs privés.",
  },
  {
    id: "pdf-table",
    role: "member",
    title: "Vérifier le tarif d’un tableau PDF",
    first:
      "Dans Documents, cochez Atlas Pro. Choisissez Interroger la sélection et demandez « Quel est le tarif Pro France 2026 ? ».",
    second:
      "Choisissez Consulter la source 1. Comparez l’en-tête, le produit et la valeur de B2 avec la zone encadrée.",
    caption:
      "Sur la page 2, le tableau 2 affiche 149 € HT pour Pro France en 2026.",
    result:
      "La citation distingue les pages physiques même si le libellé T-04 se répète.",
    fix: "Si le PDF est en aperçu seul, vérifiez le texte et demandez au contributeur de contrôler l’image.",
  },
  {
    id: "pdf-row",
    role: "member",
    title: "Contrôler l’engagement associé au tarif",
    first:
      "Dans la réponse sur le tarif Pro France, choisissez Consulter la source 1.",
    second:
      "Choisissez Voir la ligne. Repérez B2 dans la ligne A2:C2 et lisez l’engagement dans C2.",
    caption:
      "Les trois cellules correspondent à Pro France, 149 € HT et 12 mois.",
    result:
      "La ligne se limite à ce tableau et à cette page. Choisissez Revenir à la cellule pour isoler le montant.",
    fix: "Si Voir la ligne manque, vérifiez la page dans le PDF autorisé. Une grille incomplète ou scannée peut donner un extrait sans adresse.",
  },
  {
    id: "pdf-columns",
    role: "member",
    title: "Retrouver la bonne colonne d’un PDF",
    first:
      "Dans Documents, cochez Permanence Atlas. Choisissez Interroger la sélection et demandez « Quel délai pour le support P1 France ? ».",
    second:
      "Choisissez Consulter la source 1. Lisez le numéro physique, le libellé et la colonne au-dessus de l’extrait. Comparez INC-0427 avec la zone encadrée.",
    caption:
      "La page 2 porte le libellé A-12. Sa deuxième colonne indique 15 minutes pour la France.",
    result:
      "Pour vérifier le chiffre, choisissez Agrandir la zone. La colonne belge conserve son propre délai.",
    fix: "Si le libellé manque ou se répète, fiez-vous au numéro de page physique. En aperçu seul, vérifiez l’extrait et demandez au contributeur de contrôler l’image.",
  },
  {
    id: "mixed-pdf",
    role: "contributor",
    title: "Contrôler un PDF qui mêle texte et scan",
    first:
      "Avec la règle Toutes les versions avec OCR, importez le PDF dans Documents. Choisissez Vérifier le texte. Sous Texte extrait, contrôlez l’en-tête sélectionnable du PDF.",
    second:
      "Choisissez Suivant. Comparez le délai sous Texte reconnu avec la Zone d’origine. Même si le scanner a découpé la page en bandes, vérifiez que le nombre et l’unité sont complets. Après relecture, choisissez Valider la version et confirmez.",
    caption: "Le passage 2 du PDF Relevé Atlas reprend les 15 minutes du scan.",
    result:
      "Après indexation, cochez Relevé Atlas et choisissez Interroger la sélection. La citation du délai ouvre la ligne du scan sur la première page.",
    fix: "Si seul l’en-tête apparaît, vérifiez que l’OCR est activé. Si la version est déjà publiée, utilisez Remplacer le fichier pour relire le PDF. Pour des images très petites ou espacées, demandez un export en une seule image par page.",
  },
  {
    id: "layer-review",
    role: "contributor",
    title: "Contrôler une couche de texte invisible",
    first:
      "Dans Documents, ouvrez Vérifier le texte pour Atlas 2026. Dans Passages à vérifier, choisissez Page 4 · Passage 4.",
    second:
      "Comparez la Zone d’origine avec le Texte reconnu. Dans cet exemple, rétablissez l’espace dans « Support 24 h », choisissez Espacement ou unité puis cliquez sur Enregistrer la correction.",
    caption:
      "La lecture locale du scan remplace le texte invisible du PDF. Vérifiez le nombre et l’unité.",
    result:
      "La mention Texte corrigé apparaît. Vérifiez les autres passages, puis cliquez sur Valider la version et confirmez. Les autres pages ne sont pas relues par l’OCR.",
    fix: "Si le chiffre reste ambigu, refusez la version et demandez un original plus net. Une page signalée exige une vérification même avec un score élevé.",
  },
  {
    id: "layer-source",
    role: "member",
    title: "Retrouver un délai sur une page tournée",
    first:
      "Dans Documents, cochez Atlas 2026 et cliquez sur Interroger la sélection. Demandez « Quel délai pour P1 ? ».",
    second:
      "Ouvrez la citation [1]. Comparez la page, le passage et la zone encadrée. Utilisez Agrandir la zone au besoin.",
    caption: "Sur la page 2, le scan redressé montre « P1 sous 15 minutes ».",
    result:
      "La citation affiche la zone dans le sens de lecture. Le fichier téléchargé conserve son orientation d’origine.",
    fix: "Si la réponse manque, vérifiez l’état de publication et le périmètre. Une version en attente de relecture reste hors de l’Assistant.",
  },
  {
    id: "file-formats",
    role: "contributor",
    title: "Préparer un fichier pour l’import",
    first:
      "Dans Documents, choisissez Importer et l’audience. Ouvrez Formats acceptés pour vérifier l’extension et la limite de taille.",
    second:
      "Pour un tableur, indiquez les en-têtes dans la première ligne et le libellé de chaque ligne dans la première colonne. Supprimez les données confidentielles, même masquées, puis recalculez les formules. Choisissez Sélectionner les fichiers, puis Importer.",
    caption: "Formats acceptés et précautions avant l’import d’un classeur",
    result:
      "Les passages sont accessibles dès que le fichier est prêt. L’import conserve la valeur enregistrée de chaque cellule. Le code est lu en texte. Les pièces jointes et les liens ne sont pas suivis.",
    fix: "En cas de refus, exportez le fichier sans macros ni mot de passe au format DOCX, XLSX, PPTX ou OpenDocument. Pour les fichiers CSV, gardez le même nombre de colonnes à chaque ligne. Enregistrez le texte en UTF-8, ou en UTF-16 ou UTF-32 avec marque d’ordre des octets.",
  },
  {
    id: "format-coverage",
    role: "contributor",
    title: "Vérifier la lecture d’un format",
    first:
      "Dans Documents, choisissez Importer. Ouvrez Formats acceptés puis Vérifier un format.",
    second:
      "Dans Extension du fichier, choisissez XLSX. Comparez Contenu lu, Éléments exclus et Repère de citation.",
    caption:
      "La fiche XLSX indique les cellules lisibles et les plafonds pour chaque mode d’envoi.",
    result:
      "Vous pouvez contrôler ces conditions avant de sélectionner un fichier. Pour un scan, vérifiez aussi les langues de reconnaissance et le nombre de pages autorisé.",
    fix: "Si le lecteur manque, exportez le contenu dans un autre format proposé. Pour un fichier à macros, créez une copie sans macros. Renommer l’extension ne suffit pas.",
  },
  {
    id: "preview-policy",
    role: "contributor",
    title: "Publier un fichier sans partager l’original",
    first:
      "Dans Documents, choisissez Importer, précisez l’Audience et sélectionnez votre fichier. Un classeur peut contenir des feuilles masquées ou des commentaires.",
    second:
      "Cochez Aperçu seul, puis choisissez Importer. Dans la source d’une réponse, vérifiez l’extrait, la version et le repère.",
    caption:
      "L’aperçu seul permet de vérifier un tarif dans la feuille sans télécharger le classeur.",
    result:
      "Le serveur conserve l’original pour l’indexation et la revue OCR. Les lecteurs voient le texte extrait sans image du fichier ni lien de téléchargement. Les remplacements et restaurations gardent cette restriction.",
    fix: "L’aperçu ne retire pas les données sensibles présentes dans le texte visible. Pour partager un original par la suite, créez un document distinct à partir d’une copie expurgée et vérifiée.",
  },
  {
    id: "sheet-issues",
    role: "contributor",
    title: "Repérer les cellules à corriger",
    first:
      "Dans Documents, ouvrez Catalogue Atlas, puis choisissez Traitement.",
    second:
      "Dépliez Cellules sans valeur exploitable. Repérez la feuille, l’adresse et la cause pour chaque exemple.",
    caption:
      "F12 n’a aucun résultat enregistré dans les deux feuilles visibles.",
    result:
      "La recherche conserve les valeurs lisibles. Le diagnostic donne les totaux et jusqu’à 20 adresses. Une erreur de cellule désigne une erreur enregistrée par le tableur.",
    fix: "Ouvrez une copie fiable du classeur, corrigez les erreurs et vérifiez les résultats. Enregistrez les valeurs dans le fichier, puis choisissez Remplacer le fichier dans Documents. Si le classeur reste illisible, exportez les données vérifiées en CSV.",
  },
  {
    id: "sheet-source",
    role: "member",
    title: "Retrouver un prix dans le bon exercice",
    first:
      "Choisissez un périmètre qui contient Catalogue Atlas. Demandez « Quel est le tarif Pro 2026 ? ».",
    second:
      "Choisissez Consulter la source 1. Vérifiez le nom de la feuille, l’offre et le libellé de la colonne.",
    caption: "La cellule D12 de Tarifs 2026 donne 149 € HT pour l’offre Pro.",
    result:
      "L’extrait indique le prix enregistré, sa devise et la mention fiscale. Les formules ne sont jamais recalculées.",
    fix: "Si le montant manque, ajoutez le nom de l’offre et l’année. Le mot tarif peut aussi retrouver une colonne Price. Vérifiez la ligne citée. Si la date ou l’unité manque, demandez l’original au contributeur. Le montant peut être ancien.",
  },
  {
    id: "sheet-row",
    role: "member",
    title: "Contrôler la ligne du tarif",
    first: "Dans la source, choisissez Voir la ligne.",
    second:
      "Sur la ligne 12, comparez le montant surligné à l’offre, à la date et à la durée du contrat.",
    caption:
      "La plage A12:E12 montre la date du 1er janvier 2026 en B12 et le montant en D12.",
    result:
      "Les flèches de pagination permettent de lire les longues lignes. Revenir à la cellule réaffiche l’extrait cité.",
    fix: "Une adresse peut manquer si la cellule est vide, masquée ou sans valeur enregistrée. Si la source a changé, reposez la question.",
  },
  {
    id: "numbers-row",
    role: "member",
    title: "Distinguer deux tableaux dans Numbers",
    first:
      "Dans le périmètre du fichier Tarifs Atlas · Numbers, demandez « Quel est le tarif Pro France 2026 ? ».",
    second:
      "Choisissez Consulter la source 1. Vérifiez le nom France entre Tarifs 2026 et la cellule D12. Ouvrez Voir la ligne.",
    caption:
      "Dans le tableau France, le prix de 149 € en D12 correspond à une durée de 12 mois.",
    result:
      "Seules les cellules visibles de la ligne 12 du tableau France s’affichent. Dans cette même feuille, Belgique possède aussi une cellule D12.",
    fix: "Si le nom du tableau manque ou diffère, précisez-le dans la question. En cas de refus du fichier, demandez un export des seules valeurs à partager, sans colonnes masquées.",
  },
  {
    id: "xlsb-row",
    role: "member",
    title: "Vérifier un montant dans un fichier XLSB",
    first:
      "Dans le périmètre du fichier Tarifs Atlas · XLSB, posez la question « Quel est le tarif Pro 2026 ? ».",
    second:
      "Choisissez Consulter la source 1, puis Voir la ligne. Comparez le montant de D12 à la date de B12 dans Tarifs 2026.",
    caption:
      "Le tarif Pro de 149 € HT figure en D12. La colonne C masquée est absente.",
    result:
      "La ligne contient uniquement les valeurs enregistrées et lisibles de cette feuille. Le service ne recalcule pas les formules.",
    fix: "En cas d’écart, demandez au contributeur de vérifier la valeur enregistrée dans sa copie de confiance, puis de remplacer le fichier. Si le classeur est chiffré ou contient des macros, demandez un export XLSX limité aux valeurs que vous pouvez partager.",
  },
  {
    id: "cell-source",
    role: "member",
    title: "Vérifier la cellule citée",
    first:
      "Dans Documents, cochez le classeur Astreinte et choisissez Interroger la sélection. Demandez le délai de réponse pour un incident P1.",
    second:
      "Ouvrez la référence [1]. Contrôlez le nom de la feuille, l’adresse, la ligne et l’en-tête avant de reprendre la valeur.",
    caption:
      "Feuille Atlas, cellule C7, délai de 15 minutes pour un incident P1",
    result:
      "La cellule citée apparaît sur fond coloré. Télécharger le fichier ouvre le classeur d’origine. Un ancien outil peut afficher les passages en texte seul. Pour contrôler le fichier Excel, utilisez le lien dans la source.",
    fix: "Si l’en-tête manque ou si le classeur a changé, vérifiez la version et l’adresse dans le fichier téléchargé. Demandez au contributeur un export recalculé en cas de doute.",
  },
  {
    id: "excel-rate",
    role: "member",
    title: "Vérifier un taux dans un classeur Excel",
    first:
      "Dans Documents, cochez le classeur Tarifs puis choisissez Interroger la sélection. Saisissez « Quel taux pour l’incident P1 ? » et envoyez la question.",
    second:
      "Ouvrez [1]. Contrôlez la feuille Atlas et la cellule B2 à l’intersection de la ligne Incident P1 et de la colonne Taux.",
    caption: "La cellule B2 indique 15 % dans le classeur XLS.",
    result:
      "Les classeurs XLS et XLSX conservent les taux usuels, les dates au format année-mois-jour et les codes à zéros initiaux. Les formules utilisent le dernier résultat enregistré.",
    fix: "Utilisez Télécharger le fichier pour vérifier un format inhabituel. Pour corriger une ancienne extraction, demandez au contributeur d’enregistrer un classeur recalculé et de remplacer la version.",
  },
  {
    id: "word-section",
    role: "member",
    title: "Distinguer deux sections portant le même titre",
    first:
      "Dans Documents, cochez Support · DOCX. Choisissez Interroger la sélection et demandez « Quel délai pour le support P1 France ? ».",
    second:
      "Choisissez Consulter la source 1, puis Voir la section. Lisez le chemin Atlas France › Escalade et le paragraphe surligné.",
    caption:
      "Le passage cité indique 15 minutes dans la section française. La section belge porte le même nom.",
    result:
      "La section montre les paragraphes voisins de la même version. Utilisez Revenir à l’extrait pour retrouver la citation seule.",
    fix: "Si le chemin manque dans un ancien document, demandez une nouvelle lecture au contributeur. Si la source ne s’ouvre plus, actualisez la conversation avant de réessayer.",
  },
  {
    id: "writer-notes",
    role: "member",
    title: "Retrouver une note dans un fichier Writer",
    first:
      "Dans Documents, cochez Support · ODT. Choisissez Interroger la sélection et demandez « Quel délai pour le support P1 France ? ».",
    second:
      "Ouvrez Consulter la source 1 puis Voir la section. Repérez la Note de bas de page après le délai.",
    caption:
      "INC-0427 est la référence de la note. La Note de fin précise la durée de conservation.",
    result:
      "Les notes appelées sont identifiées près de leur paragraphe. Une cellule citée s’ouvre avec Voir la ligne.",
    fix: "Si l’information est dans une image ou un champ dynamique, demandez au contributeur une copie PDF vérifiée.",
  },
  {
    id: "rtf-section",
    role: "member",
    title: "Contrôler un délai et sa note dans un fichier RTF",
    first:
      "Dans Documents, cochez Support · RTF et choisissez Interroger la sélection. Demandez « Quel délai pour le support P1 France ? ».",
    second:
      "Choisissez Consulter la source 1, puis Voir la section. Contrôlez le paragraphe surligné et la note INC-0427 sous Atlas France › Escalade.",
    caption:
      "La section française indique 15 minutes. La note de fin précise la durée de conservation.",
    result:
      "Choisissez Revenir à l’extrait pour vérifier la version du fichier.",
    fix: "En cas de doute entre deux délais, vérifiez le parent du titre Escalade. Si l’ancien document est indisponible, demandez une relecture au contributeur.",
  },
  {
    id: "doc-section",
    role: "member",
    title: "Vérifier une procédure Word 97–2003",
    first:
      "Dans Documents, cochez Support · DOC et choisissez Interroger la sélection. Demandez « Quel délai pour le support P1 France ? ».",
    second:
      "Choisissez Consulter la source 1, puis Voir la section. Contrôlez le paragraphe surligné et la note INC-0427 sous Atlas France › Escalade.",
    caption:
      "La section française indique 15 minutes. La note de fin précise la durée de conservation.",
    result:
      "Choisissez Revenir à l’extrait pour vérifier la version du fichier.",
    fix: "Si le délai correspond à une autre région, précisez le pays dans la question. Si le DOC est refusé, demandez un export DOCX expurgé, sans macros.",
  },
  {
    id: "pages-section",
    role: "member",
    title: "Vérifier une procédure Pages",
    first:
      "Dans Documents, cochez Support · PAGES et choisissez Interroger la sélection. Demandez « Quel délai pour le support P1 France ? ».",
    second:
      "Choisissez Consulter la source 1, puis Voir la section. Contrôlez le paragraphe surligné et la note INC-0427 sous Atlas France › Escalade.",
    caption:
      "La section française indique 15 minutes. La deuxième note précise la durée de conservation.",
    result:
      "Choisissez Revenir à l’extrait pour vérifier la version du fichier.",
    fix: "Si un autre délai apparaît, précisez le pays dans la question. Si le fichier est refusé, résolvez les révisions et enregistrez le document Pages dans un seul fichier.",
  },
  {
    id: "slide-source",
    role: "member",
    title: "Vérifier une diapositive",
    first:
      "Dans Documents, cochez la présentation Consignes, choisissez Interroger la sélection et demandez le délai pour un incident P1.",
    second:
      "Ouvrez la référence [1]. Comparez le texte et le numéro avec la présentation originale.",
    caption:
      "Diapositive 2 de Consignes et passage sur le délai de prise en charge",
    result:
      "Le numéro suit l’ordre de la présentation. Les notes du présentateur sont exclues. Pour le code et les journaux, le repère indique les lignes du fichier.",
    fix: "Vérifiez que le texte est visible sur la diapositive. Les images seules et les notes n’apportent pas de preuve textuelle dans une présentation.",
  },
  {
    id: "slide-key",
    role: "member",
    title: "Vérifier un montant dans Keynote",
    first:
      "Dans Documents, cochez Atlas · KEY et choisissez Interroger la sélection. Demandez « Quel est le tarif Pro France 2026 ? ».",
    second:
      "Choisissez Consulter la source 1, puis Voir la ligne. Comparez le nom de l’offre et la durée avec la cellule encadrée.",
    caption:
      "La diapositive 2 contient le tableau du bloc 2. Pour Pro France, B2 indique 149 € HT et C2 précise 12 mois.",
    result:
      "Une diapositive ignorée garde son numéro. Ses prix et les notes du présentateur ne participent pas à la réponse. Aperçu seul empêche le téléchargement de l’original.",
    fix: "Si le prix figure dans une image ou une note, demandez au contributeur une copie avec le prix en texte visible. Pour les anciennes présentations, enregistrez une copie récente en un seul fichier.",
  },
  {
    id: "slide-ppt",
    role: "contributor",
    title: "Partager une présentation PowerPoint 97–2003",
    first:
      "Dans Documents, choisissez Importer, sélectionnez l’audience et ajoutez le fichier PPT. Vérifiez que le tableau visible contient bien les prix à partager.",
    second:
      "Si les anciennes éditions ou les notes sont privées, cochez Aperçu seul avant de choisir Importer.",
    caption:
      "Avec Aperçu seul, les lecteurs peuvent consulter les passages sans télécharger le fichier PowerPoint.",
    result:
      "Une fois la présentation prête, ouvrez la diapositive citée pour contrôler le montant. Les notes et les diapositives masquées restent hors de la recherche.",
    fix: "Si la grille est irrégulière ou le fichier protégé, préparez une copie PPTX sans mot de passe, vérifiez les cellules et importez-la.",
  },
  {
    id: "slide-capture-source",
    role: "member",
    title: "Lire un délai dans une capture PowerPoint",
    first:
      "Dans Documents, cochez Atlas · PPTX, choisissez Interroger la sélection et demandez « Quel délai pour P1 ? ».",
    second:
      "Dans la réponse, choisissez Consulter la source 1. Repérez Diapositive 1 · Bloc 2 et comparez la ligne encadrée avec le passage.",
    caption:
      "Le bloc 2 est la capture placée sous le titre Atlas. Le délai affiché est de 15 minutes.",
    result:
      "Agrandir la zone permet de contrôler les chiffres. Le repère désigne la diapositive physique, même si d’autres sont masquées.",
    fix: "En aperçu seul, le texte publié reste lisible sans la zone. Si un chiffre semble faux, indiquez au contributeur le nom du fichier, la version, la diapositive et le bloc.",
  },
  {
    id: "odp-capture-source",
    role: "member",
    title: "Vérifier un délai dans une image Impress",
    first:
      "Dans Documents, cochez Atlas · ODP, puis choisissez Interroger la sélection. Demandez « Quel délai pour P1 ? ».",
    second:
      "Choisissez Consulter la source 1. Sous Diapositive 1 · Bloc 2, comparez le délai cité avec la ligne encadrée.",
    caption:
      "La zone du bloc 2 montre les 15 minutes. Les parties rognées ou recouvertes ne figurent pas dans cet aperçu.",
    result:
      "Choisissez Agrandir la zone pour contrôler les chiffres. Le numéro de diapositive reste celui du fichier, même si certaines sont masquées.",
    fix: "Si seule la transcription est disponible, vérifiez auprès du contributeur si le document est en aperçu seul. Indiquez la version, la diapositive et le bloc pour signaler un écart.",
  },
  {
    id: "ppt-capture-source",
    role: "member",
    title: "Vérifier une capture dans un fichier PowerPoint 97–2003",
    first:
      "Dans Documents, cochez Atlas · PPT, puis choisissez Interroger la sélection. Demandez « Quel délai pour P1 ? ».",
    second:
      "Choisissez Consulter la source 1. Vérifiez le délai sur l’image au repère Diapositive 1 · Bloc 2.",
    caption:
      "La ligne encadrée indique 15 minutes. Les autres chiffres cachés par le recadrage et le rectangle blanc restent invisibles.",
    result:
      "Choisissez Agrandir la zone pour contrôler les chiffres. Le numéro de diapositive reste celui du fichier, même si certaines sont masquées.",
    fix: "Si seule la transcription est disponible, vérifiez auprès du contributeur si le document est en aperçu seul. Indiquez la version, la diapositive et le bloc pour signaler un écart.",
  },
  {
    id: "key-capture-source",
    role: "member",
    title: "Vérifier le délai cité dans une image Keynote",
    first:
      "Dans Documents, cochez Atlas · KEY, puis choisissez Interroger la sélection. Demandez « Quel délai pour P1 ? ».",
    second:
      "Choisissez Consulter la source 1. Vérifiez le délai sur l’image au repère Diapositive 1 · Bloc 2.",
    caption:
      "La capture affiche 15 minutes. L’aperçu respecte le cache blanc placé sur la droite de l’image.",
    result:
      "Choisissez Agrandir la zone pour contrôler les chiffres. Le numéro de diapositive reste celui du fichier, même si certaines sont masquées.",
    fix: "Si seule la transcription est disponible, vérifiez auprès du contributeur si le document est en aperçu seul. Indiquez la version, la diapositive et le bloc pour signaler un écart.",
  },
  {
    id: "docx-capture-source",
    role: "member",
    title: "Vérifier une illustration citée dans Word",
    first:
      "Dans Documents, cochez Atlas · DOCX, choisissez Interroger la sélection et demandez « Quel délai pour P1 ? ».",
    second:
      "Choisissez Consulter la source 1. Sous Support Atlas, repérez Illustration 1 · Partie 2.",
    caption:
      "La ligne « P1 sous 15 minutes » correspond à la zone visible de la capture. La partie 2 vient après le titre et l’introduction.",
    result:
      "Vérifiez les chiffres avec Agrandir la zone. La position suit l’ordre du contenu et peut différer du numéro de page imprimé.",
    fix: "Si l’image est absente, l’aperçu seul peut limiter la source au texte. Signalez au contributeur la version, la section et le numéro d’illustration.",
  },
  {
    id: "odt-capture-source",
    role: "member",
    title: "Vérifier une illustration citée dans Writer",
    first:
      "Dans Documents, cochez Atlas · ODT, choisissez Interroger la sélection et demandez « Quel délai pour P1 ? ».",
    second:
      "Choisissez Consulter la source 1. Sous Support Atlas, repérez Illustration 1 · Partie 2.",
    caption:
      "La ligne « P1 sous 15 minutes » correspond à la zone visible de la capture. La partie 2 vient après le titre et l’introduction.",
    result:
      "Vérifiez les chiffres avec Agrandir la zone. La position suit l’ordre du contenu et peut différer du numéro de page imprimé.",
    fix: "Si l’image est absente, l’aperçu seul peut limiter la source au texte. Signalez au contributeur la version, la section et le numéro d’illustration.",
  },
  {
    id: "rtf-capture-source",
    role: "member",
    title: "Vérifier une capture dans un document RTF",
    first:
      "Dans Documents, sélectionnez Atlas · RTF, choisissez Interroger la sélection et demandez « Quel délai pour P1 ? ».",
    second:
      "Choisissez Consulter la source 1. Cherchez Illustration 1 · Partie 2 dans la section Support Atlas.",
    caption:
      "L’image montre le délai de 15 minutes dans la zone conservée par l’auteur.",
    result:
      "Pour lire les chiffres, choisissez Agrandir la zone. La partie indique l’ordre de lecture dans le document.",
    fix: "Si vous ne voyez que le texte, demandez au contributeur si le fichier a été publié en aperçu seul. Précisez la version et le numéro de l’illustration.",
  },
  {
    id: "doc-capture-source",
    role: "member",
    title: "Vérifier une capture dans un document DOC",
    first:
      "Dans Documents, sélectionnez Atlas · DOC, choisissez Interroger la sélection et demandez « Quel délai pour P1 ? ».",
    second:
      "Choisissez Consulter la source 1. Cherchez Illustration 1 · Partie 2 dans la section Support Atlas.",
    caption:
      "L’image montre le délai de 15 minutes dans la zone conservée par l’auteur.",
    result:
      "Pour lire les chiffres, choisissez Agrandir la zone. La partie indique l’ordre de lecture dans le document.",
    fix: "Si vous ne voyez que le texte, demandez au contributeur si le fichier a été publié en aperçu seul. Précisez la version et le numéro de l’illustration.",
  },
  {
    id: "pages-capture-source",
    role: "member",
    title: "Vérifier une capture dans un document Pages",
    first:
      "Dans Documents, sélectionnez Atlas · PAGES, choisissez Interroger la sélection et demandez « Quel délai pour P1 ? ».",
    second:
      "Choisissez Consulter la source 1. Sous Support Atlas, repérez Illustration 1 · Partie 2.",
    caption:
      "L’image montre le délai de 15 minutes dans la zone conservée par l’auteur.",
    result:
      "Pour lire les chiffres, choisissez Agrandir la zone. La partie indique l’ordre de lecture dans le document.",
    fix: "Si vous ne voyez que le texte, demandez au contributeur si le fichier a été publié en aperçu seul. Précisez la version et le numéro de l’illustration.",
  },
  {
    id: "slide-table",
    role: "member",
    title: "Contrôler le tableau cité dans une présentation",
    first:
      "Dans Documents, cochez Atlas · PPTX, puis choisissez Interroger la sélection. Demandez « Quel est le tarif Pro France 2026 ? ».",
    second:
      "Ouvrez Consulter la source 1 puis Voir la ligne. Vérifiez le numéro de diapositive, le bloc et la cellule B2.",
    caption:
      "Diapositive 3, bloc 3. La ligne Pro France affiche 149 € HT pour 12 mois.",
    result:
      "Vous voyez les valeurs du même tableau PPTX, PPT ou ODP. Une diapositive masquée conserve sa place dans la numérotation.",
    fix: "Si le montant diffère, vérifiez l’offre et le numéro du bloc. Plusieurs tableaux peuvent avoir une cellule B2.",
  },
  {
    id: "slide-recovery",
    role: "contributor",
    title: "Relire une présentation retirée",
    first:
      "Si la fiche signale un ancien aperçu PPTX ou ODP, ouvrez Versions. Vérifiez que vous êtes autorisé à republier le contenu de cette version.",
    second:
      "Sélectionnez Relire l’original sur la version concernée. Vérifiez le titre et confirmez avec Relire l’original.",
    caption:
      "La relecture crée une version avec les contrôles de visibilité mis à jour.",
    result:
      "Dans Traitement, suivez la nouvelle version. Interrogez-la une fois publiée pour obtenir de nouvelles citations. Les anciennes restent indisponibles.",
    fix: "Sans commande de relecture, remplacez le fichier par une copie vérifiée. Pour une pièce jointe, l’auteur doit rouvrir l’article, vérifier la pièce ou la renvoyer puis republier.",
  },
  {
    id: "topic-source",
    role: "member",
    title: "Vérifier les étapes d’une procédure DITA",
    first:
      "Dans Documents, cochez le sujet Atlas puis choisissez Interroger la sélection. Demandez le délai pour un incident P1.",
    second:
      "Choisissez Consulter la source 1 puis Voir la section. Vérifiez le sujet atlas, la première étape et la ligne 5.",
    caption:
      "La première étape indique le délai de 15 minutes après la consigne « Call Support. ».",
    result:
      "Choisissez Revenir à l’extrait pour vérifier la version. Les consignes et le code de l’étape suivante restent séparés.",
    fix: "Si une étape manque, vérifiez l’original. Demandez au contributeur d’importer séparément les sujets référencés avec leur audience.",
  },
  {
    id: "book-source",
    role: "member",
    title: "Retrouver un passage dans un manuel numérique",
    first:
      "Dans Documents, sélectionnez Guide, le livre EPUB, puis Interroger la sélection. Posez la question sur le délai d’un incident P1.",
    second:
      "Choisissez Consulter la source 1. Vérifiez le titre Guide, le chapitre 1 et l’intertitre Atlas.",
    caption: "Le paragraphe du bloc 2 sous Atlas donne le délai de 15 minutes.",
    result:
      "Les chapitres suivent l’ordre de lecture du livre. Une page XHTML peut aussi être importée séparément.",
    fix: "En cas d’erreur, demandez une copie autorisée sans chiffrement avec des chapitres XHTML. Les pages uniquement illustrées demandent un import d’images ou un PDF.",
  },
  {
    id: "mail-review",
    role: "contributor",
    title: "Vérifier un courriel incomplet",
    first:
      "Dans Documents, choisissez Vérifier le texte à côté du courriel à vérifier. Utilisez Suivant pour examiner les passages et leur message d’origine.",
    second:
      "Ouvrez Pièces écartées. Contrôlez le numéro et le motif. Si la pièce manquante peut changer le sens du message, choisissez Refuser et confirmez. Sinon, après relecture, choisissez Valider la version et confirmez.",
    caption:
      "Le message Atlas reste en attente. La première pièce est illisible.",
    result:
      "Seule une validation explicite permet d’indexer les passages lisibles. Chaque source concernée conserve la liste des pièces écartées.",
    fix: "Demandez au contributeur un original corrigé. Si le message contient des données à masquer, expurgez-le avant le dépôt ou choisissez Aperçu seul.",
  },
  {
    id: "mailbox-source",
    role: "member",
    title: "Vérifier le numéro du message dans une boîte MBOX",
    first:
      "Dans Documents, cochez Support · MBOX. Choisissez Interroger la sélection et demandez « Quel délai pour le support P1 France ? ».",
    second:
      "Choisissez Consulter la source 1 puis Voir la section. Repérez Message 2 et Pièce jointe 2 avant de lire Délais.txt.",
    caption:
      "La pièce du deuxième message indique 15 minutes pour la France et le ticket INC-0427. Le premier message concerne la Suisse.",
    result:
      "Le numéro du message suit l’ordre du fichier, même quand les objets, les auteurs et les dates sont identiques. Vérifiez aussi le numéro de la pièce.",
    fix: "Si la boîte est refusée, demandez un export MBOX avec séparateurs From ou des fichiers EML séparés. Si les destinataires autorisés diffèrent, publiez les courriels séparément après vérification des pièces.",
  },
  {
    id: "mail-attachment",
    role: "member",
    title: "Identifier la bonne pièce jointe d’un courriel",
    first:
      "Dans Documents, cochez Support · EML. Choisissez Interroger la sélection et demandez « Quel délai pour le support P1 France ? ».",
    second:
      "Choisissez Consulter la source 1 puis Voir la section. Vérifiez le message, le nom Délais.txt et le numéro de la pièce jointe.",
    caption:
      "La pièce jointe 2 affiche 15 minutes pour la France et le ticket INC-0427. Le message indique aussi son auteur déclaré et sa date.",
    result:
      "Les pièces lisibles sont consultables séparément. Deux fichiers peuvent porter le même nom. Le premier concerne la Belgique. Vérifiez le numéro de la pièce et le ticket avant de reprendre le délai. L’auteur et la date proviennent du courriel et ne prouvent pas son authenticité.",
    fix: "Si Pièces écartées apparaît, ouvrez le détail et demandez une copie lisible. Avant publication, retirez les données privées de l’original, y compris les destinataires cachés, ou choisissez Aperçu seul.",
  },
  {
    id: "outlook-attachment",
    role: "member",
    title: "Retrouver un fichier joint à une note Outlook",
    first:
      "Dans Documents, cochez Support · MSG puis choisissez Interroger la sélection. Demandez « Quel délai pour le support P1 France ? ».",
    second:
      "Choisissez Consulter la source 1 puis Voir la section. Vérifiez le nom Délais.txt, la mention Pièce jointe 2 et le ticket de la ligne 3.",
    caption:
      "La pièce du message Atlas · Permanence indique 15 minutes et le ticket INC-0427. La date d’envoi est affichée en UTC.",
    result:
      "Le numéro de la pièce distingue les fichiers homonymes. Le nom de l’auteur et la date sont déclaratifs. Ils peuvent manquer.",
    fix: "Ouvrez Pièces écartées si la pièce manque. Demandez un export autonome pour une pièce liée, un objet ou un message imbriqué. Avant de publier, vérifiez l’original ou choisissez Aperçu seul.",
  },
  {
    id: "outlook-source",
    role: "member",
    title: "Vérifier le corps d’un message Outlook",
    first:
      "Dans Documents, cochez le message Support puis choisissez Interroger la sélection et demandez le délai pour un incident P1.",
    second:
      "Choisissez Consulter la source 1. Vérifiez la mention Corps du message puis comparez l’objet Atlas · Équipe et le texte cité au message d’origine.",
    caption: "La source Support reprend l’objet du courriel et son corps.",
    result:
      "Le corps a son propre repère. Une pièce jointe lisible affiche un numéro et un nom.",
    fix: "Si une pièce est écartée, demandez une copie lisible. Pour un message uniquement en texte enrichi, exportez son corps en RTF ou en texte. Retirez les éléments confidentiels avant tout import.",
  },
  {
    id: "servicenow",
    title: "Préparer une connexion ServiceNow",
    first:
      "Ouvrez Paramètres, puis Intégrations. Dans Catalogue, lisez les prérequis ServiceNow.",
    second:
      "Sélectionnez Installer. Si la connexion existe déjà, ouvrez Mes connexions puis Gérer.",
    caption: "Catalogue des intégrations et prérequis de ServiceNow",
    result:
      "L’assistant propose l’indexation, la recherche depuis ServiceNow ou les deux. Chaque sens peut être activé séparément.",
    fix: "Si Intégrations est absent, vérifiez l’organisation active et votre rôle de responsable.",
    role: "owner",
  },
  {
    id: "servicenow-setup",
    title: "Configurer les deux sens",
    first:
      "Choisissez Les deux. Saisissez le nom, l’environnement et l’origine HTTPS de l’instance puis sélectionnez Suivant pour enregistrer le brouillon.",
    second:
      "Dans Connecter, copiez la fiche pour l’administrateur. Une fois le paquet installé et l’origine autorisée, renseignez les clients distincts. Testez la lecture, sélectionnez une petite base et le dossier de destination. Choisissez les dossiers consultables et les sources du profil.",
    caption: "Choix des usages et de l’instance de test avant tout échange",
    result:
      "Dans Vérifier et activer, simulez l’impact, testez chaque trajet et activez les usages voulus. Chaque lecteur choisit Associer mon compte. Depuis un incident, ouvrez Corporate RAG, relisez « VPN, erreur 809 », lancez la recherche et ouvrez chaque preuve. Le ticket reste intact.",
    fix: "En cas d’échec, vérifiez le journal et l’association du lecteur. Un test de transport réussi doit encore être confirmé dans le formulaire. Désactiver la connexion coupe les deux sens. Après un inventaire incomplet, vérifiez les droits puis simulez à nouveau. Purger les copies masquées retire uniquement les absences confirmées. Désinstaller et purger efface toutes les copies locales.",
    role: "owner",
  },
  {
    id: "servicenow-answers",
    role: "owner",
    title: "Autoriser les réponses dans le panneau",
    first:
      "Pour la recherche depuis ServiceNow, choisissez les sources et les dossiers. Ouvrez Avancé. Cochez Autoriser les réponses Fast sur demande puis, si nécessaire, Autoriser aussi Auto et Deep Think sans recherche Web.",
    second:
      "Enregistrez, testez puis activez la recherche. Faites confirmer les mêmes modes par l’administrateur ServiceNow. Dans le panneau, relisez la question, choisissez le mode et sélectionnez Répondre avec les sources.",
    caption: "Autorisation distincte des modes avancés pour ce profil",
    result:
      "Rechercher affiche les passages sans génération. Une réponse utilise les preuves accessibles du ticket courant. Annuler interrompt la demande.",
    fix: "Si la commande est absente, vérifiez les deux autorisations et le modèle de l’organisation. En cas de dépassement du délai, recherchez les passages ou utilisez Fast.",
  },
  {
    id: "evaluation-access",
    role: "owner_or_operator",
    title: "Trouver Évaluation RAG et son API",
    first:
      "Sélectionnez l’organisation dont vous êtes responsable. Un opérateur de plateforme peut aussi utiliser cette fonction dans une organisation dont il est membre actif.",
    second:
      "Dans le menu latéral, choisissez Évaluation RAG sous Documents. Sur mobile, ouvrez d’abord le menu en haut à gauche. Dans Évaluation RAG, le lien Guide API donne accès aux dix opérations et à leurs exemples cURL.",
    caption:
      "Le responsable trouve Évaluation RAG dans le menu de l’organisation sélectionnée.",
    result:
      "Vous pouvez créer un jeu, importer un JSON ou consulter vos propres mesures. Seules les publications que vous pouvez lire entrent dans le jeu.",
    fix: "Si l’entrée manque, actualisez la page et vérifiez l’organisation sélectionnée et votre rôle. Une délégation d’administration seule ne donne pas accès à l’évaluation.",
  },
  {
    id: "evaluation-create",
    role: "owner_or_operator",
    title: "Préparer un jeu de référence",
    first:
      "Dans Évaluation RAG, choisissez Nouveau jeu. Saisissez un titre et le Nombre de questions (1 à 500). Choisissez la langue. Le total est réparti entre quatre types. Ajustez les quantités si nécessaire. Une question directe simple demande un fait explicite. Une question complexe multisource pose un seul problème, par exemple « Si la tournée part à 8 h, arrivera-t-elle avant la fermeture du quai ? » Il faut connaître la durée du trajet et l’heure de fermeture. Une question de raisonnement exige de déduire la réponse d’un document. Pour une question sans réponse, les sources ne suffisent pas.",
    second:
      "Sélectionnez Générer le jeu. Une fois la génération terminée, choisissez Consulter les questions. Vérifiez les faits, les valeurs utilisées pour les calculs et leurs unités dans les extraits. Dans les questions, conservez les références métier utiles comme le numéro de livraison et évitez les codes de classement des publications. Pour une question multisource, masquez mentalement chaque extrait à tour de rôle. Les deux doivent être nécessaires. Pour une abstention, recherchez aussi le détail demandé plus loin dans la publication et dans les autres documents. Une fonction peut être nommée avant la personne qui l’exerce. Exporter le JSON permet de conserver ou de corriger les attendus avant de choisir Importer un JSON.",
    caption: "Le compteur affiche 200 / 200 avec 50 questions de chaque type.",
    result:
      "Le jeu privé reprend toutes vos publications lisibles dans Global. La génération et les tests peuvent entraîner des frais. Protégez le fichier exporté comme les documents concernés.",
    fix: "Si le bouton est désactivé, vérifiez la somme des quatre quantités. Avec une seule publication, mettez Questions complexes multisources à zéro et redistribuez ces questions. Un import exige les mêmes publications, titres et empreintes. Avant une grande série, vérifiez le coût sur un petit jeu. Si le quota du fournisseur est épuisé, attendez son rétablissement avant de reprendre. Les nouvelles tentatives sont automatiques et peuvent être facturées. En cas d’échec, vérifiez les publications, les droits et le modèle, puis choisissez Reprendre. Les questions déjà validées sont conservées.",
  },
  {
    id: "evaluation-score",
    role: "owner_or_operator",
    title: "Comparer deux versions du RAG",
    first:
      "Ouvrez Évaluation RAG et choisissez le Jeu de questions. Saisissez un Nom de la mesure et choisissez le Mode de réponse. Cliquez sur Lancer le test. Après chaque changement, répétez ces étapes sur le même jeu, idéalement avec le même mode.",
    second:
      "Dans Historique des mesures, choisissez Voir les réponses. Filtrez les échecs par type. Comparez chaque réponse avec ses attendus et les documents cités. Corriger la note recalcule le score. Rétablir la note initiale annule la correction.",
    caption:
      "Le dernier pourcentage est comparé à la mesure précédente, avec un écart en points.",
    result:
      "Le score divise les réponses correctes par le total des questions. Les abstentions justifiées comptent comme réussites. Les erreurs techniques restent au dénominateur. Seule la forme demandée dans la question fait l’objet d’un avis séparé. Contrôlez aussi quelques réussites. Un seuil dépassé impose-t-il réellement une action ? Une autre publication justifie-t-elle la même réponse ? Pour comprendre un échec, vérifiez la précision de la question, puis la publication d’origine, les passages cités et enfin le calcul ou la conclusion. Dans un tableau, vérifiez l’heure et l’unité sur la ligne et dans l’en-tête de colonne. Pour un calcul, contrôlez la durée, la cadence et l’unité du résultat. Un seuil de moins de 10 colis autorise au maximum 9 colis.",
    fix: "Un changement de documents ou de droits peut masquer le jeu ou bloquer la relance. Créez alors un nouveau jeu de référence. Supprimer le jeu supprime aussi ses mesures.",
  },
  {
    id: "evaluation-metrics",
    role: "owner_or_operator",
    title: "Distinguer la recherche, les citations et la réponse",
    first:
      "Dans Évaluation RAG, ouvrez le Jeu de questions puis choisissez Voir les réponses dans Historique des mesures. Dans Répartition par type, gardez Tous les types ou sélectionnez une catégorie. Échecs uniquement filtre la liste sans changer les taux.",
    second:
      "Dans Réponses et preuves, comparez les documents retrouvés dans les cinq premiers passages, les passages au bon emplacement dans le document et les documents cités. Prenons la question « Le vol nord est-il plus rapide que le vol sud ? ». Si la recherche retrouve un seul des deux documents nécessaires, le rappel vaut 50 % et il manque une preuve.",
    caption:
      "Pour la question multisource sélectionnée, les deux passages attendus figurent parmi les cinq premiers résultats et la réponse cite les deux publications.",
    result:
      "La réussite hors erreurs techniques tient compte des corrections et des abstentions justifiées. Les taux de recherche et de citation excluent aussi les questions sans réponse attendue. Un même document compte une fois par question. Pour chaque réponse, comparez les chiffres de « Parmi les 5 premiers passages » aux documents cités et aux références du jeu. Si une autre publication établit le même fait, vérifiez-la avant de choisir Corriger la note. Les preuves mesurées restent inchangées.",
    fix: "Indisponible signifie que la mesure manque ou qu’aucun cas ne s’applique. Relancez un ancien test pour mesurer les cinq premiers passages. Des numéros de ligne seuls ne permettent pas de vérifier la position. En cas d’erreur technique pendant la notation, la réponse reste consultable. Vérifiez le fournisseur avant de relancer le test.",
  },
  {
    id: "probe-create",
    role: "contributor",
    title: "Tester la recherche avec une question témoin",
    first:
      "Dans Documents, choisissez l’audience et ouvrez le titre d’un document publié. Sélectionnez Tester la recherche, puis le Passage attendu. Relisez le texte.",
    second:
      "Vérifiez le Périmètre du contrôle. Avec Choisir les documents, précisez le dossier, ses sous-dossiers ou les documents à retenir. Saisissez une Question témoin puis cliquez sur Enregistrer et tester.",
    caption:
      "Question sur la référence REF-7421 et passage attendu avant enregistrement",
    result:
      "Vous seul voyez ce contrôle. La recherche se relance quand la source change de titre, qu’une version est publiée ou que l’index est reconstruit. Le service d’indexation peut facturer les vérifications. Après un changement de titre, un passage proche peut rester bien classé. Vérifiez que le code demandé figure toujours dans la source avant de vous y fier.",
    fix: "Si la réponse manque, gardez la fenêtre ouverte et recommencez avec la même question, le même passage et le même périmètre. Si le document est exclu, corrigez votre sélection. Vérifiez le droit de contribution et la limite de 50 questions par organisation.",
  },
  {
    id: "probe-published",
    role: "contributor",
    title: "Vérifier la publication après un échec",
    first:
      "Dans Documents, ouvrez le titre puis Traitement. Depuis le Centre d’import, vous pouvez aussi choisir Suivi de l’indexation puis le document. Comparez le numéro suivi et la publication.",
    second:
      "Choisissez Tester la recherche. Vérifiez le numéro de version, le périmètre et le passage avant d’enregistrer votre question.",
    caption:
      "Après l’échec de la v3 de Service Atlas, le contrôle porte sur la v2 publiée",
    result:
      "Seul le texte publié peut être retrouvé. Les restrictions de dossier, de sous-dossiers et de sélection sont conservées. Pour le diagnostic d’une page exclue, consultez la liste des pages du traitement.",
    fix: "Sans publication, suivez l’état du traitement. Attendez la fin de l’indexation, faites valider les pages en attente ou corrigez l’erreur indiquée. Si votre sélection exclut le document, modifiez-la dans Documents puis rouvrez le diagnostic.",
  },
  {
    id: "probe-result",
    role: "contributor",
    title: "Vérifier le rang d’un passage",
    first:
      "Dans Documents, ouvrez le titre de la publication puis Tester la recherche. Sous Mes questions témoins, repérez la question, son périmètre et le repère du passage.",
    second:
      "Si En attente ou Contrôle en cours apparaît, laissez la liste se mettre à jour. Lisez le rang puis choisissez Ouvrir le passage. Vérifiez le repère et la valeur. Dans l’exemple, la section Incidents indique 15 minutes pour REF-7421. Revenez et utilisez Relancer le contrôle ou Supprimer la question.",
    caption: "Le passage attendu apparaît au premier rang pour REF-7421",
    result:
      "Un rang entre 1 et 5 indique que le passage a été retrouvé. Si vous lisez Hors des 5 premiers, vérifiez l’extraction et le vocabulaire. Pour un tableau, précisez le nom de la ligne et celui de la colonne. Pour une procédure, ajoutez le titre de la section. Recopiez les références en gardant les soulignés. VDD_IO et VDD_IO_AUX désignent deux éléments distincts. Une suppression annule les prochaines vérifications.",
    fix: "Si le délai passe de 15 à 30 minutes, ouvrez la nouvelle publication. Vérifiez le délai de 30 minutes, choisissez cet extrait puis enregistrez la question à nouveau. L’ancienne référence reste à vérifier. En cas d’échec, vérifiez l’index avec le responsable et relancez.",
  },
  {
    id: "probe-review",
    role: "contributor",
    title: "Contrôler un passage déplacé ou modifié",
    first:
      "Ouvrez la publication dans Documents puis Tester la recherche. Sous Mes questions témoins, repérez Référence à vérifier et choisissez Vérifier la référence.",
    second:
      "Dans Passage attendu, choisissez le nouvel extrait. Relisez le délai, la version et le périmètre. Si la consigne est correcte, choisissez Enregistrer et tester.",
    caption:
      "Pour REF-7421, la deuxième version indique 30 minutes. Le choix reste à confirmer.",
    result:
      "Un deuxième contrôle conserve votre question et son périmètre. Vérifiez le rang et ouvrez le passage. L’ancien contrôle reste sans rang tant que sa référence manque.",
    fix: "Si le texte manque, annulez et vérifiez les passages publiés. Après une coupure, réessayez dans la même fenêtre. Si une nouvelle version paraît, sélectionnez à nouveau la source.",
  },
  {
    id: "probe-reindex",
    role: "owner",
    title: "Reconstruire l’index et vérifier ses sources",
    first:
      "Dans Paramètres, vérifiez le modèle d’indexation et la connexion de l’organisation. Prévenez les contributeurs que les imports seront suspendus.",
    second:
      "Sélectionnez Réindexer les documents et vérifiez la destination. Confirmez avec Réindexer les documents puis suivez le traitement dans Paramètres.",
    caption:
      "Confirmation de la reconstruction de l’index avec le modèle actif",
    result:
      "L’index actuel répond jusqu’à la bascule. Les anciennes citations des documents publiés restent valides. Après une maintenance du modèle de plateforme, attendez le nouveau rang. Vérifiez vos questions dans Documents, puis Tester la recherche.",
    fix: "Après une interruption, attendez la reprise puis actualisez Paramètres. Vérifiez le rang de la question dans Tester la recherche. Si le traitement échoue, contrôlez les droits, la clé et le modèle. Annuler la réindexation conserve l’ancien index.",
  },
  {
    id: "import-start",
    role: "contributor",
    title: "Importer un dossier avec ses sous-dossiers",
    first:
      "Dans Documents, ouvrez le Centre d’import, puis Nouveau lot. Choisissez l’Audience et le Dossier de destination. Toute l’arborescence reprend cette audience.",
    second:
      "Cliquez sur Choisir un dossier ou déposez-le dans la zone. Vérifiez les chemins, la taille et les limites. Si nécessaire, cochez Aperçu seul pour tout le lot. Ce choix s’applique aussi aux ajouts. Choisissez Préparer le lot, vérifiez les actions par fichier, puis cliquez sur Déposer.",
    caption:
      "Dossier Support, sous-dossier Équipe et audience avant la préparation",
    result:
      "Le centre montre les octets reçus et les fichiers vérifiés. Le dépôt reste privé jusqu’à votre décision. Si votre navigateur ne permet pas de choisir le dossier, préparez un ZIP.",
    fix: "Si la préparation refuse un chemin, retirez les caractères ambigus, les chemins absolus ou les doublons de nom. Limitez l’arborescence à douze niveaux, destination comprise.",
  },
  {
    id: "import-selection",
    role: "contributor",
    title: "Réunir des fichiers et coller une image",
    first:
      "Dans Documents, ouvrez Centre d’import, puis Nouveau lot. Utilisez Sélectionner les fichiers plusieurs fois ou déposez une sélection. Pour ajouter une image, placez le focus dans la Zone de dépôt et collez avec Ctrl + V ou ⌘ + V.",
    second:
      "Vérifiez le nom Capture-1.png, les formats, les tailles et le nombre d’éléments ignorés. Utilisez Retirer de la sélection pour enlever une ligne ou Vider la sélection pour repartir de zéro.",
    caption:
      "Deux fichiers retenus, dont une image collée, et deux fichiers ignorés avant envoi",
    result:
      "Seuls les fichiers retenus sont proposés à la préparation. Les fichiers masqués ou temporaires sont écartés localement. Choisissez l’audience et le dossier avant Préparer le lot.",
    fix: "Si le collage échoue, enregistrez l’image et choisissez le fichier. Si Choisir un dossier manque, créez un ZIP du répertoire et utilisez Choisir une archive dans un lot distinct.",
  },
  {
    id: "import-add",
    role: "contributor",
    title: "Ajouter ou retirer un fichier avant confirmation",
    first:
      "Dans Centre d’import, ouvrez votre lot de fichiers à terminer. Cliquez sur Ajouter des fichiers puis sélectionnez ou collez les éléments supplémentaires.",
    second:
      "Vérifiez la liste et choisissez Ajouter au lot. Pour corriger une ligne en attente, choisissez Retirer du lot et confirmez. Conservez au moins une ligne.",
    caption: "Ajout d’une image au lot, avec un fichier temporaire écarté",
    result:
      "Les ajouts reprennent la destination du lot. Un retrait efface aussi le dépôt privé de cette ligne. Déposez les fichiers manquants et simulez à nouveau avant de confirmer.",
    fix: "Si l’ajout est indisponible, créez un autre lot. Les archives, les anciens lots, les lots terminés et ceux ayant utilisé 500 positions ne peuvent plus recevoir de fichier.",
  },
  {
    id: "import-resume",
    role: "contributor",
    title: "Reprendre un lot après une interruption",
    first:
      "Pendant le dépôt, choisissez Suspendre pour finir les parties en cours. Après une coupure, ouvrez Documents, Centre d’import. Filtrez sur À terminer et ouvrez le lot.",
    second:
      "Cliquez sur Choisir un dossier pour le joindre à nouveau ou sur Sélectionner les fichiers pour les originaux manquants. Vérifiez le nombre restant et cliquez sur Déposer, puis sur Simuler une fois les actions contrôlées.",
    caption:
      "Après la coupure, trois parties du mémo sont enregistrées et le premier fichier est vérifié",
    result:
      "Après vérification du chemin, de la taille et de l’empreinte, le navigateur envoie uniquement les parties manquantes. Les fichiers déjà traités gardent leur version. Dans Rapport, vérifiez le chemin et la version de chaque fichier. Pour distinguer deux homonymes, comparez les dossiers dans l’export JSON. Pour un scan À vérifier, ouvrez Vérifier le texte et comparez la zone avant de valider la version.",
    fix: "Si un fichier a changé, choisissez l’original ou utilisez Annuler les fichiers restants et créez un nouveau lot. Les fichiers restants expirent après 24 h.",
  },
  {
    id: "import-stage",
    role: "contributor",
    title: "Confirmer un dépôt privé",
    first:
      "Depuis Documents, Centre d’import, ouvrez le lot. Comparez Fichiers vérifiés au nombre de fichiers à importer. Un fichier reçu peut encore être retiré avec Effacer le dépôt.",
    second:
      "Vérifiez l’audience, les noms et chaque action. Choisissez Simuler et vérifiez les lignes à créer, à versionner ou à ignorer. Cliquez sur Confirmer l’import.",
    caption: "Trois fichiers reçus dans Support, encore privés avant l’envoi",
    result:
      "Les dossiers sont créés à l’envoi. Vous pouvez fermer la page. Les documents apparaissent après indexation et validation éventuelle.",
    fix: "Si le contrôle échoue, vérifiez le format réel et le quota. Ignorez la ligne en cause pour traiter les autres. Utilisez Annuler les fichiers restants pour libérer le reste du dépôt.",
  },
  {
    id: "import-zip",
    role: "contributor",
    title: "Préparer une archive ZIP",
    first:
      "Dans Documents, ouvrez Centre d’import, Nouveau lot. Vérifiez l’Audience et la destination. Ne mélangez pas les audiences dans une archive.",
    second:
      "Cliquez sur Choisir une archive, sélectionnez une archive et cochez Aperçu seul pour tout le lot pour garder les originaux privés. Choisissez Préparer le lot.",
    caption:
      "L’option choisie pour Support.zip conserve les fichiers de l’archive en aperçu seul.",
    result:
      "Le centre affiche le nom du ZIP et sa taille. Le transfert commence à votre demande.",
    fix: "Vérifiez les deux limites affichées. Fractionnez l’archive si elle dépasse la taille maximale ou si son contenu dépasse le plafond du lot.",
  },
  {
    id: "archive-transfer",
    role: "contributor",
    title: "Transférer et ouvrir un ZIP privé",
    first:
      "Dans Centre d’import, ouvrez le lot que vous avez préparé. Vérifiez le nom et la destination. Si la page a été fermée pendant l’envoi, choisissez à nouveau le même fichier.",
    second:
      "Cliquez sur Déposer et ouvrir. Si le transfert est déjà vérifié, choisissez Ouvrir l’archive. Le serveur lit chaque entrée sans publier de document.",
    caption:
      "Support.zip est prêt pour le transfert. Le lot conserve l’option Aperçu seul.",
    result:
      "Vérifiez chaque chemin, les fichiers écartés et les conflits. Choisissez les actions puis Simuler et Confirmer l’import. Vous pouvez aussi annuler les fichiers restants.",
    fix: "Après une interruption, rouvrez le lot sous le même compte dans les 24 heures. Une annulation interrompt aussi l’ouverture en cours. Si l’accès a changé, vérifiez vos droits avant de reprendre. Retirez liens, chiffrement et chemins ambigus avant de préparer une nouvelle archive. Un ZIP inclus dans un autre reste refusé.",
  },
  {
    id: "archive-paths",
    role: "contributor",
    title: "Contrôler les chemins d’un TAR ou d’un fichier Gzip",
    first:
      "Dans Centre d’import, choisissez Nouveau lot. Déposez un seul TAR, TAR.GZ, TGZ ou GZ. Pour un fichier seul, gardez son extension avant .gz, comme Notice.txt.gz. Vérifiez l’Audience et cliquez sur Préparer le lot.",
    second:
      "Choisissez Déposer et ouvrir. Contrôlez les chemins et les états, en particulier les homonymes dans des dossiers différents. Vérifiez le nombre indiqué sur Simuler.",
    caption:
      "Dans Atlas.tar.gz, seul Échéances.txt est prêt. Note.pdf est refusé et le fichier masqué est ignoré.",
    result:
      "Cliquez sur Simuler puis Confirmer l’import. Après indexation, une citation ouvre le passage du fichier publié. Le nom d’en-tête Gzip est ignoré.",
    fix: "Si le conteneur entier est refusé, recréez une archive avec des fichiers ordinaires sans liens. Utilisez un seul flux Gzip. Pour une erreur sur une ligne, corrigez le fichier indiqué et importez-le dans un autre lot.",
  },
  {
    id: "archive-seven",
    role: "contributor",
    title: "Distinguer deux homonymes dans un 7Z",
    first:
      "Dans Centre d’import, choisissez Nouveau lot puis Choisir une archive. Sélectionnez un fichier 7Z non chiffré, vérifiez l’Audience et cliquez sur Préparer le lot puis Déposer et ouvrir.",
    second:
      "Comparez les chemins complets. Dans Action, choisissez Ignorer pour la copie inutile et conservez Importer pour le fichier voulu. Cliquez sur Simuler.",
    caption:
      "Dans support.7z, le fichier du dossier Copies est ignoré et celui du dossier Équipe donnera une seule publication.",
    result:
      "Vérifiez les créations, les éléments ignorés et les refus. Cliquez sur Confirmer l’import. Une fois le traitement terminé, vérifiez la citation et le rapport du lot.",
    fix: "Si les fichiers partagent un bloc endommagé, recréez l’archive depuis les originaux. Pour un fichier protégé ou en plusieurs volumes, demandez une copie autorisée dans un seul volume sans chiffrement.",
  },
  {
    id: "import-conflicts",
    role: "contributor",
    title: "Résoudre un doublon ou remplacer une version",
    first:
      "Préparez un lot dans le Centre d’import. Dans Suivi du lot, comparez le chemin, le titre et la version existante. Les doublons sont ignorés par défaut.",
    second:
      "Appliquez Tout ignorer, Garder des copies ou Créer des versions aux conflits concernés sur toutes les pages. Pour une exception, choisissez Ignorer, Créer une copie ou Nouvelle version sur la ligne. Cliquez sur Simuler.",
    caption:
      "Nouvelle version d’Agents et copie de contenu identique laissée sur Ignorer",
    result:
      "Une copie garde un document distinct. Un remplacement crée une nouvelle version en gardant la publication actuelle disponible pendant le traitement.",
    fix: "Si le titre ou la version a changé, cliquez sur Actualiser le lot et vérifiez à nouveau la cible. Un titre ambigu ne permet pas de remplacement.",
  },
  {
    id: "import-preview",
    role: "contributor",
    title: "Vérifier la simulation et confirmer une seule fois",
    first:
      "Dans le Centre d’import, ouvrez le lot, vérifiez les conflits et choisissez Simuler. Comparez la destination et le volume aux limites. Repérez les fichiers restants, les refus et les besoins probables d’OCR. La simulation ne fait aucun appel au modèle.",
    second:
      "Relisez chaque action et la version cible. Choisissez Revoir les choix pour modifier une ligne. Cliquez sur Confirmer l’import pour lancer l’indexation. Si tout est ignoré, choisissez Confirmer les exclusions.",
    caption:
      "Deux créations, une nouvelle version d’Agents et un doublon ignoré",
    result:
      "La confirmation met vos choix en file ensemble. La version actuelle reste disponible jusqu’à ce que la nouvelle soit prête.",
    fix: "Si la réponse se perd, cliquez sur Réessayer ou rouvrez le lot. Après dix minutes ou un changement de destination ou de version, actualisez puis simulez à nouveau.",
  },
  {
    id: "import-recovery",
    role: "contributor",
    title: "Retrouver une annulation après une coupure",
    first:
      "Dans Documents, ouvrez le Centre d’import et choisissez un lot avec des fichiers en attente. Cliquez sur Annuler les fichiers restants.",
    second:
      "Choisissez Annuler le reste du lot. Si la réponse manque, gardez la fenêtre ouverte et choisissez à nouveau Annuler le reste du lot.",
    caption:
      "Après l’interruption, le bouton d’annulation permet de retrouver la décision.",
    result:
      "Les fichiers en attente passent dans Ignorés. Les traitements déjà soumis continuent. Une nouvelle tentative de la même annulation ne touche pas les travaux relancés entre-temps.",
    fix: "Si la fenêtre est fermée, rouvrez le lot et vérifiez les lignes avant d’agir. Lors d’un dépôt interrompu, reprenez avec les mêmes fichiers. Pour une relance interrompue, vérifiez l’état avant de demander une nouvelle indexation.",
  },
  {
    id: "import-stop",
    role: "contributor",
    title: "Arrêter les traitements restants",
    first:
      "Dans Documents, Centre d’import, ouvrez votre lot en traitement. Si vous voulez seulement abandonner les dépôts non confirmés, utilisez Annuler les fichiers restants.",
    second:
      "Pour arrêter aussi les indexations du lot que vous avez lancées, choisissez Arrêter les traitements. Vérifiez les conséquences et confirmez avec Arrêter le reste du lot.",
    caption: "Confirmation de l’arrêt des traitements encore en cours",
    result:
      "Les dépôts en attente sont libérés. Les versions arrêtées gardent leur original et occupent toujours du stockage. Les publications et les relectures sont conservées.",
    fix: "Si le traitement est déjà terminé, actualisez le lot. Pour reprendre une version arrêtée, filtrez sur Ignorés et cliquez sur Réessayer à côté de son nom.",
  },
  {
    id: "import-monitor",
    role: "contributor",
    title: "Comprendre et relancer un échec",
    first:
      "Dans Documents, ouvrez le Centre d’import. Choisissez le lot puis le filtre À traiter. Lisez la cause affichée sous chaque nom de fichier.",
    second:
      "Corrigez la cause et cliquez sur Réessayer pour ce fichier. Pour une validation, ouvrez Vérifier le texte. Cliquez sur Actualiser le lot pour relire les états.",
    caption:
      "Seule l’image peut être relancée après réactivation de l’OCR. Le PDF illisible doit être remplacé.",
    result:
      "Seul le fichier choisi repart en traitement. Retirer du suivi efface le lot, sans supprimer les documents. Le suivi est personnel et conservé trente jours.",
    fix: "Si le fichier lui-même est invalide, fournissez une nouvelle version corrigée dans Documents. Un fichier refusé avant envoi exige un nouveau lot.",
  },
  {
    id: "import-report",
    role: "contributor",
    title: "Exporter le rapport d’un lot",
    first:
      "Dans Documents, choisissez Centre d’import et ouvrez votre lot. Tout publié confirme la publication de chaque fichier. Terminé avec erreurs signale un refus ou un échec.",
    second:
      "Choisissez Rapport, filtrez par état et ouvrez Limites appliquées sous un fichier. Comparez Réception et Soumission. Sélectionnez CSV pour un tableur ou JSON pour conserver les chemins d’origine.",
    caption:
      "Le plafond par fichier passe de 64 à 20 Mio entre la réception du PDF et sa soumission. Le motif d’échec reste visible.",
    result:
      "Le rapport couvre toutes les pages du filtre encore accessibles. Il indique les durées, les pages avec texte, les avertissements et les plafonds enregistrés. Les anciennes étapes sans relevé restent absentes. Gardez cette copie dans un espace protégé.",
    fix: "Si le bouton est désactivé, choisissez Tous les états. Un transfert, une expiration ou une perte de droits peut retirer un fichier. Reconnectez-vous avec le compte qui a importé le lot.",
  },
  {
    id: "ingestion",
    role: "contributor",
    title: "Suivre l’indexation d’une équipe",
    first:
      "Dans Documents, ouvrez le Centre d’import, puis Suivi de l’indexation. Choisissez le périmètre et, si nécessaire, un dossier. Cochez Inclure les sous-dossiers pour les ajouter.",
    second:
      "Repérez les états qui demandent votre intervention. Filtrez par titre ou choisissez En retard pour les éléments dont le traitement tarde.",
    caption:
      "Versions récentes accessibles et filtres d’état dans le centre d’import",
    result:
      "Les compteurs portent sur la dernière version de chaque contenu que vous pouvez modifier. Les lots personnels restent privés. Un petit fichier TXT ou Markdown peut devenir disponible pendant la lecture d’un scan.",
    fix: "Si l’attente se prolonge après actualisation, communiquez le numéro de version et l’étape à votre administrateur.",
  },
  {
    id: "ingestion-metrics",
    role: "contributor",
    title: "Comparer les échecs par format",
    first:
      "Dans Documents, ouvrez le Centre d’import puis Suivi de l’indexation. Vérifiez le périmètre, le dossier et le filtre d’état. Choisissez Mesures par format.",
    second:
      "Comparez Échecs et Versions puis ouvrez une ligne, par exemple TXT. Lisez le temps d’attente et le pic mémoire du lecteur. Sur mobile, la taille et la durée sont dans la ligne ouverte.",
    caption: "Mesures de la sélection avec le détail du fichier TXT",
    result:
      "Les totaux couvrent toutes les pages du filtre actif. Sources compte les octets des dernières versions. Les passages et les tokens correspondent aux mesures disponibles. Les calculs repris ne sont pas comptés deux fois.",
    fix: "Un tiret indique une mesure inconnue. Si la liste est vide, vérifiez vos filtres et vos droits de contribution. Utilisez Échap pour revenir à la liste.",
  },
  {
    id: "ingestion-attempt",
    role: "contributor",
    title: "Retrouver un essai pour le support",
    first:
      "Dans Suivi de l’indexation, ouvrez la ligne concernée. Repérez la version et l’étape en échec dans Diagnostic.",
    second:
      "Choisissez Dernier essai et sélectionnez l’Identifiant de suivi. Communiquez cet identifiant au support sans joindre le document ni votre question.",
    caption: "Attente, mémoire du lecteur et identifiant du dernier essai",
    result:
      "L’identifiant change au prochain essai. L’attente exclut le délai programmé des reprises. Le pic mémoire couvre les lectures observées sur cette version.",
    fix: "La commande apparaît une fois le traitement lancé. Pour une ancienne version sans mesure, indiquez le numéro de version et l’étape affichée.",
  },
  {
    id: "diagnostic-resume",
    role: "contributor",
    title: "Reprendre après une panne d’indexation",
    first:
      "Dans Documents, ouvrez le Centre d’import puis Suivi de l’indexation. Sélectionnez la version en échec et cherchez Extraction conservée.",
    second:
      "Après rétablissement du service indiqué, sélectionnez Réessayer. Gardez le même fichier et les mêmes réglages pour réutiliser le texte.",
    caption:
      "Texte disponible pour une reprise après une interruption du calcul des vecteurs",
    result:
      "Rouvrez le diagnostic de la même version. La mention Texte récupéré depuis l’extraction précédente confirme que la lecture du fichier a été évitée. La publication précédente reste visible jusqu’au succès.",
    fix: "Après 24 h ou si les réglages ont changé, le système relit l’original. Si le service reste indisponible, transmettez la version et l’étape à votre responsable.",
  },
  {
    id: "diagnostic-windows",
    role: "contributor",
    title: "Vérifier la reprise du calcul des vecteurs",
    first:
      "Dans Suivi de l’indexation, ouvrez le Diagnostic d’une version interrompue après extraction.",
    second:
      "Dépliez Calcul des vecteurs. Comparez le total prévu aux résultats calculés et conservés avant de choisir Réessayer.",
    caption:
      "Seize entrées sur vingt sont disponibles pour une reprise de la même version",
    result:
      "Après succès, Repris sans nouvel envoi indique les entrées récupérées et Calculés à cette tentative celles qui ont nécessité un nouveau calcul. Texte traité couvre seulement les calculs confirmés de cette tentative.",
    fix: "Si le message indique trop de tentatives, attendez une minute avant de choisir Réessayer. Les questions restent possibles pendant l’import. Une relance recalcule les résultats expirés ou incompatibles. Le nombre de tokens apparaît si le calcul est exact. Un long passage peut compter plusieurs entrées et conserver une seule citation.",
  },
  {
    id: "diagnostic-retry",
    role: "contributor",
    title: "Comprendre et relancer un échec",
    first:
      "Dans Suivi de l’indexation, sélectionnez Échec puis le titre du document. Vérifiez le numéro de version et l’étape signalée en rouge.",
    second:
      "Lisez la cause avant de choisir Réessayer. Réservez cette action aux problèmes corrigés ou temporaires. Pour un PDF illisible, revenez à Documents et remplacez le fichier.",
    caption: "Extraction de l’image bloquée par la désactivation de l’OCR",
    result:
      "Réessayer ne relance que la version sélectionnée. Une édition déjà publiée reste accessible pendant le traitement.",
    fix: "En cas de conflit, actualisez la liste. Une empreinte incorrecte exige un nouveau dépôt du fichier original. Si la publication reste bloquée, transmettez au support l’identifiant du dernier essai et l’heure du problème. Attendez la correction avant de réessayer.",
  },
  {
    id: "diagnostic",
    role: "contributor",
    title: "Vérifier la publication et la qualité d’une version",
    first:
      "Dans Documents, ouvrez les actions d’un document puis choisissez Diagnostic près de la version à examiner.",
    second:
      "Comparez Réception et Publication. Le nom indique qui a validé cette version. Dans Données extraites, comparez les passages, les caractères et les cellules avec le fichier.",
    caption: "Publication de la version 2 et mesures de l’extraction",
    result:
      "Publication indique quand la version est devenue consultable. Après un changement d’audience ou de droits, le nom peut être masqué. Les durées sont en millisecondes. Un tiret signale une mesure absente. Un passage long peut produire plusieurs vecteurs.",
    fix: "Si Publication manque, vérifiez l’état de la version. Les anciennes publications peuvent ne pas être datées. Si l’aperçu contient des caractères illisibles ou des répétitions, vérifiez l’encodage puis remplacez le fichier.",
  },
  {
    id: "diagnostic-pages",
    role: "contributor",
    title: "Repérer les pages manquantes d’un PDF",
    first:
      "Dans Documents, ouvrez le Centre d’import, puis Suivi de l’indexation. Sélectionnez le PDF pour afficher son Diagnostic.",
    second:
      "Choisissez Rapport par page. Comparez Pages analysées au nombre de pages de l’original. Vérifiez le mode de lecture et les pages signalées en premier.",
    caption:
      "La page 4 signale le texte invisible écarté. La page 3 est blanche.",
    result:
      "Une page blanche compte dans la progression sans produire de passage. La confiance affichée vient de l’OCR. Lecture réutilisée identifie une page récupérée après une interruption.",
    fix: "Si une zone est illisible, comparez-la à l’original et remplacez le fichier par une copie nette. Si l’OCR est désactivé, demandez son activation au responsable avant de cliquer sur Réessayer.",
  },
  {
    id: "slide-capture-review",
    role: "contributor",
    title: "Contrôler la transcription d’une capture PowerPoint",
    first:
      "Dans Documents, importez le fichier PPTX. Si l’original contient des notes ou des zones à cacher, choisissez Aperçu seul avant de lancer l’import.",
    second:
      "Si les scans sont à vérifier, choisissez Vérifier le texte. Sur Atlas · PPTX, sélectionnez le passage 2. Comparez Texte reconnu à Zone d’origine. Sur mobile, passez d’un onglet à l’autre.",
    caption:
      "Le passage 2 sur 16 contient le texte de la capture. Le titre reste un passage distinct.",
    result:
      "Corrigez la lecture si nécessaire puis choisissez Valider la version et confirmez. Relire des pages ne propose que les diapositives avec des images à lire.",
    fix: "Si la capture est illisible, relancez sa lecture. Si une transformation empêche de la contrôler, exportez les diapositives utiles en PDF et vérifiez-le avant remplacement.",
  },
  {
    id: "odp-capture-review",
    role: "contributor",
    title: "Relire la partie visible d’une image Impress",
    first:
      "Dans Documents, importez le fichier ODP. Choisissez Aperçu seul si les notes ou les parties masquées du fichier doivent rester privées.",
    second:
      "Si les scans sont à vérifier, choisissez Vérifier le texte pour Atlas · ODP et sélectionnez le passage 2. Comparez Zone d’origine avec Texte reconnu. Utilisez les onglets sur mobile.",
    caption:
      "Le passage 2 sur 16 contient la ligne visible de la capture. Le premier passage contient le titre.",
    result:
      "Au besoin, corrigez le délai, puis choisissez Valider la version et confirmez. Relire des pages propose ici la première diapositive.",
    fix: "En cas de refus, vérifiez que la capture est intégrée. Pour un effet complexe, exportez les diapositives utiles en PDF et vérifiez le résultat avant de le charger.",
  },
  {
    id: "ppt-capture-review",
    role: "contributor",
    title: "Relire une capture intégrée à un fichier PPT",
    first:
      "Dans Documents, importez le fichier PPT. Choisissez Aperçu seul si les notes ou les parties masquées du fichier doivent rester privées.",
    second:
      "Si les scans sont à vérifier, choisissez Vérifier le texte pour Atlas · PPT et sélectionnez le passage 2. Comparez Zone d’origine avec Texte reconnu. Utilisez les onglets sur mobile.",
    caption:
      "Le passage 2 sur 16 contient la ligne visible de la capture. Le premier passage contient le titre.",
    result:
      "Au besoin, corrigez le délai, puis choisissez Valider la version et confirmez. Relire des pages propose ici la première diapositive.",
    fix: "En cas de refus, intégrez la capture au format PNG ou JPEG sans lien vers un fichier externe. Pour une image complexe, exportez les pages utiles en PDF et vérifiez le résultat.",
  },
  {
    id: "key-capture-review",
    role: "contributor",
    title: "Relire une capture intégrée à Keynote",
    first:
      "Dans Documents, importez le fichier KEY. Choisissez Aperçu seul si les notes ou les parties masquées du fichier doivent rester privées.",
    second:
      "Si les scans sont à vérifier, choisissez Vérifier le texte pour Atlas · KEY et sélectionnez le passage 2. Comparez Zone d’origine avec Texte reconnu. Utilisez les onglets sur mobile.",
    caption:
      "Le passage 2 sur 12 contient la ligne visible de la capture. Le premier passage contient le titre.",
    result:
      "Au besoin, corrigez le délai, puis choisissez Valider la version et confirmez. Relire des pages propose ici la première diapositive.",
    fix: "Si le fichier est refusé, intégrez une image PNG ou JPEG sans effet ni retouche. Pour un masque complexe, exportez les pages utiles en PDF et vérifiez le résultat.",
  },
  {
    id: "docx-capture-review",
    role: "contributor",
    title: "Relire une capture intégrée à Word",
    first:
      "Dans Documents, importez le DOCX. Choisissez Aperçu seul si les zones rognées ou les commentaires doivent rester privés.",
    second:
      "Si les scans sont à vérifier, choisissez Vérifier le texte pour Atlas · DOCX, puis le passage 3. Comparez Zone d’origine et Texte reconnu. Utilisez les onglets sur mobile.",
    caption:
      "La partie 2 correspond à l’illustration. Les deux premiers passages appartiennent à la partie 1 et le dernier à la partie 3.",
    result:
      "Si nécessaire, choisissez Relire des illustrations, cochez Partie 2 et lancez la lecture. Comparez les résultats, corrigez le délai, puis choisissez Valider la version et confirmez.",
    fix: "En cas de refus, intégrez un PNG ou JPEG aligné sur le texte, sans rotation, ou vérifiez puis envoyez un PDF.",
  },
  {
    id: "odt-capture-review",
    role: "contributor",
    title: "Relire une capture intégrée à Writer",
    first:
      "Dans Documents, importez le fichier ODT. Choisissez Aperçu seul si les zones rognées ou les commentaires doivent rester privés.",
    second:
      "Si les scans sont à vérifier, choisissez Vérifier le texte pour Atlas · ODT, puis le passage 3. Comparez Zone d’origine et Texte reconnu. Utilisez les onglets sur mobile.",
    caption:
      "La partie 2 correspond à l’illustration. Les deux premiers passages appartiennent à la partie 1 et le dernier à la partie 3.",
    result:
      "Si nécessaire, choisissez Relire des illustrations, cochez Partie 2 et lancez la lecture. Comparez les résultats, corrigez le délai, puis choisissez Valider la version et confirmez.",
    fix: "En cas de refus, intégrez un PNG ou JPEG ancré comme caractère, sans rotation, ou vérifiez puis envoyez un PDF.",
  },
  {
    id: "rtf-capture-review",
    role: "contributor",
    title: "Relire une image dans un fichier RTF",
    first:
      "Dans Documents, importez le RTF. Pour garder privés les commentaires et les marges coupées, choisissez Aperçu seul.",
    second:
      "Avec la validation des scans activée, choisissez Vérifier le texte pour Atlas · RTF. Sélectionnez le passage 3. Sur mobile, ouvrez Zone d’origine.",
    caption:
      "Le passage 3 montre la zone visible de la première illustration dans la partie 2.",
    result:
      "Comparez avec Texte reconnu. Au besoin, choisissez Relire des illustrations, sélectionnez Partie 2 puis lancez la lecture. Vérifiez le résultat avant de valider la version.",
    fix: "Si le fichier est refusé, remplacez les dessins flottants par des images PNG ou JPEG alignées sur le texte, ou envoyez un PDF vérifié.",
  },
  {
    id: "doc-capture-review",
    role: "contributor",
    title: "Relire une image dans un fichier DOC",
    first:
      "Dans Documents, importez le fichier DOC. Choisissez Aperçu seul si les lecteurs ne doivent pas recevoir l’original avec ses anciennes révisions.",
    second:
      "Avec la validation des scans activée, choisissez Vérifier le texte pour Atlas · DOC. Sélectionnez le passage 3. Sur mobile, ouvrez Zone d’origine.",
    caption:
      "Le passage 3 montre la zone visible de la première illustration dans la partie 2.",
    result:
      "Comparez avec Texte reconnu. Au besoin, choisissez Relire des illustrations, sélectionnez Partie 2 puis lancez la lecture. Vérifiez le résultat avant de valider la version.",
    fix: "Si le fichier est refusé, remplacez les dessins flottants par des images PNG ou JPEG alignées sur le texte, ou envoyez un PDF vérifié.",
  },
  {
    id: "pages-capture-review",
    role: "contributor",
    title: "Relire une image dans un fichier Pages",
    first:
      "Dans Documents, importez le fichier Pages. Choisissez Aperçu seul si les lecteurs ne doivent pas recevoir l’original avec ses anciennes révisions.",
    second:
      "Avec la validation des scans activée, choisissez Vérifier le texte pour Atlas · PAGES. Sélectionnez le passage 3. Sur mobile, ouvrez Zone d’origine.",
    caption:
      "Le passage 3 montre la zone visible de la première illustration dans la partie 2.",
    result:
      "Comparez avec Texte reconnu. Au besoin, choisissez Relire des illustrations, sélectionnez Partie 2 puis lancez la lecture. Vérifiez le résultat avant de valider la version.",
    fix: "Si le fichier contient un masque ou des effets, exportez uniquement la zone visible en PNG et insérez-la dans le texte avant de réessayer.",
  },
  {
    id: "heif-review",
    role: "contributor",
    title: "Vérifier une photo HEIC ou HEIF avant publication",
    first:
      "Si les scans nécessitent une validation, importez la photo Atlas · HEIC dans Documents. Cochez Aperçu seul pour garder l’original hors de portée des lecteurs.",
    second:
      "Choisissez Vérifier le texte. Sur mobile, ouvrez Zone d’origine. Comparez l’orientation et le délai avec Texte reconnu dans la transcription.",
    caption: "La photo est redressée. La zone contient « P1 sous 15 minutes ».",
    result:
      "Corrigez les écarts, puis choisissez Valider la version et confirmez. En aperçu seul, le lecteur voit le texte publié sans accès à la photo ni à la zone.",
    fix: "Pour une séquence ou une collection refusée, exportez chaque photo utile en JPEG ou rassemblez-les dans un TIFF multipage.",
  },
  {
    id: "tiff-pages",
    role: "contributor",
    title: "Vérifier toutes les pages d’un TIFF",
    first:
      "Importez Astreinte Atlas au format TIFF. Dans Documents, ouvrez le Centre d’import, Suivi de l’indexation puis le diagnostic du fichier.",
    second:
      "Choisissez Rapport par page. Comparez les trois numéros de page à l’original, y compris les pages blanches. Repérez Rotation de lecture sur la page tournée.",
    caption:
      "La page 2 est blanche. La page 3 contient un délai et son texte a été redressé pour la reconnaissance.",
    result:
      "Une page blanche ne crée aucun passage. Après une coupure, Lecture réutilisée indique les pages déjà traitées. Sur une image PNG, JPG, JPEG, BMP ou WebP, le rapport porte sur une seule page.",
    fix: "Si le nombre de pages ne correspond pas, vérifiez l’état du traitement et la limite de pages. Remplacez un PNG ou WebP animé par une image fixe ou un TIFF multipage. Faites vérifier une page illisible avant toute publication.",
  },
  {
    id: "source-blocks",
    role: "contributor",
    title: "Relier un passage à son bloc source",
    first:
      "Dans Documents, ouvrez le Diagnostic d’une version prête et choisissez Inspecter les blocs.",
    second:
      "Utilisez Bloc suivant pour atteindre la cellule B2. Comparez le texte souligné à la valeur de la cellule et vérifiez le Contexte ajouté.",
    caption:
      "Les 15 minutes en B2 se rapportent à P1 et à la colonne Délai cible",
    result:
      "Le passage garde le libellé de ligne et l’en-tête. Le repère porte sur la valeur seule. Pour un texte long, utilisez Passage suivant. En présence de transformations, dépliez Texte extrait pour comparer.",
    fix: "Une ancienne version sans blocs conserve ses citations. Si le bouton disparaît, vérifiez l’état de la version et votre droit de contribution au dossier.",
  },
  {
    id: "diagnostic-ocr",
    role: "contributor",
    title: "Contrôler la reconnaissance avant publication",
    first:
      "Dans Suivi de l’indexation, choisissez À vérifier, puis ouvrez le scan. Repérez la confiance minimale et le nombre de passages sous le seuil.",
    second:
      "Choisissez Vérifier le texte. Comparez chaque passage à son image et enregistrez les corrections avant de confirmer la publication.",
    caption: "Contrôle de la confiance OCR et accès à la relecture du scan",
    result:
      "Le nombre de corrections évolue après enregistrement. La confiance reste celle de la lecture initiale.",
    fix: "Si le scan est trop flou, refusez la version et remplacez-la par une copie plus lisible.",
  },
  {
    id: "import-limits",
    role: "owner",
    title: "Régler les limites d’import",
    first:
      "Dans Paramètres, ouvrez Stockage et imports. Comparez l’espace utilisé, y compris les versions archivées, et les réservations des dépôts et archives avec le quota.",
    second:
      "Réglez Stockage total, Taille par fichier, Fichiers par lot et Taille par lot. Pour un PDF de 50 Mio, fixez les deux tailles à 50 ou plus, puis sélectionnez Enregistrer les limites.",
    caption:
      "Quota et plafonds d’import de l’organisation après enregistrement",
    result:
      "Dans le Centre d’import, vérifiez les limites affichées. Les PDF et images peuvent atteindre 64 Mio. Les autres formats restent limités à 8 Mio. Une baisse conserve les fichiers existants.",
    fix: "Si le quota est atteint, annulez les réservations inutiles ou augmentez le quota dans les limites proposées. Archiver un document ne libère pas son espace.",
  },
  {
    id: "article-create",
    role: "contributor",
    title: "Créer un brouillon privé",
    first:
      "Dans Documents, choisissez Créer un article. Vous pouvez écrire immédiatement dans le dossier courant.",
    second:
      "Vérifiez l’Audience à la publication et le Dossier avant de commencer. Sans dossier choisi, sélectionnez l’audience, puis gardez À la racine ou choisissez un dossier.",
    caption:
      "La page vierge est destinée à l’équipe API. Ouvrir l’éditeur ne crée aucun brouillon.",
    result:
      "Saisissez le Titre de l’article et le texte. Attendez Brouillon enregistré. La révision reste privée tant que vous ne demandez pas de relecture. Vous pouvez l’ouvrir dans Mes brouillons même sans fournisseur de génération.",
    fix: "Si le dossier est absent, contrôlez son audience et vos droits de publication dans Mes accès. En cas de coupure, gardez l’éditeur ouvert et choisissez Enregistrer au retour du réseau.",
  },
  {
    id: "article-import",
    role: "contributor",
    title: "Commencer un article depuis un fichier Markdown",
    first:
      "Dans Documents, ouvrez le dossier puis Créer un article. Vérifiez l’audience. Sur la page vierge, choisissez Importer un .md.",
    second:
      "Utilisez Choisir un fichier Markdown (8 Mio maximum, selon le plafond de l’organisation). Le nom du fichier préremplit le titre. Modifiez-le si nécessaire, vérifiez la destination et sélectionnez Créer le brouillon.",
    caption:
      "Le fichier Permanence Atlas.md est prêt à être importé dans l’équipe API.",
    result:
      "Le brouillon privé s’ouvre. Cliquez sur Aperçu pour contrôler les titres et les images. Il reste invisible pour les lecteurs jusqu’à sa publication.",
    fix: "En cas de coupure, réessayez dans le même dialogue sans changer le fichier ni le titre. S’il est fermé, vérifiez Mes brouillons. En cas de refus, vérifiez l’UTF-8 et remplacez les images distantes par des PNG intégrés avec une description.",
  },
  {
    id: "article-template",
    role: "contributor",
    title: "Partir d’un modèle",
    first:
      "Sur une page vierge, ouvrez Modèle et choisissez Procédure, FAQ ou Résolution d’incident. Remplacez le titre et les indications par votre propre texte.",
    second:
      "Une fois le brouillon enregistré, choisissez Aperçu. Vérifiez les titres et les étapes avant de publier.",
    caption: "Aperçu privé de la procédure Rétablir l’accès à Atlas.",
    result:
      "Le modèle est modifiable comme tout autre texte. La prévisualisation laisse la publication actuelle intacte.",
    fix: "Le menu Modèle est disponible quand le contenu est vide. Pour conserver un texte déjà commencé, ouvrez un nouvel article.",
  },
  {
    id: "article-contents",
    role: "member",
    title: "Atteindre une section depuis le sommaire",
    first:
      "Dans Documents, ouvrez un article accessible puis choisissez Lire l’article. Un contributeur peut aussi vérifier son brouillon avec Aperçu. Sur mobile, ouvrez Sommaire.",
    second:
      "Choisissez le titre voulu. Au clavier, utilisez Tab puis Entrée. Les titres de même nom sont numérotés selon leur ordre dans l’article.",
    caption: "Sommaire de la procédure et titre de la section Vérification",
    result:
      "Le texte défile jusqu’au titre choisi. Le focus suit la section. Sur mobile, rouvrez Sommaire pour changer de section.",
    fix: "Si le sommaire est absent, l’article n’a pas de titre de section. L’auteur peut ajouter un Titre de section ou un Sous-titre en mode Éditeur.",
  },
  {
    id: "article-paste",
    role: "contributor",
    title: "Coller un extrait de Word ou d’une page web",
    first:
      "Dans Éditeur, placez le curseur à l’endroit souhaité ou sélectionnez le texte à remplacer. Collez la sélection copiée dans Word ou dans le navigateur.",
    second:
      "Dans Vérifier le collage, relisez Mise en forme. Passez à Texte brut pour comparer, puis revenez à Mise en forme et choisissez Insérer.",
    caption:
      "Le titre et le délai sont conservés. Une mention signale le retrait de contenu.",
    result:
      "Seul le texte que vous confirmez rejoint le brouillon. Une copie sans mise en forme est insérée directement. Ajoutez séparément les illustrations avec leur description.",
    fix: "En cas de panne, cliquez sur Réessayer. Annuler conserve le texte précédent. Pour un tableau avec des cellules fusionnées, choisissez Texte brut ou séparez les cellules dans le document de départ.",
  },
  {
    id: "article-internal",
    role: "contributor",
    title: "Insérer un lien vers un document interne",
    first:
      "Dans Éditeur, placez le curseur, choisissez Insérer un lien puis Document interne. Dans Rechercher par titre, saisissez les premières lettres du titre. Pour un lien externe, gardez Adresse web et indiquez une adresse HTTPS.",
    second:
      "Sélectionnez la publication, contrôlez son dossier et sa version, puis cliquez sur Insérer.",
    caption:
      "Permanence commerciale est sélectionné. Les lecteurs devront avoir accès à cet article pour l’ouvrir.",
    result:
      "L’article affiche Document lié. Le titre et le contenu du document restent séparés de votre texte et de son index. Utilisez Aperçu pour vérifier le lien.",
    fix: "Si la publication manque, vérifiez l’organisation, vos droits et l’état du document. Si la sélection a changé, fermez le dialogue et replacez le curseur.",
  },
  {
    id: "article-callout",
    role: "contributor",
    title: "Présenter une consigne et un bloc de code",
    first:
      "Dans Éditeur, placez le curseur dans le paragraphe à mettre en évidence. Choisissez Encadré. Sur un autre paragraphe, choisissez Bloc de code.",
    second:
      "Choisissez Aperçu et vérifiez la consigne et les espaces du code. Attendez Brouillon enregistré avant de fermer.",
    caption:
      "Une consigne d’escalade précède la ligne de configuration dans l’aperçu privé.",
    result:
      "Les deux blocs restent lisibles dans l’article publié et son export Markdown. Le code est affiché comme du texte.",
    fix: "Pour annuler la mise en forme, revenez à Éditeur et choisissez à nouveau le même bouton dans le paragraphe concerné.",
  },
  {
    id: "article-table",
    role: "contributor",
    title: "Structurer le texte et les tableaux",
    first:
      "Dans Éditeur, écrivez un titre puis utilisez Titre de section. Sélectionnez du texte pour appliquer Gras ou Italique. Insérer un lien accepte une adresse HTTPS sans identifiants.",
    second:
      "Placez le curseur sur une ligne vide et choisissez Insérer un tableau. Nommez les colonnes sur la première ligne et identifiez chaque élément dans la première colonne. Utilisez Tab pour passer à la cellule suivante.",
    caption: "Tableau de permanence avec les commandes de ligne et de colonne",
    result:
      "Les cellules sont recherchées avec leur en-tête et leur repère. Pour agrandir le tableau, placez le curseur dans une cellule et choisissez Ajouter une ligne ou Ajouter une colonne.",
    fix: "Si les commandes de tableau manquent, cliquez dans une cellule. Contrôlez les valeurs dans Aperçu avant de publier.",
  },
  {
    id: "article-export",
    role: "contributor",
    title: "Exporter le brouillon et ses illustrations",
    first:
      "Dans Mes brouillons, ouvrez votre article puis choisissez Markdown. Attendez Brouillon enregistré.",
    second:
      "Sélectionnez Exporter en Markdown. Enregistrez le fichier .md dans un emplacement autorisé.",
    caption:
      "Export de la révision enregistrée avec le délai corrigé de 20 minutes",
    result:
      "Le fichier UTF-8 contient le texte et les images utilisées, avec leur description. Vous pourrez le réimporter comme nouveau brouillon. Une copie téléchargée reste sur votre appareil même après un retrait d’accès.",
    fix: "Si la commande reste indisponible, corrigez l’erreur de sauvegarde ou comparez les saisies. Pour un article publié, ouvrez la source puis Télécharger le fichier.",
  },
  {
    id: "article-clipboard",
    role: "contributor",
    title: "Coller une capture dans un article",
    first:
      "Dans Créer un article, choisissez l’audience. En mode Éditeur, placez le curseur et collez une image PNG, JPEG ou WebP de 2 Mio au maximum avec Ctrl+V ou ⌘V.",
    second:
      "Vérifiez le format et la taille. La limite affichée tient compte du plafond de votre organisation. Dans Texte alternatif, expliquez l’information utile en 160 caractères maximum. Cliquez sur Insérer, puis vérifiez la capture dans Aperçu.",
    caption: "Le format, la taille et la description de la capture avant envoi",
    result:
      "Échap annule le collage. Insérer envoie l’image sans son nom de fichier et crée un brouillon privé sur une page vierge. Après publication, la recherche utilise la description de l’image.",
    fix: "Après une coupure, réessayez Insérer dans le même dialogue. En cas de conflit, comparez les textes avant de recoller. Si le presse-papiers contient plusieurs images, copiez-les une par une.",
  },
  {
    id: "article-image-recovery",
    role: "contributor",
    title: "Terminer une insertion après une coupure",
    first:
      "Dans l’éditeur, collez une capture, renseignez Texte alternatif et choisissez Insérer.",
    second:
      "Si la réponse manque, gardez la fenêtre ouverte. Laissez le texte et l’image tels quels puis cliquez à nouveau sur Insérer.",
    caption:
      "La description reste dans la fenêtre jusqu’à la confirmation du dépôt.",
    result:
      "Une seule image apparaît à l’emplacement choisi. Attendez la mention Brouillon enregistré avant de quitter.",
    fix: "Si le texte a changé ailleurs, comparez les révisions avant de recoller. Après une coupure à l’ouverture, vérifiez Mes brouillons. Pour une pièce jointe encore attendue, utilisez Renvoyer le même fichier.",
  },
  {
    id: "article-image",
    role: "contributor",
    title: "Décrire une image pour les lecteurs et la recherche",
    first:
      "Placez le curseur dans l’article et choisissez Insérer une image. Sélectionnez un fichier local PNG, JPEG ou WebP de 2 Mio au maximum.",
    second:
      "Saisissez un Texte alternatif qui reprend l’information utile de l’image, puis cliquez sur Insérer. Attendez la mention Brouillon enregistré.",
    caption: "Image locale et description avant insertion",
    result:
      "L’image est conservée avec le brouillon. La recherche utilise sa description. Pour une reconnaissance automatique du texte d’un scan, importez le fichier séparément.",
    fix: "En cas de refus, réduisez les dimensions ou la taille de l’image. Retirez les crochets, les chevrons et les barres obliques inverses de la description. Chaque brouillon accepte douze images.",
  },
  {
    id: "article-markdown",
    role: "contributor",
    title: "Modifier en Markdown et vérifier le rendu",
    first:
      "Dans un brouillon, choisissez Markdown. Modifiez le texte, les listes ou les cellules entre les barres verticales. Gardez les références media/ générées par l’éditeur.",
    second:
      "Revenez à Éditeur pour ajouter une illustration, ou choisissez Aperçu pour relire les titres, le tableau et les images.",
    caption: "Texte Markdown de l’article et référence de l’illustration",
    result:
      "Les différents modes utilisent la même révision. La publication génère un fichier Markdown autonome avec les illustrations.",
    fix: "En cas d’erreur, retirez les balises HTML, les images distantes ou les liens non sécurisés. Une image copiée depuis un autre brouillon doit être ajoutée à nouveau.",
  },
  {
    id: "article-resume",
    role: "contributor",
    title: "Reprendre ou abandonner un brouillon",
    first:
      "Attendez Brouillon enregistré avant de fermer l’éditeur. Après une coupure, gardez la fenêtre ouverte, rétablissez la connexion et cliquez sur Enregistrer.",
    second:
      "Dans Documents, ouvrez Mes brouillons et choisissez le titre. Sur mobile, ouvrez d’abord Parcourir les dossiers. Pour supprimer ce travail, utilisez Abandonner le brouillon et confirmez.",
    caption:
      "Reprise d’un brouillon identifié par son titre, son audience et sa date",
    result:
      "Vous retrouvez le dernier texte enregistré. L’abandon supprime le brouillon et ses images, sans modifier la publication.",
    fix: "Si un autre onglet a enregistré une modification, cliquez sur Comparer avant de fermer. La fermeture forcée peut perdre la saisie locale.",
  },
  {
    id: "article-attach-add",
    role: "contributor",
    title: "Joindre un fichier au brouillon",
    first:
      "Dans Documents, ouvrez Mes brouillons et reprenez le brouillon. Attendez Brouillon enregistré. Choisissez Pièces jointes puis Choisir un fichier.",
    second:
      "Choisissez Délai de réponse.txt. Pour partager uniquement le texte extrait, laissez la case vide. Pour partager le fichier aussi, vérifiez ses commentaires et données masquées avant de cocher Autoriser le téléchargement de l’original.",
    caption:
      "Le téléchargement de l’original a été autorisé pour Délai de réponse.txt.",
    result:
      "Choisissez Ajouter la pièce. L’ajout clôt les relectures de cette révision. Jusqu’à 12 fichiers sont admis, dans la limite de 8 Mio au total et du quota de l’organisation. Une pièce en attente bloque la publication.",
    fix: "Si l’envoi s’interrompt, réessayez sans changer de fichier. Si vous avez fermé l’éditeur, rouvrez la pièce en attente et choisissez Renvoyer le même fichier.",
  },
  {
    id: "article-attach",
    role: "contributor",
    title: "Reprendre ou contrôler une pièce jointe",
    first:
      "Dans Pièces jointes, consultez le statut sous chaque fichier. Après une coupure, utilisez Renvoyer le même fichier, sélectionnez à nouveau le fichier initial et confirmez.",
    second:
      "Attendez la fin de la vérification. Pour ouvrir une transcription à approuver, choisissez Texte à vérifier. Pour une pièce prête, choisissez son nom.",
    caption:
      "L’original est disponible. La transcription attend la vérification de l’auteur.",
    result:
      "La liste distingue les pièces prêtes des pièces en échec ou en attente. L’article ne peut être publié que lorsque chaque pièce est prête.",
    fix: "Si le fichier a changé, choisissez Retirer la pièce et confirmez. Ajoutez la version corrigée. Le retrait clôt les relectures ouvertes.",
  },
  {
    id: "article-attachment-source",
    role: "member",
    title: "Identifier la pièce citée",
    first:
      "Dans une nouvelle conversation, posez la question « Quel délai pour un incident P1 ? ».",
    second:
      "Dans la réponse, choisissez Consulter la source 1. Vérifiez le nom du fichier et le numéro du passage.",
    caption: "Le délai de 15 minutes vient du passage 8 d’Engagements.md.",
    result:
      "Le nom de l’article identifie la publication. Le fichier sous l’extrait indique où vérifier la réponse.",
    fix: "Si la source a été retirée, posez à nouveau la question pour chercher une preuve encore disponible.",
  },
  {
    id: "article-attachment-proof",
    role: "member",
    title: "Vérifier le passage dans son contexte",
    first:
      "Dans la source, choisissez Ouvrir la pièce · Passage 8 sous Engagements.md.",
    second:
      "Repérez le passage en surbrillance dans la section Astreinte. Lisez la phrase entière pour confirmer qu’elle concerne bien les incidents P1.",
    caption: "L’aperçu s’ouvre sur le passage 8, entre Formation et Contacts.",
    result:
      "Le délai de prise en charge est de 15 minutes. Précédent et Suivant permettent de parcourir les autres passages. Échap ramène à la source.",
    fix: "Si le repère manque, seul l’extrait cité reste affiché. Consultez la dernière publication. En mode texte seul, l’original et le zoom sur l’image sont indisponibles.",
  },
  {
    id: "article-attachment-check",
    role: "contributor",
    title: "Vérifier le texte avant de publier",
    first:
      "Ouvrez Texte à vérifier pour chaque pièce signalée. Comparez les valeurs au fichier de départ. Avec l’autorisation de téléchargement, choisissez Télécharger le fichier pour rouvrir l’original.",
    second:
      "Parcourez la transcription avec Suivant si nécessaire. Pour Délai de réponse.txt, vérifiez que le responsable doit être prévenu après 12 minutes.",
    caption: "L’aperçu montre le délai à vérifier et propose Valider le texte.",
    result:
      "Choisissez Valider le texte, puis Fermer quand toutes les pièces sont prêtes. Dans Aperçu, ouvrez chaque fichier comme le feront les lecteurs. Les relecteurs invités y ont accès pour cette seule révision. Après publication, les lecteurs les retrouvent sous Lire l’article. L’export Markdown exclut ces fichiers.",
    fix: "Si le texte est faux, quittez avec Échap et remplacez la pièce. Une pièce partagée en texte seul ne permet pas de retrouver le fichier d’origine. Conservez votre copie.",
  },
  {
    id: "article-review",
    role: "contributor",
    title: "Demander une relecture privée",
    first:
      "Dans Documents, ouvrez Mes brouillons, puis Demander une relecture sous le titre. Dans l’éditeur, la même commande est disponible dans Aperçu après enregistrement.",
    second:
      "Vérifiez le titre et la révision. Recherchez un contributeur de la même audience, puis sélectionnez son nom. En cas d’homonymie, vérifiez l’identifiant avec la personne avant d’envoyer.",
    caption:
      "Camille Durand est sélectionnée pour relire la révision 1 du brouillon Astreinte API.",
    result:
      "Choisissez Demander une relecture. L’échange privé s’ouvre. Chaque personne invitée voit uniquement sa discussion et la révision choisie. Elle ne peut ni modifier ni publier votre brouillon.",
    fix: "Si le nom manque, consultez Relectures puis Envoyées ou vérifiez les délégations avec un administrateur. Après une coupure, réessayez avec la même personne.",
  },
  {
    id: "article-comment",
    role: "contributor",
    title: "Commenter un passage et fermer une relecture",
    first:
      "Dans Documents, ouvrez Mes brouillons puis Relectures. Choisissez Reçues si vous avez été invité ou Envoyées si vous êtes l’auteur. Ouvrez la demande.",
    second:
      "Vérifiez le passage dans l’aperçu. Sélectionnez Passage concerné ou laissez Ensemble de l’article. Saisissez Votre commentaire, puis choisissez Ajouter le commentaire.",
    caption:
      "Le commentaire de Camille sur le délai de 15 minutes reste entre Léa et Camille.",
    result:
      "L’auteur peut répondre ou choisir Retirer la demande et confirmer. Conservez les décisions utiles avant de modifier, publier ou abandonner le brouillon. Ces actions suppriment la discussion. Les commentaires ne sont jamais publiés.",
    fix: "Après une coupure, réessayez sans modifier le texte. Si l’échange disparaît, vérifiez la révision et vos droits auprès de l’auteur. Toute nouvelle révision exige une nouvelle demande.",
  },
  {
    id: "article-conflict",
    role: "contributor",
    title: "Conserver deux saisies concurrentes",
    first:
      "Au message de conflit, choisissez Comparer. Vérifiez le titre et les différences soulignées entre Cet onglet et Brouillon enregistré. Sur mobile, faites défiler les deux textes.",
    second:
      "Pour garder les deux, vérifiez le Titre de la copie puis cliquez sur Créer une copie. Pour reprendre uniquement le texte déjà enregistré, choisissez Annuler puis Recharger la révision et confirmez la perte de votre saisie.",
    caption: "Deux délais différents dans les saisies du même brouillon privé",
    result:
      "La copie s’ouvre dans le même dossier avec ses illustrations. Les deux titres apparaissent dans Mes brouillons. Reportez les modifications retenues dans l’article à publier. Jusqu’à la fin de l’indexation, les lecteurs gardent la version publiée.",
    fix: "Si une autre révision arrive, choisissez à nouveau Comparer. Après une coupure, réessayez sans changer le titre de la copie. Échap ferme la comparaison en gardant la saisie.",
  },
  {
    id: "article-publish",
    role: "contributor",
    title: "Vérifier l’audience et publier",
    first:
      "Choisissez Aperçu et attendez Brouillon enregistré. Cliquez sur Publier.",
    second:
      "Relisez le titre et l’audience. Confirmez avec Publier, puis suivez l’état du document dans Documents. Si une validation est requise, ouvrez Vérifier le texte depuis Actions.",
    caption: "Confirmation du titre et de l’audience avant indexation",
    result:
      "La version précédente reste consultable jusqu’à la publication de la nouvelle. Le brouillon soumis quitte Mes brouillons.",
    fix: "Si une nouvelle version existe déjà, conservez vos changements avant d’abandonner le brouillon et de modifier la dernière version. Après un refus de validation, utilisez Modifier l’article.",
  },
  {
    id: "article-resend",
    role: "contributor",
    title: "Reprendre après une coupure pendant la publication",
    first:
      "Après avoir confirmé Publier, attendez le retour dans Documents. Si Publication à confirmer apparaît, gardez le dialogue ouvert et rétablissez la connexion.",
    second:
      "Choisissez Renvoyer la demande. Cette action peut publier la révision si le serveur n’avait pas reçu votre première demande.",
    caption:
      "Une seule demande pour la révision enregistrée, même après une coupure",
    result:
      "Vous retrouvez le même document et une seule nouvelle version. Suivez son état dans Traitement. Les lecteurs gardent la version publiée jusqu’à la fin de l’indexation.",
    fix: "Si vous avez fermé le dialogue, vérifiez Documents puis Mes brouillons avant de recommencer. En cas de perte d’accès, demandez au responsable de vérifier votre délégation.",
  },
  {
    id: "article-read",
    role: "member",
    title: "Lire l’article derrière une citation",
    first:
      "Dans Assistant, ouvrez le numéro d’une citation pour vérifier le passage et sa version.",
    second:
      "Choisissez Lire l’article. Vérifiez le tableau et les images dans leur contexte. Revenez à la source pour Télécharger le fichier.",
    caption: "Lecture de la version citée avec le tableau de permanence",
    result:
      "Vous consultez la version publiée dans votre audience. Le fichier téléchargé contient le Markdown et ses images.",
    fix: "Si l’article n’est plus disponible, contrôlez l’organisation et vos accès. Posez une nouvelle question pour retrouver la version active.",
  },
  {
    id: "article-linked",
    role: "member",
    title: "Lire un document lié à un article",
    first:
      "Dans Lire l’article ou dans Aperçu, choisissez Document lié. Au clavier, utilisez Tab puis Entrée.",
    second:
      "Contrôlez le titre et la version de la publication. Consultez le passage, choisissez Lire l’article si disponible ou Télécharger le fichier.",
    caption:
      "Le lecteur habilité retrouve la consigne de permanence dans sa publication d’origine.",
    result:
      "Le lien ouvre la version publiée au moment de la consultation. Échap vous ramène à l’article de départ.",
    fix: "Si le document est indisponible, contrôlez votre organisation active et vérifiez vos accès avec le responsable. L’accès à l’article de départ ne donne aucun droit sur le document lié.",
  },
  {
    id: "article-anchor",
    role: "member",
    title: "Retrouver la section citée parmi deux titres identiques",
    first:
      "Dans Assistant, ouvrez la citation du délai P1. Relevez le numéro de version et l’extrait.",
    second:
      "Choisissez Lire l’article. Vérifiez le titre mis en évidence puis le délai dans le paragraphe qui suit.",
    caption:
      "Le second titre Astreinte mène au délai de 5 minutes dans la version 2.",
    result:
      "La citation ouvre le bloc de la version qui a servi à la réponse. Une cellule citée est repérée directement dans son tableau. Pendant une révision ou un échec d’indexation, le délai publié reste celui de la version précédente.",
    fix: "Sans repère sur une ancienne publication, cherchez l’extrait à l’aide du sommaire. Si le rendu diffère, vérifiez le texte source affiché. Si la citation a expiré, reposez la question.",
  },
  {
    id: "article-publication",
    role: "contributor",
    title: "Comparer un brouillon à la publication",
    first:
      "Dans Documents, choisissez Actions puis Modifier l’article. Remplacez 15 minutes par 5 minutes et attendez la mention Brouillon enregistré.",
    second:
      "Choisissez Comparer à la publication. Vérifiez le délai souligné dans la version publiée puis dans votre révision. Décochez Afficher uniquement les différences pour lire le texte complet.",
    caption:
      "Le lecteur voit encore 15 minutes. La révision privée de l’auteur indique 5 minutes.",
    result:
      "Les références des illustrations restent visibles dans le texte. Les pièces nouvelles ou retirées sont soulignées avec leur mode de lecture. Choisissez Retour au brouillon pour continuer.",
    fix: "Si la commande est absente, vérifiez que l’article est déjà publié. Si la révision a changé dans un autre onglet, gardez votre saisie puis rechargez le brouillon avant de comparer.",
  },
  {
    id: "article-edit",
    role: "contributor",
    title: "Réviser un article publié",
    first:
      "Dans Documents, ouvrez Actions sur la ligne de l’article et sélectionnez Modifier l’article.",
    second:
      "Modifiez le brouillon et publiez-le après relecture. Ouvrez à nouveau Actions pour comparer les versions ou en restaurer une.",
    caption: "Commande de modification et version publiée dans le menu Actions",
    result:
      "Le document conserve son historique. Votre révision reste privée jusqu’à sa soumission. Renommer modifie le titre du document.",
    fix: "Si l’option manque, attendez la fin de l’indexation ou de la validation, puis vérifiez vos droits. Un article se révise dans l’éditeur.",
  },
  {
    id: "review-plan",
    role: "contributor",
    title: "Attribuer un contenu et planifier sa révision",
    first:
      "Dans Documents, ouvrez le menu du fichier ou de l’article puis Révision et expiration. Dans Responsable du contenu, choisissez un contributeur de l’audience.",
    second:
      "Saisissez Prochaine révision puis Expiration, en UTC. Les deux dates sont facultatives. Enregistrez puis rouvrez la fiche pour contrôler les dates et le responsable.",
    caption:
      "Camille Durand doit réviser la procédure d’astreinte avant son expiration",
    result:
      "Le responsable peut retrouver ce contenu dans Mes contenus. Lui confier la révision ne modifie aucun droit. La révision signale une vérification à faire, l’expiration coupe l’accès.",
    fix: "Si la personne manque, vérifiez son appartenance et sa délégation de publication. Si la date est refusée, vérifiez le fuseau et choisissez une expiration future après la révision.",
  },
  {
    id: "review-queue",
    role: "contributor",
    title: "Retrouver les révisions dues",
    first:
      "Ouvrez Documents puis Révisions dans la liste des dossiers. Sur mobile, dépliez d’abord le nom du dossier ou Tous les documents.",
    second:
      "Dans Filtrer les révisions, sélectionnez Mes contenus, À réviser ou Expirés. Recherchez un titre puis ouvrez la ligne concernée.",
    caption:
      "Le suivi distingue les contenus à réviser des contenus sans échéance",
    result:
      "Vous voyez les échéances des contenus que vous pouvez maintenir. Une mention À réattribuer signale une personne qui ne peut plus publier dans cette audience.",
    fix: "Si une ligne manque, sélectionnez Tous les contenus et effacez la recherche. Vérifiez ensuite vos droits dans Mes accès. Les archives restent hors du suivi sauf si elles ont expiré.",
  },
  {
    id: "review-confirm",
    role: "contributor",
    title: "Confirmer une révision",
    first:
      "Dans Révisions, ouvrez le contenu. Vérifiez la version indiquée avec Télécharger le fichier ou Lire l’article. Le responsable désigné confirme la révision. Sans responsable, tout contributeur de l’audience peut le faire.",
    second:
      "Sélectionnez Confirmer la révision. Vérifiez le numéro de version, indiquez une prochaine date en UTC si nécessaire, puis confirmez.",
    caption: "La confirmation concerne uniquement la version 1 de la procédure",
    result:
      "La fiche garde la dernière révision, sa date et la version vérifiée. La publication d’une autre version nécessite sa propre vérification. La date d’expiration reste inchangée.",
    fix: "Si la réponse manque, confirmez à nouveau dans la même fenêtre sans changer la date. Si le contenu a changé, utilisez Actualiser la fiche puis relisez la version publiée. Si des modifications sont en cours, enregistrez-les avant de confirmer.",
  },
  {
    id: "review-expire",
    role: "contributor",
    title: "Suspendre immédiatement une publication",
    first:
      "Dans Révisions, ouvrez le contenu. Pour une fin de validité programmée, renseignez Expiration et enregistrez. Pour le retirer dès maintenant, sélectionnez Faire expirer.",
    second:
      "Vérifiez le titre et confirmez avec Faire expirer. Les réponses déjà reçues par un lecteur peuvent avoir été copiées.",
    caption:
      "L’expiration retire immédiatement le contenu et les réponses qui en dépendent",
    result:
      "Le contenu disparaît de la bibliothèque, de la recherche et des citations. Les réponses et tours qui en dépendent sont masqués. La fiche de suivi reste accessible aux contributeurs.",
    fix: "Pour retrouver la fiche, filtrez sur Expirés. Si une version a échoué pendant l’expiration, vérifiez son état après renouvellement avant de la relancer.",
  },
  {
    id: "review-renew",
    role: "contributor",
    title: "Renouveler ou supprimer un contenu expiré",
    first:
      "Dans Documents, ouvrez Révisions et choisissez Expirés. Ouvrez la ligne, vérifiez son audience et définissez les prochaines échéances. Une expiration vide autorise une durée indéterminée.",
    second:
      "Sélectionnez Renouveler et confirmez. Pour une suppression définitive, sélectionnez plutôt Supprimer et vérifiez le titre avant de confirmer.",
    caption:
      "Le renouvellement exige une décision explicite sur le contenu expiré",
    result:
      "Si la version et l’index restent compatibles, les lecteurs autorisés retrouvent la source et les réponses associées. Un contenu archivé reste dans les archives. La suppression retire également les versions et les réponses dépendantes.",
    fix: "Si le modèle a changé, consultez Documents et attendez la nouvelle indexation ou traitez la version plus récente en attente. En cas de conflit, actualisez la fiche.",
  },
  {
    id: "renew-recovery",
    role: "contributor",
    title: "Retrouver une décision après une coupure",
    first:
      "Dans Révisions, si la réponse manque après Enregistrer, Confirmer la révision, Faire expirer ou Renouveler, gardez la fenêtre ouverte. Vérifiez le titre et attendez le retour de la connexion.",
    second:
      "Reprenez la même action sans changer la saisie. Dans la confirmation de renouvellement, sélectionnez à nouveau Renouveler.",
    caption:
      "La confirmation reste ouverte pour reprendre le renouvellement de la procédure d’astreinte",
    result:
      "L’application confirme l’enregistrement sans créer de seconde version ni décaler l’expiration. Ouvrez la fiche pour vérifier les échéances en vigueur.",
    fix: "Si la fiche a changé, fermez la confirmation et sélectionnez Actualiser la fiche. Si l’accès a été retiré, demandez à un contributeur de l’audience de vérifier la publication.",
  },
  {
    id: "audience-roots",
    role: "member",
    title: "Interroger les publications communes",
    first:
      "Dans Documents, choisissez Global. Dans Dossiers, ouvrez Publications communes uniquement. Sur mobile, ouvrez d’abord Parcourir les dossiers.",
    second:
      "Gardez Inclure les sous-dossiers coché et choisissez Interroger ce dossier. Vérifiez le nom du dossier dans Assistant avant d’envoyer la question.",
    caption: "Accueil Atlas dans la racine commune, avec ses sous-dossiers",
    result:
      "Seules les publications destinées à l’organisation entière peuvent servir de source. Global avec Tous les documents inclut aussi vos branches et équipes.",
    fix: "Si le dossier est absent, revenez à Global. Si vous ne voyez pas Interroger ce dossier, vérifiez qu’une publication est disponible et que l’assistant est configuré.",
  },
  {
    id: "folder-recovery",
    role: "contributor",
    title: "Retrouver un dossier après une coupure",
    first:
      "Si Réponse non reçue apparaît après Enregistrer, gardez la fenêtre Nouveau dossier ouverte. Vérifiez le nom du dossier et son audience.",
    second:
      "Une fois reconnecté, choisissez à nouveau Enregistrer avec les mêmes informations. Vérifiez le chemin qui s’ouvre.",
    caption: "La création d’Opérations peut être reprise dans l’équipe API",
    result:
      "Vous ouvrez le dossier déjà créé ou terminez sa création. Le dossier n’apparaît qu’une fois.",
    fix: "Si la fenêtre est fermée, cherchez le dossier dans son parent avant de recommencer. Si l’audience a changé, faites vérifier vos droits.",
  },
  {
    id: "folders",
    role: "contributor",
    title: "Créer et organiser les dossiers",
    first:
      "Dans Documents, choisissez Nouveau dossier. Saisissez Opérations et sélectionnez Équipe · API comme audience.",
    second:
      "Vérifiez la destination et choisissez Enregistrer. Ouvrez Opérations et créez Astreinte de la même façon. Sur mobile, ouvrez d’abord Parcourir les dossiers.",
    caption: "Création d’Opérations à la racine des documents de l’équipe API",
    result:
      "Le dossier sélectionné apparaît dans le chemin. Les sous-dossiers et les fichiers que vous y importez conservent cette audience.",
    fix: "Choisissez un nom unique dans le dossier, sans barre oblique. Ouvrez les actions du dossier pour le renommer ou le supprimer. La suppression exige un dossier vide et efface les conversations limitées à celui-ci.",
  },
  {
    id: "tags",
    role: "contributor",
    title: "Étiqueter plusieurs documents",
    first:
      "Dans Documents, ouvrez Astreinte. Importez les fichiers Procédure P1 et Téléphones de garde, puis cochez les deux lignes.",
    second:
      "Choisissez Étiquettes. Indiquez support, procédure dans Étiquettes à ajouter, puis Enregistrer.",
    caption: "Ajout de deux étiquettes à deux fichiers de la même sélection",
    result:
      "Les libellés apparaissent sous les titres. Choisissez une étiquette dans les filtres pour ne voir que les documents correspondants.",
    fix: "Pour retirer un libellé, saisissez-le dans Étiquettes à retirer. Chaque document accepte 20 étiquettes de 32 caractères maximum.",
  },
  {
    id: "catalogue-views",
    role: "member",
    title: "Choisir la liste de travail",
    first:
      "Dans Documents, ouvrez Récents. Sur mobile, ouvrez d’abord Parcourir les dossiers.",
    second:
      "Lisez la période au-dessus de la liste. Pour quitter cette vue, choisissez Tous les documents.",
    caption: "Récents réunit les contenus modifiés ces 30 derniers jours.",
    result:
      "Les contributeurs retrouvent aussi Mes brouillons, À vérifier pour les erreurs et contrôles d’extraction, À revoir pour les échéances et Archivés. Centre d’import affiche leurs envois.",
    fix: "Si un fichier manque, vérifiez le périmètre et choisissez Tous les documents. Les brouillons restent personnels.",
  },
  {
    id: "catalogue-text",
    role: "member",
    title: "Comparer le texte extrait à la source",
    first:
      "Dans Documents, saisissez minutes dans Titre ou contenu. Ouvrez Procédure P1. Aperçu montre les premiers passages publiés.",
    second:
      "Choisissez Texte extrait. Repérez la page 2 et les 15 minutes. Pour les comparer au fichier, utilisez Télécharger le fichier.",
    caption: "Les deux passages de Procédure P1 avec leur page d’origine",
    result:
      "Versions indique l’édition publiée et le dernier dépôt. Un contributeur peut ouvrir Traitement pour examiner l’extraction. Échap revient à la liste sans effacer les filtres.",
    fix: "Si le passage est absent, vérifiez la version publiée et sa page. Un remplacement en cours ne fournit pas encore de texte.",
  },
  {
    id: "catalogue-access",
    role: "contributor",
    title: "Vérifier l’accès et déclarer la langue",
    first:
      "Ouvrez Procédure P1, puis Accès. Vérifiez le chemin de l’audience, le dossier et le motif de votre droit de modification.",
    second:
      "Dans Langue du document, saisissez fr puis choisissez Enregistrer. Un lecteur peut consulter le motif de son accès et la langue.",
    caption: "Accès à la publication de l’équipe API et langue enregistrée",
    result:
      "La langue sert au filtrage. Elle ne modifie ni l’interface ni le texte. Videz le champ pour retirer la déclaration.",
    fix: "Si la fiche a changé, choisissez Réinitialiser et vérifiez les nouvelles valeurs avant de recommencer.",
  },
  {
    id: "catalogue-filters",
    role: "member",
    title: "Combiner les critères de recherche",
    first:
      "Dans Documents, ouvrez Opérations, conservez Inclure les sous-dossiers et cherchez minutes dans Titre ou contenu. Choisissez Filtres.",
    second:
      "Sélectionnez PDF, fr, support et l’auteur, puis une période incluant le dépôt. Choisissez Appliquer.",
    caption:
      "Type, langue, étiquette, auteur et dates combinés dans le même dossier",
    result:
      "Les critères se cumulent. Hors dossier, Audience exacte distingue par exemple les publications d’une branche de celles de ses équipes. Les dates incluent les deux jours en UTC.",
    fix: "Si la liste est vide, ouvrez Filtres, choisissez Réinitialiser puis Appliquer. Vérifiez aussi l’état, le périmètre et le texte recherché.",
  },
  {
    id: "filter-library",
    role: "member",
    title: "Retrouver une publication",
    first:
      "Dans Documents, choisissez Opérations. Sur mobile, ouvrez Parcourir les dossiers. Laissez Inclure les sous-dossiers coché pour voir aussi Astreinte.",
    second:
      "Dans Filtres, choisissez l’étiquette support puis Appliquer. Cochez Procédure P1. Utilisez Interroger la sélection pour ouvrir l’assistant avec la sélection.",
    caption:
      "Recherche dans Opérations et ses sous-dossiers avec le filtre support et une ligne cochée",
    result:
      "L’assistant affiche le dossier et le nombre de publications retenues. Le filtre de la liste reste distinct des restrictions de la question.",
    fix: "Si le fichier manque, vérifiez l’état de publication et choisissez Tous les documents pour revenir à la vue d’ensemble. Une version en cours de traitement ne remplace la précédente qu’une fois prête.",
  },
  {
    id: "library-pages",
    role: "member",
    title: "Sélectionner des documents sur plusieurs pages",
    first:
      "Dans Documents, cochez Escalade des incidents. Choisissez Suivant en bas de la liste et cochez Conditions de renouvellement. La case de l’en-tête sélectionne ou décoche la page affichée.",
    second:
      "Ouvrez Vérifier la sélection au-dessus de la liste. Comparez les titres, les chemins d’audience et les versions. Décochez les lignes à retirer puis choisissez Appliquer.",
    caption:
      "Deux documents cochés sur des pages différentes, dans les équipes API et Ventes",
    result:
      "La sélection conserve jusqu’à 50 documents. Interroger la sélection exige une publication par ligne. Pour modifier les étiquettes ou archiver, vous devez pouvoir modifier chaque document.",
    fix: "Si la page ne tient plus dans la sélection, cochez les lignes une par une. En cas de coupure, choisissez Réessayer. Si un document n’est plus disponible, choisissez Tout décocher et refaites la sélection. Changer de filtre, de dossier ou de périmètre efface les choix.",
  },
  {
    id: "folder-scope",
    role: "member",
    title: "Interroger un dossier",
    first:
      "Dans Assistant, choisissez un périmètre, puis Documents sous la question. Choisissez le dossier Opérations. Laissez Inclure les sous-dossiers coché ou décochez-le pour interroger ce dossier uniquement.",
    second:
      "Vérifiez les fichiers disponibles. Laissez les lignes décochées pour interroger tout le dossier et choisissez Appliquer.",
    caption: "Périmètre du dossier Opérations étendu à Astreinte",
    result:
      "Le nom du dossier et le choix d’inclure ses sous-dossiers restent visibles au-dessus de la question. Historique reprend les mêmes restrictions. Si un sous-dossier change de place pendant la recherche, seules les sources encore dans le dossier au moment du classement peuvent être citées. Si vous cochez des fichiers, chacun doit rester dans le dossier ou dans les sous-dossiers inclus.",
    fix: "Changer de dossier réinitialise les cases cochées. Pour quitter une restriction devenue inaccessible, choisissez Documents puis Tout le périmètre et vérifiez le nouveau choix.",
  },
  {
    id: "tag-query",
    role: "member",
    title: "Retrouver une procédure par son étiquette",
    first:
      "Dans Documents, vérifiez que le PDF Procédure P1 porte l’étiquette support. Dans Assistant, ouvrez le dossier Opérations avec ses sous-dossiers.",
    second:
      "Saisissez « Quel délai annonce le support ? » puis appuyez sur Entrée. Ouvrez la citation [1] sous la réponse.",
    caption:
      "La source de la réponse indique 15 minutes à la page 2 de Procédure P1.",
    result:
      "Une étiquette complète aide à classer un passage par publication autorisée. Essayez aussi « P1 » seul pour écarter P10. Si seule l’étiquette contient P1, l’assistant s’abstient. Vérifiez le délai dans le texte du PDF. Une recherche sur le titre de la couverture permet aussi de retrouver la première page.",
    fix: "Si « urgent » ne retrouve pas votre procédure, essayez son code exact, par exemple P1. Pour une étiquette composée, gardez tous les mots dans l’ordre. Si une autre procédure est mieux classée, cochez le bon fichier dans Documents puis choisissez Interroger la sélection.",
  },
  {
    id: "transfer",
    role: "contributor",
    title: "Changer l’audience d’un dossier ou d’une sélection",
    first:
      "Dans les actions du dossier Opérations ou après avoir coché les fichiers, choisissez Changer d’audience. Sélectionnez Branche · Ingénierie et À la racine. Pour classer sans changer de lecteurs, utilisez Déplacer.",
    second:
      "Choisissez Vérifier les accès. Lisez les gains et pertes d’accès, le nombre de dossiers, de documents et de pièces jointes. Choisissez Confirmer le transfert dans les dix minutes.",
    caption:
      "Simulation pour deux dossiers et deux documents avec un nouveau lecteur",
    result:
      "Le dossier, ses descendants et les documents changent d’audience ensemble. Seule la version publiée reste consultable après un changement d’audience.",
    fix: "Si la réponse est interrompue, gardez la fenêtre ouverte et confirmez à nouveau. Si le délai est dépassé ou les droits ont changé, vérifiez de nouveau les accès. Corrigez les fichiers en échec avant le transfert.",
  },
  {
    id: "transfer-links",
    role: "contributor",
    title: "Vérifier les liens avant de transférer un article",
    first:
      "Dans Documents, cochez Gestion des incidents puis choisissez Changer d’audience. Sélectionnez Équipe · Ventes. Vous devez pouvoir publier dans les deux équipes.",
    second:
      "Choisissez Vérifier les accès. Repérez Liens internes sortants et contrôlez les lecteurs qui gagnent ou perdent l’accès. En cas de doute, choisissez Annuler.",
    caption:
      "L’article contient un lien interne. Le nom de la cible reste privé.",
    result:
      "Chaque lien est compté à chaque occurrence, y compris si sa cible est indisponible. Après Confirmer le transfert, les lecteurs doivent toujours avoir accès à la cible pour l’ouvrir. Les liens vers l’article fonctionnent pour sa nouvelle audience.",
    fix: "Si Document lié est indisponible dans Lire l’article, faites vérifier la publication de la cible et vos droits dans son audience. Le transfert ne les modifie pas.",
  },
  {
    id: "archive",
    role: "contributor",
    title: "Archiver et rétablir",
    first:
      "Ouvrez les actions du dossier Opérations ou cochez des documents dans la liste. Choisissez Archiver.",
    second:
      "Vérifiez le nom du dossier ou les titres sélectionnés et confirmez avec Archiver.",
    caption:
      "Confirmation du retrait du dossier Opérations et de ses documents",
    result:
      "Les sources, les réponses associées et les liens directs deviennent indisponibles. Dans Archivés, choisissez le dossier ou Gérer l’archive pour les documents, puis Désarchiver pour rétablir l’accès. En cas de coupure, réessayez dans la même fenêtre.",
    fix: "Terminez l’indexation et désarchivez les éléments déjà archivés dans le dossier avant de l’archiver. Si le modèle a changé, choisissez Désarchiver et réindexer après vérification.",
  },
  {
    id: "archive-purge",
    role: "contributor",
    title: "Supprimer définitivement une archive",
    first:
      "Dans Documents → Archivés, ouvrez le dossier ou cochez les documents et choisissez Gérer l’archive. Sélectionnez Vérifier la suppression.",
    caption:
      "Le dossier Opérations et son sous-dossier contiennent deux documents. Vérifiez les deux nombres avant de confirmer.",
    second:
      "Pour conserver l’archive, choisissez Annuler. Pour effacer toutes les versions et les pièces jointes, cochez la confirmation puis choisissez Supprimer définitivement dans les dix minutes.",
    result:
      "Les éléments quittent les archives. Les conversations limitées aux dossiers supprimés sont effacées et les fichiers privés sont retirés en arrière-plan.",
    fix: "Si la réponse manque, répétez la confirmation dans la même fenêtre. Après expiration de l’aperçu, vérifiez à nouveau les nombres. Pour une archive protégée, désarchivez et terminez les opérations en cours.",
  },
  {
    id: "version-note",
    role: "contributor",
    title: "Expliquer le changement d’une version",
    first:
      "Dans Documents, ouvrez le titre du fichier ou de l’article, puis Versions. Sur la ligne v1, choisissez Ajouter une note. Pour corriger une note, choisissez Note de version.",
    second:
      "Dans Motif du changement, indiquez ce qui a changé et pourquoi. Vérifiez le numéro de version puis choisissez Enregistrer.",
    caption:
      "La note d’Astreinte API précise que le délai inclut les week-ends.",
    result:
      "Les contributeurs de l’audience peuvent relire cette note. Elle n’est pas utilisée pour répondre aux questions. Pour l’effacer, ouvrez Note de version puis Retirer la note et confirmez. Changer d’audience supprime les notes annoncées avant le transfert.",
    fix: "Si la note est indisponible, vérifiez l’audience et vos droits de contribution. Après une coupure, gardez la fenêtre ouverte et relisez la note avant de réessayer.",
  },
  {
    id: "version-note-conflict",
    role: "contributor",
    title: "Conserver une saisie après une modification concurrente",
    first:
      "Si la note a changé, comparez votre texte avec Note enregistrée. Vérifiez que vous êtes sur la bonne version.",
    second:
      "Choisissez Reprendre ma saisie puis intégrez les informations à conserver dans Motif du changement.",
    caption:
      "La saisie sur les jours fériés est conservée pendant la comparaison.",
    result:
      "Choisissez Enregistrer après vérification. Pour garder la note de votre collègue, annulez et confirmez Fermer quand même.",
    fix: "Si la note change à nouveau, refaites la comparaison. Une restauration crée une version sans note et laisse l’explication sur la version d’origine.",
  },
  {
    id: "compare",
    role: "contributor",
    title: "Comparer deux versions",
    first:
      "Dans Documents, ouvrez Actions sur Astreinte. Dans Versions, repérez les éditions prêtes. Vecteurs réutilisés indique combien de passages ont évité un nouveau calcul lors de l’import.",
    second:
      "Choisissez Comparer v1. Vérifiez la référence v2 en haut, puis les passages modifiés. Cliquez sur v2 pour choisir une autre référence. Décochez Afficher uniquement les différences pour inclure les passages inchangés.",
    caption:
      "Comparaison du planning hebdomadaire et du planning mensuel, avec les passages ajoutés et inchangés comptabilisés",
    result:
      "La comparaison porte sur les passages indexés, leurs pages et leurs sections. Une modification de mise en forme seule peut rester invisible.",
    fix: "Si Comparer manque, vérifiez votre droit de contribution et attendez la publication d’une deuxième version. Une édition en échec ne peut pas servir de référence.",
  },
  {
    id: "restore",
    role: "contributor",
    title: "Restaurer un original",
    first:
      "Dans Actions, choisissez Comparer v1. Vérifiez le contenu de v1 et le numéro de la version publiée, puis choisissez Restaurer v1.",
    second:
      "Contrôlez le titre et le futur numéro v3. Choisissez Confirmer la restauration. Suivez l’indexation dans Documents, puis rouvrez Actions pour vérifier la mention Restaurée depuis v1.",
    caption:
      "Confirmation de la création de v3 à partir de l’original v1 du document Astreinte",
    result:
      "La v2 reste accessible pendant le traitement. Une fois la v3 publiée, elle possède ses propres passages. Les anciennes citations restent masquées.",
    fix: "En cas de conflit, attendez la fin de l’indexation et rouvrez Actions. Si le contrôle d’intégrité échoue, utilisez Remplacer le fichier avec une copie vérifiée.",
  },
  {
    id: "delete",
    role: "contributor",
    title: "Supprimer un document",
    first:
      "Dans Documents, repérez le titre et contrôlez l’audience. Ouvrez Actions puis Supprimer.",
    second:
      "Vérifiez le titre dans la confirmation et choisissez Supprimer. Utilisez Annuler en cas de doute.",
    caption:
      "Confirmation avant suppression de toutes les versions du planning",
    result:
      "L’accès est coupé immédiatement. Les versions, les passages, les réponses dépendantes et les conversations limitées à une sélection contenant ce document sont supprimés.",
    fix: "Si la commande est absente, faites vérifier votre droit de contribution pour cette audience.",
  },
  {
    id: "account",
    role: "member",
    title: "Changer de langue ou de mot de passe",
    first:
      "Ouvrez Mon compte. Dans Langue de l’interface, choisissez Français, English ou Suivre l’organisation, puis Enregistrer.",
    second:
      "Pour changer de mot de passe, renseignez les deux champs de Changer le mot de passe et validez avec le bouton du même nom.",
    caption: "Préférence de langue et changement du mot de passe",
    result:
      "La langue est mémorisée par organisation. Un nouveau mot de passe s’applique à tout le compte et ferme vos autres sessions.",
    fix: "Vérifiez le mot de passe actuel et la longueur du nouveau. Après plusieurs refus, attendez une minute.",
  },
  {
    id: "organization",
    role: "operator",
    title: "Créer une organisation",
    first:
      "Dans Organisations, choisissez Créer une organisation. Indiquez son nom et l’adresse du premier responsable.",
    second:
      "Vérifiez le destinataire, choisissez Créer, puis Copier le lien. Transmettez ce lien en privé.",
    caption: "Désignation du premier responsable",
    result:
      "L’organisation passe de En attente à Actif après acceptation. Sa langue initiale est le français.",
    fix: "Si le lien est perdu, choisissez Renouveler le lien. Le précédent lien est invalidé.",
  },
  {
    id: "embeddings",
    role: "operator",
    title: "Choisir le modèle d’embedding",
    first:
      "Dans Modèle d’embedding, vérifiez le modèle autorisé par la plateforme. Ce réglage s’applique aux organisations qui utilisent le modèle par défaut.",
    second:
      "Avant le premier import, sélectionnez un modèle et choisissez Enregistrer. Si des documents existent déjà, vérifiez le nom du modèle verrouillé.",
    caption: "Modèle d’embedding verrouillé après la première indexation",
    result:
      "L’index et les questions utilisent le même modèle. Les clés des modèles de langage restent séparées.",
    fix: "Si le choix est verrouillé, planifiez la réindexation. Si la liste est vide, vérifiez que le modèle local est chargé dans les deux services ou configurez le service dédié.",
  },
  {
    id: "structure",
    role: "admin",
    title: "Organiser les branches et les équipes",
    first:
      "Dans Structure, sélectionnez Créer une branche ou le bouton + à côté de Branches. Nommez la branche, choisissez sa branche parente ou la racine, puis Créer.",
    second:
      "Sélectionnez la branche puis Créer une équipe. Nommez-la et choisissez Créer. Ouvrez l’équipe pour voir ses membres.",
    caption: "L’équipe API sous Ingénierie et Plateforme",
    result:
      "La liste inclut les équipes des sous-branches. Utilisez le crayon pour renommer ou supprimer un élément vide.",
    fix: "Si la suppression échoue, déplacez d’abord les éléments rattachés et retirez affectations et délégations.",
  },
  {
    id: "move",
    role: "admin",
    title: "Vérifier un déplacement",
    first:
      "Dans Structure, sélectionnez une branche ou une équipe. Ouvrez le crayon, choisissez une autre branche parente puis Vérifier les accès.",
    second:
      "Pour chaque personne, comparez les accès perdus et gagnés avant de choisir Confirmer le déplacement.",
    caption: "Impact du déplacement de Plateforme vers Commerce",
    result:
      "Le nouveau chemin est visible. Une personne déjà rattachée à Commerce conserve cet accès.",
    fix: "Si les affectations ont changé, relancez la vérification. Une branche ne peut pas devenir sa propre descendante.",
  },
  {
    id: "invite",
    role: "admin",
    title: "Inviter un membre",
    first:
      "Ouvrez Invitations puis Inviter un membre. Vérifiez l’adresse et choisissez Membre ou Administrateur.",
    second:
      "Choisissez Créer le lien, puis Copier le lien. Transmettez-le uniquement au destinataire.",
    caption: "Adresse et rôle de la personne invitée",
    result:
      "L’invitation reste en attente pendant 48 heures au maximum. Vous pouvez la révoquer ou la renouveler.",
    fix: "Si l’adresse appartient déjà à un membre, gérez ses accès dans Membres. Renouveler invalide le lien précédent.",
  },
  {
    id: "members",
    role: "admin",
    title: "Vérifier les membres d’une équipe",
    first:
      "Dans Membres, recherchez une personne par nom ou adresse e-mail. Affinez avec le filtre de rôle.",
    second:
      "Contrôlez les équipes, le rôle et l’état. Pour limiter la liste à une branche, ouvrez Structure, choisissez la branche puis Membres.",
    caption: "Membres et affectations dans Atlas",
    result:
      "Une même personne peut apparaître dans plusieurs équipes. Les membres suspendus restent identifiables.",
    fix: "Si la liste est vide, effacez la recherche et vérifiez l’organisation active.",
  },
  {
    id: "permissions",
    role: "admin",
    title: "Affecter, déléguer ou suspendre",
    first:
      "Dans Membres, choisissez Gérer les accès sur la ligne de la personne. Cochez les équipes et ouvrez Délégations de contribution pour choisir les audiences.",
    second:
      "Pour déléguer l’administration, choisissez Administrateur. Pour bloquer un accès, choisissez Suspendu dans État. Sélectionnez Enregistrer.",
    caption: "Rôle, état et affectations multiples de Léa",
    result:
      "La suspension s’applique immédiatement à cette organisation. Actif rétablit les accès. Une délégation seule ne donne aucun droit de lecture.",
    fix: "Vous ne pouvez ni vous suspendre ni changer votre propre rôle. Le rôle du responsable est protégé.",
  },
  {
    id: "settings",
    role: "owner",
    title: "Configurer le modèle et la langue",
    first:
      "Dans Organisation → Paramètres → Modèle de langage, choisissez le fournisseur et le modèle de génération approuvés.",
    second:
      "Si le fournisseur n’est pas encore connecté, saisissez sa clé API. Choisissez Enregistrer. Dans Identité et langue, mettez à jour le nom et la langue par défaut, puis Enregistrer.",
    caption: "Sélection du modèle avant la saisie de la clé",
    result:
      "Clé configurée confirme l’enregistrement. La clé ne s’affiche plus. Les préférences personnelles restent prioritaires.",
    fix: "Si aucun fournisseur n’est proposé, demandez à l’opérateur de vérifier les destinations autorisées.",
  },
  {
    id: "configured",
    role: "owner",
    title: "Détecter les modèles et tester la clé",
    first:
      "Ouvrez Paramètres. La liste montre les modèles approuvés que le fournisseur déclare accessibles à la clé enregistrée. Choisissez Actualiser pour relancer la détection. Pour changer de modèle, sélectionnez-le puis choisissez Enregistrer. Tester la connexion envoie un court message sans document, potentiellement facturé.",
    second:
      "Pour la rotation, sélectionnez Remplacer la clé, saisissez la nouvelle valeur et enregistrez. Pour désactiver la génération, choisissez Retirer la clé et confirmez.",
    caption: "Modèle détecté et commandes de vérification",
    result:
      "Le test réussi affiche Connexion réussie. La prochaine requête utilise la nouvelle clé ou reste désactivée après retrait.",
    fix: "Si la liste est vide, vérifiez les modèles autorisés avec l’opérateur. Si la lecture est refusée, testez directement le modèle choisi. Vérifiez séparément les droits de génération et les crédits du projet.",
  },
  {
    id: "provider-changed",
    role: "owner",
    title: "Reprendre un test après un changement de clé",
    first:
      "Dans Paramètres, choisissez Tester la connexion. Si une autre session modifie la clé ou le modèle pendant le test, le résultat de l’ancienne connexion est écarté.",
    caption: "Alerte après modification de la connexion pendant le test",
    second:
      "Choisissez Recharger les paramètres. Vérifiez le fournisseur, le modèle et la mention Clé configurée. Sélectionnez Actualiser puis Tester la connexion. Un nouveau test peut être facturé.",
    result: "Connexion réussie confirme le test avec les réglages actuels.",
    fix: "Si la clé a été retirée, vérifiez la décision avec le responsable avant de la remplacer. Si la session est fermée, reconnectez-vous.",
  },
  {
    id: "providers",
    role: "owner",
    title: "Connecter plusieurs fournisseurs",
    first:
      "Dans Paramètres → Fournisseurs, sélectionnez Génération chez OpenAI, Mistral ou Claude, ou Embedding chez OpenAI ou Mistral. Saisissez la clé dédiée puis choisissez Ajouter la clé.",
    caption:
      "Clés de génération enregistrées chez OpenAI et Claude, clé d’embedding chez Mistral",
    second:
      "Rouvrez l’usage coché, choisissez le Modèle à tester et sélectionnez Tester la connexion. Fermez la fenêtre. Dans Modèle de langage, choisissez le fournisseur connecté et le Modèle de génération puis Enregistrer.",
    result:
      "Chaque connexion reste disponible. Vous pouvez revenir à OpenAI sans ressaisir sa clé. Seul le modèle enregistré sert aux nouvelles réponses.",
    fix: "Si le test échoue, vérifiez l’accès du projet au modèle puis utilisez Remplacer la clé sur la connexion concernée. Retirer la clé bloque cet usage s’il est actif. Aucun autre fournisseur ne prend le relais.",
  },
  {
    id: "org-index",
    role: "owner",
    title: "Choisir l’embedding de l’organisation",
    first:
      "Dans Paramètres → Modèle d’embedding, sélectionnez le Fournisseur d’embedding et le Modèle d’indexation. Si nécessaire, choisissez Ajouter la clé pour connecter cet usage séparément.",
    caption: "Sélection de mistral-embed avant la confirmation du changement",
    second:
      "Choisissez Changer de modèle. Vérifiez la destination des passages et des questions, puis sélectionnez Appliquer ou, si des documents sont déjà publiés, Réindexer les documents. Le fournisseur peut facturer ce traitement.",
    result:
      "La recherche conserve le modèle précédent jusqu’à la fin de la réindexation. Les imports et remplacements reprennent après la bascule. Le modèle de génération reste inchangé.",
    fix: "Utilisez Annuler la réindexation pour conserver le modèle actuel. En cas d’échec, vérifiez la clé dédiée et relancez le changement. Pour rétablir le modèle partagé, sélectionnez Par défaut sur la plateforme s’il est disponible.",
  },
  {
    id: "abstention",
    role: "member",
    title: "Comprendre une absence de réponse",
    first:
      "Si l’assistant ne trouve pas de réponse, vérifiez le périmètre sous la question. Aucun élargissement automatique n’est effectué.",
    second:
      "Dans Documents, vérifiez que la source attendue est prête. Revenez dans Assistant et précisez la question.",
    caption: "Abstention après retrait de l’équipe API",
    result:
      "Aucune valeur ni référence n’est inventée. Une erreur de modèle affiche un message distinct.",
    fix: "Si le document manque, demandez à son contributeur de vérifier l’audience. En cas d’incident de service, réessayez ultérieurement.",
  },
  {
    id: "status",
    role: "public",
    title: "Résoudre un problème de connexion",
    first:
      "En cas d’indisponibilité, ouvrez la page d’état via le lien ci-dessous.",
    second: "Sélectionnez Vérifier à nouveau.",
    caption: "État de disponibilité du service",
    result: "Service disponible confirme l’accès à l’application et à sa base.",
    fix: "Pour comprendre un code HTTP, ouvrez Guide API et recherchez le code, par exemple 401. Pour retrouver une commande, ouvrez Interface et API et saisissez son libellé. Si l’incident persiste, signalez l’heure et le message à l’administrateur, sans mot de passe, clé ou lien d’invitation.",
  },
];
export const en: Task[] = [
  {
    id: "accept",
    role: "public",
    title: "Accept an invitation",
    first:
      "Open your private link within 48 hours. Check the organization name and your email.",
    second:
      "Enter your full name and a password of at least 12 characters. For an existing account, use your current password. Select Join.",
    caption: "Invitation to join Atlas",
    result: "Your new organization opens. The link can no longer be used.",
    fix: "If the link expired, ask an administrator to renew it. No email is sent automatically.",
  },
  {
    id: "login",
    role: "member",
    title: "Sign in and select an organization",
    first: "Open the application. Enter your email address and password.",
    second:
      "Select Sign in. Choose the organization in the top left selector. On mobile, open navigation first.",
    caption: "Signing in with an existing account",
    result:
      "Only the selected organization appears. Open My access to check your teams. Sign out on shared devices.",
    fix: "If your session expires or you changed your password elsewhere, sign in again. Check the organization and your teams in My access before resuming. If an organization is missing, ask your administrator to verify your membership and invited address.",
  },
  {
    id: "scope",
    role: "member",
    title: "Choose a scope",
    first:
      "Open Assistant. In Scope, Global covers accessible documents at Atlas. For Léa this includes the common directory, engineering procedure, API incidents and sales schedule.",
    second:
      "Select Branch · Ingénierie for just the procedure and incidents. Select Team · API to query only this team’s publications.",
    caption: "Question restricted to Léa’s API team",
    result:
      "Changing the scope starts a new conversation. The scope stays visible below your question. Léa cannot see procedures for Réseau or a separate organization also named Atlas. In the Boucle d’Ouest demo, try “À quelle heure part la tournée KER-17 ?” in Team · Tournées et quais. Open the TRN-01 citation to verify the 07:10 departure.",
    fix: "If a team has moved, refresh My access and check its branch. If you have left the team, a grant alone cannot give you access to its documents.",
  },
  {
    id: "selection",
    role: "member",
    title: "Ask about specific documents",
    first:
      "In Assistant, choose Branch · Ingénierie, then Documents below your question. On mobile, tap the two-page icon. Only readable, published documents appear.",
    second:
      "Search for “incident”, check Gestion des incidents, clear the search and check Procédure d’escalade. Review the titles under Selection (2) and choose Apply.",
    caption:
      "Two checked documents in the Ingénierie branch with their audience and published version",
    result:
      "The assistant searches the published versions of the selected documents only. The conversation remembers up to 50 documents. Changing the selection keeps your draft question and starts a new conversation.",
    fix: "If access changes, reopen Documents and choose Uncheck all to rebuild your selection. Entire scope removes the restriction. Deleting a selected document deletes the associated conversations.",
  },
  {
    id: "answer",
    role: "member",
    title: "Get a first answer",
    first:
      "In Assistant, choose Team · API. Enter “What is the response time for a P1 incident?” in Your question.",
    second:
      "Press Enter or select Send question. Use Shift + Enter for a line break.",
    caption: "P1 response time with a numbered reference",
    result:
      "The 15-minute response time is followed by [1]. For a decision, describe the situation and the constraint you need to meet. To compare offers, name both and specify the measure. For example, ask “Is the monthly fee for the Studio plan lower than the monthly fee for the Office plan?” Check the period and unit in each citation. For a conditional offer, state whether you qualify. If an excerpt lists two references, read the row with the requested code. If the version matters, give its full number, such as 12.3.8. To distinguish sections with the same name, include their exact reference. If a sentence continues in another citation, open both. Check that the threshold applies to the site or team in question. When the answer compares several facts, open the reference for each one. To choose a time slot, check the repair duration and then the opening window of the room. If the durations match, check whether the rule allows work to end at closing time. If two sources disagree, compare both values and their references.",
    fix: "If the model is unavailable, keep your question and retry. If it is not configured, contact your organization owner.",
  },
  {
    id: "research",
    role: "member",
    title: "Compare rules with Deep Think",
    first:
      "In Assistant, keep Auto to let the model choose. For a direct question, choose Fast. To cross-check documents, select Deep Think under Answer mode and send your question.",
    second:
      "Click the Deep Think line or press Enter. Review the plan, each agent’s attempts and sources. Cancel research stops an ongoing search.",
    caption: "Two agents check P1 and P2 response times in the selected scope.",
    result:
      "The line updates in place and returns collapsed on reload. Open [1] to check the P1 response time. Check the publication and version for each cited response time. If your question includes a time range or threshold, check that the cited passage covers the full condition. For a comparison, give the location, period or project alongside each option. Open the citations and check that each condition applies to the correct option. Check that the conclusion accounts for exceptions. If the answer remains partial, specify the missing condition or add the document that describes it to your selection. If you ask for one specific detail and the evidence is missing, the assistant may abstain even if it found the right record. Public guidance links to the publisher. Internal rules take precedence.",
    fix: "If the log shows a retry, let the search continue without resending the question. If a response time remains open, specify the policy or edition. Unavailable public sources are flagged. If Auto cannot decide, the chat uses Fast.",
  },
  {
    id: "reference-source",
    role: "member",
    title: "Check an exact reference",
    first:
      "In Assistant, choose the scope containing the Atlas record. Enter “What is the P1 delay for REF-4260?” in Your question and press Enter.",
    second:
      "Open [1]. Compare the full reference in the title with the code you requested, then check the figure, its sign and its unit in the passage. For a price, check the currency too.",
    caption:
      "The title identifies record REF-4260. The passage gives 20 minutes for a P1 incident.",
    result:
      "The title or section may contain the code. Check that the response time in the passage matches the right priority. If P1 and P2 share a line, use the value associated with P1.",
    fix: "After an abstention, check the full code, scope and version. Ask about one priority at a time. If the line is still ambiguous, open the original file in Documents.",
  },
  {
    id: "source",
    role: "member",
    title: "Verify a citation",
    first: "Find the numbered reference beside the value you want to check.",
    second:
      "Select [1] or move to the reference with Tab and press Enter. Compare the title, version, page or section and passage text. Choose Download file for the original.",
    caption: "Exact passage on page 2 of the Gestion des incidents PDF",
    result:
      "Page 2 confirms the response time. When available, the method under the title distinguishes native text, optical recognition, a correction and an article. Use Back on mobile or Escape to return to the answer.",
    fix: "If the source is unavailable, check your organization and teams in My access. In Documents, check the published version and ask again. Losing access hides answers that relied on this source.",
  },
  {
    id: "history",
    role: "member",
    title: "Find a private conversation",
    first:
      "Open Assistant and select History. The active organization’s conversations appear newest first.",
    second:
      "Select a question to resume in its original scope. To remove it, choose Delete on its row and confirm.",
    caption: "Léa’s private question history",
    result:
      "The conversation keeps its original scope, including the selected folders and documents. When a source is replaced or becomes unavailable, answers that rely on it disappear.",
    fix: "Check your organization and teams in My access. If the version changed, select the source again in Documents and ask the question again. Deletion is permanent.",
  },
  {
    id: "answer-recovery",
    role: "member",
    title: "Recover an answer after a connection loss",
    first:
      "In Assistant, check the scope and selected documents. Enter your question and press Enter.",
    second:
      "If the answer does not arrive after a connection loss, leave the question and selection unchanged. Wait a few seconds and press Enter again.",
    caption:
      "The question stays in the input with the selected team and document.",
    result:
      "If the answer was saved, the same exchange appears once. Open its citation to check the source.",
    fix: "If you left the page, open History. If a source is no longer available, check My access. For a fresh request, choose New conversation and check the scope.",
  },
  {
    id: "upload",
    role: "contributor",
    title: "Upload documents",
    first:
      "In Documents, choose Upload. Select the exact audience. You must belong to it and have contribution rights. Administrators may publish common documents.",
    second:
      "Open Supported formats and choose files up to 8 MiB each. For PDFs or images over 8 MiB, open Import center. Check the audience and choose Upload.",
    caption: "Two files for the API team",
    result:
      "Each file moves from Pending to Indexing. A ready version is searchable.",
    fix: "If Upload is missing, ask your administrator to check the grant. For a rejected transfer, follow the next procedure.",
  },
  {
    id: "integrity",
    role: "contributor",
    title: "Retry a rejected transfer",
    first:
      "Find the rejected file in the upload dialog. If the received file differs from the original, open your local copy and check its contents.",
    second:
      "If your copy is intact, keep the selection and choose Retry uploads. The number in parentheses shows how many files will be sent again. Files marked Received have already been submitted.",
    caption: "The PDF needs another upload. The Markdown file was received.",
    result:
      "Only rejected files are sent again. The audience stays the same and previously received documents are not duplicated.",
    fix: "If the issue persists, select only a trusted copy of the rejected file. If an integrity check fails during indexing or download, open Actions and choose Replace file. If you lack this permission, contact a contributor.",
  },
  {
    id: "upload-recovery",
    role: "contributor",
    title: "Recover an unconfirmed upload",
    first:
      "If you lose the connection during Upload or Replace file, leave the dialog open. When you reconnect, look for Upload unconfirmed and check the file name.",
    second:
      "Choose Retry uploads without selecting the file again. Once received, open Actions on the document and check the version number.",
    caption: "The replacement for Astreinte.md is awaiting confirmation",
    result:
      "If the server already received the file, you recover the same version. Otherwise the transfer restarts from the beginning and creates a single version.",
    fix: "If you closed the dialog, check versions and Import center before uploading again. After an audience change, have your access checked.",
  },
  {
    id: "library",
    role: "member",
    title: "Track indexing and open a document",
    first:
      "In Documents, search by title and filter by scope or status. Wait for Ready. If In review appears, a contributor must approve the version first.",
    second:
      "Select a title to read passages and Download file. Open Actions for versions. Contributors can choose Rename and Save.",
    caption: "Atlas library with audiences, statuses and versions",
    result:
      "Only accessible publications appear. The preview uses the published version.",
    fix: "If the list is empty, clear your search and check the filter. For a failure, open Actions.",
  },
  {
    id: "failure",
    role: "contributor",
    title: "Retry or replace a file",
    first:
      "In Documents, open Actions on the failed row. For a temporary incident, restore the service and select Retry.",
    second:
      "If no text was detected, ask the owner to check OCR settings. Choose Replace file, select a clear scan or a file with text and confirm with Replace file.",
    caption: "Version 2 failed and version 1 is still published",
    result:
      "Replacement preserves the audience. The new version becomes available only after successful indexing.",
    fix: "Check format, size and the text layer. If the embedding service is unavailable, contact the operator.",
  },
  {
    id: "capture-policy",
    role: "owner",
    title: "Choose when to review scans",
    first:
      "In Settings, open OCR and review. Select Enable local recognition. Under Document languages, choose Automatic, Français, English or Français + English. Set the number of pages per file.",
    second:
      "Under Review before publication, select All versions with OCR and choose Save rules. To review only uncertain scans, select Below the confidence threshold and enter a percentage.",
    caption: "Local recognition and review rules saved for Atlas",
    result:
      "The rule applies to future extractions for this organization. In Diagnostics, open Page report. Automatic followed by FR+EN indicates a retained bilingual reading. The default threshold is 80 out of 100. All versions includes files with no OCR.",
    fix: "If indexing is in progress, wait for it to finish. If the OCR engine is unavailable, ask support to check the language packs. Once fixed, select Retry on the failed version and verify the pages. Split large scans into smaller files.",
  },
  {
    id: "scan-adjusted",
    role: "contributor",
    title: "Review a faint or noisy image",
    first:
      "In Documents, choose Review text on Response time. On mobile, select Original region. Check the page before comparing.",
    second:
      "Choose Show adjusted view. Check P1 and 15 minutes against the transcript. Select Show original to return to the original pixels.",
    caption:
      "The adjusted view enhances contrast and reduces noise without changing the original.",
    result:
      "An adjusted reading requires review even with a high score. Check the other passages, save any necessary corrections and choose Approve version.",
    fix: "If the text is still unreadable, ask for a better scan. Noise reduction can erase thin strokes.",
  },
  {
    id: "scan-adjusted-source",
    role: "member",
    title: "Verify a citation from a hard-to-read scan",
    first:
      "In Assistant, open the Response time citation. Check the title, version, page and outlined region.",
    second:
      "Choose Show adjusted view, then Enlarge region if needed. Check the 15 minutes against the quoted text.",
    caption:
      "The citation and adjusted view show the same region. Show original restores the initial display.",
    result:
      "Check the value, then press Escape to return to the answer. Download file preserves the original quality.",
    fix: "The option is available only for passages that needed adjustment during recognition. If the image no longer opens, check your access and the current publication.",
  },
  {
    id: "uncertain-value",
    role: "contributor",
    title: "Check a date, amount or reference",
    first:
      "In Documents, choose Review text on Atlas invoice. For multiple flagged passages, use Passages by lowest score. A line score can hide an incorrectly read word.",
    second:
      "In Transcript, choose Date 14/02/2026. Check the selection in Recognized text against the Original region. On mobile, switch between the two views.",
    caption:
      "The date scores 91 out of 100 and the line scores 95. With a threshold of 93, the date triggers review.",
    result:
      "If correct, continue reviewing. Otherwise, edit the passage, select a Reason for correction and choose Save correction. Check each line before choosing Approve version.",
    fix: "If a value is unreadable, choose Reread pages or ask for a clearer original. Even a high score can be wrong.",
  },
  {
    id: "scan-review",
    role: "contributor",
    title: "Review and correct a scan",
    first:
      "In Documents, filter by In review and choose Review text. Use Tab and Enter on the keyboard. Browse regions using Next or Go to passage. On mobile, switch between Original region and Transcript without losing your edits.",
    second:
      "Check numbers and names against the scan. Edit Recognized text, choose a Reason for correction and select Save correction. Repeat for other regions and choose Approve version after reviewing all passages. Confirm your choice.",
    caption: "Reviewing passage two and saving the correction before approval",
    result:
      "The approved text is indexed. The original stays intact. The previous publication stays available until indexing finishes.",
    fix: "If the page is illegible, choose Reject and confirm, then replace the file. If there is a conflict, copy your text, choose Discard edit and compare with the latest revision.",
  },
  {
    id: "correction-recovery",
    role: "contributor",
    title: "Recover a correction after a disconnect",
    first:
      "If No response received appears in Review text, keep the dialog open. Check the passage, your text and the selected reason.",
    second:
      "Without changing your input, select Save correction again. Then open Correction history and compare Before and After.",
    caption: "Passage 2 and its reason remain visible after a disconnect",
    result:
      "The history shows a single correction for this request. You can continue reviewing.",
    fix: "If a different revision appears, compare the latest text and history before making a new edit. Complete your review before approving the version.",
  },
  {
    id: "correction-history",
    role: "contributor",
    title: "Trace a correction back to the scan",
    first:
      "After Save correction, open Correction history in Review text. After publication, open Documents, Import center, Indexing activity and the version diagnostics, then choose the same command.",
    second:
      "Use Older correction or Newer correction. Compare Before and After against the Original region. Select Enlarge region to check an amount or a reference.",
    caption:
      "On page 4, Léa restored the space before the unit. The original, reason and date let you check this correction.",
    result:
      "Every saved edit has its own revision. Escape returns to the passage or diagnostics. Citations show the approved reading and flag the correction.",
    fix: "If the button is missing, check the version and your contribution rights in the original audience. Earlier versions cannot reconstruct past edits. No reason recorded identifies a change submitted without a detailed reason.",
  },
  {
    id: "scan-source",
    role: "member",
    title: "Check an answer against a scan",
    first:
      "In Documents, select Intervention Atlas, choose Ask about selection and request the response time for a P1 incident. Open citation [1].",
    second:
      "Compare the passage and the outlined text in the original region. Choose Enlarge region to check the numbers.",
    caption:
      "Corrected citation, version and highlighted region on the original page",
    result:
      "The page number and region match the published version. Corrected text marks a human edit.",
    fix: "If in doubt, choose Download file to read the context. If the citation disappears, check your organization and access, then ask again about the current version.",
  },
  {
    id: "gif-source",
    role: "member",
    title: "Check the time shown in a GIF animation",
    first:
      "In Documents, select Atlas · GIF, choose Ask about selection and ask “P1 response time?”",
    second:
      "Choose Open source 1. Compare the passage with the region on page 3. Use Enlarge region if needed.",
    caption:
      "The third frame reads “P1 sous 15 minutes”. The blank second frame still counts toward page numbers.",
    result:
      "Each frame in one cycle of the GIF has its own page number, regardless of duration.",
    fix: "If there is no region, check whether the file was published in preview-only mode. Ask the contributor to check the frames in Page report.",
  },
  {
    id: "tiff-source",
    role: "member",
    title: "Find a line in a TIFF",
    first:
      "In Documents, select the published Astreinte Atlas file. Choose Ask about selection and ask for the P1 response time.",
    second:
      "Open citation [1]. Check the 15 minutes against the outlined region on page 3. Select Enlarge region if needed.",
    caption:
      "The reference opens page 3 in the TIFF even though the text belongs to the second passage.",
    result:
      "The region faces the reading direction. Its page number matches the original file.",
    fix: "If the location is missing, check the active version and selection. Ask a contributor to inspect the file report.",
  },
  {
    id: "reread-mode",
    role: "contributor",
    title: "Reread an excluded page",
    first:
      "In Documents, choose In review on API on-call. Save any correction in progress and choose Reread pages.",
    second:
      "Tick Page 3. In Reading mode, choose Force OCR. Select Français under Document languages.",
    caption: "Only page 3 of the PDF will be reread in French.",
    result:
      "Choose Start reading. You can close the window. The current publication remains available and the reading is offered for 24 hours from the request.",
    fix: "If the action is missing, check for a review and a complete page report. After a limit error, choose Retry, then select fewer pages or use Automatic.",
  },
  {
    id: "reread-compare",
    role: "contributor",
    title: "Compare and choose a transcription",
    first:
      "When In review reappears, open the review and choose Compare readings. For multiple pages, use the page list to check each one.",
    second:
      "Compare Text in review and New reading with the image. On page 3, check that Annexe A is present in the original.",
    caption:
      "The current text omits page 3. OCR proposes Annexe À. The original shows an A without an accent.",
    result:
      "Choose Apply reading then Confirm choice to replace the text of the selected pages, including their corrections. Other pages and history are retained. In passage 2, change À to A, choose a reason and select Save correction before approving the version.",
    fix: "For a less reliable result, choose Keep current text then Confirm choice. A reading leaving no usable passages is refused. Reopen the review after expiry or a concurrent change.",
  },
  {
    id: "scan-recovery",
    role: "contributor",
    title: "Recover a scan with no text",
    first:
      "In Documents, open the failed Atlas shift file and choose Processing. If OCR was off, check the page report.",
    second:
      "Choose Reread pages at the bottom of the report. Choose Retry only to use the organization’s settings again.",
    caption:
      "Reread selected pages with a different reading mode while keeping the organization’s settings.",
    result:
      "Tick Page 1, choose Force OCR and Start reading. Open Review text then Compare readings within 24 hours. Check the 15 minutes against the original, choose Apply reading then Confirm choice. Check the passages before approving the version.",
    fix: "If the proposed text is unusable, choose Discard reading and confirm. Read the page again in another language. A blank page or a rejected file requires a better original.",
  },
  {
    id: "review-copy",
    role: "contributor",
    title: "Correct a published document",
    first:
      "In Documents, open API on-call and choose Processing. Select Correct transcript at the bottom of the report.",
    second: "Check the title and source version. Choose Prepare review.",
    caption: "Version 1 remains published while the system prepares version 2.",
    result:
      "Open In review. Check the text against the original and correct OCR passages or choose Reread pages. Approve the new version separately. The publication changes after indexing.",
    fix: "If the action is missing, check your contributor access and latest version. Complete any open review. For a legacy file without a complete report, upload a new version.",
  },
  {
    id: "partial-review",
    role: "contributor",
    title: "Approve a partial reading",
    first:
      "In Documents, choose In review and compare the extracted passages with the file. Identify the excluded pages. Open Page report in Diagnostics to understand why they are missing.",
    second:
      "If the passages remain useful without those pages and readers should see the entire original, choose Approve version. Check the list and tick the confirmation box.",
    caption:
      "Page 3 remains in the PDF and will be excluded from search. The blank page does not appear on this list.",
    result:
      "Choose Approve partial reading. The previous publication remains active until indexing finishes. The new one lists the excluded pages in its details and in answers.",
    fix: "If a missing page is essential or contains information that must be removed, choose Reject and replace the file. After a concurrent edit, reopen the review and check the passages.",
  },
  {
    id: "partial-source",
    role: "member",
    title: "Check the limits of an answer from a partial source",
    first:
      "In Documents, select API on-call and choose Ask about selection. Ask for the P1 response time. Read the list of excluded pages under the answer.",
    second:
      "Open citation [1]. Check the response time on page 1. Page 3 was excluded from search and may contain more details.",
    caption:
      "The source confirms 15 minutes on page 1 and warns that page 3 still needs checking.",
    result:
      "Choose Download file to check the excluded pages. The original includes all pages. The warning remains visible in the conversation.",
    fix: "If a missing page could change the response time, ask the contributor for a readable version before acting on the answer.",
  },
  {
    id: "dita-links",
    role: "member",
    title: "Check the topic linked from a map",
    first:
      "In Assistant choose Global and ask “France P1 support delay?” after the Guide map and the support topic have been published in the same Atlas batch.",
    second:
      "Choose Open source 1. Under Batch references open support, then choose View section in the topic.",
    caption:
      "Line 11 of the map says 15 minutes. Line 14 of the topic confirms 15 min next to ticket INC-0427.",
    result:
      "Compare both texts and versions. Following a reference leaves the answer and its sources unchanged.",
    fix: "If no reference appears, check whether both documents are in the selection. After a replacement ask the contributor to import the current map and topics together.",
  },
  {
    id: "dita-map",
    role: "member",
    title: "Find a delay in a DITA map",
    first:
      "In Documents select Support · DITAMAP, choose Ask about selection and ask “France P1 support delay?”",
    second:
      "Choose Open source 1 then View section. Look for Atlas › France, the DITA map label and #fr on line 11.",
    caption:
      "The map shows a 15-minute delay for France and the nearby ticket INC-0427.",
    result:
      "The evidence covers the navigation title supplied by the map. Check the original topic before following the procedure.",
    fix: "If the map only contains paths, ask the contributor to add explicit titles or publish the topics.",
  },
  {
    id: "xml-element",
    role: "member",
    title: "Check a repeated XML value",
    first:
      "In Documents select Support · XML, choose Ask about selection and ask “France P1 support delay?”",
    second:
      "Choose Open source 1 then View section. Check the France heading, the path through zone[3] and lines 12 to 13.",
    caption:
      "The third zone contains the 15-minute delay and ticket INC-0427. The name in braces identifies the namespace of the delay.",
    result:
      "Compare the number in brackets to the original position, counting from 1. Hidden elements count toward that position. Their values remain excluded from the preview.",
    fix: "If the path is missing, ask the contributor for a new XML version. Redact private data and export the values without stylesheets or external includes.",
  },
  {
    id: "source-code",
    role: "member",
    title: "Find a function in a source file",
    first:
      "In Documents select Support · PY, choose Ask about selection and ask “France P1 support delay?”",
    second:
      "Choose Open source 1 then View code. Read the function name and line range. Check the duration and ticket in the highlighted text.",
    caption:
      "The support_france function covers lines 6 and 7. Ticket INC-0427 has a 15-minute response time.",
    result:
      "Choose Back to excerpt to check the version. Comments are excluded. The excerpt does not prove that the program ran.",
    fix: "If the declaration is missing, check the extension and syntax in Check a format. Request a complete excerpt with secrets removed before importing again. The original can contain comments.",
  },
  {
    id: "log-event",
    role: "member",
    title: "Check a log event",
    first:
      "In Documents select Support · LOG, choose Ask about selection and ask “France P1 support delay?”",
    second:
      "Choose Open source 1 then View event. Check the ticket, duration and team in the highlighted lines.",
    caption:
      "Event 2 covers lines 5 to 7. INC-0427 gives 15 minutes for France and the team in Lyon.",
    result:
      "Choose Back to excerpt to check the version. Two events can have the same timestamp. Compare their identifiers.",
    fix: "If a message seems incomplete, check indented lines in a plain text export without colors. Remove secrets and personal data before import, including for preview only.",
  },
  {
    id: "data-record",
    role: "member",
    title: "Find a value in a JSONL export",
    first:
      "In Documents select Support · JSONL, choose Ask about selection and ask “France P1 support delay?”",
    second:
      "Choose Open source 1 then View section. Check Record 2 and the path /Atlas France/Support P1.",
    caption:
      "Record 2 associates 15 minutes and ticket INC-0427 with France. The Belgian response time stays in the first record.",
    result:
      "Choose Back to excerpt to check the version. For a single JSON file follow the path and line. List indices start at zero.",
    fix: "If a key is missing, check the export and record number. Request JSONL with one JSON value per line, no blank lines and no duplicate keys in an object.",
  },
  {
    id: "data-path",
    role: "member",
    title: "Check a configuration key",
    first:
      "In Documents select Support · YAML, choose Ask about selection and ask “France P1 support delay?”",
    second:
      "Choose Open source 1 then View section. Check the highlighted value’s path, its source line and the neighboring ticket.",
    caption:
      "Line 6 at /Atlas France/Support P1 gives 15 minutes. Ticket INC-0427 is in the same section.",
    result:
      "Choose Back to excerpt. YML, TOML and INI also show the path and lines. Within a segment ~1 means slash and ~0 means tilde.",
    fix: "If a YAML tag or alias prevents reading, ask for a standalone export. Remove secrets before import. Preview only still shows key values.",
  },
  {
    id: "adoc-section",
    role: "member",
    title: "Check an AsciiDoc procedure",
    first:
      "In Documents select Support · ADOC and choose Ask about selection. Ask “France P1 support delay?”",
    second:
      "Choose Open source 1 then View section. Check the country, reference INC-0427 and both instructions below it.",
    caption:
      "Block 6 on line 14 gives 15 minutes for France. The quote on line 24 gives the retention period.",
    result:
      "Choose Back to excerpt to verify the version. The .adoc and .asciidoc extensions use the same references. In a simple table, check the cell address and source line.",
    fix: "If the page depends on included files or attributes, ask for a verified standalone export. Comments can remain in the downloaded file.",
  },
  {
    id: "rst-section",
    role: "member",
    title: "Find a reStructuredText section",
    first:
      "In Documents select Support · RST and choose Ask about selection. Ask “France P1 support delay?”",
    second:
      "Choose Open source 1 then View section. Check the Atlas France › Escalade path and the highlighted line.",
    caption:
      "Line 15 gives the 15-minute response time. The Escalade heading and underline occupy lines 12 and 13.",
    result:
      "Choose Back to excerpt to return to the version. The INC-0427 link appears as a label. Code is shown as plain text.",
    fix: "If steps are missing, check the heading and file lines with the contributor. Request a verified export for procedures spread across multiple files.",
  },
  {
    id: "web-section",
    role: "member",
    title: "Check an instruction in an imported web page",
    first:
      "In Documents select Support · HTML. Choose Ask about selection and ask “France P1 support delay?”",
    second:
      "Choose Open source 1 and then View section. Check the country above the excerpt and read the two steps that follow.",
    caption:
      "Block 6 on line 11 gives 15 minutes for France. The list and the quote on line 19 belong to the same Escalade subsection.",
    result:
      "Choose Back to excerpt to check the version. HTM and XHTML pages use the same references. Line numbers refer to the source file regardless of screen width.",
    fix: "The preview skips scripts, images and linked pages. If the instruction depends on them or on an external style sheet, ask the contributor for a verified static copy.",
  },
  {
    id: "epub-section",
    role: "member",
    title: "Distinguish two chapters in an EPUB book",
    first:
      "In Documents select Support · EPUB. Choose Ask about selection and ask “France P1 support delay?”",
    second:
      "Choose Open source 1 and then View section. Locate Chapter 2 and check reference INC-0427 below the 15-minute response time.",
    caption:
      "The highlighted passage is on line 11 of the second chapter. The first uses the same subheading for a different instruction.",
    result:
      "Choose Back to excerpt to check the book and its version. Chapter numbers follow reading order, skipping navigation and non-linear supplements.",
    fix: "If the number differs from your e-reader’s page number, look for the heading and reference within the specified chapter. Ask for a paginated copy if in doubt.",
  },
  {
    id: "markdown-section",
    role: "member",
    title: "Check an instruction in Markdown",
    first:
      "In Documents select Support · MD. Choose Ask about selection and ask “France P1 support delay?”",
    second:
      "Choose Open source 1 and then View section. Check the line number and the Escalade subheading under Atlas France.",
    caption:
      "The 15-minute response time is highlighted at line 11. The INC-0427 label, two instructions and the quote on line 19 provide context.",
    result:
      "Choose Back to excerpt to check the version. For a table the source gives the cell address and the source line of the row in the file.",
    fix: "The reader skips images and link targets. For a missing instruction, report the heading and relevant lines to the contributor. Request a verified copy before sharing an original with comments.",
  },
  {
    id: "txt-section",
    role: "member",
    title: "Find an instruction in a text file",
    first:
      "In Documents select Support · TXT. Choose Ask about selection and ask “France P1 support delay?”",
    second:
      "Choose Open source 1 and then View section. Check the Atlas France › Escalade path and line 11.",
    caption:
      "Line 11 gives the 15-minute response time. Line 13 gives the reference INC-0427. The Belgian chapter uses the same subheading.",
    result:
      "Use Back to excerpt to isolate the instruction. If you have file access, open the same version in an editor with line numbers.",
    fix: "A long block can span several lines. Look for the highlighted passage. For older documents without line numbers, ask a contributor to upload a new version.",
  },
  {
    id: "latex-section",
    role: "member",
    title: "Find the lines of a LaTeX source",
    first:
      "In Documents select Support · TEX. Choose Ask about selection and ask “France P1 support delay?”",
    second:
      "Choose Open source 1 and then View section. Check the Atlas France › Escalade path and block 6.",
    caption:
      "Lines 13 and 14 give the 15-minute response time. The note on line 14 gives the reference INC-0427.",
    result:
      "Choose Back to excerpt to isolate the sentence. To check the file in an editor, use the version number and the line range for the block.",
    fix: "If you cannot download the original, check the text of the section. For an unsupported formula ask the contributor for a verified PDF.",
  },
  {
    id: "diagram-vsdx",
    role: "member",
    title: "Check the page and shape in Visio",
    first:
      "In Documents select Atlas · VSDX. Choose Ask about selection and ask “France P1 support delay?”",
    second:
      "Choose Open source 1. Find Page 2 · Shape 5 and check the label under Atlas / Support · FR.",
    caption:
      "Shape 5 gives 15 minutes for France. On the first page, shape 5 gives 45 minutes for Belgium.",
    result:
      "Choose Enlarge region to read the response time in context. Keep the version and page number with the shape ID to find it again.",
    fix: "If the preview is restricted, check the quoted text. If a field or shape is missing, ask the contributor for a verified PDF export.",
  },
  {
    id: "diagram-drawio",
    role: "member",
    title: "Compare two Draw.io pages",
    first:
      "In Documents select Atlas · Draw.io. Choose Ask about selection and ask “France P1 support delay?”",
    second:
      "Choose Open source 1. Verify Page 2 · Shape response and compare the outlined label with the Atlas / Support · FR heading.",
    caption:
      "Shape response on page 2 gives 15 minutes. On the first page, the same ID refers to Belgium.",
    result:
      "Choose Enlarge region to read the instruction. To share the reference, include the document, version and page.",
    fix: "If the page is missing, ask the contributor to check visible layers and supply a verified PDF export. In preview-only mode check the published transcript.",
  },
  {
    id: "diagram-svg",
    role: "member",
    title: "Find an instruction in an SVG diagram",
    first:
      "In Documents select Atlas · SVG, choose Ask about selection and ask “France P1 support delay?”",
    second:
      "Choose Open source 1. Locate shape fr-escalation under Page 1 and check the outlined label in the diagram.",
    caption:
      "The outline marks the French branch and its 15 minutes. The Belgian branch just above gives 45 minutes.",
    result:
      "Choose Enlarge region to read the detail. Press Shift + Tab to return to the image and use the arrow keys to inspect the diagram.",
    fix: "If the image is restricted, check the quoted label and version. If a label is missing from search, ask the contributor for a readable PDF export.",
  },
  {
    id: "pdf-scan-review",
    role: "contributor",
    title: "Review a scanned price",
    first:
      "In Documents upload the Atlas · Scan PDF. If the report requires approval, choose Review text.",
    second:
      "Select passage 44. Compare the amount and currency for cell B2 with Original region. On mobile switch from Transcript to Original region.",
    caption:
      "Table 2 on page 2 gives 149 € HT. The same address occurs in the other tables.",
    result:
      "Check flagged values, row labels and column headings. Save each correction, choose Approve version and confirm. Label changes apply to the corresponding cells.",
    fix: "If the table remains hard to read or has no address, request a clear, straight scan with complete borders and headings. Leave uncertain amounts unapproved.",
  },
  {
    id: "pdf-scan-price",
    role: "member",
    title: "Verify an amount in a scanned quote",
    first:
      "In Documents select Atlas · Scan, choose Ask about selection and ask “What is the Pro France price for 2026?”",
    second:
      "Choose Open source 1. Check the page, table and year, then compare 149 € HT with the outlined region.",
    caption:
      "Cell B2 in table 2 is on physical page 2. Both pages have the label T-04.",
    result:
      "Choose View row to check that Pro France and 12 mois belong to the same price.",
    fix: "In preview-only mode check the published row. If the figures or the year differ from the original, report the version, page, table and cell to the contributor.",
  },
  {
    id: "pdf-field",
    role: "member",
    title: "Read a PDF form value",
    first:
      "In Documents select Support Atlas. Choose Ask about selection and ask “France P1 support delay?”",
    second:
      "Choose Open source 1. Compare the label and value against the outlined field. Choose Enlarge region for a closer look.",
    caption:
      "Page 2, labeled S-02, gives a 15-minute response time for France.",
    result:
      "The label comes from printed text. The Belgian response time stays on its own page. A checkbox indicates whether the option is selected.",
    fix: "For missing values, ask the contributor for a PDF copy with printed and verified fields. Preview only provides the text to readers. Protect originals containing private fields.",
  },
  {
    id: "pdf-table",
    role: "member",
    title: "Check a price in a PDF table",
    first:
      "In Documents select Atlas Pro. Choose Ask about selection and ask “What is the Pro France price for 2026?”",
    second:
      "Choose Open source 1. Compare the heading, product and B2 value with the highlighted region.",
    caption: "On page 2, table 2 lists 149 € HT for Pro France in 2026.",
    result:
      "The citation distinguishes physical pages even when the T-04 label repeats.",
    fix: "With preview only, check the text and ask the contributor to verify the image.",
  },
  {
    id: "pdf-row",
    role: "member",
    title: "Check the term attached to a price",
    first: "In the Pro France price answer, choose Open source 1.",
    second: "Choose View row. Locate B2 in A2:C2 and read the term in C2.",
    caption: "The three cells give Pro France, 149 € HT and 12 mois.",
    result:
      "The row stays within this table on this page. Choose Back to cell to isolate the price.",
    fix: "If View row is missing, check the page in the authorized PDF. Incomplete or scanned grids may give an excerpt without an address.",
  },
  {
    id: "pdf-columns",
    role: "member",
    title: "Find the right column in a PDF",
    first:
      "In Documents select Permanence Atlas. Choose Ask about selection and ask “France P1 support delay?”",
    second:
      "Choose Open source 1. Read the physical page number, label and column above the excerpt. Check INC-0427 against the highlighted region.",
    caption:
      "Page 2 is labeled A-12. Its second column gives 15 minutes for France.",
    result:
      "Choose Enlarge region to check the figure. The Belgian column has its own response time.",
    fix: "If a label is missing or repeated, use the physical page number. With preview only, check the excerpt and ask a contributor to verify the image.",
  },
  {
    id: "mixed-pdf",
    role: "contributor",
    title: "Review a PDF with text and a scan",
    first:
      "With All versions with OCR enabled, upload the PDF in Documents. Choose Review text. Under Extracted text, check the selectable heading from the PDF.",
    second:
      "Choose Next. Compare the response time under Recognized text with the Original region. Even if the scanner split the page into strips, check that the number and unit are complete. After reviewing all passages, choose Approve version and confirm.",
    caption: "Passage 2 of Relevé Atlas shows the 15 minutes from the scan.",
    result:
      "After indexing, select Relevé Atlas and choose Ask about selection. The citation for the response time opens the scanned line on the first page.",
    fix: "If only the heading appears, check that OCR is enabled. If the version is already published, choose Replace file to extract the PDF again. For tiny or widely spaced images, request an export with one image per page.",
  },
  {
    id: "layer-review",
    role: "contributor",
    title: "Check an invisible text layer",
    first:
      "In Documents, choose Review text for Atlas 2026. In Passages to check, choose Page 4 · Passage 4.",
    second:
      "Compare Original region with Recognized text. In this example, put the space back in “Support 24 h”, select Spacing or unit and click Save correction.",
    caption:
      "A local reading of the scan replaces invisible PDF text. Check the number and unit.",
    result:
      "Corrected text appears. Check the remaining passages, then click Approve version and confirm. OCR does not run again on other pages.",
    fix: "If the number remains unclear, reject the version and request a clearer original. A flagged page needs review even with a high score.",
  },
  {
    id: "layer-source",
    role: "member",
    title: "Find a response time on a rotated page",
    first:
      "In Documents, select Atlas 2026 and click Ask about selection. Ask “P1 response time?”",
    second:
      "Open citation [1]. Compare the page, passage and highlighted region. Use Enlarge region if needed.",
    caption: "On page 2 the upright scan shows “P1 sous 15 minutes”.",
    result:
      "The citation rotates the region for reading. The downloaded original keeps its initial orientation.",
    fix: "If the answer is missing, check the publication status and scope. Versions awaiting review stay out of Assistant.",
  },
  {
    id: "file-formats",
    role: "contributor",
    title: "Prepare a file for upload",
    first:
      "In Documents, choose Upload and select an audience. Open Supported formats to check the file extension and size limit.",
    second:
      "For a spreadsheet, put headers in the first row and row labels in the first column. Remove confidential data, including hidden cells, and recalculate formulas. Select Choose files, then Upload.",
    caption: "Supported formats and precautions before uploading a workbook",
    result:
      "Passages become available when the file is ready. Imports use saved cell values. Code is read as text. Attachments and links are ignored.",
    fix: "If rejected, export the file without macros or a password as DOCX, XLSX, PPTX or OpenDocument. Keep the same number of columns in each CSV row. Save text as UTF-8, or as UTF-16 or UTF-32 with a byte-order mark.",
  },
  {
    id: "format-coverage",
    role: "contributor",
    title: "Check how a format is read",
    first:
      "In Documents, choose Upload. Open Supported formats, then Check a format.",
    second:
      "Under File extension, select XLSX. Compare Content read, Excluded content and Citation location.",
    caption:
      "The XLSX details show which cells are read and the size limit for each upload method.",
    result:
      "You can check these conditions before choosing a file. For a scan, also check the recognition languages and page limit.",
    fix: "If a reader is unavailable, export the content to another listed format. For a macro file, save a copy without macros. Changing the extension alone will not work.",
  },
  {
    id: "preview-policy",
    role: "contributor",
    title: "Publish a file without sharing the original",
    first:
      "In Documents, choose Upload, set Audience and select your file. A workbook can contain hidden sheets or comments.",
    second:
      "Check Preview only, then choose Upload. In an answer source, verify the excerpt, version and location.",
    caption:
      "Preview only lets readers check a price on a sheet without downloading the workbook.",
    result:
      "The server keeps the original for indexing and OCR review. Readers see extracted text without an image of the file or a download link. Replacements and restorations keep this restriction.",
    fix: "The preview cannot remove sensitive information present in visible text. To share an original later, create a separate document from a verified redacted copy.",
  },
  {
    id: "sheet-issues",
    role: "contributor",
    title: "Find cells to correct",
    first: "In Documents, open Atlas catalogue and choose Processing.",
    second:
      "Expand Unavailable cells. Identify each example by its sheet, address and reason.",
    caption: "F12 has no saved result on either visible sheet.",
    result:
      "Search keeps readable values. The report shows totals and up to 20 addresses. A cell error means the spreadsheet stored an error instead of a value.",
    fix: "Open a trusted copy of the workbook, correct the errors and check the results. Save the values in the file, then choose Replace file in Documents. If the workbook still fails, export the verified data as CSV.",
  },
  {
    id: "sheet-source",
    role: "member",
    title: "Find a price for the right year",
    first:
      "Choose a scope that includes Atlas catalogue. Ask “What is the Pro price for 2026?”",
    second:
      "Choose Open source 1. Check the sheet name, plan and column heading.",
    caption: "Cell D12 on Tarifs 2026 shows 149 € HT for the Pro plan.",
    result:
      "The excerpt includes the saved price, currency and tax label. Formulas are never recalculated.",
    fix: "If the amount is missing, add the plan name and year. The word price can also find a Tarif column. Check the cited row. If the date or unit is missing, ask the contributor for the original. The amount may be out of date.",
  },
  {
    id: "sheet-row",
    role: "member",
    title: "Check the price in its row",
    first: "In the source, choose View row.",
    second:
      "In row 12, compare the highlighted price against the plan, date and contract length.",
    caption: "Range A12:E12 shows 1 January 2026 in B12 and the price in D12.",
    result:
      "Use the page controls for long rows. Back to cell displays the cited excerpt again.",
    fix: "An address may be absent if a cell is empty, hidden or has no saved value. If the source has changed, ask again.",
  },
  {
    id: "numbers-row",
    role: "member",
    title: "Tell two Numbers tables apart",
    first:
      "Select a scope containing Atlas rates · Numbers. Ask “What is the France Pro price for 2026?”",
    second:
      "Choose Open source 1. Check that France appears between Tarifs 2026 and cell D12. Choose View row.",
    caption:
      "In the France table, the price of 149 € in D12 is for a 12-month term.",
    result:
      "Only visible cells on row 12 of the France table appear. On this same sheet, Belgique also has a cell D12.",
    fix: "If the table name is missing or different, include it in the question. If the file is rejected, request an export containing only the values to share, without hidden columns.",
  },
  {
    id: "xlsb-row",
    role: "member",
    title: "Check an amount in an XLSB file",
    first:
      "Select a scope containing Atlas rates · XLSB. Ask “What is the Pro price for 2026?”",
    second:
      "Choose Open source 1, then View row. Compare the price in D12 with the date in B12 on Tarifs 2026.",
    caption: "D12 shows the Pro price of 149 € HT. Hidden column C is absent.",
    result:
      "The row contains only readable values saved in that sheet. The service never recalculates formulas.",
    fix: "If the price differs, ask the contributor to verify the saved value in a trusted copy and replace the file. For encrypted or macro-enabled workbooks, request an XLSX export containing only values that can be shared.",
  },
  {
    id: "cell-source",
    role: "member",
    title: "Check a cited cell",
    first:
      "In Documents, check the Astreinte workbook and choose Ask about selection. Ask for the response time for a P1 incident.",
    second:
      "Open reference [1]. Verify the sheet name, address, row and column heading before using the value.",
    caption:
      "Sheet Atlas, cell C7, with the 15-minute response time for a P1 incident",
    result:
      "The cited cell is highlighted. Download file opens the original workbook. Older tools may show text passages only. Use the link in the source to check the Excel file.",
    fix: "If the heading is missing or the workbook has changed, verify the version and cell address in the downloaded file. Ask the contributor for a recalculated export if needed.",
  },
  {
    id: "excel-rate",
    role: "member",
    title: "Check a rate in an Excel workbook",
    first:
      "In Documents, check the Tarifs workbook and choose Ask about selection. Enter “What discount rate does the Taux column give for P1?” and submit the question.",
    second:
      "Open [1]. Check the Atlas sheet and cell B2 where the Incident P1 row meets the Taux column.",
    caption: "Cell B2 shows 15 % in the XLS workbook.",
    result:
      "XLS and XLSX workbooks retain common percentage formats, dates in year-month-day order and codes with leading zeroes. Formulas use the last saved result.",
    fix: "Choose Download file to check an unusual format. To correct an older extraction, ask the contributor to save a recalculated workbook and replace the version.",
  },
  {
    id: "word-section",
    role: "member",
    title: "Distinguish two sections with the same title",
    first:
      "In Documents, select Support · DOCX. Choose Ask about selection and ask “France P1 support delay?”",
    second:
      "Choose Open source 1, then View section. Read the Atlas France › Escalade path and the highlighted paragraph.",
    caption:
      "The cited text gives 15 minutes in the French section. The Belgian section has the same title.",
    result:
      "The section shows nearby paragraphs in this version. Choose Back to excerpt to return to the citation alone.",
    fix: "If the path is missing from an older document, ask the contributor to read it again. If the source stops opening, refresh the conversation before retrying.",
  },
  {
    id: "writer-notes",
    role: "member",
    title: "Find a note in a Writer file",
    first:
      "In Documents, select Support · ODT. Choose Ask about selection and ask “France P1 support delay?”",
    second:
      "Choose Open source 1 then View section. Find the Footnote after the response time.",
    caption:
      "The note references INC-0427. The Endnote gives the retention period.",
    result:
      "Referenced notes appear next to their paragraph. For a cited cell, choose View row.",
    fix: "If the information is in a picture or a dynamic field, ask the contributor for a verified PDF copy.",
  },
  {
    id: "rtf-section",
    role: "member",
    title: "Check a response time and its note in an RTF file",
    first:
      "In Documents select Support · RTF and choose Ask about selection. Ask “France P1 support delay?”",
    second:
      "Choose Open source 1 then View section. Check the highlighted paragraph and note INC-0427 under Atlas France › Escalade.",
    caption:
      "The French section specifies 15 minutes. An endnote gives the retention period.",
    result: "Choose Back to excerpt to check the file version.",
    fix: "If two timings seem plausible, check the parent of the Escalade heading. Ask a contributor to reread the file if the earlier document is unavailable.",
  },
  {
    id: "doc-section",
    role: "member",
    title: "Check a Word 97–2003 procedure",
    first:
      "In Documents select Support · DOC and choose Ask about selection. Ask “France P1 support delay?”",
    second:
      "Choose Open source 1 then View section. Check the highlighted paragraph and note INC-0427 under Atlas France › Escalade.",
    caption:
      "The French section specifies 15 minutes. An endnote gives the retention period.",
    result: "Choose Back to excerpt to check the file version.",
    fix: "If the timing is for a different region, include the country in your question. If the DOC is rejected, request a redacted DOCX export without macros.",
  },
  {
    id: "pages-section",
    role: "member",
    title: "Check a Pages procedure",
    first:
      "In Documents select Support · PAGES and choose Ask about selection. Ask “France P1 support delay?”",
    second:
      "Choose Open source 1 then View section. Check the highlighted paragraph and note INC-0427 under Atlas France › Escalade.",
    caption:
      "The French section specifies 15 minutes. The second footnote gives the retention period.",
    result: "Choose Back to excerpt to check the file version.",
    fix: "If another response time appears, include the country in your question. If the file is rejected, resolve tracked changes and save Pages as a single file.",
  },
  {
    id: "slide-source",
    role: "member",
    title: "Check a slide",
    first:
      "In Documents, check the Consignes presentation, choose Ask about selection and request the response time for a P1 incident.",
    second:
      "Open reference [1]. Compare the passage and slide number with the original presentation.",
    caption: "Slide 2 of Consignes and the passage on response time",
    result:
      "Numbers follow presentation order. Speaker notes are excluded. For code and log files, the location gives the line numbers.",
    fix: "Check that the text is visible on the slide. Images alone and presenter notes do not supply text evidence in a presentation.",
  },
  {
    id: "slide-key",
    role: "member",
    title: "Check an amount in Keynote",
    first:
      "In Documents, check Atlas · KEY and choose Ask about selection. Ask “What is the Pro France price for 2026?”",
    second:
      "Choose Open source 1, then View row. Compare the plan name and term with the outlined cell.",
    caption:
      "Slide 2 contains the table in block 2. For Pro France, B2 shows 149 € HT and C2 specifies 12 months.",
    result:
      "A skipped slide keeps its number. The answer excludes its prices and the presenter notes. Preview only prevents downloading the original.",
    fix: "If the price is in an image or a note, ask the contributor for a copy with the price as visible text. For older presentations, save a recent single-file copy.",
  },
  {
    id: "slide-ppt",
    role: "contributor",
    title: "Share a PowerPoint 97–2003 presentation",
    first:
      "In Documents, choose Upload, select the audience and add the PPT file. Check that the visible table contains the prices you want to share.",
    second:
      "If previous edits or speaker notes are private, select Preview only before choosing Upload.",
    caption:
      "With Preview only, readers can see the passages without downloading the PowerPoint file.",
    result:
      "When the presentation is ready, open the cited slide to check the amount. Search excludes notes and hidden slides.",
    fix: "For an irregular grid or a protected file, prepare a PPTX copy without a password, check the cells and import the copy.",
  },
  {
    id: "slide-capture-source",
    role: "member",
    title: "Read a response time from a PowerPoint screenshot",
    first:
      "In Documents, select Atlas · PPTX, choose Ask about selection and ask “P1 response time?”",
    second:
      "Choose Open source 1 in the answer. Locate Slide 1 · Block 2 and compare the outlined line with the passage.",
    caption:
      "Block 2 is the picture below the Atlas title. The response time is 15 minutes.",
    result:
      "Choose Enlarge region to check the digits. Slide numbers follow the original order, including skipped slides.",
    fix: "In preview-only mode you can read the published text without the region. To report an incorrect digit, give the contributor the file name, version, slide and block.",
  },
  {
    id: "odp-capture-source",
    role: "member",
    title: "Verify a response time in an Impress picture",
    first:
      "In Documents, select Atlas · ODP, choose Ask about selection and ask “P1 response time?”",
    second:
      "Choose Open source 1. Under Slide 1 · Block 2, compare the cited time with the outlined line.",
    caption:
      "The region for block 2 shows 15 minutes. Cropped and covered areas stay out of this preview.",
    result:
      "Choose Enlarge region to check the digits. Slide numbers follow the original file, including skipped slides.",
    fix: "If you can only see the transcript, ask the contributor if the file is preview only. Provide the version, slide and block to report an issue.",
  },
  {
    id: "ppt-capture-source",
    role: "member",
    title: "Check a screenshot in PowerPoint 97–2003",
    first:
      "In Documents, select Atlas · PPT, choose Ask about selection and ask “P1 response time?”",
    second:
      "Choose Open source 1. Check the response time in the image at Slide 1 · Block 2.",
    caption:
      "The outlined line shows 15 minutes. Other digits behind the crop and the white rectangle stay hidden.",
    result:
      "Choose Enlarge region to check the digits. Slide numbers follow the original file, including skipped slides.",
    fix: "If you can only see the transcript, ask the contributor if the file is preview only. Provide the version, slide and block to report an issue.",
  },
  {
    id: "key-capture-source",
    role: "member",
    title: "Check the cited response time in a Keynote picture",
    first:
      "In Documents, select Atlas · KEY, choose Ask about selection and ask “P1 response time?”",
    second:
      "Choose Open source 1. Check the response time in the image at Slide 1 · Block 2.",
    caption:
      "The screenshot shows 15 minutes. The preview keeps the white cover on the right of the picture.",
    result:
      "Choose Enlarge region to check the digits. Slide numbers follow the original file, including skipped slides.",
    fix: "If you can only see the transcript, ask the contributor if the file is preview only. Provide the version, slide and block to report an issue.",
  },
  {
    id: "docx-capture-source",
    role: "member",
    title: "Check a cited Word picture",
    first:
      "In Documents, select Atlas · DOCX, choose Ask about selection and ask “P1 response time?”",
    second:
      "Choose Open source 1. Look for Illustration 1 · Part 2 under Support Atlas.",
    caption:
      "The line “P1 sous 15 minutes” matches the visible area of the screenshot. Part 2 follows the heading and introduction.",
    result:
      "Use Enlarge region to check the digits. The part number follows reading order and may differ from the printed page number.",
    fix: "If the picture is missing, preview only may restrict the source to text. Tell the contributor the version, section and illustration number.",
  },
  {
    id: "odt-capture-source",
    role: "member",
    title: "Check a cited Writer picture",
    first:
      "In Documents, select Atlas · ODT, choose Ask about selection and ask “P1 response time?”",
    second:
      "Choose Open source 1. Look for Illustration 1 · Part 2 under Support Atlas.",
    caption:
      "The line “P1 sous 15 minutes” matches the visible area of the screenshot. Part 2 follows the heading and introduction.",
    result:
      "Use Enlarge region to check the digits. The part number follows reading order and may differ from the printed page number.",
    fix: "If the picture is missing, preview only may restrict the source to text. Tell the contributor the version, section and illustration number.",
  },
  {
    id: "rtf-capture-source",
    role: "member",
    title: "Check a screenshot in an RTF document",
    first:
      "In Documents select Atlas · RTF, choose Ask about selection and ask “P1 response time?”",
    second:
      "Choose Open source 1. Find Illustration 1 · Part 2 in the Support Atlas section.",
    caption:
      "The picture shows the 15 minute delay within the area retained by the author.",
    result:
      "Choose Enlarge region to read the digits. Part numbers follow the reading order.",
    fix: "If only text is available, ask the contributor whether the file was published as preview only. Include the version and the illustration number.",
  },
  {
    id: "doc-capture-source",
    role: "member",
    title: "Check a screenshot in a DOC document",
    first:
      "In Documents select Atlas · DOC, choose Ask about selection and ask “P1 response time?”",
    second:
      "Choose Open source 1. Find Illustration 1 · Part 2 in the Support Atlas section.",
    caption:
      "The picture shows the 15 minute delay within the area retained by the author.",
    result:
      "Choose Enlarge region to read the digits. Part numbers follow the reading order.",
    fix: "If only text is available, ask the contributor whether the file was published as preview only. Include the version and the illustration number.",
  },
  {
    id: "pages-capture-source",
    role: "member",
    title: "Check a screenshot in a Pages document",
    first:
      "In Documents select Atlas · PAGES, choose Ask about selection and ask “P1 response time?”",
    second:
      "Choose Open source 1. Look for Illustration 1 · Part 2 under Support Atlas.",
    caption:
      "The picture shows the 15 minute delay within the area retained by the author.",
    result:
      "Choose Enlarge region to read the digits. Part numbers follow the reading order.",
    fix: "If only text is available, ask the contributor whether the file was published as preview only. Include the version and the illustration number.",
  },
  {
    id: "slide-table",
    role: "member",
    title: "Check a table cited in a presentation",
    first:
      "In Documents, check Atlas · PPTX, then choose Ask about selection. Ask “What is the Pro France price for 2026?”",
    second:
      "Choose Open source 1, then View row. Check the slide number, block and cell B2.",
    caption:
      "Slide 3, block 3. The Pro France row shows 149 € HT for 12 months.",
    result:
      "You see values from the same PPTX, PPT or ODP table. A hidden slide keeps its place in the numbering.",
    fix: "If the amount differs, check the plan and block number. Several tables can have a cell B2.",
  },
  {
    id: "slide-recovery",
    role: "contributor",
    title: "Read a withdrawn presentation again",
    first:
      "If a document reports an old PPTX or ODP preview, open Versions. Check that you are authorized to republish this version’s content.",
    second:
      "Select Read original again for the affected version. Check the title, then confirm with Read original again.",
    caption:
      "Reading the file again creates a version with updated visibility checks.",
    result:
      "Track the new version in Processing. Once published, ask about it for fresh citations. Previous citations remain unavailable.",
    fix: "If the action is unavailable, replace the file with a verified copy. For an attachment, the author needs to reopen the article, check or resend the file and publish again.",
  },
  {
    id: "topic-source",
    role: "member",
    title: "Check the steps of a DITA procedure",
    first:
      "In Documents, check the Atlas topic, then choose Ask about selection. Ask for the response time for a P1 incident.",
    second:
      "Choose Open source 1 then View section. Check the atlas topic, first step and line 5.",
    caption:
      "Step one gives a 15-minute response time after the “Call Support.” instruction.",
    result:
      "Choose Back to excerpt to check the version. Instructions and code for the next step stay separate.",
    fix: "If a step is missing, check the original. Ask the contributor to upload referenced topics separately with the appropriate audience.",
  },
  {
    id: "book-source",
    role: "member",
    title: "Find a passage in a digital handbook",
    first:
      "In Documents, select the Guide EPUB book and choose Ask about selection. Ask for the response time for a P1 incident.",
    second:
      "Choose Open source 1. Check the title Guide, chapter 1 and the Atlas heading.",
    caption:
      "The paragraph in block 2 under Atlas gives a response time of 15 minutes.",
    result:
      "Chapters follow the reading order of the book. You can also upload a standalone XHTML page.",
    fix: "If processing fails, ask for an authorized, unencrypted copy with XHTML chapters. For pages consisting entirely of illustrations, upload images or a PDF.",
  },
  {
    id: "mail-review",
    role: "contributor",
    title: "Check an incomplete email",
    first:
      "In Documents, choose Review text next to the email awaiting review. Use Next to check each passage and its source message.",
    second:
      "Open Skipped attachments. Check the number and reason. If the missing attachment could change the meaning of the message, choose Reject and confirm. Otherwise, after reviewing the text, choose Approve version and confirm.",
    caption:
      "The Atlas message is awaiting review. The first attachment cannot be read.",
    result:
      "Only explicit approval allows the readable passages to be indexed. Each affected source keeps the list of skipped attachments.",
    fix: "Ask the contributor for a corrected original. If the message contains private details, redact it before upload or choose Preview only.",
  },
  {
    id: "mailbox-source",
    role: "member",
    title: "Check the message number in an MBOX mailbox",
    first:
      "In Documents select Support · MBOX. Choose Ask about selection and ask “France P1 support delay?”",
    second:
      "Choose Open source 1 then View section. Check Message 2 and Attachment 2 before reading Délais.txt.",
    caption:
      "The file in the second message shows 15 minutes for France and ticket INC-0427. The first message concerns Switzerland.",
    result:
      "Message numbers follow file order even when subjects, authors and dates match. Check the attachment number too.",
    fix: "If the mailbox is rejected, request an MBOX export with From separators or separate EML files. If audiences differ, publish messages separately after reviewing attachments.",
  },
  {
    id: "mail-attachment",
    role: "member",
    title: "Identify the correct email attachment",
    first:
      "In Documents select Support · EML. Choose Ask about selection and ask “France P1 support delay?”",
    second:
      "Choose Open source 1 then View section. Check the message, the filename Délais.txt and the attachment number.",
    caption:
      "Attachment 2 shows 15 minutes for France and ticket INC-0427. The message also shows its declared author and date.",
    result:
      "Readable attachments can be checked separately. Two files can share a name. The first is for Belgium. Check the attachment number and ticket before using the response time. The author and date come from the email and do not prove authenticity.",
    fix: "If Skipped attachments appears, open the details and ask for a readable copy. Before publishing, remove private data from the original, including blind recipients, or choose Preview only.",
  },
  {
    id: "outlook-attachment",
    role: "member",
    title: "Find a file attached to an Outlook note",
    first:
      "In Documents select Support · MSG and choose Ask about selection. Ask “France P1 support delay?”",
    second:
      "Choose Open source 1 then View section. Check the name Délais.txt, the label Attachment 2 and the ticket on line 3.",
    caption:
      "The attachment in Atlas · Permanence shows 15 minutes and ticket INC-0427. The sending time appears in UTC.",
    result:
      "The number distinguishes attachments that share a name. The author and date are declared by the message and can be missing.",
    fix: "Open Skipped attachments if the file is missing. Request a separate export for a linked file, object or nested message. Before publishing, check the original or choose Preview only.",
  },
  {
    id: "outlook-source",
    role: "member",
    title: "Check the body of an Outlook message",
    first:
      "In Documents, check the Support message and choose Ask about selection. Ask for the response time for a P1 incident.",
    second:
      "Choose Open source 1. Check the Message body label and compare the subject Atlas · Équipe and quoted text with the original message.",
    caption: "The Support source shows the email subject and body.",
    result:
      "The body has its own location. A readable attachment shows a number and name.",
    fix: "If an attachment was skipped, ask for a readable copy. For a rich text only message, export the body to RTF or plain text. Remove confidential material before uploading.",
  },
  {
    id: "servicenow",
    title: "Prepare a ServiceNow connection",
    first:
      "Open Settings and select Integrations. In Catalogue, review the ServiceNow prerequisites.",
    second:
      "Select Install. For an existing connection, open My connections and select Manage.",
    caption: "Integration catalogue with ServiceNow prerequisites",
    result:
      "The wizard offers indexing, search from ServiceNow or both. You can enable each direction independently.",
    fix: "If Integrations is missing, check your active organization and your owner role.",
    role: "owner",
  },
  {
    id: "servicenow-setup",
    title: "Configure both directions",
    first:
      "Choose Both. Enter the name, environment and HTTPS instance origin. Select Next to save a draft.",
    second:
      "Under Connect, copy the administrator handout. Once the package is installed and the origin is approved, enter separate clients. Test access, select a small knowledge base and a destination folder. Choose searchable folders and sources for the profile.",
    caption: "Usage and test instance selection before any exchange",
    result:
      "In Verify and activate, simulate the impact, test each route and enable the required directions. Each reader selects Link my account. From an incident, open Corporate RAG, review “VPN, error 809”, run the search and open each source. The ticket stays unchanged.",
    fix: "If a check fails, review the activity log and the reader link. Confirm a successful transport check in the incident form. Disabling the connection stops both directions. After an incomplete inventory, check permissions and simulate again. Purge hidden copies removes only confirmed missing copies. Uninstall and purge removes all local copies.",
    role: "owner",
  },
  {
    id: "servicenow-answers",
    role: "owner",
    title: "Allow answers in the panel",
    first:
      "For search from ServiceNow, choose the sources and folders. Open Advanced. Select Allow on-demand Fast answers and, if needed, Also allow Auto and Deep Think without web search.",
    second:
      "Save, test and enable search. Ask the ServiceNow administrator to confirm the same modes. In the panel, review the question, select a mode and choose Answer with sources.",
    caption: "Separate permission for advanced modes on this profile",
    result:
      "Search lists passages without generation. An answer uses accessible evidence for the current ticket. Cancel stops the request.",
    fix: "If the action is missing, check both permissions and the organization’s model. On timeout, search for passages or use Fast.",
  },
  {
    id: "evaluation-access",
    role: "owner_or_operator",
    title: "Find RAG evaluation and its API",
    first:
      "Select the organization you own. Platform operators can also use this feature in organizations where they hold active membership.",
    second:
      "Choose RAG evaluation below Documents in the sidebar. On mobile, open the top left menu first. The API guide link in RAG evaluation opens the ten operations and their cURL examples.",
    caption:
      "The owner can find RAG evaluation in the selected organization’s menu.",
    result:
      "You can create a set, import JSON or view your own runs. Only publications you can read are included in the set.",
    fix: "If the entry is missing, refresh the page and check the selected organization and your role. Delegated administration alone does not grant evaluation access.",
  },
  {
    id: "evaluation-create",
    role: "owner_or_operator",
    title: "Prepare a reference set",
    first:
      "In RAG evaluation, choose New set. Enter a title and set Question count (1 to 500). Choose a language. The total is split across four types. Adjust the counts as needed. Simple direct questions ask for an explicit fact. A complex multi-source question poses one problem, such as “If the truck leaves at 8 am, will it arrive before the dock closes?” You need both the travel time and the closing time. Reasoning questions require an inference from one document. Questions without an answer lack sufficient evidence.",
    second:
      "Select Generate set. Once complete, choose View questions. Check facts, calculation inputs and their units against the excerpts. Keep useful business references such as shipment numbers in the questions and avoid publication catalogue codes. For a multi-source question, consider each excerpt in isolation. Both must be necessary. For an abstention, look for the requested detail later in the publication and in other documents. A role may appear before the person assigned to it. Use Export JSON to save or edit expectations before choosing Import JSON.",
    caption: "The counter shows 200 / 200 with 50 questions of each type.",
    result:
      "Your private set covers all publications you can read in Global. Generation and tests may incur charges. Protect the exported file like the original documents.",
    fix: "If the button is disabled, check the sum of the four counts. With one publication, set Complex multi-source questions to zero and redistribute those questions. Import requires matching publications, titles and digests. Check the cost on a small set before starting a large run. If the provider quota is exhausted, wait until it is restored before resuming. Retries are automatic and may incur charges. If generation fails, check publications, access and model settings, then select Resume. Validated questions are kept.",
  },
  {
    id: "evaluation-score",
    role: "owner_or_operator",
    title: "Compare two RAG versions",
    first:
      "Open RAG evaluation and select a Question set. Enter a Run name and choose the Answer mode. Select Run test. After each change, repeat using the same set and preferably the same mode.",
    second:
      "In Run history, choose View answers. Filter failures by question type. Compare each answer against the expectations and cited documents. Override verdict recalculates the score. Restore original verdict undoes a correction.",
    caption:
      "The latest percentage is compared with the previous run in percentage points.",
    result:
      "The score divides correct answers by the total question count. Correct abstentions count as successes. Technical errors remain in the denominator. Only formatting requested in the question receives a separate assessment. Check some successful answers too. Does exceeding a threshold actually require action? Does another publication support the same answer? To understand a failure, check the question for ambiguity, then check the original publication, cited passages and any calculation or conclusion. For tables, check the time and unit in the row label and the column heading. For calculations, check the duration, rate and unit of the result. A limit of fewer than 10 parcels allows at most 9 parcels.",
    fix: "Changes to publications or permissions can hide the set or prevent a replay. Create a fresh baseline in that case. Deleting the set also deletes its runs.",
  },
  {
    id: "evaluation-metrics",
    role: "owner_or_operator",
    title: "Distinguish retrieval, citations and answer quality",
    first:
      "In RAG evaluation, open your Question set and choose View answers in Run history. Under Distribution by type, keep All types or select a category. Failures only filters the list without changing the rates.",
    second:
      "In Answers and evidence, compare documents retrieved in the first five passages, passages found at the expected document location and documents cited in the answer. Consider “Is the northbound flight faster than the southbound flight?” Retrieving one of two required documents gives 50% document recall and leaves one piece of evidence missing.",
    caption:
      "For the selected multi-source question, both expected passages are in the first five results and the answer cites both publications.",
    result:
      "Success excluding technical errors accounts for manual overrides and correct abstentions. Retrieval and citation rates also exclude questions that require abstention. Each document counts once per question. For each answer, compare the counts under “Among the first 5 passages” with the cited documents and set references. If another publication supports the same fact, verify it before choosing Override verdict. Evidence counts stay unchanged.",
    fix: "Unavailable means the measurement is missing or no cases apply. Replay an older run to measure the first five passages. Line numbers alone cannot establish passage position. If grading fails, the answer remains available. Check the provider before running the test again.",
  },
  {
    id: "probe-create",
    role: "contributor",
    title: "Test search with a saved question",
    first:
      "In Documents, choose the audience and open a published document by title. Select Test search, then Expected passage. Read the text.",
    second:
      "Review the scope shown. Use Choose documents to specify a folder, its subfolders or selected documents. Enter a Test question and choose Save and test.",
    caption:
      "Question about reference REF-7421 and expected passage before saving",
    result:
      "Only you can see this check. The search runs again when the source is renamed, a new version is published or the index is rebuilt. Your indexing service may charge for checks. After a title change, a related passage may still rank highly. Check that the source still contains the requested code before relying on it.",
    fix: "If you receive no response, keep the dialog open and retry with the same question, passage and scope. If the document is excluded, correct your selection. Check your contribution rights and the limit of 50 questions per organization.",
  },
  {
    id: "probe-published",
    role: "contributor",
    title: "Check the publication after a failed update",
    first:
      "In Documents, open the title and select Processing. You can also open Import center, select Indexing activity and choose the document. Compare the version you are tracking with the published one.",
    second:
      "Choose Test search. Check the version number, scope and passage before saving your question.",
    caption:
      "After v3 of Service Atlas failed, the check uses published version v2",
    result:
      "Only published text can appear in the results. Folder, subfolder and document restrictions carry over. For an excluded page, review the page list in the processing report.",
    fix: "If nothing is published yet, check the status. Wait for indexing, have pending pages reviewed or resolve the reported error. If your selection excludes this document, change it in Documents and reopen the report.",
  },
  {
    id: "probe-result",
    role: "contributor",
    title: "Check the rank of a passage",
    first:
      "In Documents, open the publication by title and choose Test search. Under My test questions, find the question, its scope and the passage location.",
    second:
      "If you see Pending or Checking, wait for the list to refresh. Read the rank and choose Open passage. Check the location and value. In this example, the Incidents section gives 15 minutes for REF-7421. Go back and choose Rerun check or Delete question.",
    caption: "The expected passage ranks first for REF-7421",
    result:
      "Ranks 1 to 5 mean the passage was found. For Outside the top 5, review extraction and wording. For a table, include the row and column names. For a procedure, add the section heading. Keep underscores when copying a reference. VDD_IO and VDD_IO_AUX identify different items. Deletion cancels future checks.",
    fix: "If the delay changes from 15 to 30 minutes, open the new publication. Check the 30-minute delay, select that passage and save the question again. The original reference still requires review. If the check failed, verify the index with the owner and retry.",
  },
  {
    id: "probe-review",
    role: "contributor",
    title: "Check a moved or edited passage",
    first:
      "Open the publication in Documents and choose Test search. Under My test questions, find Review needed and choose Review reference.",
    second:
      "In Expected passage, select the new excerpt. Check the delay, version and scope. If the instruction is correct, choose Save and test.",
    caption:
      "Version 2 now specifies 30 minutes for REF-7421. The selection awaits confirmation.",
    result:
      "A second check keeps your question and its scope. Verify the rank and open the passage. The original check has no rank while its reference is missing.",
    fix: "If the text is missing, cancel and inspect the published passages. After a connection failure, try again in the same dialog. If another version appears, select the source again.",
  },
  {
    id: "probe-reindex",
    role: "owner",
    title: "Rebuild the index and verify sources",
    first:
      "In Settings, check the indexing model and organization connection. Warn contributors that uploads will pause.",
    second:
      "Choose Reindex documents and verify the destination. Confirm with Reindex documents and track progress in Settings.",
    caption: "Confirming the index rebuild with the current model",
    result:
      "The current index stays available until cutover. Existing citations of published documents remain valid. After platform model maintenance, wait for the new rank. Review your checks in Documents, then Test search.",
    fix: "After an interruption, wait for processing to resume and refresh Settings. Verify the question’s rank in Test search. If processing fails, check permissions, key and model. Cancel reindexing keeps the old index.",
  },
  {
    id: "import-start",
    role: "contributor",
    title: "Import a folder with subfolders",
    first:
      "In Documents, open Import center and choose New batch. Select the destination Audience and Folder. All files and subfolders share this audience.",
    second:
      "Click Choose folder or drop it in the upload area. Check paths, size and limits. If needed, check Preview only for the entire batch. This option also applies to additions. Select Prepare batch, review each action, then click Transfer.",
    caption: "Support folder, Équipe subfolder and audience before preparation",
    result:
      "The center shows received bytes and verified files. The upload stays private until you decide. If the browser cannot select a folder, prepare a ZIP.",
    fix: "For an invalid path, remove ambiguous characters, absolute paths and duplicate names. Limit the tree to twelve levels including the destination.",
  },
  {
    id: "import-selection",
    role: "contributor",
    title: "Combine files and paste an image",
    first:
      "In Documents, open Import center and select New batch. Use Choose files several times or drop a selection. To add an image, focus the File drop area and paste with Ctrl + V or ⌘ + V.",
    second:
      "Check Capture-1.png, the formats, sizes and skipped count. Use Remove from selection for a single row or Clear selection to start over.",
    caption:
      "Two selected files including a pasted image and two files skipped before transfer",
    result:
      "Only accepted files are prepared. The browser skips hidden and temporary files locally. Select the audience and folder before choosing Prepare batch.",
    fix: "If pasting fails, save the image and choose the file. If Choose folder is missing, create a ZIP of the directory and use Choose archive in a separate batch.",
  },
  {
    id: "import-add",
    role: "contributor",
    title: "Add or remove a file before confirmation",
    first:
      "In Import center, open your incomplete file batch. Click Add files and select or paste more items.",
    second:
      "Check the list and choose Add to batch. To correct a pending entry, choose Remove from batch and confirm. Keep at least one entry.",
    caption: "Adding an image to a batch with a temporary file skipped",
    result:
      "Additional files inherit the destination. Removing a row also clears its private upload. Transfer missing files and preview again before confirming.",
    fix: "If adding files is unavailable, create another batch. Archive, legacy and completed batches and those that used all 500 positions cannot accept more files.",
  },
  {
    id: "import-resume",
    role: "contributor",
    title: "Resume an interrupted batch",
    first:
      "During a transfer, use Pause to finish the parts in flight. After a disconnect, open Documents, Import center. Filter by Incomplete and open your batch.",
    second:
      "Click Choose folder to attach the directory again or Choose files to select the missing originals. Check the remaining count and choose Transfer, then Preview after reviewing the actions.",
    caption:
      "After reconnecting, three parts of the memo are stored and the first file is verified",
    result:
      "After matching path, size and checksum, the browser sends only missing parts. Previously processed files keep their version. In Report, check each file’s path and version. For files with the same name, compare folders in the JSON export. For a scan marked In review, open Review text and compare the region before approving the version.",
    fix: "If a file changed, select its original or use Cancel remaining files and create another batch. Pending entries expire after 24 hours.",
  },
  {
    id: "import-stage",
    role: "contributor",
    title: "Confirm a private upload",
    first:
      "In Documents, Import center, open the batch. Compare Verified files with the number of files to import. Use Discard upload to remove a received file.",
    second:
      "Check the audience, names and each action. Choose Preview and check the rows to create, version or skip. Select Confirm import.",
    caption: "Three files received in Support, still private before sending",
    result:
      "Sending creates the folders. You can close the page. Documents appear once indexing and any required reviews finish.",
    fix: "If validation fails, check the actual format and quota. Skip the affected row to process the others. Use Cancel remaining files to release the rest of the reservation.",
  },
  {
    id: "import-zip",
    role: "contributor",
    title: "Prepare a ZIP archive",
    first:
      "In Documents, open Import center and select New batch. Check Audience and destination. Use a separate archive for each audience.",
    second:
      "Click Choose archive, select an archive and check Preview only for the entire batch to keep originals private. Choose Prepare batch.",
    caption:
      "The option chosen for Support.zip keeps all files in the archive in preview-only mode.",
    result:
      "The center shows the ZIP name and size. Transfer starts when you request it.",
    fix: "Check both displayed limits. Split the archive if it exceeds the file limit or its contents exceed the batch limit.",
  },
  {
    id: "archive-transfer",
    role: "contributor",
    title: "Transfer and open a private ZIP",
    first:
      "In Import center, open the batch you prepared. Check the name and destination. If you closed the page during upload, select the same file again.",
    second:
      "Choose Transfer and open. For an already verified transfer, choose Open archive. The server reads each entry without publishing any documents.",
    caption:
      "Support.zip is ready for transfer. The batch retains the Preview only setting.",
    result:
      "Check each path, skipped file and conflict. Choose actions, then Preview and Confirm import. You can also cancel the remaining files.",
    fix: "After an interruption, reopen the batch with the same account within 24 hours. Cancellation also stops a pending expansion. If access changed, check your permissions before retrying. Remove links, encryption and ambiguous paths before preparing a new archive. A ZIP inside another archive remains rejected.",
  },
  {
    id: "archive-paths",
    role: "contributor",
    title: "Check paths in a TAR archive or Gzip file",
    first:
      "In Import center, choose New batch. Drop a single TAR, TAR.GZ, TGZ or GZ file. For a single file, keep its extension before .gz, as in Notice.txt.gz. Check Audience and choose Prepare batch.",
    second:
      "Choose Transfer and open. Check the paths and states, especially identical names in different folders. Check the count on Preview.",
    caption:
      "Only Échéances.txt is ready in Atlas.tar.gz. Note.pdf is rejected and the hidden file is skipped.",
    result:
      "Choose Preview and Confirm import. Once indexed, a citation opens the published file’s passage. The Gzip header name is ignored.",
    fix: "If the entire container is rejected, rebuild the archive using regular files without links. Use a single Gzip stream. For a row error, correct the specified file and import it in another batch.",
  },
  {
    id: "archive-seven",
    role: "contributor",
    title: "Distinguish two files with the same name in a 7Z",
    first:
      "In Import center, choose New batch and Choose archive. Select an unencrypted 7Z file, check Audience and choose Prepare batch followed by Transfer and open.",
    second:
      "Compare the full paths. In Action, choose Skip for the unnecessary copy and keep Upload for the file you need. Choose Preview.",
    caption:
      "In support.7z the file under Copies is skipped and the one under Équipe will create a single publication.",
    result:
      "Check new files, skipped items and rejections. Choose Confirm import. Once processing finishes, verify the citation and batch report.",
    fix: "If multiple files share a damaged block, rebuild the archive from the originals. For a protected or multi-volume file, request an authorized unencrypted copy in one volume.",
  },
  {
    id: "import-conflicts",
    role: "contributor",
    title: "Handle a duplicate or replace a version",
    first:
      "Prepare a batch in Import center. In Batch details, compare each path with the existing title and version. Duplicates are skipped by default.",
    second:
      "Apply Skip all, Keep copies or Create versions to eligible conflicts on all pages. For an exception, choose Skip, Keep a copy or New version on the row. Click Preview.",
    caption:
      "Creating a new version of Agents and leaving identical content set to Skip",
    result:
      "A copy becomes a separate document. A replacement creates a new version while the current publication remains available during processing.",
    fix: "If a title or version has changed, choose Refresh batch and check the target again. Ambiguous titles cannot be replaced.",
  },
  {
    id: "import-preview",
    role: "contributor",
    title: "Check a preview and confirm once",
    first:
      "In Import center, open the batch, review all conflicts and choose Preview. Match the destination and volume against your limits. Check remaining or rejected files and likely OCR. Previewing never calls the model.",
    second:
      "Read each action and target version. Choose Review choices to change a row. Select Confirm import to start indexing. If every row is skipped, choose Confirm exclusions.",
    caption: "Two new files, a new version of Agents and a skipped duplicate",
    result:
      "Confirmation queues your choices together. The current version stays available until its replacement is ready.",
    fix: "If the response is lost, click Retry or reopen the batch. After ten minutes or a change to the destination or current version, refresh and preview again.",
  },
  {
    id: "import-recovery",
    role: "contributor",
    title: "Recover a cancellation after a connection loss",
    first:
      "In Documents, open Import center and choose a batch with pending files. Click Cancel remaining files.",
    second:
      "Select Cancel the rest of the batch. If the response is lost, keep the dialog open and select Cancel the rest of the batch again.",
    caption:
      "The cancellation button retrieves your decision after the interruption.",
    result:
      "Pending files move to Skipped. Submitted jobs continue. Repeating the same cancellation leaves jobs restarted in the meantime alone.",
    fix: "If you closed the dialog, reopen the batch and check the rows before acting. Resume interrupted uploads with the same files. If a retry was interrupted, check its status before requesting another indexing run.",
  },
  {
    id: "import-stop",
    role: "contributor",
    title: "Stop remaining jobs",
    first:
      "In Documents, Import center, open your processing batch. To discard only unconfirmed uploads, choose Cancel remaining files.",
    second:
      "To also stop the indexing jobs you started in this batch, choose Stop processing. Review the impact and confirm with Stop remaining jobs.",
    caption: "Confirmation before stopping jobs still in progress",
    result:
      "Pending uploads are released. Stopped versions retain their original and continue to use storage. Publications and reviews are preserved.",
    fix: "Refresh the batch if processing has already finished. To resume a stopped version, filter by Skipped and click Retry next to its name.",
  },
  {
    id: "import-monitor",
    role: "contributor",
    title: "Diagnose and retry a failed file",
    first:
      "In Documents, open Import center. Select the batch and filter by Needs attention. Read the cause shown below each file name.",
    second:
      "Correct the cause and choose Retry for that file. For a review, open Review text. Click Refresh batch to update statuses.",
    caption:
      "Only the image can be retried after enabling OCR. Replace the unreadable PDF.",
    result:
      "Only the selected file is retried. Remove from history clears tracking while keeping submitted documents. Your history is private and retained for thirty days.",
    fix: "If a file is invalid, submit a corrected version in Documents. A file rejected before submission needs a new batch.",
  },
  {
    id: "import-report",
    role: "contributor",
    title: "Export a batch report",
    first:
      "In Documents, choose Import center and open your batch. All published confirms that every file was published. Completed with errors indicates a rejection or failure.",
    second:
      "Choose Report, filter by status and open Applied limits under a file. Compare Intake and Submission. Select CSV for a spreadsheet or JSON to preserve the original paths.",
    caption:
      "The per-file limit changed from 64 to 20 MiB between intake and submission of the PDF. The reason for failure remains visible.",
    result:
      "The report covers all matching pages still accessible. It includes timings, page counts with text, warnings and recorded limits. Older steps with no record remain absent. Keep this copy in a protected location.",
    fix: "If the button is disabled, choose All statuses. A transfer, expiry or change in permissions may remove a file. Sign in with the account that uploaded the batch.",
  },
  {
    id: "ingestion",
    role: "contributor",
    title: "Track indexing for a team",
    first:
      "In Documents, open Import center, then Indexing activity. Choose a scope and, if needed, a folder. Check Include subfolders to add them.",
    second:
      "Look for statuses that need action. Filter by title or choose Delayed to find work that is taking longer.",
    caption:
      "Latest accessible versions and status filters in the import center",
    result:
      "The counts cover the latest version of each item you can edit. Personal batches remain private. A small TXT or Markdown file can become available while a scan is being read.",
    fix: "If the delay persists after refreshing, tell your administrator the version number and processing step.",
  },
  {
    id: "ingestion-metrics",
    role: "contributor",
    title: "Compare failures by format",
    first:
      "In Documents, open Import center and select Indexing activity. Check the scope, folder and status filter. Choose Metrics by format.",
    second:
      "Compare Failures with Versions, then expand a row such as TXT. Check wait time and peak reader memory. On mobile, the expanded row also shows size and duration.",
    caption: "Metrics for the selection with the TXT file details expanded",
    result:
      "Totals cover all pages of the filtered list. Sources counts bytes in the latest versions. Passage and token counts use available measurements. Resumed computations do not count twice.",
    fix: "A dash indicates an unknown measurement. If the list is empty, check your filters and contribution rights. Press Escape to return to the list.",
  },
  {
    id: "ingestion-attempt",
    role: "contributor",
    title: "Find a run for support",
    first:
      "In Indexing activity, open the relevant row. Find the version and the failed step in Diagnostics.",
    second:
      "Choose Latest run and select the Tracking ID. Send this ID to support without attaching the document or your question.",
    caption: "Wait time, reader memory and tracking ID for the latest run",
    result:
      "The ID changes on the next attempt. Wait time excludes the scheduled delay before a retry. Peak memory covers observed reads for this version.",
    fix: "The control appears after processing starts. For an older version without measurements, provide the version number and the step shown.",
  },
  {
    id: "diagnostic-resume",
    role: "contributor",
    title: "Resume after an indexing outage",
    first:
      "In Documents, open Import center then Indexing activity. Select the failed version and look for Extraction saved.",
    second:
      "When the affected service is available again, select Retry. Keep the same file and settings to reuse the text.",
    caption:
      "Extracted text available for a retry after an interruption in embedding generation",
    result:
      "Reopen diagnostics for the same version. Text reused from the previous extraction confirms that the system skipped parsing the file again. The previous publication stays available until this one succeeds.",
    fix: "After 24 hours or a settings change, the system reads the original again. If the service is still unavailable, tell your owner the version and stage.",
  },
  {
    id: "diagnostic-windows",
    role: "contributor",
    title: "Check how much embedding work was recovered",
    first:
      "In Indexing activity, open Diagnostics for a version interrupted after extraction.",
    second:
      "Expand Embedding progress. Compare the planned total with the computed and saved results before selecting Retry.",
    caption: "Sixteen of twenty inputs available to resume the same version",
    result:
      "After success, Resumed without resending shows recovered inputs and Computed in this attempt counts new calculations. Text processed covers only confirmed calculations in this attempt.",
    fix: "If you see Too many attempts, wait one minute before selecting Retry. You can still ask questions during an import. A retry recomputes expired or incompatible results. Token counts appear when exact measurements are available. A long passage can use several inputs while keeping a single citation.",
  },
  {
    id: "diagnostic-retry",
    role: "contributor",
    title: "Investigate and retry a failure",
    first:
      "In Indexing activity, select Failed then the document title. Check the version number and the step in red.",
    second:
      "Read the cause before selecting Retry. Reserve this action for temporary or resolved issues. For an unreadable PDF, return to Documents and replace the file.",
    caption: "Image extraction blocked while OCR is off",
    result:
      "Retry only submits the selected version again. An existing published edition remains available during processing.",
    fix: "On conflict, refresh the list. A checksum mismatch requires a new upload of the original file. If publication stalls, send support the latest run ID and the time of the incident. Wait for a fix before retrying.",
  },
  {
    id: "diagnostic",
    role: "contributor",
    title: "Check publication and extraction quality for a version",
    first:
      "In Documents, open the actions for a document, then select Diagnostics next to the version to inspect.",
    second:
      "Compare Received and Published. The name identifies who approved this version. In Extracted data, compare passages, characters and cells with the file.",
    caption: "Version 2 publication and extraction measurements",
    result:
      "Published indicates when the version became available. A change of audience or permissions may hide the name. Times are in milliseconds. A dash indicates a missing measurement. One long passage can produce several vectors.",
    fix: "If Published is missing, check the version status. Older publications may have no date. If the preview contains unreadable characters or repetition, check the encoding and replace the file.",
  },
  {
    id: "diagnostic-pages",
    role: "contributor",
    title: "Identify missing PDF pages",
    first:
      "In Documents, open Import center, then Indexing activity. Select the PDF to open Diagnostics.",
    second:
      "Choose Page report. Compare Pages processed with the original page count. Check the reading method and inspect flagged pages first.",
    caption: "Page 4 flags discarded invisible text. Page 3 is blank.",
    result:
      "A blank page counts towards progress without adding a passage. Confidence comes from the OCR engine. Previous reading reused identifies a page recovered after interruption.",
    fix: "For an unreadable region, check the original and replace the file with a clear copy. If OCR is disabled, ask the owner to enable it before clicking Retry.",
  },
  {
    id: "slide-capture-review",
    role: "contributor",
    title: "Check the transcript of a PowerPoint screenshot",
    first:
      "In Documents, upload the PPTX file. If the original contains private notes or areas, choose Preview only before submitting.",
    second:
      "If scans require review, choose Review text. In Atlas · PPTX, select passage 2. Compare Recognized text with Original region. On mobile, switch between the two tabs.",
    caption:
      "Passage 2 of 16 contains the screenshot text. The title remains a separate passage.",
    result:
      "Correct the reading if necessary, then choose Approve version and confirm. Reread pages only offers slides with pictures to read.",
    fix: "If the screenshot is unreadable, try reading it again. If a complex transformation prevents verification, export the useful slides as a PDF and check it before replacing the file.",
  },
  {
    id: "odp-capture-review",
    role: "contributor",
    title: "Review the visible part of an Impress picture",
    first:
      "In Documents, upload the ODP file. Choose Preview only to keep notes or hidden parts of the file private.",
    second:
      "If scans require review, choose Review text for Atlas · ODP and select passage 2. Compare Original region with Recognized text. Use the tabs on mobile.",
    caption:
      "Passage 2 of 16 contains the visible line from the screenshot. The first passage contains the title.",
    result:
      "Correct the response time if necessary, choose Approve version and confirm. Reread pages offers the first slide here.",
    fix: "If the upload fails, check that the picture is embedded. For complex effects, export the relevant slides as a PDF and check the result before uploading it.",
  },
  {
    id: "ppt-capture-review",
    role: "contributor",
    title: "Review a picture embedded in a PPT file",
    first:
      "In Documents, upload the PPT file. Choose Preview only to keep notes or hidden parts of the file private.",
    second:
      "If scans require review, choose Review text for Atlas · PPT and select passage 2. Compare Original region with Recognized text. Use the tabs on mobile.",
    caption:
      "Passage 2 of 16 contains the visible line from the screenshot. The first passage contains the title.",
    result:
      "Correct the response time if necessary, choose Approve version and confirm. Reread pages offers the first slide here.",
    fix: "If the file is rejected, embed a PNG or JPEG with no link to an external file. For a complex image, export the relevant slides as a PDF and check the result.",
  },
  {
    id: "key-capture-review",
    role: "contributor",
    title: "Review a screenshot embedded in Keynote",
    first:
      "In Documents, upload the KEY file. Choose Preview only to keep notes or hidden parts of the file private.",
    second:
      "If scans require review, choose Review text for Atlas · KEY and select passage 2. Compare Original region with Recognized text. Use the tabs on mobile.",
    caption:
      "Passage 2 of 12 contains the visible line from the screenshot. The first passage contains the title.",
    result:
      "Correct the response time if necessary, choose Approve version and confirm. Reread pages offers the first slide here.",
    fix: "If the file is rejected, embed a plain PNG or JPEG with no effects or edits. For a complex mask, export the relevant slides as a PDF and check the result.",
  },
  {
    id: "docx-capture-review",
    role: "contributor",
    title: "Review an embedded Word screenshot",
    first:
      "In Documents, upload the DOCX. Choose Preview only to keep cropped areas or comments private.",
    second:
      "If scans require review, choose Review text for Atlas · DOCX and select passage 3. Compare Original region with Recognized text. Use the tabs on mobile.",
    caption:
      "Part 2 contains the picture. The first two passages belong to part 1 and the final one to part 3.",
    result:
      "If needed, choose Reread pictures, select Part 2 and start reading. Compare the results, correct the delay, then choose Approve version and confirm.",
    fix: "If the file is rejected, embed a PNG or JPEG in line with text without rotation or upload a verified PDF.",
  },
  {
    id: "odt-capture-review",
    role: "contributor",
    title: "Review an embedded Writer screenshot",
    first:
      "In Documents, upload the ODT. Choose Preview only to keep cropped areas or comments private.",
    second:
      "If scans require review, choose Review text for Atlas · ODT and select passage 3. Compare Original region with Recognized text. Use the tabs on mobile.",
    caption:
      "Part 2 contains the picture. The first two passages belong to part 1 and the final one to part 3.",
    result:
      "If needed, choose Reread pictures, select Part 2 and start reading. Compare the results, correct the delay, then choose Approve version and confirm.",
    fix: "If the file is rejected, embed a PNG or JPEG anchored as a character without rotation or upload a verified PDF.",
  },
  {
    id: "rtf-capture-review",
    role: "contributor",
    title: "Review a picture in an RTF file",
    first:
      "In Documents upload the RTF file. Choose Preview only to keep comments and cropped margins private.",
    second:
      "With scan approval enabled, choose Review text for Atlas · RTF. Select passage 3. On mobile open Original region.",
    caption:
      "Passage 3 shows the visible area of the first illustration in part 2.",
    result:
      "Compare it with Recognized text. If needed, choose Reread pictures, select Part 2 and start reading. Check the result before approving the version.",
    fix: "If the file is rejected, replace floating shapes with inline PNG or JPEG pictures, or upload a verified PDF.",
  },
  {
    id: "doc-capture-review",
    role: "contributor",
    title: "Review a picture in a DOC file",
    first:
      "In Documents upload the DOC file. Choose Preview only if readers should not receive the original with its earlier revisions.",
    second:
      "With scan approval enabled, choose Review text for Atlas · DOC. Select passage 3. On mobile open Original region.",
    caption:
      "Passage 3 shows the visible area of the first illustration in part 2.",
    result:
      "Compare it with Recognized text. If needed, choose Reread pictures, select Part 2 and start reading. Check the result before approving the version.",
    fix: "If the file is rejected, replace floating shapes with inline PNG or JPEG pictures, or upload a verified PDF.",
  },
  {
    id: "pages-capture-review",
    role: "contributor",
    title: "Review a picture in a Pages file",
    first:
      "In Documents upload the Pages file. Choose Preview only if readers should not receive the original with its earlier revisions.",
    second:
      "With scan approval enabled, choose Review text for Atlas · PAGES. Select passage 3. On mobile open Original region.",
    caption:
      "Passage 3 shows the visible area of the first illustration in part 2.",
    result:
      "Compare it with Recognized text. If needed, choose Reread pictures, select Part 2 and start reading. Check the result before approving the version.",
    fix: "If the file uses a mask or effects, export only the visible area as PNG and insert it inline before retrying.",
  },
  {
    id: "heif-review",
    role: "contributor",
    title: "Review a HEIC or HEIF photo before publication",
    first:
      "When scans require approval, upload Atlas · HEIC in Documents. Select Preview only to keep the original private.",
    second:
      "Choose Review text. On mobile, open Original region. Compare the orientation and the response time with Recognized text in the transcript.",
    caption: "The photo is upright. Its region reads “P1 sous 15 minutes”.",
    result:
      "Correct any differences, then choose Approve version and confirm. In preview-only mode the reader sees published text without the photo or its region.",
    fix: "If a sequence or collection is rejected, export the useful photos as individual JPEG files or combine them into a multipage TIFF.",
  },
  {
    id: "tiff-pages",
    role: "contributor",
    title: "Check every page of a TIFF",
    first:
      "Upload Astreinte Atlas as a TIFF. In Documents, open Import center, Indexing activity and the file diagnostics.",
    second:
      "Choose Page report. Compare all three page numbers with the original, including blank pages. Check Reading rotation on the rotated page.",
    caption:
      "Page 2 is blank. Page 3 contains a response time and was rotated for recognition.",
    result:
      "A blank page creates no passage. After an interruption, Previous reading reused identifies pages already processed. The report covers one page for a PNG, JPG, JPEG, BMP or WebP image.",
    fix: "If the page count differs, check processing status and the page limit. Replace an animated PNG or WebP with a still image or a multipage TIFF. Have an unreadable page checked before publication.",
  },
  {
    id: "source-blocks",
    role: "contributor",
    title: "Trace a passage to its source block",
    first:
      "In Documents, open Diagnostics for a ready version and choose Inspect blocks.",
    second:
      "Use Next block to reach cell B2. Compare the underlined text with the value of the cell and check Added context.",
    caption: "The 15 minutes in B2 refer to P1 and the Response time column",
    result:
      "The passage retains the row label and column heading. The location covers the value alone. For long text, use Next passage. If there are transformations, expand Extracted text to compare.",
    fix: "A legacy version without blocks keeps its citations. If the button disappears, check the version status and your contribution rights in the folder.",
  },
  {
    id: "diagnostic-ocr",
    role: "contributor",
    title: "Check recognition before publication",
    first:
      "In Indexing activity, choose In review and open the scan. Check the lowest confidence and the number of passages below the threshold.",
    second:
      "Choose Review text. Compare each passage with the image and save corrections before confirming publication.",
    caption: "OCR confidence and access to review for a scanned document",
    result:
      "The correction count changes after saving. Confidence still reflects the original reading.",
    fix: "If the scan is too blurry, reject the version and replace it with a clearer copy.",
  },
  {
    id: "import-limits",
    role: "owner",
    title: "Set import limits",
    first:
      "In Settings, open Storage and imports. Compare storage usage, including archived versions and reservations for uploads and archives, with your quota.",
    second:
      "Set Total storage, File size, Files per batch and Batch size. For a 50 MiB PDF, set both sizes to at least 50 and choose Save limits.",
    caption: "Organization storage quota and batch limits after saving",
    result:
      "Check the limits shown in Import center. PDFs and images can reach 64 MiB. Other formats are capped at 8 MiB. Lowering a limit keeps existing files.",
    fix: "If the quota is reached, cancel unused reservations or raise the quota within the available range. Archiving documents keeps their storage in use.",
  },
  {
    id: "article-create",
    role: "contributor",
    title: "Create a private draft",
    first:
      "In Documents, choose Create article. You can start writing immediately in the current folder.",
    second:
      "Check Audience on publication and Folder before typing. Without a selected folder, choose the audience, then leave At the root or select a folder.",
    caption:
      "This blank page targets the API team. Opening the editor does not create a draft.",
    result:
      "Enter the Article title and body. Wait for Draft saved. This revision stays private until you request a review. You can open it in My drafts even without a generation provider.",
    fix: "If a folder is missing, check its audience and your publishing rights in My access. During an outage, keep the editor open and choose Save when the network returns.",
  },
  {
    id: "article-import",
    role: "contributor",
    title: "Start an article from a Markdown file",
    first:
      "In Documents, open the folder and choose Create article. Check the audience. On the blank page, choose Import .md.",
    second:
      "Use Choose Markdown file (up to 8 MiB, subject to your organization’s limit). The title defaults to the filename. Edit it if needed, check the destination and select Create draft.",
    caption: "Atlas on-call.md is ready for import into the API team.",
    result:
      "The private draft opens. Choose Preview to check headings and images. Readers cannot see the draft before publication.",
    fix: "If interrupted, try again in the same dialog with the file and title unchanged. If you closed it, check My drafts. For rejected files, check UTF-8 encoding and replace remote images with embedded PNGs with alt text.",
  },
  {
    id: "article-template",
    role: "contributor",
    title: "Start from a template",
    first:
      "On a blank page, open Template and choose Procedure, FAQ or Incident resolution. Replace the title and prompts with your own text.",
    second:
      "Once saved, choose Preview. Check headings and steps before publishing.",
    caption: "Private preview of the Restore Atlas access procedure.",
    result:
      "Edit the template like any other text. Preview leaves the existing publication unchanged.",
    fix: "The Template menu is available when the body is empty. To keep existing text, open a new article.",
  },
  {
    id: "article-contents",
    role: "member",
    title: "Jump to a section from the contents",
    first:
      "In Documents, open an article you can access and choose Read article. Contributors can also check a draft in Preview. On mobile, open Contents.",
    second:
      "Choose the heading you need. On a keyboard, use Tab then Enter. Repeated headings are numbered in the order they appear in the article.",
    caption: "Procedure contents and the Verification heading",
    result:
      "The text scrolls to the selected heading and focus moves to the section. On mobile, reopen Contents to change section.",
    fix: "If Contents is missing, the article has no section headings. The author can add a Section heading or a Subheading in Editor mode.",
  },
  {
    id: "article-paste",
    role: "contributor",
    title: "Paste from Word or a web page",
    first:
      "In Editor, place the cursor at the insertion point or select text to replace. Paste the selection copied from Word or the browser.",
    second:
      "In Review pasted content, check Formatted. Switch to Plain text to compare, then return to Formatted and choose Insert.",
    caption:
      "The heading and delay are kept. A message tells you some content was removed.",
    result:
      "Only the text you confirm enters your draft. Plain text pasted on its own goes straight into the editor. Add illustrations separately with descriptions.",
    fix: "On failure choose Retry. Cancel keeps your earlier text. For a table with merged cells choose Plain text or split the cells in the original.",
  },
  {
    id: "article-internal",
    role: "contributor",
    title: "Insert a link to an internal document",
    first:
      "In Editor, place the cursor, choose Insert link and then Internal document. In Search by title, enter the first few letters of the title. For an external link, keep Web address and enter an HTTPS address.",
    second:
      "Select the publication, check its folder and version, then choose Insert.",
    caption:
      "Sales on-call is selected. Readers need access to this article to open it.",
    result:
      "The article shows Linked document. The document title and contents stay separate from your text and its index. Choose Preview to check the link.",
    fix: "If the publication is missing, check your organization, access and the document status. If the selection changed, close the dialog and place the cursor again.",
  },
  {
    id: "article-callout",
    role: "contributor",
    title: "Present a callout and a code block",
    first:
      "In Editor, place the cursor in the paragraph to highlight. Choose Callout. In another paragraph choose Code block.",
    second:
      "Choose Preview and check the instruction and spacing in the code. Wait for Draft saved before closing.",
    caption:
      "The private preview shows an escalation instruction before the configuration line.",
    result:
      "Both blocks remain readable in the published article and its Markdown export. Code is displayed as text.",
    fix: "To remove formatting, go back to Editor and choose the same button again in the relevant paragraph.",
  },
  {
    id: "article-table",
    role: "contributor",
    title: "Structure text and tables",
    first:
      "In Editor, type a heading and use Section heading. Select text to apply Bold or Italic. Insert link accepts HTTPS addresses without credentials.",
    second:
      "Place the cursor on a blank line and select Insert table. Name the columns in the first row and identify each item in the first column. Use Tab to move to the next cell.",
    caption: "On-call table with row and column controls",
    result:
      "Search uses column headings and cell addresses. To expand the table, place the cursor inside a cell and choose Add row or Add column.",
    fix: "If table controls are missing, click inside a cell. Check the values in Preview before publishing.",
  },
  {
    id: "article-export",
    role: "contributor",
    title: "Export a draft with its illustrations",
    first:
      "In My drafts, open your article and choose Markdown. Wait for Draft saved.",
    second:
      "Choose Export Markdown. Save the .md file in an approved location.",
    caption:
      "Exporting the saved revision with the corrected 20-minute response time",
    result:
      "The UTF-8 file includes the text and all referenced images with their descriptions. You can import the file as a new draft. A downloaded copy stays on your device even after access is revoked.",
    fix: "If the action stays unavailable, resolve the save error or compare edits. For a published article, open the source and choose Download file.",
  },
  {
    id: "article-clipboard",
    role: "contributor",
    title: "Paste a screenshot into an article",
    first:
      "In Create article, choose the audience. In Editor, place the cursor and press Ctrl+V or ⌘V to paste one PNG, JPEG or WebP image up to 2 MiB.",
    second:
      "Check the format and size. The limit shown accounts for your organization’s settings. Enter Alternative text describing the key information in up to 160 characters. Select Insert, then check the screenshot in Preview.",
    caption: "Screenshot format, size and description before upload",
    result:
      "Escape cancels the paste. Insert sends the image without its filename and creates a private draft on a blank page. After publication, search uses the image description.",
    fix: "If disconnected, try Insert again in the same dialog. In a conflict, compare both texts before pasting again. Copy multiple images one at a time.",
  },
  {
    id: "article-image-recovery",
    role: "contributor",
    title: "Finish inserting an image after a connection loss",
    first:
      "In the editor, paste a screenshot, enter Alternative text and select Insert.",
    second:
      "If the response is lost, keep the dialog open. Leave the text and image unchanged and click Insert again.",
    caption:
      "The description remains in the dialog until the upload is confirmed.",
    result:
      "One image appears at the selected position. Wait for Draft saved before leaving.",
    fix: "If the text changed elsewhere, compare revisions before pasting again. If opening an article was interrupted, check My drafts. For a pending attachment, use Resend the same file.",
  },
  {
    id: "article-image",
    role: "contributor",
    title: "Describe an image for readers and search",
    first:
      "Place the cursor in the article and choose Insert image. Select a local PNG, JPEG or WebP file up to 2 MiB.",
    second:
      "Enter Alternative text describing what matters in the image and click Insert. Wait for Draft saved.",
    caption: "Local image and description before insertion",
    result:
      "The draft stores the image. Search uses its description. Upload a scan separately if you need automatic text recognition.",
    fix: "If rejected, reduce the image dimensions or file size. Remove square brackets, angle brackets and backslashes from the description. Each draft can hold twelve images.",
  },
  {
    id: "article-markdown",
    role: "contributor",
    title: "Edit Markdown and check the rendered article",
    first:
      "In a draft, choose Markdown. Edit the text, lists or cells between vertical bars. Preserve the media/ references generated by the editor.",
    second:
      "Return to Editor to add an illustration or use Preview to review headings, tables and images.",
    caption: "Article Markdown and image reference",
    result:
      "All modes use the same revision. Publishing creates a self-contained Markdown file with illustrations.",
    fix: "If validation fails, remove HTML tags, remote images or unsafe links. Upload an image copied from another draft again.",
  },
  {
    id: "article-resume",
    role: "contributor",
    title: "Resume or discard a draft",
    first:
      "Wait for Draft saved before closing the editor. If the connection drops, keep the window open, reconnect and click Save.",
    second:
      "In Documents, open My drafts and select a title. On mobile, open Browse folders first. To remove your work, choose Discard draft and confirm.",
    caption: "Resuming a draft identified by title, audience and date",
    result:
      "You recover the last saved text. Discarding deletes the draft and its images while keeping any published version.",
    fix: "If another tab saved a change, choose Compare before closing. Forcing the window to close can lose local edits.",
  },
  {
    id: "article-attach-add",
    role: "contributor",
    title: "Attach a file to a draft",
    first:
      "In Documents, open My drafts and resume the draft. Wait for Draft saved. Choose Attachments then Choose file.",
    second:
      "Select Response time.txt. To share only the extracted text, leave the box clear. To share the file as well, inspect comments and hidden data before selecting Allow original download.",
    caption: "Downloading the original is allowed for Response time.txt.",
    result:
      "Choose Add attachment. Adding a file closes reviews of this revision. You can attach up to 12 files, 8 MiB total, within the organization’s quota. A pending file blocks publication.",
    fix: "If interrupted, retry without changing files. If you closed the editor, reopen the pending attachment and select Resend the same file.",
  },
  {
    id: "article-attach",
    role: "contributor",
    title: "Resume or check an attachment",
    first:
      "In Attachments, check the status under each file. After a connection issue, choose Resend the same file, select the initial file again and confirm.",
    second:
      "Wait for the check to finish. Choose Check text to open a transcript requiring approval. Open a ready file by name.",
    caption:
      "The original is available. The transcript awaits the author’s review.",
    result:
      "The list distinguishes ready files from failed and pending ones. You can publish only when every file is ready.",
    fix: "If the file changed, choose Remove attachment and confirm. Add the corrected version. Removing an attachment closes open reviews.",
  },
  {
    id: "article-attachment-source",
    role: "member",
    title: "Identify the cited attachment",
    first: "In a new conversation, ask “What is the P1 response time?”",
    second:
      "In the answer, choose Open source 1. Check the file name and passage number.",
    caption:
      "The 15-minute response time comes from passage 8 of Commitments.md.",
    result:
      "The article name identifies the publication. The file below the extract tells you where to check the answer.",
    fix: "If the source has been withdrawn, ask again to find evidence that is still available.",
  },
  {
    id: "article-attachment-proof",
    role: "member",
    title: "Check the passage in context",
    first:
      "In the source, choose Open attachment · Passage 8 under Commitments.md.",
    second:
      "Locate the highlighted passage in the On-call section. Read the whole sentence to confirm that it covers P1 incidents.",
    caption: "The preview opens at passage 8, between Training and Contacts.",
    result:
      "The response time is 15 minutes. Use Previous and Next to read other passages. Escape returns to the source.",
    fix: "If the location is unavailable, you will see only the cited extract. Check the latest publication. In text-only mode you cannot download the original or zoom into an image.",
  },
  {
    id: "article-attachment-check",
    role: "contributor",
    title: "Check the text before publishing",
    first:
      "Open Check text for each flagged attachment. Compare the values against the initial file. If downloading is allowed, choose Download file to reopen the original.",
    second:
      "Use Next to read the entire transcript if needed. For Response time.txt, verify that the lead must be notified after 12 minutes.",
    caption:
      "The preview shows the response time to check and the Approve text action.",
    result:
      "Choose Approve text, then Close when all files are ready. In Preview, open each file as a reader would. Invited reviewers have access for this revision only. After publication, readers find the files under Read article. Markdown export excludes these files.",
    fix: "If the text is wrong, press Escape and replace the file. Text-only sharing does not retain the original. Keep your own copy.",
  },
  {
    id: "article-review",
    role: "contributor",
    title: "Request a private review",
    first:
      "In Documents, open My drafts and choose Request review under the title. In the editor, the same action is available in Preview after saving.",
    second:
      "Check the title and revision. Search for a contributor to the same audience and select their name. If names match, confirm the identifier with the person before sending.",
    caption:
      "Camille Durand is selected to review revision 1 of the API on-call draft.",
    result:
      "Choose Request review. A private discussion opens. Each invited person sees only their own discussion and the selected revision. They cannot edit or publish your draft.",
    fix: "If a name is missing, check Peer reviews then Sent or confirm contributor permissions with an administrator. After a connection issue, try again with the same person.",
  },
  {
    id: "article-comment",
    role: "contributor",
    title: "Comment on a passage and close a review",
    first:
      "In Documents, open My drafts then Peer reviews. Choose Received if you were invited or Sent if you are the author. Open the request.",
    second:
      "Check the passage in the preview. Select Related passage or leave Entire article selected. Enter Your comment, then choose Add comment.",
    caption:
      "Camille’s comment about the 15-minute limit stays between Léa and Camille.",
    result:
      "The author can reply or choose Withdraw request and confirm. Record any useful decisions before editing, publishing or discarding the draft. These actions delete the discussion. Comments are never published.",
    fix: "After a connection issue, try again without changing the text. If the discussion disappears, check the revision and your access with the author. Each new revision requires another request.",
  },
  {
    id: "article-conflict",
    role: "contributor",
    title: "Keep both sets of edits",
    first:
      "When a conflict appears, choose Compare. Check the title and underlined differences between This tab and Saved draft. On mobile, scroll through both texts.",
    second:
      "To keep both, check Copy title and choose Create copy. To keep only the saved draft, choose Cancel, then Reload revision and confirm the loss of local edits.",
    caption: "Two different response times in edits of the same private draft",
    result:
      "The copy opens in the same folder with its illustrations. Both titles appear in My drafts. Bring the changes you want to keep into the article you plan to publish. Readers keep the published version until indexing finishes.",
    fix: "If another revision arrives, choose Compare again. After an interruption, retry without changing the copy title. Escape closes the comparison and keeps your edits.",
  },
  {
    id: "article-publish",
    role: "contributor",
    title: "Check the audience and publish",
    first: "Choose Preview and wait for Draft saved. Click Publish.",
    second:
      "Check the title and audience. Confirm with Publish, then track the status in Documents. If review is required, open Review text from Actions.",
    caption: "Confirming title and audience before indexing",
    result:
      "The previous version stays available until the new version is published. The submitted draft leaves My drafts.",
    fix: "If a new version already exists, keep your changes before discarding the draft and editing the latest version. After a rejected review, use Edit article.",
  },
  {
    id: "article-resend",
    role: "contributor",
    title: "Resume after losing the connection during publication",
    first:
      "After confirming Publish, wait for Documents to open. If Publication unconfirmed appears, keep the dialog open and reconnect.",
    second:
      "Select Resend request. This may publish the saved revision if the server never received your first request.",
    caption: "One request for the saved revision even after a lost connection",
    result:
      "You get the same document and a single new version. Track its status in Processing. Readers keep the published version until indexing finishes.",
    fix: "If you closed the dialog, check Documents and then My drafts before you start again. If access was lost, ask the owner to check your publishing grant.",
  },
  {
    id: "article-read",
    role: "member",
    title: "Read the article behind a citation",
    first:
      "In Assistant, open a numbered citation to check the passage and version.",
    second:
      "Choose Read article. Check the table and images in context. Return to the source to Download file.",
    caption: "Reading the cited version with its on-call table",
    result:
      "You see the version published to your audience. The downloaded file includes Markdown and images.",
    fix: "If the article is unavailable, check your organization and access. Ask a new question to find the active version.",
  },
  {
    id: "article-linked",
    role: "member",
    title: "Read a document linked from an article",
    first:
      "In Read article or Preview, choose Linked document. On a keyboard, use Tab and Enter.",
    second:
      "Check the publication title and version. Inspect the passage, choose Read article if available or Download file.",
    caption:
      "A reader with access can check the on-call instruction in its original publication.",
    result:
      "The link opens the version published at the time of reading. Escape takes you back to the original article.",
    fix: "If the document is unavailable, check your active organization and review access with the owner. Access to the original article grants no rights to the linked document.",
  },
  {
    id: "article-anchor",
    role: "member",
    title: "Find the cited section when two headings have the same name",
    first:
      "In Assistant, open the citation for the P1 response time. Check its version number and excerpt.",
    second:
      "Choose Read article. Check the highlighted heading and the delay in the paragraph that follows.",
    caption:
      "The second On-call heading leads to the 5-minute response time in version 2.",
    result:
      "The citation opens a block in the version used for the answer. A cited cell is highlighted in its table. During an edit or after a failed indexing attempt, readers still see the previous published response time.",
    fix: "For an older release without anchors, use Contents to find the excerpt. If the rendering differs, check the source text shown. If the citation is no longer available, ask again.",
  },
  {
    id: "article-publication",
    role: "contributor",
    title: "Compare a draft with the published article",
    first:
      "In Documents, choose Actions and Edit article. Change 15 minutes to 5 minutes and wait for Draft saved.",
    second:
      "Choose Compare with publication. Check the underlined time in the published version and in your revision. Clear Show changes only to read the full text.",
    caption:
      "Readers still see 15 minutes. The author’s private revision says 5 minutes.",
    result:
      "Illustration references remain visible in the text. Added or removed attachments are underlined alongside their reading mode. Choose Back to draft to continue.",
    fix: "If the action is missing, check that the article is published. If another tab changed the revision, keep your edits and reload the draft before comparing.",
  },
  {
    id: "article-edit",
    role: "contributor",
    title: "Revise a published article",
    first:
      "In Documents, open Actions on the article row and select Edit article.",
    second:
      "Edit the draft and publish after reviewing it. Open Actions again to compare versions or restore an earlier one.",
    caption: "Edit action and published version in the Actions menu",
    result:
      "The document keeps its history. Your revision stays private until submission. Rename changes the document title.",
    fix: "If this option is missing, wait for indexing or review to finish and check your rights. Use the editor to revise articles.",
  },
  {
    id: "review-plan",
    role: "contributor",
    title: "Assign content and schedule a review",
    first:
      "In Documents, open the menu for the file or article and select Review and expiry. Under Content owner, choose a contributor for the audience.",
    second:
      "Enter Next review and Expiry in UTC. Both dates are optional. Save and reopen the details to check the dates and owner.",
    caption:
      "Camille Durand should review the on-call procedure before it expires",
    result:
      "The owner can find the content in My content. Assigning a review leaves access unchanged. A review date flags a check, while expiry cuts off access.",
    fix: "If a person is missing, check their membership and publishing grant. For an invalid date, check the time zone and use a future expiry after the review.",
  },
  {
    id: "review-queue",
    role: "contributor",
    title: "Find reviews that are due",
    first:
      "Open Documents and select Reviews in the folder list. On mobile, expand the folder name or All documents first.",
    second:
      "In Filter reviews, select My content, Due for review or Expired. Search by title and open the relevant row.",
    caption:
      "The list distinguishes upcoming work from content without a deadline",
    result:
      "You can see deadlines for content you can maintain. Reassign owner means the person can no longer publish to this audience.",
    fix: "If a row is missing, select All content and clear the search. Then check My access. Archived items stay out of the list unless they have expired.",
  },
  {
    id: "review-confirm",
    role: "contributor",
    title: "Confirm a review",
    first:
      "In Reviews, open the content. Check the indicated version with Download file or Read article. The assigned owner confirms the review. When there is no owner, any contributor for that audience may do so.",
    second:
      "Select Confirm review. Check the version number, optionally enter the next date in UTC and confirm.",
    caption: "The confirmation applies only to version 1 of the procedure",
    result:
      "Details retain the last review, date and checked version. A different publication needs its own review. The expiry date stays unchanged.",
    fix: "If you receive no response, confirm again in the same dialog without changing the date. If the content changed, select Reload details and read the published version again. Save any pending changes before confirming.",
  },
  {
    id: "review-expire",
    role: "contributor",
    title: "Withdraw a publication immediately",
    first:
      "In Reviews, open the content. For a scheduled cutoff, enter Expiry and save. To withdraw it now, select Expire now.",
    second:
      "Check the title and confirm with Expire now. Readers may already have copied answers they received.",
    caption: "Expiry immediately hides the content and its dependent answers",
    result:
      "The content disappears from the library, search and citations. Answers and follow-up turns that depend on it are hidden. Contributors retain access to review details.",
    fix: "Filter by Expired to find the details again. If a version failed during expiry, check its status after renewal before retrying.",
  },
  {
    id: "review-renew",
    role: "contributor",
    title: "Renew or delete expired content",
    first:
      "In Documents, select Reviews and choose Expired. Open the row, check its audience and set the next deadlines. Leaving expiry blank allows indefinite availability.",
    second:
      "Select Renew and confirm. For permanent removal, select Delete and check the title before confirming.",
    caption: "Renewal requires an explicit decision about the expired item",
    result:
      "With a compatible version and index, authorized readers can reopen the source and associated answers. Archived content remains in the archive. Deletion also removes versions and dependent answers.",
    fix: "If the model changed, check Documents and wait for reindexing or handle the newer pending version. Reload the details after a conflict.",
  },
  {
    id: "renew-recovery",
    role: "contributor",
    title: "Recover a decision after a lost connection",
    first:
      "In Reviews, if you receive no response after Save, Confirm review, Expire now or Renew, leave the dialog open. Check the title and wait for the connection to return.",
    second:
      "Repeat the same action without editing the form. In the renewal confirmation, select Renew again.",
    caption: "The dialog stays open to resume renewal of the on-call procedure",
    result:
      "The application confirms the decision without creating another version or shifting the expiry time. Open the details and check the current dates.",
    fix: "If the details have changed, close the confirmation and select Reload details. If access was withdrawn, ask a contributor to that audience to check the publication.",
  },
  {
    id: "audience-roots",
    role: "member",
    title: "Ask about organization-wide publications",
    first:
      "In Documents, choose Global. Under Folders, open Organization-wide publications only. On mobile, open Browse folders first.",
    second:
      "Leave Include subfolders checked and choose Ask about this folder. Check the folder name in Assistant before sending your question.",
    caption: "Accueil Atlas in the organization root including its subfolders",
    result:
      "Only publications intended for the whole organization can supply evidence. Global with All documents also includes your branches and teams.",
    fix: "If the folder is missing, switch back to Global. If Ask about this folder is missing, check that a publication is available and the assistant is configured.",
  },
  {
    id: "folder-recovery",
    role: "contributor",
    title: "Recover a folder after a disconnect",
    first:
      "If you see No response received after Save, keep the New folder dialog open. Check the folder name and audience.",
    second:
      "Once reconnected, choose Save again with the same details. Check the path that opens.",
    caption: "Creating Opérations can resume in the API team",
    result:
      "You open the existing folder or finish creating it. The folder appears only once.",
    fix: "If you closed the dialog, look in the parent folder before starting over. If the audience changed, have your access checked.",
  },
  {
    id: "folders",
    role: "contributor",
    title: "Create and organize folders",
    first:
      "In Documents, choose New folder. Enter Opérations and select Team · API as the audience.",
    second:
      "Check the destination and choose Save. Open Opérations and create Astreinte the same way. On mobile, open Browse folders first.",
    caption: "Creating Opérations at the root of the API team’s documents",
    result:
      "The selected folder appears in the path. Its subfolders and any files you upload there keep this audience.",
    fix: "Use a unique name in this folder without slashes. Open Folder actions to rename or delete a folder. Only empty folders can be deleted. Deleting one erases the conversations restricted to it.",
  },
  {
    id: "tags",
    role: "contributor",
    title: "Tag multiple documents",
    first:
      "In Documents, open Astreinte. Upload Procédure P1 and Téléphones de garde, then check both rows.",
    second:
      "Choose Tags. Enter support, procédure in Tags to add and choose Save.",
    caption: "Adding two tags to both files in the selection",
    result:
      "Tags appear below the titles. Select one in the filters to see matching documents only.",
    fix: "To remove a tag, enter it in Tags to remove. Each document accepts up to 20 tags of 32 characters each.",
  },
  {
    id: "catalogue-views",
    role: "member",
    title: "Choose a working list",
    first: "In Documents, choose Recent. On mobile, open Browse folders first.",
    second:
      "Check the time range above the list. Choose All documents to leave this view.",
    caption: "Recent lists content updated within the past 30 days.",
    result:
      "Contributors also have My drafts, Needs attention for failures and extraction reviews, Due for review for deadlines, and Archived. Import center tracks their uploads.",
    fix: "If a file is missing, check the scope and choose All documents. Drafts remain private.",
  },
  {
    id: "catalogue-text",
    role: "member",
    title: "Compare extracted text with its source",
    first:
      "In Documents, enter minutes in Title or content. Open Procédure P1. Preview shows the first published passages.",
    second:
      "Choose Extracted text. Find page 2 and the 15-minute response time. Choose Download file to compare them with the original.",
    caption: "Both passages of Procédure P1 with their original page numbers",
    result:
      "Versions identifies the published edition and latest upload. Contributors can open Processing to inspect extraction. Escape returns to the list with filters intact.",
    fix: "If the passage is missing, check the published version and page. A pending replacement does not supply text yet.",
  },
  {
    id: "catalogue-access",
    role: "contributor",
    title: "Check access and declare the language",
    first:
      "Open Procédure P1 and select Access. Check the audience path, folder and why you can edit the document.",
    second:
      "Enter fr in Document language and choose Save. Readers can check the reason for their access and the language.",
    caption: "Access to the API team publication and the saved language",
    result:
      "The language is used for filtering. It leaves the interface and original text unchanged. Clear the field to remove the declaration.",
    fix: "If the details changed, choose Reset and check the new values before trying again.",
  },
  {
    id: "catalogue-filters",
    role: "member",
    title: "Combine search filters",
    first:
      "In Documents, open Opérations, leave Include subfolders checked and enter minutes in Title or content. Choose Filters.",
    second:
      "Select PDF, fr, support and the author, then enter a period including the upload. Choose Apply.",
    caption:
      "Type, language, tag, author and date range combined within one folder",
    result:
      "All filters apply together. Outside a folder, Exact audience distinguishes a branch’s own publications from its teams’ publications. Dates include both days in UTC.",
    fix: "If the list is empty, open Filters and choose Reset, then Apply. Also check the status, scope and search text.",
  },
  {
    id: "filter-library",
    role: "member",
    title: "Find a publication",
    first:
      "In Documents, choose Opérations. On mobile, open Browse folders. Keep Include subfolders checked to include Astreinte.",
    second:
      "In Filters, choose the support tag, then Apply. Check Procédure P1. Choose Ask about selection to open the assistant with the selection.",
    caption:
      "Opérations and its subfolders filtered by support with one row checked",
    result:
      "The assistant shows the folder and the number of selected publications. List filters are separate from the restrictions on a question.",
    fix: "If a file is missing, check its publication status and choose All documents to return to all folders. A version being indexed replaces the previous one only when ready.",
  },
  {
    id: "library-pages",
    role: "member",
    title: "Select documents across multiple pages",
    first:
      "In Documents, check Incident escalation. Choose Next at the bottom of the list and check Renewal terms. The header checkbox selects or clears the current page.",
    second:
      "Open Review selection above the list. Compare titles, audience paths and versions. Uncheck the rows to remove and choose Apply.",
    caption:
      "Two documents selected on different pages, in the API and Ventes teams",
    result:
      "The selection holds up to 50 documents. Ask about selection requires a publication for each row. To edit tags or archive the selection you need edit access to every document.",
    fix: "If the entire page would exceed the limit, select individual rows. After a connection failure, choose Retry. If a document is unavailable, choose Uncheck all and start again. Changing a filter, folder or scope clears your choices.",
  },
  {
    id: "folder-scope",
    role: "member",
    title: "Ask about a folder",
    first:
      "In Assistant, choose a scope, then Documents below your question. Choose Opérations. Leave Include subfolders checked or clear it to search this folder only.",
    second:
      "Check the available files. Leave rows unchecked to ask about the entire folder and choose Apply.",
    caption: "Opérations scope including the Astreinte subfolder",
    result:
      "The folder name and subfolder setting stay visible above the question. History resumes the same restrictions. If a subfolder moves during retrieval, only sources in the folder at ranking time can be cited. Each checked file must stay in the folder or one of its included subfolders.",
    fix: "Changing folders clears the checked rows. To leave a restriction that has become unavailable, choose Documents then Entire scope and check the new selection.",
  },
  {
    id: "tag-query",
    role: "member",
    title: "Find a procedure by its tag",
    first:
      "In Documents, check that the Procédure P1 PDF has the support tag. In Assistant, open the Opérations folder including its subfolders.",
    second:
      "Enter “What delay does support specify?” and press Enter. Open citation [1] below the answer.",
    caption: "The cited source shows 15 minutes on page 2 of Procédure P1.",
    result:
      "A complete tag helps rank one passage per authorized publication. Try “P1” alone to exclude P10. If only the tag contains P1, the assistant abstains. Verify the response time in the PDF text. You can also search for the cover title to find the first page.",
    fix: "If “urgent” misses your procedure, try its exact code, such as P1. For a multiword tag, keep all words in order. If another procedure ranks higher, check the right file in Documents and choose Ask about selection.",
  },
  {
    id: "transfer",
    role: "contributor",
    title: "Change the audience of a folder or selection",
    first:
      "Open Folder actions for Opérations or check the files, then choose Change audience. Select Branch · Ingénierie and At the root. To organize files within one audience, use Move.",
    second:
      "Choose Review access. Review readers gaining or losing access and the number of folders, documents and attachments. Choose Confirm transfer within ten minutes.",
    caption:
      "Preview for two folders and two documents with one additional reader",
    result:
      "The folder, its descendants and their documents change audience together. Only the published version remains visible when the audience changes.",
    fix: "If the connection drops, keep the dialog open and confirm again. After ten minutes or a permission change, review access again. Resolve failed uploads before transferring files.",
  },
  {
    id: "transfer-links",
    role: "contributor",
    title: "Review links before transferring an article",
    first:
      "In Documents, check Incident response and choose Change audience. Select Team · Ventes. You need publishing rights in both teams.",
    second:
      "Choose Review access. Find Outgoing internal links and check readers gaining or losing access. If in doubt, choose Cancel.",
    caption:
      "The article includes one internal link. The target name stays private.",
    result:
      "Each occurrence counts, even when the target is unavailable. After Confirm transfer, readers still need access to the target to open it. Links to the article work for its new audience.",
    fix: "If Linked document is unavailable in Read article, ask the contributor to check the target publication and your rights in its audience. The transfer leaves those rights unchanged.",
  },
  {
    id: "archive",
    role: "contributor",
    title: "Archive and reinstate",
    first:
      "Open Folder actions for Opérations or check documents in the list. Choose Archive items.",
    second:
      "Review the folder name or selected titles and confirm with Archive items.",
    caption:
      "Confirming the removal of Opérations and its documents from the library",
    result:
      "Sources, dependent answers and direct links become unavailable. In Archived, choose the folder or Manage archive for documents, then Unarchive to restore access. After a disconnect, retry in the same dialog.",
    fix: "Wait for indexing and unarchive any previously archived items in the folder before archiving it. If the model has changed, review and choose Unarchive and reindex.",
  },
  {
    id: "archive-purge",
    role: "contributor",
    title: "Permanently delete an archive",
    first:
      "In Documents → Archived, open a folder or select documents and choose Manage archive. Select Review deletion.",
    caption:
      "The Opérations folder and its subfolder contain two documents. Verify both counts before confirming.",
    second:
      "To keep the archive, choose Cancel. To erase all versions and attachments, tick the confirmation box and choose Delete permanently within ten minutes.",
    result:
      "The items leave the archive. Conversations restricted to deleted folders are erased and private files are removed in the background.",
    fix: "If the response is lost, repeat the confirmation in the same dialog. After the preview expires, review both counts again. For a protected archive, unarchive it and finish work in progress.",
  },
  {
    id: "version-note",
    role: "contributor",
    title: "Explain a version change",
    first:
      "In Documents, open the file or article by title, then choose Versions. In row v1, select Add note. To edit an existing note, choose Version note.",
    second:
      "Under Reason for the change, explain what changed and why. Check the version number and choose Save.",
    caption:
      "The API on-call note clarifies that the response time includes weekends.",
    result:
      "Contributors in the audience can read this note. Answers never use it. To remove it, choose Version note, then Clear note and confirm. Changing the audience deletes the notes listed in the transfer impact.",
    fix: "If the note is unavailable, check your audience and contribution rights. After a connection loss, keep the window open and read the note again before retrying.",
  },
  {
    id: "version-note-conflict",
    role: "contributor",
    title: "Keep your edits after a concurrent change",
    first:
      "If the note changed, compare your text with Saved note. Check that you are on the correct version.",
    second:
      "Choose Resume my edits and combine the information to keep in Reason for the change.",
    caption:
      "The local edit about public holidays is preserved while comparing the two notes.",
    result:
      "After checking, choose Save. To keep your colleague’s note, cancel and confirm Close anyway.",
    fix: "If the note changes again, repeat the comparison. Restoring a version creates one without a note and keeps the explanation on the original version.",
  },
  {
    id: "compare",
    role: "contributor",
    title: "Compare two versions",
    first:
      "In Documents, open Actions for Astreinte. Under Versions, locate ready editions. Reused vectors shows how many passages required no new computation during import.",
    second:
      "Choose Compare v1. Check the v2 reference at the top and review the changed passages. Click v2 to select another reference. Uncheck Show changes only to include unchanged passages.",
    caption:
      "Weekly and monthly schedules compared, with counts for added and unchanged passages",
    result:
      "The comparison covers indexed passages, pages and sections. Formatting changes alone may be invisible.",
    fix: "If Compare is missing, check your contribution rights and wait for a second version to be published. A failed version cannot be a reference.",
  },
  {
    id: "restore",
    role: "contributor",
    title: "Restore an original",
    first:
      "In Actions, choose Compare v1. Check the contents of v1 and the published version number, then choose Restore v1.",
    second:
      "Verify the title and upcoming version number v3. Choose Confirm restoration. Track indexing in Documents, then reopen Actions and check for Restored from v1.",
    caption: "Confirmation of v3 creation from the v1 original of Astreinte",
    result:
      "Version 2 remains available during processing. Once published, v3 has its own passages. Old citations stay hidden.",
    fix: "If there is a conflict, wait for indexing to finish and reopen Actions. If the integrity check fails, use Replace file with a verified copy.",
  },
  {
    id: "delete",
    role: "contributor",
    title: "Delete a document",
    first:
      "In Documents, locate the title and check the audience. Open Actions and select Delete.",
    second:
      "Check the title in the confirmation and choose Delete. Select Cancel if unsure.",
    caption: "Confirmation before removing all schedule versions",
    result:
      "Access ends immediately. Versions, passages, dependent answers and conversations restricted to a selection containing this document are deleted.",
    fix: "If the action is missing, check your contribution rights for this audience.",
  },
  {
    id: "account",
    role: "member",
    title: "Change language or password",
    first:
      "Open My account. Under Interface language, choose Français, English or Use organization default, then Save.",
    second:
      "To update your password, enter both fields under Change password and select Change password.",
    caption: "Language preference and password change",
    result:
      "Language is saved per organization. A new password applies to your whole account and closes other sessions.",
    fix: "Check the current password and the new length. After repeated failures, wait a minute.",
  },
  {
    id: "organization",
    role: "operator",
    title: "Create an organization",
    first:
      "Under Organizations, select Create organization. Enter its name and the first owner’s email address.",
    second:
      "Check the recipient, choose Create, then Copy link. Send the link privately.",
    caption: "Assigning the first owner",
    result:
      "The organization changes from Pending to Active after acceptance. Its initial language is French.",
    fix: "If the link was lost, select Renew link. The previous link becomes invalid.",
  },
  {
    id: "embeddings",
    role: "operator",
    title: "Choose the embedding model",
    first:
      "Under Embedding model, check the model approved for the platform. This setting applies to organizations using the default model.",
    second:
      "Before the first upload, select a model and choose Save. If documents already exist, check the name of the locked model.",
    caption: "Embedding model locked after initial indexing",
    result:
      "The index and questions use the same model. Language model keys stay separate.",
    fix: "If the choice is locked, schedule reindexing. If the list is empty, check that both services have loaded the local model or configure the dedicated service.",
  },
  {
    id: "structure",
    role: "admin",
    title: "Organize branches and teams",
    first:
      "In Structure, select Create branch or the + beside Branches. Name the branch, choose its parent or the root and select Create.",
    second:
      "Select the branch and then Create team. Name it and choose Create. Open the team to view its members.",
    caption: "The API team under Ingénierie and Plateforme",
    result:
      "The list includes teams in sub-branches. Use the pencil to rename or delete an empty item.",
    fix: "If deletion fails, move child items first and remove assignments and grants.",
  },
  {
    id: "move",
    role: "admin",
    title: "Review a move",
    first:
      "In Structure, select a branch or team. Open the pencil, choose a different parent and select Review access.",
    second:
      "For each person, compare access lost and gained before choosing Confirm move.",
    caption: "Impact of moving Plateforme to Commerce",
    result:
      "The new path appears. People already assigned to Commerce keep that access.",
    fix: "If assignments changed, review the impact again. A branch cannot be its own descendant.",
  },
  {
    id: "invite",
    role: "admin",
    title: "Invite a member",
    first:
      "Open Invitations and select Invite member. Check the address and choose Member or Administrator.",
    second:
      "Choose Create link and then Copy link. Share it only with its recipient.",
    caption: "Invitee email address and role",
    result:
      "Invitations are pending for up to 48 hours. You can revoke or renew them.",
    fix: "If the address already belongs to a member, manage access under Members. Renewing invalidates the previous link.",
  },
  {
    id: "members",
    role: "admin",
    title: "Check team membership",
    first:
      "In Members, find a person by name or email address. Narrow the results with the role filter.",
    second:
      "Check teams, role and status. To limit the list to a branch, open Structure, select the branch and then Members.",
    caption: "Members and assignments in Atlas",
    result:
      "A person can belong to multiple teams. Suspended members remain identifiable.",
    fix: "If the list is empty, clear your search and check the active organization.",
  },
  {
    id: "permissions",
    role: "admin",
    title: "Assign, delegate or suspend",
    first:
      "In Members, choose Manage access on the person’s row. Tick teams and open Contribution permissions to choose audiences.",
    second:
      "To delegate administration, choose Administrator. To block access, select Suspended under Status. Select Save.",
    caption: "Léa’s role, status and team assignments",
    result:
      "Suspension applies immediately to this organization. Active restores access. A grant alone never provides read access.",
    fix: "You cannot suspend yourself or change your own role. The owner role is protected.",
  },
  {
    id: "settings",
    role: "owner",
    title: "Configure the model and language",
    first:
      "In Organization → Settings → Language model, choose an approved provider and generation model.",
    second:
      "If the provider is not connected yet, enter its API key. Choose Save. In Name and language, update the name and default language and select Save.",
    caption: "Selecting the model before entering a key",
    result:
      "Key configured confirms the save. The key is never displayed again. Personal preferences still take priority.",
    fix: "If no providers are available, ask the operator to check approved destinations.",
  },
  {
    id: "configured",
    role: "owner",
    title: "Discover models and test the key",
    first:
      "Open Settings. The list shows approved models that the provider reports as visible to the saved key. Select Refresh to check again. To switch models, select one and choose Save. Test connection sends a short message without documents. Your provider may charge for it.",
    second:
      "To rotate a key, select Replace key, enter the new value and save. To disable generation, choose Remove key and confirm.",
    caption: "Detected model and connection controls",
    result:
      "A successful test shows Connection successful. The next request uses the new key or remains disabled after removal.",
    fix: "If the list is empty, check approved models with the operator. If listing is denied, test the selected model directly. Check generation permissions and project credits separately.",
  },
  {
    id: "provider-changed",
    role: "owner",
    title: "Resume a test after a key change",
    first:
      "In Settings, choose Test connection. If another session changes the key or model during the test, the previous connection’s result is discarded.",
    caption: "Alert when the connection changes during a test",
    second:
      "Choose Reload settings. Check the provider, model and Key configured status. Select Refresh and then Test connection. The provider may charge for another test.",
    result:
      "Connection successful confirms the test with the current settings.",
    fix: "If the key was removed, check with the owner before replacing it. If signed out, sign in again.",
  },
  {
    id: "providers",
    role: "owner",
    title: "Connect multiple providers",
    first:
      "Under Settings → Providers, select Generation for OpenAI, Mistral or Claude, or Embedding for OpenAI or Mistral. Enter the dedicated key and choose Add key.",
    caption:
      "Saved generation keys for OpenAI and Claude and an embedding key for Mistral",
    second:
      "Reopen the checked connection, choose a Model to test and select Test connection. Close the dialog. Under Language model, choose the connected provider and Generation model, then Save.",
    result:
      "Each connection remains available. Switch back to OpenAI without entering its key again. New answers use the saved model only.",
    fix: "If the test fails, check project access to the model and use Replace key on the affected connection. Remove key blocks that use if active. There is no automatic switch to another provider.",
  },
  {
    id: "org-index",
    role: "owner",
    title: "Choose the organization’s embedding model",
    first:
      "Under Settings → Embedding model, select the Embedding provider and Indexing model. If needed, choose Add key to connect this use separately.",
    caption: "Selecting mistral-embed before confirming the change",
    second:
      "Choose Change model. Check where passages and questions will go and select Apply or, if documents have been published, Reindex documents. The provider may charge for this operation.",
    result:
      "Search uses the previous model until reindexing finishes. Uploads and replacements resume after the switch. The generation model stays unchanged.",
    fix: "Use Cancel reindexing to keep the current model. If the job fails, check the dedicated key and submit the change again. To restore the shared model, select Platform default if available.",
  },
  {
    id: "abstention",
    role: "member",
    title: "Understand a missing answer",
    first:
      "If the assistant cannot find an answer, check the scope below the question. It is never broadened automatically.",
    second:
      "In Documents, check that the expected source is ready. Return to Assistant and refine the question.",
    caption: "Abstention after removal from the API team",
    result:
      "No value or reference is invented. A model error shows a separate message.",
    fix: "For a missing document, ask its contributor to check the audience. For a service incident, try again later.",
  },
  {
    id: "status",
    role: "public",
    title: "Troubleshoot a connection problem",
    first:
      "If the service is unavailable, open the status page using the link below.",
    second: "Select Check again.",
    caption: "Service availability",
    result:
      "Service available confirms access to the application and its database.",
    fix: "To look up an HTTP code, open API guide and search for the code, for example 401. To look up a control, open Interface and API and enter its label. If the problem persists, report the time and message to your administrator without passwords, keys or invitation links.",
  },
];
