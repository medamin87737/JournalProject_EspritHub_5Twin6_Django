"""Module 3 — Axe 6 : Génération du PDF « Livre Souvenir » pour le résumé mensuel.

Crée un document PDF soigné et imprimable à l'aide de ReportLab :
- En-tête personnalisé (Période, Auteur, Titre)
- Mot totem & Citation marquante
- Récit narratif
- Bilan des émotions & score
- Moments positifs (Gratitude)
"""

from __future__ import annotations

import io
try:
    from reportlab.lib.colors import HexColor
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import HRFlowable, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    REPORTLAB_AVAILABLE = True
except ImportError:
    REPORTLAB_AVAILABLE = False


def generate_livre_souvenir_pdf(resume) -> io.BytesIO:
    """Génère un PDF format Livre Souvenir pour une instance de Resume."""
    buffer = io.BytesIO()
    if not REPORTLAB_AVAILABLE:
        buffer.write(b"%PDF-1.4 Mock PDF (installez reportlab avec pip install reportlab)")
        buffer.seek(0)
        return buffer
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=2 * cm,
        leftMargin=2 * cm,
        topMargin=2 * cm,
        bottomMargin=2 * cm,
    )

    styles = getSampleStyleSheet()

    # Couleurs de la charte
    primary = HexColor("#4f46e5")
    dark = HexColor("#0f172a")
    muted = HexColor("#64748b")
    card_bg = HexColor("#f8fafc")
    accent = HexColor("#f59e0b")

    title_style = ParagraphStyle(
        'CoverTitle',
        parent=styles['Heading1'],
        fontName='Helvetica-Bold',
        fontSize=24,
        leading=28,
        textColor=dark,
        alignment=0,
        spaceAfter=6,
    )

    subtitle_style = ParagraphStyle(
        'CoverSubtitle',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=12,
        leading=16,
        textColor=muted,
        spaceAfter=15,
    )

    quote_style = ParagraphStyle(
        'QuoteStyle',
        parent=styles['Italic'],
        fontName='Helvetica-Oblique',
        fontSize=12,
        leading=18,
        textColor=primary,
        alignment=1,
    )

    body_style = ParagraphStyle(
        'BodyDark',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=10.5,
        leading=16,
        textColor=dark,
        spaceAfter=10,
    )

    heading_section = ParagraphStyle(
        'HeadingSection',
        parent=styles['Heading2'],
        fontName='Helvetica-Bold',
        fontSize=14,
        leading=18,
        textColor=primary,
        spaceBefore=14,
        spaceAfter=8,
    )

    story = []

    # 1. En-tête principal
    author_name = getattr(resume.author, 'get_full_name', lambda: '')() or resume.author.username
    story.append(Paragraph("📖 JOURNAL PERSONNEL — LIVRE SOUVENIR", subtitle_style))
    story.append(Paragraph(f"Résumé {resume.get_type_display()} : {resume.periode_label}", title_style))
    story.append(Paragraph(f"Mémoire rédigée pour <b>{author_name}</b> · {resume.nb_entrees} moment(s) immortalisé(s)", subtitle_style))
    story.append(HRFlowable(width="100%", thickness=1.5, color=primary, spaceAfter=15))

    # 2. Mot Totem & Citation Marquante (si présents)
    if resume.mot_totem or resume.citation_marquante:
        callout_data = []
        if resume.mot_totem:
            callout_data.append([
                Paragraph(f"🌟 <b>MOT DE LA PÉRIODE :</b> {resume.mot_totem.upper()}", ParagraphStyle('Totem', fontName='Helvetica-Bold', fontSize=11, leading=14, textColor=accent)),
                Paragraph(resume.mot_justification or "Le fil conducteur de cette période.", body_style)
            ])
        if resume.citation_marquante:
            callout_data.append([
                Paragraph("💬 <b>CITATION MARQUANTE :</b>", ParagraphStyle('CiteH', fontName='Helvetica-Bold', fontSize=10, leading=12, textColor=primary)),
                Paragraph(f"« {resume.citation_marquante} »", quote_style)
            ])

        if callout_data:
            callout_table = Table(callout_data, colWidths=[5 * cm, 12 * cm])
            callout_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, -1), card_bg),
                ('BOX', (0, 0), (-1, -1), 1, HexColor("#e2e8f0")),
                ('VALIGN', (0, 0), (-1, -1), 'TOP'),
                ('PADDING', (0, 0), (-1, -1), 10),
            ]))
            story.append(callout_table)
            story.append(Spacer(1, 15))

    # 3. Récit de la période
    story.append(Paragraph("Le Fil du Récit", heading_section))
    # Nettoyage et paragraphes du contenu
    for line in (resume.contenu or '').split('\n'):
        line = line.strip()
        if not line:
            story.append(Spacer(1, 4))
        elif line.startswith('•') or line.startswith('-'):
            story.append(Paragraph(f"&nbsp;&nbsp;{line}", body_style))
        else:
            story.append(Paragraph(line, body_style))

    story.append(Spacer(1, 15))

    # 4. Ce qui s'est bien passé (Moments positifs)
    if resume.moments_positifs and isinstance(resume.moments_positifs, list):
        story.append(Paragraph("✨ Ce qui s'est bien passé (Gratitude & Moments Positifs)", heading_section))
        for moment in resume.moments_positifs:
            story.append(Paragraph(f"• <b>Moment lumineux :</b> {moment}", body_style))
        story.append(Spacer(1, 10))

    # 5. Synthèse des Émotions & Comparatif
    analyse = getattr(resume, 'analyse', None)
    if analyse:
        story.append(HRFlowable(width="100%", thickness=0.5, color=muted, spaceBefore=10, spaceAfter=10))
        story.append(Paragraph("Analyse Émotionnelle", heading_section))

        score_txt = f"{analyse.score:.0f} / 100"
        sentiment_txt = analyse.get_sentiment_display()
        emotion_txt = analyse.emotion_principale.capitalize() if analyse.emotion_principale else "Équilibrée"

        table_data = [
            ["Score Global", "Sentiment Dominant", "Émotion Principale", "Ton du Résumé"],
            [score_txt, sentiment_txt, emotion_txt, (resume.ton or 'Neutre').capitalize()]
        ]
        t = Table(table_data, colWidths=[4 * cm, 4.5 * cm, 4.5 * cm, 4 * cm])
        t.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), primary),
            ('TEXTCOLOR', (0, 0), (-1, 0), HexColor("#ffffff")),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 9),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('BACKGROUND', (0, 1), (-1, 1), card_bg),
            ('FONTNAME', (0, 1), (-1, 1), 'Helvetica'),
            ('FONTSIZE', (0, 1), (-1, 1), 11),
            ('BOX', (0, 0), (-1, -1), 1, HexColor("#cbd5e1")),
            ('GRID', (0, 0), (-1, -1), 0.5, HexColor("#e2e8f0")),
            ('PADDING', (0, 0), (-1, -1), 8),
        ]))
        story.append(t)

    # 6. Comparatif (semaine N vs N-1)
    comp = resume.comparatif or {}
    if comp.get('synthese'):
        story.append(Spacer(1, 10))
        story.append(Paragraph(f"<b>Évolution par rapport à la période précédente :</b> {comp['synthese']}", body_style))

    # Pied de page
    story.append(Spacer(1, 20))
    story.append(Paragraph("Édition souvenir générée automatiquement — EspritHub Journal Intime.", subtitle_style))

    doc.build(story)
    buffer.seek(0)
    return buffer
