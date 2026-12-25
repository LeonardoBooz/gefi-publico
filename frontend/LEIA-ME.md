# Front-end do GEFI

React + Vite + TypeScript. Nada instalado ainda — o `package.json` está
montado com versões fixas, prontas para instalar quando a rede permitir.

## Instalar

```bash
cd frontend
npm install          # usa o .npmrc deste diretorio
```

Depois do primeiro install, o `package-lock.json` existe e os próximos
devem usar:

```bash
npm ci               # instala exatamente o lockfile, sem resolver versoes
```

**Não instale como root.** Um script malicioso rodando como root é outro
tipo de problema.

## Rodar

A API precisa estar de pé em `127.0.0.1:8000`:

```bash
# no diretorio raiz do projeto
alembic upgrade head
python -m uvicorn src.main:app --reload

# aqui no frontend
npm run dev          # http://localhost:5173
```

O Vite escuta em IPv6 por padrão: `localhost:5173` funciona,
`127.0.0.1:5173` não. Para forçar IPv4, `npm run dev -- --host 127.0.0.1`.

O Vite repassa `/api/...` para a API, então não há CORS para configurar
em desenvolvimento e o token não atravessa origem diferente.

## Tipos vindos da API

Com a API rodando:

```bash
npm run tipos:api
```

Isso lê o OpenAPI e gera `src/api/schema.d.ts` com os tipos do backend —
`ContaRead`, `DecisaoCreate`, os quatro eixos da regra como union types.
O arquivo é gerado, não versionado: mudou o schema no Pydantic, rode de
novo e o TypeScript aponta o que quebrou.

## Segurança das dependências

O [`.npmrc`](.npmrc) deste diretório impõe quatro coisas:

| Ajuste | Por quê |
|---|---|
| `ignore-scripts=true` | Bloqueia `pre/post/install` dos pacotes — o principal vetor de execução de código num `npm install` |
| `save-exact=true` | Grava versão exata, sem `^`. Atualizar vira decisão, não efeito colateral |
| `audit-level=moderate` | Falha em vulnerabilidade conhecida |
| `package-lock=true` | Instalação reproduzível |

### O `ignore-scripts` custa alguma coisa aqui? Não

Verificado na árvore instalada: **nenhum dos 121 pacotes declara
`preinstall`, `install` ou `postinstall`**. Não há nada sendo pulado.

O motivo é que o Vite 8 usa Rolldown, oxc e lightningcss — todos em Rust,
distribuídos como `optionalDependencies` com binário já compilado por
plataforma. Binário prebuilt por optionalDependency dispensa script de
install, que é o padrão que torna o `ignore-scripts` indolor.

Se um pacote novo precisar do script no futuro, o install vai falhar
apontando o que falta. Aí:

```bash
npm rebuild <pacote>     # roda o script daquele, deliberadamente
```

Rodar o script de um pacote que você decidiu confiar é diferente de
rodar o de todos os da árvore.

### Hábitos que o arquivo não impõe

- Use `npm ci` no dia a dia; `npm install` só ao adicionar pacote
- Olhe o diff do `package-lock.json` quando atualizar algo
- `npm run auditoria` antes de subir qualquer coisa
- Desconfie de pacote novo com poucos downloads ou publicado há dias

## Dependências e por que cada uma está aqui

| Pacote | Para quê |
|---|---|
| `react`, `react-dom` | Base |
| `react-router-dom` | Navegação |
| `@tanstack/react-query` | Camada de API: cache, revalidação e o ponto onde a renovação de token de 30 min vai morar |
| `@dnd-kit/core`, `@dnd-kit/sortable` | Votação por ordem de preferência — arrastar para ordenar, com teclado e toque |
| `recharts` | Gráficos: saldo × reservado × livre, progresso de projeto |
| `tailwindcss`, `@tailwindcss/vite` | Estilo |
| `openapi-typescript` | Gera os tipos a partir do OpenAPI da API |
| `typescript`, `vite`, `@vitejs/plugin-react` | Build |

São 7 dependências diretas de execução e 8 de desenvolvimento. Mantive
curto de propósito: cada pacote a mais é superfície de ataque.

## O que ainda não existe

Só o esqueleto: build, proxy e uma tela placeholder. Nenhuma tela real,
nenhum cliente de API, nenhum tratamento de sessão. O `App.tsx` serve
para confirmar que o ambiente sobe.
