from fastapi import APIRouter, Response

from src import config
from src.contas.usuario import UsuarioPublico
from src.indicacoes.esquemas import IndicacoesRead, RankingRead, RankingUpdate, VisitaCreate
from src.orm.deps import IpDep, SessionDep, UsuarioDep
from src.service.erros import NaoEncontradoError
from src.service.indicacoes import ServiceIndicacoes
from src.service.limites import consumir

router = APIRouter(prefix="/indicacoes", tags=["Convite para a plataforma"])


@router.get("/convite/{apelido}")
def quem_convidou(apelido: str, session: SessionDep) -> UsuarioPublico:
    """Aberto: a página do link mostra quem está chamando."""
    dono = ServiceIndicacoes(session).apresentacao(apelido)
    if dono is None:
        raise NaoEncontradoError("Convite não encontrado")
    return dono


@router.post("/visita", status_code=204)
def registrar_visita(dados: VisitaCreate, session: SessionDep, ip: IpDep) -> Response:
    """Aberto e silencioso: conta quem abriu o link, uma vez por endereço."""
    consumir(session, "convite_visita:ip", ip, config.LIMITE_VISITA_CONVITE_IP)
    ServiceIndicacoes(session).registrar_visita(dados.apelido, ip)
    return Response(status_code=204)


@router.get("/minhas")
def minhas_indicacoes(session: SessionDep, usuario: UsuarioDep) -> IndicacoesRead:
    """O meu link, quantos abriram, quantos entraram, o meu nível e quem eu trouxe."""
    return ServiceIndicacoes(session).minhas(usuario)


@router.get("/ranking")
def ranking(session: SessionDep, usuario: UsuarioDep) -> RankingRead:
    """Quem mais trouxe gente, entre quem escolheu aparecer."""
    return ServiceIndicacoes(session).ranking(usuario)


@router.put("/ranking")
def aparecer_no_ranking(dados: RankingUpdate, session: SessionDep, usuario: UsuarioDep) -> RankingRead:
    return ServiceIndicacoes(session).aparecer_no_ranking(usuario, dados.aparecer)
