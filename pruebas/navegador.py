"""Recorrido en el navegador con el Ollama de mentira.

    python pruebas/navegador.py <carpeta de capturas> [carpeta con una subcarpeta de fotos por persona]"""

import subprocess
import sys
import tempfile
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

RAIZ = Path(__file__).resolve().parent.parent
CAPTURAS = Path(sys.argv[1])
FOTOS = Path(sys.argv[2]) if len(sys.argv) > 2 else None
CAPTURAS.mkdir(parents=True, exist_ok=True)
entorno = {"PATH": "/usr/bin:/bin", "GEMELA_OLLAMA": "http://127.0.0.1:9921", "GEMELA_VOZ": "http://127.0.0.1:9", "GEMELA_OIDO": "http://127.0.0.1:9", "GEMELA_ITERACIONES": "1000", "GEMELA_SILENCIO": "1"}
datos = tempfile.TemporaryDirectory()
procesos = [subprocess.Popen(["/usr/bin/python3", str(RAIZ / "pruebas/ollama_falso.py"), "9921"]),
            subprocess.Popen(["/usr/bin/python3", str(RAIZ / "servidor.py"), "--puerto", "9920", "--datos", datos.name, "--sin-copias"], env=entorno)]
time.sleep(1.5)
errores = []


def foto(p, nombre):
    p.screenshot(path=str(CAPTURAS / f"{nombre}.png"))


try:
    with sync_playwright() as pw:
        nav = pw.chromium.launch(args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        p = nav.new_page(viewport={"width": 1280, "height": 800})
        p.set_default_timeout(15000)
        p.on("pageerror", lambda e: errores.append(str(e)))
        p.on("console", lambda m: errores.append(m.text) if m.type in ("error", "warning") and "503" not in m.text and "GPU stall" not in m.text else None)
        p.goto("http://127.0.0.1:9920/")
        p.wait_for_selector("#form-entrar h1")
        p.wait_for_timeout(9000)
        foto(p, "1-entrar")
        p.click("[data-form=registro]")
        p.fill("#form-registro [name=nombre]", "Lucía")
        p.fill("#form-registro [name=correo]", "lucia@ejemplo.com")
        p.fill("#form-registro [name=contrasena]", "secreta123")
        p.click("#form-registro [type=submit]")
        p.check("#rescate-guardada")
        p.click("#rescate-listo")
        p.wait_for_selector("#pregunta:not(:empty)")
        p.wait_for_timeout(2500)
        foto(p, "2-primera-pregunta")

        def contestar(t, captura=None):
            antes = p.inner_text("#pregunta")
            p.fill("#respuesta", t)
            p.press("#respuesta", "Enter")
            if captura:
                p.wait_for_selector(".palabra")
                p.wait_for_timeout(450)
                foto(p, captura)
            p.wait_for_function("a => { const t = document.querySelector('#pregunta').innerText; return t !== a && !t.startsWith('Mmm') }", arg=antes)
            p.wait_for_function("!document.querySelector('#form-respuesta [type=submit]').disabled")
        contestar("Que soy la que llega tarde pero trae el postre, y que me río de mí misma antes que nadie.", "3-palabras")
        p.click("[data-tema=gustos]")
        p.wait_for_timeout(300)
        p.click("#otra")
        p.wait_for_timeout(300)
        contestar("Las lentejas de mi padre, con chorizo y un chorrito de vinagre.")
        assert "lentejas" in p.inner_text("#pregunta")
        for tema, t in (("gente", "A mi hermana Marta. Me coge el teléfono hasta de madrugada."), ("raices", "Soy de Cuenca, una ciudad colgada en una roca."),
                        ("trabajo", "Soy enfermera en urgencias y me toca mantener la calma cuando nadie la tiene."), ("dia", "Café, bici y al hospital.")):
            p.click(f"[data-tema={tema}]")
            p.wait_for_timeout(250)
            contestar(t)
        p.wait_for_timeout(2500)
        foto(p, "4-entrevista")
        p.click("[data-ir=hablar]")
        p.wait_for_selector(".vacio-hilo")

        def preguntar(t):
            p.fill("#mensaje", t)
            p.press("#mensaje", "Enter")
            p.wait_for_selector(".suyo:last-child .bajo-dicho")
        preguntar("¿Cómo se llama tu hermana?")
        assert p.inner_text(".suyo:last-child .dicho") == "Mi hermana se llama Marta."
        preguntar("¿Te gusta el jazz?")
        p.click(".suyo:last-child .enlace")
        p.wait_for_timeout(300)
        foto(p, "5-hablar")
        p.fill(".corregir textarea", "El jazz me duerme.")
        p.click(".corregir [type=submit]")
        p.wait_for_selector(".suyo:last-child:has-text('Corregido por ti')")
        p.click("#abrir-sabe")
        p.wait_for_timeout(500)
        assert p.locator(".dato").count() == 7, p.locator(".dato").count()
        foto(p, "6-sabe")
        p.click("#hoja-sabe [data-cerrar]")
        p.click("[data-ir=gente]")
        p.wait_for_timeout(500)
        if FOTOS:
            nombres = [d for d in sorted(FOTOS.iterdir()) if d.is_dir()]
            for i, d in enumerate(nombres):
                p.click("#nueva-persona")
                p.fill("#form-persona [name=nombre]", d.name.split("_")[0])
                p.fill("#form-persona [name=relacion]", ("mi hermana", "del trabajo", "mi vecino")[i % 3])
                p.check("#form-persona [name=permiso]")
                p.click("#form-persona [type=submit]")
                fotos = sorted(d.iterdir())
                p.set_input_files(f"#personas li:nth-child({i + 1}) input", [str(f) for f in fotos[4:9]])
                p.wait_for_function("n => /^[3-9] fotos/.test(document.querySelector(`#personas li:nth-child(${n}) small`).textContent)", arg=i + 1, timeout=40000)
            p.click("#entrenar")
            p.wait_for_selector("#curva svg")
            p.wait_for_timeout(1500)
            foto(p, "7-gente")
            p.set_input_files("#foto-quien", str(sorted(nombres[0].iterdir())[0]))
            p.wait_for_selector(".marco div.si")
            assert f"Es {nombres[0].name.split('_')[0]}" in p.inner_text("#dice"), p.inner_text("#dice")
            p.evaluate("document.querySelector('#v-gente').scrollTop = 0")
            foto(p, "8-quien-es")
        p.set_viewport_size({"width": 390, "height": 844})
        for v in ("gente", "hablar", "entrevista"):
            p.click(f"[data-ir={v}]")
            p.wait_for_timeout(1500)
            foto(p, f"9-movil-{v}")
            assert p.evaluate("document.documentElement.scrollWidth <= innerWidth"), v
        nav.close()
    print("ERRORES:", errores if errores else "ninguno")
finally:
    for x in procesos:
        x.terminate()
        x.wait()
    datos.cleanup()
