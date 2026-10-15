import { useState, type ReactNode } from "react"
import {
  ArrowRight,
  Bell,
  BookHeart,
  CalendarDays,
  Check,
  ChevronDown,
  Clock3,
  FileText,
  Heart,
  Home,
  Image,
  Lightbulb,
  LockKeyhole,
  MapPin,
  Menu,
  Mic,
  Moon,
  MoreHorizontal,
  Pause,
  PenLine,
  Play,
  Plus,
  Search,
  Send,
  Settings,
  Sparkles,
  Sun,
  Tag,
  TrendingUp,
  UserRound,
  UsersRound,
  X,
} from "lucide-react"

type View = "today" | "journal" | "memories" | "insights" | "profile"

const memoryPhoto =
  "https://images.unsplash.com/photo-1681311311317-a0561a8eef74?crop=entropy&cs=tinysrgb&fit=max&fm=jpg&q=85&w=1200"
const picnicPhoto =
  "https://images.unsplash.com/photo-1558661092-f9ad8c1c63c1?crop=entropy&cs=tinysrgb&fit=max&fm=jpg&q=85&w=900"
const friendsPhoto =
  "https://images.unsplash.com/photo-1635179850613-37de539a0a4d?crop=entropy&cs=tinysrgb&fit=max&fm=jpg&q=85&w=900"

const navItems: { id: View label: string icon: typeof Home }[] = [
  { id: "today", label: "Aujourd’hui", icon: Home },
  { id: "journal", label: "Mon journal", icon: BookHeart },
  { id: "memories", label: "Souvenirs", icon: Image },
  { id: "insights", label: "Insights", icon: TrendingUp },
]

function IconButton({
  label,
  children,
  onClick,
  className = "",
}: {
  label: string
  children: ReactNode
  onClick?: () => void
  className?: string
}) {
  return (
    <button
      aria-label={label}
      className={`icon-button ${className}`}
      onClick={onClick}
    >
      {children}
    </button>
  )
}

function Brand() {
  return (
    <div className="brand">
      <span className="brand-mark">
        <BookHeart size={20} strokeWidth={1.9} />
      </span>
      <span>EspritHub</span>
    </div>
  )
}

function AppSidebar({
  active,
  setActive,
  onCreate,
}: {
  active: View
  setActive: (view: View) => void
  onCreate: () => void
}) {
  return (
    <aside className="sidebar">
      <Brand />
      <button className="new-entry-button" onClick={onCreate}>
        <Plus size={18} />
        Nouvelle entrée
      </button>
      <nav className="main-nav" aria-label="Navigation principale">
        <span className="nav-caption">MON ESPACE</span>
        {navItems.map((item) => {
          const Icon = item.icon
          return (
            <button
              className={`nav-item ${active === item.id ? "active" : ""}`}
              key={item.id}
              onClick={() => setActive(item.id)}
            >
              <Icon size={19} strokeWidth={1.8} />
              <span>{item.label}</span>
              {item.id === "journal" && <span className="count-pill">24</span>}
            </button>
          )
        })}
      </nav>
      <div className="sidebar-prompt">
        <div className="prompt-orb">
          <Sparkles size={18} />
        </div>
        <strong>Une pensée à garder ?</strong>
        <p>Laissez votre voix raconter ce moment.</p>
        <button onClick={onCreate}>
          <Mic size={16} />
          Parler maintenant
        </button>
      </div>
      <button className="profile-row" onClick={() => setActive("profile")}>
        <span className="avatar">MA</span>
        <span>
          <strong>Maya Amrani</strong>
          <small>Compte personnel</small>
        </span>
        <MoreHorizontal size={18} />
      </button>
    </aside>
  )
}

function Topbar({
  dark,
  setDark,
  onSearch,
}: {
  dark: boolean
  setDark: (dark: boolean) => void
  onSearch: () => void
}) {
  return (
    <header className="topbar">
      <div className="mobile-brand">
        <Brand />
      </div>
      <button className="search-field" onClick={onSearch}>
        <Search size={18} />
        <span>Rechercher dans vos souvenirs…</span>
        <kbd>⌘ K</kbd>
      </button>
      <div className="top-actions">
        <IconButton
          label={dark ? "Activer le thème clair" : "Activer le thème sombre"}
          onClick={() => setDark(!dark)}
        >
          {dark ? <Sun size={19} /> : <Moon size={19} />}
        </IconButton>
        <IconButton label="Notifications" className="notification-button">
          <Bell size={19} />
          <i />
        </IconButton>
        <div className="top-avatar">MA</div>
      </div>
    </header>
  )
}

function MoodSelector() {
  const [selected, setSelected] = useState("paisible")
  const moods = [
    { id: "difficile", face: "◡", label: "Difficile" },
    { id: "calme", face: "⌣", label: "Calme" },
    { id: "paisible", face: "◠", label: "Paisible" },
    { id: "heureux", face: "◕", label: "Heureux" },
    { id: "rayonnant", face: "✦", label: "Rayonnant" },
  ]
  return (
    <div className="mood-row">
      {moods.map((mood) => (
        <button
          key={mood.id}
          className={selected === mood.id ? "selected" : ""}
          onClick={() => setSelected(mood.id)}
          aria-label={mood.label}
          title={mood.label}
        >
          <span>{mood.face}</span>
        </button>
      ))}
    </div>
  )
}

function TodayView({
  onCreate,
  onView,
}: {
  onCreate: () => void
  onView: (view: View) => void
}) {
  return (
    <main className="page-content">
      <section className="welcome">
        <div>
          <span className="eyebrow">MARDI 14 MAI</span>
          <h1>
            Bonjour Maya, <em>comment allez-vous ?</em>
          </h1>
          <p>Un espace calme pour déposer ce qui compte aujourd’hui.</p>
        </div>
        <div className="streak">
          <span className="streak-flame">7</span>
          <div>
            <strong>7 jours</strong>
            <small>Une belle régularité</small>
          </div>
        </div>
      </section>

      <section className="dashboard-grid">
        <div className="main-column">
          <article className="today-card">
            <div className="today-card-head">
              <div>
                <span className="card-kicker">
                  <PenLine size={14} /> AUJOURD’HUI
                </span>
                <h2>Qu’aimeriez-vous garder de cette journée ?</h2>
              </div>
              <span className="date-chip">
                <CalendarDays size={16} /> 14 mai
              </span>
            </div>
            <button className="writing-prompt" onClick={onCreate}>
              <span>Commencez à écrire librement…</span>
              <ArrowRight size={18} />
            </button>
            <div className="today-actions">
              <MoodSelector />
              <div>
                <button className="soft-button">
                  <Image size={17} /> Photo
                </button>
                <button className="voice-button" onClick={onCreate}>
                  <Mic size={17} /> Note vocale
                </button>
              </div>
            </div>
          </article>

          <div className="section-heading">
            <div>
              <h2>Dernières entrées</h2>
              <p>Vos pensées les plus récentes</p>
            </div>
            <button onClick={() => onView("journal")}>
              Tout voir <ArrowRight size={16} />
            </button>
          </div>

          <div className="entries">
            <article className="entry-card entry-featured">
              <div className="entry-date">
                <strong>13</strong>
                <span>MAI</span>
              </div>
              <div className="entry-body">
                <div className="entry-meta">
                  <span className="mood-dot lavender" />
                  <span>Paisible</span>
                  <i />
                  <span>
                    <MapPin size={13} /> Parc de la Tête d’Or
                  </span>
                  <LockKeyhole size={14} />
                </div>
                <h3>Un dimanche comme je les aime</h3>
                <p>
                  Le soleil passait entre les arbres et tout semblait ralentir.
                  Nous avons parlé longtemps, sans regarder l’heure…
                </p>
                <div className="tag-row">
                  <span>famille</span>
                  <span>gratitude</span>
                </div>
              </div>
              <img
                src={memoryPhoto}
                alt="Une famille réunie dans un parc au coucher du soleil"
              />
            </article>
            <article className="entry-card">
              <div className="entry-date">
                <strong>11</strong>
                <span>MAI</span>
              </div>
              <div className="entry-body">
                <div className="entry-meta">
                  <span className="mood-dot mint" />
                  <span>Inspirée</span>
                  <i />
                  <span>
                    <Mic size={13} /> 2:38 min
                  </span>
                </div>
                <h3>Une idée qui mérite de grandir</h3>
                <p>
                  J’ai enfin trouvé les mots pour ce projet qui me suit depuis
                  quelques semaines. Il me ressemble davantage.
                </p>
                <div className="audio-mini">
                  <button>
                    <Play size={14} fill="currentColor" />
                  </button>
                  <div className="wave">
                    {Array.from({ length: 22 }).map((_, i) => (
                      <i key={i} />
                    ))}
                  </div>
                  <span>2:38</span>
                </div>
              </div>
            </article>
          </div>
        </div>

        <aside className="right-column">
          <article className="ai-card">
            <div className="ai-card-head">
              <span className="ai-icon">
                <Sparkles size={17} />
              </span>
              <span>REFLET DE LA SEMAINE</span>
              <button>
                <MoreHorizontal size={18} />
              </button>
            </div>
            <h3>Une semaine tournée vers l’essentiel</h3>
            <p>
              Vous avez souvent évoqué le besoin de ralentir et la joie des
              moments simples avec vos proches.
            </p>
            <blockquote>
              “Prendre le temps n’est pas perdre du temps.”
            </blockquote>
            <button className="text-button">
              Découvrir mon résumé <ArrowRight size={16} />
            </button>
          </article>

          <article className="mini-calendar">
            <div className="calendar-head">
              <h3>Mai 2025</h3>
              <button>
                <ChevronDown size={17} />
              </button>
            </div>
            <div className="week-labels">
              {["L", "M", "M", "J", "V", "S", "D"].map((d, i) => (
                <span key={i}>{d}</span>
              ))}
            </div>
            <div className="days">
              {[...Array(3)].map((_, i) => (
                <span key={`e${i}`} />
              ))}
              {[...Array(18)].map((_, i) => (
                <button
                  className={
                    i + 1 === 14
                      ? "current"
                      : [3, 6, 8, 10, 12].includes(i)
                        ? "has-entry"
                        : ""
                  }
                  key={i}
                >
                  {i + 1}
                </button>
              ))}
            </div>
            <div className="calendar-note">
              <span /> 6 journées racontées ce mois-ci
            </div>
          </article>

          <article className="memory-card">
            <img src={picnicPhoto} alt="Un pique-nique partagé en famille" />
            <div className="memory-overlay">
              <span>
                <Clock3 size={13} /> IL Y A UN AN
              </span>
              <h3>Le premier pique-nique de l’été</h3>
              <p>14 mai 2024 · Annecy</p>
            </div>
          </article>
        </aside>
      </section>
    </main>
  )
}

const journalEntries = [
  {
    day: "13",
    month: "Mai",
    title: "Un dimanche comme je les aime",
    excerpt: "Le soleil passait entre les arbres et tout semblait ralentir…",
    mood: "Paisible",
    tag: "famille",
    photo: memoryPhoto,
  },
  {
    day: "11",
    month: "Mai",
    title: "Une idée qui mérite de grandir",
    excerpt:
      "J’ai enfin trouvé les mots pour ce projet qui me suit depuis quelques semaines.",
    mood: "Inspirée",
    tag: "projets",
  },
  {
    day: "08",
    month: "Mai",
    title: "Dîner sur la terrasse",
    excerpt:
      "Les premières soirées tièdes, une table simple et beaucoup de rires.",
    mood: "Heureuse",
    tag: "amis",
    photo: friendsPhoto,
  },
  {
    day: "04",
    month: "Mai",
    title: "Ce que le silence m’apprend",
    excerpt:
      "Ce matin, je n’ai rien allumé. Juste le bruit de la pluie contre la vitre.",
    mood: "Calme",
    tag: "réflexion",
  },
]

function JournalView({ onCreate }: { onCreate: () => void }) {
  const [query, setQuery] = useState("")
  return (
    <main className="page-content inner-page">
      <section className="page-title-row">
        <div>
          <span className="eyebrow">VOTRE HISTOIRE</span>
          <h1>Mon journal</h1>
          <p>24 fragments précieux, écrits à votre rythme.</p>
        </div>
        <button className="primary-button" onClick={onCreate}>
          <Plus size={18} /> Nouvelle entrée
        </button>
      </section>
      <section className="journal-toolbar">
        <label className="real-search">
          <Search size={18} />
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Rechercher un mot, une émotion, un lieu…"
          />
        </label>
        <button>
          <CalendarDays size={17} /> Mai 2025 <ChevronDown size={15} />
        </button>
        <button>
          <Tag size={17} /> Tous les filtres
        </button>
      </section>
      <section className="journal-layout">
        <div className="journal-list">
          <div className="month-separator">
            <span>MAI 2025</span>
            <i />
          </div>
          {journalEntries
            .filter(
              (e) =>
                e.title.toLowerCase().includes(query.toLowerCase()) ||
                e.excerpt.toLowerCase().includes(query.toLowerCase()),
            )
            .map((entry) => (
              <article className="journal-row" key={entry.title}>
                <div className="large-date">
                  <strong>{entry.day}</strong>
                  <span>{entry.month}</span>
                </div>
                <div className="journal-copy">
                  <div className="entry-meta">
                    <span className="mood-dot lavender" />
                    <span>{entry.mood}</span>
                    <i />
                    <span>4 min de lecture</span>
                  </div>
                  <h2>{entry.title}</h2>
                  <p>{entry.excerpt}</p>
                  <span className="tag-chip">#{entry.tag}</span>
                </div>
                {entry.photo && <img src={entry.photo} alt="" />}
                <IconButton label="Plus d’options">
                  <MoreHorizontal size={18} />
                </IconButton>
              </article>
            ))}
        </div>
        <aside className="journal-aside">
          <div className="stat-card">
            <span>CE MOIS-CI</span>
            <strong>6</strong>
            <p>journées racontées</p>
            <div className="progress">
              <i />
            </div>
            <small>Encore 2 pour dépasser avril</small>
          </div>
          <div className="quote-card">
            <Sparkles size={18} />
            <p>“Écrire, c’est déposer une trace de soi dans le temps.”</p>
          </div>
        </aside>
      </section>
    </main>
  )
}

function MemoriesView() {
  const people = [
    {
      name: "Maman",
      count: 42,
      image:
        "https://images.unsplash.com/photo-1544725176-7c40e5a71c5e?fit=crop&w=200&q=80",
    },
    {
      name: "Sarah",
      count: 31,
      image:
        "https://images.unsplash.com/photo-1494790108377-be9c29b29330?fit=crop&w=200&q=80",
    },
    {
      name: "Yanis",
      count: 24,
      image:
        "https://images.unsplash.com/photo-1500648767791-00dcc994a43e?fit=crop&w=200&q=80",
    },
    {
      name: "Lina",
      count: 18,
      image:
        "https://images.unsplash.com/photo-1531123897727-8f129e1688ce?fit=crop&w=200&q=80",
    },
  ]
  return (
    <main className="page-content inner-page">
      <section className="page-title-row">
        <div>
          <span className="eyebrow">VOTRE MÉMOIRE VISUELLE</span>
          <h1>Souvenirs</h1>
          <p>Les visages, les lieux et les instants qui vous accompagnent.</p>
        </div>
        <button className="primary-button">
          <Plus size={18} /> Ajouter des photos
        </button>
      </section>
      <section className="memory-hero">
        <img src={memoryPhoto} alt="Souvenir de famille dans un parc" />
        <div className="memory-hero-copy">
          <span>
            <Sparkles size={15} /> SOUVENIR DU JOUR
          </span>
          <h2>Une lumière que je n’ai pas oubliée</h2>
          <p>Il y a un an, au Parc de la Tête d’Or</p>
          <button>
            Revivre ce moment <ArrowRight size={16} />
          </button>
        </div>
      </section>
      <div className="section-heading">
        <div>
          <h2>Les personnes qui comptent</h2>
          <p>Regroupées avec soin par reconnaissance visuelle</p>
        </div>
        <button>
          Voir toutes les personnes <ArrowRight size={16} />
        </button>
      </div>
      <section className="people-grid">
        {people.map((person) => (
          <article key={person.name}>
            <img src={person.image} alt={`Portrait de ${person.name}`} />
            <div>
              <h3>{person.name}</h3>
              <p>{person.count} souvenirs</p>
            </div>
            <ArrowRight size={17} />
          </article>
        ))}
        <button className="detected-person">
          <span>
            <UsersRound size={25} />
          </span>
          <div>
            <strong>Nouveau visage</strong>
            <p>À identifier</p>
          </div>
        </button>
      </section>
      <div className="section-heading">
        <div>
          <h2>Derniers médias</h2>
          <p>Une mosaïque de vos instants récents</p>
        </div>
        <button>
          Ouvrir la bibliothèque <ArrowRight size={16} />
        </button>
      </div>
      <section className="masonry">
        {[
          memoryPhoto,
          picnicPhoto,
          friendsPhoto,
          "https://images.unsplash.com/photo-1627605235784-baa5fb9a92c7?fit=crop&w=700&q=80",
        ].map((photo, i) => (
          <div key={photo} className={i === 0 ? "wide" : ""}>
            <img src={photo} alt="Souvenir personnel" />
            <span>
              {i === 0
                ? "Dimanche au parc"
                : i === 1
                  ? "Déjeuner dehors"
                  : i === 2
                    ? "Entre amies"
                    : "Petits plaisirs"}
            </span>
          </div>
        ))}
      </section>
    </main>
  )
}

function InsightsView() {
  return (
    <main className="page-content inner-page">
      <section className="page-title-row">
        <div>
          <span className="eyebrow">VOTRE MÉTÉO INTÉRIEURE</span>
          <h1>Insights</h1>
          <p>Des reflets doux pour mieux comprendre votre rythme.</p>
        </div>
        <button className="period-button">
          Cette semaine <ChevronDown size={16} />
        </button>
      </section>
      <section className="insights-grid">
        <article className="narrative-card">
          <div className="ai-card-head">
            <span className="ai-icon">
              <Sparkles size={17} />
            </span>
            <span>RÉSUMÉ NARRATIF IA</span>
          </div>
          <h2>Une semaine pour revenir à l’essentiel</h2>
          <p>
            Cette semaine, vous avez laissé plus de place aux moments simples.
            La famille, le calme et l’envie de créer reviennent comme des fils
            conducteurs. Votre énergie semble plus stable, portée par un besoin
            assumé de ralentir.
          </p>
          <div className="keyword-row">
            <span>famille</span>
            <span>créativité</span>
            <span>équilibre</span>
          </div>
          <button className="text-button">
            Lire le récit complet <ArrowRight size={16} />
          </button>
        </article>
        <article className="mood-chart">
          <div>
            <span>HUMEUR MOYENNE</span>
            <strong>Apaisée</strong>
            <p>+12% par rapport à la semaine dernière</p>
          </div>
          <div className="chart-bars">
            {[40, 55, 48, 75, 66, 88, 72].map((h, i) => (
              <span key={i}>
                <i style={{ height: `${h}%` }} />
                <small>{["L", "M", "M", "J", "V", "S", "D"][i]}</small>
              </span>
            ))}
          </div>
        </article>
        <article className="emotion-card">
          <span>ÉMOTIONS EXPRIMÉES</span>
          <div className="donut">
            <div>
              <strong>68%</strong>
              <small>positif</small>
            </div>
          </div>
          <ul>
            <li>
              <i className="purple" />
              Sérénité <b>38%</b>
            </li>
            <li>
              <i className="pink" />
              Joie <b>30%</b>
            </li>
            <li>
              <i className="mint-color" />
              Réflexion <b>22%</b>
            </li>
            <li>
              <i className="sand" />
              Fatigue <b>10%</b>
            </li>
          </ul>
        </article>
        <article className="suggestion-card">
          <span>
            <Lightbulb size={18} /> UNE PISTE POUR VOUS
          </span>
          <h3>Continuez à protéger vos matinées</h3>
          <p>
            Vos entrées les plus positives suivent souvent un début de journée
            calme, sans écran.
          </p>
          <button>Ajouter un rappel</button>
        </article>
      </section>
    </main>
  )
}

function ProfileView() {
  return (
    <main className="page-content inner-page">
      <section className="page-title-row">
        <div>
          <span className="eyebrow">VOTRE ESPACE</span>
          <h1>Profil & préférences</h1>
          <p>Personnalisez votre journal en toute confidentialité.</p>
        </div>
      </section>
      <section className="settings-card">
        <div className="profile-large">
          <span>MA</span>
          <div>
            <h2>Maya Amrani</h2>
            <p>maya.amrani@email.com</p>
          </div>
          <button>Modifier</button>
        </div>
        {[
          {
            icon: LockKeyhole,
            title: "Confidentialité et verrouillage",
            text: "Code PIN, Face ID et données privées",
          },
          {
            icon: Bell,
            title: "Rappels d’écriture",
            text: "Tous les jours à 21:00",
          },
          {
            icon: Settings,
            title: "Préférences du journal",
            text: "Langue, thème et génération IA",
          },
        ].map((x) => (
          <button className="setting-row" key={x.title}>
            <x.icon size={20} />
            <span>
              <strong>{x.title}</strong>
              <small>{x.text}</small>
            </span>
            <ArrowRight size={17} />
          </button>
        ))}
      </section>
    </main>
  )
}

function Composer({ onClose }: { onClose: () => void }) {
  const [recording, setRecording] = useState(false)
  const [saved, setSaved] = useState(false)
  return (
    <div className="modal-backdrop" role="presentation" onMouseDown={onClose}>
      <section
        className="composer"
        role="dialog"
        aria-modal="true"
        aria-label="Nouvelle entrée"
        onMouseDown={(e) => e.stopPropagation()}
      >
        <header>
          <div>
            <span className="eyebrow">MARDI 14 MAI · 21:08</span>
            <h2>
              {saved ? "Votre pensée est en sécurité" : "Nouvelle entrée"}
            </h2>
          </div>
          <IconButton label="Fermer" onClick={onClose}>
            <X size={20} />
          </IconButton>
        </header>
        {saved ? (
          <div className="success-state">
            <span>
              <Check size={28} />
            </span>
            <h3>Entrée enregistrée</h3>
            <p>
              Elle rejoint votre journal privé. L’IA prépare doucement un
              résumé.
            </p>
            <button className="primary-button" onClick={onClose}>
              Retour au journal
            </button>
          </div>
        ) : (
          <>
            <input
              className="title-input"
              placeholder="Donnez un titre à ce moment…"
            />
            <textarea
              dir="auto"
              placeholder="Écrivez librement ici… Vous pouvez aussi écrire en العربية."
            />
            <div className="composer-meta">
              <button>
                <MapPin size={16} /> Ajouter un lieu
              </button>
              <button>
                <Tag size={16} /> Ajouter un tag
              </button>
              <button>
                <LockKeyhole size={16} /> Privée
              </button>
            </div>
            {recording && (
              <div className="recording-panel">
                <button onClick={() => setRecording(false)}>
                  <Pause size={18} fill="currentColor" />
                </button>
                <div className="live-wave">
                  {Array.from({ length: 30 }).map((_, i) => (
                    <i key={i} />
                  ))}
                </div>
                <strong>00:18</strong>
                <span>Écoute en cours…</span>
              </div>
            )}
            <footer>
              <div>
                <IconButton label="Ajouter une photo">
                  <Image size={19} />
                </IconButton>
                <IconButton
                  label="Dicter une note"
                  onClick={() => setRecording(!recording)}
                  className={recording ? "recording" : ""}
                >
                  <Mic size={19} />
                </IconButton>
                <IconButton label="Aide de l’IA">
                  <Sparkles size={19} />
                </IconButton>
              </div>
              <button className="save-button" onClick={() => setSaved(true)}>
                Enregistrer <Send size={17} />
              </button>
            </footer>
          </>
        )}
      </section>
    </div>
  )
}

function SearchOverlay({ onClose }: { onClose: () => void }) {
  return (
    <div className="modal-backdrop search-backdrop" onMouseDown={onClose}>
      <section
        className="search-modal"
        onMouseDown={(e) => e.stopPropagation()}
      >
        <div className="search-modal-field">
          <Search size={21} />
          <input autoFocus placeholder="Rechercher dans vos souvenirs…" />
          <button onClick={onClose}>Échap</button>
        </div>
        <div className="search-suggestions">
          <span>SUGGESTIONS</span>
          {[
            "Les moments avec maman",
            "Mes journées les plus heureuses",
            "Souvenirs à Annecy",
          ].map((s, i) => (
            <button key={s}>
              {i === 0 ? <UsersRound /> : i === 1 ? <Heart /> : <MapPin />}
              <span>
                <strong>{s}</strong>
                <small>
                  {i === 0
                    ? "18 souvenirs"
                    : i === 1
                      ? "12 entrées"
                      : "8 moments"}
                </small>
              </span>
              <ArrowRight size={17} />
            </button>
          ))}
        </div>
      </section>
    </div>
  )
}

function MobileNav({
  active,
  setActive,
  onCreate,
}: {
  active: View
  setActive: (v: View) => void
  onCreate: () => void
}) {
  return (
    <nav className="mobile-nav">
      {navItems.slice(0, 2).map((x) => (
        <button
          key={x.id}
          className={active === x.id ? "active" : ""}
          onClick={() => setActive(x.id)}
        >
          <x.icon />
          <span>{x.label === "Aujourd’hui" ? "Accueil" : "Journal"}</span>
        </button>
      ))}
      <button className="mobile-plus" onClick={onCreate}>
        <Plus />
      </button>
      {navItems.slice(2).map((x) => (
        <button
          key={x.id}
          className={active === x.id ? "active" : ""}
          onClick={() => setActive(x.id)}
        >
          <x.icon />
          <span>{x.label}</span>
        </button>
      ))}
    </nav>
  )
}

export default function App() {
  const [active, setActive] = useState<View>("today")
  const [dark, setDark] = useState(false)
  const [composer, setComposer] = useState(false)
  const [search, setSearch] = useState(false)
  return (
    <div className={`app-shell ${dark ? "dark" : ""}`}>
      <AppSidebar
        active={active}
        setActive={setActive}
        onCreate={() => setComposer(true)}
      />
      <div className="app-main">
        <Topbar
          dark={dark}
          setDark={setDark}
          onSearch={() => setSearch(true)}
        />
        {active === "today" && (
          <TodayView onCreate={() => setComposer(true)} onView={setActive} />
        )}
        {active === "journal" && (
          <JournalView onCreate={() => setComposer(true)} />
        )}
        {active === "memories" && <MemoriesView />}
        {active === "insights" && <InsightsView />}
        {active === "profile" && <ProfileView />}
      </div>
      <MobileNav
        active={active}
        setActive={setActive}
        onCreate={() => setComposer(true)}
      />
      {composer && <Composer onClose={() => setComposer(false)} />}
      {search && <SearchOverlay onClose={() => setSearch(false)} />}
    </div>
  )
}
