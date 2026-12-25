"""As predefinições do sistema não dependem do seed de desenvolvimento.

Regressão: categorias e regras eram semeadas atrás de SEED_HABILITADO, e
uma produção com o seed desligado subia sem nenhuma categoria.
"""

from sqlalchemy import func, select

from src import bootstrap
from src.orm.models import Categoria, RegraDecisao
from src.service.categorias import PREDEFINIDAS as CATEGORIAS


def _contar(session, modelo):
    session.expire_all()
    return session.scalar(
        select(func.count()).select_from(modelo).where(modelo.conta_id.is_(None))
    )


def test_seed_desligado_ainda_semeia_predefinicoes(session, monkeypatch):
    monkeypatch.setattr(bootstrap, "SEED_HABILITADO", False)

    bootstrap.executar()

    assert _contar(session, Categoria) == len(CATEGORIAS)
    assert _contar(session, RegraDecisao) > 0


def test_falha_no_usuario_padrao_nao_impede_predefinicoes(session, monkeypatch):
    def quebra(_session):
        raise RuntimeError("SEED_USUARIO_EMAIL vazio, por exemplo")

    monkeypatch.setattr(bootstrap, "SEED_HABILITADO", True)
    monkeypatch.setattr(bootstrap, "semear_usuario", quebra)

    bootstrap.executar()

    assert _contar(session, Categoria) == len(CATEGORIAS)


def test_chave_do_seed_em_branco_usa_o_padrao(monkeypatch):
    """O .env.exemplo traz SEED_USUARIO_EMAIL= vazio; vazio não é e-mail."""
    import importlib

    import src.bootstrap as bootstrap

    monkeypatch.setenv("SEED_USUARIO_EMAIL", "")
    monkeypatch.setenv("SEED_USUARIO_SENHA", "")
    try:
        importlib.reload(bootstrap)
        assert bootstrap.SEED_EMAIL == "admin@gefi.dev"
        assert bootstrap.SEED_SENHA
    finally:
        monkeypatch.undo()
        importlib.reload(bootstrap)
