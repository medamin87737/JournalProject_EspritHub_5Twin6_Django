"""CLI : générer une musique pour une entrée.

Usage :
  python manage.py generer_musique <entry_id> --style lofi
  python manage.py generer_musique <entry_id> --style piano --hf
"""

from django.core.management.base import BaseCommand, CommandError

from journal import music_ai
from journal.models import EntreeJournal, MusiqueGeneree, NoteVocale


class Command(BaseCommand):
    help = 'Génère une musique (lofi/piano/ambient/energetic/acoustic) pour une entrée — 100 % gratuit.'

    def add_arguments(self, parser):
        parser.add_argument('entry_id', help='ID ObjectId de l’entrée journal')
        parser.add_argument(
            '--style',
            default=MusiqueGeneree.Style.LOFI,
            choices=[c.value for c in MusiqueGeneree.Style],
            help='Style musical',
        )
        parser.add_argument(
            '--hf',
            action='store_true',
            help='Utiliser Hugging Face MusicGen si HF_TOKEN est défini',
        )

    def handle(self, *args, **options):
        entry_id = options['entry_id']
        style = options['style']
        prefer_hf = bool(options['hf'])
        try:
            entry = EntreeJournal.objects.get(pk=entry_id)
        except EntreeJournal.DoesNotExist as exc:
            raise CommandError(f'Entrée introuvable : {entry_id}') from exc

        text_src = (entry.content or '').strip()
        voice_duration = 0.0
        voice_path = None
        try:
            nv = entry.note_vocale
            text_src = (nv.transcription_corrigee or nv.transcription_brute or text_src).strip()
            voice_duration = float(nv.duree_secondes or 0)
        except NoteVocale.DoesNotExist:
            pass
        if entry.audio:
            try:
                voice_path = entry.audio.path
            except Exception:
                voice_path = None

        prompt = music_ai.build_prompt(
            style=style, title=entry.title, content=text_src, mood=entry.mood
        )
        musique = MusiqueGeneree.objects.create(
            entree=entry,
            style=style,
            prompt=prompt,
            statut=MusiqueGeneree.Statut.EN_COURS,
        )
        self.stdout.write(f'Génération {style} (voix+beat) pour « {entry.title} »…')
        try:
            music_ai.generate_and_save(
                musique,
                title=entry.title,
                content=text_src,
                mood=entry.mood,
                prefer_hf=prefer_hf,
                voice_path=voice_path,
                voice_duration=voice_duration,
            )
        except Exception as exc:
            musique.statut = MusiqueGeneree.Statut.ERREUR
            musique.erreur = str(exc)[:400]
            musique.save(update_fields=['statut', 'erreur', 'updated_at'])
            raise CommandError(str(exc)) from exc

        self.stdout.write(
            self.style.SUCCESS(
                f'OK — id={musique.pk} source={musique.source} fichier={musique.audio.name}'
            )
        )
