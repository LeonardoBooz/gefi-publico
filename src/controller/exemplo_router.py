from fastapi import APIRouter, Response
from pydantic import BaseModel

from src import config
from src.autenticacao.cookies import abrir_sessao, fechar_sessao
from src.contas.usuario import UsuarioRead
from src.exemplos import servico as exemplos
from src.exemplos.cenarios import CENARIOS
from src.orm.deps import IpDep, OrigemDep, SessaoDep, SessionDep
from src.service.limites import consumir
from src.service.sessoes import ServiceSessoes

router = APIRouter(prefix="/exemplos", tags=["Exemplos"])


class ExemploRead(BaseModel):
    id: str
    titulo: str
    descricao: str
    pessoas: int
    caixas: list[str]


class ExemploAberto(BaseModel):
    usuario: UsuarioRead
    destino: str


@router.get("")
def listar_exemplos() -> list[ExemploRead]:
    """Os exemplos da página inicial. Público."""
    return [
        ExemploRead(
            id=c.id,
            titulo=c.titulo,
            descricao=c.descricao,
            pessoas=len(c.pessoas),
            caixas=[caixa.nome for caixa in c.caixas],
        )
        for c in CENARIOS.values()
    ]


@router.post("/{modelo}", status_code=201)
def abrir_exemplo(
    modelo: str, resposta: Response, session: SessionDep, ip: IpDep, origem: OrigemDep
) -> ExemploAberto:
    """Monta um exemplo só para quem pediu e já entra nele.

    Cria pessoas e caixas temporários e abre uma sessão que vence junto
    com eles. Público, por isso limitado por IP.
    """
    consumir(session, "exemplo:ip", ip, config.LIMITE_EXEMPLO_IP)
    # Aproveita a visita para varrer os vencidos mesmo sem o expurgo.
    exemplos.expurgar(session)
    emitida, usuario, destino = exemplos.criar(session, modelo, origem)
    abrir_sessao(resposta, emitida.token, emitida.csrf)
    return ExemploAberto(usuario=UsuarioRead.model_validate(usuario), destino=destino)


@router.delete("/atual", status_code=204)
def sair_do_exemplo(resposta: Response, atual: SessaoDep, session: SessionDep) -> None:
    """Sai do exemplo e o apaga na hora, sem esperar o prazo."""
    sessao, usuario = atual
    if usuario.em_exemplo:
        # Apaga as pessoas do exemplo, e com elas as sessões.
        exemplos.encerrar(session, usuario)
    else:
        ServiceSessoes(session).encerrar_por_id(sessao.id)
    fechar_sessao(resposta)
