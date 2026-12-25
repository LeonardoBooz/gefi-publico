#!/usr/bin/env sh
# Gera um certificado autoassinado para `localhost`, no mesmo layout de
# diretórios que o Let's Encrypt usa. Assim o nginx roda com a MESMA
# configuração de produção, sem nenhum `if` de ambiente.
#
# Nada aqui fala com a internet: é o modo de exercitar o caminho HTTPS sem
# depender do Let's Encrypt nem gastar cota dele.
#
#   deploy/tls-local.sh

set -eu

VOLUME=gefi_tls_certs
CAMINHO="/etc/letsencrypt/live/localhost"

echo "==> Criando o volume $VOLUME"
docker volume create "$VOLUME" >/dev/null

echo "==> Gerando o certificado autoassinado"
docker run --rm -v "$VOLUME:/etc/letsencrypt" alpine:3 sh -c "
    apk add --no-cache openssl >/dev/null
    mkdir -p '$CAMINHO'
    openssl req -x509 -nodes -newkey rsa:2048 -days 365 \
        -keyout '$CAMINHO/privkey.pem' \
        -out '$CAMINHO/fullchain.pem' \
        -subj '/CN=localhost' \
        -addext 'subjectAltName=DNS:localhost,IP:127.0.0.1'
    # O nginx pede chain.pem por causa do ssl_stapling. Num autoassinado
    # não há cadeia para grampear: o arquivo existe só para o nginx subir,
    # e o stapling simplesmente não acontece (aparece um aviso no log).
    cp '$CAMINHO/fullchain.pem' '$CAMINHO/chain.pem'
"

echo
echo "Pronto. Agora:"
echo "  docker compose -f docker-compose.local-tls.yml up -d --build"
echo "  https://localhost:8443   (aceite o aviso de certificado)"
