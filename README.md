IN# DjangoProjectEspritHub

Projet Django réalisé dans le cadre d'EspritHub.

## Prérequis

- [Python 3](https://www.python.org/downloads/) (cocher **Add python.exe to PATH** pendant l'installation sur Windows)
- [Git](https://git-scm.com/downloads)
- [MongoDB Community Server](https://www.mongodb.com/try/download/community) 6.0 ou plus récent, installé comme service Windows (il écoute sur `localhost:27017`)

Vérifier l'installation :

```bash
python --version
git --version
```

## Base de données MongoDB

Le projet utilise MongoDB via le backend officiel [`django-mongodb-backend`](https://github.com/mongodb/django-mongodb-backend). Par défaut il se connecte à `mongodb://localhost:27017/` et à la base `esprithub_journal`.

Pour utiliser une autre instance (par exemple MongoDB Atlas), définir ces variables d'environnement avant de lancer le serveur :

```powershell
$env:MONGODB_URI = "mongodb+srv://utilisateur:motdepasse@cluster.mongodb.net/"
$env:MONGODB_NAME = "esprithub_journal"
```

## Rôles

| Rôle | Accès |
| --- | --- |
| **Utilisateur** | Son journal personnel uniquement (`/espace/`). Toute inscription crée un utilisateur. |
| **Administrateur** | Espace de gestion (`/gestion/`) : créer, modifier, activer/désactiver, promouvoir ou supprimer des comptes. Il ne voit jamais le contenu des journaux. |

Un administrateur ne peut pas se retirer son propre rôle, se désactiver ni se supprimer. Un compte créé avec `createsuperuser` est toujours administrateur.

## Structure du projet

```
DjangoProjectEspritHub/
├── DjnagoJournalProject/          # Projet Django
│   ├── DjnagoJournalProject/      # Configuration (settings, urls, wsgi, asgi)
│   ├── accounts/                  # Connexion, inscription, profil, mot de passe
│   ├── journal/                   # Front-office : journal, souvenirs, bilan, rappels
│   ├── backoffice/                # Back-office : utilisateurs, rôles et permissions
│   ├── templates/                 # Gabarits HTML (public, front, backoffice, comptes)
│   ├── static/                    # CSS (tokens de la charte), JS, icônes
│   └── manage.py                  # Commandes Django
├── requirements.txt               # Liste des bibliothèques Python
├── .gitignore
└── README.md
```

## Installation après un clone

Chaque membre de l'équipe crée **son propre environnement virtuel** sur sa machine. Le dossier de l'environnement virtuel n'est jamais envoyé sur GitHub (il dépend du système et de l'installation de Python de chacun).

### 1. Cloner le projet

```bash
git clone https://github.com/medamin87737/DjangoProjectEspritHub.git
cd DjangoProjectEspritHub
```

### 2. Créer l'environnement virtuel

Windows (PowerShell) :

```powershell
python -m venv EspritHub
```

Mac / Linux :

```bash
python3 -m venv EspritHub
```

### 3. Activer l'environnement virtuel

Windows (PowerShell) :

```powershell
.\EspritHub\Scripts\Activate.ps1
```

Mac / Linux :

```bash
source EspritHub/bin/activate
```

Une fois activé, `(EspritHub)` apparaît au début de la ligne du terminal.

### 4. Installer les dépendances

```bash
pip install -r requirements.txt
```

### 5. Créer la base de données

Chacun a sa propre base MongoDB locale (rien n'est partagé sur GitHub). Vérifier que le service MongoDB tourne, puis créer les collections :

```bash
cd DjnagoJournalProject
python manage.py migrate
```

### 6. Lancer le serveur

```bash
python manage.py runserver
```

Ouvrir ensuite [http://127.0.0.1:8000/](http://127.0.0.1:8000/) dans le navigateur. Arrêter le serveur avec `Ctrl+C`.

### 7. Accéder au back-office (optionnel)

Créer un compte administrateur :

```bash
python manage.py createsuperuser
```

| Adresse | Contenu |
| --- | --- |
| `/` | Page d'accueil publique |
| `/compte/connexion/` | Connexion (identifiant ou e-mail) |
| `/espace/` | Espace personnel (journal, souvenirs, bilan, rappels) |
| `/gestion/` | Back-office (rôle administrateur uniquement) |

Le back-office n'affiche jamais le contenu des journaux : seulement des statistiques agrégées. En développement, les e-mails de réinitialisation du mot de passe s'affichent dans le terminal du serveur.

Les photos et vidéos d'illustration (Unsplash, Mixkit) sont chargées depuis Internet.

### Lancer les tests

```bash
python manage.py test
```

Le projet utilise Django 5.2 (LTS), requis par `django-mongodb-backend` et par Python 3.14. Les tests créent une base MongoDB temporaire `test_esprithub_journal`.

## Travailler au quotidien

À chaque nouvelle session, activer l'environnement virtuel avant de travailler (étape 3).

Récupérer les modifications des autres :

```bash
git pull
pip install -r requirements.txt
python manage.py migrate
```

Envoyer ses modifications :

```bash
git add .
git commit -m "Description de la modification"
git push
```

Après avoir installé une nouvelle bibliothèque, mettre à jour la liste et la pousser :

```bash
pip freeze > requirements.txt
```

## Problèmes fréquents

**`pip` ou `python` n'est pas reconnu**
Python n'est pas dans le PATH. Réinstaller Python en cochant **Add python.exe to PATH**, puis fermer et rouvrir le terminal (ou l'éditeur). En attendant, `python -m pip` fonctionne à la place de `pip`.

**`Activate.ps1` est bloqué (exécution de scripts désactivée)**
À lancer une seule fois dans PowerShell :

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

**`can't open file 'manage.py'`**
Le terminal n'est pas dans le bon dossier : faire `cd DjnagoJournalProject` avant les commandes `python manage.py ...`.

**`You have unapplied migration(s)`**
Lancer `python manage.py migrate`.
