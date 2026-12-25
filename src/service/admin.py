"""Administração da plataforma: o que chegou de quem usa o Gefi.

Relatos, sugestões e extratos de exemplo vivem em disco, uma pasta por
envio (ver os módulos de cada um). Aqui só se LÊ essas pastas, para quem
mantém o Gefi não precisar entrar no servidor. A única escrita é apagar um
extrato de exemplo antes do prazo, depois de usado.
"""

import json
import re
import shutil
from datetime import timedelta
from pathlib import Path
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src import config
from src.orm.models import TIPO_CONTA_CAIXA, agora
from src.orm.models import Conta as ContaORM
from src.orm.models import Transacao as TransacaoORM
from src.orm.models import Usuario as UsuarioORM
from src.service.erros import NaoEncontradoError
from src.suporte.admin import ExtratoModeloAdmin, RelatoAdmin, ResumoPlataforma, SugestaoAdmin

_PROTOCOLO = re.compile(r"^\d{8}-\d{6}-[0-9a-f]{6}$")


def eh_admin(usuario: UsuarioORM) -> bool:
    return usuario.administra_plataforma


def _registros(diretorio: str, arquivo: str) -> list[dict]:
    raiz = Path(diretorio)
    if not raiz.is_dir():
        return []
    registros = []
    for pasta in raiz.iterdir():
        try:
            registros.append(json.loads((pasta / arquivo).read_text(encoding="utf-8")))
        except (OSError, ValueError):
            continue
    return sorted(registros, key=lambda r: r.get("protocolo", ""), reverse=True)


def _pasta(diretorio: str, protocolo: str) -> Path:
    """A pasta do envio, sem deixar o protocolo virar caminho."""
    pasta = Path(diretorio) / protocolo
    if not _PROTOCOLO.match(protocolo) or not pasta.is_dir():
        raise NaoEncontradoError("Envio não encontrado")
    return pasta


def resumo(session: Session) -> ResumoPlataforma:
    vivos = select(func.count()).select_from(UsuarioORM).where(UsuarioORM.conta_excluida.is_(False))
    return ResumoPlataforma(
        usuarios=session.scalar(vivos),
        usuarios_confirmados=session.scalar(vivos.where(UsuarioORM.email_verificado.is_(True))),
        usuarios_novos_7_dias=session.scalar(
            vivos.where(UsuarioORM.data_inscricao >= agora() - timedelta(days=7))
        ),
        caixas=session.scalar(
            select(func.count()).select_from(ContaORM).where(ContaORM.tipo == TIPO_CONTA_CAIXA)
        ),
        lancamentos=session.scalar(select(func.count()).select_from(TransacaoORM)),
        relatos=len(_registros(config.REPORTES_DIRETORIO, "relato.json")),
        sugestoes=len(_registros(config.SUGESTOES_DIRETORIO, "sugestao.json")),
        extratos_modelo=len(_registros(config.EXTRATOS_MODELO_DIRETORIO, "envio.json")),
    )


def relatos() -> list[RelatoAdmin]:
    return [
        RelatoAdmin(
            protocolo=r["protocolo"],
            quando=r["quando"],
            titulo=r.get("titulo", ""),
            descricao=r.get("descricao", ""),
            esperado=r.get("esperado", ""),
            url=r.get("url", ""),
            navegador=r.get("navegador", ""),
            usuario_email=r.get("usuario_email", ""),
            tem_tela=bool(r.get("tela")),
        )
        for r in _registros(config.REPORTES_DIRETORIO, "relato.json")
    ]


def tela_do_relato(protocolo: str) -> Path:
    arquivo = _pasta(config.REPORTES_DIRETORIO, protocolo) / "tela.png"
    if not arquivo.is_file():
        raise NaoEncontradoError("Relato sem captura de tela")
    return arquivo


def sugestoes() -> list[SugestaoAdmin]:
    return [
        SugestaoAdmin(
            protocolo=r["protocolo"],
            quando=r["quando"],
            texto=r.get("texto", ""),
            url=r.get("url", ""),
            usuario_email=r.get("usuario_email", ""),
            tem_audio=bool(r.get("audio")),
            duracao_segundos=r.get("duracao_segundos"),
        )
        for r in _registros(config.SUGESTOES_DIRETORIO, "sugestao.json")
    ]


def audio_da_sugestao(protocolo: str) -> Path:
    pasta = _pasta(config.SUGESTOES_DIRETORIO, protocolo)
    nome = json.loads((pasta / "sugestao.json").read_text(encoding="utf-8")).get("audio")
    # O nome vem do NOSSO registro ("audio.webm"), mas confere-se assim mesmo.
    if not nome or Path(nome).name != nome or not (pasta / nome).is_file():
        raise NaoEncontradoError("Sugestão sem áudio")
    return pasta / nome


def extratos_modelo(session: Session) -> list[ExtratoModeloAdmin]:
    registros = _registros(config.EXTRATOS_MODELO_DIRETORIO, "envio.json")
    ids = {UUID(r["usuario_id"]) for r in registros if r.get("usuario_id")}
    emails = dict(
        session.execute(select(UsuarioORM.id, UsuarioORM.email).where(UsuarioORM.id.in_(ids))).all()
    ) if ids else {}
    return [
        ExtratoModeloAdmin(
            protocolo=r["protocolo"],
            banco=r["banco"],
            formato=r["formato"],
            nome_arquivo=r["nome_arquivo"],
            observacao=r.get("observacao", ""),
            usuario_email=emails.get(UUID(r["usuario_id"]), "(removido)"),
            enviado_em=r["enviado_em"],
            expira_em=r["expira_em"],
        )
        for r in registros
    ]


def arquivo_do_extrato(protocolo: str) -> Path:
    pasta = _pasta(config.EXTRATOS_MODELO_DIRETORIO, protocolo)
    for formato in ("ofx", "csv"):
        if (pasta / f"extrato.{formato}").is_file():
            return pasta / f"extrato.{formato}"
    raise NaoEncontradoError("Arquivo não encontrado")


def apagar_extrato(protocolo: str) -> None:
    shutil.rmtree(_pasta(config.EXTRATOS_MODELO_DIRETORIO, protocolo))
