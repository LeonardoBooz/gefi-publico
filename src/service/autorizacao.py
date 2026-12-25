"""Regras de acesso a recursos, acima da autenticação.

Autenticação responde *quem é*; isto responde *o que pode*. São coisas
distintas e vivem separadas de propósito (RFC 9110 §15.5.2 para 401,
§15.5.4 para 403).

Toda permissão ligada a uma conta passa por uma porta só, `garantir()`.
Antes havia uma função por regra (`garantir_membro`,
`garantir_proprietario`, `garantir_pode_lancar`) e cada endpoint escolhia
qual chamar — dava para trocar uma pela outra sem que nada acusasse. Com o
enum, a chamada diz a INTENÇÃO ("gerir membros") e não o mecanismo ("ser
proprietário"); quem decide como a intenção é satisfeita é este módulo, e
mudar a regra é mudar um lugar.

Duas checagens continuam fora da porta, por não serem sobre conta:

- `garantir_proprio_usuario` é outro eixo — "sou eu mesmo" — e não tem
  conta nenhuma envolvida.
- O direito a voto depende da regra da decisão (`quem_vota`), não só do
  papel, e é avaliado em `ServiceDecisoes`.
"""

from enum import StrEnum
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.orm.models import (
    LANCA_TODOS,
    PAPEIS_DA_TESOURARIA,
    PAPEL_ADMINISTRADOR,
    VOTANTES_ADMINISTRADORES,
)
from src.orm.models import Categoria as CategoriaORM
from src.orm.models import Conta as ContaORM
from src.orm.models import Membros as MembroORM
from src.orm.models import TransaoConta as TransaoContaORM
from src.service.erros import NaoEncontradoError, ProibidoError


class Permissao(StrEnum):
    """O que se quer fazer numa conta, não como isso é autorizado."""

    VER_CONTA = "ver_conta"
    GERIR_CONTA = "gerir_conta"
    GERIR_MEMBROS = "gerir_membros"
    GERIR_REGRAS = "gerir_regras"
    # Renomear e remover categoria; criar é de qualquer membro, porque
    # classificar lançamento é trabalho do dia a dia (ver
    # src/service/categorias.py).
    GERIR_CATEGORIAS = "gerir_categorias"
    # Lançar, editar e apagar lançamento, e importar extrato. Depende da
    # política do caixa (`quem_lanca`), não só do papel.
    LANCAR = "lancar"
    # Mexer no dinheiro do caixa em nome do grupo: concluir, renomear e
    # cancelar projeto, conferir pagamentos de contribuição (e, na próxima
    # fase, reservar). Só a tesouraria, qualquer que seja a política.
    MOVIMENTAR = "movimentar"


# A matriz de docs/redesenho-caixas.md, em código.
_DE_ADMINISTRADOR = frozenset(
    {
        Permissao.GERIR_CONTA,
        Permissao.GERIR_MEMBROS,
        Permissao.GERIR_REGRAS,
        Permissao.GERIR_CATEGORIAS,
    }
)
_DA_TESOURARIA = frozenset({Permissao.MOVIMENTAR})


def vinculo(session: Session, conta_id: UUID, usuario_id: UUID) -> MembroORM | None:
    return session.scalars(
        select(MembroORM).where(
            MembroORM.conta == conta_id, MembroORM.membro == usuario_id
        )
    ).first()


def pode_lancar(conta: ContaORM, membro: MembroORM) -> bool:
    """Tesouraria sempre; os outros só se o caixa deixar todos lançarem."""
    return membro.papel in PAPEIS_DA_TESOURARIA or conta.quem_lanca == LANCA_TODOS


def tem_voto(quem_vota: str, papel: str) -> bool:
    """Se este papel vota sob esta regra de decisão."""
    if quem_vota == VOTANTES_ADMINISTRADORES:
        return papel == PAPEL_ADMINISTRADOR
    return True


def garantir(
    session: Session,
    permissao: Permissao,
    conta_id: UUID,
    usuario_id: UUID,
) -> MembroORM:
    """Porta única de autorização por conta. Devolve o vínculo do usuário.

    Levanta `NaoEncontradoError` (404) para quem não é membro e
    `ProibidoError` (403) para o membro sem o direito pedido.
    """
    membro = _garantir_membro(session, conta_id, usuario_id)

    if permissao in _DE_ADMINISTRADOR:
        if membro.papel != PAPEL_ADMINISTRADOR:
            raise ProibidoError("Ação restrita aos administradores")

    elif permissao in _DA_TESOURARIA:
        if membro.papel not in PAPEIS_DA_TESOURARIA:
            raise ProibidoError("Ação restrita à tesouraria (tesoureiros e administradores)")

    elif permissao == Permissao.LANCAR:
        if not pode_lancar(session.get(ContaORM, conta_id), membro):
            raise ProibidoError("Neste caixa, só a tesouraria lança entradas e saídas")

    return membro


def _garantir_membro(
    session: Session, conta_id: UUID, usuario_id: UUID
) -> MembroORM:
    membro = vinculo(session, conta_id, usuario_id)
    if membro is None:
        # 404 e não 403: quem não participa da conta não deve nem conseguir
        # descobrir que ela existe. RFC 9110 §15.5.4 permite explicitamente
        # esconder a existência do recurso desta forma.
        raise NaoEncontradoError(f"Conta {conta_id} não encontrada")
    return membro


def garantir_acesso_a_transacao(
    session: Session,
    transacao_id: UUID,
    usuario_id: UUID,
    permissao: Permissao = Permissao.VER_CONTA,
) -> UUID:
    """Resolve a conta dona da transação e confere o acesso a ela.

    Resolução e checagem andam juntas porque o 404 precisa falar da
    TRANSAÇÃO: responder "conta X não encontrada" entregaria o id da conta
    dona de uma transação que este usuário não pode ver.
    """
    conta_id = session.scalars(
        select(TransaoContaORM.conta_id).where(
            TransaoContaORM.transacao_id == transacao_id
        )
    ).first()

    nao_existe = NaoEncontradoError(f"Transação {transacao_id} não encontrada")
    if conta_id is None:
        raise nao_existe

    try:
        garantir(session, permissao, conta_id, usuario_id)
    except NaoEncontradoError as exc:
        raise nao_existe from exc

    return conta_id


def garantir_acesso_a_categoria(
    session: Session,
    categoria_id: UUID,
    usuario_id: UUID,
    permissao: Permissao,
) -> UUID:
    """Resolve a conta dona da categoria e confere o acesso a ela.

    Mesma forma de `garantir_acesso_a_transacao`, e pelo mesmo motivo: o
    404 precisa falar da CATEGORIA. Responder "conta X não encontrada"
    entregaria o id de uma conta que este usuário não pode ver.

    Predefinição do sistema não tem conta, então não há o que conferir:
    ela é de ninguém e imutável para todos. O serviço recusa de novo, e
    essa repetição é de propósito — a porta pode ser contornada por uma
    chamada interna, a regra do serviço não.
    """
    categoria = session.get(CategoriaORM, categoria_id)
    if categoria is None:
        raise NaoEncontradoError(f"Categoria {categoria_id} não encontrada")

    if categoria.conta_id is None:
        raise ProibidoError("Categoria predefinida do sistema não pode ser alterada")

    try:
        garantir(session, permissao, categoria.conta_id, usuario_id)
    except NaoEncontradoError as exc:
        raise NaoEncontradoError(
            f"Categoria {categoria_id} não encontrada"
        ) from exc

    return categoria.conta_id


def garantir_proprio_usuario(alvo_id: UUID, usuario_id: UUID) -> None:
    """Fora da porta única: não é permissão sobre conta, e sim sobre si."""
    if alvo_id != usuario_id:
        raise ProibidoError("Só é possível alterar a própria conta de usuário")
