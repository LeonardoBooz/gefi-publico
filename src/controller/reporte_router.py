from fastapi import APIRouter

from src.config import LIMITE_REPORTE_USUARIO
from src.orm.deps import SessionDep, UsuarioDep
from src.service import limites
from src.service.reportes import registrar
from src.suporte.reporte import ReporteCreate, ReporteRecebido

router = APIRouter(prefix="/reportes", tags=["Suporte"])


@router.post("/", status_code=201)
def reportar_problema(
    dados: ReporteCreate, session: SessionDep, usuario: UsuarioDep
) -> ReporteRecebido:
    """Recebe um relato de problema e grava em disco.

    Exige sessão: sem saber quem reportou não dá para voltar e perguntar, e
    um endpoint aberto que escreve arquivo é um convite a encher o volume.
    O limite por usuário cobre o resto.
    """
    limites.consumir(session, "reporte", str(usuario.id), LIMITE_REPORTE_USUARIO)

    protocolo = registrar(
        titulo=dados.titulo,
        descricao=dados.descricao,
        esperado=dados.esperado,
        url=dados.url,
        navegador=dados.navegador,
        tela=dados.tela,
        usuario_id=usuario.id,
        usuario_email=usuario.email,
    )
    return ReporteRecebido(protocolo=protocolo, com_tela=dados.tela is not None)
