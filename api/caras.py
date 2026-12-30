"""«Tu gente»: el catálogo de caras de cada cuenta, su entrenamiento y a quién reconoce la gemela."""

import base64
import io
import re

import numpy as np

from . import vision
from .busqueda import plano
from .cuentas import ErrorApi, ahora
from .ia import literal_de

MAX_PERSONAS = 30
MAX_FOTOS = 30
MIN_FOTOS = 3


def _a_texto(m):
    return base64.b64encode(np.asarray(m, np.float16).tobytes()).decode()


def _de_texto(t, ancho=128):
    return np.frombuffer(base64.b64decode(t), np.float16).astype(np.float64).reshape(-1, ancho)


class Caras:
    """Se mezcla con Gemela, que pone la base, el cifrado y lo que sabe de cada persona."""

    def _personas(self, con, yo):
        return self._lista(con, yo, "personas", "persona")

    def _fotos(self, con, yo):
        """persona → sus fotos (miniatura y vectores)."""
        salida = {}
        filas = con.consultar("buscar caras donde usuario_id = ? ordenar id mostrar id, persona_id, contenido", [yo["id"]])
        for f in filas:
            if c := self._abrir(yo, f["contenido"], "cara"):
                salida.setdefault(f["persona_id"], []).append({"id": f["id"], **c})
        return salida

    def _modelo(self, con, yo):
        sobre = con.valor("buscar modelos donde usuario_id = ? mostrar contenido", [yo["id"]])
        return self._abrir(yo, sobre, "modelo") if sobre else None

    @staticmethod
    def _huella(fotos, personas):
        """Qué fotos había al entrenar: si cambia, el modelo está anticuado."""
        return [[p["id"], [f["id"] for f in fotos.get(p["id"], [])]] for p in personas if len(fotos.get(p["id"], [])) >= MIN_FOTOS]

    def _catalogo(self, con, yo):
        personas, fotos, modelo = self._personas(con, yo), self._fotos(con, yo), self._modelo(con, yo)
        huella = self._huella(fotos, personas)
        return {"personas": [{"id": p["id"], "nombre": p["nombre"], "relacion": p["relacion"],
                              "fotos": [{"id": f["id"], "miniatura": f["miniatura"]} for f in fotos.get(p["id"], [])]} for p in personas],
                "min_fotos": MIN_FOTOS, "listas": len(huella),
                "modelo": {k: modelo[k] for k in ("aciertos", "prueba", "fecha", "confusiones")} | {
                    "conoce": [i for i, _ in modelo["huella"]], "al_dia": modelo["huella"] == huella} if modelo else None}

    def catalogo(self, yo):
        with self.bd.conexion() as con:
            return self._catalogo(con, yo)

    @staticmethod
    def _persona_valida(datos):
        limpio = {k: re.sub(r"\s+", " ", str(datos.get(k) or "")).strip() for k in ("nombre", "relacion")}
        if not 1 <= len(limpio["nombre"]) <= 60:
            raise ErrorApi(400, "Escribe cómo se llama (60 letras como mucho).", "nombre")
        if len(limpio["relacion"]) > 80:
            raise ErrorApi(400, "Quién es, en 80 letras como mucho.", "relacion")
        return limpio

    def crear_persona(self, yo, datos):
        p = self._persona_valida(datos)
        if datos.get("permiso") is not True:
            raise ErrorApi(400, "Hace falta el permiso de esa persona para guardar su cara.", "permiso")
        with self.bd.conexion("caras") as con, con.transaccion():
            ya = self._personas(con, yo)
            if len(ya) >= MAX_PERSONAS:
                raise ErrorApi(409, f"El catálogo admite {MAX_PERSONAS} personas.")
            if any(plano(x["nombre"]) == plano(p["nombre"]) for x in ya):
                raise ErrorApi(409, "Ya hay alguien con ese nombre. Añade el apellido para distinguirlos.", "nombre")
            pid = con.ejecutar("insertar en personas { usuario_id: ?, contenido: ? } devolver id",
                               [yo["id"], self._cerrar(yo, {**p, "permiso": ahora()}, "persona")]).scalar()
            return {"id": pid, **self._catalogo(con, yo)}

    def _borrar_modelo(self, con, yo):
        con.ejecutar("borrar de modelos donde usuario_id = ?", [yo["id"]])

    def borrar_persona(self, yo, pid):
        with self.bd.conexion("caras") as con, con.transaccion():
            con.ejecutar("borrar de personas donde id = ? y usuario_id = ?", [pid, yo["id"]])
            # el modelo también lleva a esa persona dentro: se va con ella
            modelo = self._modelo(con, yo)
            if modelo and pid in [i for i, _ in modelo["huella"]]:
                self._borrar_modelo(con, yo)
            return self._catalogo(con, yo)

    def borrar_cara(self, yo, fid):
        with self.bd.conexion("caras") as con, con.transaccion():
            con.ejecutar("borrar de caras donde id = ? y usuario_id = ?", [fid, yo["id"]])
            modelo = self._modelo(con, yo)
            if modelo and any(fid in fotos for _, fotos in modelo["huella"]):
                self._borrar_modelo(con, yo)
            return self._catalogo(con, yo)

    @staticmethod
    def _ver(datos):
        try:
            foto = vision.abrir(datos)
        except vision.FotoIlegible:
            raise ErrorApi(400, "No puedo abrir esa foto. Prueba con un JPG, un PNG o un WebP.") from None
        return foto, vision.encontrar(foto)

    def anadir_foto(self, yo, pid, datos):
        with self.bd.conexion() as con:
            if not any(p["id"] == pid for p in self._personas(con, yo)):
                raise ErrorApi(404, "Esa persona ya no está en el catálogo.")
        foto, caras = self._ver(datos)
        if not caras:
            raise ErrorApi(422, "No encuentro ninguna cara. Prueba con una foto de frente y con luz.")
        areas = [c["caja"][2] * c["caja"][3] for c in caras]
        if len(areas) > 1 and areas[1] > areas[0] * .4:
            raise ErrorApi(422, "Sale más de una persona. Usa una foto donde esté sola o recórtala.")
        if min(caras[0]["caja"][2:]) < 48:
            raise ErrorApi(422, "La cara sale muy pequeña. Prueba con una foto más cercana.")
        vectores = vision.medir(vision.variantes(foto, caras[0]["puntos"]))
        lata = io.BytesIO()
        vision.enderezar(foto, caras[0]["puntos"], escala=.86).save(lata, "JPEG", quality=82)
        cara = {"miniatura": base64.b64encode(lata.getvalue()).decode(), "vectores": _a_texto(vectores)}
        with self.bd.conexion("caras") as con, con.transaccion():
            suyas = self._fotos(con, yo).get(pid, [])
            if len(suyas) >= MAX_FOTOS:
                raise ErrorApi(409, f"Con {MAX_FOTOS} fotos de una persona sobra.")
            if any(float(_de_texto(f["vectores"])[0] @ vectores[0]) > .995 for f in suyas):
                raise ErrorApi(409, "Esa foto ya está. Las distintas enseñan más.")
            con.ejecutar("insertar en caras { persona_id: ?, usuario_id: ?, contenido: ? }", [pid, yo["id"], self._cerrar(yo, cara, "cara")])
            return self._catalogo(con, yo)

    def entrenar_caras(self, yo, al_evento):
        with self.bd.conexion() as con:
            personas, fotos = self._personas(con, yo), self._fotos(con, yo)
        huella = self._huella(fotos, personas)
        if len(huella) < 2:
            raise ErrorApi(409, f"Para entrenar hacen falta dos personas con {MIN_FOTOS} fotos cada una.")
        vectores = [[_de_texto(f["vectores"]) for f in fotos[pid]] for pid, _ in huella]
        r = vision.entrenar(vectores, lambda paso: al_evento({"tipo": "vuelta", **paso}))
        ids = [pid for pid, _ in huella]
        modelo = {"pesos": _a_texto(r["pesos"].T), "huella": huella, "aciertos": r["aciertos"], "prueba": r["prueba"],
                  "confusiones": [[ids[a], ids[b]] for a, b in r["confusiones"]], "fecha": ahora()}
        with self.bd.conexion("caras") as con, con.transaccion():
            # si mientras tanto ha borrado a alguien, ese modelo ya no se puede guardar
            if self._huella(self._fotos(con, yo), self._personas(con, yo)) != huella:
                raise ErrorApi(409, "El catálogo ha cambiado mientras entrenaba. Vuelve a entrenar.")
            con.ejecutar("insertar o actualizar en modelos { usuario_id: ?, contenido: ? }", [yo["id"], self._cerrar(yo, modelo, "modelo")])
            return self._catalogo(con, yo)

    def quien_es(self, yo, datos):
        """La foto se mira y se olvida: no se guarda nada de ella."""
        with self.bd.conexion() as con:
            modelo = self._modelo(con, yo)
            personas = {p["id"]: p for p in self._personas(con, yo)}
            fotos, respuestas = self._fotos(con, yo), self._respuestas(con, yo)
        if not modelo:
            raise ErrorApi(409, "Primero hay que entrenar con las fotos de tu gente.")
        ids = [pid for pid, _ in modelo["huella"]]
        catalogo = [[_de_texto(f["vectores"]) for f in fotos.get(pid, []) if f["id"] in de_entonces] for pid, de_entonces in modelo["huella"]]
        foto, caras = self._ver(datos)
        caras = caras[:12]
        salida, dichas = [], set()
        if caras:
            pesos = _de_texto(modelo["pesos"]).T
            for cara, v in zip(caras, vision.medir([vision.enderezar(foto, c["puntos"]) for c in caras])):
                i, seguridad, parecido = vision.reconocer(v, pesos, catalogo)
                x, y, ancho, alto = (float(z) for z in cara["caja"])
                salida.append({"caja": [x / foto.width, y / foto.height, ancho / foto.width, alto / foto.height],
                               "persona": ids[i] if i is not None else None, "nombre": personas[ids[i]]["nombre"] if i is not None else None,
                               "seguridad": round(seguridad, 3), "parecido": round(parecido, 3)})
        frases = []
        for c in sorted((c for c in salida if c["persona"]), key=lambda c: c["caja"][0]):
            if c["persona"] not in dichas:
                dichas.add(c["persona"])
                frases.append(self._presentar(personas[c["persona"]], respuestas, len(salida) == 1))
        ajenas = sum(not c["persona"] for c in salida)
        if not salida:
            frases = ["No veo ninguna cara en esta foto."]
        elif not frases:
            frases = ["A esta persona no la conozco." if ajenas == 1 else "No conozco a nadie de esta foto."]
        elif ajenas:
            frases.append("A la otra persona no la conozco." if ajenas == 1 else f"A las otras {ajenas} no las conozco.")
        return {"caras": salida, "dice": " ".join(frases)}

    @staticmethod
    def _presentar(p, respuestas, con_detalle):
        """«Es Marta, mi hermana.» y, si ha hablado de ella en la entrevista, lo que dijo."""
        frase = f"{'Es' if con_detalle else 'Está'} {p['nombre']}" + (f", {p['relacion']}" if p["relacion"] else "") + "."
        pila = plano(p["nombre"]).split()[0]
        if con_detalle:
            hablan = [r for r in respuestas if re.search(rf"\b{re.escape(pila)}\b", plano(r["respuesta"]))]
            if hablan:
                frase += " " + literal_de(max(hablan, key=lambda r: len(r["respuesta"])), pila)
        return frase
