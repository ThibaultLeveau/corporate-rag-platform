export type Task = {
  id: string;
  role: "member" | "owner" | "admin" | "public" | "operator";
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
    fix: "Une organisation manque ? Faites vérifier votre appartenance active et l’adresse invitée.",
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
      "Saisissez la clé API de cette organisation et choisissez Enregistrer. Dans Identité et langue, mettez à jour le nom et la langue par défaut, puis Enregistrer.",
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
    fix: "Si la liste est vide, vérifiez les modèles autorisés avec l’opérateur. Si la lecture est refusée, testez directement le modèle choisi. Vérifiez séparément les droits de génération et les crédits du projet. Changer de fournisseur exige une nouvelle clé.",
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
    fix: "Si l’incident persiste, signalez l’heure et le message à l’administrateur, sans mot de passe, clé ou lien d’invitation.",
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
    fix: "Missing an organization? Ask your administrator to check your active membership and invited address.",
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
      "Enter this organization’s API key and choose Save. In Name and language, update the name and default language and select Save.",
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
    fix: "If the list is empty, check approved models with the operator. If listing is denied, test the selected model directly. Check generation permissions and project credits separately. Switching providers requires a new key.",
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
    fix: "If the problem persists, report the time and message to your administrator without passwords, keys or invitation links.",
  },
];
