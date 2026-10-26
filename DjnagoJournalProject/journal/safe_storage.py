"""Stockage fichiers compatible Windows Controlled Folder Access.

CFA bloque souvent lΓÇÖ├⌐criture de .jpg/.png/.gif/.mp3/.wav par python.exe.
On renomme en extensions neutres (.pic / .bin) et on d├⌐tecte le MIME ├á la lecture.
"""

from __future__ import annotations

import mimetypes
from pathlib import Path

from django.core.files.storage import FileSystemStorage

# Extensions fr├⌐quemment bloqu├⌐es pour les processus non ┬½ autoris├⌐s ┬╗
_BLOCKED_EXT = {
    '.jpg',
    '.jpeg',
    '.jpe',
    '.png',
    '.gif',
    '.bmp',
    '.tif',
    '.tiff',
    '.mp3',
    '.wav',
    '.flac',
    '.m4a',
    '.aac',
    '.ogg',
    '.oga',
}

_IMAGE_SAFE = '.pic'
_AUDIO_SAFE = '.bin'
_AUDIO_EXTS = {'.mp3', '.wav', '.flac', '.m4a', '.aac', '.ogg', '.oga'}


def safe_filename(name: str) -> str:
    path = Path(name or 'file')
    ext = path.suffix.lower()
    if ext not in _BLOCKED_EXT:
        return name.replace('\\', '/')
    stem = path.stem or 'file'
    parent = path.parent
    new_ext = _AUDIO_SAFE if ext in _AUDIO_EXTS else _IMAGE_SAFE
    rebuilt = parent / f'{stem}{new_ext}' if str(parent) != '.' else Path(f'{stem}{new_ext}')
    return str(rebuilt).replace('\\', '/')


def sniff_content_type(filename: str, header: bytes = b'') -> str:
    if header.startswith(b'\xff\xd8\xff'):
        return 'image/jpeg'
    if header.startswith(b'\x89PNG\r\n\x1a\n'):
        return 'image/png'
    if header.startswith((b'GIF87a', b'GIF89a')):
        return 'image/gif'
    if len(header) >= 12 and header[:4] == b'RIFF' and header[8:12] == b'WEBP':
        return 'image/webp'
    if header[:4] == b'OggS':
        return 'audio/ogg'
    if header[:3] == b'ID3' or (len(header) >= 2 and header[0] == 0xFF and (header[1] & 0xE0) == 0xE0):
        return 'audio/mpeg'
    if header[:4] == b'fLaC':
        return 'audio/flac'
    if header[:4] == b'RIFF' and header[8:12] == b'WAVE':
        return 'audio/wav'
    if len(header) >= 8 and header[4:8] == b'ftyp':
        return 'audio/mp4'
    if header[:4] == b'\x1aE\xdf\xa3':
        return 'audio/webm'

    guessed = mimetypes.guess_type(filename)[0]
    if guessed:
        return guessed
    ext = Path(filename).suffix.lower()
    if ext == _IMAGE_SAFE:
        return 'image/jpeg'
    if ext == _AUDIO_SAFE:
        return 'application/octet-stream'
    return 'application/octet-stream'


class WindowsSafeStorage(FileSystemStorage):
    """FileSystemStorage qui ├⌐vite les extensions bloqu├⌐es par Windows CFA."""

    def get_valid_name(self, name):
        return safe_filename(super().get_valid_name(name))

    def save(self, name, content, max_length=None):
        return super().save(safe_filename(name), content, max_length=max_length)
