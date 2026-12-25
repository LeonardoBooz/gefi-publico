#!/usr/bin/env sh
# Emite o primeiro certificado Let's Encrypt.
#
# O problema que este script resolve: o nginx não sobe na 443 sem um
# certificado em disco, e o Let's Encrypt não emite o certificado sem o
# nginx respondendo o desafio na 80. Circular. A saída é subir com um
# certificado temporário (autoassinado), deixar o desafio passar, e então
# substituí-lo pelo de verdade.
#
# Rode UMA vez, antes do primeiro `up`. Depois disso o contêiner `certbot`
# renova sozinho.
#
#   DOMINIO=gefi.com.br EMAIL_ACME=voce@exemplo.com deploy/tls-inicial.sh
#
# Use LE_TESTE=1 enquanto estiver ajustando: emite contra o ambiente de
# staging do Let's Encrypt, que dá certificado não confiável mas NÃO gasta
# a cota de produção (5 falhas por conta/domínio por hora bloqueiam você
# por uma hora; são 5 certificados por domínio por semana).

set -eu

COMPOSE="docker compose -f docker-compose.prod.yml"

# Lê DOMINIO e EMAIL_ACME do .env se não vierem do ambiente.
if [ -f .env ]; then
    . ./.env
fi

: "${DOMINIO:?defina DOMINIO (ex.: gefi.com.br)}"
: "${EMAIL_ACME:?defina EMAIL_ACME (para os avisos de expiração)}"

CAMINHO="/etc/letsencrypt/live/$DOMINIO"

echo "==> Certificado temporário para o nginx conseguir subir"
$COMPOSE run --rm --entrypoint sh certbot -c "
    mkdir -p '$CAMINHO'
    openssl req -x509 -nodes -newkey rsa:2048 -days 1 \
        -keyout '$CAMINHO/privkey.pem' \
        -out '$CAMINHO/fullchain.pem' \
        -subj '/CN=$DOMINIO'
    cp '$CAMINHO/fullchain.pem' '$CAMINHO/chain.pem'
"

echo "==> Subindo o nginx para responder o desafio na porta 80"
# Com o código-fonte presente, constrói; na VPS do CD só há as imagens
# carregadas pelo GitHub Actions, então sobe sem construir.
if [ -d src ]; then
    $COMPOSE up -d --build web
else
    $COMPOSE up -d --no-build web
fi

echo "==> Aguardando o nginx atender"
sleep 5

echo "==> Descartando o temporário (o certbot recusa sobrescrever)"
$COMPOSE run --rm --entrypoint sh certbot -c "rm -rf '$CAMINHO' \
    '/etc/letsencrypt/archive/$DOMINIO' \
    '/etc/letsencrypt/renewal/$DOMINIO.conf'"

echo "==> Pedindo o certificado ao Let's Encrypt"
$COMPOSE run --rm --entrypoint certbot certbot certonly \
    --webroot --webroot-path=/var/www/certbot \
    --email "$EMAIL_ACME" \
    --agree-tos --no-eff-email \
    ${LE_TESTE:+--staging} \
    -d "$DOMINIO"

echo "==> Recarregando o nginx com o certificado definitivo"
$COMPOSE exec web nginx -s reload

echo
echo "Pronto. Suba o resto com:"
echo "  $COMPOSE up -d --build"
