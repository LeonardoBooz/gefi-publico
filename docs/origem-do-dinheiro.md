# Origem do dinheiro e depósitos de valor

Regra: **dinheiro não aparece do nada.** Todo valor que entra num caixa por
contribuição, ou que vai para um depósito de valor, tem um lançamento de
origem.

## Dois jeitos de ter origem

| Jeito | Quando | O que acontece |
|---|---|---|
| **Apontar** | A saída já está na conta: lançada à mão ou vinda do extrato | O lançamento existente passa a ser a origem. Nada é criado. |
| **Espelhar** | Ainda não há o que apontar | O Gefi cria o lançamento, marcado como criado por ele (`repasse` ou `deposito`). |

Um lançamento é origem de **um** movimento só. A lista de quem ocupa
lançamentos fica em `src/service/origem.py` (`vinculador`).

### O furo do espelho, e como fecha

Se o Gefi criou a saída e depois o extrato traz o mesmo débito, o dinheiro
sairia duas vezes. A importação procura, antes de criar uma linha, um
lançamento criado pelo Gefi na mesma conta, com mesmo sentido, mesmo valor,
data a até 7 dias de distância e sem identificador externo. Se encontra,
**adota**: o lançamento ganha a digital e a data do banco, e nada novo
entra. A prévia mostra essas linhas como "conciliadas".

## Contribuição de caixa

- Ao **declarar**, a pessoa pode apontar uma saída de Minhas finanças
  (`origem_id`). A tela sugere as saídas dos últimos 120 dias, com as do
  valor devido primeiro.
- Ao **confirmar**, a tesouraria lança a entrada no caixa. Sem origem
  apontada, o Gefi cria também a saída em Minhas finanças de quem pagou,
  com a data da declaração.
- **Contestar** solta a origem apontada, para a declaração corrigida.
- Só a própria pessoa aponta. A tesouraria nunca vê a conta pessoal de
  ninguém.
- Apagar a própria saída é direito da pessoa: o pagamento perde a origem
  (`SET NULL`), mas o caixa continua com o que recebeu.

## Depósitos de valor

Poupança, fundo, aplicação ou título. **Não é lançamento**: é um objeto
próprio (`DEPOSITO`) com movimentos (`MOVIMENTO_DEPOSITO`).

| Movimento | Na conta | No depósito |
|---|---|---|
| **Aporte** | uma saída (apontada ou criada) | soma |
| **Resgate** | uma entrada (apontada ou criada) | subtrai, até o saldo |
| **Atualização** | nada | o saldo passa a ser o que o banco mostra |

- O **montante inicial é o primeiro aporte**: criar um depósito exige o
  valor ou a saída de onde ele veio.
- O **rendimento** é derivado: saldo − (aportes − resgates). Ninguém lança
  rendimento. A pessoa informa o saldo de tempos em tempos.
- O lançamento de um aporte ou resgate **não se apaga nem muda de valor**
  pela tela de lançamentos (`RESTRICT` no banco e 409 no serviço).
  Desfaz-se pelo depósito: só o movimento mais recente, e nunca o
  montante inicial.
- **Encerrar** exige saldo zero: o dinheiro precisa voltar para a conta
  antes.
- **Excluir** (registro por engano) apaga o depósito e os lançamentos que
  o Gefi criou e o extrato ainda não adotou. Lançamentos apontados ficam.
- Existe na conta pessoal e nos caixas. Ver é de qualquer membro. Mexer é
  da tesouraria (`Permissao.MOVIMENTAR`); na conta pessoal, do dono.

### Lançamento existente como aporte, e débito automático

- Qualquer saída livre pode virar aporte (e entrada livre, resgate) depois
  de lançada: pela tela de lançamentos ("Marcar como aporte") ou pelo
  depósito. É o mesmo `POST /depositos/{id}/movimentos` com `origem_id`.
- O depósito pode ter um **texto de reconhecimento** (`reconhecer`, ex.:
  "COTA CAPITAL"). Na importação, cada linha nova cuja descrição contém o
  texto (sem diferença de maiúscula ou acento) vira aporte (saída) ou
  resgate (entrada) desse depósito. A prévia já mostra isso. É o caso da
  cooperativa que debita cota de capital e aplicação todo mês.
- Entre dois depósitos que reconhecem a mesma linha, vence o texto mais
  longo. Resgate maior que o saldo fica solto, para a pessoa decidir.
- "Procurar nos lançamentos" (`POST /depositos/{id}/reconhecer`) aplica o
  texto ao que já foi importado. Criar um depósito só com o texto, sem
  valor inicial, usa os débitos já importados como montante inicial; sem
  nenhum, a criação é recusada.
