<p align="center">
  <img src="frontend/public/marca/gefi-192.png" width="96" alt="Gefi">
</p>

<h1 align="center">Gefi — Gestor Financeiro</h1>

<p align="center">
  O seu dinheiro e o dinheiro que você divide com outras pessoas, no mesmo lugar,<br>
  com regras claras de quem pode o quê.
</p>

<p align="center">
  <a href="https://app.gefi.com.br">app.gefi.com.br</a> ·
  <a href="#rodar-localmente">Rodar localmente</a> ·
  <a href="#documentação">Documentação</a> ·
  <a href="LICENSE">AGPL-3.0</a>
</p>

![Painel anual do Gefi](frontend/public/vitrine/painel-claro.webp)

## O que é

O Gefi é uma aplicação web (instalável como PWA) de finanças pessoais e
compartilhadas. Cada pessoa tem a sua conta **Minhas finanças**, só dela, e
pode participar de **caixas**: o dinheiro de um casal, de uma república, de uma
família, de um grupo de viagem ou de uma empresa.

- **Painel do ano.** O ano inteiro mês a mês, comparado ao ano anterior e ao
  plano, com projeção até dezembro pelo ritmo atual.
- **Importação de extrato** (Ailos e Nubank, em OFX), sem duplicar lançamentos
  e conciliando o que o próprio Gefi já tinha criado.
- **Caixas com papéis.** Membro, tesoureiro e administrador, com uma única porta
  de autorização no backend.
- **Contribuição mensal.** O membro declara o pagamento, a tesouraria confirma ou
  contesta, e o dinheiro nunca aparece do nada: toda entrada tem origem.
- **Projetos e reservas.** Metas com valor-alvo e dinheiro separado. Acima de um
  limite, a reserva vira votação.
- **Decisões em grupo.** Voto por ordem de preferência, com quatro métodos de
  apuração (primeira escolha, Borda, eliminação sucessiva e Condorcet).
- **Depósitos de valor.** Poupança, fundos e títulos, com aportes, resgates e
  rendimento calculado. Débito automático reconhecido no extrato.
- **Alertas, plano do ano e fechamento do mês**, com aviso no sino, por e-mail
  e no aparelho (Web Push).
- **Cofre.** Comprovantes e anexos cifrados de ponta a ponta no navegador. O
  servidor guarda só bytes cifrados.
- **Empresas.** Domínio verificado por DNS, aprovação de contas, acesso em lote,
  conta pessoal e corporativa vinculadas e API `/v1` com chaves por escopo.

| | |
|---|---|
| ![Fechamento do mês](frontend/public/vitrine/fechamento-claro.webp) | ![Modo Categorizar](frontend/public/vitrine/categorizar-escuro.webp) |

## Tecnologia

| Camada | Ferramentas |
|---|---|
| API | Python 3.14, FastAPI, SQLAlchemy 2, Alembic, Pydantic 2 |
| Banco | PostgreSQL 16 |
| Frontend | React 19, TypeScript, Vite, Tailwind CSS 4, TanStack Query, Recharts |
| Infra | Docker Compose, nginx, Let's Encrypt |
| Testes | pytest, contra um PostgreSQL de verdade |

Algumas decisões que vale olhar no código:

- **Sessão de servidor em vez de JWT** (`src/autenticacao/`): cookie
  `__Host-` `HttpOnly`, identificador guardado só como hash, revogação imediata
  e proteção CSRF por cookie duplo.
- **Autorização por uma porta só** (`src/service/autorizacao.py`), com um teste
  que varre todas as rotas do OpenAPI e falha se uma rota nova não declarar a
  sua permissão (`tests/test_autorizacao.py`).
- **Origem do dinheiro** (`src/service/origem.py`): todo valor que entra num
  caixa ou num depósito aponta o lançamento de onde saiu.
- **Criptografia no navegador** (`frontend/src/cofre/`): RSA-OAEP 3072 por
  pessoa e AES-256-GCM por arquivo, com Web Crypto.
- **Limite de requisições no PostgreSQL** (`src/service/limites.py`), válido
  entre vários workers.

## Rodar localmente

Requisitos: Python 3.14, Node 22 e Docker.

```bash
cp .env.exemplo .env                  # preencha POSTGRES_PASSWORD e o seed
docker compose up -d                  # PostgreSQL e Mailpit (SMTP de teste)

python -m venv venv
./venv/bin/pip install -r requirements.txt
./venv/bin/python -m uvicorn src.main:app --reload
```

A API migra o banco sozinha ao subir. A documentação interativa fica em
`http://localhost:8000/docs`, e os e-mails de teste em `http://localhost:8025`.

Em outro terminal:

```bash
sh deploy/tipos-api.sh                # gera os tipos TypeScript a partir da API
cd frontend
npm ci
npm run dev                           # http://localhost:5173
```

Para ter dados de exemplo (pessoas, caixas, lançamentos e votações):

```bash
python -m src.demo                    # cria
python -m src.demo --limpar           # remove só o que ele criou
```

### Testes

```bash
pytest
```

Os testes rodam num banco separado (`gefi_test`), criado sozinho, e não
precisam de rede nem de credenciais externas.

## Documentação

| Documento | Assunto |
|---|---|
| [IMPLANTACAO.md](IMPLANTACAO.md) | Autenticação, autorização, variáveis de ambiente, produção com TLS, migrações |
| [docs/redesenho-caixas.md](docs/redesenho-caixas.md) | Conta pessoal, caixas, papéis e contribuição |
| [docs/origem-do-dinheiro.md](docs/origem-do-dinheiro.md) | Origem do dinheiro e depósitos de valor |
| [docs/cofre.md](docs/cofre.md) | Anexos cifrados de ponta a ponta |
| [docs/entidades.md](docs/entidades.md) | Empresas, contas vinculadas e API `/v1` |

## Segurança

Encontrou uma vulnerabilidade? Não abra uma issue pública. Veja
[SECURITY.md](SECURITY.md).

## Licença

[GNU Affero General Public License v3.0](LICENSE). Você pode usar, estudar,
modificar e redistribuir o Gefi. Se oferecer uma versão modificada como serviço
na rede, precisa disponibilizar o código-fonte dela aos usuários.

Copyright © 2026 Leonardo Booz.
