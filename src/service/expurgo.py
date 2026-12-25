"""Apaga, de verdade, caixas inteiros e as pessoas deles.

NÃO é o caminho de quem usa o Gefi: excluir a própria conta anonimiza
(ver `ServiceUsuarios.remover`) e remover um caixa com lançamentos é
recusado, porque histórico financeiro de outras pessoas não se apaga por
engano. Isto existe para dados descartáveis: os exemplos interativos da
página inicial e a demonstração de desenvolvimento, em que todo mundo e
tudo o que está nos caixas nasceu para ser jogado fora.

Quem chama garante que nenhuma pessoa de fora dos `usuarios` participa
dos `contas`; aqui só se resolve a ordem das chaves estrangeiras.
"""

from uuid import UUID

from sqlalchemy import delete, or_, select, update
from sqlalchemy.orm import Session

from src.orm.models import ArquivoImportado as ArquivoORM
from src.orm.models import Categoria as CategoriaORM
from src.orm.models import Conta as ContaORM
from src.orm.models import Contribuicao as ContribuicaoORM
from src.orm.models import Conversa as ConversaORM
from src.orm.models import Convite as ConviteORM
from src.orm.models import Decisao as DecisaoORM
from src.orm.models import IdentidadeExterna as IdentidadeORM
from src.orm.models import InsightDispensado as DispensadoORM
from src.orm.models import Membros as MembroORM
from src.orm.models import Mensagem as MensagemORM
from src.orm.models import OpcaoDecisao as OpcaoORM
from src.orm.models import PagamentoContribuicao as PagamentoORM
from src.orm.models import Projeto as ProjetoORM
from src.orm.models import RegraDecisao as RegraORM
from src.orm.models import Reserva as ReservaORM
from src.orm.models import Sessao as SessaoORM
from src.orm.models import TokenEmail as TokenEmailORM
from src.orm.models import Transacao as TransacaoORM
from src.orm.models import TransacaoFinanceira as FinanceiraORM
from src.orm.models import TransaoConta as TransaoContaORM
from src.orm.models import Usuario as UsuarioORM
from src.service import anexos, depositos
from src.orm.models import Voto as VotoORM


def apagar(session: Session, contas: list[UUID], usuarios: list[UUID]) -> int:
    """Apaga os caixas e as pessoas. Devolve quantos lançamentos sumiram.

    Não faz commit: quem chama decide (e uma falha no meio desfaz tudo).
    """
    contas, usuarios = list(contas), list(usuarios)
    membros = select(MembroORM.id).where(MembroORM.conta.in_(contas))
    decisoes = select(DecisaoORM.id).where(DecisaoORM.conta_id.in_(contas))
    projetos = select(ProjetoORM.id).where(ProjetoORM.conta_id.in_(contas))
    transacoes = list(
        session.scalars(
            select(TransaoContaORM.transacao_id).where(TransaoContaORM.conta_id.in_(contas))
        )
    )
    # Lançamento das pessoas que, por algum caminho, não esteja nos caixas.
    transacoes += list(
        session.scalars(
            select(TransacaoORM.id).where(
                TransacaoORM.usuario_id.in_(usuarios), TransacaoORM.id.not_in(transacoes)
            )
        )
    )

    # Ciclos: decisão ↔ opção vencedora, projeto ↔ transação de conclusão,
    # conta ↔ regra própria. Solta os elos antes de apagar qualquer lado.
    session.execute(
        update(DecisaoORM).where(DecisaoORM.id.in_(decisoes)).values(opcao_vencedora_id=None)
    )
    session.execute(
        update(ProjetoORM).where(ProjetoORM.id.in_(projetos)).values(transacao_id=None)
    )
    session.execute(
        update(ContaORM).where(ContaORM.id.in_(contas)).values(regras_decisao_id=None)
    )
    session.flush()

    conversas = select(ConversaORM.id).where(
        or_(ConversaORM.usuario_id.in_(usuarios), ConversaORM.conta_id.in_(contas))
    )
    session.execute(delete(MensagemORM).where(MensagemORM.conversa_id.in_(conversas)))
    session.execute(
        delete(ConversaORM).where(
            or_(ConversaORM.usuario_id.in_(usuarios), ConversaORM.conta_id.in_(contas))
        )
    )
    session.execute(delete(DispensadoORM).where(DispensadoORM.usuario_id.in_(usuarios)))

    for conta_id in contas:
        anexos.apagar_do_caixa(session, conta_id)
    session.execute(delete(ReservaORM).where(ReservaORM.projeto_id.in_(projetos)))
    session.execute(delete(VotoORM).where(VotoORM.decisao_id.in_(decisoes)))
    session.execute(delete(OpcaoORM).where(OpcaoORM.decisao_id.in_(decisoes)))
    session.execute(delete(DecisaoORM).where(DecisaoORM.id.in_(decisoes)))
    session.execute(delete(ProjetoORM).where(ProjetoORM.id.in_(projetos)))

    contribuicoes = select(ContribuicaoORM.id).where(ContribuicaoORM.conta_id.in_(contas))
    session.execute(delete(PagamentoORM).where(PagamentoORM.contribuicao_id.in_(contribuicoes)))
    session.execute(delete(ContribuicaoORM).where(ContribuicaoORM.conta_id.in_(contas)))

    # Movimento de depósito segura o lançamento (RESTRICT): sai antes.
    depositos.apagar_da_conta(session, contas)
    session.execute(delete(TransaoContaORM).where(TransaoContaORM.transacao_id.in_(transacoes)))
    session.execute(delete(FinanceiraORM).where(FinanceiraORM.transacao.in_(transacoes)))
    session.execute(delete(TransacaoORM).where(TransacaoORM.id.in_(transacoes)))

    session.execute(delete(CategoriaORM).where(CategoriaORM.conta_id.in_(contas)))
    session.execute(delete(RegraORM).where(RegraORM.conta_id.in_(contas)))
    session.execute(
        delete(ArquivoORM).where(
            or_(ArquivoORM.conta_id.in_(contas), ArquivoORM.usuario_id.in_(usuarios))
        )
    )
    session.execute(
        delete(ConviteORM).where(
            or_(
                ConviteORM.conta_id.in_(contas),
                ConviteORM.convidado.in_(usuarios),
                ConviteORM.convidou.in_(usuarios),
            )
        )
    )
    session.execute(delete(MembroORM).where(MembroORM.id.in_(membros)))
    session.execute(delete(ContaORM).where(ContaORM.id.in_(contas)))

    session.execute(delete(SessaoORM).where(SessaoORM.usuario_id.in_(usuarios)))
    session.execute(delete(TokenEmailORM).where(TokenEmailORM.usuario_id.in_(usuarios)))
    session.execute(delete(IdentidadeORM).where(IdentidadeORM.usuario_id.in_(usuarios)))
    session.execute(delete(UsuarioORM).where(UsuarioORM.id.in_(usuarios)))
    return len(transacoes)
