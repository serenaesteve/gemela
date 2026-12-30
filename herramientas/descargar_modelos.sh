#!/bin/bash
# Baja los dos modelos de visión de OpenCV Zoo (YuNet, licencia MIT; SFace, Apache 2.0) y comprueba que son los buenos.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.." && mkdir -p modelos && cd modelos
ZOO=https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models
[ -e face_detection_yunet_2023mar.onnx ] || curl -fsSL -O "$ZOO/face_detection_yunet/face_detection_yunet_2023mar.onnx"
[ -e face_recognition_sface_2021dec.onnx ] || curl -fsSL -O "$ZOO/face_recognition_sface/face_recognition_sface_2021dec.onnx"
sha256sum -c --quiet <<'S'
8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4  face_detection_yunet_2023mar.onnx
0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79  face_recognition_sface_2021dec.onnx
S
