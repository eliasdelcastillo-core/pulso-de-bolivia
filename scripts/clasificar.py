import re
import unicodedata


def normalize(value):
    normalized = unicodedata.normalize("NFD", value.lower())
    return "".join(char for char in normalized if not unicodedata.combining(char))


ACTORS = {
    "rodrigo-paz": ("Rodrigo Paz", "Autoridad", r"rodrigo paz(?: pereira)?"),
    "edman-lara": ("Edman Lara", "Autoridad", r"edman lara(?: monta[nñ]o)?"),
    "ejecutivo": ("Órgano Ejecutivo", "Institución", r"(?:organo|poder) ejecutivo|gobierno nacional|gobierno de (?:rodrigo )?paz"),
    "legislativo": ("Órgano Legislativo", "Institución", r"(?:organo|poder) legislativo|asamblea legislativa(?: plurinacional)?"),
    "electoral": ("Órgano Electoral", "Institución", r"organo electoral(?: plurinacional)?|tribunal supremo electoral|tse"),
    "judicial": ("Órgano Judicial", "Institución", r"(?:organo|poder) judicial|tribunal supremo de justicia|tsj"),
    "diputados": ("Diputados de la ALP", "Autoridad", r"diputad[oa]s?|camara de diputados"),
    "senadores": ("Senadores de la ALP", "Autoridad", r"senador(?:a|es|as)?|camara de senadores"),
    "sindicatos": ("Sindicatos", "Organización", r"sindicat(?:o|os|al|ales)|central obrera boliviana"),
    "organizaciones-sociales": ("Organizaciones y movimientos sociales", "Organización", r"(?:organizaciones|movimientos|sectores) sociales"),
    "dirigentes": ("Dirigentes y representantes sociales", "Actor social", r"dirigentes? (?:social(?:es)?|sindical(?:es)?|vecinal(?:es)?)|representantes? (?:de organizaciones|de sectores)"),
}

SECTIONS = {
    "Política": r"politica|elecciones",
    "Economía": r"economia|finanzas|negocios|ecoscom",
    "Salud": r"salud|bienestar",
    "Internacional": r"mundo|internacional|bbc",
    "Sociedad": r"sociedad|comunidad|local|regionales|cochabamba|la paz|santa cruz|derechos humanos|pueblos indigenas",
    "Coyuntura": r"coyuntura|pais|nacional|comunicados|opinion|columnistas|columnas|voces|editorial(?:es)?|reportajes|entrevistas",
}

TOPIC_WORDS = {
    "Política": r"gobierno|legislativ[oa]|ministro|president[ea]|senador|diputad[oa]|elecciones|decreto|asamblea|alcald[ei]",
    "Economía": r"economia|dolar|inflacion|combustible|diesel|presupuesto|exportaciones|inversion|salario|precio",
    "Salud": r"salud|hospital|pacientes|vacunas|epidemia|enfermedad|medicos",
    "Internacional": r"onu|mercosur|gobierno de (?:espana|chile|argentina|peru)|elecciones (?:de|en) (?:espana|chile|argentina|peru)",
    "Sociedad": r"educacion|escuelas|vecinos|acceso al agua|universidad|vivienda|derechos humanos",
    "Coyuntura": r"paro|protesta|bloqueos?|conflicto|movilizacion|dialogo|comunicado",
}

FRAMES = {
    "Conflicto": r"paro|bloqueos?|protestas?|confrontacion|enfrentamientos?",
    "Consecuencias económicas": r"perdidas economicas|alza de precios|caida de la inversion|aumento del costo|perdidas millonarias|impacto economico",
    "Responsabilidad política": r"rendicion de cuentas|responsabilidad del gobierno|investigacion contra (?:el|la) (?:ministro|presidente|autoridad)",
    "Interés humano": r"historia de vida|relato de una familia|testimonio de una victima",
    "Seguridad": r"operativo policial|seguridad ciudadana|prevencion del delito|riesgo para la seguridad|amenaza a la seguridad",
}

TONE_EXPRESSIONS = {
    "positive": {
        "Optimismo": r"es (?:una )?buena noticia|es alentador|motivo de optimismo|un paso en la direccion correcta",
        "Aprecio": r"merece reconocimiento|es loable|es encomiable|merece ser celebrado",
        "Esperanza": r"abre una oportunidad|da motivos para la esperanza",
    },
    "negative": {
        "Preocupación": r"es preocupante|resulta preocupante|siembra preocupacion|nos preocupa",
        "Indignación": r"resulta inaceptable|es inaceptable|es inadmisible|merece repudio",
        "Desaprobación": r"es lamentable|resulta lamentable|es un grave retroceso|es un fracaso|es un grave error|es vergonzoso",
    },
}

STANCE_EXPRESSIONS = {
    "positive": r"respaldamos|apoyamos|celebramos|saludamos|valoramos positivamente",
    "negative": r"rechazamos|repudiamos|condenamos|nos oponemos|no respaldamos|no apoyamos",
}

STANCE_PREDICATES = {
    "positive": r"ha acertado|acerto|acierta|hizo bien|merece (?:nuestro )?respaldo",
    "negative": r"se equivoco|se equivoca|ha fracasado|cometio un grave error|(?:es|sigue siendo) un gobierno sin rumbo",
}

EXPLICIT_ATTRIBUTION = re.compile(
    r'\b(?:dijo|explico|afirmo|comento|segun|aseguro|sostuvo|manifesto|declaro|expreso|cito|senalo|anadio|agrego)\b'
)
QUOTED = re.compile(r'«[^»]*»|“[^”]*”|"[^"]*"|‘[^’]*’')

DEPARTMENTS = ["Beni", "Chuquisaca", "Cochabamba", "La Paz", "Oruro", "Pando", "Potosí", "Santa Cruz", "Tarija"]


def matches(pattern, text):
    return re.search(r"\b(?:" + pattern + r")\b", text) is not None


def assess_tone_and_stance(article):
    body = article.get("text") or ""
    own_voice = normalize(QUOTED.sub(" ", body))
    sentences = [line.strip() for line in re.split(r"[.!?;\n]+", own_voice)
                 if line.strip() and not EXPLICIT_ATTRIBUTION.search(line)]
    signals = {polarity: set() for polarity in TONE_EXPRESSIONS}
    for sentence in sentences:
        for polarity, emotions in TONE_EXPRESSIONS.items():
            for emotion, pattern in emotions.items():
                if re.search(r"\b(?<!no )(?:%s)\b" % pattern, sentence):
                    signals[polarity].add(emotion)
    tones = [polarity for polarity, labeled in signals.items() if labeled]
    tone = tones[0] if len(tones) == 1 else None

    section = normalize(article.get("section") or "")
    path = normalize(article.get("url") or "")
    positions = {}
    if matches(r"opinion|columnistas|columnas|editorial(?:es)?|voces", section) or re.search(
        r"/(?:opinion|columnistas|columnas|editorial(?:es)?|voces)/", path
    ):
        for sentence in sentences:
            subject = re.match(r"^(?:(?:el|la)\s+)?", sentence).end()
            references = [(match.end(), actor) for actor, (_, _, name) in ACTORS.items()
                          if (match := re.match(r"(?:" + name + r")\b", sentence[subject:]))]
            if references:
                offset, actor = max(references)
                predicate = sentence[subject + offset:].lstrip()
                for polarity, pattern in STANCE_PREDICATES.items():
                    if re.match(r"^(?:,[^,]{1,130},\s*)?(?:" + pattern + r")\b", predicate):
                        positions.setdefault(actor, set()).add(polarity)
            for polarity, pattern in STANCE_EXPRESSIONS.items():
                statement = re.match(r"^(?:nosotros\s+)?(?:" + pattern + r")\s+(?:a\b|al\b|el\b|la\b|las\b|los\b)?\s*(.{3,105})", sentence)
                if not statement:
                    continue
                target = re.split(r"[,:\u2014]|\b(?:porque|pero|aunque|por)\b", statement[1], maxsplit=1)[0]
                actors = [key for key, (_, _, name) in ACTORS.items() if matches(name, target)]
                if len(actors) == 1:
                    positions.setdefault(actors[0], set()).add(polarity)
    return {
        "sentiment": tone,
        "emotions": sorted(signals[tone]) if tone else [],
        "stance": {actor: next(iter(polarities)) for actor, polarities in positions.items() if len(polarities) == 1},
    }


def annotate(article, section_hint):
    short = normalize(" ".join((article["title"], article["subtitle"] or "")))
    section = normalize(article["section"] or section_hint).replace("-", " ")
    if matches(r"deportes|farandula|branded content|publicidad|espacio empresarial", section):
        return None
    topic = next((name for name, pattern in SECTIONS.items() if matches(pattern, section)), None)
    if topic in (None, "Coyuntura"):
        topic = next((name for name, pattern in TOPIC_WORDS.items() if matches(pattern, short)), topic)
    if topic is None:
        return None

    locations = [name for name in DEPARTMENTS if matches(normalize(name), short)]
    if not locations and topic != "Internacional":
        locations = [name for name in DEPARTMENTS if normalize(name) == section.strip()]
    department = locations[0] if len(locations) == 1 else None
    if not department and topic != "Internacional" and matches(r"bolivia|todo el pais|a nivel nacional|territorio nacional", short):
        department = "Nacional"

    text = normalize(" ".join((short, article["text"] or "")))
    actors = [key for key, (_, _, pattern) in ACTORS.items() if matches(pattern, text)]
    return {
        "topic": topic, "department": department, "actors": actors,
        "frames": [name for name, pattern in FRAMES.items() if matches(pattern, short)],
        **assess_tone_and_stance(article),
    }
