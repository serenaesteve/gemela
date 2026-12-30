#!/bin/bash
# Publica (o actualiza) Gemela. Se puede lanzar las veces que haga falta; nunca toca los datos
# (la base SBD embebida vive en /srv/gemela/datos, del usuario «gemela»).
#   sudo bash despliegue/desplegar.sh
set -euo pipefail

DOMINIO=gemela.serenaesteve.com
IP_SERVIDOR=82.165.244.40
PUERTO=8120
ORIGEN=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
DIR=$ORIGEN/despliegue

# 0. Lo que necesita: el paquete cryptography del sistema y los modelos de Ollama
python3 -c "import cryptography" 2>/dev/null || { echo "✕ falta cryptography: apt install python3-cryptography" >&2; exit 1; }
python3 -c "import numpy, PIL, onnxruntime" 2>/dev/null || { echo "✕ faltan numpy, Pillow u onnxruntime" >&2; exit 1; }
bash "$ORIGEN/herramientas/descargar_modelos.sh"
for m in qwen2.5:3b; do
  ollama list | grep -q "^$m" || { echo "✕ falta el modelo $m en Ollama: ollama pull $m" >&2; exit 1; }
done

# 1. El usuario y las carpetas: el código es de root y solo lectura; los datos, solo de «gemela»
id gemela >/dev/null 2>&1 || useradd --system --home-dir /srv/gemela --shell /usr/sbin/nologin gemela
install -d -o root -g gemela -m 750 /srv/gemela /srv/gemela/app
install -d -o gemela -g gemela -m 700 /srv/gemela/datos
rsync -a --delete --chown=root:gemela --chmod=D750,F640 --exclude __pycache__ \
  "$ORIGEN/servidor.py" "$ORIGEN/api" "$ORIGEN/sbd" "$ORIGEN/web" "$ORIGEN/modelos" /srv/gemela/app/

# 2. El servicio (crea la base y aplica las migraciones al arrancar)
install -m 644 "$DIR/gemela.service" /etc/systemd/system/gemela.service
systemctl daemon-reload
systemctl enable gemela.service >/dev/null 2>&1
systemctl restart gemela.service
sleep 2
systemctl is-active gemela.service
echo "Servicio: $(curl -s -o /dev/null -m 5 -w '%{http_code}' http://127.0.0.1:$PUERTO/api/estado) en /api/estado"

# 3. Apache en el 80 (redirección y Let's Encrypt)
install -m 644 "$DIR/gemela.conf" /etc/apache2/sites-available/gemela.conf
a2ensite -q gemela.conf

IP_DOMINIO=$(dig +short A "$DOMINIO" @1.1.1.1 | tail -1)
IPV6_DOMINIO=$(dig +short AAAA "$DOMINIO" @1.1.1.1 | tail -1)
if [ "$IP_DOMINIO" != "$IP_SERVIDOR" ] || [ -n "$IPV6_DOMINIO" ]; then
  apache2ctl -t 2>&1 | tail -1 && systemctl reload apache2
  echo "FALTA EL DNS: $DOMINIO apunta a ${IP_DOMINIO:-nada}${IPV6_DOMINIO:+ y a la IPv6 $IPV6_DOMINIO}; tiene que ser un A con $IP_SERVIDOR y sin AAAA."
  exit 0
fi
apache2ctl -t 2>&1 | tail -1
systemctl reload apache2
if [ ! -e "/etc/letsencrypt/live/$DOMINIO/fullchain.pem" ]; then
  certbot certonly --webroot -w /var/www/acme -d "$DOMINIO" --non-interactive --keep-until-expiring --deploy-hook "systemctl reload apache2"
fi

# 4. HTTPS
install -m 644 "$DIR/gemela-ssl.conf" /etc/apache2/sites-available/gemela-ssl.conf
a2ensite -q gemela-ssl.conf
apache2ctl -t 2>&1 | tail -1
systemctl reload apache2
sleep 1
echo "Publicado: https://$DOMINIO → $(curl -s -o /dev/null -m 10 --resolve "$DOMINIO:443:$IP_SERVIDOR" -w '%{http_code}' "https://$DOMINIO/")"
