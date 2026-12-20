# Boucle d’Ouest · Démo

[Installation en français](#fr) · [English instructions](#en) · [Parcours / Walkthrough](#tour)

Boucle d’Ouest loue, collecte et lave de la vaisselle réemployable pour les écoles, les restaurants et les festivals. Les 94 publications originales en français décrivent l’activité au 10 décembre 2026. L’entreprise, les personnes, les références et les chiffres sont fictifs. Les dossiers ont été rédigés avec l’aide d’un modèle local. Le dépôt contient les éditions Markdown finales. Les lieux géographiques servent de décor.

Boucle d’Ouest rents, collects and washes reusable tableware for schools, restaurants and festivals. The 94 French originals describe operations as of 10 December 2026. The company, people, references and figures are fictional. A local model assisted with drafting. Git holds the finished Markdown editions. Real places provide the setting.

| Branche / Branch | Équipes / Teams | Total¹ |
| --- | --- | ---: |
| [Réseau et ateliers](corpus/RES/RES-01.md) | [Tournées et quais](corpus/TRN) · [Lavage et maintenance](corpus/ATG) · [Qualité et traçabilité](corpus/QUA) | 25 |
| [Clients et partenariats](corpus/CLI/CLI-01.md) | [Offres et grands comptes](corpus/VEN) · [Relation usagers](corpus/REL) · [Communication locale](corpus/COM) | 25 |
| [Systèmes et produit](corpus/SYS/SYS-01.md) | [Applications et mobilité](corpus/DEV) · [Données et pilotage](corpus/DAT) | 17 |
| [Ressources et engagements](corpus/RSC/RSC-01.md) | [Contrôle de gestion](corpus/FIN) · [Achats et fournisseurs](corpus/ACH) · [Formation et vie interne](corpus/RHU) | 25 |
| [Toute l’organisation / Entire organization](corpus/BLO) | 2 publications communes visibles dans Global / 2 shared publications visible in Global | 2 |

¹ Chaque équipe publie huit dossiers et chaque branche en publie un. Les totaux supposent que le responsable a accès aux onze équipes. Each team publishes eight dossiers and each branch publishes one. Totals assume an owner assigned to all eleven teams.

<a id="fr"></a>
## Installation opérateur

1. Utilisez un compte existant, seul membre de son organisation dédiée, responsable actif, sans invitation valide. Une nouvelle organisation peut être créée par le parcours habituel d’invitation. L’UUID se trouve dans la liste des organisations du responsable renvoyée par `GET /api/v1/session`. Vérifiez la cible dans la session concernée. Les accès Docker au serveur sont requis. Une adresse seule ne permet pas de lancer l’opération à distance.
2. Depuis la racine du dépôt à la même révision que l’application, conservez la configuration Compose de l’instance, y compris les surcharges éventuelles. Vérifiez que la base est à jour et que le worker fonctionne. Les embeddings configurés pour la cible traiteront les fichiers et peuvent entraîner des frais. La lecture du corpus et la simulation ne sollicitent aucun modèle.
3. Définissez `ORG_ID` et exécutez la simulation ci-dessous. Saisissez l’adresse du responsable à l’invite sans la stocker dans Git. La simulation exécute l’import dans une transaction qui est annulée. Vérifiez `removed`, `created`, `retried` et `ready`.
4. Pour une organisation déjà peuplée, sauvegardez ensemble la base et les fichiers à l’arrêt des écritures. **L’option `--replace-initial` autorise la suppression définitive des anciens documents, de leurs versions, des reçus directs et de l’arbre initial.** Les réponses dépendant des anciennes sources peuvent devenir indisponibles. Ajoutez cette option à la simulation puis à la première installation uniquement si vous voulez ce remplacement. Les dossiers personnalisés, brouillons, archives, imports groupés, conversations restreintes, questions témoins ou versions non prêtes bloquent ce remplacement.
5. Ajoutez `--apply` pour valider l’écriture. L’organisation devient **Boucle d’Ouest · Démo**. Son responsable reçoit les onze affectations et les délégations correspondantes, y compris sur les quatre branches. Son identité, sa connexion, son rôle, sa langue et ses fournisseurs restent inchangés. Aucun compte de collaborateur ni lien d’invitation n’est créé.
6. Attendez la publication des 94 versions. Dans **Documents**, filtrez par `boucle-2026` ou par thème, par exemple `keravel`. Relancez avec `--apply` seul pour vérifier le rejeu, réimporter un fichier manquant ou reprendre un échec récupérable.

<a id="en"></a>
## Operator setup

1. Use an existing active owner as the sole member of a dedicated organization without pending invitations. You can provision a new organization through the normal owner invitation flow. Find its UUID in the owner’s organization list from `GET /api/v1/session`. Verify the target in that session. The command requires server Docker access. An email address alone cannot trigger the import remotely.
2. Run from the repository root at the application revision. Keep the instance’s Compose configuration including any overrides. Check that the database is migrated and the worker is running. Indexing uses the organization’s configured embeddings and may incur charges. Reading the corpus and previewing the transaction require no inference.
3. Set `ORG_ID` and run the preview below. Enter the owner email at the prompt and keep it out of Git. The preview rolls the transaction back. Check `removed`, `created`, `retried` and `ready`.
4. For an existing library, stop writers and back up the database and files together. **`--replace-initial` allows permanent removal of previous documents, versions, direct upload receipts and the initial tree.** Answers depending on previous sources can become unavailable. Append this option to the preview and first install only if replacing that data. Custom folders, drafts, archives, bulk imports, restricted conversations, saved checks or unfinished versions block replacement.
5. Append `--apply` to commit. The organization becomes **Boucle d’Ouest · Démo**. Its owner receives membership and publishing grants for all eleven teams and publishing grants on all four branches. Identity, sign-in, role, language and provider configuration stay intact. The importer creates no employee accounts or invitations.
6. Wait for 94 published versions. In **Documents**, filter by `boucle-2026` or a topic such as `keravel`. Repeat with just `--apply` to verify replay, restore a missing file or retry a recoverable failure.

### Éditions / Editions

Les nouveaux imports utilisent les valeurs rapprochées des registres pour les panneaux de COM-04, les taux de QUA-07 et les collectes de TRN-01. Pour rejouer une évaluation liée aux empreintes initiales, ajoutez `--original` à chaque commande, simulation comprise, sur une organisation dédiée. Une nouvelle version peut masquer les mesures liées à l’ancienne. Gardez le catalogue de référence intact.

New imports use the register totals for signs in COM-04, rates in QUA-07 and pickups in TRN-01. To replay an evaluation tied to the initial digests, add `--original` to each command, including the preview, in a dedicated organization. A new version may hide runs tied to the previous one. Keep the reference catalog intact.

### Commandes / Commands

```sh
export ORG_ID=00000000-0000-0000-0000-000000000001
docker compose ps
docker compose run --rm --no-deps -v "$PWD/demo:/app/demo:ro" app python -m demo.import_corpus --org "$ORG_ID"
docker compose run --rm --no-deps -v "$PWD/demo:/app/demo:ro" app python -m demo.import_corpus --org "$ORG_ID" --apply
```

La commande vérifie l’empreinte SHA-256, le titre et l’audience. Un conflit d’édition, une structure modifiée ou une perte de droits arrête la transaction. Vérifiez la référence dans **Documents** et les droits dans **Mes accès**. Après validation, le worker poursuit l’indexation même si la commande s’interrompt. Sur `check_version` ou après 20 minutes, consultez **Traitement**, corrigez la cause et rejouez. Le rejeu d’une édition identique ne crée aucune version. Pour annuler le remplacement initial, restaurez la paire sauvegardée sur une instance isolée et vérifiez-la avant toute remise en service.

The command checks SHA-256, title and audience. Conflicting editions, changed structure or lost grants stop the transaction. Check the reference in **Documents** and permissions in **My access**. After commit the worker continues even if the command stops. On `check_version` or after 20 minutes, inspect **Processing**, address the cause and replay. Identical editions create no new versions. To undo the initial replacement, restore the paired backup to an isolated instance and verify it before returning it to service.

<a id="tour"></a>
## Parcours / Walkthrough

Dans **Assistant**, choisissez le périmètre indiqué. Posez la question puis ouvrez la citation dans la source. In **Assistant**, select the indicated scope, ask the question and open the cited passage. The originals and sample queries are in French.

| Périmètre / Scope | Question | Repère / Evidence |
| --- | --- | --- |
| Global | Où se trouvent les deux centres de lavage de Boucle d’Ouest ? | [BLO-01](corpus/BLO/BLO-01.md) · Rezé et Cesson |
| Réseau et ateliers | À quelle heure ferme la réservation de la navette intersites ? | [RES-01](corpus/RES/RES-01.md) · 10 h |
| Tournées et quais | À quelle heure part la tournée KER-17 ? | [TRN-01](corpus/TRN/TRN-01.md) · 7 h 10 |
| Lavage et maintenance | Combien d’assiettes de Traverse ont nécessité une seconde passe ? | [ATG-04](corpus/ATG/ATG-04.md) · 216 |
| Relation usagers | Quel avoir a été validé pour TRV-88 ? | [REL-05](corpus/REL/REL-05.md) · 54 € HT |
| Applications et mobilité | Combien de consignes ont été affichées deux fois pendant INC-427 ? | [DEV-02](corpus/DEV/DEV-02.md) · 63 |
| Données et pilotage | Quel est le taux R30 de la cohorte d’octobre ? | [DAT-01](corpus/DAT/DAT-01.md) · 96,4 % |

Avec la seule affectation **Tournées et quais**, les totaux attendus sont 11 dans Global, 9 dans Réseau et ateliers et 8 dans l’équipe. L’accès direct à ATG-04 est refusé. With only **Tournées et quais** membership expect 11 in Global, 9 in Réseau et ateliers and 8 in the team. Direct access to ATG-04 is denied.

`make check-core` lance [les tests sur PostgreSQL isolé](../tests/test_demo.py), dont l’extraction, le remplacement, le rejeu et les refus d’accès. It runs the [isolated PostgreSQL tests](../tests/test_demo.py) for extraction, replacement, replay and access denial.
