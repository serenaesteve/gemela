# Gemela

Un entrevistador con inteligencia artificial te va conociendo y, con lo que le cuentas, construye tu gemela digital: contesta en primera persona, con tus palabras, y reconoce a tu gente en las fotos.

https://gemela.serenaesteve.com

## Qué hace

- **Te entrevista**, por voz o por escrito. Tiene 64 preguntas de ocho temas (tu carácter, tus gustos, tus raíces…) y tira del hilo de lo que contestas. Puedes elegir tema o saltarte lo que quieras.
- **La ves formarse.** La gemela es un busto en 3D hecho de miles de pinceladas de color. Cada zona es un tema, y tus palabras vuelan hasta ella y se convierten en puntos.
- **Hablas con ella.** Dice de qué respuesta sale cada cosa. Si no sabe algo, lo reconoce y el entrevistador te lo pregunta otro día. Si no dirías eso, la corriges y lo aprende.
- **Reconoce caras.** Subes fotos de tu gente, entrenas un modelo con ese catálogo y le preguntas quién sale en una foto nueva. A quien no esté en el catálogo no lo conoce.
- **Tú mandas en lo que sabe:** puedes ver, cambiar, borrar y descargar cada respuesta.

## Cómo está hecho

- **Servidor:** Python con la biblioteca estándar y SBD, una base de datos propia con lenguaje en español, dentro del mismo programa.
- **Lenguaje:** `qwen2.5:3b` en Ollama. El código busca qué respuestas contestan a cada pregunta y revisa frase a frase lo que escribe el modelo: un nombre, una cifra o un detalle que no hayas contado no llega a decirse. Si el modelo falla o tarda, la gemela contesta con tu frase literal.
- **Caras:** YuNet encuentra la cara y SFace la convierte en 128 números. Encima se entrena, con numpy, una capa que aprende a distinguir a las personas del catálogo, con ocho variantes de cada foto (giros, luz, espejo) y fotos apartadas para medir los aciertos.
- **Web:** JavaScript sin frameworks y Three.js. El busto se esculpe con funciones de distancia en `herramientas/busto.py`.

## Privacidad

Las respuestas, las charlas y las caras se guardan cifradas (AES-256-GCM) con una clave de cada cuenta. De las fotos se guardan una miniatura de la cara y sus medidas, nunca la foto entera, y las que se usan para preguntar «¿quién es?» no se guardan. Para añadir a alguien hay que confirmar que se tiene su permiso; al borrarlo, se borra también el modelo que lo conocía. El modelo de lenguaje, la voz y las caras funcionan en el propio servidor.

## Ponerlo en marcha

```bash
pip install cryptography numpy pillow onnxruntime
ollama pull qwen2.5:3b
bash herramientas/descargar_modelos.sh
python3 servidor.py            # http://127.0.0.1:8120
```

La voz y el dictado son opcionales: se indican con `GEMELA_VOZ` y `GEMELA_OIDO`.

## Pruebas

```bash
python3 -m unittest pruebas.test_gemela
python3 pruebas/navegador.py capturas/ [carpeta con fotos por persona]    # necesita Playwright
```
