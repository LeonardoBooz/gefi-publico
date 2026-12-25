#!/usr/bin/env sh
# Gera frontend/src/api/schema.d.ts a partir do OpenAPI da aplicação.
#
# O `npm run tipos:api` do package.json baixa o schema de uma API que
# precisa estar no ar. Este aqui extrai direto do código, sem subir nada —
# é o que serve para um passo de deploy, onde não há servidor rodando.
#
# O arquivo não é versionado de propósito (ele é derivado), então precisa
# ser gerado antes de construir a imagem web.
#
#   deploy/tipos-api.sh

set -eu

cd "$(dirname "$0")/.."

PYTHON=./venv/bin/python
[ -x "$PYTHON" ] || PYTHON=python3

echo "==> Extraindo o OpenAPI do código"
"$PYTHON" - <<'PY'
import json
from src.main import app

with open("frontend/openapi.json", "w") as arquivo:
    json.dump(app.openapi(), arquivo)
print("   frontend/openapi.json")
PY

echo "==> Gerando os tipos TypeScript"
cd frontend
npx --yes openapi-typescript openapi.json -o src/api/schema.d.ts
rm -f openapi.json

echo "==> Pronto: frontend/src/api/schema.d.ts"
