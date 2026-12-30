"""La lógica de Gemela (sin HTTP): la entrevista, lo que se sabe de cada persona y las charlas con su gemela."""

import re
import threading

from . import cifrado, ia
from .busqueda import buscar, forma_de_hablar, plano, raices, tema_de
from .caras import Caras
from .cifrado import ClaveIncorrecta
from .cuentas import Cuentas, ErrorApi, Limitador, Turno, ahora, entero
from .preguntas import ABIERTA, GUION, TEMAS

MAX_RESPUESTA = 3000
MAX_PREGUNTA = 500
MAX_RESPUESTAS = 1500
MAX_PENDIENTES = 25
VENTANA = 4                 # mensajes anteriores de la charla que ve el modelo
META = 7                    # respuestas buenas para dar un tema por conocido

PASO = re.compile(r"\W*(no (lo )?se|ni idea|paso|siguiente|otra( pregunta)?|prefiero no (contestar|decirlo|responder)|nada|no quiero (contestar|responder))\W*")
SALUDO = re.compile(r"\W*(hola|buenas|hey|ey|buenos dias|buenas (tardes|noches))\b[\s\w,]{0,24}[^\w]*")
GRACIAS = re.compile(r"\W*(muchas )?gracias\b.{0,20}")
ADIOS = re.compile(r"\W*(adios|hasta (luego|manana|pronto)|chao|nos vemos)\b.{0,20}")
MAQUINA = re.compile(r"\b(eres (una? )?(ia|robot|maquina|real|persona de verdad|humana|humano|mi gemela|gemela|digital)|que eres)\b")


class Gemela(Caras, Cuentas):
    def __init__(self, bd, iteraciones=None):
        super().__init__(bd, iteraciones)
        self.turno = Turno()
        self.limite_mensajes = Limitador(90, 3600)
        self.limite_fotos = Limitador(400, 3600)
        self.limite_voz = Limitador(200, 600)
        self.limite_oir = Limitador(40, 600)
        self.limite_calentar = Limitador(1, 240)

    # ================= cifrado =================

    @staticmethod
    def _cerrar(yo, valor, lugar):
        return cifrado.cifrar_json(yo["_clave"], valor, f"{lugar}:{yo['id']}")

    @staticmethod
    def _abrir(yo, sobre, lugar):
        try:
            return cifrado.descifrar_json(yo["_clave"], sobre, f"{lugar}:{yo['id']}")
        except ClaveIncorrecta:
            return None

    def _lista(self, con, yo, tabla, lugar):
        """Las filas de una tabla {id, contenido}, abiertas. Una dañada no estropea las demás."""
        filas = con.consultar(f"buscar {tabla} donde usuario_id = ? ordenar id mostrar id, contenido", [yo["id"]])
        return [{"id": f["id"], **c} for f in filas if (c := self._abrir(yo, f["contenido"], lugar))]

    def _respuestas(self, con, yo):
        return self._lista(con, yo, "respuestas", "respuesta")

    # ================= lo que sabe =================

    @staticmethod
    def niveles(respuestas):
        """Cuánto se conoce cada tema, de 0 a 1. Una respuesta con miga cuenta más que un «sí»."""
        suma = dict.fromkeys(TEMAS, 0.0)
        for r in respuestas:
            suma[r["tema"]] += min(1.5, .5 + len(r["respuesta"].split()) / 30)
        return {t: round(min(1.0, v / META), 3) for t, v in suma.items()}

    def _resumen(self, respuestas):
        niveles = self.niveles(respuestas)
        return {"niveles": niveles, "total": round(sum(niveles.values()) / len(niveles) * 100), "cuantas": len(respuestas)}

    def sabe(self, yo):
        with self.bd.conexion() as con:
            respuestas = self._respuestas(con, yo)
            pendientes = self._lista(con, yo, "pendientes", "pendiente")
        return {"respuestas": respuestas, "forma": forma_de_hablar(respuestas),
                "pendientes": [p["pregunta"] for p in pendientes], **self._resumen(respuestas)}

    def _anotar(self, con, yo, tema, pregunta, respuesta, clave=None, origen="entrevista"):
        if con.valor("buscar respuestas donde usuario_id = ? mostrar contar()", [yo["id"]]) >= MAX_RESPUESTAS:
            raise ErrorApi(409, "Tu gemela tiene la memoria llena. Borra alguna respuesta antes de seguir.")
        c = {"tema": tema, "pregunta": pregunta, "respuesta": respuesta, "clave": clave, "origen": origen}
        rid = con.ejecutar("insertar en respuestas { usuario_id: ?, contenido: ?, creado_en: ?, cambiado_en: ? } devolver id",
                           [yo["id"], self._cerrar(yo, c, "respuesta"), ahora(), ahora()]).scalar()
        return {"id": rid, **c}

    @staticmethod
    def _texto(valor, maximo, vacio):
        t = re.sub(r"[ \t]+", " ", str(valor or "")).strip()
        if not t:
            raise ErrorApi(400, vacio, "texto")
        if len(t) > maximo:
            raise ErrorApi(400, f"Es muy largo: {maximo} caracteres como mucho.", "texto")
        return t

    def cambiar_respuesta(self, yo, rid, datos):
        texto = self._texto(datos.get("respuesta"), MAX_RESPUESTA, "Escribe la respuesta, o bórrala si ya no vale.")
        with self.bd.conexion("respuestas") as con, con.transaccion():
            r = next((r for r in self._respuestas(con, yo) if r["id"] == rid), None)
            if not r:
                raise ErrorApi(404, "Esa respuesta ya no está.")
            r["respuesta"] = texto
            sobre = self._cerrar(yo, {k: v for k, v in r.items() if k != "id"}, "respuesta")
            con.ejecutar("actualizar respuestas poner contenido = ?, cambiado_en = ? donde id = ? y usuario_id = ?",
                         [sobre, ahora(), rid, yo["id"]])
            return {"respuesta": r, **self._resumen(self._respuestas(con, yo))}

    def borrar_respuesta(self, yo, rid):
        with self.bd.conexion("respuestas") as con, con.transaccion():
            con.ejecutar("borrar de respuestas donde id = ? y usuario_id = ?", [rid, yo["id"]])
            return self._resumen(self._respuestas(con, yo))

    # ================= la entrevista =================

    def _estado(self, con, yo):
        sobre = con.valor("buscar entrevistas donde usuario_id = ? mostrar contenido", [yo["id"]])
        return (sobre and self._abrir(yo, sobre, "entrevista")) or {"n": 0, "actual": None, "saltadas": [], "tema": None}

    def _guardar_estado(self, con, yo, estado):
        con.ejecutar("insertar o actualizar en entrevistas { usuario_id: ?, contenido: ? }",
                     [yo["id"], self._cerrar(yo, estado, "entrevista")])

    def _poner(self, con, yo, estado, actual):
        estado["n"] += 1
        estado["actual"] = actual
        self._guardar_estado(con, yo, estado)
        return {"n": estado["n"], "pregunta": actual["texto"], "tema": actual["tema"], "origen": actual["origen"]}

    def _siguiente(self, con, yo, estado, respuestas):
        """Qué toca: el tema elegido, lo que la gemela no supo contestar o el tema que menos se conoce."""
        anterior = estado["actual"] or {}
        hechas = {r["clave"] for r in respuestas if r.get("clave")}
        libres = [g for g in GUION.values() if g["clave"] not in hechas and g["clave"] != anterior.get("clave")]
        # las saltadas solo vuelven si se piden de ese tema y no queda otra
        nuevas = [g for g in libres if g["clave"] not in estado["saltadas"]]
        if estado["tema"]:
            elegidas = [g for g in nuevas if g["tema"] == estado["tema"]]
            if elegidas:
                return {"clave": elegidas[0]["clave"], "tema": estado["tema"], "texto": elegidas[0]["texto"], "vuelta": 0, "origen": "entrevista"}
            estado["tema"] = None
        if anterior.get("origen") != "pendiente":
            pendientes = self._lista(con, yo, "pendientes", "pendiente")
            if pendientes:
                p = pendientes[0]
                return {"clave": None, "tema": p["tema"], "texto": p["pregunta"], "vuelta": 1, "origen": "pendiente", "pendiente": p["id"]}
        if not nuevas:
            return {"clave": None, "tema": "caracter", "texto": ABIERTA, "vuelta": 1, "origen": "libre"}
        niveles, orden = self.niveles(respuestas), list(TEMAS)
        vistos = {t: sum(k.startswith(t) for k in {*hechas, *estado["saltadas"]}) for t in TEMAS}
        g = min(nuevas, key=lambda g: (g["tema"] == anterior.get("tema"), vistos[g["tema"]], niveles[g["tema"]], orden.index(g["tema"]), int(g["clave"][-1])))
        return {"clave": g["clave"], "tema": g["tema"], "texto": g["texto"], "vuelta": 0, "origen": "entrevista"}

    def entrevista(self, yo):
        with self.bd.conexion("entrevista") as con, con.transaccion():
            estado, respuestas = self._estado(con, yo), self._respuestas(con, yo)
            a = estado["actual"]
            if a:
                toca = {"n": estado["n"], "pregunta": a["texto"], "tema": a["tema"], "origen": a["origen"]}
            else:
                toca = self._poner(con, yo, estado, self._siguiente(con, yo, estado, respuestas))
            return {**toca, "elegido": estado["tema"], **self._resumen(respuestas)}

    def _saltar(self, con, yo, estado):
        a = estado["actual"] or {}
        if a.get("origen") == "pendiente":
            con.ejecutar("borrar de pendientes donde id = ? y usuario_id = ?", [a["pendiente"], yo["id"]])
        elif a.get("clave") and not a.get("vuelta") and a["clave"] not in estado["saltadas"]:
            estado["saltadas"].append(a["clave"])

    def otra(self, yo, datos):
        """Otra pregunta: saltar esta, o cambiar de tema."""
        tema = datos.get("tema")
        if tema and tema not in TEMAS:
            raise ErrorApi(400, "Ese tema no existe.")
        with self.bd.conexion("entrevista") as con, con.transaccion():
            estado, respuestas = self._estado(con, yo), self._respuestas(con, yo)
            if tema is not None:
                # cambiar de tema (o soltarlo, con «») no descarta la pregunta que había: puede volver a salir
                estado["tema"] = tema or None
            else:
                self._saltar(con, yo, estado)
            toca = self._poner(con, yo, estado, self._siguiente(con, yo, estado, respuestas))
            return {**toca, "elegido": estado["tema"], **self._resumen(respuestas)}

    def responder(self, yo, datos, al_evento):
        texto = self._texto(datos.get("texto"), MAX_RESPUESTA, "Escribe o di algo primero.")
        with self.bd.conexion("entrevista") as con, con.transaccion():
            estado = self._estado(con, yo)
            a = estado["actual"]
            if not a or entero(datos.get("n"), "La pregunta") != estado["n"]:
                raise ErrorApi(409, "La entrevista ha seguido en otra ventana. Recarga la página.")
            if PASO.fullmatch(plano(texto)):
                self._saltar(con, yo, estado)
                respuestas = self._respuestas(con, yo)
                return {"guardada": False, **self._poner(con, yo, estado, self._siguiente(con, yo, estado, respuestas)), **self._resumen(respuestas)}
            guardada = self._anotar(con, yo, a["tema"], a["texto"], texto, a["clave"],
                                    a["origen"] if a["origen"] == "pendiente" else "entrevista")
            if a["origen"] == "pendiente":
                con.ejecutar("borrar de pendientes donde id = ? y usuario_id = ?", [a["pendiente"], yo["id"]])
            respuestas = self._respuestas(con, yo)
            resumen = self._resumen(respuestas)
            tirar = a["vuelta"] == 0 and len(raices(texto)) >= 3
            if not tirar:
                return {"guardada": True, "id": guardada["id"], **resumen,
                        **self._poner(con, yo, estado, self._siguiente(con, yo, estado, respuestas))}
        # Lo contado ya está a salvo; la repregunta es un extra que puede fallar sin perder nada.
        al_evento({"tipo": "guardada", "id": guardada["id"], **resumen})
        nueva = None
        try:
            with self.turno.esperar(al_evento):
                nueva = ia.repreguntar(a["texto"], texto)
        except ia.ErrorModelo:
            pass
        with self.bd.conexion("entrevista") as con, con.transaccion():
            estado, respuestas = self._estado(con, yo), self._respuestas(con, yo)
            if estado["n"] != entero(datos["n"]):        # mientras tanto ha pedido otra pregunta
                b = estado["actual"]
                toca = {"n": estado["n"], "pregunta": b["texto"], "tema": b["tema"], "origen": b["origen"]}
            else:
                toca = self._poner(con, yo, estado, {**a, "texto": nueva, "vuelta": 1, "origen": "hilo"} if nueva
                                   else self._siguiente(con, yo, estado, respuestas))
            return {"guardada": True, "id": guardada["id"], **self._resumen(respuestas), **toca}

    # ================= la gemela =================

    def _decir(self, con, yo, rol, texto, extra=None):
        return con.ejecutar("insertar en mensajes { usuario_id: ?, rol: ?, texto: ?, extra: ?, creado_en: ? } devolver id",
                            [yo["id"], rol, self._cerrar(yo, texto, "mensaje"), self._cerrar(yo, extra or {}, "extra"), ahora()]).scalar()

    def _mensajes(self, con, yo):
        filas = con.consultar("buscar mensajes donde usuario_id = ? ordenar id mostrar id, rol, texto, extra", [yo["id"]])
        return [{"id": f["id"], "rol": f["rol"], "texto": self._abrir(yo, f["texto"], "mensaje") or "",
                 "extra": self._abrir(yo, f["extra"], "extra") or {}} for f in filas]

    def charla(self, yo):
        with self.bd.conexion() as con:
            return {"mensajes": self._mensajes(con, yo)[-200:]}

    def olvidar_charla(self, yo):
        with self.bd.conexion() as con:
            con.ejecutar("borrar de mensajes donde usuario_id = ?", [yo["id"]])
        return {"ok": True}

    @staticmethod
    def _de_memoria(liso, nombre, sabe):
        """Lo que no necesita modelo: saludar, despedirse y dejar claro qué es."""
        if MAQUINA.search(liso):
            return "Soy tu gemela digital: hablo con lo que me has contado y con tus palabras, pero no soy tú."
        if SALUDO.fullmatch(liso):
            return f"¡Hola! Soy {nombre}, o casi. Pregúntame lo que quieras." if sabe else \
                "¡Hola! Todavía no sé nada de ti. Haz primero un rato de entrevista y luego hablamos."
        if GRACIAS.fullmatch(liso):
            return "De nada."
        if ADIOS.fullmatch(liso):
            return "¡Hasta luego!"
        return None

    def hablar(self, yo, datos, al_evento):
        texto = self._texto(datos.get("texto"), MAX_PREGUNTA, "Pregúntale algo primero.")
        nombre = yo["nombre"].split(" ")[0]
        with self.bd.conexion("gemela") as con, con.transaccion():
            respuestas, antes = self._respuestas(con, yo), self._mensajes(con, yo)[-VENTANA:]
            self._decir(con, yo, "persona", texto)
        previa = next((m["texto"] for m in reversed(antes) if m["rol"] == "persona"), None)
        dicho = self._de_memoria(plano(texto), nombre, respuestas)
        fuentes, sabe = [], True
        if dicho:
            al_evento({"tipo": "texto", "texto": dicho})
        else:
            fuentes = buscar(respuestas, texto, previa=previa)
            if fuentes:
                f = forma_de_hablar(respuestas)
                forma = f" ({', '.join(f['rasgos'])}{'; sueles decir ' + ', '.join('«' + e + '»' for e in f['expresiones'][:3]) if f['expresiones'] else ''})" if f["rasgos"] else ""
                charla = [{"role": "user" if m["rol"] == "persona" else "assistant", "content": m["texto"][:300]}
                          for m in antes if not m["extra"].get("nolose")]
                # una pregunta sin su respuesta (o al revés) despista al modelo
                charla = [m for i, m in enumerate(charla) if (charla[i + 1:i + 2] or [{}])[0].get("role") == "assistant" and m["role"] == "user"
                          or i and charla[i - 1]["role"] == "user" and m["role"] == "assistant"][-2:]
                with self.turno.esperar(al_evento):
                    dicho = ia.contestar(nombre, forma, fuentes, charla, texto, lambda t: al_evento({"tipo": "texto", "texto": t}))
            if not dicho:
                sabe, fuentes = False, []
                dicho = "Eso no me lo has contado todavía. Lo apunto para que te lo pregunte el entrevistador."
                al_evento({"tipo": "texto", "texto": dicho})
        extra = {"fuentes": [{"id": f["id"], "pregunta": f["pregunta"], "tema": f["tema"]} for f in fuentes[:3]]}
        if not sabe:
            extra["nolose"] = True
        with self.bd.conexion("gemela") as con, con.transaccion():
            if not sabe:
                self._pendiente(con, yo, texto)
            mid = self._decir(con, yo, "gemela", dicho, extra)
        return {"id": mid, **extra}

    def _pendiente(self, con, yo, pregunta):
        if not raices(pregunta):
            return
        ya = self._lista(con, yo, "pendientes", "pendiente")
        if len(ya) >= MAX_PENDIENTES or any(set(raices(p["pregunta"])) == set(raices(pregunta)) for p in ya):
            return
        limpia = pregunta[0].upper() + pregunta[1:]
        con.ejecutar("insertar en pendientes { usuario_id: ?, contenido: ? }",
                     [yo["id"], self._cerrar(yo, {"pregunta": limpia, "tema": tema_de(pregunta)}, "pendiente")])

    def corregir(self, yo, datos):
        """«Yo no diría eso»: lo que habría dicho la persona pasa a mandar sobre lo que dijo su gemela."""
        mid = entero(datos.get("mensaje"), "El mensaje")
        texto = self._texto(datos.get("texto"), MAX_RESPUESTA, "Escribe qué habrías dicho tú.")
        with self.bd.conexion("gemela") as con, con.transaccion():
            mensajes = self._mensajes(con, yo)
            i = next((i for i, m in enumerate(mensajes) if m["id"] == mid and m["rol"] == "gemela"), None)
            if not i:
                raise ErrorApi(404, "Ese mensaje ya no está.")
            pregunta = mensajes[i - 1]["texto"]
            fuentes = mensajes[i]["extra"].get("fuentes") or []
            r = self._anotar(con, yo, fuentes[0]["tema"] if fuentes else tema_de(pregunta), pregunta, texto, None, "correccion")
            for p in self._lista(con, yo, "pendientes", "pendiente"):
                if set(raices(p["pregunta"])) == set(raices(pregunta)):
                    con.ejecutar("borrar de pendientes donde id = ? y usuario_id = ?", [p["id"], yo["id"]])
            # lo que se ve en la charla es ya lo corregido, para que la gemela no se copie a sí misma
            con.ejecutar("actualizar mensajes poner texto = ?, extra = ? donde id = ? y usuario_id = ?",
                         [self._cerrar(yo, texto, "mensaje"),
                          self._cerrar(yo, {"fuentes": [{"id": r["id"], "pregunta": pregunta, "tema": r["tema"]}], "corregida": True}, "extra"),
                          mid, yo["id"]])
            return {"texto": texto, "tema": r["tema"], **self._resumen(self._respuestas(con, yo))}

    # ================= lo demás =================

    def precalentar(self):
        """Al abrir la página, que el modelo vaya leyendo sus instrucciones (como mucho una vez cada 4 minutos)."""
        if self.limite_calentar.permitir("todos"):
            def calentar():
                try:
                    with self.turno.esperar():
                        ia.precalentar()
                except ia.ErrorModelo:
                    pass
            threading.Thread(target=calentar, daemon=True).start()
        return {"ok": True}

    def exportar(self, yo):
        with self.bd.conexion() as con:
            fotos = self._fotos(con, yo)
            return {"nombre": yo["nombre"], "correo": yo["correo"],
                    "gente": [{"nombre": p["nombre"], "relacion": p["relacion"], "miniaturas": [f["miniatura"] for f in fotos.get(p["id"], [])]}
                              for p in self._personas(con, yo)],
                    "respuestas": [{"tema": TEMAS[r["tema"]], "pregunta": r["pregunta"], "respuesta": r["respuesta"]} for r in self._respuestas(con, yo)],
                    "sin_contestar": [p["pregunta"] for p in self._lista(con, yo, "pendientes", "pendiente")],
                    "charla": [{"quien": m["rol"], "texto": m["texto"]} for m in self._mensajes(con, yo)]}
