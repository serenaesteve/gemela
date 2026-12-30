"""Encontrar qué respuestas de la entrevista contestan a una pregunta, sin modelo: raíces, pistas y rareza."""

import math
import re
import unicodedata
from collections import Counter

from .preguntas import GUION, TEMAS

VACIAS = set("""el la los las un una unos unas lo al del de a en con por para sin sobre entre hasta desde que quien quienes cual cuales
como cuando donde cuanto cuanta cuantos cuantas y e o u ni pero si no mas muy ya tan tanto todo toda todos todas algo nada alguien
nadie algun alguna otro otra mismo misma yo tu tus mi mis me te se su sus nos os le les ella ellos ti conmigo contigo es era eres soy
son fue ser sido esta estas estoy estar estan estaba estado este ese esa esto eso aqui ahi alli hay ha has he hemos han habia haber
tengo tienes tiene tener tenia tuve voy vas va ir iba porque pues entonces tambien tampoco solo cada vez veces siempre nunca casi
despues antes ahora hoy luego asi bueno bien mucho mucha muchos muchas poco poca puede puedes puedo poder dime cuentame hablame
explicame digamos verdad sea plan tal jaja jajaja vale""".split())
# Palabras que salen en casi cualquier pregunta: por sí solas no dicen de qué se habla.
COMUNES = set("""gusta gustan gustaria gusto encanta encantan favorita favorito favoritas favoritos prefieres preferida preferido hace haces
hacer haria harias hago hecho cosa cosas vida quieres quiero querria crees creo piensas pienso opinas dices digo decir sabes saber parece
gente persona personas mejor peor dia dias tipo cuenta cuentas pasa paso""".split())
SUFIJOS = ("aciones amientos imientos aciendo aremos eremos iremos ariais asteis isteis abamos iendo ando ados adas idos idas ado ada ido ida "
           "aron ieron aste iste aban abas aba ian ias ia aras eras iras ar er ir an en as es os a e i o s").split()
# De qué tema es una pregunta que solo trae palabras comunes («¿qué te gusta?») o que nadie preguntó aún.
DE_TEMA = [
    ("gustos", r"\bgust|encanta|favorit|prefier|comida|music|pelicula|serie|libro|jueg"),
    ("trabajo", r"\btrabaj|estudi|dedic|proyecto|carrera|program|empresa|jefe"),
    ("gente", r"\bfamilia|amig|madre|padre|herman|pareja|novi|quien|hij|perro|gato"),
    ("raices", r"\bnaci|infancia|pequen|pueblo|origen|abuel|colegio|recuerd|de donde"),
    ("dia", r"\brutina|desayun|duerm|dormi|levant|despiert|casa|deporte|haces hoy|normalmente"),
    ("ideas", r"\bopin|piens|crees|parece|politic|religi|justo|valor"),
    ("suenos", r"\bfutur|sueno|suena|miedo|quier|gustaria|viaj|harias|dentro de"),
]


def plano(t):
    t = unicodedata.normalize("NFD", str(t).lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


def raiz(p):
    if p.isdigit():
        return p
    for s in SUFIJOS:
        if p.endswith(s) and len(p) - len(s) >= 3:
            return p[:-len(s)][:7]
    return p[:7]


_COMUNES = {raiz(p) for p in COMUNES}


def raices(t):
    """Las raíces que dicen de qué va el texto."""
    return [r for p in re.findall(r"[a-z0-9]+", plano(t)) if p not in VACIAS and len(p) > 1 and (r := raiz(p)) not in _COMUNES]


def tema_de(texto, si_no="caracter"):
    liso = plano(texto)
    return next((t for t, patron in DE_TEMA if re.search(patron, liso)), si_no)


def _pesos(r):
    """raíz → cuánto pesa en esa respuesta: lo que se preguntó y sus pistas valen más que lo dicho de pasada."""
    base = r.get("clave") or ""
    pistas = GUION[base]["pistas"] if base in GUION else ""
    pesos = {}
    for texto, valor in ((r["respuesta"], .8), (pistas, .9), (r["pregunta"], 1.0)):
        for x in raices(texto):
            pesos[x] = max(pesos.get(x, 0), valor)
    return pesos


def cubre(r, pregunta):
    """¿Habla esta respuesta de todo lo que se pregunta? Si se pide un dato concreto (cuándo, dónde...), no se puede asegurar."""
    pedidas = set(raices(pregunta))
    if not pedidas or re.search(r"\b(cuand|dond|cuant|por que|edad|llama)", plano(pregunta)):
        return False
    return pedidas <= set(_pesos(r)) and bool(pedidas & set(raices(f"{r['pregunta']} {r['respuesta']}")))


def buscar(respuestas, pregunta, cuantas=5, previa=None):
    """Las respuestas que sirven para contestar, de mejor a peor. Lista vacía: de eso no ha contado nada.

    `previa` es la pregunta anterior: «¿y por qué?» no dice de qué habla, así que se hereda."""
    if not respuestas:
        return []
    pedidas = set(raices(pregunta))
    if not pedidas:
        liso = plano(pregunta)
        tema = tema_de(pregunta, None)
        if re.search(r"\b(quien eres|como eres|de ti|describe|presenta)", liso):
            tema = "caracter"
        elif previa and re.match(r"\W*(y\b|por que|cual|cuando|como|donde|cuanto|quien|en serio|de verdad|ah\b|cuenta)", liso) and len(liso.split()) < 6:
            return buscar(respuestas, previa, cuantas)
        elegidas = [r for r in respuestas if r["tema"] == tema]
        return sorted(elegidas, key=lambda r: -len(r["respuesta"]))[:min(cuantas, 3)]
    fichas = [(r, _pesos(r)) for r in respuestas]
    cuenta = Counter(x for _, p in fichas for x in p)
    rareza = {x: math.log(1 + (len(fichas) + 1) / (max(1, cuenta[x]) + .5)) for x in pedidas}
    total = sum(rareza.values())
    notas = []
    for r, p in fichas:
        nota = sum(rareza[x] * p[x] for x in pedidas if x in p) / total
        if nota >= .3:
            notas.append((nota + (.25 if r["origen"] == "correccion" else 0), r["id"], r))
    notas.sort(key=lambda n: (-n[0], -n[1]))
    corte = notas[0][0] * .45 if notas else 0
    return [r for n, _, r in notas if n >= corte][:cuantas]


# ── cómo habla ─────────────────────────────────────────────────────────

MULETILLAS = ["o sea", "en plan", "la verdad", "en realidad", "a ver", "yo que sé", "es que", "y tal", "y eso", "me flipa", "me mola",
              "me chifla", "ni idea", "qué va", "madre mía", "al final", "por así decirlo", "digamos", "supongo", "vamos", "tía", "tío",
              "buah", "uf", "jo", "ostras", "súper", "mazo", "jajaja", "jaja", "¿sabes?", "¿no?"]


def forma_de_hablar(respuestas):
    """Rasgos medidos en lo que ha dicho: largo de las frases, expresiones que repite y signos."""
    textos = [r["respuesta"] for r in respuestas]
    junto = " ".join(textos)
    palabras = junto.split()
    if len(palabras) < 25:
        return {"palabras": len(palabras), "rasgos": [], "expresiones": []}
    frases = [f for t in textos for f in re.split(r"[.!?…\n]+", t) if f.strip()]
    media = len(palabras) / max(1, len(frases))
    liso = junto.lower()
    veces = {m: len(re.findall(rf"(?<!\w){re.escape(m)}(?!\w)", liso)) for m in MULETILLAS}
    expresiones = [m for m, n in sorted(veces.items(), key=lambda x: -x[1]) if n >= 2][:5]
    rasgos = ["frases cortas" if media < 9 else "frases largas, encadenando ideas" if media > 20 else "frases de tamaño medio"]
    if junto.count("!") >= max(2, len(frases) * .15):
        rasgos.append("muchas exclamaciones")
    if len(re.findall(r"[\U0001F300-\U0001FAFF]", junto)) >= 2:
        rasgos.append("algún emoji")
    if len(re.findall(r"\bja(ja)+", liso)) >= 2:
        rasgos.append("se ríe por escrito")
    return {"palabras": len(palabras), "rasgos": rasgos, "expresiones": expresiones}


assert set(TEMAS) >= {t for t, _ in DE_TEMA}
