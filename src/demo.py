"""Dados de demonstração para desenvolvimento.

Popula o banco com gente, contas, lançamentos, projetos e decisões — o
suficiente para exercitar as telas de verdade, inclusive os casos que só
aparecem com mais de um usuário: conta compartilhada, papéis diferentes,
política de lançamento restrita e votação.

NÃO roda no startup. É um comando à parte, de propósito: o `bootstrap`
cria só o usuário padrão e as regras predefinidas, que é o mínimo para a
API subir. Isto aqui é volume de teste, e volume de teste não deve nascer
sozinho num ambiente que pode ser o de produção.

    python -m src.demo            # cria (idempotente)
    python -m src.demo --limpar   # remove tudo o que criou

Todos nascem com o e-mail confirmado e a mesma senha, porque não há caixa
de entrada para clicar em link no desenvolvimento.
"""

import argparse
import logging
import sys
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import select, true as sa_true
from sqlalchemy.orm import Session

from src.contas.conta import ContaCreate, ContaUpdate
from src.contas.membros import MembroCreate
from src.decisao.decisao import DecisaoCreate, OpcaoCreate, VotoCreate
from src.decisao.projeto import ProjetoCreate
from src.orm.engine import SessionLocal
from src.orm.models import TIPO_CONTA_PESSOAL
from src.orm.models import Categoria as CategoriaORM
from src.orm.models import Conta as ContaORM
from src.orm.models import Membros as MembroORM
from src.orm.models import Usuario as UsuarioORM
from src.orm.models import agora
from src.security import hash_senha
from src.service.contas import ServiceContas
from src.service.decisoes import ServiceDecisoes
from src.service.projetos import ServiceProjetos
from src.service import conta_pessoal, contribuicoes, expurgo
from src.service.categorias import semear_predefinidas as semear_categorias
from src.service.regras import semear_predefinidas
from src.service.transacoes import ServiceTransacoes
from src.transacao.transacao import TransacaoCreate

logger = logging.getLogger("gefi.demo")

SENHA_DEMO = "Gefi@Demo123"

# O apelido é o identificador público — é por ele que uma pessoa é achada
# para entrar numa conta, sem que o e-mail precise circular.
PESSOAS = [
    ("ana.souza", "Ana", "Souza", "ana@gefi.dev"),
    ("bruno.lima", "Bruno", "Lima", "bruno@gefi.dev"),
    ("carla.rocha", "Carla", "Rocha", "carla@gefi.dev"),
    ("diego.alves", "Diego", "Alves", "diego@gefi.dev"),
]

EMAILS_DEMO = [email for _, _, _, email in PESSOAS]

# Nomes das contas criadas aqui. Usados também na limpeza.
CONTAS_DEMO = ["Casa da Ana e do Bruno", "Viagem do grupo", "Ateliê da Carla"]


def _pessoa(session: Session, email: str) -> UsuarioORM:
    return session.scalars(
        select(UsuarioORM).where(UsuarioORM.email == email)
    ).one()


def _vinculo(session: Session, conta_id, usuario_id) -> MembroORM:
    return session.scalars(
        select(MembroORM).where(
            MembroORM.conta == conta_id, MembroORM.membro == usuario_id
        )
    ).one()


def criar_pessoas(session: Session) -> None:
    for apelido, nome, sobrenome, email in PESSOAS:
        if session.scalars(
            select(UsuarioORM).where(UsuarioORM.email == email)
        ).first():
            continue
        session.add(
            UsuarioORM(
                nome=nome,
                ultimo_nome=sobrenome,
                email=email,
                apelido=apelido,
                senha=hash_senha(SENHA_DEMO),
                email_verificado=True,
            )
        )
    session.commit()
    for email in EMAILS_DEMO:
        conta_pessoal.garantir(session, _pessoa(session, email).id)
    logger.info("Pessoas prontas: %s", ", ".join(EMAILS_DEMO))


def criar_contas(session: Session) -> dict[str, ContaORM]:
    """Três contas, cada uma exercitando um arranjo diferente."""
    servico = ServiceContas(session)
    ana = _pessoa(session, "ana@gefi.dev")
    bruno = _pessoa(session, "bruno@gefi.dev")
    carla = _pessoa(session, "carla@gefi.dev")
    diego = _pessoa(session, "diego@gefi.dev")

    contas: dict[str, ContaORM] = {}
    existentes = {
        conta.nome: conta
        for conta in session.scalars(
            select(ContaORM).where(ContaORM.nome.in_(CONTAS_DEMO))
        ).all()
    }

    # 1. Doméstica: os dois administram, com poderes iguais.
    if "Casa da Ana e do Bruno" not in existentes:
        casa = servico.criar(
            ContaCreate(nome="Casa da Ana e do Bruno"), criador=ana.id
        )
        conta = session.get(ContaORM, casa.id)
        servico.adicionar_membro(
            conta.id, MembroCreate(membro=bruno.id, papel="administrador")
        )
        contas["casa"] = conta
    else:
        contas["casa"] = existentes["Casa da Ana e do Bruno"]

    # 2. Grupo: quatro pessoas, todas lançam o que gastam (política "todos")
    #    e todas votam — é a conta que dá sentido à votação. Carla cuida do
    #    dinheiro como tesoureira.
    if "Viagem do grupo" not in existentes:
        viagem = servico.criar(
            ContaCreate(nome="Viagem do grupo", quem_lanca="todos"), criador=ana.id
        )
        conta = session.get(ContaORM, viagem.id)
        for pessoa, papel in ((bruno, "membro"), (carla, "tesoureiro"), (diego, "membro")):
            servico.adicionar_membro(
                conta.id, MembroCreate(membro=pessoa.id, papel=papel)
            )
        contas["viagem"] = conta
    else:
        contas["viagem"] = existentes["Viagem do grupo"]

    # 3. Empresa: só a tesouraria lança. Diego entra como membro comum,
    #    para a tela mostrar a recusa de quem não é da tesouraria.
    if "Ateliê da Carla" not in existentes:
        atelie = servico.criar(
            ContaCreate(nome="Ateliê da Carla", quem_lanca="tesouraria"),
            criador=carla.id,
        )
        conta = session.get(ContaORM, atelie.id)
        servico.adicionar_membro(conta.id, MembroCreate(membro=diego.id))
        contas["atelie"] = conta
    else:
        contas["atelie"] = existentes["Ateliê da Carla"]

    logger.info("Contas prontas: %s", ", ".join(CONTAS_DEMO))
    return contas


def _categoria(session: Session, nome: str):
    """Id da categoria predefinida pelo nome. Nulo quando o item não tem."""
    if not nome:
        return None
    return session.scalars(
        select(CategoriaORM.id).where(
            CategoriaORM.conta_id.is_(None), CategoriaORM.nome == nome
        )
    ).first()


def lancar(session: Session, conta, usuario, itens) -> None:
    """Cria os lançamentos da conta, se ela ainda estiver vazia.

    O último campo de cada item é a categoria. Um deles fica em branco de
    propósito: lançamento sem categoria é estado legítimo — extrato
    importado chega assim — e a tela precisa mostrar como isso aparece.
    """
    servico = ServiceTransacoes(session)
    ja_tem = servico.listar(conta_id=conta.id, visivel_para=usuario.id, limite=1)
    if ja_tem:
        return

    momento = agora()
    for dias, descricao, valor, credito, categoria in itens:
        servico.criar(
            TransacaoCreate(
                descricao=descricao,
                conta_id=conta.id,
                data_efetivacao=momento - timedelta(days=dias),
                valor=Decimal(valor),
                credito=credito,
                categoria_id=_categoria(session, categoria),
            ),
            usuario_id=usuario.id,
        )


def criar_movimento(session: Session, contas: dict[str, ContaORM]) -> None:
    ana = _pessoa(session, "ana@gefi.dev")
    carla = _pessoa(session, "carla@gefi.dev")

    lancar(
        session,
        contas["casa"],
        ana,
        [
            (40, "Salário de setembro", "6200.00", True, "Salário"),
            (38, "Aluguel", "1850.00", False, "Moradia"),
            (35, "Mercado do mês", "742.30", False, "Alimentação"),
            (30, "Conta de luz", "186.45", False, "Moradia"),
            (22, "Internet", "119.90", False, "Serviços e assinaturas"),
            (15, "Farmácia", "87.20", False, "Saúde"),
            (9, "Salário de outubro", "6200.00", True, "Salário"),
            (5, "Mercado", "318.75", False, "Alimentação"),
            # Sem categoria: é assim que chega quem vem do extrato.
            (2, "Cinema", "96.00", False, ""),
        ],
    )

    lancar(
        session,
        contas["viagem"],
        ana,
        [
            (60, "Cota da Ana", "1200.00", True, "Transferência"),
            (58, "Cota do Bruno", "1200.00", True, "Transferência"),
            (55, "Cota da Carla", "1200.00", True, "Transferência"),
            (52, "Cota do Diego", "1200.00", True, "Transferência"),
            (20, "Sinal da pousada", "900.00", False, "Lazer"),
        ],
    )

    lancar(
        session,
        contas["atelie"],
        carla,
        [
            (45, "Venda — encomenda 214", "2400.00", True, "Serviços prestados"),
            (30, "Compra de material", "860.40", False, "Compras"),
            (12, "Venda — encomenda 218", "1750.00", True, "Serviços prestados"),
        ],
    )
    logger.info("Lançamentos criados")


def criar_contribuicoes(session: Session, contas: dict[str, ContaORM]) -> None:
    """Vaquinha da viagem: R$ 300 por mês desde o mês passado.

    Um exemplo de cada situação no mês corrente: Ana em dia (confirmado
    pela Carla), Bruno aguardando a tesouraria, Diego contestado, e a
    própria Carla com o mês passado autoconfirmado.
    """
    from src.contas.contribuicoes import PagamentoConfirmar, PagamentoContestar, PagamentoCreate
    from src.orm.models import Contribuicao as ContribuicaoORM

    viagem = contas["viagem"]
    if viagem.contribuicao_valor is not None:
        return
    servico = contribuicoes.ServiceContribuicoes(session)
    mes_passado = contribuicoes.mes(contribuicoes.mes(contribuicoes.hoje()) - timedelta(days=1))
    ServiceContas(session).atualizar(
        viagem.id,
        ContaUpdate(contribuicao_valor=Decimal("300.00"), contribuicao_dia=10,
                    contribuicao_inicio=mes_passado),
    )
    servico.sincronizar(viagem.id)

    def cobranca(email, competencia):
        return session.scalars(
            select(ContribuicaoORM).where(
                ContribuicaoORM.conta_id == viagem.id,
                ContribuicaoORM.usuario_id == _pessoa(session, email).id,
                ContribuicaoORM.competencia == competencia,
            )
        ).one()

    def vinculo(email):
        return _vinculo(session, viagem.id, _pessoa(session, email).id)

    este_mes = contribuicoes.mes(contribuicoes.hoje())
    carla = vinculo("carla@gefi.dev")
    for email in ("ana@gefi.dev", "bruno@gefi.dev", "diego@gefi.dev"):
        # Mês passado: todos pagaram, e a Carla registrou o recebido.
        servico.pagar(viagem.id, cobranca(email, mes_passado).id,
                      PagamentoCreate(valor=Decimal("300.00")), carla)
    proprio = servico.pagar(viagem.id, cobranca("carla@gefi.dev", mes_passado).id,
                            PagamentoCreate(valor=Decimal("300.00")), carla)
    servico.confirmar(viagem.id, proprio.id, PagamentoConfirmar(), carla.membro)

    da_ana = servico.pagar(viagem.id, cobranca("ana@gefi.dev", este_mes).id,
                           PagamentoCreate(valor=Decimal("300.00"), observacao="PIX"),
                           vinculo("ana@gefi.dev"))
    servico.confirmar(viagem.id, da_ana.id, PagamentoConfirmar(), carla.membro)
    servico.pagar(viagem.id, cobranca("bruno@gefi.dev", este_mes).id,
                  PagamentoCreate(valor=Decimal("300.00"), observacao="Transferi ontem"),
                  vinculo("bruno@gefi.dev"))
    do_diego = servico.pagar(viagem.id, cobranca("diego@gefi.dev", este_mes).id,
                             PagamentoCreate(valor=Decimal("300.00")), vinculo("diego@gefi.dev"))
    servico.contestar(viagem.id, do_diego.id,
                      PagamentoContestar(motivo="Não encontrei no extrato"), carla.membro)


def criar_projetos(session: Session, contas: dict[str, ContaORM]) -> None:
    servico = ServiceProjetos(session)
    ana = _pessoa(session, "ana@gefi.dev")
    carla = _pessoa(session, "carla@gefi.dev")

    if not servico.listar(contas["casa"].id, None):
        vinculo = _vinculo(session, contas["casa"].id, ana.id)
        servico.criar(
            contas["casa"].id,
            ProjetoCreate(
                nome="Trocar a geladeira",
                descricao="A atual está fazendo barulho.",
                valor_alvo=Decimal("3200.00"),
            ),
            vinculo.id,
        )
        servico.criar(
            contas["casa"].id,
            ProjetoCreate(
                nome="Reserva de emergência",
                descricao="Meta de seis meses de despesa fixa.",
                valor_alvo=Decimal("15000.00"),
            ),
            vinculo.id,
        )

    if not servico.listar(contas["atelie"].id, None):
        vinculo = _vinculo(session, contas["atelie"].id, carla.id)
        servico.criar(
            contas["atelie"].id,
            ProjetoCreate(
                nome="Forno novo",
                valor_alvo=Decimal("4800.00"),
            ),
            vinculo.id,
        )
    logger.info("Projetos criados")


def criar_decisao_aprovada(session: Session, contas: dict[str, ContaORM]) -> None:
    """Fecha o ciclo decisão → aprovação → reserva.

    `reservado` na conta NÃO sai do `valor_alvo` do projeto: sai da soma
    das opções vencedoras de decisões aprovadas que apontam para projetos
    abertos. Sem uma decisão aprovada, toda conta mostraria reservado zero
    e a tela não teria como exercitar saldo/reservado/livre.
    """
    servico = ServiceDecisoes(session)
    casa = contas["casa"]

    if servico.listar(casa.id, None):
        return

    ana = _pessoa(session, "ana@gefi.dev")
    bruno = _pessoa(session, "bruno@gefi.dev")

    geladeira = next(
        p
        for p in ServiceProjetos(session).listar(casa.id, None)
        if p.nome == "Trocar a geladeira"
    )

    decisao = servico.propor(
        casa.id,
        DecisaoCreate(
            titulo="Separar dinheiro para a geladeira?",
            descricao="Reservar parte do saldo até a compra.",
            # Prazo curto: a apuração logo abaixo precisa de unanimidade,
            # que os dois votos atendem.
            data_limite=agora() + timedelta(days=3),
            opcoes=[
                OpcaoCreate(
                    titulo="Reservar R$ 3.200",
                    projeto_id=geladeira.id,
                    valor=Decimal("3200.00"),
                ),
                OpcaoCreate(titulo="Deixar para depois"),
            ],
        ),
        _vinculo(session, casa.id, ana.id).id,
    )

    reservar = decisao.opcoes[0].id
    servico.votar(decisao.id, VotoCreate(preferencias=[reservar]), ana.id)
    servico.votar(decisao.id, VotoCreate(preferencias=[reservar]), bruno.id)

    resultado = servico.apurar(decisao.id)
    logger.info("Decisão da casa apurada: %s", resultado.observacao)


def criar_decisoes(session: Session, contas: dict[str, ContaORM]) -> None:
    """Uma decisão aberta com votos já lançados, para a apuração ter o que
    apurar assim que a tela existir."""
    servico = ServiceDecisoes(session)
    viagem = contas["viagem"]

    if servico.listar(viagem.id, None):
        return

    ana = _pessoa(session, "ana@gefi.dev")
    bruno = _pessoa(session, "bruno@gefi.dev")
    carla = _pessoa(session, "carla@gefi.dev")

    decisao = servico.propor(
        viagem.id,
        DecisaoCreate(
            titulo="Para onde vamos em janeiro?",
            descricao="Orçamento de até R$ 3.600 com a cota de todo mundo.",
            valor_em_disputa=Decimal("3600.00"),
            data_limite=agora() + timedelta(days=21),
            opcoes=[
                OpcaoCreate(titulo="Chapada Diamantina"),
                OpcaoCreate(titulo="Serra Gaúcha"),
                OpcaoCreate(titulo="Litoral do Paraná"),
            ],
        ),
        _vinculo(session, viagem.id, ana.id).id,
    )

    ids = [opcao.id for opcao in decisao.opcoes]
    # Preferências diferentes de propósito: com estas cédulas os métodos de
    # apuração divergem, que é o ponto da funcionalidade.
    servico.votar(decisao.id, VotoCreate(preferencias=[ids[0], ids[2]]), ana.id)
    servico.votar(decisao.id, VotoCreate(preferencias=[ids[1], ids[0]]), bruno.id)
    servico.votar(
        decisao.id, VotoCreate(preferencias=[ids[2], ids[0]]), carla.id
    )
    logger.info("Decisão criada com 3 votos (Diego ainda não votou)")


def limpar(session: Session) -> None:
    """Remove o que este seed cria. Não toca no usuário padrão.

    Vai direto às tabelas em vez de usar `ServiceContas.remover`, que
    recusa conta com transações — e com razão: apagar histórico financeiro
    por engano é exatamente o que essa trava existe para impedir. Aqui o
    contexto é outro (dados descartáveis de desenvolvimento), então a
    ordem das dependências é resolvida à mão.
    """
    contas = session.scalars(
        select(ContaORM.id).where(ContaORM.nome.in_(CONTAS_DEMO))
    ).all()
    usuarios = session.scalars(
        select(UsuarioORM.id).where(UsuarioORM.email.in_(EMAILS_DEMO))
    ).all()
    # A conta pessoal nasce com a pessoa e vai embora com ela.
    contas = list(contas) + list(
        session.scalars(
            select(ContaORM.id).where(
                ContaORM.criador.in_(usuarios), ContaORM.tipo == TIPO_CONTA_PESSOAL
            )
        )
    )

    if not contas and not usuarios:
        logger.info("Nada de demonstração para remover")
        return

    # Contas que as pessoas de demonstração criaram FORA desta lista —
    # tipicamente alguma criada pela interface durante o desenvolvimento.
    # Elas seguram o usuário pela FK `CONTA.criador`, e sem esta checagem
    # a limpeza morria com um traceback de chave estrangeira em vez de
    # dizer o que estava no caminho.
    # Vale também para conta em que a pessoa é só MEMBRO: o vínculo segura
    # o usuário pela FK `MEMBROS.membro` do mesmo jeito.
    de_fora = session.execute(
        select(ContaORM.id, ContaORM.nome)
        .distinct()
        .outerjoin(MembroORM, MembroORM.conta == ContaORM.id)
        .where(
            ContaORM.criador.in_(usuarios) | MembroORM.membro.in_(usuarios),
            ContaORM.id.not_in(contas) if contas else sa_true(),
        )
    ).all()
    if de_fora:
        nomes = ", ".join(f"'{nome}'" for _, nome in de_fora)
        logger.warning(
            "Estas contas têm gente da demonstração e NÃO estão "
            "na lista do seed: %s. Removendo o resto e mantendo as pessoas, "
            "porque apagá-las levaria essas contas junto.",
            nomes,
        )
        usuarios = []

    lancamentos = expurgo.apagar(session, contas, usuarios)
    session.commit()

    logger.warning(
        "Removidos: %s contas, %s pessoas, %s lançamentos",
        len(contas),
        len(usuarios),
        lancamentos,
    )


def executar() -> None:
    semear_predefinidas(session := SessionLocal())
    semear_categorias(session)
    try:
        criar_pessoas(session)
        contas = criar_contas(session)
        criar_movimento(session, contas)
        criar_projetos(session, contas)
        criar_contribuicoes(session, contas)
        criar_decisao_aprovada(session, contas)
        criar_decisoes(session, contas)
        session.commit()

        print("\nDados de demonstração prontos. Entre com qualquer um:\n")
        for apelido, nome, sobrenome, email in PESSOAS:
            print(
                f"  {email:<20} {SENHA_DEMO}   "
                f"({nome} {sobrenome}, @{apelido})"
            )
        print(
            "\n  Ana e Bruno dividem a conta da casa."
            "\n  Os quatro estão na conta da viagem, com uma votação aberta e"
            "\n  uma vaquinha mensal (Carla é a tesoureira)."
            "\n  No ateliê da Carla, o Diego é membro SEM poder lançar —"
            "\n  serve para ver a recusa por política.\n"
        )
    finally:
        session.close()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    analisador = argparse.ArgumentParser(description=__doc__)
    analisador.add_argument(
        "--limpar", action="store_true", help="remove os dados de demonstração"
    )
    argumentos = analisador.parse_args()

    if argumentos.limpar:
        sessao = SessionLocal()
        try:
            limpar(sessao)
        finally:
            sessao.close()
        sys.exit(0)

    executar()
