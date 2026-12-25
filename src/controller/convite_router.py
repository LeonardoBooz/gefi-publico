from uuid import UUID

from fastapi import APIRouter

from src.exemplos.servico import recusar_no_exemplo
from src.contas.convites import ConviteCreate, ConviteRead
from src.contas.membros import MembroRead
from src.orm.deps import SessionDep, UsuarioDep
from src.service.autorizacao import Permissao, garantir
from src.service.contas import ServiceContas
from src.service.convites import ServiceConvites

router = APIRouter(tags=["Convites"])


@router.post("/contas/{conta_id}/convites", status_code=201)
def convidar(
    conta_id: UUID,
    dados: ConviteCreate,
    session: SessionDep,
    usuario: UsuarioDep,
) -> ConviteRead:
    """Convida alguém para a conta. O vínculo só nasce no aceite."""
    garantir(session, Permissao.GERIR_MEMBROS, conta_id, usuario.id)
    # Convite chega a gente de verdade (e por e-mail): fora do exemplo.
    recusar_no_exemplo(usuario, "convidar pessoas")
    servico = ServiceConvites(session)
    convite = servico.convidar(
        conta_id,
        dados.convidado,
        usuario.id,
        papel=dados.papel,
        mensagem=dados.mensagem,
        contribui_desde=dados.contribui_desde,
    )
    return servico.para_leitura(convite)


@router.get("/contas/{conta_id}/convites")
def listar_convites_da_conta(
    conta_id: UUID, session: SessionDep, usuario: UsuarioDep
) -> list[ConviteRead]:
    """Convites ainda sem resposta, para quem administra a conta."""
    garantir(session, Permissao.GERIR_MEMBROS, conta_id, usuario.id)
    servico = ServiceConvites(session)
    return [servico.para_leitura(c) for c in servico.da_conta(conta_id)]


@router.delete("/contas/{conta_id}/convites/{convite_id}", status_code=204)
def cancelar_convite(
    conta_id: UUID, convite_id: UUID, session: SessionDep, usuario: UsuarioDep
) -> None:
    garantir(session, Permissao.GERIR_MEMBROS, conta_id, usuario.id)
    ServiceConvites(session).cancelar(convite_id, conta_id)


# --- o outro lado: os meus convites ---------------------------------------
#
# Fora de /contas de propósito. Quem recebeu um convite ainda NÃO é membro
# da conta, então não passa pela porta de autorização por conta — e não
# pode passar, ou saber da conta antes de aceitar seria o próprio vazamento
# que o convite existe para evitar.


@router.get("/convites")
def meus_convites(session: SessionDep, usuario: UsuarioDep) -> list[ConviteRead]:
    servico = ServiceConvites(session)
    return [servico.para_leitura(c) for c in servico.recebidos(usuario.id)]


@router.post("/convites/{convite_id}/aceitar", status_code=201)
def aceitar_convite(
    convite_id: UUID, session: SessionDep, usuario: UsuarioDep
) -> MembroRead:
    membro = ServiceConvites(session).aceitar(convite_id, usuario.id)
    return ServiceContas(session).membro_para_leitura(membro)


@router.post("/convites/{convite_id}/recusar", status_code=204)
def recusar_convite(
    convite_id: UUID, session: SessionDep, usuario: UsuarioDep
) -> None:
    ServiceConvites(session).recusar(convite_id, usuario.id)
