"""Editable starting points. Only a contributor's saved text enters a draft."""

from typing import Literal

from service import schemas as s
from service.errors import Problem
from service.visibility import Visibility


class ArticleTemplate(s.Payload):
    id: Literal["blank", "procedure", "faq", "incident"]
    title: str
    markdown: str


def require_contributor(rights: Visibility) -> None:
    grants = rights.access.grants
    if not (grants.common or grants.teams or grants.branches):
        raise Problem("forbidden", 403)


def templates(rights: Visibility, language: s.Language) -> list[ArticleTemplate]:
    require_contributor(rights)
    fr = language == "fr"
    return [
        ArticleTemplate(
            id="blank", title="Page vierge" if fr else "Blank page", markdown=""
        ),
        ArticleTemplate(
            id="procedure",
            title="Procédure" if fr else "Procedure",
            markdown="""## Objectif

Quel résultat faut-il obtenir ?

## Prérequis

- Accès nécessaire
- Matériel ou logiciel

## Étapes

1. Préparer l’intervention.
2. Effectuer l’opération.

## Vérification

Comment confirmer le résultat ?

## En cas d’échec

Indiquer la marche à suivre et le contact."""
            if fr
            else """## Goal

What result do you need?

## Prerequisites

- Required access
- Equipment or software

## Steps

1. Prepare for the task.
2. Perform the operation.

## Verification

How do you confirm the result?

## Troubleshooting

Describe what to do and who to contact.""",
        ),
        ArticleTemplate(
            id="faq",
            title="FAQ",
            markdown="""## Qui peut utiliser ce service ?

Préciser les conditions d’accès.

## Comment faire une demande ?

Indiquer le canal et les informations à fournir.

## Où suivre ma demande ?

Indiquer comment vérifier son avancement."""
            if fr
            else """## Who can use this service?

List the access requirements.

## How do I submit a request?

Specify where to send it and what to include.

## Where can I track my request?

Explain how to check progress.""",
        ),
        ArticleTemplate(
            id="incident",
            title="Résolution d’incident" if fr else "Incident resolution",
            markdown="""## Symptômes

Décrire le message observé et le service touché.

## Diagnostic

- Vérifier le périmètre affecté.
- Identifier la cause.

## Résolution

1. Appliquer le correctif.
2. Vérifier le retour au fonctionnement normal.

## Escalade

Quand et qui contacter ?"""
            if fr
            else """## Symptoms

Describe the message and the affected service.

## Diagnosis

- Check the extent of the impact.
- Identify the cause.

## Resolution

1. Apply the fix.
2. Verify normal operation.

## Escalation

When should you escalate and who should you contact?""",
        ),
    ]
