"""Un Ollama de mentira para probar sin gastar el servidor."""

import json
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def contesta(mensajes):
    ultimo = mensajes[-1]["content"].lower()
    if "entrevistador" in mensajes[0]["content"]:
        if "lentejas" in ultimo:
            return "¿Cuándo fue la última vez que comiste esas lentejas?"
        if "usted" in ultimo:
            return "¿Y usted qué opina de Cuenca?"
        return "Qué interesante, gracias por contármelo."          # no es una pregunta: no vale
    if "hermana" in ultimo:
        return "Mi hermana se llama Marta. Trabaja de psicóloga en Albacete desde 2014."    # lo segundo se lo inventa
    if "lentejas" in ultimo:
        return "Me chiflan los macarrones gratinados con trufa."   # todo inventado
    if "invierno" in ultimo:
        return "NO LO SÉ"
    return next(m["content"] for m in reversed(mensajes) if m["role"] == "assistant")


class Falso(BaseHTTPRequestHandler):
    pausa = 0.0

    def log_message(self, *a):
        pass

    def do_POST(self):
        pet = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        crudo = contesta(pet["messages"])
        self.send_response(200)
        self.end_headers()
        try:
            for i in range(0, len(crudo), 5):
                self.wfile.write(json.dumps({"message": {"content": crudo[i:i + 5]}}).encode() + b"\n")
                self.wfile.flush()
                time.sleep(self.pausa)
            self.wfile.write(json.dumps({"message": {"content": ""}, "done": True}).encode() + b"\n")
        except OSError:
            pass


def arrancar(puerto=0, pausa=0.0):
    return ThreadingHTTPServer(("127.0.0.1", puerto), type("F", (Falso,), {"pausa": pausa}))


if __name__ == "__main__":
    arrancar(int(sys.argv[1]), 0.02).serve_forever()
