# Redesenho: conta pessoal, caixas, papéis e contribuição

Proposta para aprovação, antes de qualquer código. Implementado em fases na
branch `desenv`, com cada fase testada e funcionando por si.

## Por que mudar

Problemas que existem hoje:

- **Não existe "meu dinheiro".** Tudo é "conta", e a importação de extrato
  exige escolher uma conta. Quem quer só organizar as próprias finanças
  precisa criar uma conta compartilhada consigo mesmo.
- **Papéis demais e confusos.** Cada vínculo tem quatro marcas
  (proprietário, decisor, pode creditar, pode debitar), que se combinam
  com duas políticas da conta (quem credita, quem debita). São 16
  combinações por pessoa. Ninguém sabe dizer de cabeça quem pode o quê.
- **Reservar dinheiro para um projeto exige votação.** Hoje a única forma
  de pôr dinheiro num projeto é uma decisão aprovada cuja opção aponta
  para ele. Guardar R$ 50 para a viagem vira uma assembleia.
- **As regras de decisão são um motor de 4 eixos exposto cru.** Quem vota,
  como se apura, o que valida e o que fazer no prazo. É poderoso, mas é a
  primeira coisa que alguém vê ao criar uma conta.
- **Não há contribuição.** O caso mais comum de dinheiro compartilhado
  (república, casal, grupo de viagem, família) é "cada um põe R$ X por mês",
  e o Gefi não tem isso.

## Os conceitos novos

### Conta pessoal: "Minhas finanças"

- Cada usuário tem **exatamente uma**. Ela é criada no cadastro (por senha
  ou pelo Google), e a migração cria uma para quem já existe.
- **Só o dono vê.** Não aceita membros nem convites, e não tem decisões nem
  contribuições.
- **Recebe as importações de extrato por padrão.** O extrato do banco é da
  pessoa, não do grupo.
- Tem projetos (metas pessoais), com reserva direta e sem votação.
- Não pode ser excluída. Some junto com a exclusão do usuário.

### Caixa compartilhado

- É o que hoje se chama "conta". O nome muda porque "conta" confunde com
  conta bancária, e "caixa" diz o que é: dinheiro de um grupo.
- Tem membros com papel, contribuição opcional, projetos e decisões.

No banco, as duas coisas continuam na tabela `CONTA`, com uma coluna nova
`tipo` (`pessoal` ou `caixa`). Assim lançamentos, categorias, projetos e
importação continuam funcionando sem duplicar código.

### Três papéis

Substituem as quatro marcas e as duas políticas.

| Ação | Membro | Tesoureiro | Administrador |
|---|:-:|:-:|:-:|
| Ver o caixa, os lançamentos e os projetos | ✓ | ✓ | ✓ |
| Propor decisão e votar (conforme a regra) | ✓ | ✓ | ✓ |
| Declarar a própria contribuição | ✓ | ✓ | ✓ |
| Criar categoria | ✓ | ✓ | ✓ |
| Lançar entradas e saídas, importar extrato | conforme o caixa¹ | ✓ | ✓ |
| Confirmar ou contestar contribuições | | ✓ | ✓ |
| Reservar e liberar dinheiro de projetos, concluir projetos | | ✓ | ✓ |
| Convidar, remover membros, mudar papéis | | | ✓ |
| Configurar contribuição, regras, renomear e excluir o caixa | | | ✓ |

¹ **Quem lança é configurável por caixa** (decidido em 09/12): "só a
tesouraria" (padrão: o membro contribui, propõe e vota) ou "todos os
membros" (república ou família em que cada um registra o que gastou).
É a única política que sobra. As duas atuais (quem credita e quem
debita) viram uma só.

Regras:

- O caixa sempre tem pelo menos um administrador. O último não pode sair
  nem ser rebaixado.
- Quem cria o caixa é administrador.
- O convite já diz o papel.
- **Casal ou sócios com poderes iguais:** os dois são administradores.

No código, a porta única `garantir(session, Permissao.X, ...)` continua
existindo. Só a tabela por trás dela muda: em vez de consultar marcas e
políticas, ela consulta o papel. O teste que varre todas as rotas
(`test_autorizacao.py`) ganha a matriz acima.

### Contribuição

O administrador liga a contribuição no caixa:

- **valor mensal**, igual para todos por enquanto (valores diferentes por
  membro ficam para depois, como combinado);
- **dia de vencimento**, de 1 a 28;
- **mês de início**.

São duas tabelas:

- **`CONTRIBUICAO`**: o que cada membro deve em cada mês (membro,
  competência, valor devido). O valor devido é copiado no momento em que a
  linha é criada, para que mudar o valor depois não reescreva o passado.
  As linhas do mês são criadas quando alguém abre o caixa, sem tarefa
  agendada.
- **`PAGAMENTO_CONTRIBUICAO`**: cada pagamento declarado ou registrado. Um
  mês pode ter vários (pagou metade agora, metade depois).

Fluxo:

```
membro declara "paguei R$ 200"          tesoureiro confere o extrato do caixa
 (pode apontar o PIX da conta    ──▶     ├─ Confirmar (valor recebido, padrão = declarado)
  pessoal como comprovante)              │    └─ gera a ENTRADA no caixa automaticamente
                                         └─ Contestar (motivo obrigatório)
                                              └─ membro vê o motivo e pode declarar de novo
```

- O **tesoureiro também pode registrar direto** um pagamento feito em
  dinheiro, sem declaração. Nesse caso o pagamento já nasce confirmado.
- **A situação do mês é calculada** pela soma do que foi confirmado:
  `em dia`, `parcial (falta R$ X)`, `aguardando confirmação` ou `atrasado`
  (depois do vencimento).
- **Todos pagam**, inclusive tesoureiros e administradores (decidido em
  09/12): papel diz o que a pessoa pode fazer, não quanto ela paga.
- **Quem entra depois começa a dever a partir do mês que o administrador
  escolher no convite** (decidido em 09/12). O padrão sugerido é o mês
  seguinte. Fica guardado no vínculo (`MEMBROS.contribui_desde`) e pode
  ser ajustado depois pelo administrador.
- **Quem confirma o próprio pagamento** (tesoureiro único, por exemplo)
  pode, mas fica marcado como "autoconfirmado" para todos verem.
- Telas:
  - **para o membro:** "minha contribuição" (o que devo, histórico, botão
    declarar);
  - **para o tesoureiro:** a fila "a confirmar" e o quadro do mês, com
    quem pagou e quem falta.
- E-mails:
  - para o tesoureiro, quando alguém declara;
  - para o membro, quando é contestado;
  - para o membro, um lembrete perto do vencimento (pode ficar para
    depois).

### Reserva direta em projeto

- Uma tabela nova, `RESERVA` (projeto, valor positivo para reservar ou
  negativo para liberar, quem fez, quando, decisão de origem opcional).
  **O valor reservado num projeto é a soma das suas reservas.**
- Tesoureiro e administrador reservam direto. Na conta pessoal, o dono.
- Opção no caixa: **"reservas acima de R$ X precisam de votação"**. Acima
  do limite, o botão "Reservar" abre uma decisão, e a aprovação gera a
  reserva.
- As decisões já aprovadas que hoje destinam valor a projetos viram
  linhas de `RESERVA` na migração, então nada se perde.
- A conclusão de projeto continua como está (exigir o alvo e o que fazer
  quando passa do reservado).

### Decisões em linguagem humana

Ao criar o caixa ou uma decisão, escolhe-se uma de três opções:

1. **"A maioria decide"**: todos votam e vence a maioria. Se o prazo
   vencer, vale a maioria de quem votou.
2. **"Todos precisam concordar"**: unanimidade. Se o prazo vencer, a
   proposta é rejeitada.
3. **"Os administradores decidem"**: só administradores votam, e vence a
   maioria.

Embaixo, um link **"Avançado"** abre o motor de 4 eixos que existe hoje,
sem perder nada.

Na prática, as três opções são regras predefinidas, que o sistema já
semeia. Muda o seguinte:

- "quem vota" deixa de ter `decisores`, porque o papel de decisor deixa de
  existir;
- `proprietarios` passa a se chamar `administradores`;
- a interface mostra as três frases no lugar da lista de regras.

## Migração dos dados existentes

Produção estreou em 09/12 com pouquíssimos dados, então este é o momento
barato.

- As contas existentes viram `tipo = caixa`, e cada usuário ganha a sua
  conta pessoal.
- Papéis:
  - quem era proprietário vira **administrador**;
  - caixa com política "todos" nas duas pontas vira `quem_lanca = todos`, e
    os membros continuam lançando sem precisar de outro papel;
  - caixa com política "promovidos" vira `quem_lanca = tesouraria`, e quem
    tinha a marca de poder lançar vira **tesoureiro**;
  - o resto vira **membro**.
- Os convites pendentes ganham o papel equivalente.
- As decisões aprovadas com projeto viram `RESERVA`.
- As colunas antigas (`decisor`, `pode_creditar`, `pode_debitar`,
  `quem_credita` e `quem_debita`) saem numa migração seguinte, depois de a
  nova estar validada.

## Fases

Cada fase é um commit testado na `desenv`, utilizável por si.

1. **Conta pessoal.** (feita)
   - Coluna `tipo`, criação no cadastro, no Google e na migração.
   - "Minhas finanças" no menu.
   - A importação passa a mirar a conta pessoal por padrão.
   - Bloqueio de membros e convites na pessoal.
2. **Papéis.** (feita)
   - Coluna `papel` e nova matriz do `garantir`.
   - `quem_lanca` (`tesouraria` ou `todos`) no lugar de `quem_credita` e
     `quem_debita`.
   - Convite com papel e tela de membros.
3. **Contribuição.** (feita; trocou de lugar com a reserva direta, que
   não é pré-requisito dela)
   - Configuração, tabelas, declarar, confirmar e contestar, registrar
     direto.
   - `contribui_desde` no convite e no vínculo.
   - Telas do membro e do tesoureiro, e e-mails de declaração e de
     contestação. O lembrete de vencimento fica para depois.
4. **Reserva direta.** (feita)
   - `RESERVA`, reservar e liberar, limite para votação.
   - Migração das decisões aprovadas.
   - Acima do limite, pedir a reserva abre sozinho a decisão "Reservar
     R$ X / Não reservar"; a aprovação grava a reserva, assinada por quem
     pediu.
5. **Decisões simplificadas.**
   - As três frases, o "Avançado" e a limpeza das colunas antigas.
   - "Caixas" no lugar de "Contas" nos textos da interface (saiu da fase
     2: "conta" também é a conta do usuário, e cada texto pede revisão).

## Fica para depois

- Valores de contribuição diferentes por membro, ou isenções.
- Marcar uma saída da conta pessoal como "contribuição para o caixa X" e
  isso gerar a declaração sozinho. A fase 4 já deixa o vínculo pronto
  (comprovante apontando para a transação).
- Transferência entre a conta pessoal e o caixa como um único movimento.
- Notificações push no app instalado.
