from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse

from src.orm.deps import SessionDep, UsuarioDep
from src.orm.models import Usuario
from src.service import admin
from src.service.erros import NaoEncontradoError
from src.suporte.admin import ExtratoModeloAdmin, RelatoAdmin, ResumoPlataforma, SugestaoAdmin


def _so_admin(usuario: UsuarioDep) -> Usuario:
    # 404 e não 403, como nos caixas: quem não administra nem descobre que
    # a área existe.
    if not admin.eh_admin(usuario):
        raise NaoEncontradoError("Não encontrado")
    return usuario


router = APIRouter(prefix="/admin", tags=["Administração"], dependencies=[Depends(_so_admin)])
AdminDep = Annotated[Usuario, Depends(_so_admin)]

# Arquivos que vieram de fora, servidos para baixar e nunca para o
# navegador interpretar.
_SEGURO = {"X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"}


@router.get("/resumo")
def resumo(session: SessionDep) -> ResumoPlataforma:
    return admin.resumo(session)


@router.get("/relatos")
def relatos() -> list[RelatoAdmin]:
    return admin.relatos()


@router.get("/relatos/{protocolo}/tela")
def tela_do_relato(protocolo: str) -> FileResponse:
    return FileResponse(admin.tela_do_relato(protocolo), media_type="image/png", headers=_SEGURO)


@router.get("/sugestoes")
def sugestoes() -> list[SugestaoAdmin]:
    return admin.sugestoes()


@router.get("/sugestoes/{protocolo}/audio")
def audio_da_sugestao(protocolo: str) -> FileResponse:
    arquivo = admin.audio_da_sugestao(protocolo)
    tipo = {"webm": "audio/webm", "ogg": "audio/ogg", "m4a": "audio/mp4"}.get(
        arquivo.suffix.lstrip("."), "application/octet-stream"
    )
    return FileResponse(arquivo, media_type=tipo, headers=_SEGURO)


@router.get("/extratos-modelo")
def extratos_modelo(session: SessionDep) -> list[ExtratoModeloAdmin]:
    return admin.extratos_modelo(session)


@router.get("/extratos-modelo/{protocolo}/arquivo")
def arquivo_do_extrato(protocolo: str) -> FileResponse:
    arquivo = admin.arquivo_do_extrato(protocolo)
    return FileResponse(
        arquivo,
        media_type="application/octet-stream",
        filename=f"{protocolo}{arquivo.suffix}",
        headers=_SEGURO,
    )


@router.delete("/extratos-modelo/{protocolo}", status_code=204)
def apagar_extrato(protocolo: str) -> None:
    """Apaga já, depois de o leitor estar pronto. Não espera os 30 dias."""
    admin.apagar_extrato(protocolo)
