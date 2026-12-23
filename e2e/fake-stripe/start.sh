#!/usr/bin/env bash
# Start the stand-in for Stripe on a Docker network, before the API starts.
#
#   e2e/fake-stripe/start.sh NETWORK IMAGE CERTS_DIR
#
# IMAGE is any image with Python, such as the API's. Then give the API's container
#   -v CERTS_DIR:/certs:ro -e SSL_CERT_FILE=/certs/stripe.pem
# and the tests FAKE_STRIPE_URL=http://localhost:8090.
set -euo pipefail

NETWORK="$1" IMAGE="$2" CERTS="$3"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PORT="${FAKE_STRIPE_PORT:-8090}"

mkdir -p "$CERTS"
# Its own settings file, because what OpenSSL adds by default differs between versions.
printf '%s\n' '[req]' 'distinguished_name=name' 'x509_extensions=ext' '[name]' '[ext]' \
  'basicConstraints=critical,CA:TRUE' 'keyUsage=critical,digitalSignature,keyCertSign' \
  'subjectKeyIdentifier=hash' 'subjectAltName=DNS:api.stripe.com' > "$CERTS/openssl.cnf"
openssl req -x509 -newkey rsa:2048 -nodes -days 2 -subj /CN=api.stripe.com -config "$CERTS/openssl.cnf" \
  -keyout "$CERTS/stripe.key" -out "$CERTS/stripe.pem" 2>/dev/null
docker run -d --name "${FAKE_STRIPE_NAME:-stripe}" --network "$NETWORK" --network-alias api.stripe.com \
  --user root -p "127.0.0.1:${PORT}:8090" -e PAYER_URL="http://localhost:${PORT}" -e PYTHONUNBUFFERED=1 \
  -v "$HERE/server.py:/server.py:ro" -v "$CERTS:/certs:ro" --entrypoint python3 "$IMAGE" /server.py
