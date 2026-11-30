import re
import unicodedata


def normalize(value):
    normalized = unicodedata.normalize("NFD", value.lower())
    return "".join(char for char in normalized if not unicodedata.combining(char))


ACTORS = {
    "rodrigo-paz": ("Rodrigo Paz", "Autoridad", r"rodrigo paz(?: pereira)?"),
    "edman-lara": ("Edman Lara", "Autoridad", r"edman lara(?: monta[nñ]o)?"),
    "ejecutivo": ("Órgano Ejecutivo", "Institución", r"(?:organo|poder) ejecutivo|gobierno nacional"),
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
    "Coyuntura": r"coyuntura|pais|nacional|comunicados|opinion|editoriales?|reportajes|entrevistas",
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

DEPARTMENTS = ["Beni", "Chuquisaca", "Cochabamba", "La Paz", "Oruro", "Pando", "Potosí", "Santa Cruz", "Tarija"]


def matches(pattern, text):
    return re.search(r"\b(?:" + pattern + r")\b", text) is not None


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
        "sentiment": None, "emotions": [], "stance": {},
    }
