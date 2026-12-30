"""Esculpe el busto y lo reparte en puntos: web/modelo/busto.bin. Solo hace falta si se cambia la forma.

    python3 herramientas/busto.py [vista.png]

La forma es una función de distancia (volúmenes redondos que se funden). Se lanzan puntos cerca de la
superficie, se posan en ella y se anota a qué tema pertenece cada uno. 10 bytes por punto:
x, y, z (int16, /8192) · nx, ny, nz (int8, /127) · tema (uint8).
"""

import sys
from pathlib import Path

import numpy as np

CUANTOS = 26000
TEMAS = ["caracter", "gustos", "raices", "gente", "trabajo", "dia", "ideas", "suenos"]


def elipsoide(p, c, r):
    q = (p - c) / r
    k0 = np.linalg.norm(q, axis=1)
    k1 = np.linalg.norm(q / r, axis=1)
    return k0 * (k0 - 1) / np.maximum(k1, 1e-6)


def capsula(p, a, b, ra, rb):
    a, b = np.array(a, float), np.array(b, float)
    t = np.clip(((p - a) @ (b - a)) / ((b - a) @ (b - a)), 0, 1)
    return np.linalg.norm(p - a - t[:, None] * (b - a), axis=1) - (ra + (rb - ra) * t)


def une(a, b, k):
    h = np.clip(.5 + .5 * (b - a) / k, 0, 1)
    return b + (a - b) * h - k * h * (1 - h)


def quita(a, b, k):
    return -une(-a, b, k)


def forma(p):
    s = p * [1, 1, 1]
    s = np.column_stack([np.abs(p[:, 0]), p[:, 1], p[:, 2]])          # la cara es simétrica
    E = lambda c, r: elipsoide(s, np.array(c), np.array(r))           # noqa: E731
    d = E([0, .33, -.10], [.70, .74, .86])                            # cráneo
    d = une(d, E([0, -.08, .16], [.55, .66, .60]), .22)               # cara
    d = une(d, E([0, -.56, .36], [.27, .23, .29]), .24)               # mandíbula
    d = une(d, E([0, -.70, .58], [.14, .11, .11]), .16)               # barbilla
    d = une(d, E([.36, -.10, .46], [.17, .13, .17]), .20)             # pómulos
    d = une(d, E([.20, .235, .665], [.20, .055, .08]), .11)           # cejas
    d = quita(d, E([.245, .075, .80], [.155, .095, .13]), .10)        # cuencas
    d = une(d, E([.245, .065, .615], [.115, .082, .095]), .025)       # ojos cerrados
    d = une(d, capsula(s, [0, .17, .72], [0, -.115, .90], .045, .068), .07)      # nariz
    d = une(d, E([.068, -.145, .815], [.055, .045, .065]), .04)       # aletas
    d = une(d, E([0, -.375, .70], [.20, .10, .12]), .10)              # boca
    d = une(d, E([.045, -.335, .795], [.105, .030, .050]), .022)      # labio de arriba
    d = une(d, E([0, -.418, .785], [.115, .036, .055]), .022)         # labio de abajo
    d = quita(d, E([0, -.374, .86], [.150, .009, .07]), .020)         # la línea entre los dos
    d = quita(d, E([0, -.51, .80], [.10, .035, .05]), .06)            # bajo el labio
    d = une(d, E([.705, .02, -.06], [.055, .19, .115]), .04)          # orejas
    d = quita(d, E([.765, .03, -.02], [.035, .11, .06]), .03)
    cuello = capsula(s, [0, -.45, -.16], [0, -1.20, -.24], .345, .40)
    d = une(d, cuello, .13)
    d = une(d, capsula(s, [.24, -.62, -.10], [.07, -1.30, .10], .07, .07), .10)  # músculos del cuello
    hombros = capsula(s, [0, -1.43, -.24], [1.0, -1.65, -.24], .40, .33)
    pecho = E([0, -2.02, -.14], [.98, .72, .50])
    cuerpo = une(hombros, pecho, .25)
    cuerpo = une(cuerpo, capsula(s, [.10, -1.37, .16], [.86, -1.42, .02], .045, .05), .09)   # clavículas
    d = une(d, cuerpo, .20)
    # el corte de abajo, curvo como el de un busto de escayola
    corte = -2.10 + .34 * (s[:, 0] / 1.3) ** 2 - p[:, 1]
    return np.maximum(d, corte)


def normal(p, e=.004):
    g = np.column_stack([forma(p + e * v) - forma(p - e * v) for v in np.eye(3)])
    return g / np.maximum(np.linalg.norm(g, axis=1, keepdims=True), 1e-9)


def tema(p, azar):
    """Cada zona, un tema. El borde se deshilacha un poco, como dos pinceladas que se mezclan."""
    x, y, z = (p + azar.normal(0, .075, p.shape)).T
    t = np.full(len(p), 7)                                              # coronilla y nuca: lo que quieres
    t[(y < .62) & (z > .02) & (y > .27)] = 6                            # frente y sienes: lo que piensas
    t[(y <= .27) & (z > .02)] = 0                                       # ojos, nariz y pómulos: cómo eres
    t[(y < -.20) & (z > .02)] = 1                                       # boca y mandíbula: lo que te gusta
    t[(y < -.62) & (z < .30 + (y + .62) * -1.2) & (y > -1.32)] = 4      # cuello: lo que haces
    t[(y < -.86) & (y > -1.32)] = 4
    t[(y <= -1.28) & (x < -.42)] = 2                                    # un hombro: tus raíces
    t[(y <= -1.28) & (x > .42)] = 5                                     # el otro: tu día a día
    t[(y <= -1.28) & (np.abs(x) <= .42)] = 3                            # el pecho: tu gente
    return t


def esculpir():
    azar = np.random.default_rng(11)
    puntos = []
    while sum(map(len, puntos)) < CUANTOS * 1.02:
        p = azar.uniform([-1.45, -2.2, -1.1], [1.45, 1.15, 1.05], (400_000, 3))
        p = p[np.abs(forma(p)) < .02]           # una capa fina: reparte los puntos por igual
        for _ in range(4):
            p = p - normal(p) * forma(p)[:, None]
        puntos.append(p)
    p = np.vstack(puntos)
    p = p[p[:, 1] > -2.075 + .34 * (p[:, 0] / 1.3) ** 2]                # sin tapa por debajo
    p = p[azar.permutation(len(p))[:CUANTOS]]
    return p, normal(p), tema(p, azar)


if __name__ == "__main__":
    p, n, t = esculpir()
    datos = np.zeros(len(p), [("p", "<i2", 3), ("n", "i1", 3), ("t", "u1")])
    datos["p"], datos["n"], datos["t"] = np.round(p * 8192), np.round(n * 127), t
    destino = Path(__file__).resolve().parent.parent / "web/modelo/busto.bin"
    destino.write_bytes(datos.tobytes())
    print(len(p), "puntos ·", destino.stat().st_size // 1024, "KB ·", dict(zip(TEMAS, np.bincount(t, minlength=8).tolist())))
    if len(sys.argv) > 1:
        from PIL import Image, ImageDraw
        color = np.array([[240, 130, 120], [245, 180, 80], [120, 170, 110], [235, 120, 160], [80, 160, 190], [110, 130, 210], [160, 130, 215], [90, 185, 170]])
        lienzo = Image.new("RGB", (1500, 760), (244, 243, 248))
        d = ImageDraw.Draw(lienzo)
        for k, a in enumerate((0, -.6, -1.5)):
            q = p @ np.array([[np.cos(a), 0, -np.sin(a)], [0, 1, 0], [np.sin(a), 0, np.cos(a)]])
            m = n @ np.array([[np.cos(a), 0, -np.sin(a)], [0, 1, 0], [np.sin(a), 0, np.cos(a)]])
            for i in np.argsort(q[:, 2]):
                if m[i, 2] > .02:
                    luz = .45 + .65 * max(0, m[i] @ np.array([-.45, .55, .70]))
                    x, y = 250 + 500 * k + q[i, 0] * 170, 230 - q[i, 1] * 215 * .8
                    d.ellipse([x - 2.4, y - 2.4, x + 2.4, y + 2.4], fill=tuple(int(min(255, v)) for v in color[t[i]] * luz))
        lienzo.save(sys.argv[1])
