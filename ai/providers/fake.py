"""Deterministic provider: no model, no network.

Used by the test suite and the CI, and as a demonstration fallback. It reads
keywords in the ticket, which is enough to exercise the whole chain
(prompt -> JSON -> validation -> suggestion -> human review).
"""

import json
import re

from .base import ProviderResponse

CATEGORY_KEYWORDS = [
    ("Sécurité", ["virus", "antivirus", "hameçonnage", "phishing", "suspect", "lien"]),
    ("Réseau", ["internet", "wi-fi", "wifi", "vpn", "réseau", "serveur de fichiers"]),
    ("Comptes et accès", ["mot de passe", "compte", "accès", "droits", "bloqué"]),
    ("Messagerie", ["mail", "e-mail", "messagerie", "boîte", "calendrier"]),
    ("Logiciel", ["logiciel", "excel", "licence", "application", "installer"]),
    ("Matériel", ["imprimante", "écran", "clavier", "souris", "poste", "caisse"]),
]
CRITICAL_WORDS = ["plus personne", "aucun poste", "arrêt", "perte de données", "virus"]
HIGH_WORDS = ["bloqué", "urgent", "demain", "plus encaisser", "plusieurs"]
LOW_WORDS = ["oublié", "lent", "accès au dossier"]


def _field(user: str, label: str) -> str:
    match = re.search(rf"{label}\s*:\s*(.+)", user)
    return match.group(1).strip() if match else ""


class FakeProvider:
    name = "fake"
    model_name = "fake-keywords-v1"

    def complete_json(self, *, system: str, user: str, schema: dict) -> ProviderResponse:
        properties = schema.get("properties", {})
        if "category" in properties:
            result = self._classify(user.lower(), properties["category"].get("enum", []))
        else:
            result = self._summarize(user)
        return ProviderResponse(
            content=json.dumps(result, ensure_ascii=False), model=self.model_name
        )

    def _classify(self, text: str, allowed: list[str]) -> dict:
        category, found = (allowed[0] if allowed else "Autre"), []
        for name, words in CATEGORY_KEYWORDS:
            hits = [w for w in words if w in text]
            if hits and name in allowed:
                category, found = name, hits
                break
        if any(w in text for w in CRITICAL_WORDS):
            priority = "CRITICAL"
        elif any(w in text for w in HIGH_WORDS):
            priority = "HIGH"
        elif any(w in text for w in LOW_WORDS):
            priority = "LOW"
        else:
            priority = "MEDIUM"
        reason = ", ".join(found) if found else "aucun mot-clé"
        return {
            "category": category,
            "priority": priority,
            "justification": f"Classification par mots-clés (mode simulé) : {reason}.",
            "confidence": "MEDIUM" if found else "LOW",
        }

    def _summarize(self, user: str) -> dict:
        title = _field(user, "Titre")
        description = _field(user, "Description")
        return {
            "summary": f"{title}. {description[:200]}".strip(),
            "problem": title or "Non précisé",
            "actions_done": [],
            "actions_remaining": ["Diagnostiquer le problème avec le client."],
            "missing_information": ["Résumé simulé : brancher un modèle pour une analyse réelle."],
        }
