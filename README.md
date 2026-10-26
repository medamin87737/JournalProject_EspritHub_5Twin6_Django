# JournalProject EspritHub (5Twin6)

Journal personnel privé — Django 5.2 + MongoDB.

**Dépôt groupe :** https://github.com/medamin87737/JournalProject_EspritHub_5Twin6_Django.git

## Prérequis

- Python 3.12+ (cocher **Add python.exe to PATH** sur Windows)
- Git
- MongoDB Community 6+ en service local (`localhost:27017`)

```bash
python --version
git --version
```

## Installation après un clone / pull

```bash
git clone https://github.com/medamin87737/JournalProject_EspritHub_5Twin6_Django.git
cd JournalProject_EspritHub_5Twin6_Django
```

### Environnement virtuel

Windows (PowerShell) :

```powershell
python -m venv EspritHub
.\EspritHub\Scripts\Activate.ps1
```

Mac / Linux :

```bash
python3 -m venv EspritHub
source EspritHub/bin/activate
```

### Dépendances + base

```bash
pip install -r requirements.txt
cd DjnagoJournalProject
copy .env.example .env
python manage.py migrate
python manage.py runserver
```

Ouvrir http://127.0.0.1:8000/

Après chaque `git pull` :

```bash
pip install -r requirements.txt
cd DjnagoJournalProject
python manage.py migrate
python manage.py runserver
```

## Structure

```
DjnagoJournalProject/
├── manage.py
├── accounts/          # Connexion, inscription, profil
├── journal/           # Journal, voix, photos, résumés, illustrations
├── backoffice/        # Gestion des comptes (/gestion/)
├── templates/
└── static/
```

| URL | Contenu |
| --- | --- |
| `/` | Accueil |
| `/compte/connexion/` | Connexion |
| `/espace/` | Journal personnel |
| `/gestion/` | Back-office admin |

## Variables utiles (`.env`)

Voir `DjnagoJournalProject/.env.example` :

- `MONGODB_URI` / `MONGODB_NAME`
- `GROQ_API_KEY` (transcription + IA texte, gratuit)
- `GEMINI_API_KEY` (optionnel)
- `DJANGO_MEDIA_ROOT` (optionnel : dossier médias hors Desktop)

## Problèmes fréquents

**`can't open file 'manage.py'`**  
→ `cd DjnagoJournalProject` avant les commandes Django.

**`You have unapplied migration(s)`**  
→ `python manage.py migrate`

**`NoReverseMatch` / pages journal cassées**  
→ Vous n’avez pas la dernière version : `git pull` puis `migrate`.

**Windows bloque l’écriture des photos (PermissionError / 503)**  
→ « Accès contrôlé aux dossiers » bloque souvent `.jpg` sur le Desktop.  
Le projet écrit dans `%LOCALAPPDATA%\EspritHubJournal\media` et utilise l’extension `.pic`.  
Redémarrer `runserver` après un pull.

**MongoDB connection refused**  
→ Démarrer le service MongoDB Windows.

**`Activate.ps1` bloqué**  

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```
