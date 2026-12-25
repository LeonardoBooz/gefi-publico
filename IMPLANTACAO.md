# Implantação — GEFI

API de gestão financeira. FastAPI + SQLAlchemy + PostgreSQL, com autenticação
por sessão de servidor em cookie `HttpOnly` e login pelo Google.

## Autenticação, em uma página

A sessão é um identificador opaco de 256 bits, guardado no banco só como
hash SHA-256 e transportado num cookie `HttpOnly` (RFC 6265). Não há JWT e
não há OAuth: frontend e backend são o mesmo sistema, e o que o JWT
economizaria — a consulta ao banco — nós precisamos fazer de qualquer jeito
para conferir revogação e estado da conta. Em troca, ganhamos revogação
imediata, que numa aplicação financeira é requisito.

| Peça | Como é | Fundamento |
|---|---|---|
| Cookie de sessão | `__Host-gefi_sessao`, `HttpOnly`, `Secure`, `Path=/`, `SameSite=Lax` | RFC 6265 §4.1.2; `SameSite` e o prefixo `__Host-` são do draft `rfc6265bis` |
| Cookie de CSRF | `__Host-gefi_csrf`, legível por JS de propósito | volta no cabeçalho `X-CSRF-Token` |
| Prazos | inatividade de 30 min (desliza com o uso) + teto absoluto de 12 h | — |
| Troca de senha | exige a senha atual, derruba os outros dispositivos | — |
| Força bruta | trava temporária que dobra e se solta sozinha; bloqueio permanente só no fim | — |
| Limite de requisições | 429 com `Retry-After` | RFC 6585 §4, RFC 9110 §10.2.3 |
| 401 | **sem** `WWW-Authenticate` | cookie não é esquema HTTP (RFC 9110 §11) |

Endpoints: `POST /auth/login`, `/auth/google`, `/auth/logout`,
`/auth/senha/alterar`, `/auth/senha/esquecida`, `/auth/senha/redefinir`,
`/auth/email/confirmar`, `/auth/email/reenviar`, `GET /auth/eu`.

### Sessões concorrentes

Várias sessões por usuário são permitidas — celular, trabalho e casa são
casos legítimos. O que existe é visibilidade e corte:

| Endpoint | O que faz |
|---|---|
| `GET /auth/sessoes` | lista as vivas, com a atual marcada, mais `user_agent`, `ip` e datas |
| `DELETE /auth/sessoes/{id}` | derruba um dispositivo; na própria sessão, equivale a logout |
| `POST /auth/sessoes/encerrar-outras` | derruba todos os outros, mantém este |

Teto de `MAX_SESSOES_POR_USUARIO` (10) sessões vivas: passar disso não
recusa o login, revoga a mais antiga. Sessão de outro usuário responde
**404**, não 403 — confirmar o id já contaria algo da conta alheia.

`user_agent` e `ip` são **indício, não prova**: vêm do cliente e podem ser
forjados. Servem para o dono responder "isto fui eu?", nunca como critério
de autorização. São dados pessoais e saem no expurgo junto com a sessão
morta (`TOKENS_RETENCAO_DIAS`). `ultimo_acesso_em` só é gravado quando o
prazo desliza, então atrasa até meia janela de inatividade.

**Não existe `/auth/renovar`.** O prazo de inatividade desliza sozinho a
cada requisição autenticada, quando já passou da metade da janela. O
identificador da sessão só é rotacionado na troca de senha, que é quando
rotacionar protege de alguma coisa.

## Autorização

Autenticação diz *quem é*; autorização diz *o que pode*. São camadas
distintas e vivem separadas.

O modelo é por **vínculo com a conta**, não por papel global: a mesma
pessoa é proprietária de uma conta e mera participante de outra. Não há
RBAC global, e não deve haver — seria a modelagem errada para um sistema
multi-conta.

Toda permissão ligada a conta passa por uma porta só, em
`src/service/autorizacao.py`:

```python
garantir(session, Permissao.GERIR_MEMBROS, conta_id, usuario.id)
```

| Permissão | Quem passa |
|---|---|
| `VER_CONTA` | qualquer membro |
| `GERIR_CONTA` | proprietário |
| `GERIR_MEMBROS` | proprietário |
| `GERIR_REGRAS` | proprietário |
| `LANCAR_CREDITO` / `LANCAR_DEBITO` | membro; ou promovido, se a política da conta for `promovidos` |

A chamada declara a **intenção** ("gerir membros"), não o mecanismo ("ser
proprietário"). Quem decide como a intenção é satisfeita é o módulo, então
mudar a regra é mudar um lugar só.

**Não-membro recebe 404, não 403** — RFC 9110 §15.5.4 permite esconder a
existência do recurso, e confirmar que a conta existe já seria informação.

### Três checagens ficam fora da porta

Não por descuido; forçá-las na mesma assinatura pioraria o código.

- **`garantir_proprio_usuario`** é outro eixo ("sou eu mesmo") e não
  envolve conta nenhuma.
- **`garantir_acesso_a_transacao`** resolve a conta a partir da transação.
  O 404 precisa falar da *transação*: dizer "conta X não encontrada"
  entregaria o id da conta dona de um lançamento invisível ao usuário.
- **Direito a voto** depende do `quem_vota` da regra da decisão, não do
  vínculo com a conta. Está em `ServiceDecisoes` e precisaria da decisão
  na assinatura, não da conta.

### A varredura que protege tudo isso

`tests/test_autorizacao.py` tem uma tabela com **todos** os endpoints de
conta e a permissão que cada um exige, e confere as duas bordas: estranho
leva 404 em tudo, membro comum leva 403 no que é do proprietário.

Existe por um motivo específico: os testes de funcionalidade pegam um
endpoint que *para* de autorizar, mas não pegam um que passa a autorizar
**de menos**. Trocar `GERIR_MEMBROS` por `VER_CONTA` numa linha abriria a
conta e nada mais acusaria.

Um quarto teste vigia a própria tabela: endpoint novo sem linha nela faz o
teste falhar. A lista de rotas sai do OpenAPI, e não de `app.routes` —
nesta versão do FastAPI os routers incluídos ficam aninhados em
`_IncludedRouter`, e usar `app.routes` faria o guarda passar comparando
conjunto vazio com conjunto vazio.

### O que o cliente precisa fazer

1. Enviar as requisições com as credenciais (`credentials: "same-origin"`).
2. Copiar o cookie `…gefi_csrf` para o cabeçalho `X-CSRF-Token` em todo
   POST, PUT e DELETE. GET não precisa (RFC 9110 §9.2.1).
3. Tratar 401 como "sessão acabou, volte ao login". Não há renovação a
   tentar.

## Requisitos

- Python 3.14
- PostgreSQL 16
- Docker e Docker Compose (para o banco local)

## Subir em desenvolvimento

```bash
docker compose up -d                       # Postgres
python -m venv venv
./venv/bin/pip install -r requirements.txt
./venv/bin/python -m uvicorn src.main:app --reload
```

Não é preciso rodar o Alembic: a aplicação migra o banco sozinha no startup
(veja [Migrações](#migrações)). Documentação interativa em `/docs`.

Na primeira subida um usuário padrão é criado:

```
admin@gefi.dev / GefiDev@12345
```

É credencial de desenvolvimento. Em produção, defina `SEED_USUARIO_SENHA`
ou desligue o seed com `SEED_HABILITADO=0`.

## Dados de demonstração

O `bootstrap` cria só o usuário padrão e as regras predefinidas — o mínimo
para a API subir. Para ter volume de teste (gente, contas compartilhadas,
lançamentos, projetos e votação), há um comando à parte:

```bash
python -m src.demo            # cria, idempotente
python -m src.demo --limpar   # remove só o que ele criou
```

Não roda no startup de propósito: volume de teste não deve nascer sozinho
num ambiente que pode ser o de produção.

Cria quatro pessoas (senha `Gefi@Demo123`) e três contas, cada uma
exercitando um arranjo diferente:

| Conta | Para quê |
|---|---|
| Casa da Ana e do Bruno | doméstica, política `todos`; tem uma decisão **aprovada** que reserva R$ 3.200 para o projeto da geladeira |
| Viagem do grupo | quatro decisores e uma votação **aberta** com 3 de 4 votos — o Diego ainda não votou |
| Ateliê da Carla | política `promovidos`; o Diego é membro **sem** poder lançar, para ver a recusa |

A conta da casa existe para o `reservado` não ficar zerado na tela.
Reserva não sai do `valor_alvo` do projeto: sai da soma das opções
vencedoras de decisões aprovadas que apontam para projetos abertos — sem
uma decisão aprovada, toda conta mostraria reservado zero.

## Variáveis de ambiente

Ficam no `.env` na raiz. Os valores abaixo são os padrões do código — o que
não estiver definido assume o padrão.

### Banco

| Variável | Padrão | Observação |
|---|---|---|
| `POSTGRES_USER` | `gefi` | |
| `POSTGRES_PASSWORD` | `gefi` | trocar em produção |
| `POSTGRES_DB` | `gefi` | |
| `POSTGRES_HOST` | `localhost` | |
| `POSTGRES_PORT` | `5432` | |

### Sessão e senha

| Variável | Padrão | Observação |
|---|---|---|
| `SESSAO_DURACAO_MINUTOS` | `30` | inatividade; desliza com o uso |
| `SESSAO_VIDA_MAXIMA_HORAS` | `12` | teto absoluto: o deslize não ultrapassa |
| `MAX_SESSOES_POR_USUARIO` | `10` | ao passar, a sessão mais antiga é revogada |
| `BCRYPT_ROUNDS` | `12` | custo do hash de senha |

### Cookie

| Variável | Padrão | Observação |
|---|---|---|
| `COOKIE_SECURE` | `1` | **manter 1 em produção**; com 0 o cookie sai sem `Secure` e sem o prefixo `__Host-` |
| `COOKIE_SAMESITE` | `lax` | `strict` quebraria o link de confirmação vindo do e-mail |
| `ORIGENS_PERMITIDAS` | vazio | lista separada por vírgula; vazio = confere só o token CSRF |

`COOKIE_SECURE=0` existe para o desenvolvimento sobre `http://localhost`,
onde o navegador não guardaria um cookie `Secure`. Em produção, com 0, a
sessão trafegaria em claro.

### Força bruta

| Variável | Padrão | Observação |
|---|---|---|
| `MAX_TENTATIVAS_LOGIN` | `5` | erros até a primeira trava temporária |
| `BLOQUEIO_TEMPORARIO_BASE_SEG` | `60` | duração da primeira trava; dobra a cada erro |
| `BLOQUEIO_TEMPORARIO_MAX_SEG` | `900` | teto da trava temporária |
| `MAX_TENTATIVAS_BLOQUEIO` | `10` | erros até o bloqueio permanente |

A trava temporária se solta sozinha; o bloqueio permanente só sai pela
redefinição de senha confirmada por e-mail. O limiar permanente é alto de
propósito: bloqueio permanente barato vira arma de negação de serviço
contra quem só precisa saber o seu endereço.

### Limite de requisições

| Variável | Padrão | Janela |
|---|---|---|
| `LIMITE_LOGIN_IP` | `20` | 15 min |
| `LIMITE_LOGIN_CONTA` | `5` | 15 min (zera no login correto) |
| `LIMITE_EMAIL_IP` | `5` | 1 h |
| `LIMITE_EMAIL_CONTA` | `3` | 1 h |
| `LIMITE_CADASTRO_IP` | `10` | 1 h |
| `LIMITES_HABILITADOS` | `1` | desligar só em teste |

O contador vive no Postgres (tabela `LIMITE_TAXA`), não em memória: com
mais de um worker uvicorn, um contador em processo seria um contador por
processo. Migre para Redis se o volume pedir.

> **Atrás de proxy reverso**, suba o uvicorn com
> `--proxy-headers --forwarded-allow-ips=<ip do proxy>`. Sem isso o limite
> por IP conta o IP do proxy — ou seja, todo mundo divide o mesmo balde.
> A aplicação **não** lê `X-Forwarded-For` na mão, justamente porque o
> cabeçalho é forjável por quem fala direto com ela.

### Login com Google

| Variável | Padrão | Observação |
|---|---|---|
| `GOOGLE_CLIENT_ID` | vazio | **obrigatório** para `/auth/google` |
| `GOOGLE_TOLERANCIA_RELOGIO_SEG` | `10` | folga de relógio na validação do token |

Sem `GOOGLE_CLIENT_ID` a aplicação sobe normalmente e apenas `/auth/google`
responde `503`. Isso é proposital: o client id é o que valida a *audience* do
ID Token, e sem ele um token emitido para outro aplicativo seria aceito.

### Produção (só o compose de produção usa)

| Variável | Observação |
|---|---|
| `DOMINIO` | o domínio do certificado e do `server_name` |
| `EMAIL_ACME` | para onde o Let's Encrypt avisa de expiração |

`COOKIE_SECURE`, `APP_BASE_URL` e `ORIGENS_PERMITIDAS` são definidos pelo
próprio `docker-compose.prod.yml` a partir de `DOMINIO`, e sobrescrevem o
que estiver no `.env`.

### Confirmação de e-mail

| Variável | Padrão | Observação |
|---|---|---|
| `CONFIRMACAO_EMAIL_VALIDADE_HORAS` | `24` | validade do link de confirmação |
| `REDEFINICAO_VALIDADE_HORAS` | `1` | validade do link de redefinição |
| `APP_BASE_URL` | `http://localhost:8000` | usado para montar o link |
| `EMAIL_ARQUIVO` | `var/emails.log` | caixa de saída simulada |

A redefinição vence bem antes da confirmação: 24 h é tolerável para
"confirme seu endereço", mas é janela demais para uma chave que troca a
senha de quem a apresentar.

### Expurgo de tokens

| Variável | Padrão | Observação |
|---|---|---|
| `TOKENS_RETENCAO_DIAS` | `1` | quanto tempo guardar token morto |
| `LIMPEZA_INTERVALO_MINUTOS` | `60` | de quanto em quanto a aplicação dispara |

### Usuário padrão

| Variável | Padrão |
|---|---|
| `SEED_HABILITADO` | `1` |
| `SEED_USUARIO_EMAIL` | `admin@gefi.dev` |
| `SEED_USUARIO_SENHA` | `GefiDev@12345` |
| `SEED_USUARIO_NOME` | `Admin` |
| `SEED_USUARIO_ULTIMO_NOME` | `Gefi` |

## Produção: nginx + TLS

```
              :80  ─── redireciona para :443 (exceto o desafio ACME)
navegador ──► nginx ──► /api/*  ──► uvicorn (rede interna, sem porta no host)
              :443      /*      ──► SPA compilado (arquivos estáticos)
```

**Mesma origem, de propósito.** O SPA e a API saem do mesmo host e da
mesma porta, então não existe CORS para configurar, não há preflight e o
cookie não precisa de `SameSite=None`. É o mesmo arranjo que o proxy do
Vite simula em desenvolvimento — o código do frontend é idêntico nos dois.

| Arquivo | Para quê |
|---|---|
| `Dockerfile` | imagem da API |
| `deploy/Dockerfile.web` | compila o SPA e o serve pelo nginx |
| `deploy/nginx/app.conf.template` | a configuração; `${DOMINIO}` é expandido na subida |
| `docker-compose.prod.yml` | db + api + nginx + renovação do certificado |
| `deploy/tls-inicial.sh` | emite o primeiro certificado |
| `deploy/tipos-api.sh` | gera `schema.d.ts` (necessário antes do build) |

### Primeira subida

```bash
# 1. DNS do domínio já apontando para esta máquina, portas 80 e 443 abertas
# 2. No .env: DOMINIO, EMAIL_ACME, POSTGRES_PASSWORD, SEED_USUARIO_SENHA
deploy/tipos-api.sh                        # gera os tipos do frontend
LE_TESTE=1 deploy/tls-inicial.sh           # ensaio contra o staging
deploy/tls-inicial.sh                      # certificado de verdade
docker compose -f docker-compose.prod.yml up -d --build
```

O `tls-inicial.sh` existe por causa de um círculo: o nginx não sobe na 443
sem certificado, e o Let's Encrypt não emite certificado sem o nginx
respondendo na 80. O script quebra isso com um certificado temporário,
sobe o nginx, pede o definitivo e recarrega.

> Use `LE_TESTE=1` enquanto ajusta. O Let's Encrypt limita a **5
> certificados por domínio por semana**, e 5 falhas por hora bloqueiam a
> conta por uma hora. O staging não conta para essas cotas.

Renovação é automática: o contêiner `certbot` tenta a cada 12 h (só age
faltando menos de 30 dias) e o nginx recarrega a cada 6 h para pegar o
arquivo novo, sem derrubar conexão.

### O que a configuração garante

- **TLS 1.3 com 1.2 de piso** (RFC 8446). Abaixo disso não descemos: 1.0 e
  1.1 estão depreciados pela RFC 8996.
- **HSTS** `max-age=31536000; includeSubDomains` (RFC 6797).
- **O IP do cliente chega correto.** O nginx envia `X-Forwarded-For` e o
  uvicorn roda com `--proxy-headers`. Sem isso o limite por IP contaria
  todo mundo no mesmo balde — é a armadilha clássica desse arranjo.
- **Cabeçalhos de segurança sem duplicata.** Quem responde `/api` é a
  aplicação, que já emite CSP, HSTS, `nosniff`, `Referrer-Policy` e o
  `Cache-Control: no-store`. O nginx só acrescenta cabeçalho no conteúdo
  estático, que a aplicação não toca.
- **`/api/saude` responde 404 para fora.** É sonda do compose, não
  endpoint público.
- **A API não publica porta no host.** É essa ausência que torna seguro o
  `--forwarded-allow-ips=*`: na rede do compose, quem alcança a API é o
  nginx. Se um dia a porta for exposta, troque `*` pelo IP do proxy.

### Testar o caminho HTTPS sem Let's Encrypt

O `Secure` e o prefixo `__Host-` do cookie só existem sobre TLS, então o
fluxo normal de desenvolvimento (http) não exercita essa parte. Para
conferir antes de ir ao ar, sem tocar no Let's Encrypt:

```bash
deploy/tls-local.sh                                      # uma vez
docker compose -f docker-compose.local-tls.yml up -d --build
# https://localhost:8443  (aceite o aviso do certificado autoassinado)
```

Usa a **mesma** imagem e o **mesmo** template do nginx da produção, com um
certificado autoassinado no lugar do emitido. Não substitui o fluxo de
desenvolvimento: não tem hot reload e exige rebuild a cada mudança.

> Os três arquivos de compose fixam o `name` do projeto
> (`gefi-gestorfinanceiro`, `gefi-tls`, `gefi-prod`). Sem isso o nome
> sairia do diretório, os três cairiam no mesmo projeto, e subir o stack
> de TLS **substituiria** o banco de desenvolvimento — os dois têm um
> serviço chamado `db`.

## Migrações

O Alembic é a única fonte de verdade do schema. Não existe `create_all()` em
produção nem arquivo `.sql` avulso.

```bash
alembic upgrade head          # aplica tudo
alembic downgrade -1          # volta uma
alembic current               # revisão atual do banco
alembic check                 # models divergem das migrações?
alembic revision --autogenerate -m "descricao"
```

> **A migração `b4c7a1e9d032` apaga a tabela `SESSAO`.** É intencional: as
> sessões antigas foram emitidas para viajar em `Authorization: Bearer`, o
> transporte que essa versão abandona, e nenhuma delas tem o segredo CSRF
> que passou a ser obrigatório. Todo mundo precisa fazer login de novo
> depois do deploy.

Ao criar uma migração, confira o arquivo gerado antes de aplicar. O
autogenerate **não enxerga funções, triggers nem views** — a função
`limpar_tokens_expirados` está na migração inicial escrita à mão, e qualquer
objeto desse tipo precisa do mesmo cuidado.

### Migração automática no startup — cuidado em produção

Hoje `src/main.py` chama `aplicar_migracoes()` no `lifespan`, então subir a
API já migra o banco. É conveniente em desenvolvimento e **arriscado com mais
de uma instância**: se dois processos subirem juntos num banco desatualizado,
os dois tentam migrar ao mesmo tempo. O PostgreSQL serializa o DDL, então na
prática um aplica e o outro falha ou fica esperando — mas o modo de falha é
ruim e acontece exatamente durante o deploy.

Com uma instância só, não é problema.

**Ao escalar para múltiplas instâncias**, tire a migração do startup e rode
como passo separado do deploy:

1. Remova a chamada `aplicar_migracoes()` do `lifespan` em `src/main.py`.
2. Rode `alembic upgrade head` antes de subir os processos — como init
   container no Kubernetes, um `release phase` no Heroku, ou um passo do
   pipeline antes do rollout.

Alternativa, se quiser manter os dois modos: condicionar a chamada a uma
variável (`MIGRAR_NO_STARTUP`), ligada em desenvolvimento e desligada em
produção.

## Testes

```bash
pytest
```

São 247 testes. Rodam contra um banco separado (`gefi_test`), criado
automaticamente se não existir — o banco de desenvolvimento não é tocado. As
tabelas são recriadas no início da sessão e limpas entre os testes.

Nenhum teste precisa de rede nem de credencial do Google: a verificação do ID
Token é substituída por `monkeypatch`, e a lógica de vinculação de contas roda
de verdade contra o PostgreSQL.

O `conftest` define `COOKIE_SECURE=0` (o cliente de teste fala http e não
guardaria um cookie `Secure`) e `LIMITES_HABILITADOS=0` — o limitador é
ligado só nos testes que o medem, pela fixture `com_limites`.

A fixture `client` é um `Navegador`: um `TestClient` que copia o cookie de
CSRF para o cabeçalho, como a nossa página faria. Quem está medindo o
próprio CSRF usa a fixture `crua`. Cada usuário precisa do seu cliente
(`navegador_de`), porque a sessão vive num cookie e dois logins no mesmo
cliente derrubariam um ao outro.

Para apontar para outro banco de teste: `POSTGRES_DB_TESTE=outro_nome pytest`.

## Manutenção do banco

A regra de descarte de tokens vive no PostgreSQL, na função
`limpar_tokens_expirados(retencao interval)`. A aplicação a chama de hora em
hora, mas ela também pode ser acionada de fora:

```bash
python -m src.orm.manutencao          # via aplicação
```

```sql
SELECT * FROM limpar_tokens_expirados('1 day');   -- direto no banco
```

O corte é por "morto há mais de X", nunca por idade da linha — aumentar
`SESSAO_VIDA_MAXIMA_HORAS` não faz a limpeza apagar sessão viva.

Se quiser agendar dentro do banco, a imagem oficial `postgres:16` não traz
`pg_cron`. Seria preciso uma imagem própria:

```dockerfile
FROM postgres:16
RUN apt-get update && apt-get install -y postgresql-16-cron
CMD ["postgres", "-c", "shared_preload_libraries=pg_cron", \
     "-c", "cron.database_name=gefi"]
```

```sql
CREATE EXTENSION pg_cron;
SELECT cron.schedule('expurgo-tokens', '0 3 * * *',
                     $$SELECT limpar_tokens_expirados()$$);
```

As duas camadas convivem sem conflito: o `DELETE` é idempotente.
