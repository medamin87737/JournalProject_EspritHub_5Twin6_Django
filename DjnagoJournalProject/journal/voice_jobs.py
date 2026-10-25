"""Pipeline asynchrone Module 2 — transcription + post-traitement."""

from __future__ import annotations

import logging
import threading
from pathlib import Path

from django.conf import settings
from django.db import close_old_connections

from . import voice_ai
from .ai import AIUnavailable
from .models import EntreeJournal, NoteVocale
from .services import NotificationService

logger = logging.getLogger(__name__)


def queue_transcription(note_id, *, force=False):
    """Lance le traitement en arrière-plan (thread daemon)."""

    def runner():
        close_old_connections()
        try:
            process_note_vocale(note_id, force=force)
        except Exception:
            logger.exception('Pipeline note vocale %s a échoué', note_id)
        finally:
            close_old_connections()

    thread = threading.Thread(target=runner, name=f'note-vocale-{note_id}', daemon=True)
    thread.start()
    return thread


def start_for_entry(entry: EntreeJournal, *, force=False):
    if not entry.audio:
        return None
    note, _ = NoteVocale.objects.get_or_create(entree=entry)
    if note.statut == NoteVocale.Statut.EN_COURS and not force:
        return note
    note.statut = NoteVocale.Statut.EN_ATTENTE
    note.erreur = ''
    if force:
        note.transcription_brute = ''
        note.transcription_corrigee = ''
        note.resume = ''
        note.diarisation = []
        note.sentiment_voix = {}
        note.langue_detectee = ''
    note.save()
    queue_transcription(str(note.pk), force=force)
    return note


def process_note_vocale(note_id, *, force=False):
    try:
        note = NoteVocale.objects.select_related('entree', 'entree__author').get(pk=note_id)
    except NoteVocale.DoesNotExist:
        return

    entry = note.entree
    if not entry.audio:
        note.statut = NoteVocale.Statut.ERREUR
        note.erreur = 'Aucun fichier audio sur l’entrée.'
        note.save(update_fields=['statut', 'erreur', 'updated_at'])
        return

    note.statut = NoteVocale.Statut.EN_COURS
    note.erreur = ''
    note.save(update_fields=['statut', 'erreur', 'updated_at'])

    audio_path = Path(entry.audio.path)
    if not audio_path.is_file():
        note.statut = NoteVocale.Statut.ERREUR
        note.erreur = 'Fichier audio introuvable sur le disque.'
        note.save(update_fields=['statut', 'erreur', 'updated_at'])
        return

    try:
        # 1) Transcription (HF Whisper, fallback AssemblyAI)
        asr = voice_ai.transcribe_best_effort(audio_path)
        note.transcription_brute = asr.get('text') or ''
        lang = (asr.get('language') or '')[:10]
        if lang in dict(NoteVocale.Langue.choices):
            note.langue_detectee = lang
        elif lang.startswith('ar'):
            note.langue_detectee = NoteVocale.Langue.AR
        elif lang.startswith('en'):
            note.langue_detectee = NoteVocale.Langue.EN
        elif lang.startswith('fr'):
            note.langue_detectee = NoteVocale.Langue.FR
        else:
            note.langue_detectee = NoteVocale.Langue.AUTRE if lang else ''
        note.save(update_fields=['transcription_brute', 'langue_detectee', 'updated_at'])

        # Diarisation / sentiments déjà fournis si source AssemblyAI
        assembly_sentiment = {}
        assembly_raw_sentiments = asr.get('sentiments') or []
        if asr.get('source') == 'assemblyai':
            note.diarisation = asr.get('utterances') or []
            assembly_sentiment = voice_ai.sentiment_from_assembly(assembly_raw_sentiments)
            note.save(update_fields=['diarisation', 'updated_at'])

        no_speech = not note.transcription_brute.strip()
        cleaned = ''
        if no_speech:
            note.transcription_corrigee = ''
            note.resume = ''
            note.save(update_fields=['transcription_corrigee', 'resume', 'updated_at'])
        else:
            # 2) Nettoyage LLM (sinon texte brut)
            try:
                cleaned = voice_ai.nettoyer_transcription(note.transcription_brute, note.langue_detectee)
            except AIUnavailable:
                cleaned = note.transcription_brute
            note.transcription_corrigee = cleaned
            note.save(update_fields=['transcription_corrigee', 'updated_at'])

            # 3) Résumé LLM
            try:
                note.resume = voice_ai.resumer_note_vocale(cleaned, note.langue_detectee)
            except AIUnavailable:
                note.resume = ''
            note.save(update_fields=['resume', 'updated_at'])

            # 4) Fusion dans le contenu de l’entrée
            fused = voice_ai.fusionner_texte_entree(entry.content, cleaned)
            if fused != entry.content:
                EntreeJournal.objects.filter(pk=entry.pk).update(content=fused)
                entry.content = fused

        # 5) Diarisation + sentiments AssemblyAI (si pas déjà fournis)
        need_assembly = voice_ai.assemblyai_configured() and (
            not note.diarisation or not assembly_raw_sentiments
        )
        if need_assembly:
            try:
                dia = voice_ai.diariser_assemblyai(audio_path)
                if not note.diarisation:
                    note.diarisation = dia.get('utterances') or []
                if not note.langue_detectee and dia.get('language'):
                    code = (dia['language'] or '')[:2].lower()
                    if code in dict(NoteVocale.Langue.choices):
                        note.langue_detectee = code
                assembly_raw_sentiments = dia.get('sentiments') or assembly_raw_sentiments
                assembly_sentiment = voice_ai.sentiment_from_assembly(assembly_raw_sentiments)
                note.save(update_fields=['diarisation', 'langue_detectee', 'updated_at'])
            except AIUnavailable as exc:
                logger.warning('Diarisation/sentiment AssemblyAI ignoré : %s', exc)

        # 6) Sentiment voix clair (AssemblyAI → Groq sur texte → Hume)
        texte_sent = cleaned or note.transcription_brute or entry.content
        try:
            note.sentiment_voix = voice_ai.sentiment_voix_best_effort(
                audio_path, assembly_raw_sentiments, texte=texte_sent
            )
        except AIUnavailable:
            note.sentiment_voix = assembly_sentiment or {}
        if note.sentiment_voix:
            note.sentiment_voix = voice_ai.normalize_sentiment(note.sentiment_voix)
        note.save(update_fields=['sentiment_voix', 'updated_at'])

        note.statut = NoteVocale.Statut.TERMINEE
        if no_speech:
            note.erreur = (
                'Aucune parole détectée dans l’audio (silence ou bip). '
                'Réessayez en parlant clairement.'
            )
        else:
            note.erreur = ''
        note.save(update_fields=['statut', 'erreur', 'updated_at'])

        if no_speech:
            NotificationService.envoyer(
                entry.author,
                'vocale',
                f'Transcription terminée sans texte pour « {entry.title} » (aucune parole détectée).',
            )
        else:
            NotificationService.envoyer(
                entry.author,
                'vocale',
                f'Votre transcription est prête — « {entry.title} ».',
            )
            if note.resume:
                NotificationService.envoyer(
                    entry.author,
                    'resume',
                    f'Résumé de la note vocale : {note.resume[:180]}',
                )
    except AIUnavailable as exc:
        note.statut = NoteVocale.Statut.ERREUR
        note.erreur = str(exc)[:500]
        note.save(update_fields=['statut', 'erreur', 'updated_at'])
        NotificationService.envoyer(
            entry.author,
            'vocale',
            f'Transcription en erreur pour « {entry.title} » : {str(exc)[:120]}',
        )
    except Exception as exc:
        logger.exception('Erreur inattendue note vocale')
        note.statut = NoteVocale.Statut.ERREUR
        note.erreur = f'Erreur interne : {exc}'[:500]
        note.save(update_fields=['statut', 'erreur', 'updated_at'])
