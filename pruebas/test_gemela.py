import io
import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

os.environ["GEMELA_ITERACIONES"] = "1000"
os.environ["GEMELA_SILENCIO"] = "1"

import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

from api import ia, vision  # noqa: E402
from api.busqueda import buscar, forma_de_hablar  # noqa: E402
from api.preguntas import GUION, TEMAS  # noqa: E402
from pruebas import ollama_falso  # noqa: E402
from servidor import crear_servidor  # noqa: E402


def r(i, clave, respuesta, origen="entrevista"):
    g = GUION[clave]
    return {"id": i, "tema": g["tema"], "pregunta": g["texto"], "respuesta": respuesta, "clave": clave, "origen": origen}


CONTADO = [r(1, "caracter0", "Que llego tarde pero traigo el postre."), r(2, "gustos1", "Las lentejas de mi padre, con chorizo."),
           r(3, "raices0", "Soy de Cuenca, una ciudad colgada en una roca."), r(4, "gente0", "A mi hermana Marta, siempre."),
           r(5, "trabajo0", "Soy enfermera en urgencias.")]


class Buscar(unittest.TestCase):
    def test_encuentra_lo_que_toca(self):
        for pregunta, espera in [("¿Dónde naciste?", 3), ("¿En qué trabajas?", 5), ("¿Tienes hermanos?", 4), ("¿Cuál es tu plato favorito?", 2),
                                 ("¿Cómo eres?", 1), ("¿A qué te dedicas?", 5), ("¿De dónde eres?", 3)]:
            with self.subTest(pregunta):
                self.assertEqual([x["id"] for x in buscar(CONTADO, pregunta)][:1], [espera])

    def test_no_sabe_lo_que_no_le_han_contado(self):
        for pregunta in ("¿Te gusta el jazz?", "¿Cuántos años tienes?", "¿Has estado en Japón?", "¿Tienes coche?"):
            with self.subTest(pregunta):
                self.assertEqual(buscar(CONTADO, pregunta), [])

    def test_hereda_el_tema(self):
        self.assertEqual(buscar(CONTADO, "¿Y por qué?", previa="¿En qué trabajas?")[0]["id"], 5)

    def test_forma(self):
        f = forma_de_hablar([{"respuesta": "La verdad es que me gusta, la verdad. A ver, tampoco tanto, pero sí que me gusta mucho estar en casa con la manta y el gato."}])
        self.assertIn("la verdad", f["expresiones"])

    def test_guion(self):
        self.assertEqual(len(GUION), 64)
        self.assertEqual({g["tema"] for g in GUION.values()}, set(TEMAS))


class Vision(unittest.TestCase):
    def test_entrenar_y_reconocer(self):
        azar = np.random.default_rng(1)
        norma = lambda v: v / np.linalg.norm(v, axis=-1, keepdims=True)  # noqa: E731
        centros = norma(azar.normal(size=(4, 128)))
        toma = lambda c, n=8: norma(c + azar.normal(0, .06, (n, 128)))  # noqa: E731
        fotos = [[toma(c) for _ in range(5)] for c in centros[:3]]
        pasos = []
        m = vision.entrenar(fotos, pasos.append)
        self.assertEqual(m["aciertos"], m["prueba"])
        self.assertLess(pasos[-1]["error"], pasos[0]["error"])
        for i in range(3):
            self.assertEqual(vision.reconocer(toma(centros[i], 1)[0], m["pesos"], fotos)[0], i)
        self.assertIsNone(vision.reconocer(toma(centros[3], 1)[0], m["pesos"], fotos)[0])

    def test_enderezar(self):
        foto = Image.new("RGB", (400, 400))
        p = vision.PLANTILLA * 2 + 50
        x, y = p[0]
        foto.paste((255, 0, 0), (int(x) - 5, int(y) - 5, int(x) + 5, int(y) + 5))
        rojo = np.asarray(vision.enderezar(foto, p))[:, :, 0].astype(float)
        fila, col = np.average(np.indices(rojo.shape).reshape(2, -1), axis=1, weights=rojo.ravel())
        self.assertAlmostEqual(col, 38.3, delta=1)
        self.assertAlmostEqual(fila, 51.7, delta=1)

    def test_archivo_roto(self):
        for malo in (b"", b"hola", b"\xff\xd8\xff"):
            with self.assertRaises(vision.FotoIlegible):
                vision.abrir(malo)


class Web(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.falso = ollama_falso.arrancar()
        ia.OLLAMA = f"http://127.0.0.1:{cls.falso.server_port}"
        cls.dir = tempfile.TemporaryDirectory()
        cls.srv, cls.app, cls.bd = crear_servidor(cls.dir.name, puerto=0)
        for s in (cls.falso, cls.srv):
            threading.Thread(target=s.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        for s in (cls.falso, cls.srv):
            s.shutdown()
            s.server_close()
        cls.bd.cerrar()
        cls.dir.cleanup()

    def pedir(self, metodo, ruta, datos=None, cookie=None, cabecera=True):
        crudo = datos if isinstance(datos, bytes) else json.dumps(datos).encode() if datos is not None else None
        p = urllib.request.Request(f"http://127.0.0.1:{self.srv.server_port}{ruta}", crudo, method=metodo,
                                   headers={**({"X-Gemela": "1"} if cabecera else {}), **({"Cookie": cookie} if cookie else {})})
        try:
            with urllib.request.urlopen(p) as x:
                t, estado, galleta = x.read().decode(), x.status, x.headers.get("Set-Cookie")
        except urllib.error.HTTPError as e:
            t, estado, galleta = e.read().decode(), e.code, None
        filas = [json.loads(f) for f in t.splitlines() if f] if "\n{" in t or '"tipo"' in t[:4000] and t.endswith("\n") else json.loads(t)
        return estado, filas, galleta

    def cuenta(self, correo):
        self.app.limite_registro.maximo = 100
        e, d, g = self.pedir("POST", "/api/registro", {"nombre": "Lucía Ramos", "correo": correo, "contrasena": "secreta123"})
        self.assertEqual(e, 200, d)
        return g.split(";")[0], d["rescate"]

    def contestar(self, c, texto):
        toca = self.pedir("GET", "/api/entrevista", cookie=c)[1]
        return toca, self.pedir("POST", "/api/entrevista/responder", {"n": toca["n"], "texto": texto}, c)[1][-1]

    def pregunta(self, c, texto):
        ev = self.pedir("POST", "/api/charla", {"texto": texto}, c)[1]
        return "".join(x.get("texto", "") for x in ev), ev[-1]

    def test_todo_el_camino(self):
        c, _ = self.cuenta("lucia@ejemplo.com")
        self.assertIn("Todavía no sé nada", self.pregunta(c, "hola")[0])
        # elegir tema y contestar: tira del hilo
        toca = self.pedir("POST", "/api/entrevista/otra", {"tema": "gustos"}, c)[1]
        self.assertEqual((toca["tema"], toca["elegido"]), ("gustos", "gustos"))
        toca = self.pedir("POST", "/api/entrevista/otra", {}, c)[1]
        self.assertIn("comida", toca["pregunta"])
        toca, fin = self.contestar(c, "Las lentejas de mi padre, con chorizo y vinagre. En su cocina.")
        self.assertEqual((fin["origen"], fin["pregunta"]), ("hilo", "¿Cuándo fue la última vez que comiste esas lentejas?"))
        self.assertGreater(fin["niveles"]["gustos"], 0)
        # «no sé» salta sin guardar
        _, fin = self.contestar(c, "no lo sé")
        self.assertFalse(fin["guardada"])
        self.assertEqual(fin["cuantas"], 1)
        # el número de la pregunta evita guardar una respuesta en la pregunta de al lado
        self.assertIn("otra ventana", self.pedir("POST", "/api/entrevista/responder", {"n": 1, "texto": "hola"}, c)[1][-1]["error"])
        # repregunta que no vale (usted / no es pregunta): sigue el guion
        self.pedir("POST", "/api/entrevista/otra", {"tema": "gente"}, c)
        _, fin = self.contestar(c, "A mi hermana Marta, usted sabe, me coge el teléfono de madrugada.")
        self.assertEqual(fin["origen"], "entrevista")
        # la gemela: lo inventado no se dice
        dicho, fin = self.pregunta(c, "¿Cómo se llama tu hermana?")
        self.assertEqual(dicho, "Mi hermana se llama Marta.")
        self.assertEqual(fin["fuentes"][0]["tema"], "gente")
        # si todo es inventado, sus palabras tal cual
        self.assertIn("Las lentejas de mi padre", self.pregunta(c, "¿Qué tal las lentejas?")[0])
        # lo que no sabe se apunta y lo pregunta el entrevistador
        dicho, fin = self.pregunta(c, "¿te gusta el jazz?")
        self.assertTrue(fin["nolose"])
        self.pregunta(c, "¿Te gusta el jazz?")
        self.assertEqual(self.pedir("GET", "/api/sabe", cookie=c)[1]["pendientes"], ["¿te gusta el jazz?"])
        self.pedir("POST", "/api/entrevista/otra", {"tema": "ideas"}, c)
        for _ in range(9):
            toca = self.pedir("POST", "/api/entrevista/otra", {}, c)[1]
            if toca["origen"] == "pendiente":
                break
        self.assertEqual(toca["pregunta"], "¿te gusta el jazz?")
        self.contestar(c, "El jazz me duerme, qué quieres que te diga.")
        self.assertIn("jazz me duerme", self.pregunta(c, "¿Te gusta el jazz?")[0])
        self.assertEqual(self.pedir("GET", "/api/sabe", cookie=c)[1]["pendientes"], [])
        # corregir manda
        _, fin = self.pregunta(c, "¿Tienes coche?")
        e, d, _ = self.pedir("POST", "/api/charla/corregir", {"mensaje": fin["id"], "texto": "Un Panda rojo del año de la polca."}, c)
        self.assertEqual(e, 200, d)
        self.assertIn("Panda rojo", self.pregunta(c, "¿Tienes coche?")[0])
        self.assertEqual(self.pedir("GET", "/api/sabe", cookie=c)[1]["pendientes"], [])
        # cambiar y olvidar
        datos = self.pedir("GET", "/api/sabe", cookie=c)[1]["respuestas"]
        i = datos[0]["id"]
        self.assertEqual(self.pedir("PUT", f"/api/respuestas/{i}", {"respuesta": "Las croquetas."}, c)[1]["respuesta"]["respuesta"], "Las croquetas.")
        self.assertEqual(self.pedir("DELETE", f"/api/respuestas/{i}", {}, c)[1]["cuantas"], len(datos) - 1)
        self.assertIn("El jazz me duerme", json.dumps(self.pedir("GET", "/api/exportar", cookie=c)[1], ensure_ascii=False))

    def test_cada_cual_lo_suyo(self):
        a, rescate = self.cuenta("ana@ejemplo.com")
        b, _ = self.cuenta("berta@ejemplo.com")
        self.contestar(a, "secretísimo pastel de zanahoria")
        i = self.pedir("GET", "/api/sabe", cookie=a)[1]["respuestas"][0]["id"]
        self.assertEqual(self.pedir("PUT", f"/api/respuestas/{i}", {"respuesta": "x"}, b)[0], 404)
        self.pedir("DELETE", f"/api/respuestas/{i}", {}, b)
        self.assertEqual(len(self.pedir("GET", "/api/sabe", cookie=a)[1]["respuestas"]), 1)
        p = self.pedir("POST", "/api/personas", {"nombre": "Marta", "permiso": True}, a)[1]["id"]
        self.assertEqual(self.pedir("POST", f"/api/personas/{p}/fotos", b"x", b)[0], 404)
        self.pedir("DELETE", f"/api/personas/{p}", {}, b)
        self.assertEqual(len(self.pedir("GET", "/api/personas", cookie=a)[1]["personas"]), 1)
        self.assertEqual(self.pedir("GET", "/api/personas", cookie=b)[1]["personas"], [])
        # en el disco no hay nada legible
        for f in os.listdir(self.dir.name):
            ruta = os.path.join(self.dir.name, f)
            if os.path.isfile(ruta):
                with open(ruta, "rb") as x:
                    self.assertNotIn(b"zanahoria", x.read())
        self.assertEqual(self.pedir("POST", "/api/recuperar", {"correo": "ana@ejemplo.com", "rescate": rescate, "nueva": "otraclave9"})[0], 200)
        self.assertEqual(self.pedir("GET", "/api/sabe", cookie=a)[0], 401)
        self.assertEqual(self.pedir("DELETE", "/api/yo", {"contrasena": "secreta123"}, b)[0], 200)

    def test_caras(self):
        c, _ = self.cuenta("caras@ejemplo.com")
        self.assertEqual(self.pedir("POST", "/api/personas", {"nombre": "Marta"}, c)[1]["campo"], "permiso")
        p = [self.pedir("POST", "/api/personas", {"nombre": n, "relacion": "mi hermana", "permiso": True}, c)[1]["id"] for n in ("Marta", "Leo", "Eva")]
        self.assertEqual(self.pedir("POST", "/api/personas", {"nombre": "marta", "permiso": True}, c)[0], 409)
        lata = io.BytesIO()
        Image.new("RGB", (300, 300), (90, 120, 160)).save(lata, "JPEG")
        self.assertEqual(self.pedir("POST", f"/api/personas/{p[0]}/fotos", b"no soy una foto", c)[0], 400)
        self.assertEqual(self.pedir("POST", f"/api/personas/{p[0]}/fotos", lata.getvalue(), c)[0], 422)      # sin cara
        self.assertEqual(self.pedir("POST", "/api/quien", lata.getvalue(), c)[0], 409)                      # sin entrenar
        self.assertIn("dos personas", self.pedir("POST", "/api/caras/entrenar", {}, c)[1][-1]["error"])
        # caras de mentira: se cambia lo que ve por vectores conocidos
        azar = np.random.default_rng(3)
        centros = {x: azar.normal(size=128) for x in p}
        quien = [None]
        una = {"caja": np.array([10., 10., 200., 200.]), "puntos": vision.PLANTILLA * 2, "seguridad": .9}

        def medir(lista):
            v = quien[0] + azar.normal(0, .3, (len(lista), 128))
            return v / np.linalg.norm(v, axis=1, keepdims=True)
        antes = vision.encontrar, vision.medir
        vision.encontrar, vision.medir = lambda foto: [una], medir
        try:
            for x in p[:2]:
                quien[0] = centros[x]
                for _ in range(4):
                    e, d, _ = self.pedir("POST", f"/api/personas/{x}/fotos", lata.getvalue(), c)
                    self.assertEqual(e, 200, d)
            ev = self.pedir("POST", "/api/caras/entrenar", {}, c)[1]
            self.assertEqual(sum(x["tipo"] == "vuelta" for x in ev), 40)
            self.assertEqual((ev[-1]["modelo"]["aciertos"], ev[-1]["modelo"]["al_dia"]), (2, True))
            quien[0] = centros[p[0]]
            self.assertEqual(self.pedir("POST", "/api/quien", lata.getvalue(), c)[1]["dice"], "Es Marta, mi hermana.")
            self.contestar(c, "A mi hermana Marta la llamo cada noche.")
            self.assertIn("la llamo cada noche", self.pedir("POST", "/api/quien", lata.getvalue(), c)[1]["dice"])
            quien[0] = centros[p[2]]
            d = self.pedir("POST", "/api/quien", lata.getvalue(), c)[1]
            self.assertEqual((d["dice"], d["caras"][0]["persona"]), ("A esta persona no la conozco.", None))
            # borrar a alguien se lleva también el modelo que la contenía
            self.assertIsNone(self.pedir("DELETE", f"/api/personas/{p[0]}", {}, c)[1]["modelo"])
        finally:
            vision.encontrar, vision.medir = antes

    def test_sin_modelo(self):
        c, _ = self.cuenta("sola@ejemplo.com")
        self.pedir("POST", "/api/entrevista/otra", {"tema": "trabajo"}, c)
        antes, ia.OLLAMA = ia.OLLAMA, "http://127.0.0.1:9"
        try:
            _, fin = self.contestar(c, "Soy enfermera en urgencias. Me toca mantener la calma.")
            self.assertEqual((fin["guardada"], fin["origen"]), (True, "entrevista"))
            self.assertIn("Soy enfermera en urgencias", self.pregunta(c, "¿En qué trabajas?")[0])
        finally:
            ia.OLLAMA = antes

    def test_no_lo_se_por_error(self):
        """El modelo pequeño dice a veces que no lo sabe con la respuesta delante."""
        f = [{**r(1, "gustos1", "Mi comida favorita es la lasaña de mi abuela."), "clave": "", "pregunta": "Cuéntame más."}]
        antes, dicho = ia._trozos, []
        ia._trozos = lambda *a, **k: (t for t in ("NO LO ", "SÉ"))
        try:
            self.assertIn("lasaña", ia.contestar("Ana", "", f, [], "¿Cuál es tu comida favorita?", dicho.append))
            for q in ("¿Te gusta el jazz?", "¿Dónde nació tu abuela?", "¿Cómo se llama tu abuela?", "¿Tu abuela tenía coche?"):
                self.assertEqual(ia.contestar("Ana", "", f, [], q, dicho.append), "", q)
        finally:
            ia._trozos = antes
        self.assertEqual(len(dicho), 1)

    def test_apoyo(self):
        sabidas, literal = {"herman", "mart", "llam"}, {"mi", "hermana", "marta", "llamas"}
        self.assertTrue(ia._apoyada("Mi hermana se llama Marta.", sabidas, literal))
        for mala in ("Mi hermana mayor se llama Marta.", "Mi hermana Marta y Pedro.", "Llamo a Marta 3 veces."):
            self.assertFalse(ia._apoyada(mala, sabidas, literal), mala)

    def test_cuerpo_sin_leer(self):
        """Lo que sobra de una petición rechazada no puede colarse como la siguiente en la misma conexión."""
        import socket
        colada = b"GET /api/estado HTTP/1.1\r\nHost: x\r\n\r\n"
        for metodo, ruta, cab in (("POST", "/api/quien", b"X-Gemela: 1\r\n"), ("POST", "/api/oir", b""), ("GET", "/", b""), ("GET", "/api/yo", b"")):
            with socket.create_connection(("127.0.0.1", self.srv.server_port), 5) as s:
                s.sendall(f"{metodo} {ruta} HTTP/1.1\r\nHost: x\r\nContent-Length: {len(colada)}\r\n".encode() + cab + b"\r\n" + colada
                          + b"GET /noexiste HTTP/1.1\r\nHost: x\r\nConnection: close\r\n\r\n")
                todo = b""
                while trozo := s.recv(65536):
                    todo += trozo
            self.assertEqual(todo.count(b"HTTP/1.1 "), 2, ruta)
            self.assertNotIn(b'"registro": true}', todo.split(b"HTTP/1.1 ")[2])
            self.assertIn(b"404", todo.split(b"HTTP/1.1 ")[2][:4])
        self.assertEqual(self.pedir("POST", "/api/quien", b"0" * 9_000_000)[0], 401)
        self.assertEqual(self.pedir("POST", "/api/charla", b"0" * 1_000_000)[0], 413)

    def test_puertas(self):
        self.assertEqual(self.pedir("GET", "/api/sabe")[0], 401)
        self.assertEqual(self.pedir("POST", "/api/entrar", {}, cabecera=False)[0], 403)
        c, _ = self.cuenta("puertas@ejemplo.com")
        self.assertEqual(self.pedir("POST", "/api/entrevista/otra", {"tema": "nada"}, c)[0], 400)
        for ruta in ("/../servidor.py", "/%2e%2e/servidor.py", "/datos/gemela.base"):
            p = urllib.request.Request(f"http://127.0.0.1:{self.srv.server_port}{ruta}")
            with self.assertRaises(urllib.error.HTTPError) as e:
                urllib.request.urlopen(p)
            self.assertEqual(e.exception.code, 404)
            e.exception.close()


if __name__ == "__main__":
    unittest.main()
