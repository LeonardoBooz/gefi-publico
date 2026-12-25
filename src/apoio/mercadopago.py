"""Cliente mínimo da API do Mercado Pago: só o que o apoio usa.

Dois jeitos de pagar:
- Pix direto (`/v1/payments`): QR code e copia e cola dentro do Gefi. Exige
  chave Pix cadastrada na conta que recebe; sem ela, a API responde 401
  ("Unauthorized use of live credentials"), o que acontece nas contas de
  teste.
- Checkout Pro (`/checkout/preferences`): a página do Mercado Pago, com Pix,
  cartão e saldo. Serve de alternativa e de reserva.

A confirmação nunca vem do que nos mandam: o webhook só avisa que algo
mudou, e o estado é sempre relido aqui, pela referência do apoio.
"""

import logging
from datetime import datetime

import httpx

from src import config

logger = logging.getLogger("gefi.mercadopago")

BASE = "https://api.mercadopago.com"


class PagamentoIndisponivel(Exception):
    """O Mercado Pago recusou ou não respondeu."""


def disponivel() -> bool:
    return bool(config.MERCADOPAGO_ACCESS_TOKEN)


def _cliente() -> httpx.Client:
    return httpx.Client(
        base_url=BASE,
        timeout=15,
        headers={"Authorization": f"Bearer {config.MERCADOPAGO_ACCESS_TOKEN}"},
    )


def _resposta(r: httpx.Response) -> dict:
    if r.status_code >= 300:
        # O corpo de erro não traz dado de quem paga; o token nunca é logado.
        logger.warning("Mercado Pago %s %s: %s", r.request.method, r.request.url.path, r.text[:300])
        raise PagamentoIndisponivel(r.status_code)
    return r.json()


def _enviar(metodo: str, caminho: str, **kwargs) -> dict:
    """Uma nova tentativa em 5xx ou falha de rede.

    O Mercado Pago devolve 500 de vez em quando (no sandbox, com frequência).
    Repetir é seguro porque todo POST leva chave de idempotência: o segundo
    pedido devolve o mesmo pagamento, não cria outro.
    """
    for tentativa in (1, 2):
        try:
            with _cliente() as c:
                r = c.request(metodo, caminho, **kwargs)
        except httpx.HTTPError as exc:
            if tentativa == 2:
                raise PagamentoIndisponivel("rede") from exc
            continue
        if r.status_code >= 500 and tentativa == 1:
            continue
        return _resposta(r)
    raise PagamentoIndisponivel("sem resposta")


def criar_pix(
    referencia: str, valor, email: str, descricao: str, expira_em: datetime, aviso_url: str | None
) -> dict:
    corpo = {
        "transaction_amount": float(valor),
        "payment_method_id": "pix",
        "description": descricao,
        "external_reference": referencia,
        "payer": {"email": email},
        "date_of_expiration": expira_em.isoformat(timespec="milliseconds"),
    }
    if aviso_url:
        corpo["notification_url"] = aviso_url
    # A chave de idempotência é o próprio apoio: repetir o pedido não gera
    # um segundo Pix.
    d = _enviar("POST", "/v1/payments", json=corpo, headers={"X-Idempotency-Key": f"pix-{referencia}"})
    dados = (d.get("point_of_interaction") or {}).get("transaction_data") or {}
    if not dados.get("qr_code"):
        raise PagamentoIndisponivel("sem QR code")
    return {
        "id": str(d["id"]),
        "copia_e_cola": dados["qr_code"],
        "qr_base64": dados.get("qr_code_base64"),
    }


def criar_preferencia(
    referencia: str, valor, descricao: str, expira_em: datetime, retorno_url: str, aviso_url: str | None
) -> dict:
    corpo = {
        "items": [{"title": descricao, "quantity": 1, "unit_price": float(valor), "currency_id": "BRL"}],
        "external_reference": referencia,
        "back_urls": {"success": retorno_url, "pending": retorno_url, "failure": retorno_url},
        "expires": True,
        "expiration_date_to": expira_em.isoformat(timespec="milliseconds"),
        "statement_descriptor": "GEFI",
    }
    if retorno_url.startswith("https://"):
        # O Mercado Pago só volta sozinho para endereço https.
        corpo["auto_return"] = "approved"
    if aviso_url:
        corpo["notification_url"] = aviso_url
    d = _enviar("POST", "/checkout/preferences", json=corpo, headers={"X-Idempotency-Key": f"pref-{referencia}"})
    return {"id": d["id"], "url": d["init_point"]}


def pagamentos_da_referencia(referencia: str) -> list[dict]:
    d = _enviar(
        "GET", "/v1/payments/search",
        params={"external_reference": referencia, "sort": "date_created", "criteria": "desc"},
    )
    return d.get("results", [])


def pagamento(pagamento_id: str) -> dict:
    return _enviar("GET", f"/v1/payments/{pagamento_id}")
