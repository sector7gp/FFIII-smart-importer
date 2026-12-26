#!/usr/bin/env bash
# Levanta la imagen con compose.yaml, como en el servidor, con datos inventados y sin Firefly.
# Uso: probar-imagen.sh <imagen>
set -euo pipefail

repo=$(cd "$(dirname "$0")/.." && pwd)
dir=$(mktemp -d)
cd "$dir"
mkdir config data
cp "$repo/compose.yaml" .
cp "$repo/config/cuentas.example.yaml" config/cuentas.yaml

clave=$(openssl rand -hex 16)
hash=$(docker run --rm "$1" python -c \
  'import sys; from ff3imp.auth import generar_hash; print(generar_hash(sys.argv[1]))' "$clave")
cat > .env <<FIN
FF3_URL=https://firefly.invalid
WEB_SESSION_SECRET=$(openssl rand -hex 32)
WEB_PASSWORD_USUARIO1='$hash'
FF3IMP_IMAGEN=$1
PUID=$(id -u)
PGID=$(id -g)
FIN
chmod 600 .env

trap 'docker compose logs; docker compose down' EXIT
docker compose up -d --wait --wait-timeout 60

fallar() { echo "FALLA: $1"; exit 1; }
estado() { curl -s -o /dev/null -w '%{http_code}' -b cookies "$@"; }
url=http://127.0.0.1:8000

curl -sf $url/ | grep -q '<div id="root">' || fallar "no sirve el front"
js=$(curl -sf $url/ | grep -oE 'assets/[^"]+\.js' | head -1)
[ "$(estado "$url/$js")" = 200 ] || fallar "no sirve los assets"
[ "$(estado $url/api/me)" = 401 ] || fallar "la API no pide sesión"

login=(-H 'Content-Type: application/json' -d "{\"usuario\":\"usuario1\",\"password\":\"$clave\"}")
curl -sf -o /dev/null -c cookies "${login[@]}" $url/api/auth/login || fallar "no se puede entrar"
[ "$(estado $url/api/me)" = 200 ] || fallar "no mantiene la sesión"
curl -s -o /dev/null -D - -H 'X-Forwarded-Proto: https' "${login[@]}" $url/api/auth/login \
  | grep -qi '^set-cookie:.*secure' || fallar "la cookie no es Secure detrás de HTTPS"

printf 'no es un extracto' > nada.txt
curl -sf -b cookies -F 'archivos=@nada.txt' $url/api/subidas | grep -q rechazado \
  || fallar "no procesa una subida"
[ "$(stat -c %u data/ff3imp.sqlite)" = "$(id -u)" ] || fallar "data/ no queda del dueño"

docker compose exec -T ff3imp pdftotext -v 2>&1 | grep -q version || fallar "falta pdftotext"
docker compose exec -T ff3imp ff3imp --help > /dev/null || fallar "no anda la CLI"
[ -z "$(docker run --rm "$1" find /app -mindepth 1 -not -path /app/data)" ] \
  || fallar "la imagen trae archivos de más en /app"
echo "Imagen OK"
