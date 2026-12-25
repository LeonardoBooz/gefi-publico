"""Os exemplos da página inicial, só como dados.

Quem visita entra sempre como a pessoa 0 (Alex). As outras pessoas são
fictícias e nascem junto, para os caixas terem com quem dividir, votar e
contribuir. Datas são relativas a hoje, para o exemplo nunca envelhecer:

- um inteiro é "há N dias";
- ("mes", k, dia) é o dia `dia` do mês atual + k (k=0 este mês, -1 o
  anterior). No mês atual o dia nunca passa de hoje, então dá para pôr um
  gasto "no começo deste mês" e outro "no mesmo período do mês passado" e
  o Gefi ter o que comparar.

Alertas usam `em_dias` (daqui a N dias), para estarem sempre por vir.
Em comentários, "{@n}" vira a menção à pessoa n (o apelido muda a cada
exemplo).
"""

from dataclasses import dataclass, field

Quando = int | tuple[str, int, int]


@dataclass(frozen=True)
class Lanc:
    quando: Quando
    descricao: str
    valor: str
    credito: bool = False
    categoria: str = ""
    quem: int = 0


@dataclass(frozen=True)
class ProjetoEx:
    nome: str
    alvo: str | None
    reservado: str = "0"
    descricao: str = ""


@dataclass(frozen=True)
class DecisaoEx:
    titulo: str
    opcoes: tuple[str, ...]
    # Quem já votou: pessoa -> preferências (índices de `opcoes`).
    votos: dict[int, tuple[int, ...]] = field(default_factory=dict)
    descricao: str = ""
    dias: int = 7
    proposta_por: int = 0


@dataclass(frozen=True)
class AlertaEx:
    titulo: str
    modelo: str
    em_dias: int
    repeticao: str = "anual"
    antecedencias: tuple[int, ...] = (7, 1, 0)
    valor: str | None = None
    # Quanto já está guardado no projeto do alerta (cria o projeto).
    guardado: str | None = None
    tarefas: tuple[str, ...] = ()
    feitas: tuple[int, ...] = ()
    textos: tuple[str, ...] = ()
    # Aniversário de algo que começou há N anos (casamento em 2022...).
    desde_anos: int = 0
    descricao: str = ""


@dataclass(frozen=True)
class ComentarioEx:
    # ("lancamento" | "decisao" | "projeto", índice na tupla do caixa).
    alvo: tuple[str, int]
    quem: int
    texto: str
    # Pessoa -> emoji, no comentário.
    reacoes: dict[int, str] = field(default_factory=dict)


@dataclass(frozen=True)
class DepositoEx:
    nome: str
    tipo: str
    instituicao: str
    textos: tuple[str, ...]
    inicial: str
    # Há quantos dias foi o primeiro aporte e o saldo que o banco mostra hoje.
    ha_dias: int = 90
    saldo: str | None = None


@dataclass(frozen=True)
class CaixaEx:
    nome: str
    # Pessoa -> papel. A criadora vira administradora sozinha.
    membros: dict[int, str]
    criador: int = 0
    quem_lanca: str = "tesouraria"
    lancamentos: tuple[Lanc, ...] = ()
    projetos: tuple[ProjetoEx, ...] = ()
    decisoes: tuple[DecisaoEx, ...] = ()
    # (valor, dia de vencimento): cobrada desde o mês passado.
    contribuicao: tuple[str, int] | None = None
    # Mês atual: quem já pagou ("confirmado") ou declarou ("declarado").
    pagamentos: dict[int, str] = field(default_factory=dict)
    reserva_votacao_acima: str | None = None
    # Plano do ano: categoria -> limite.
    plano: dict[str, str] = field(default_factory=dict)
    alertas: tuple[AlertaEx, ...] = ()
    comentarios: tuple[ComentarioEx, ...] = ()


@dataclass(frozen=True)
class Cenario:
    id: str
    titulo: str
    descricao: str
    pessoas: tuple[tuple[str, str], ...]
    pessoal: tuple[Lanc, ...] = ()
    projetos_pessoais: tuple[ProjetoEx, ...] = ()
    caixas: tuple[CaixaEx, ...] = ()
    # Onde a pessoa cai: "pessoal" ou o índice do caixa.
    destino: str | int = "pessoal"
    plano_pessoal: dict[str, str] = field(default_factory=dict)
    alertas_pessoais: tuple[AlertaEx, ...] = ()
    depositos: tuple[DepositoEx, ...] = ()
    # Meses já fechados: (quantos meses atrás, nota).
    fechados: tuple[tuple[int, str], ...] = ()


ALEX = ("Alex", "Martins")

SALARIO = (
    Lanc(("mes", -1, 5), "Salário", "5800.00", True, "Salário"),
    Lanc(("mes", 0, 5), "Salário", "5800.00", True, "Salário"),
)

def _meses_anteriores(de: int, ate: int) -> tuple[Lanc, ...]:
    """A rotina dos meses de antes: o painel do ano precisa de história."""
    saida: list[Lanc] = []
    for k in range(de, ate + 1):
        variacao = (k * 37) % 90  # os meses não são iguais
        saida += [
            Lanc(("mes", k, 5), "Salário", "5800.00", True, "Salário"),
            Lanc(("mes", k, 6), "Aluguel", "1650.00", False, "Moradia"),
            Lanc(("mes", k, 3), "Mercado", f"{560 + variacao}.00", False, "Alimentação"),
            Lanc(("mes", k, 18), "Mercado", f"{330 + variacao}.00", False, "Alimentação"),
            Lanc(("mes", k, 15), "Academia", "119.00", False, "Saúde"),
            Lanc(("mes", k, 20), "Streaming", "55.90", False, "Serviços e assinaturas"),
            Lanc(("mes", k, 22), "Combustível", f"{200 + variacao}.00", False, "Transporte"),
            Lanc(("mes", k, 26), "Bar com amigos", f"{90 + variacao}.00", False, "Lazer"),
        ]
    return tuple(saida)


CENARIOS: dict[str, Cenario] = {
    c.id: c
    for c in (
        Cenario(
            id="sozinho",
            titulo="Sozinho",
            descricao="Suas finanças pessoais: gastos do mês, metas e o que o Gefi nota.",
            pessoas=(ALEX,),
            pessoal=SALARIO
            + (
                Lanc(("mes", -2, 1), "Saldo anterior", "9000.00", True, "Transferência"),
                Lanc(("mes", -1, 6), "Aluguel", "1650.00", False, "Moradia"),
                Lanc(("mes", -1, 1), "Mercado", "280.00", False, "Alimentação"),
                Lanc(("mes", -1, 12), "Mercado", "410.00", False, "Alimentação"),
                Lanc(("mes", -1, 15), "Academia", "119.00", False, "Saúde"),
                Lanc(("mes", -1, 20), "Streaming", "55.90", False, "Serviços e assinaturas"),
                Lanc(("mes", -1, 22), "Combustível", "240.00", False, "Transporte"),
                Lanc(("mes", 0, 6), "Aluguel", "1650.00", False, "Moradia"),
                Lanc(("mes", 0, 1), "Mercado", "520.00", False, "Alimentação"),
                Lanc(("mes", 0, 2), "Restaurante", "138.00", False, "Alimentação"),
                Lanc(("mes", 0, 3), "Uber", "42.50"),
                Lanc(("mes", 0, 3), "Padaria", "23.80"),
                Lanc(("mes", 0, 4), "Farmácia", "64.30"),
                Lanc(("mes", 0, 4), "Presente da mãe", "180.00"),
                Lanc(("mes", 0, 5), "Livro", "59.90"),
                # Chegaram sem categoria: o fechamento do mês passado aponta.
                Lanc(("mes", -1, 8), "Pix enviado", "75.00"),
                Lanc(("mes", -1, 17), "Farmácia", "48.60"),
                Lanc(("mes", -1, 10), "PAGTO FATURA CARTAO", "1320.00", False, "Compras"),
            )
            + _meses_anteriores(-5, -2),
            projetos_pessoais=(
                ProjetoEx("Viagem de férias", "6000.00", "2400.00", "Nordeste em julho."),
                ProjetoEx("Reserva de emergência", "18000.00", "7500.00"),
            ),
            plano_pessoal={"Alimentação": "9000.00", "Lazer": "1800.00", "Transporte": "3200.00"},
            depositos=(
                DepositoEx("CDB do banco", "aplicacao", "Banco Digital", ("APLICACAO CDB", "RESGATE CDB"),
                           "5000.00", ha_dias=95, saldo="5143.27"),
            ),
            alertas_pessoais=(
                AlertaEx("Aniversário da mãe", "aniversario", 5, valor="250.00",
                         tarefas=("Comprar o presente", "Reservar o almoço de domingo"), feitas=(0,)),
                AlertaEx("Fatura do cartão", "fatura", 6, repeticao="mensal", antecedencias=(3, 0),
                         textos=("PAGTO FATURA",),
                         descricao="Pago à mão pelo app do banco; o Gefi confere no extrato."),
                AlertaEx("IPVA do carro", "imposto", 75, antecedencias=(30, 7, 0), valor="1800.00",
                         guardado="600.00", tarefas=("Conferir o desconto à vista",)),
            ),
            fechados=((2, "Cortei os aplicativos de entrega e sobrou mais. Manter em dezembro."),),
        ),
        Cenario(
            id="casal",
            titulo="Casal",
            descricao="A casa dos dois: cada um contribui, as compras grandes são combinadas.",
            pessoas=(ALEX, ("Júlia", "Prado")),
            pessoal=SALARIO,
            caixas=(
                CaixaEx(
                    nome="Casa do Alex e da Júlia",
                    membros={1: "administrador"},
                    quem_lanca="todos",
                    contribuicao=("2000.00", 5),
                    pagamentos={0: "confirmado", 1: "declarado"},
                    lancamentos=(
                        Lanc(("mes", -2, 20), "Sobra guardada", "4000.00", True, "Transferência"),
                        Lanc(("mes", -1, 6), "Aluguel", "2300.00", False, "Moradia"),
                        Lanc(("mes", -1, 2), "Mercado", "350.00", False, "Alimentação"),
                        Lanc(("mes", -1, 14), "Mercado", "520.00", False, "Alimentação", 1),
                        Lanc(("mes", -1, 18), "Conta de luz", "212.40", False, "Moradia", 1),
                        Lanc(("mes", -1, 20), "Internet", "119.90", False, "Serviços e assinaturas"),
                        Lanc(("mes", 0, 6), "Aluguel", "2300.00", False, "Moradia"),
                        Lanc(("mes", 0, 1), "Mercado", "690.00", False, "Alimentação", 1),
                        Lanc(("mes", 0, 3), "Jantar de aniversário", "260.00", False, "Lazer"),
                    ),
                    projetos=(
                        ProjetoEx("Sofá novo", "4500.00", "1800.00", "O atual não aguenta mais."),
                        ProjetoEx("Viagem de fim de ano", "7000.00", "0"),
                    ),
                    decisoes=(
                        DecisaoEx(
                            "Onde passamos o Natal?",
                            ("Na casa dos seus pais", "Na casa dos meus pais", "Viajando só nós dois"),
                            votos={1: (1, 2)},
                            proposta_por=1,
                        ),
                    ),
                    plano={"Alimentação": "12000.00", "Lazer": "3000.00"},
                    alertas=(
                        AlertaEx("Aniversário de casamento", "aniversario_casamento", 40, desde_anos=3,
                                 antecedencias=(30, 14, 7, 1, 0), valor="1500.00", guardado="450.00",
                                 tarefas=("Reservar o restaurante", "Comprar o presente", "Marcar o salão",
                                          "Escrever o cartão"), feitas=(0,)),
                        AlertaEx("Aniversário da sogra", "aniversario", 18, valor="200.00",
                                 tarefas=("Comprar o presente",)),
                    ),
                    comentarios=(
                        ComentarioEx(("lancamento", 8), 1, "Valeu cada centavo, {@0}! Ano que vem a gente reserva antes.",
                                     {0: "❤️"}),
                        ComentarioEx(("decisao", 0), 1, "Voto nos meus pais, mas topo viajar se a passagem baixar."),
                        ComentarioEx(("projeto", 0), 1, "Vi um retrátil por R$ 4.200 na loja do centro, cabe no plano.",
                                     {0: "👍"}),
                    ),
                ),
            ),
            destino=0,
        ),
        Cenario(
            id="departamento",
            titulo="Departamento",
            descricao="A verba de uma equipe: só a tesouraria lança e gasto grande vai a votação.",
            pessoas=(ALEX, ("Paula", "Nogueira"), ("Rafael", "Costa"), ("Bianca", "Moura"), ("Tiago", "Reis")),
            caixas=(
                CaixaEx(
                    nome="Verba do Marketing",
                    membros={1: "tesoureiro", 2: "membro", 3: "membro", 4: "membro"},
                    quem_lanca="tesouraria",
                    reserva_votacao_acima="3000.00",
                    lancamentos=(
                        Lanc(("mes", -2, 1), "Verba do trimestre", "60000.00", True, "Transferência", 1),
                        Lanc(("mes", -1, 3), "Anúncios em redes sociais", "8200.00", False, "Serviços e assinaturas", 1),
                        Lanc(("mes", -1, 10), "Brindes para feira", "3150.00", False, "Compras", 1),
                        Lanc(("mes", -1, 1), "Ferramenta de design", "320.00", False, "Serviços e assinaturas", 1),
                        Lanc(("mes", 0, 1), "Ferramenta de design", "320.00", False, "Serviços e assinaturas", 1),
                        Lanc(("mes", 0, 2), "Anúncios em redes sociais", "9400.00", False, "Serviços e assinaturas", 1),
                        Lanc(("mes", 0, 3), "Coffee break do workshop", "780.00", False, "Alimentação", 1),
                    ),
                    projetos=(
                        ProjetoEx("Evento de lançamento", "18000.00", "12000.00"),
                        ProjetoEx("Novo site", "25000.00", "5000.00"),
                    ),
                    decisoes=(
                        DecisaoEx(
                            "Qual agência produz o vídeo institucional?",
                            ("Agência Norte (R$ 14 mil)", "Estúdio Faro (R$ 11 mil)", "Fazer internamente"),
                            votos={1: (1, 0), 2: (0, 1)},
                            descricao="Três orçamentos recebidos; o prazo de entrega é o mesmo.",
                            proposta_por=1,
                        ),
                    ),
                    plano={"Serviços e assinaturas": "90000.00"},
                    alertas=(
                        AlertaEx("Renovação da ferramenta de design", "assinatura", 25, antecedencias=(15, 3),
                                 valor="3840.00", tarefas=("Pedir orçamento do plano anual", "Ver quantas licenças usamos")),
                    ),
                    comentarios=(
                        ComentarioEx(("lancamento", 6), 1, "Nota fiscal no drive. {@0}, confere se bate com o orçamento?",
                                     {4: "👍"}),
                        ComentarioEx(("decisao", 0), 3, "O Estúdio Faro fez o vídeo da concorrente e ficou ótimo.",
                                     {2: "😮"}),
                    ),
                ),
            ),
            destino=0,
        ),
        Cenario(
            id="republica",
            titulo="República",
            descricao="Quatro moradores, mensalidade da casa e contas divididas. Você é da tesouraria.",
            pessoas=(ALEX, ("Lucas", "Ferreira"), ("Marina", "Lopes"), ("Davi", "Santos")),
            caixas=(
                CaixaEx(
                    nome="República Casa Verde",
                    criador=1,
                    membros={0: "tesoureiro", 2: "membro", 3: "membro"},
                    quem_lanca="todos",
                    contribuicao=("650.00", 5),
                    pagamentos={0: "confirmado", 1: "confirmado", 2: "declarado"},
                    lancamentos=(
                        Lanc(("mes", -2, 25), "Fundo da casa", "1500.00", True, "Transferência", 1),
                        Lanc(("mes", -1, 7), "Aluguel", "2200.00", False, "Moradia"),
                        Lanc(("mes", -1, 1), "Mercado coletivo", "180.00", False, "Alimentação", 2),
                        Lanc(("mes", -1, 15), "Conta de luz", "310.00", False, "Moradia"),
                        Lanc(("mes", -1, 16), "Gás", "125.00", False, "Moradia", 3),
                        Lanc(("mes", 0, 1), "Mercado coletivo", "420.00", False, "Alimentação", 2),
                        Lanc(("mes", 0, 2), "Produtos de limpeza", "96.00", False, "Compras", 3),
                    ),
                    projetos=(ProjetoEx("Lava-louças", "2800.00", "900.00"),),
                    alertas=(
                        AlertaEx("Aluguel da casa", "conta", 12, repeticao="mensal", antecedencias=(3, 0),
                                 textos=("ALUGUEL",), descricao="Pago por transferência para a imobiliária."),
                    ),
                    comentarios=(
                        ComentarioEx(("lancamento", 4), 3, "Troquei o botijão, já tá pago. {@0}, confere quando puder?",
                                     {2: "🙏"}),
                    ),
                    decisoes=(
                        DecisaoEx(
                            "Contratar faxina quinzenal?",
                            ("Sim, R$ 320 por mês", "Não, seguimos com a escala"),
                            votos={1: (0,), 2: (0,)},
                            proposta_por=2,
                        ),
                    ),
                    plano={"Alimentação": "6000.00"},
                ),
            ),
            destino=0,
        ),
        Cenario(
            id="grupo",
            titulo="Grupo de amigos",
            descricao="A vaquinha da viagem: cotas mensais, gastos combinados e votação do roteiro.",
            pessoas=(ALEX, ("Bruna", "Alves"), ("Caio", "Mendes"), ("Duda", "Rocha"), ("Enzo", "Lima")),
            caixas=(
                CaixaEx(
                    nome="Viagem para a Chapada",
                    membros={1: "tesoureiro", 2: "membro", 3: "membro", 4: "membro"},
                    quem_lanca="todos",
                    contribuicao=("400.00", 10),
                    pagamentos={0: "declarado", 1: "confirmado", 3: "confirmado"},
                    lancamentos=(
                        Lanc(("mes", -2, 10), "Cotas de entrada", "2500.00", True, "Transferência", 1),
                        Lanc(("mes", -1, 20), "Sinal da pousada", "1500.00", False, "Lazer", 1),
                        Lanc(("mes", 0, 2), "Passagens de ônibus", "1180.00", False, "Transporte", 2),
                    ),
                    projetos=(
                        ProjetoEx("Hospedagem", "4500.00", "1500.00"),
                        ProjetoEx("Passeios guiados", "2000.00", "0"),
                    ),
                    decisoes=(
                        DecisaoEx(
                            "Qual roteiro fazemos?",
                            ("Vale do Pati (5 dias)", "Cachoeiras e Lençóis", "Morro do Pai Inácio e grutas"),
                            votos={1: (0, 1), 2: (1, 0), 3: (0, 2)},
                            descricao="Orçamento de até R$ 2.000 em passeios.",
                            dias=10,
                            proposta_por=1,
                        ),
                    ),
                    alertas=(
                        AlertaEx("Viagem para a Chapada", "viagem", 50, repeticao="nenhuma",
                                 antecedencias=(30, 14, 7, 1), valor="9000.00",
                                 tarefas=("Fechar a pousada", "Comprar as passagens", "Lista do que levar",
                                          "Seguro viagem"), feitas=(1,)),
                    ),
                    comentarios=(
                        ComentarioEx(("decisao", 0), 2, "Pati é incrível, mas 5 dias de trilha é puxado. {@0}, topa?",
                                     {1: "😂", 3: "👍"}),
                        ComentarioEx(("lancamento", 1), 1, "Pousada confirmada: 3 quartos com café da manhã.",
                                     {2: "🎉", 4: "🎉"}),
                    ),
                ),
            ),
            destino=0,
        ),
    )
}
