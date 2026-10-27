"""
Script pour créer automatiquement 10 entrées de journal de test
pour tester le Module 3 : Résumé IA
"""

import os
import sys

if sys.stdout.encoding != 'utf-8':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    except Exception:
        pass

import django
from datetime import date, timedelta

# Configuration Django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'DjnagoJournalProject.settings')
django.setup()

from journal.models import EntreeJournal
from accounts.models import User

# Déterminer les utilisateurs cibles
target_users = []
if len(sys.argv) > 1 and sys.argv[1].strip():
    target = sys.argv[1].strip()
    u = User.objects.filter(username=target).first() or User.objects.filter(email=target).first()
    if u:
        target_users = [u]
    else:
        print(f"❌ Utilisateur '{target}' introuvable.")
        sys.exit(1)
else:
    target_users = list(User.objects.all())

if not target_users:
    print("❌ Aucun utilisateur trouvé. Veuillez créer un compte utilisateur d'abord.")
    sys.exit(1)

print(f"✅ Utilisateurs ciblés ({len(target_users)}) : {', '.join(u.username for u in target_users)}")

# Date de référence (aujourd'hui)
today = date.today()

# Liste des entrées à créer
entries_data = [
    {
        "days_ago": 0,
        "title": "Magnifique randonnée en montagne",
        "content": """Quelle journée incroyable ! Je suis parti tôt ce matin pour une randonnée dans les montagnes environnantes. Le ciel était d'un bleu éclatant et l'air frais me donnait une énergie débordante.

J'ai marché pendant plusieurs heures, admirant les paysages à couper le souffle. Au sommet, j'ai pris le temps de contempler la vue panoramique sur la vallée en contrebas. C'était absolument magnifique !

Le retour était tout aussi agréable. Je me sens revigoré et plein d'énergie. Ces moments en pleine nature sont vraiment précieux et me rappellent à quel point la vie est belle.""",
        "mood": "rayonnant",
        "categorie": "personnel",
        "location": "Montagne des Aigles",
        "tags": "randonnée, nature, montagne"
    },
    {
        "days_ago": 1,
        "title": "Soirée agréable avec ma famille",
        "content": """Nous avons organisé un grand repas de famille ce soir. Tout le monde était là : mes parents, mes frères et sœurs, mes neveux et nièces. L'ambiance était vraiment joyeuse et conviviale.

Nous avons préparé ensemble un festin délicieux et partagé des histoires en riant. Les enfants jouaient dans le jardin pendant que nous, les adultes, discutions de tout et de rien.

Ces moments en famille sont tellement importants. Ils me rappellent mes racines et me font me sentir aimé et entouré.""",
        "mood": "heureux",
        "categorie": "famille",
        "location": "Maison familiale",
        "tags": "famille, repas, joie"
    },
    {
        "days_ago": 2,
        "title": "Méditation matinale dans le parc",
        "content": """Ce matin, je me suis levé tôt pour aller méditer dans le parc près de chez moi. Il y avait une brume légère qui donnait une atmosphère presque magique à l'endroit.

J'ai trouvé un banc tranquille sous un grand chêne et j'ai médité pendant 30 minutes. Le chant des oiseaux m'accompagnait et j'ai vraiment réussi à me vider l'esprit.

Je ressens une paix intérieure profonde après cette séance. C'est exactement ce dont j'avais besoin pour commencer la journée en douceur.""",
        "mood": "paisible",
        "categorie": "sante",
        "location": "Parc Municipal",
        "tags": "méditation, paix, nature"
    },
    {
        "days_ago": 3,
        "title": "Lecture tranquille l'après-midi",
        "content": """J'ai passé l'après-midi à lire ce roman que j'avais acheté il y a quelques semaines. Je me suis installé dans mon fauteuil préféré avec une tasse de thé et j'ai dévoré les chapitres un par un.

L'histoire est captivante et les personnages sont vraiment bien développés. J'aime ces moments où je peux me plonger complètement dans un livre et oublier le reste du monde pendant quelques heures.

C'est une journée calme et reposante, exactement ce dont j'avais besoin après une semaine chargée.""",
        "mood": "calme",
        "categorie": "personnel",
        "location": "Maison",
        "tags": "lecture, repos, détente"
    },
    {
        "days_ago": 4,
        "title": "Journée stressante au travail",
        "content": """Aujourd'hui a été particulièrement difficile. J'ai eu une réunion tendue avec un client mécontent et malgré tous mes efforts, je n'ai pas réussi à le satisfaire complètement. Ça m'a vraiment frustré.

En plus, j'ai découvert qu'un de mes collègues avait fait une erreur sur un dossier important et j'ai dû passer des heures à réparer les dégâts. J'ai fini ma journée bien plus tard que prévu.

Je suis rentré épuisé et de mauvaise humeur. J'espère que demain sera meilleur. Parfois, il y a juste des journées comme ça où rien ne va.""",
        "mood": "difficile",
        "categorie": "travail",
        "location": "Bureau",
        "tags": "stress, travail, frustration"
    },
    {
        "days_ago": 5,
        "title": "Dîner entre amis",
        "content": """Ce soir, j'ai retrouvé mes amis pour un dîner dans notre restaurant préféré. Nous ne nous étions pas vus depuis un mois et c'était vraiment génial de se retrouver.

Nous avons partagé un excellent repas, parlé de tout et de rien, et ri comme des enfants. L'ambiance était vraiment conviviale et chaleureuse. J'ai raconté mes dernières aventures et tout le monde avait des anecdotes à partager.

Ces moments d'amitié me rappellent à quel point j'ai de la chance d'avoir ces personnes dans ma vie.""",
        "mood": "heureux",
        "categorie": "personnel",
        "location": "Restaurant Le Bistrot",
        "tags": "amis, restaurant, convivialité"
    },
    {
        "days_ago": 6,
        "title": "Promotion au travail !",
        "content": """JE SUIS PROMU ! Je n'arrive toujours pas à y croire. Mon directeur m'a convoqué ce matin et m'a annoncé que j'allais être promu au poste de chef de projet. C'est exactement ce que je visais depuis le début de l'année !

Tous mes efforts, mes heures supplémentaires, mon investissement... tout ça a payé ! Je vais avoir plus de responsabilités, une belle augmentation de salaire, et surtout, je vais pouvoir travailler sur des projets encore plus intéressants.

J'ai appelé toute ma famille pour leur annoncer. Ma mère a pleuré de joie au téléphone. Ce soir, on fête ça !""",
        "mood": "rayonnant",
        "categorie": "travail",
        "location": "Bureau",
        "tags": "promotion, réussite, célébration"
    },
    {
        "days_ago": 7,
        "title": "Dimanche cocooning",
        "content": """Dimanche parfait pour rester à la maison. Il pleuvait dehors et j'ai décidé de ne rien faire de particulier. J'ai préparé un bon petit-déjeuner, fait quelques tâches ménagères tranquillement, et passé le reste de la journée à regarder des séries.

J'ai aussi cuisiné un bon plat réconfortant pour le dîner : un gratin dauphinois et un poulet rôti. L'odeur a embaumé toute la maison.

Parfois, ne rien faire est exactement ce qu'il faut pour recharger les batteries avant une nouvelle semaine.""",
        "mood": "calme",
        "categorie": "personnel",
        "location": "Maison",
        "tags": "dimanche, repos, cuisine"
    },
    {
        "days_ago": 10,
        "title": "Séance de yoga au studio",
        "content": """Ce matin, j'ai assisté à ma séance de yoga hebdomadaire. La professeure nous a guidés à travers une série de postures relaxantes et nous avons terminé par une longue méditation.

Je me sens complètement détendu et centré après cette séance. Mon corps est souple, mon esprit est clair, et j'ai l'impression d'avoir fait le plein d'énergie positive.

Le yoga est vraiment devenu un pilier de mon bien-être. J'aimerais augmenter à deux séances par semaine.""",
        "mood": "paisible",
        "categorie": "sante",
        "location": "Studio Zen",
        "tags": "yoga, bien-être, méditation"
    },
    {
        "days_ago": 15,
        "title": "Dispute avec un proche",
        "content": """J'ai eu une grosse dispute avec mon frère aujourd'hui. Un malentendu stupide qui a dégénéré en conflit. Nous avons tous les deux dit des choses blessantes que nous ne pensions pas vraiment.

Maintenant, je me sens mal. Je déteste être en froid avec ma famille. J'ai essayé de l'appeler pour m'excuser, mais il n'a pas décroché.

J'espère qu'on pourra se réconcilier bientôt. La famille, c'est ce qu'il y a de plus important.""",
        "mood": "difficile",
        "categorie": "famille",
        "location": "Maison",
        "tags": "famille, conflit, tristesse"
    }
]

# Créer les entrées
print("\n🔄 Création des entrées de journal...\n")

total_created = 0
for u in target_users:
    created_count = 0
    print(f"👤 Traitement pour l'utilisateur : {u.username} ({u.email})")
    for entry_data in entries_data:
        entry_date = today - timedelta(days=entry_data["days_ago"])
        
        # Vérifier si l'entrée existe déjà
        existing = EntreeJournal.objects.filter(
            author=u,
            title=entry_data["title"],
            entry_date=entry_date
        ).first()
        
        if existing:
            continue
        
        # Créer l'entrée
        entry = EntreeJournal.objects.create(
            author=u,
            title=entry_data["title"],
            content=entry_data["content"],
            mood=entry_data["mood"],
            entry_date=entry_date,
            location=entry_data["location"],
            categorie=entry_data["categorie"],
            tags_legacy=entry_data["tags"]
        )
        
        if hasattr(entry, 'sync_tags_from_names'):
            tag_list = [t.strip() for t in entry_data["tags"].split(',') if t.strip()]
            entry.sync_tags_from_names(tag_list)
        
        created_count += 1
        total_created += 1

    print(f"   ✅ {created_count} nouvelles entrées créées (Total pour {u.username}: {EntreeJournal.objects.filter(author=u).count()})")

print(f"\n{'='*60}")
print(f"✨ Résumé : {total_created} nouvelles entrées créées au total !")
print(f"{'='*60}\n")

print("🎉 Vos entrées de test sont prêtes pour tous les utilisateurs !")
print("🔗 Vous pouvez maintenant tester le Module 3 : Résumé IA sur n'importe quel compte !")
