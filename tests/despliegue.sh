#!/bin/sh
# Levanta el sistema como en un servidor, con el partido simulado, y comprueba lo que los
# tests de Python no ven: la imagen, https, la cookie, la dirección del visitante y que los
# datos queden al reiniciar. Usa sus propios volúmenes y los borra al terminar; necesita
# libres los puertos 80 y 443 de 127.0.0.1. Correr desde la raíz: sh tests/despliegue.sh
set -eu
export VETA_DOMINIO=localhost VETA_DEMO=1
tmp=$(mktemp -d)
# Los puertos se piden solo en 127.0.0.1: en las máquinas de GitHub, a veces "outbound-proxy" ocupa 127.0.0.2:443.
cat > "$tmp/puertos.yaml" <<'YAML'
services:
  caddy:
    ports: !override
      - "127.0.0.1:80:80"
      - "127.0.0.1:443:443"
YAML
dc() { docker compose -p veta_prueba -f compose.yaml -f "$tmp/puertos.yaml" "$@"; }
trap 'dc logs api --tail 20; dc down -v; rm -r "$tmp"' EXIT
fallo() { echo "FALLA: $1"; exit 1; }
pedir() { curl -ksS -b "$tmp/cookies" -c "$tmp/cookies" "$@"; }
codigo() { pedir -o /dev/null -w '%{http_code}' "$@"; }

# Detrás de Tailscale (compose.tailscale.yaml) va sin https propio: solo puede escuchar en la misma máquina.
[ "$(docker compose -f compose.tailscale.yaml config | grep -c 'published:')" = 1 ] && docker compose -f compose.tailscale.yaml config | grep -q 'host_ip: 127.0.0.1' || fallo "la instalación con Tailscale queda abierta a la red"

docker compose config | grep -A 12 'ports:' | grep -q 'published: "443"' || fallo "el servidor no abre el 443"

dc up -d --build --wait
[ "$(codigo http://localhost/)" = 308 ] || fallo "http no lleva a https"
[ "$(codigo https://localhost/)" = 200 ] || fallo "no sirve la interfaz"
[ "$(codigo https://localhost/api/partidos)" = 401 ] || fallo "responde sin sesión"
[ "$(pedir https://localhost/api/sesion/invitado)" = false ] || fallo "deja entrar al invitado antes de cargar la demostración"
pedir -D "$tmp/encabezados" -o /dev/null https://localhost/
grep -qi '^strict-transport-security' "$tmp/encabezados" && grep -qi '^content-security-policy' "$tmp/encabezados" || fallo "faltan encabezados de seguridad"
[ "$(dc exec -T api id -u)" = 1000 ] || fallo "corre como administrador del contenedor"
[ -z "$(docker run --rm veta_prueba-api find data -type f)" ] || fallo "la imagen tiene datos adentro"

dc exec -T api python backend/scripts/crear_demo.py
pedir -D "$tmp/encabezados" -o /dev/null -X POST -H 'X-Forwarded-For: 9.9.9.9' https://localhost/api/sesion/invitado
grep -i '^set-cookie' "$tmp/encabezados" | grep -qi 'secure' || fallo "la cookie viaja sin cifrar"
origen=$(dc exec -T api python -c "import sqlite3; print(sqlite3.connect('data/db/analizador.sqlite').execute(\"SELECT origen FROM registro WHERE accion = 'ingreso' ORDER BY id DESC\").fetchone()[0])")
caddy=$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' "$(dc ps -q caddy)")
[ "$origen" != 9.9.9.9 ] && [ "$origen" != "$caddy" ] && [ "$origen" != None ] || fallo "la dirección del visitante no es confiable ($origen)"
[ "$(codigo -H 'Range: bytes=0-99' https://localhost/api/partidos/demo_t1/video)" = 206 ] || fallo "el video no se puede adelantar"
[ "$(codigo https://localhost/api/partidos/demo_t2/informe)" = 200 ] || fallo "no calcula el informe"

dc restart api && dc up -d --wait
[ "$(pedir https://localhost/api/sesion/invitado)" = true ] || fallo "al reiniciar se perdieron los datos"
echo "Todo bien."
