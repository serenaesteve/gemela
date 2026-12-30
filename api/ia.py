"""Las dos voces del modelo: el entrevistador, que repregunta, y la gemela, que contesta con lo que le han contado."""

import json
import os
import re
import sys
import urllib.error
import urllib.request

from .busqueda import cubre, plano, raices

OLLAMA = os.environ.get("GEMELA_OLLAMA", "http://127.0.0.1:11434")
MODELO = os.environ.get("GEMELA_MODELO", "qwen2.5:3b")
# Las mismas opciones que las demás apps del servidor: si cambian, Ollama recarga el modelo.
OPCIONES = {"num_ctx": 6144, "num_thread": int(os.environ.get("GEMELA_HILOS", "8"))}
VIVO = "15m"
# Ollama lo comparten varias apps. Si en estos segundos no ha empezado a escribir, se sigue sin él:
# la gemela tiene las palabras de la persona y el entrevistador, su guion.
PACIENCIA = float(os.environ.get("GEMELA_PACIENCIA", "12"))

ENTREVISTADOR = """Eres un entrevistador cercano y curioso. Hablas español de España, de tú. Te dan una pregunta y lo que ha contestado una persona. Escribe UNA sola pregunta corta (máximo 18 palabras) para que cuente más sobre un detalle concreto que ha dicho: un porqué, un ejemplo, un momento o una persona. No repitas la pregunta anterior, no resumas, no opines, no des las gracias. Escribe solo la pregunta."""
MUESTRA = [{"role": r, "content": c} for r, c in (
    ("user", "Pregunta: ¿Qué se te da bien de verdad?\nHa contestado: Escuchar. La gente me acaba contando su vida en el autobús."),
    ("assistant", "¿Qué es lo más inesperado que te ha contado alguien en ese autobús?"),
    ("user", "Pregunta: ¿De dónde eres?\nHa contestado: De un pueblo de Teruel, pero me fui a los dieciocho y vuelvo en verano."),
    ("assistant", "¿Qué es lo primero que haces cuando llegas al pueblo en verano?"),
    ("user", "Pregunta: Tu comida favorita, ¿qué lleva?\nHa contestado: Las croquetas de mi abuela, con mucho jamón."),
    ("assistant", "¿Has intentado alguna vez hacer las croquetas de tu abuela?"))]

GEMELA = """Eres {nombre}. Hablas de ti, en primera persona. En esta conversación ya has contestado a varias preguntas: esas respuestas son TODO lo que sabes de tu vida.
Contesta a la última pregunta usando solo lo que dicen esas respuestas, con tus mismas palabras y tu misma forma de hablar{forma}. De 1 a 3 frases, directo, sin presentarte ni saludar.
Prohibido añadir nombres, lugares, fechas, gustos o anécdotas que no estén ahí. Si esas respuestas no contestan a la última pregunta, escribe solo: NO LO SÉ"""
IGNORA = "NO LO SE"
# Detalles que un modelo añade sin darse cuenta («mi hermana mayor»): o están dichos o no valen
DELICADAS = set("""mayor menor pequena pequeno unica unico casada casado soltera soltero hijo hija hijos hijas novio novia marido mujer
dos tres cuatro cinco seis siete ocho nueve diez once doce enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre
diciembre lunes martes miercoles jueves viernes sabado domingo""".split())


class ErrorModelo(Exception):
    pass


def _post(cuerpo, espera):
    pet = urllib.request.Request(OLLAMA + "/api/chat", json.dumps(cuerpo).encode(), {"Content-Type": "application/json"})
    return urllib.request.urlopen(pet, timeout=espera)


def _trozos(mensajes, temperatura, maximo, espera=PACIENCIA):
    cuerpo = {"model": MODELO, "messages": mensajes, "stream": True, "keep_alive": VIVO,
              "options": {**OPCIONES, "temperature": temperatura, "num_predict": maximo}}
    try:
        with _post(cuerpo, espera) as r:
            for linea in r:
                d = json.loads(linea)
                if d.get("error"):
                    raise ErrorModelo(d["error"])
                yield d.get("message", {}).get("content", "")
                if d.get("done"):
                    print(f"ollama: lee {d.get('prompt_eval_count', 0)} en {d.get('prompt_eval_duration', 0) / 1e9:.1f} s, "
                          f"escribe {d.get('eval_count', 0)} en {d.get('eval_duration', 0) / 1e9:.1f} s", file=sys.stderr, flush=True)
                    return
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise ErrorModelo(f"Ollama no responde ({e})") from None


def precalentar():
    for _ in _trozos([{"role": "system", "content": ENTREVISTADOR}, *MUESTRA], 0, 1, 180):
        pass


def repreguntar(pregunta, respuesta):
    """Una pregunta que tira del hilo, o None si lo que escribe el modelo no sirve."""
    mensajes = [{"role": "system", "content": ENTREVISTADOR}, *MUESTRA,
                {"role": "user", "content": f"Pregunta: {pregunta}\nHa contestado: {respuesta[:900]}"}]
    dicho = "".join(_trozos(mensajes, .5, 60)).strip()
    m = re.search(r"¿[^¿?]{8,170}\?", dicho)
    if not m:
        return None
    nueva = m[0]
    if re.search(r"\b(usted|ustedes|vos)\b", plano(nueva)) or re.search(r"[^\x00-\u024f\u2010-\u2026]", nueva):
        return None
    viejas, nuevas = set(raices(pregunta)), set(raices(nueva))
    # tiene que hablar de lo que ha dicho y no ser la misma pregunta con otras palabras
    if not nuevas & (set(raices(respuesta)) | viejas) or (nuevas and nuevas <= viejas):
        return None
    return nueva


def _apoyada(frase, sabidas, literal):
    """¿Sale esta frase de lo que ha contado? Nombres y cifras, sin excepción; lo demás, dos de cada tres palabras."""
    palabras = re.findall(r"[\w'-]+", frase)
    for i, p in enumerate(palabras):
        if (p[0].isdigit() or (i and p[0].isupper() and len(p) > 1)) and plano(p) not in literal:
            return False
        if plano(p) in DELICADAS and plano(p) not in literal:
            return False
    mias = raices(frase)
    return not mias or sum(r in sabidas for r in mias) / len(mias) >= .67


def literal_de(fuente, pregunta):
    """Lo que dijo de verdad: la frase que más se parece a la pregunta y la que va detrás."""
    frases = [f.strip() for f in re.findall(r"[^.!?…\n]+[.!?…]*", fuente["respuesta"]) if re.search(r"\w", f)]
    if not frases:
        return fuente["respuesta"][:300]
    pedidas = set(raices(pregunta))
    i = max(range(len(frases)), key=lambda i: (len(pedidas & set(raices(frases[i]))), -i))
    return " ".join(frases[i:i + 2])


def contestar(nombre, forma, fuentes, charla, pregunta, al_frase):
    """La gemela contesta frase a frase. Lo que no se apoya en las fuentes no llega a decirse.

    Devuelve el texto dicho; vacío si no lo sabe."""
    mensajes = [{"role": "system", "content": GEMELA.format(nombre=nombre, forma=forma)}]
    for f in reversed(fuentes):          # la que mejor encaja, la más cercana a la pregunta
        mensajes += [{"role": "user", "content": f["pregunta"]}, {"role": "assistant", "content": f["respuesta"][:700]}]
    mensajes += charla
    mensajes.append({"role": "user", "content": pregunta})
    contado = " ".join([nombre, pregunta, *(f"{f['pregunta']} {f['respuesta']}" for f in fuentes)])
    sabidas, literal = set(raices(contado)), set(re.findall(r"[\w'-]+", plano(contado)))
    dichas, resto, tiradas, ignora = [], "", 0, False

    def soltar(frase):
        nonlocal tiradas
        frase = frase.strip()
        if not frase or not re.search(r"\w", frase):
            return True
        if IGNORA in plano(frase).upper():
            return False
        if not dichas and not raices(frase) and not re.match(r"\W*(si|no|claro|que va|por supuesto)\b", plano(frase)):
            return True                  # «A ver.» a solas no contesta a nada
        if _apoyada(frase, sabidas, literal):
            al_frase((" " if dichas else "") + frase)
            dichas.append(frase)
        else:
            tiradas += 1
            print("gemela: frase sin apoyo, descartada", file=sys.stderr, flush=True)
        return True

    flujo = _trozos(mensajes, .3, 220)
    try:
        for trozo in flujo:
            resto += trozo
            while m := re.match(r"\s*[\s\S]+?[.!?…]+(?=\s)", resto):
                resto = resto[m.end():]
                if not soltar(m[0]):
                    ignora = True
                    break
            if ignora:
                break
        if not ignora:
            ignora = not soltar(resto)
    except ErrorModelo as e:
        print(f"gemela: sin modelo, con sus palabras ({e})", file=sys.stderr, flush=True)
        tiradas += 1
    finally:
        flujo.close()
    # El modelo adornaba o no ha llegado a tiempo: sus palabras tal cual. Y si dice que no lo sabe
    # teniendo delante una respuesta que habla justo de eso, también.
    if not dichas and (cubre(fuentes[0], pregunta) if ignora else tiradas):
        dichas.append(literal_de(fuentes[0], pregunta))
        al_frase(dichas[0])
    return " ".join(dichas)
