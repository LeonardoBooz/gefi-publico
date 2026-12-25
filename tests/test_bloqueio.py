"""Força bruta: trava temporária, bloqueio permanente e redefinição."""

from datetime import timedelta

import pytest
from sqlalchemy import select

from src.config import MAX_TENTATIVAS_BLOQUEIO, MAX_TENTATIVAS_LOGIN
from src.orm.models import FINALIDADE_REDEFINICAO, TokenEmail, Usuario, agora

CREDENCIAL = {"email": "ana@gefi.dev", "senha": "senhaforte123"}
ERRADA = {"email": "ana@gefi.dev", "senha": "chuteAqui123"}


def token_de_redefinicao(session, email):
    """Pega o token em claro pelo serviço — o banco só guarda o hash."""
    from src.service.verificacao_email import ServiceVerificacaoEmail

    usuario = session.scalars(select(Usuario).where(Usuario.email == email)).one()
    return ServiceVerificacaoEmail(session).emitir(usuario, FINALIDADE_REDEFINICAO)


def errar(client, vezes):
    """Erra a senha N vezes, soltando a trava temporária entre as rodadas.

    Sem soltar, as tentativas seguintes bateriam na trava e nem chegariam a
    contar — que é exatamente o efeito desejado em produção, mas aqui o
    objetivo é chegar ao total de erros sem esperar minutos de relógio.
    """
    from src.orm.engine import SessionLocal

    for _ in range(vezes):
        client.post("/auth/login", json=ERRADA)
        sessao = SessionLocal()
        sessao.execute(
            Usuario.__table__.update()
            .where(Usuario.email == ERRADA["email"])
            .where(Usuario.bloqueado_em.is_(None))
            .values(bloqueado_ate=None)
        )
        sessao.commit()
        sessao.close()


def test_erro_de_senha_conta_tentativa(client, session, usuario_confirmado):
    errar(client, 2)

    session.refresh(usuario_confirmado)
    assert usuario_confirmado.tentativas_falhas == 2
    assert usuario_confirmado.bloqueado_em is None


def test_acerto_zera_o_contador(client, session, usuario_confirmado):
    errar(client, 3)

    assert client.post("/auth/login", json=CREDENCIAL).status_code == 200

    session.refresh(usuario_confirmado)
    assert usuario_confirmado.tentativas_falhas == 0


# --- trava temporária ----------------------------------------------------


def test_limite_de_erros_trava_temporariamente(client, session, usuario_confirmado):
    """A primeira punição se solta sozinha: não exige ir ao e-mail."""
    errar(client, MAX_TENTATIVAS_LOGIN - 1)
    client.post("/auth/login", json=ERRADA)

    session.refresh(usuario_confirmado)
    assert usuario_confirmado.bloqueado_ate is not None
    assert usuario_confirmado.bloqueado_em is None


def test_travada_responde_429_com_retry_after(client, usuario_confirmado):
    errar(client, MAX_TENTATIVAS_LOGIN - 1)
    client.post("/auth/login", json=ERRADA)

    resposta = client.post("/auth/login", json=CREDENCIAL)

    assert resposta.status_code == 429
    assert resposta.json()["codigo"] == "conta_travada"
    assert int(resposta.headers["retry-after"]) > 0


def test_trava_nao_revela_a_conta_a_quem_erra_a_senha(client, usuario_confirmado):
    """Sem a senha certa, a resposta continua a genérica de 401."""
    errar(client, MAX_TENTATIVAS_LOGIN - 1)
    client.post("/auth/login", json=ERRADA)

    assert client.post("/auth/login", json=ERRADA).status_code == 401


def test_trava_vencida_libera_sozinha(client, session, usuario_confirmado):
    errar(client, MAX_TENTATIVAS_LOGIN - 1)
    client.post("/auth/login", json=ERRADA)

    session.refresh(usuario_confirmado)
    usuario_confirmado.bloqueado_ate = agora() - timedelta(seconds=1)
    session.commit()

    assert client.post("/auth/login", json=CREDENCIAL).status_code == 200


def test_trava_nao_dispara_email(client, session, usuario_confirmado):
    """Só o bloqueio permanente manda link. Senão vira metralhadora."""
    errar(client, MAX_TENTATIVAS_LOGIN)

    tokens = session.scalars(
        select(TokenEmail).where(
            TokenEmail.usuario_id == usuario_confirmado.id,
            TokenEmail.finalidade == FINALIDADE_REDEFINICAO,
        )
    ).all()
    assert tokens == []


# --- bloqueio permanente -------------------------------------------------


def test_insistencia_bloqueia_de_vez(client, session, usuario_confirmado):
    errar(client, MAX_TENTATIVAS_BLOQUEIO)

    session.refresh(usuario_confirmado)
    assert usuario_confirmado.bloqueado_em is not None


def test_bloqueio_recusa_ate_a_senha_certa(client, usuario_confirmado):
    errar(client, MAX_TENTATIVAS_BLOQUEIO)

    resposta = client.post("/auth/login", json=CREDENCIAL)

    assert resposta.status_code == 403
    assert resposta.json()["codigo"] == "conta_bloqueada"


def test_senha_errada_em_conta_bloqueada_nao_revela_o_bloqueio(
    client, usuario_confirmado
):
    errar(client, MAX_TENTATIVAS_BLOQUEIO)

    assert client.post("/auth/login", json=ERRADA).status_code == 401


def test_bloqueio_dispara_o_link_de_redefinicao(client, session, usuario_confirmado):
    errar(client, MAX_TENTATIVAS_BLOQUEIO)

    tokens = session.scalars(
        select(TokenEmail).where(
            TokenEmail.usuario_id == usuario_confirmado.id,
            TokenEmail.finalidade == FINALIDADE_REDEFINICAO,
        )
    ).all()
    assert len(tokens) == 1


def test_tentativas_depois_do_bloqueio_nao_reenviam_email(
    client, session, usuario_confirmado
):
    """Insistir não pode virar uma metralhadora de e-mails."""
    errar(client, MAX_TENTATIVAS_BLOQUEIO + 5)

    tokens = session.scalars(
        select(TokenEmail).where(
            TokenEmail.usuario_id == usuario_confirmado.id,
            TokenEmail.finalidade == FINALIDADE_REDEFINICAO,
        )
    ).all()
    assert len(tokens) == 1


def test_bloqueio_derruba_as_sessoes_abertas(client, usuario_confirmado, autenticado):
    assert client.get("/auth/eu").status_code == 200

    errar(client, MAX_TENTATIVAS_BLOQUEIO)

    assert client.get("/auth/eu").status_code == 401


@pytest.mark.parametrize("tentativas", [1, 3, MAX_TENTATIVAS_LOGIN - 1])
def test_abaixo_do_limite_nao_trava(client, session, usuario_confirmado, tentativas):
    errar(client, tentativas)

    session.refresh(usuario_confirmado)
    assert usuario_confirmado.bloqueado_ate is None
    assert usuario_confirmado.bloqueado_em is None
    assert client.post("/auth/login", json=CREDENCIAL).status_code == 200


# --- redefinição ---------------------------------------------------------


def test_redefinir_destrava_e_troca_a_senha(client, session, usuario_confirmado):
    errar(client, MAX_TENTATIVAS_BLOQUEIO)
    token = token_de_redefinicao(session, CREDENCIAL["email"])

    resposta = client.post(
        "/auth/senha/redefinir",
        json={"token": token, "nova_senha": "outrasenha456"},
    )

    assert resposta.status_code == 200
    session.refresh(usuario_confirmado)
    assert usuario_confirmado.bloqueado_em is None
    assert usuario_confirmado.bloqueado_ate is None
    assert usuario_confirmado.tentativas_falhas == 0
    assert (
        client.post(
            "/auth/login",
            json={"email": CREDENCIAL["email"], "senha": "outrasenha456"},
        ).status_code
        == 200
    )


def test_senha_antiga_para_de_funcionar(client, session, usuario_confirmado):
    token = token_de_redefinicao(session, CREDENCIAL["email"])
    client.post(
        "/auth/senha/redefinir",
        json={"token": token, "nova_senha": "outrasenha456"},
    )

    assert client.post("/auth/login", json=CREDENCIAL).status_code == 401


def test_token_de_redefinicao_serve_uma_vez_so(client, session, usuario_confirmado):
    token = token_de_redefinicao(session, CREDENCIAL["email"])
    client.post(
        "/auth/senha/redefinir",
        json={"token": token, "nova_senha": "outrasenha456"},
    )

    repetida = client.post(
        "/auth/senha/redefinir",
        json={"token": token, "nova_senha": "maisoutra789"},
    )

    assert repetida.status_code == 404


def test_token_de_confirmacao_nao_serve_para_redefinir(
    client, session, usuario_confirmado
):
    """As finalidades não se misturam."""
    from src.service.verificacao_email import ServiceVerificacaoEmail

    confirmacao = ServiceVerificacaoEmail(session).emitir(usuario_confirmado)

    resposta = client.post(
        "/auth/senha/redefinir",
        json={"token": confirmacao, "nova_senha": "outrasenha456"},
    )

    assert resposta.status_code == 404


def test_token_de_redefinicao_vence_antes_do_de_confirmacao(
    session, usuario_confirmado
):
    """24h é tolerável para confirmar endereço, longo demais para uma
    chave que troca a senha de quem a apresentar."""
    from src.service.verificacao_email import ServiceVerificacaoEmail

    servico = ServiceVerificacaoEmail(session)
    servico.emitir(usuario_confirmado)
    servico.emitir(usuario_confirmado, FINALIDADE_REDEFINICAO)

    tokens = {
        t.finalidade: t
        for t in session.scalars(
            select(TokenEmail).where(TokenEmail.usado_em.is_(None))
        ).all()
    }

    assert (
        tokens[FINALIDADE_REDEFINICAO].expira_em
        < tokens["confirmacao"].expira_em
    )


def test_redefinicao_derruba_as_sessoes(client, session, usuario_confirmado):
    from tests.conftest import entrar

    entrar(client, CREDENCIAL["email"], CREDENCIAL["senha"])
    token = token_de_redefinicao(session, CREDENCIAL["email"])

    client.post(
        "/auth/senha/redefinir",
        json={"token": token, "nova_senha": "outrasenha456"},
    )

    assert client.get("/auth/eu").status_code == 401


def test_pedido_de_redefinicao_nao_revela_cadastro(client, usuario_confirmado):
    existente = client.post(
        "/auth/senha/esquecida", json={"email": CREDENCIAL["email"]}
    )
    inexistente = client.post(
        "/auth/senha/esquecida", json={"email": "ninguem@gefi.dev"}
    )

    assert existente.status_code == inexistente.status_code == 202
    assert existente.json() == inexistente.json()


def test_conta_so_google_nao_recebe_link_de_redefinicao(client, session):
    """Sem senha para trocar, não há o que redefinir."""
    usuario = Usuario(
        nome="Google",
        ultimo_nome="Unico",
        email="google@gefi.dev",
        apelido="google.unico",
        senha=None,
        email_verificado=True,
    )
    session.add(usuario)
    session.commit()

    client.post("/auth/senha/esquecida", json={"email": "google@gefi.dev"})

    tokens = session.scalars(
        select(TokenEmail).where(TokenEmail.usuario_id == usuario.id)
    ).all()
    assert tokens == []


def test_senha_nova_curta_e_recusada(client, session, usuario_confirmado):
    token = token_de_redefinicao(session, CREDENCIAL["email"])

    resposta = client.post(
        "/auth/senha/redefinir", json={"token": token, "nova_senha": "123"}
    )

    assert resposta.status_code == 422
