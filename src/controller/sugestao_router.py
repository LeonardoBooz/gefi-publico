from fastapi import APIRouter

from src import config
from src.orm.deps import SessionDep, UsuarioDep
from src.service import limites, sugestoes
from src.suporte.sugestao import SugestaoCreate, SugestaoRecebida

router = APIRouter(prefix="/sugestoes", tags=["Suporte"])


@router.post("/", status_code=201)
def enviar_sugestao(
    dados: SugestaoCreate, session: SessionDep, usuario: UsuarioDep
) -> SugestaoRecebida:
    """Recebe uma sugestão de quem usa o Gefi, com texto e/ou áudio.

    Exige sessão pelo mesmo motivo do relato de problema: sem saber quem
    sugeriu não dá para responder, e endpoint aberto que grava arquivo é
    convite a encher o disco.
    """
    limites.consumir(
        session, "sugestao", str(usuario.id), config.LIMITE_SUGESTAO_USUARIO
    )
    nome = f"{usuario.nome} {usuario.ultimo_nome or ''}".strip()
    protocolo = sugestoes.registrar(
        texto=dados.texto,
        audio=dados.audio,
        duracao_segundos=dados.duracao_segundos,
        url=dados.url,
        usuario_id=usuario.id,
        usuario_nome=nome,
        usuario_email=usuario.email,
    )
    return SugestaoRecebida(protocolo=protocolo, com_audio=dados.audio is not None)
