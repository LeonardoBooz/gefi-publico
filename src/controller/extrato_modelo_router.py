from fastapi import APIRouter

from src import config
from src.exemplos.servico import recusar_no_exemplo
from src.orm.deps import SessionDep, UsuarioDep
from src.service import extratos_modelo, limites
from src.suporte.extrato_modelo import ExtratoModeloCreate, ExtratoModeloRead

router = APIRouter(prefix="/extratos-modelo", tags=["Extratos de exemplo"])


@router.post("", status_code=201)
def enviar_extrato_modelo(
    dados: ExtratoModeloCreate, session: SessionDep, usuario: UsuarioDep
) -> ExtratoModeloRead:
    """Recebe, por vontade da pessoa, um extrato de banco ainda não suportado.

    Guardado por até 30 dias, só para criar o leitor. Ver
    src/service/extratos_modelo.py.
    """
    recusar_no_exemplo(usuario, "enviar extratos de verdade")
    limites.consumir(
        session, "extrato_modelo", str(usuario.id), config.LIMITE_EXTRATO_MODELO_USUARIO
    )
    # Aproveita a chamada para cumprir o prazo mesmo se o expurgo periódico
    # estiver parado.
    extratos_modelo.expurgar()
    nome = f"{usuario.nome} {usuario.ultimo_nome or ''}".strip()
    return extratos_modelo.registrar(dados, usuario.id, nome)


@router.get("")
def meus_extratos_modelo(usuario: UsuarioDep) -> list[ExtratoModeloRead]:
    return extratos_modelo.listar(usuario.id)


@router.delete("/{protocolo}", status_code=204)
def apagar_extrato_modelo(protocolo: str, usuario: UsuarioDep) -> None:
    """Apaga já, sem esperar o prazo. Só o próprio envio."""
    extratos_modelo.apagar(protocolo, usuario.id)
