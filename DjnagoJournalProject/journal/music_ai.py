"""Musique + mix voix/beat — 100 % gratuit.

1) Beat local rythmé (durée = note vocale) ou MusicGen HF
2) Mix voix + beat (ffmpeg si dispo, sinon lecture sync navigateur)
"""

from __future__ import annotations

import io
import math
import os
import shutil
import struct
import subprocess
import tempfile
import wave
from datetime import datetime
from pathlib import Path

import requests
from django.conf import settings
from django.core.files.base import ContentFile
from django.utils import timezone

from .models import MusiqueGeneree

STYLE_PROMPTS = {
    MusiqueGeneree.Style.LOFI: (
        'lo-fi hip hop beat, soft vinyl crackle, chill mellow drums, warm electric piano, '
        'relaxing study music, instrumental only, steady beat'
    ),
    MusiqueGeneree.Style.PIANO: (
        'soft solo piano over light kick and soft hi-hat, gentle emotional melody, '
        'calm reflective instrumental, steady tempo, no vocals'
    ),
    MusiqueGeneree.Style.AMBIENT: (
        'ambient soundscape with subtle pulse, airy pads, slow evolving textures, '
        'peaceful atmosphere, soft rhythmic click, instrumental only'
    ),
    MusiqueGeneree.Style.ENERGETIC: (
        'upbeat energetic instrumental, lively drums, bright synths, motivating tempo, '
        'clear four-on-the-floor beat, positive drive, no vocals'
    ),
    MusiqueGeneree.Style.ACOUSTIC: (
        'acoustic guitar fingerpicking over soft kick and brush snare, warm folk, '
        'natural room sound, steady groove, no vocals'
    ),
}

STYLE_LOCAL = {
    MusiqueGeneree.Style.LOFI: {'root': 196.0, 'bpm': 78},
    MusiqueGeneree.Style.PIANO: {'root': 261.63, 'bpm': 72},
    MusiqueGeneree.Style.AMBIENT: {'root': 110.0, 'bpm': 60},
    MusiqueGeneree.Style.ENERGETIC: {'root': 146.83, 'bpm': 120},
    MusiqueGeneree.Style.ACOUSTIC: {'root': 220.0, 'bpm': 88},
}


class MusicUnavailable(Exception):
    pass


def music_ready() -> bool:
    return True


def hf_configured() -> bool:
    return bool(getattr(settings, 'HF_TOKEN', '') or '')


def monthly_quota_limit() -> int:
    return int(getattr(settings, 'MUSIC_MONTHLY_QUOTA', 20) or 20)


def generations_this_month(user) -> int:
    now = timezone.localtime()
    start = timezone.make_aware(datetime(now.year, now.month, 1))
    return MusiqueGeneree.objects.filter(
        entree__author=user,
        statut=MusiqueGeneree.Statut.TERMINEE,
        created_at__gte=start,
    ).count()


def quota_remaining(user) -> int:
    return max(0, monthly_quota_limit() - generations_this_month(user))


def style_bpm(style: str) -> int:
    cfg = STYLE_LOCAL.get(style, STYLE_LOCAL[MusiqueGeneree.Style.LOFI])
    return int(cfg['bpm'])


def build_prompt(*, style: str, title: str = '', content: str = '', mood: str = '') -> str:
    style_key = style if style in STYLE_PROMPTS else MusiqueGeneree.Style.LOFI
    base = STYLE_PROMPTS[style_key]
    bits = [base, f'tempo {style_bpm(style_key)} bpm']
    if mood:
        bits.append(f'mood: {mood}')
    if title:
        bits.append(f'inspired by: {title.strip()[:80]}')
    excerpt = (content or '').strip().replace('\n', ' ')[:180]
    if excerpt:
        bits.append(f'diary vibe: {excerpt}')
    bits.append('instrumental bed under spoken voice, clear beat, no speech, no lyrics')
    return ', '.join(bits)[:500]


def _tone(freq: float, t: float, kind: str = 'sine') -> float:
    phase = 2 * math.pi * freq * t
    if kind == 'noise':
        # pseudo-bruit déterministe
        x = math.sin(phase * 12.9898) * 43758.5453
        return (x - math.floor(x)) * 2 - 1
    if kind == 'square':
        return 1.0 if math.sin(phase) >= 0 else -1.0
    return math.sin(phase)


def generate_local_wav(
    *,
    style: str,
    duration_s: float = 16.0,
    sample_rate: int = 22050,
) -> tuple[bytes, int]:
    """Beat clair + pads — pensé pour porter une voix par-dessus."""
    cfg = STYLE_LOCAL.get(style, STYLE_LOCAL[MusiqueGeneree.Style.LOFI])
    root = float(cfg['root'])
    bpm = int(cfg['bpm'])
    duration_s = max(8.0, min(90.0, float(duration_s or 16.0)))
    n = int(duration_s * sample_rate)
    beat = 60.0 / bpm
    bar = beat * 4

    buf = io.BytesIO()
    with wave.open(buf, 'wb') as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = bytearray()
        for i in range(n):
            t = i / sample_rate
            env = min(1.0, t * 4) * min(1.0, (duration_s - t) * 2.5)

            # Position dans la mesure
            pos = t % bar
            # Kick sur 1 et 3
            kick = 0.0
            for k_at in (0.0, beat * 2):
                dk = pos - k_at
                if 0 <= dk < 0.12:
                    kick += math.exp(-dk * 38) * _tone(55.0 * (1 - dk * 2), t) * 0.9
            # Snare / clap sur 2 et 4
            snare = 0.0
            for s_at in (beat, beat * 3):
                ds = pos - s_at
                if 0 <= ds < 0.08:
                    snare += math.exp(-ds * 50) * _tone(180.0, t, 'noise') * 0.35
            # Hi-hat 8e
            hat = 0.0
            eighth = beat / 2
            de = (t % eighth)
            if de < 0.03:
                hat = math.exp(-de * 90) * _tone(8000.0, t, 'noise') * 0.12

            # Pads / mélodie légère sous la voix (volume bas)
            chord = (
                _tone(root, t) * 0.10
                + _tone(root * 1.5, t) * 0.07
                + _tone(root * 2.0, t) * 0.05
            )
            # Petite ligne syncopée
            step = int((t % bar) / (beat / 2)) % 8
            mel_freq = root * (1.0, 1.25, 1.5, 1.0, 1.33, 1.5, 1.25, 2.0)[step]
            melody = _tone(mel_freq, t) * 0.06 * (0.4 + 0.6 * math.sin(2 * math.pi * t / beat))

            sample = (kick + snare + hat + chord + melody) * env * 0.72
            sample = max(-1.0, min(1.0, sample))
            frames += struct.pack('<h', int(sample * 30000))
        wf.writeframes(frames)
    return buf.getvalue(), bpm


def generate_hf_musicgen(prompt: str, timeout: int = 180) -> bytes:
    token = getattr(settings, 'HF_TOKEN', '') or ''
    if not token:
        raise MusicUnavailable('HF_TOKEN manquant pour MusicGen cloud.')
    url = 'https://api-inference.huggingface.co/models/facebook/musicgen-small'
    headers = {'Authorization': f'Bearer {token}', 'Accept': 'audio/wav'}
    payload = {
        'inputs': prompt,
        'parameters': {'max_new_tokens': 256},
        'options': {'wait_for_model': True},
    }
    try:
        resp = requests.post(url, headers=headers, json=payload, timeout=timeout)
    except requests.RequestException as exc:
        raise MusicUnavailable(f'Hugging Face injoignable : {exc}') from exc
    if resp.status_code == 503:
        raise MusicUnavailable('MusicGen en chargement sur HF — réessayez dans 30 s.')
    if resp.status_code >= 400:
        detail = (resp.text or '')[:200]
        raise MusicUnavailable(f'HF MusicGen ({resp.status_code}) : {detail}')
    data = resp.content
    if not data or len(data) < 100:
        raise MusicUnavailable('Réponse audio vide de Hugging Face.')
    return data


def mix_voice_and_beat(voice_path: Path, beat_wav_bytes: bytes) -> bytes | None:
    """Mix voix + beat via ffmpeg si installé. Retourne WAV bytes ou None."""
    ffmpeg = shutil.which('ffmpeg')
    if not ffmpeg:
        return None
    with tempfile.TemporaryDirectory(prefix='eh_mix_') as tmp:
        tmp_path = Path(tmp)
        beat_file = tmp_path / 'beat.bin'
        # .bin pour éviter CFA Windows sur .wav
        beat_file.write_bytes(beat_wav_bytes)
        # Copie voix (webm/ogg/mp3…)
        voice_ext = voice_path.suffix.lower() or '.webm'
        if voice_ext in {'.wav', '.mp3', '.png', '.jpg'}:
            voice_ext = '.bin'
        voice_copy = tmp_path / f'voice{voice_ext if voice_ext not in {".wav", ".mp3"} else ".bin"}'
        if voice_ext in {'.wav', '.mp3'}:
            voice_copy = tmp_path / 'voice.bin'
        else:
            voice_copy = tmp_path / f'voice{voice_ext}'
        try:
            voice_copy.write_bytes(voice_path.read_bytes())
        except OSError:
            return None
        out_file = tmp_path / 'mix.bin'
        # Beat plus bas, voix au premier plan ; durée = plus longue des deux
        cmd = [
            ffmpeg,
            '-y',
            '-i',
            str(voice_copy),
            '-i',
            str(beat_file),
            '-filter_complex',
            '[1:a]volume=0.32,aformat=sample_rates=22050:channel_layouts=mono[b];'
            '[0:a]volume=1.05,aformat=sample_rates=22050:channel_layouts=mono[v];'
            '[b][v]amix=inputs=2:duration=longest:dropout_transition=2[a]',
            '-map',
            '[a]',
            '-f',
            'wav',
            str(out_file),
        ]
        try:
            subprocess.run(
                cmd,
                check=True,
                capture_output=True,
                timeout=120,
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
            )
        except (subprocess.SubprocessError, OSError):
            return None
        if out_file.is_file() and out_file.stat().st_size > 200:
            return out_file.read_bytes()
    return None


def generate_and_save(
    musique: MusiqueGeneree,
    *,
    title: str = '',
    content: str = '',
    mood: str = '',
    prefer_hf: bool = True,
    voice_path: str | Path | None = None,
    voice_duration: float = 0,
) -> MusiqueGeneree:
    """Génère un beat calé sur la durée de la voix, puis mixe si possible."""
    style = musique.style or MusiqueGeneree.Style.LOFI
    prompt = musique.prompt or build_prompt(style=style, title=title, content=content, mood=mood)
    musique.prompt = prompt
    musique.statut = MusiqueGeneree.Statut.EN_COURS
    musique.erreur = ''
    musique.save(update_fields=['prompt', 'statut', 'erreur', 'updated_at'])

    duration = float(voice_duration or 0) or 16.0
    duration = max(10.0, min(75.0, duration + 1.5))  # marge après la voix

    beat_bytes = None
    bpm = style_bpm(style)
    source = 'local_beat'

    if prefer_hf and hf_configured():
        try:
            beat_bytes = generate_hf_musicgen(prompt)
            source = 'hf_musicgen'
        except MusicUnavailable:
            beat_bytes = None

    if beat_bytes is None:
        beat_bytes, bpm = generate_local_wav(style=style, duration_s=duration)
        source = 'local_beat'

    final_bytes = beat_bytes
    mixed = False
    if voice_path:
        vpath = Path(voice_path)
        if vpath.is_file():
            mix = mix_voice_and_beat(vpath, beat_bytes)
            if mix:
                final_bytes = mix
                mixed = True
                source = f'{source}+voix'

    name = f'musique-{musique.pk or "x"}-{style}.bin'
    musique.audio.save(name, ContentFile(final_bytes), save=False)
    musique.source = source
    musique.duree_secondes = duration
    # Stocker le BPM dans l'erreur vide? Non — on expose via payload style_bpm
    musique.statut = MusiqueGeneree.Statut.TERMINEE
    musique.erreur = ''
    # Astuce légère sans migration : préfixe prompt meta
    if '<!--bpm:' not in (musique.prompt or ''):
        musique.prompt = f'{musique.prompt}\n<!--bpm:{bpm};mix:{1 if mixed else 0}-->'
    musique.save()
    return musique


def parse_meta(prompt: str) -> dict:
    bpm = 80
    mixed = False
    if prompt and '<!--bpm:' in prompt:
        try:
            chunk = prompt.split('<!--bpm:')[1].split('-->')[0]
            parts = dict(p.split(':') for p in chunk.split(';') if ':' in p)
            bpm = int(float(parts.get('bpm', 80)))
            mixed = parts.get('mix', '0') in ('1', 'true', 'True')
        except (ValueError, IndexError, TypeError):
            pass
    return {'bpm': bpm, 'mixed': mixed}
