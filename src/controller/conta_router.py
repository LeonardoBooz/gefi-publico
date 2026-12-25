from uuid import UUID

from fastapi import APIRouter

from src.contas.conta import ContaCreate, ContaRead, ContaUpdate
from src.contas.membros import MembroRead, MembroUpdate
from src.orm.deps import SessionDep, UsuarioDep
from src.service.autorizacao import Permissao, garantir
from src.service.contas import ServiceContas
from src.service import conta_pessoal

router = APIRouter(prefix="/contas", tags=["Contas"])


@router.get("/")
def listar_minhas_contas(session: SessionDep, usuario: UsuarioDep) -> list[ContaRead]:
    return ServiceContas(session).listar_contas_de_um_usuario(usuario.id)


@router.post("/", status_code=201)
def criar_conta(
    conta: ContaCreate, session: SessionDep, usuario: UsuarioDep
) -> ContaRead:
    return ServiceContas(session).criar(conta, criador=usuario.id)


@router.get("/pessoal")
def minha_conta_pessoal(session: SessionDep, usuario: UsuarioDep) -> ContaRead:
    """A "Minhas finanças" de quem pede. Cria se ainda não existir.

    Sem id na rota de propósito: a tela de importação e o menu chegam à
    conta pessoal sem precisar procurá-la na lista.
    """
    conta = conta_pessoal.garantir(session, usuario.id)
    return ServiceContas(session).buscar(conta.id, para=usuario.id)


@router.get("/{conta_id}")
def buscar_conta(conta_id: UUID, session: SessionDep, usuario: UsuarioDep) -> ContaRead:
    garantir(session, Permissao.VER_CONTA, conta_id, usuario.id)
    return ServiceContas(session).buscar(conta_id, para=usuario.id)


@router.put("/{conta_id}")
def atualizar_conta(
    conta_id: UUID, conta: ContaUpdate, session: SessionDep, usuario: UsuarioDep
) -> ContaRead:
    garantir(session, Permissao.GERIR_CONTA, conta_id, usuario.id)
    return ServiceContas(session).atualizar(conta_id, conta, para=usuario.id)


@router.delete("/{conta_id}", status_code=204)
def remover_conta(conta_id: UUID, session: SessionDep, usuario: UsuarioDep) -> None:
    garantir(session, Permissao.GERIR_CONTA, conta_id, usuario.id)
    ServiceContas(session).remover(conta_id)


@router.get("/{conta_id}/membros")
def listar_membros(
    conta_id: UUID, session: SessionDep, usuario: UsuarioDep
) -> list[MembroRead]:
    garantir(session, Permissao.VER_CONTA, conta_id, usuario.id)
    return ServiceContas(session).listar_membros(conta_id)


# NÃO existe POST /contas/{id}/membros.
#
# Ele criava o vínculo direto, sem perguntar nada a quem estava sendo
# adicionado — e a partir daí as duas pessoas passam a ver os lançamentos
# uma da outra. Isso não é decisão de um lado só. O caminho é
# `POST /contas/{id}/convites`, e o vínculo nasce quando o convite é
# aceito (ver src/controller/convite_router.py).
#
# Removido, e não apenas escondido da interface: enquanto o endpoint
# existir, alguém volta a chamá-lo.


@router.delete("/{conta_id}/membros/{membro_id}", status_code=204)
def remover_membro(
    conta_id: UUID, membro_id: UUID, session: SessionDep, usuario: UsuarioDep
) -> None:
    """Tira o acesso de alguém à conta. O histórico dela fica.

    Duas portas diferentes para a mesma operação. Tirar OUTRA pessoa é ato
    de administração e pede o papel de administrador. Sair é diferente: ir
    embora não é privilégio, e exigir que um administrador autorize a saída
    prenderia alguém numa conta contra a vontade — que era o caso do membro
    comum antes disto.
    """
    eu = garantir(session, Permissao.VER_CONTA, conta_id, usuario.id)
    if membro_id != eu.id:
        garantir(session, Permissao.GERIR_MEMBROS, conta_id, usuario.id)
    ServiceContas(session).remover_membro(conta_id, membro_id)


@router.put("/{conta_id}/membros/{membro_id}")
def atualizar_papeis(
    conta_id: UUID,
    membro_id: UUID,
    papeis: MembroUpdate,
    session: SessionDep,
    usuario: UsuarioDep,
) -> MembroRead:
    """Concede ou retira papéis — inclusive o de lançar crédito."""
    garantir(session, Permissao.GERIR_MEMBROS, conta_id, usuario.id)
    servico = ServiceContas(session)
    alterado = servico.atualizar_papeis(conta_id, membro_id, papeis)
    return servico.membro_para_leitura(alterado)
