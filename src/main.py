import asyncio
import logging
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text

from src.bootstrap import executar as semear
from src.config import (
    COOKIE_SECURE,
    LIMPEZA_INTERVALO_MINUTOS,
    TOKENS_RETENCAO_DIAS,
)
from src.orm.engine import SessionLocal
from src.orm.manutencao import limpar_tokens_expirados
from src.controller.auth_router import router as auth_router
from src.controller.categoria_router import router as categoria_router
from src.controller.contato_router import router as contato_router
from src.controller.admin_router import router as admin_router
from src.controller.inteligencia_router import router as inteligencia_router
from src.controller.exemplo_router import router as exemplo_router
from src.exemplos import servico as exemplos
from src.controller.extrato_modelo_router import router as extrato_modelo_router
from src.service import alertas, extratos_modelo, fechamento, planos
from src.controller.sugestao_router import router as sugestao_router
from src.controller.importacao_router import router as importacao_router
from src.controller.conta_router import router as conta_router
from src.controller.convite_router import router as convite_router
from src.controller.decisao_router import router as decisao_router
from src.controller.projeto_router import router as projeto_router
from src.controller.contribuicao_router import router as contribuicao_router
from src.controller.regra_router import router as regra_router
from src.controller.reporte_router import router as reporte_router
from src.controller.transacao_router import router as transacao_router
from src.controller.anexo_router import router as anexo_router
from src.controller.cofre_router import router as cofre_router
from src.controller.categorizar_router import router as categorizar_router
from src.controller.notificacao_router import router as notificacao_router
from src.controller.painel_router import router as painel_router
from src.controller.plano_router import router as plano_router
from src.controller.apoio_router import router as apoio_router
from src.controller.deposito_router import router as deposito_router
from src.controller.comentario_router import router as comentario_router
from src.controller.alerta_router import router as alerta_router
from src.controller.entidade_router import router as entidade_router
from src.api.v1 import router as api_v1_router
from src.controller.indicacao_router import router as indicacao_router
from src.controller.usuario_router import router as usuario_router
from src.service.erros import (
    ConflitoError,
    ContaBloqueadaError,
    ContaTravadaError,
    CsrfInvalidoError,
    EmailNaoConfirmadoError,
    IndisponivelError,
    LimiteExcedidoError,
    NaoAutenticadoError,
    NaoEncontradoError,
    ProibidoError,
    SenhaAtualIncorretaError,
)


logger = logging.getLogger("gefi")

RAIZ = Path(__file__).resolve().parents[1]


def aplicar_migracoes() -> None:
    """Sobe o banco até a última migração antes de atender requisições.

    Caminhos absolutos: assim funciona mesmo rodando de outro diretório.
    """
    config = Config(RAIZ / "alembic.ini")
    config.set_main_option("script_location", str(RAIZ / "alembic"))
    command.upgrade(config, "head")


def _expurgar_uma_vez() -> None:
    sessao = SessionLocal()
    try:
        removidas = limpar_tokens_expirados(sessao, TOKENS_RETENCAO_DIAS)
        if any(removidas.values()):
            logger.info("Expurgo de tokens: %s", removidas)
    except Exception:
        sessao.rollback()
        # Falha na limpeza não pode derrubar a aplicação.
        logger.exception("Falha no expurgo de tokens")
    finally:
        sessao.close()

    # A promessa da tela: extrato de exemplo não passa de 30 dias.
    try:
        extratos_modelo.expurgar()
    except Exception:
        logger.exception("Falha no expurgo de extratos de exemplo")

    # Plano do ano: avisa quem passou (ou vai passar) do limite. Cada nível
    # avisa uma vez só, então rodar de hora em hora não repete aviso.
    sessao = SessionLocal()
    try:
        planos.verificar_ritmo(sessao)
    except Exception:
        sessao.rollback()
        logger.exception("Falha ao verificar o ritmo dos planos")
    finally:
        sessao.close()

    # Alertas: avisos antes das datas e conferência de pagamentos.
    sessao = SessionLocal()
    try:
        alertas.verificar(sessao)
    except Exception:
        sessao.rollback()
        logger.exception("Falha ao verificar os alertas")
    finally:
        sessao.close()

    # Começo do mês: lembra (uma vez) de fechar o anterior.
    sessao = SessionLocal()
    try:
        fechamento.lembrar(sessao)
    except Exception:
        sessao.rollback()
        logger.exception("Falha ao lembrar o fechamento do mês")
    finally:
        sessao.close()

    # Exemplos interativos vencidos: pessoas e caixas temporários.
    sessao = SessionLocal()
    try:
        exemplos.expurgar(sessao)
    except Exception:
        sessao.rollback()
        logger.exception("Falha no expurgo de exemplos interativos")
    finally:
        sessao.close()


async def _expurgo_periodico() -> None:
    """Segunda camada: a regra é do banco, aqui só disparamos de tempos em
    tempos. Com várias instâncias, cada uma dispara a sua — o DELETE é
    idempotente, então não há conflito."""
    while True:
        # SQLAlchemy síncrono: fora do event loop para não bloquear.
        await asyncio.to_thread(_expurgar_uma_vez)
        await asyncio.sleep(LIMPEZA_INTERVALO_MINUTOS * 60)


@asynccontextmanager
async def lifespan(app: FastAPI):
    aplicar_migracoes()
    semear()

    expurgo = asyncio.create_task(_expurgo_periodico())
    try:
        yield
    finally:
        expurgo.cancel()
        with suppress(asyncio.CancelledError):
            await expurgo


app = FastAPI(title="GEFI - Gestor Financeiro", lifespan=lifespan)


# Nada de externo é carregado pela API. `frame-ancestors 'none'` é o que
# impede clickjacking; `form-action 'self'` impede que um XSS redirecione
# o POST de um formulário nosso para fora. CSP é especificação do W3C, não
# da IETF — vale registrar para não confundir com as RFCs citadas aqui.
CSP = (
    "default-src 'self'; "
    "script-src 'self' https://accounts.google.com; "
    "connect-src 'self' https://accounts.google.com; "
    "frame-src https://accounts.google.com; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: https:; "
    "object-src 'none'; base-uri 'self'; form-action 'self'; "
    "frame-ancestors 'none'"
)

# O Swagger monta a página com script inline e arquivos de CDN, então a CSP
# acima o quebraria. Documentação não recebe credencial nem dado de usuário.
SEM_CSP = ("/docs", "/redoc", "/openapi.json")


@app.middleware("http")
async def cabecalhos_de_seguranca(request: Request, call_next):
    resposta = await call_next(request)

    resposta.headers.setdefault("X-Content-Type-Options", "nosniff")
    # Impede que o token do link de confirmação vaze no Referer ao navegar
    # para fora da página que o recebeu.
    resposta.headers.setdefault("Referrer-Policy", "no-referrer")
    resposta.headers.setdefault("X-Frame-Options", "DENY")

    if not request.url.path.startswith(SEM_CSP):
        resposta.headers.setdefault("Content-Security-Policy", CSP)

    # HSTS só faz sentido sobre TLS; anunciá-lo em http local só atrapalha
    # o desenvolvimento, porque o navegador passa a forçar https no host.
    if COOKIE_SECURE:
        resposta.headers.setdefault(
            "Strict-Transport-Security",
            "max-age=31536000; includeSubDomains",
        )

    # Resposta de autenticação carrega credencial (Set-Cookie) ou estado de
    # sessão: nada disso pode ficar em cache. Mesma exigência que a
    # RFC 6749 §5.1 faz às respostas com token.
    if request.url.path.startswith("/auth"):
        resposta.headers["Cache-Control"] = "no-store"

    return resposta


@app.exception_handler(NaoAutenticadoError)
async def nao_autenticado_handler(request: Request, exc: NaoAutenticadoError):
    # Sem WWW-Authenticate: cookie não é esquema de autenticação HTTP e não
    # existe no registro da RFC 9110 §11. Anunciar "Bearer" aqui mandaria o
    # cliente tentar um esquema que este caminho não aceita. Na API para
    # empresas (src/api, /v1) a chave É Bearer: lá o desafio vale (RFC 6750 §3).
    cabecalhos = {"WWW-Authenticate": 'Bearer realm="gefi"'} if request.url.path.startswith("/v1") else None
    return JSONResponse(status_code=401, content={"detail": str(exc)}, headers=cabecalhos)


@app.exception_handler(LimiteExcedidoError)
async def limite_excedido_handler(request: Request, exc: LimiteExcedidoError):
    """429 com Retry-After: RFC 6585 §4 e RFC 9110 §10.2.3."""
    return JSONResponse(
        status_code=429,
        content={"detail": str(exc), "codigo": "limite_excedido"},
        headers={"Retry-After": str(exc.segundos)},
    )


@app.exception_handler(ContaTravadaError)
async def conta_travada_handler(request: Request, exc: ContaTravadaError):
    """Também 429, mas com código próprio: a trava se solta sozinha, e a
    tela precisa dizer isso em vez de mandar o usuário ao e-mail."""
    return JSONResponse(
        status_code=429,
        content={"detail": str(exc), "codigo": "conta_travada"},
        headers={"Retry-After": str(exc.segundos)},
    )


@app.exception_handler(CsrfInvalidoError)
async def csrf_invalido_handler(request: Request, exc: CsrfInvalidoError):
    return JSONResponse(
        status_code=403,
        content={"detail": str(exc), "codigo": "csrf_invalido"},
    )


@app.exception_handler(EmailNaoConfirmadoError)
async def email_nao_confirmado_handler(
    request: Request, exc: EmailNaoConfirmadoError
):
    return JSONResponse(
        status_code=403,
        content={"detail": str(exc), "codigo": "email_nao_confirmado"},
    )


@app.exception_handler(ContaBloqueadaError)
async def conta_bloqueada_handler(request: Request, exc: ContaBloqueadaError):
    return JSONResponse(
        status_code=403,
        content={"detail": str(exc), "codigo": "conta_bloqueada"},
    )


@app.exception_handler(IndisponivelError)
async def indisponivel_handler(request: Request, exc: IndisponivelError):
    return JSONResponse(status_code=503, content={"detail": str(exc)})


@app.exception_handler(SenhaAtualIncorretaError)
async def senha_atual_incorreta_handler(
    request: Request, exc: SenhaAtualIncorretaError
):
    """403 e não 401: a sessão vale, quem falhou foi a reautenticação.

    Registrado à parte porque é subclasse de ProibidoError, e o FastAPI
    escolhe o handler pelo tipo exato antes de subir na hierarquia — sem
    esta linha a resposta sairia sem o `codigo`.
    """
    return JSONResponse(
        status_code=403,
        content={"detail": str(exc), "codigo": "senha_atual_incorreta"},
    )


@app.exception_handler(ProibidoError)
async def proibido_handler(request: Request, exc: ProibidoError):
    return JSONResponse(status_code=403, content={"detail": str(exc)})


@app.exception_handler(NaoEncontradoError)
async def nao_encontrado_handler(request: Request, exc: NaoEncontradoError):
    return JSONResponse(status_code=404, content={"detail": str(exc)})


@app.exception_handler(ConflitoError)
async def conflito_handler(request: Request, exc: ConflitoError):
    return JSONResponse(status_code=409, content={"detail": str(exc)})


@app.exception_handler(ValueError)
async def valor_invalido_handler(request: Request, exc: ValueError):
    return JSONResponse(status_code=422, content={"detail": str(exc)})


@app.get("/saude", tags=["Operacao"])
def saude() -> dict[str, str]:
    """Sonda para o orquestrador: a aplicação subiu e o banco responde.

    O nginx devolve 404 neste caminho — é sonda interna, não endpoint
    público. Sem autenticação de propósito: um healthcheck que depende de
    credencial falha junto com a autenticação e deixa de ser sonda.
    """
    sessao = SessionLocal()
    try:
        sessao.execute(text("SELECT 1"))
    except Exception as exc:
        raise IndisponivelError("Banco indisponível") from exc
    finally:
        sessao.close()
    return {"status": "ok"}


app.include_router(auth_router)
app.include_router(usuario_router)
app.include_router(conta_router)
app.include_router(convite_router)
app.include_router(transacao_router)
app.include_router(categoria_router)
app.include_router(importacao_router)
app.include_router(projeto_router)
app.include_router(contribuicao_router)
app.include_router(decisao_router)
app.include_router(regra_router)
app.include_router(reporte_router)
app.include_router(contato_router)
app.include_router(sugestao_router)
app.include_router(extrato_modelo_router)
app.include_router(admin_router)
app.include_router(inteligencia_router)
app.include_router(exemplo_router)
app.include_router(anexo_router)
app.include_router(cofre_router)
app.include_router(categorizar_router)
app.include_router(notificacao_router)
app.include_router(painel_router)
app.include_router(plano_router)
app.include_router(apoio_router)
app.include_router(deposito_router)
app.include_router(comentario_router)
app.include_router(indicacao_router)
app.include_router(alerta_router)
app.include_router(entidade_router)
app.include_router(api_v1_router)
