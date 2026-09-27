# DjangoProjectEspritHub

Projet Django réalisé dans le cadre d'EspritHub.

## Prérequis

- [Python 3](https://www.python.org/downloads/) (cocher **Add python.exe to PATH** pendant l'installation sur Windows)
- [Git](https://git-scm.com/downloads)

Vérifier l'installation :

```bash
python --version
git --version
```

## Structure du projet

```
DjangoProjectEspritHub/
├── DjnagoJournalProject/          # Projet Django
│   ├── DjnagoJournalProject/      # Configuration (settings, urls, wsgi, asgi)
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

La base `db.sqlite3` n'est pas partagée sur GitHub : chacun crée la sienne.

```bash
cd DjnagoJournalProject
python manage.py migrate
```

### 6. Lancer le serveur

```bash
python manage.py runserver
```

Ouvrir ensuite [http://127.0.0.1:8000/](http://127.0.0.1:8000/) dans le navigateur. Arrêter le serveur avec `Ctrl+C`.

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
