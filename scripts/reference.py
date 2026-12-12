"""Build the bilingual API reference and executable cURL snippets from OpenAPI."""

import json
import re
from pathlib import Path

# Access level, French task, English task, jq expression for a fictitious payload.
operations = {
    "health": (
        "public",
        "Vérifier PostgreSQL et pgvector",
        "Check PostgreSQL and pgvector",
        "",
    ),
    "login": (
        "public",
        "Ouvrir une session de 12 h",
        "Start a 12-hour session",
        "{email:env.EMAIL,password:env.PASSWORD}",
    ),
    "session": (
        "signed",
        "Lire son profil et les organisations actives",
        "Read profile and active organizations",
        "",
    ),
    "logout": ("signed", "Fermer la session courante", "End current session", ""),
    "password": (
        "signed",
        "Changer son mot de passe et révoquer les autres sessions",
        "Change password and revoke other sessions",
        "{current:env.PASSWORD,password:env.NEXT_PASSWORD}",
    ),
    "organizations": (
        "operator",
        "Lister les organisations et leurs responsables",
        "List organizations and owners",
        "",
    ),
    "create_organization": (
        "operator",
        "Créer une organisation et inviter son responsable",
        "Create an organization and invite its owner",
        '{name:"Atlas",email:env.OWNER_EMAIL}',
    ),
    "renew_owner_invitation": (
        "operator",
        "Renouveler une invitation de responsable en attente",
        "Renew a pending owner invitation",
        "",
    ),
    "preview_invitation": (
        "public",
        "Vérifier une invitation privée",
        "Preview a private invitation",
        "{token:env.TOKEN}",
    ),
    "accept": (
        "public",
        "Accepter une invitation avec le mot de passe choisi ou existant",
        "Accept an invitation with a new or existing password",
        '{token:env.TOKEN,name:"Camille Durand",password:env.PASSWORD}',
    ),
    "choose": (
        "member",
        "Sélectionner une organisation active",
        "Select an active organization",
        "",
    ),
    "preference": (
        "member",
        "Changer sa langue ou rétablir la valeur par défaut avec null",
        "Set personal language or restore default with null",
        '{language:"en"}',
    ),
    "access": (
        "member",
        "Vérifier ses équipes, branches et délégations effectives",
        "Check effective teams, branches and grants",
        "",
    ),
    "read_directory": (
        "admin",
        "Lire branches, équipes, membres et invitations",
        "Read branches, teams, members and invitations",
        "",
    ),
    "create_node": (
        "admin",
        "Créer une branche ou une équipe. Une équipe exige une branche",
        "Create a branch or team. A team requires a branch",
        "{name:env.NAME,parent_id:(env.PARENT_ID // null)}",
    ),
    "preview_move": (
        "admin",
        "Prévisualiser les effets avant déplacement",
        "Preview the impact before moving",
        "{name:env.NAME,parent_id:(env.PARENT_ID // null)}",
    ),
    "update_node": (
        "admin",
        "Renommer ou déplacer avec la confirmation de prévisualisation",
        "Rename or move with the preview confirmation",
        "{name:env.NAME,parent_id:(env.PARENT_ID // null),confirmation:env.CONFIRMATION}",
    ),
    "delete_node": (
        "admin",
        "Supprimer une branche ou une équipe vide",
        "Delete an empty branch or team",
        "",
    ),
    "invite": (
        "admin",
        "Inviter un membre ou renouveler son lien de 48 h",
        "Invite a member or renew their 48-hour link",
        '{email:env.MEMBER_EMAIL,role:"member"}',
    ),
    "revoke": (
        "admin",
        "Révoquer une invitation en attente",
        "Revoke a pending invitation",
        "",
    ),
    "update_member": (
        "admin",
        "Remplacer le rôle, l’état, les équipes et les délégations. Responsable protégé",
        "Replace role, status, teams and grants. Owner protected",
        '{role:"member",active:true,teams:[env.TEAM_ID],grants:{common:false,branches:[],teams:[env.TEAM_ID]}}',
    ),
    "defaults": (
        "owner",
        "Renommer et définir la langue par défaut",
        "Rename and set the default language",
        '{name:"Atlas",language:"fr"}',
    ),
    "generation_settings": (
        "owner",
        "Lister les modèles autorisés et vérifier la présence de la clé",
        "List approved models and check key status",
        "",
    ),
    "configure": (
        "owner",
        "Enregistrer ou remplacer une clé. Omettre key pour changer seulement de modèle",
        "Save or replace a key. Omit key to change only the model",
        "{provider:env.PROVIDER,model:env.MODEL,key:env.DEMO_KEY}",
    ),
    "discover_models": (
        "owner",
        "Détecter les modèles approuvés visibles avec la clé enregistrée. Liste vide si aucun ne correspond",
        "Discover approved models visible to the saved key. Returns an empty list when none match",
        "",
    ),
    "test_connection": (
        "owner",
        "Tester la connexion avec un message synthétique potentiellement facturé",
        "Test the connection with a potentially billable synthetic message",
        "",
    ),
    "remove_key": (
        "owner",
        "Retirer la clé et désactiver la génération",
        "Remove the key and disable generation",
        "",
    ),
}


def generate() -> None:
    spec = json.loads(Path("openapi.json").read_text())
    routes = {
        op["operationId"].split("_api_v1_")[0]: (verb.upper(), path, op)
        for path, methods in spec["paths"].items()
        for verb, op in methods.items()
    }
    assert routes.keys() == operations.keys()
    reference = []
    for action, (role, fr, en, body) in operations.items():
        verb, path, op = routes[action]
        assert ("requestBody" in op) == bool(body)
        status = next(code for code in op["responses"] if code.startswith("2"))
        schema = op["responses"][status]["content"]["application/json"]["schema"]
        payload = schema.get("items", schema)["$ref"].split("/")[-1]
        fields = spec["components"]["schemas"][payload]["properties"]
        output = (
            payload + ("[]" if "items" in schema else "") + " · " + ", ".join(fields)
        )
        url = re.sub(r"{(\w+)}", lambda m: "$" + str(m.group(1)).upper(), str(path))
        command = f'curl -sS --fail-with-body --max-time 20 -X {verb} "$BASE_URL{url}" -o "$OUT"'
        if role != "public" or action in ("login", "accept"):
            command += ' -b "$JAR" -c "$JAR"'
        if role != "public" and verb != "GET":
            command += ' -H "X-CSRF-Token: $CSRF"'
        if body:
            command = f"jq -nc '{body}' | " + command + " --json @-"
        reference.append(
            {
                "id": action,
                "role": role,
                "fr": fr,
                "en": en,
                "route": verb + " " + path,
                "status": status,
                "output": output,
                "errors": [key for key in op["responses"] if key != status],
                "curl": command,
            }
        )
    Path("web/src/reference.json").write_text(
        json.dumps(reference, ensure_ascii=False, indent=2) + "\n"
    )


if __name__ == "__main__":
    generate()
