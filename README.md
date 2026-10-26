# JournalProject EspritHub — Gestion des utilisateurs

Base commune du groupe EspritHub : comptes, rôles et espace `/gestion/`.

## Contenu

- Application `accounts` (inscription, connexion, profil)
- Application `backoffice` (CRUD utilisateurs, rôles admin/user)
- Templates et styles communs

Les autres modules du journal sont ajoutés séparément par le groupe (ne pas fusionner le journal complet ici).

## Lancer le projet

Prérequis : **Python 3.11+** et **MongoDB** en local (`mongodb://localhost:27017/`).

```bash
git clone https://github.com/medamin87737/JournalProject_EspritHub_5Twin6_Django.git
cd JournalProject_EspritHub_5Twin6_Django

python -m venv .venv
# Windows :
.venv\Scripts\activate
# macOS / Linux :
# source .venv/bin/activate

pip install -r requirements.txt

cd DjnagoJournalProject
copy .env.example .env
# ou : cp .env.example .env

python manage.py migrate
python manage.py runserver
```

Ouvrir : http://127.0.0.1:8000/  
Gestion admin : http://127.0.0.1:8000/gestion/ (compte avec rôle admin)

## Si vous aviez déjà tiré l’ancienne version (journal complet)

```bash
git fetch origin
git checkout main
git reset --hard origin/main
```

Puis réinstallez les deps et relancez `migrate` / `runserver` comme ci-dessus.

## Dépôt

https://github.com/medamin87737/JournalProject_EspritHub_5Twin6_Django
