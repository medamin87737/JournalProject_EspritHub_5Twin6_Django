# EspritHub Journal — projet Django (groupe 5TWIN6)

Journal personnel complet : comptes, back-office, entrées, notes vocales, résumés, illustrations, photos / visages, météo.

**Branche à utiliser : `main`.** C’est la version complète et à jour. Ne clonez pas une branche perso (MedAmin, marwa, ons, …) sauf pour travailler sur votre module.

Dépôt : https://github.com/medamin87737/JournalProject_EspritHub_5Twin6_Django

## Prérequis

- **Python 3.11, 3.12 ou 3.13** (évitez 3.14 pour l’instant)
- **MongoDB** en local, démarré : `mongodb://localhost:27017/`

## Installation (clone neuf)

```bash
git clone https://github.com/medamin87737/JournalProject_EspritHub_5Twin6_Django.git
cd JournalProject_EspritHub_5Twin6_Django
git checkout main
git pull origin main

python -m venv .venv
```

Windows :

```bash
.venv\Scripts\activate
pip install -r requirements.txt
cd DjnagoJournalProject
copy .env.example .env
python manage.py migrate
python manage.py runserver
```

macOS / Linux :

```bash
source .venv/bin/activate
pip install -r requirements.txt
cd DjnagoJournalProject
cp .env.example .env
python manage.py migrate
python manage.py runserver
```

Ouvrir : http://127.0.0.1:8000/  
Gestion admin : http://127.0.0.1:8000/gestion/ (compte avec rôle admin)

Les clés API du fichier `.env` sont optionnelles. Sans elles, le journal fonctionne ; les fonctions IA (Gemini, Groq, transcription, illustrations) restent désactivées.

## Déjà cloné ? Mettre à jour sans conflit

```bash
git stash
git checkout main
git fetch origin
git pull origin main
pip install -r requirements.txt
cd DjnagoJournalProject
python manage.py migrate
python manage.py runserver
```

Si Git refuse le `checkout` à cause de fichiers locaux : `git stash` puis réessayez. Pour récupérer vos fichiers après : `git stash pop`.

## Modules

| Module | Contenu |
| --- | --- |
| Comptes | Inscription, connexion, profil, 2FA |
| Back-office | `/gestion/` — utilisateurs et rôles |
| 1 | Journal, tags, rappels, calendrier, IA texte |
| 2 | Notes vocales |
| 3 | Résumés, tendances (pandas), PDF souvenir |
| 4 | Illustrations IA (AI Horde) |
| 5 | Photos, personnes, détection de visages (OpenCV) |

## Git — travail en groupe

1. Toujours partir de `main` à jour.
2. Créer une branche pour votre module : `git checkout -b prenom-module`
3. Commiter, pousser, ouvrir une **Pull Request vers `main`**.
4. Ne pas pousser directement sur `main` sauf fusion validée.

Ne commitez jamais `.env`, `.venv/` ni `DjnagoJournalProject/media/`.
