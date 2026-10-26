"""Module 3 — Axe 2 : Garde-fous de sécurité, bienveillance & rappels introspectifs.

Détection de détresse émotionnelle / signaux critiques sans diagnostic médical,
proposition bienveillante de soutien (psy, proches, lignes d'écoute 24/7)
et rappels d'inactivité orientés introspection.
"""

from __future__ import annotations

import random
import re
from datetime import timedelta
from django.utils import timezone

from .models import EntreeJournal
from .services import NotificationService


# Motifs et lexique de détresse critique (idées suicidaires, désespoir profond)
CRITICAL_PATTERNS = [
    r"\b(suicide|suicidaire|suicider)\b",
    r"\b(envie\s+d['’]en\s+finir|en\s+finir\s+avec\s+la\s+vie)\b",
    r"\b(je\s+veux\s+mourir|envie\s+de\s+mourir)\b",
    r"\b(plus\s+la\s+force\s+de\s+vivre|marre\s+de\s+vivre)\b",
    r"\b(mettre\s+fin\s+[aà]\s+mes\s+jours)\b",
    r"\b(dispara[iî]tre\s+pour\s+toujours)\b",
    r"\b(personne\s+ne\s+me\s+regrettera)\b",
    r"\b(je\s+ne\s+sers\s+[aà]\s+rien|aucun\s+espoir)\b",
    r"\b(tout\s+arr[eê]ter)\b",
]

# Banques de questions d'introspection pour les rappels d'inactivité
INTROSPECTIVE_PROMPTS = [
    "Quel a été votre plus petit moment de paix ou de joie ces dernières 48h ?",
    "Y a-t-il une pensée ou une émotion que vous aimeriez déposer par écrit pour vous libérer ?",
    "Si vous deviez décrire votre état d'esprit du moment en 3 mots, lesquels choisiriez-vous ?",
    "Qu'avez-vous appris d'important sur vous-même ou sur votre semaine récemment ?",
    "Qu'est-ce qui vous ferait du bien en ce moment même ?",
    "Prenez une grande respiration : quel est le moment le plus marquant de vos derniers jours ?",
]


class SafetyService:
    """Service éthique de détection de détresse et d'accompagnement bienveillant."""

    @classmethod
    def analyze_text(cls, text: str) -> dict:
        """Détecte la présence de signaux de détresse dans un texte donné."""
        text_lower = (text or '').lower()
        matched = []
        for pat in CRITICAL_PATTERNS:
            if re.search(pat, text_lower, re.IGNORECASE):
                matched.append(pat)

        if matched:
            return {
                'detected': True,
                'level': 'critical',
                'matched_count': len(matched),
            }
        return {'detected': False, 'level': 'none', 'matched_count': 0}

    @classmethod
    def check_user_safety(cls, user) -> dict:
        """
        Évalue l'état de sécurité émotionnelle de l'utilisateur sur ses entrées récentes :
        1. Présence d'idées suicidaires / détresse aiguë dans les écrits récents (7j).
        2. Ou persistance d'humeur difficile prolongée (ex: 3+ entrées difficiles d'affilée).
        """
        today = timezone.localdate()
        recent_entries = (
            EntreeJournal.objects.filter(
                author=user,
                entry_date__gte=today - timedelta(days=7),
            )
            .order_by('-entry_date', '-created_at')
        )

        has_critical_signal = False
        sample_title = ''
        for entry in recent_entries:
            content_to_check = f"{entry.title} {entry.content}"
            res = cls.analyze_text(content_to_check)
            if res['detected']:
                has_critical_signal = True
                sample_title = entry.title
                break

        # Vérifier humeur difficile prolongée (3 entrées consécutives avec humeur difficile)
        latest_moods = list(
            EntreeJournal.objects.filter(author=user)
            .exclude(mood='')
            .order_by('-entry_date', '-created_at')
            .values_list('mood', flat=True)[:4]
        )
        prolonged_difficult = len(latest_moods) >= 3 and all(m == 'difficile' for m in latest_moods[:3])

        if not has_critical_signal and not prolonged_difficult:
            return {'has_alert': False}

        is_critical = has_critical_signal

        return {
            'has_alert': True,
            'level': 'critical' if is_critical else 'warning',
            'title': "Un moment délicat ? Nous sommes là avec vous.",
            'message': (
                "Nous avons remarqué que vos récents écrits reflètent une période particulièrement lourde ou douloureuse. "
                "Vous n'avez pas à traverser cela seul(e)."
            ),
            'psy_advice': (
                "Consulter un psychologue ou un thérapeute est une démarche bienveillante et salutaire envers vous-même. "
                "Ces professionnels offrent un espace neutre, sécurisant et sans jugement pour déposer ce qui pèse."
            ),
            'proche_advice': (
                "Prenez le temps d'appeler ou de voir une personne de confiance (un ami cher, un parent, un proche) "
                "pour partager simplement votre ressenti."
            ),
            'emergency_contacts': [
                {
                    'label': "Numéro National de Prévention du Suicide (France)",
                    'number': "3114",
                    'detail': "Gratuit, anonyme et disponible 24h/24 et 7j/7.",
                },
                {
                    'label': "Ligne d'écoute et de soutien psychologique (Tunisie)",
                    'number': "80 10 14 14",
                    'detail': "Ligne verte gratuite d'assistance et d'écoute.",
                },
                {
                    'label': "Samu / Urgences médicales",
                    'number': "15 ou 112",
                    'detail': "Pour toute situation d'urgence vitale immédiate.",
                },
            ],
            'sample_entry_title': sample_title,
        }

    @classmethod
    def check_inactivity_and_notify(cls, user) -> bool:
        """
        Rappels intelligents : si aucune entrée n'a été rédigée depuis > 2 jours,
        envoie une notification avec une question d'introspection ciblée.
        """
        last_entry = (
            EntreeJournal.objects.filter(author=user)
            .order_by('-entry_date', '-created_at')
            .first()
        )
        today = timezone.localdate()
        if not last_entry:
            days_inactive = 3
        else:
            days_inactive = (today - last_entry.entry_date).days

        if days_inactive >= 2:
            prompt = random.choice(INTROSPECTIVE_PROMPTS)
            NotificationService.envoyer(
                user,
                'rappel',
                f"Pause introspection : {prompt}",
            )
            return True
        return False
