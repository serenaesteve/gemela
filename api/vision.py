"""Ver caras: encontrarlas (YuNet), medirlas (SFace) y entrenar un clasificador con las de un catálogo.

YuNet y SFace ya vienen entrenadas y no conocen a nadie: la primera dice dónde hay una cara y la segunda
la convierte en 128 números. Lo que se entrena aquí, con las fotos de cada catálogo, es la capa que
aprende a separar a esas personas concretas entre sí.
"""

import io
import threading
from pathlib import Path

import numpy as np
from PIL import Image, ImageEnhance, ImageOps, UnidentifiedImageError

MODELOS = Path(__file__).resolve().parent.parent / "modelos"
Image.MAX_IMAGE_PIXELS = 40_000_000
LADO = 640                   # YuNet mira la foto a este tamaño
# Dónde caen ojos, nariz y comisuras en la cara de 112×112 con la que se entrenó SFace
PLANTILLA = np.array([[38.2946, 51.6963], [73.5318, 51.5014], [56.0252, 71.7366], [41.5493, 92.3655], [70.7299, 92.2041]])
PARECIDO_MINIMO = .43        # SFace recomienda .363; con .43 no toma por conocidos a desconocidos parecidos
SEGURIDAD_MINIMA = .6
VARIANTES = 8

_cerrojo = threading.Lock()
_sesiones = {}


class FotoIlegible(Exception):
    pass


def _sesion(nombre):
    with _cerrojo:
        if nombre not in _sesiones:
            import onnxruntime
            op = onnxruntime.SessionOptions()
            op.intra_op_num_threads = 2
            op.log_severity_level = 3
            _sesiones[nombre] = onnxruntime.InferenceSession(str(MODELOS / nombre), op, providers=["CPUExecutionProvider"])
        return _sesiones[nombre]


def abrir(datos):
    try:
        foto = Image.open(io.BytesIO(datos))
        if foto.format not in ("JPEG", "PNG", "WEBP"):
            raise FotoIlegible
        foto = ImageOps.exif_transpose(foto).convert("RGB")
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise FotoIlegible from None
    foto.thumbnail((1600, 1600))
    return foto


def encontrar(foto, minimo=.7):
    """[{caja: (x, y, ancho, alto), puntos: 5×2, seguridad}], de la cara más grande a la más pequeña."""
    escala = LADO / max(foto.size)
    chica = foto.resize((max(1, round(foto.width * escala)), max(1, round(foto.height * escala))), Image.BILINEAR)
    lienzo = np.zeros((LADO, LADO, 3), np.float32)
    lienzo[:chica.height, :chica.width] = np.asarray(chica, np.float32)[:, :, ::-1]       # BGR
    s = _sesion("face_detection_yunet_2023mar.onnx")
    salida = dict(zip([o.name for o in s.get_outputs()], s.run(None, {s.get_inputs()[0].name: lienzo.transpose(2, 0, 1)[None]})))
    cajas, puntos, notas = [], [], []
    for paso in (8, 16, 32):
        n = LADO // paso
        fila, col = np.divmod(np.arange(n * n), n)
        rejilla = np.stack([col, fila], 1)
        nota = np.sqrt(np.clip(salida[f"cls_{paso}"].reshape(-1), 0, 1) * np.clip(salida[f"obj_{paso}"].reshape(-1), 0, 1))
        si = nota >= minimo
        b, k, g = salida[f"bbox_{paso}"].reshape(-1, 4)[si], salida[f"kps_{paso}"].reshape(-1, 5, 2)[si], rejilla[si]
        centro, talla = (g + b[:, :2]) * paso, np.exp(b[:, 2:]) * paso
        cajas.append(np.hstack([centro - talla / 2, talla]))
        puntos.append((k + g[:, None]) * paso)
        notas.append(nota[si])
    cajas, puntos, notas = np.vstack(cajas), np.vstack(puntos), np.hstack(notas)
    quedan, elegidas = list(np.argsort(-notas)), []
    while quedan:                       # si dos cajas se pisan, es la misma cara
        i = quedan.pop(0)
        elegidas.append(i)
        quedan = [j for j in quedan if _solape(cajas[i], cajas[j]) < .3]
    caras = [{"caja": cajas[i] / escala, "puntos": puntos[i] / escala, "seguridad": float(notas[i])} for i in elegidas]
    return sorted(caras, key=lambda c: -c["caja"][2] * c["caja"][3])


def _solape(a, b):
    x = max(0, min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0]))
    y = max(0, min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1]))
    return x * y / (a[2] * a[3] + b[2] * b[3] - x * y)


def enderezar(foto, puntos, giro=0.0, escala=1.0, dx=0.0, dy=0.0):
    """La cara de 112×112 con los ojos en su sitio. Los demás valores la mueven un poco, para entrenar."""
    destino = PLANTILLA - 56
    c, s = np.cos(giro) * escala, np.sin(giro) * escala
    destino = destino @ np.array([[c, s], [-s, c]]) + 56 + [dx, dy]
    # semejanza (a, b, tx, ty) que lleva la plantilla a la foto, por mínimos cuadrados
    m = np.zeros((10, 4))
    m[0::2] = np.stack([destino[:, 0], -destino[:, 1], np.ones(5), np.zeros(5)], 1)
    m[1::2] = np.stack([destino[:, 1], destino[:, 0], np.zeros(5), np.ones(5)], 1)
    a, b, tx, ty = np.linalg.lstsq(m, puntos.reshape(-1), rcond=None)[0]
    paso = float(np.hypot(a, b))
    if paso > 2:                        # una cara enorme se reduce antes, para no perder detalle a saltos
        foto = foto.resize((max(1, round(foto.width / paso)), max(1, round(foto.height / paso))), Image.LANCZOS)
        a, b, tx, ty = a / paso, b / paso, tx / paso, ty / paso
    return foto.transform((112, 112), Image.AFFINE, (a, -b, tx, b, a, ty), Image.BICUBIC)


def medir(caras):
    """Lista de imágenes 112×112 → matriz de vectores de 128, de longitud 1."""
    lote = np.stack([np.asarray(c, np.float32).transpose(2, 0, 1) for c in caras])
    s = _sesion("face_recognition_sface_2021dec.onnx")
    entrada = s.get_inputs()[0].name
    v = np.vstack([s.run(None, {entrada: x[None]})[0] for x in lote])
    return v / np.linalg.norm(v, axis=1, keepdims=True)


def variantes(foto, puntos, semilla=0):
    """La cara tal cual y siete versiones: espejo, giros, luz y encuadre. Con pocas fotos, enseñan más."""
    azar = np.random.default_rng(semilla)
    salida = [enderezar(foto, puntos)]
    for i in range(1, VARIANTES):
        c = enderezar(foto, puntos, azar.uniform(-.18, .18), azar.uniform(.93, 1.07), *azar.uniform(-4, 4, 2))
        c = ImageEnhance.Brightness(c).enhance(azar.uniform(.65, 1.35))
        c = ImageEnhance.Contrast(c).enhance(azar.uniform(.75, 1.25))
        salida.append(ImageOps.mirror(c) if i % 2 else c)
    return salida


# ── entrenar ───────────────────────────────────────────────────────────

def _seguridades(pesos, x):
    z = 16 * x @ (pesos / np.linalg.norm(pesos, axis=0, keepdims=True))
    z -= z.max(1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(1, keepdims=True)


def _ajustar(x, y, n, vueltas, al_paso=None, xv=None, yv=None):
    """Una capa softmax sobre la esfera (coseno × 16) con Adam. Devuelve sus pesos, 128 × personas."""
    azar = np.random.default_rng(7)
    w = azar.normal(0, .1, (x.shape[1], n))
    m1, m2, t = np.zeros_like(w), np.zeros_like(w), 0
    objetivo = np.eye(n)[y]
    cuantas = np.bincount(y, minlength=n)
    peso = (len(y) / (n * cuantas[y]))[:, None]             # quien tiene menos fotos cuenta igual
    for vuelta in range(1, vueltas + 1):
        orden = azar.permutation(len(x))
        for i in range(0, len(x), 32):
            j = orden[i:i + 32]
            norma = np.linalg.norm(w, axis=0, keepdims=True)
            u = w / norma
            error = (_seguridades(w, x[j]) - objetivo[j]) * peso[j]
            g = 16 * x[j].T @ error / len(j)
            g = (g - u * (u * g).sum(0, keepdims=True)) / norma + 1e-4 * w
            t += 1
            m1, m2 = .9 * m1 + .1 * g, .999 * m2 + .001 * g * g
            w = w - .004 * (m1 / (1 - .9 ** t)) / (np.sqrt(m2 / (1 - .999 ** t)) + 1e-8)
        if al_paso:
            p = _seguridades(w, x)
            al_paso({"vuelta": vuelta, "de": vueltas, "error": round(float(-np.log(p[np.arange(len(y)), y] + 1e-9).mean()), 4),
                     "acierto": round(float((_seguridades(w, xv).argmax(1) == yv).mean()), 3)})
    return w


def entrenar(fotos, al_paso, vueltas=40):
    """`fotos`: una lista por persona, y dentro un bloque de vectores (VARIANTES × 128) por foto.

    Primero se entrena apartando una de cada cuatro fotos (mínimo una por persona) para saber cuánto
    acierta con fotos que no ha visto; después se entrena con todas y eso es lo que se guarda."""
    n = len(fotos)
    ex, ey, vx, vy = [], [], [], []
    for persona, bloques in enumerate(fotos):
        fuera = max(1, len(bloques) // 4)
        for i, b in enumerate(bloques):
            if i >= len(bloques) - fuera:
                vx.append(b[:1]); vy.append(persona)
            else:
                ex.append(b); ey += [persona] * len(b)
    ex, vx, ey, vy = np.vstack(ex), np.vstack(vx), np.array(ey), np.array(vy)
    w = _ajustar(ex, ey, n, vueltas, al_paso, vx, vy)
    dichas = _seguridades(w, vx).argmax(1)
    todo = np.vstack([b for bloques in fotos for b in bloques])
    de_quien = np.array([p for p, bloques in enumerate(fotos) for b in bloques for _ in b])
    return {"pesos": _ajustar(todo, de_quien, n, vueltas), "aciertos": int((dichas == vy).sum()), "prueba": len(vy),
            "confusiones": [(int(a), int(b)) for a, b in zip(vy, dichas) if a != b]}


def reconocer(vector, pesos, fotos):
    """(persona, seguridad) o (None, …) si no es nadie del catálogo.

    El clasificador siempre elige a alguien; por eso además tiene que parecerse a las fotos de esa persona."""
    p = _seguridades(pesos, vector[None])[0]
    i = int(p.argmax())
    parecidos = np.sort([float(b[0] @ vector) for b in fotos[i]])[::-1]
    parecido = float(parecidos[:3].mean())
    return (i if p[i] >= SEGURIDAD_MINIMA and parecido >= PARECIDO_MINIMO else None), float(p[i]), parecido
