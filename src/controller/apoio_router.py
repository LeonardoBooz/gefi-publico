import hashlib
import hmac
from uuid import UUID

from fastapi import APIRouter, Request, Response

from src import config
from src.apoio.esquemas import (
    ApoiadorMural,
    ApoioConfig,
    ApoioCreate,
    ApoioRead,
    MeuApoio,
    Visibilidade,
)
from src.exemplos.servico import recusar_no_exemplo
from src.orm.deps import IpDep, SessionDep, UsuarioDep
from src.service import limites
from src.service.apoios import ServiceApoios

router = APIRouter(prefix="/apoios", tags=["Apoio"])


@router.get("/config")
def configuracao() -> ApoioConfig:
    """Público: a página "Contribua" mostra o apoio sem exigir login."""
    return ServiceApoios.configuracao()


@router.get("/mural")
def mural(session: SessionDep) -> list[ApoiadorMural]:
    """Público: quem apoia e quis aparecer. Nome e nível, nunca valor."""
    return ServiceApoios(session).mural()


@router.get("/meu")
def meu_apoio(session: SessionDep, usuario: UsuarioDep) -> MeuApoio:
    return ServiceApoios(session).meu(usuario)


@router.put("/visibilidade")
def visibilidade(dados: Visibilidade, session: SessionDep, usuario: UsuarioDep) -> MeuApoio:
    return ServiceApoios(session).definir_visibilidade(usuario, dados.visivel)


@router.post("", status_code=201)
def apoiar(dados: ApoioCreate, session: SessionDep, usuario: UsuarioDep) -> ApoioRead:
    recusar_no_exemplo(usuario, "apoiar o Gefi")
    limites.consumir(session, "apoio", str(usuario.id), config.LIMITE_APOIO_USUARIO)
    return ServiceApoios(session).criar(usuario, dados.valor)


@router.get("/{apoio_id}")
def consultar(apoio_id: UUID, session: SessionDep, usuario: UsuarioDep) -> ApoioRead:
    """A tela pergunta até o pagamento cair; cada pergunta relê o Mercado Pago."""
    return ServiceApoios(session).consultar(apoio_id, usuario)


def _assinatura_valida(request: Request, pagamento_id: str) -> bool:
    """Confere `x-signature` como o Mercado Pago documenta (HMAC-SHA256)."""
    if not config.MERCADOPAGO_WEBHOOK_SECRET:
        return True
    partes = dict(
        p.strip().split("=", 1) for p in request.headers.get("x-signature", "").split(",") if "=" in p
    )
    ts, v1 = partes.get("ts"), partes.get("v1")
    if not ts or not v1:
        return False
    manifesto = f"id:{pagamento_id.lower()};request-id:{request.headers.get('x-request-id', '')};ts:{ts};"
    esperado = hmac.new(config.MERCADOPAGO_WEBHOOK_SECRET.encode(), manifesto.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(esperado, v1)


@router.post("/aviso", include_in_schema=False)
async def aviso(request: Request, session: SessionDep, ip: IpDep) -> Response:
    """Webhook do Mercado Pago. Sem login e sem CSRF: quem chama é o MP.

    Não confia no corpo: pega só o id do pagamento e relê tudo na API.
    """
    limites.consumir(session, "aviso-pagamento", ip, config.LIMITE_AVISO_PAGAMENTO_IP)
    parametros = request.query_params
    try:
        corpo = await request.json()
    except ValueError:
        corpo = {}
    tipo = parametros.get("type") or parametros.get("topic") or corpo.get("type") or ""
    pagamento_id = (
        parametros.get("data.id") or parametros.get("id") or str((corpo.get("data") or {}).get("id") or "")
    )
    if tipo != "payment" or not pagamento_id.isdigit():
        # Outros tópicos (merchant_order, testes do painel): só confirma.
        return Response(status_code=200)
    if not _assinatura_valida(request, pagamento_id):
        return Response(status_code=401)
    ServiceApoios(session).aviso(pagamento_id)
    return Response(status_code=200)
