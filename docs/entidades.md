# Entidades, vínculo de contas e API para empresas

Decidido em 13/12/2026.

## O problema

Uma pessoa usa o Gefi por conta própria. A empresa dela também quer usar,
com o e-mail corporativo, e precisa gerir de uma vez o acesso e as
permissões de várias contas. A pessoa quer ver as duas coisas sem sair e
entrar de novo, e a empresa não pode enxergar nada da vida pessoal dela.

## Entidade

A entidade é a empresa: um nome e um **domínio** (`empresa.com.br`).

- **Prova do domínio por DNS.** Quem cria a entidade precisa ter uma conta
  com e-mail confirmado nesse domínio. O Gefi gera um código e a empresa
  publica o registro TXT `_gefi.empresa.com.br` com o valor
  `gefi-verificacao=<código>`. Só depois de conferido o domínio vale.
  Domínios de e-mail gratuitos (gmail.com, outlook.com…) não podem virar
  entidade.
- **Quem entra.** Toda conta com e-mail confirmado do domínio aparece na
  entidade como **pendente**. Um administrador aprova (ativa), recusa ou,
  depois, suspende. Enquanto pendente ou suspensa, a conta corporativa
  não entra no Gefi; a pessoa vê o motivo.
- **Papéis.** `administrador` (aprova, suspende, gere papéis, caixas e
  chaves de API) e `membro`.
- **Caixas da empresa.** Um caixa pode pertencer à entidade. Os
  administradores da entidade gerem os membros desses caixas em lote
  (dar e tirar acesso de várias pessoas de uma vez).

## Duas contas vinculadas

A conta pessoal é só da pessoa; a corporativa é da empresa.

- Na conta pessoal, a pessoa informa o **e-mail corporativo inteiro**. O
  Gefi manda um link para esse endereço; abrir o link prova que a pessoa
  tem aquela caixa de e-mail e cria o vínculo. Se ainda não existe conta
  com esse e-mail, ela nasce ali, já confirmada.
- **A troca é de mão única: da pessoal para a corporativa.** Quem
  controla o e-mail corporativo (a TI da empresa, por exemplo) pode
  redefinir a senha da conta corporativa; se o vínculo deixasse ir da
  corporativa para a pessoal, a TI entraria na vida pessoal de alguém.
- A empresa nunca vê a conta pessoal, nem que ela existe.
- Suspensa pela empresa, a conta corporativa deixa de abrir pela troca;
  o vínculo some se qualquer lado desfizer.

## API para empresas (`src/api/`)

Pasta própria, separada da API do app, versionada (`/v1`).

- **Chaves por entidade**, criadas por um administrador, com escopos:
  `leitura` (contas, lançamentos, resumo) e `lancamentos` (enviar
  lançamentos). Guardamos só o resumo (sha256) da chave; ela aparece
  inteira uma vez, na criação. Dá para revogar.
- Uma chave só enxerga os **caixas da entidade**. Nada pessoal, nunca.
- Envio de lançamentos com chave de idempotência, para o sistema da
  empresa (ERP, cartão corporativo) poder reenviar sem duplicar.
- Webhooks ficam para uma próxima etapa.

## Onde está no código

- Modelos: `ENTIDADE`, `MEMBRO_ENTIDADE`, `VINCULO_CONTA`, `CHAVE_API`,
  `ENVIO_API`, `CONTA.entidade_id`, `SESSAO.veio_de` (migração `d5f7b9c1e306`).
- Regras: `src/service/entidades.py`. O portão do login é
  `entidades.bloqueio`, chamado em `ServiceSessoes._liberar`.
- Rotas do app: `src/controller/entidade_router.py` (`/entidades/...`).
- API para empresas: `src/api/` (`/v1/caixas`, `/v1/caixas/{id}/lancamentos`
  GET e POST, `/v1/caixas/{id}/resumo`). Limite por chave em
  `LIMITE_API_CHAVE` (padrão 120 por minuto).
- Tela: `frontend/src/empresa/` (rota `/empresa`, confirmação em `/vincular`).

## Segurança, em uma lista

- O link do vínculo só vale aberto **logado na conta pessoal que pediu**.
  Sem isso, bastaria pedir o vínculo com o e-mail de outra pessoa e esperar
  que ela clicasse.
- A volta da corporativa para a pessoal só existe numa sessão aberta pela
  troca (`SESSAO.veio_de`). Quem entra na corporativa pela senha dela não
  tem caminho até a pessoal.
- Verificar o domínio, suspender ou recusar alguém encerra as sessões
  abertas na hora.
- Lançamento enviado pela API fica com origem `api` e autor = quem criou a
  chave.
