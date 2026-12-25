"""Expurgo de tokens: só sai o que está morto há mais de um dia."""

from datetime import timedelta

import pytest
from sqlalchemy import select

from src.orm.manutencao import limpar_tokens_expirados
from src.orm.models import Sessao, TokenEmail, agora


@pytest.fixture
def agora_fixo():
    return agora()


def criar_sessao(session, usuario, rotulo, expira_absoluto, revogada=None):
    session.add(
        Sessao(
            token_hash=rotulo.ljust(64, "0"),
            csrf_hash=rotulo.ljust(64, "c"),
            usuario_id=usuario.id,
            expira_em=expira_absoluto,
            expira_em_absoluto=expira_absoluto,
            revogada_em=revogada,
        )
    )


def criar_token(session, usuario, rotulo, expira, usado=None):
    session.add(
        TokenEmail(
            token_hash=rotulo.ljust(64, "0"),
            usuario_id=usuario.id,
            email=usuario.email,
            expira_em=expira,
            usado_em=usado,
        )
    )


def rotulos(session, modelo):
    return {linha.token_hash.rstrip("0") for linha in session.scalars(select(modelo))}


def test_preserva_sessao_viva_e_recem_morta(session, usuario_confirmado, agora_fixo):
    criar_sessao(session, usuario_confirmado, "viva", agora_fixo + timedelta(hours=6))
    criar_sessao(session, usuario_confirmado, "morta1h", agora_fixo - timedelta(hours=1))
    session.commit()

    limpar_tokens_expirados(session, retencao_dias=1)

    assert rotulos(session, Sessao) == {"viva", "morta1h"}


def test_remove_sessao_morta_ha_mais_de_um_dia(session, usuario_confirmado, agora_fixo):
    criar_sessao(session, usuario_confirmado, "viva", agora_fixo + timedelta(hours=6))
    criar_sessao(session, usuario_confirmado, "morta2d", agora_fixo - timedelta(days=2))
    session.commit()

    removidas = limpar_tokens_expirados(session, retencao_dias=1)

    assert removidas["SESSAO"] == 1
    assert rotulos(session, Sessao) == {"viva"}


def test_remove_sessao_revogada_ha_mais_de_um_dia(
    session, usuario_confirmado, agora_fixo
):
    """Lixo da rotação: revogada, mas com teto absoluto ainda no futuro."""
    futuro = agora_fixo + timedelta(hours=6)
    criar_sessao(session, usuario_confirmado, "rev1h", futuro, agora_fixo - timedelta(hours=1))
    criar_sessao(session, usuario_confirmado, "rev2d", futuro, agora_fixo - timedelta(days=2))
    session.commit()

    limpar_tokens_expirados(session, retencao_dias=1)

    assert rotulos(session, Sessao) == {"rev1h"}


def test_tokens_de_email_seguem_a_mesma_regra(session, usuario_confirmado, agora_fixo):
    futuro = agora_fixo + timedelta(hours=6)
    criar_token(session, usuario_confirmado, "vivo", futuro)
    criar_token(session, usuario_confirmado, "venc2d", agora_fixo - timedelta(days=2))
    criar_token(session, usuario_confirmado, "usado2d", futuro, agora_fixo - timedelta(days=2))
    session.commit()

    removidas = limpar_tokens_expirados(session, retencao_dias=1)

    assert removidas["TOKEN_EMAIL"] == 2
    assert rotulos(session, TokenEmail) == {"vivo"}


def test_expurgo_e_idempotente(session, usuario_confirmado, agora_fixo):
    criar_sessao(session, usuario_confirmado, "morta2d", agora_fixo - timedelta(days=2))
    session.commit()

    limpar_tokens_expirados(session, retencao_dias=1)
    segunda = limpar_tokens_expirados(session, retencao_dias=1)

    assert segunda == {"SESSAO": 0, "TOKEN_EMAIL": 0, "LIMITE_TAXA": 0}


def test_saude_responde_sem_autenticacao(client):
    """Sonda do orquestrador: não pode depender de credencial, senão falha
    junto com a autenticação e deixa de ser sonda."""
    resposta = client.get("/saude")

    assert resposta.status_code == 200
    assert resposta.json() == {"status": "ok"}
