# Corporate RAG for ServiceNow · 1.1.0

## Français · installation administrateur

Le paquet scoped `x_crag_bridge` est destiné à une instance de développement autorisée. La construction locale et le simulateur ne valident aucune famille ServiceNow. L’administrateur est nécessaire une fois par instance pour installer la table temporaire, les ACL, les ressources REST, le panneau et les profils OAuth. Les agents utilisent ensuite le bouton du formulaire.

1. Confirmer les droits d’installation, l’autorisation d’ajouter une table privée, Knowledge Management avec versions, l’accès REST aux articles et aux pièces jointes, le chiffrement réversible des champs Password2 et le droit d’exécuter la tâche de nettoyage. Vérifier les restrictions inter-applications et le fonctionnement du panneau sur le Workspace visé. Vérifier la rétention des sauvegardes et désactiver toute trace du contenu des requêtes. En cas de doute, garder le sens concerné désactivé.
2. Depuis le répertoire `servicenow`, construire le ZIP avec les commandes communes ci-dessous. Utiliser uniquement l’alias SDK de l’instance de développement explicitement autorisée. Conserver la version et la somme de contrôle. Installer avec le SDK depuis le projet construit. Le ZIP est le paquet d’application du SDK.
3. Dans Corporate RAG, ouvrir **Paramètres → Intégrations → ServiceNow → Installer**. Saisir l’origine exacte, l’environnement et les usages. Sélectionner **Suivant**, puis **Copier la fiche**. Faire autoriser cette seule origine par l’opérateur. Renseigner la propriété privée **x_crag_bridge.configuration** à partir de la fiche en adaptant l’exemple commun. Conserver les secrets dans les registres d’identifiants. Le champ installation est l’UUID de la connexion. L’instance et le RAG sont deux origines HTTPS sans barre finale.
4. Suivre la matrice des rôles. Créer trois clients OAuth distincts si les deux sens sont utilisés. Vérifier la propriété `glide.oauth.inbound.client.credential.grant_type.enabled`, chaque OAuth Application User, les restrictions REST API Auth Scope et le consentement avant tout changement global. Si Client Credentials manque, ne pas utiliser de compte administrateur de secours. Enregistrer exactement l’URI HTTPS de la fiche pour le lecteur avec code d’autorisation, PKCE S256 et renouvellement. Garder les secrets hors du navigateur après saisie et hors des journaux.
5. Pour le mode privé, le serveur RAG initie tous les échanges HTTPS vers l’instance. Vérifier les ACL de la table avec deux agents et un utilisateur sans rôle, le chiffrement des champs et la suppression après expiration. Pour le mode direct seulement, préparer un REST Message **Corporate RAG dispatch**, méthode **post**, avec profil Basic serveur dédié, secret ASCII aléatoire et destination exacte `rag_origin` suivie de `/api/v1/integrations/servicenow/dispatch`. Reporter ce couple dans l’usage dispatch côté RAG. Refuser toute redirection. Le trajet retour reste nécessaire. Ne jamais rendre le RAG public.
6. Sur données fictives, confirmer le format de `article_id` (32 chiffres hexadécimaux), la version affichée, la langue, le fuseau des dates, les critères Knowledge et les blocs, la lecture de fichiers et le rendu délégué. Le pilote exclut les articles expirant aujourd’hui dès 00 h UTC. Tester l’interdiction d’accès à la file par Table API, la vérification de session et du jeton CSRF, la purge, la taille et la décryption des réponses. Activer uniquement les indicateurs vérifiés. **Tester la lecture**, sélectionner la base et la destination, retester avec un premier article témoin muni d’un PDF si nécessaire. Définir les dossiers et sources recherchables, tester le deuxième trajet puis activer chaque usage séparément. Le test d’appairage n’atteste pas l’affichage dans le formulaire.
7. Chaque lecteur ouvre **Mon compte → ServiceNow → Associer mon compte** dans un navigateur joignant les deux sites. Sur un incident fictif enregistré, choisir **Corporate RAG**, relire « VPN, erreur 809 », retirer toute donnée personnelle puis rechercher. Vérifier les deux preuves pour le support et la seule procédure pour l’autre lecteur, le retrait de l’article, l’annulation et l’absence d’écriture dans le ticket. Tester la réponse séparément si elle est autorisée. Le widget privé **Corporate RAG** peut être placé par l’administrateur sur un portail compatible après activation de portal. Aucune inscription automatique dans AI Search.
8. Pour une mise à niveau, désactiver la connexion, sauvegarder les réglages hors dépôt, vider les demandes et installer la version compatible avec le même scope sans réinstallation destructive. Refaire les contrôles avant réactivation. Après clonage, effacer la propriété et régénérer les clients. Pour retirer le connecteur, simuler, désactiver puis confirmer la purge dans Corporate RAG. Contrôler les copies et fichiers, révoquer OAuth, enlever les profils, les rôles et le widget, vérifier la file vide puis désinstaller le paquet si aucune autre utilisation ne subsiste. Restaurer les deux versions compatibles et les réglages sauvegardés si nécessaire.

## English · administrator installation

The scoped package `x_crag_bridge` targets an authorized development instance. A local build and simulator cannot validate a ServiceNow release. An administrator installs the temporary table, ACLs, REST resources, panel and OAuth profiles once per instance. Agents then use the form button.

1. Confirm installation rights, entitlement to one private table, versioned Knowledge Management, article and attachment REST access, reversible Password2 encryption and scheduled cleanup. Verify cross-scope restrictions and panel support in the target Workspace. Review backup retention and disable request content logging. Keep any uncertain direction disabled.
2. From `servicenow`, build the ZIP with the shared commands below. Use only the SDK alias for an explicitly authorized development instance. Record version and checksum. Install using the SDK from the built project. The ZIP is the SDK application package.
3. In Corporate RAG open **Settings → Integrations → ServiceNow → Install**. Enter the exact origin, environment and use cases. Select **Next**, then **Copy handout**. Ask the platform operator to allow only this origin. Populate private property **x_crag_bridge.configuration** from the handout using the shared example. Keep secrets in credential stores. Installation is the connection UUID. The instance and RAG values are HTTPS origins without a trailing slash.
4. Follow the role matrix. Create three separate OAuth clients for both directions. Check `glide.oauth.inbound.client.credential.grant_type.enabled`, each OAuth Application User, REST API Auth Scope restrictions and approval before any global change. If Client Credentials is unavailable, keep the affected direction disabled. Register the exact HTTPS callback from the handout for the reader with authorization code, PKCE S256 and refresh. Keep secrets out of logs and browser storage.
5. In private mode the RAG server initiates all HTTPS exchanges to the instance. Check table ACLs with two agents and an unprivileged user, field encryption and removal after expiration. For direct mode only, create a **Corporate RAG dispatch** REST Message with **post** method, dedicated server Basic profile, random ASCII secret and exact endpoint `rag_origin` followed by `/api/v1/integrations/servicenow/dispatch`. Set the same pair for dispatch in RAG. Reject redirects. The return route is still required. Never make RAG public.
6. On synthetic data verify `article_id` (32 hex digits), display version, language, date timezone, Knowledge criteria and blocks, file access and delegated rendering. The pilot excludes articles expiring today from 00:00 UTC. Test Table API denial on the queue, session and CSRF validation, cleanup, response size and decryption. Set only verified flags. Test reading, select the base and destination, then repeat with a sample first article containing a PDF if needed. Set searchable folders and sources, test the return route and enable each direction independently. The pairing test does not establish form display.
7. Each reader opens **My account → ServiceNow → Link my account** in a browser reaching both sites. On a saved synthetic incident, choose **Corporate RAG**, review “VPN, error 809”, remove personal data and search. Check both proofs for support and just the procedure for the other reader, article withdrawal, cancellation and absence of ticket writes. Test answers separately if allowed. An administrator may place the private **Corporate RAG** widget on a compatible portal after enabling portal. There is no automatic AI Search registration.
8. For upgrades disable the connection, back up configuration outside the repository, drain requests and install a compatible release using the same scope without destructive reinstallation. Repeat checks before reactivation. Clear the property and replace clients after cloning. To remove the connector, simulate, disable and confirm purge in Corporate RAG. Check copies and files, revoke OAuth, remove profiles, roles and widget, verify an empty queue, then uninstall the application when unused. Restore compatible versions and saved configuration together if necessary.

## Construction locale / Local build

```sh
npm ci --ignore-scripts
npm test
npm run build
shasum -a 256 target/corporate_rag_servicenow_1_1_0.zip
```

## Instance de développement autorisée uniquement / Authorized development instance only

```sh
npx now-sdk auth --add "$SN_DEV_ORIGIN" --type oauth --alias crag-dev
npx now-sdk install --auth crag-dev
```

## Appairage fictif / Synthetic pairing

```json
{
  "instance": "https://sandbox.service-now.com",
  "environment": "dev",
  "installation": "00000000-0000-4000-8000-000000000001",
  "rag_origin": "https://rag.example.org",
  "index_user": "11111111111111111111111111111111",
  "queue_user": "22222222222222222222222222222222",
  "transport": "private",
  "profile": "support-it",
  "queue_verified": false,
  "knowledge_verified": false,
  "answers": false,
  "advanced_answers": false,
  "workspace_verified": false,
  "workflow_verified": false,
  "events_verified": false,
  "virtual_agent_verified": false,
  "zing_verified": false,
  "forms": {},
  "publications": {},
  "portal": false
}
```

| Rôle / Role | Identité / Identity | Accès minimal / Minimum access |
| --- | --- | --- |
| x_crag_bridge.index | Client Credentials · index_user | probe, inventory, window, verify, Knowledge REST, kb_knowledge, kb_category, kb_knowledge_base |
| x_crag_bridge.queue | Client Credentials · queue_user | ping, claim, progress, deliver |
| x_crag_bridge.reader | Utilisateur délégué / Delegated user | me, check, Knowledge REST, kb_knowledge, kb_category |
| x_crag_bridge.agent | Agent interactif / Interactive agent | panel, incident, short_description |
| x_crag_bridge.portal | Libre-service / Self-service | panel, widget |
| x_crag_bridge.workflow | Agent interactif / Interactive agent | crag_retrieve, crag_answer, crag_status, crag_cancel |
| x_crag_bridge.diagnostics | Exploitation / Operations | x_crag_bridge_diagnostics.do, diagnose |

[Réglages facultatifs, essais et restrictions / Optional settings, checks and restrictions](OPTIONS.md)

## Références par version / Release-specific references

[ServiceNow SDK](https://www.servicenow.com/docs/r/application-development/servicenow-sdk/build-deploy-application-now-sdk.html) · [Knowledge REST](https://www.servicenow.com/docs/r/api-reference/rest-apis/knowledge-api.html) · [OAuth Client Credentials](https://www.servicenow.com/docs/r/platform-security/authentication/client-credentials.html) · [REST ACL](https://www.servicenow.com/docs/r/api-reference/rest-api-explorer/t_WbSvcOpRqACL.html)

[Recette, mesures et limites / Verification, measurements and limits](VALIDATION.md)
