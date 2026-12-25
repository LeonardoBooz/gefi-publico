"""Extratos de exemplo, enviados por vontade da pessoa, para novos leitores.

O Gefi só lê o extrato dos bancos que conhece (ver src/integracoes). Para
aprender um banco novo é preciso ver um arquivo real dele, e um arquivo
real é um extrato com dados pessoais: nomes, valores, contrapartes. Daí as
regras desta parte, que são a política mostrada na tela:

- só com consentimento explícito, a cada envio;
- guardado só em disco, numa pasta por envio; NÃO vai por e-mail (o aviso
  diz só que chegou um arquivo), porque uma cópia numa caixa de entrada
  escaparia do prazo de retenção;
- apagado ao fim de `EXTRATO_MODELO_RETENCAO_DIAS` (30) pelo expurgo
  periódico, ou antes, quando a própria pessoa pede;
- usado só para escrever e testar o leitor. Os testes do repositório usam
  extratos sintéticos (tests/extratos_ailos.py), nunca o arquivo enviado.
"""

import base64
import binascii
import json
import logging
import re
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import UUID, uuid4

from src import config
from src.notificacao.email import enviar_aviso
from src.service.erros import ConflitoError, NaoEncontradoError
from src.suporte.extrato_modelo import ExtratoModeloCreate, ExtratoModeloRead

logger = logging.getLogger("gefi.extratos_modelo")

_PROTOCOLO = re.compile(r"^\d{8}-\d{6}-[0-9a-f]{6}$")
_PREFIXO_DATA_URL = re.compile(r"^data:[\w/.+-]*(;[\w=-]+)*;base64,", re.IGNORECASE)


def _pasta() -> Path:
    return Path(config.EXTRATOS_MODELO_DIRETORIO)


def _decodificar(conteudo: str) -> bytes:
    limite = config.EXTRATO_MODELO_MAX_BYTES
    conteudo = _PREFIXO_DATA_URL.sub("", conteudo.strip())
    if len(conteudo) > limite * 4 // 3 + 16:
        raise ConflitoError("O arquivo passa de 2 MB")
    try:
        bruto = base64.b64decode(conteudo, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ConflitoError("O arquivo não pôde ser lido") from exc
    if not bruto:
        raise ConflitoError("O arquivo está vazio")
    if len(bruto) > limite:
        raise ConflitoError("O arquivo passa de 2 MB")
    return bruto


def formato_do_extrato(bruto: bytes) -> str | None:
    """'ofx', 'csv' ou None, pelo conteúdo e não pela extensão declarada."""
    try:
        texto = bruto.decode("utf-8")
    except UnicodeDecodeError:
        texto = bruto.decode("latin-1")
    if "\x00" in texto:
        return None  # binário: planilha, PDF, imagem
    inicio = texto.lstrip("﻿ \r\n\t")[:4096].upper()
    if inicio.startswith("OFXHEADER") or "<OFX>" in inicio or (
        inicio.startswith("<?XML") and "<OFX" in inicio
    ):
        return "ofx"
    linhas = [linha for linha in texto.splitlines() if linha.strip()]
    if len(linhas) >= 2 and any(sep in linhas[0] for sep in (";", ",", "\t")):
        return "csv"
    return None


def _ler(pasta: Path) -> dict | None:
    try:
        return json.loads((pasta / "envio.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _leitura(registro: dict) -> ExtratoModeloRead:
    return ExtratoModeloRead(
        protocolo=registro["protocolo"],
        banco=registro["banco"],
        formato=registro["formato"],
        nome_arquivo=registro["nome_arquivo"],
        enviado_em=registro["enviado_em"],
        expira_em=registro["expira_em"],
    )


def registrar(dados: ExtratoModeloCreate, usuario_id: UUID, usuario_nome: str) -> ExtratoModeloRead:
    bruto = _decodificar(dados.conteudo)
    formato = formato_do_extrato(bruto)
    if formato is None:
        raise ConflitoError("Envie o extrato em .ofx ou .csv, como o banco exporta")

    agora = datetime.now(timezone.utc)
    protocolo = f"{agora:%Y%m%d-%H%M%S}-{uuid4().hex[:6]}"
    expira = agora + timedelta(days=config.EXTRATO_MODELO_RETENCAO_DIAS)
    registro = {
        "protocolo": protocolo,
        "banco": dados.banco.strip(),
        "formato": formato,
        # Só para exibição: o arquivo em disco tem nome nosso, nunca o dele.
        "nome_arquivo": Path(dados.nome_arquivo).name[:120],
        "observacao": dados.observacao.strip(),
        "usuario_id": str(usuario_id),
        "enviado_em": agora.isoformat(),
        "expira_em": expira.isoformat(),
        "consentimento": True,
    }
    pasta = _pasta() / protocolo
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / f"extrato.{formato}").write_bytes(bruto)
    (pasta / "envio.json").write_text(json.dumps(registro, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.warning("Extrato de exemplo %s (%s)", protocolo, registro["banco"])

    if config.CONTATO_EMAIL:
        # Sem anexo, de propósito: ver o docstring do módulo.
        enviar_aviso(
            config.CONTATO_EMAIL,
            f"Extrato de exemplo: {registro['banco']} ({protocolo})",
            f"{usuario_nome} enviou um extrato {formato.upper()} do {registro['banco']} "
            f"para criarmos o leitor. Está no servidor, em "
            f"{config.EXTRATOS_MODELO_DIRETORIO}/{protocolo}, e será apagado em "
            f"{expira:%d/%m/%Y}.\n\nObservação: {registro['observacao'] or '-'}",
            protocolo,
        )
    return _leitura(registro)


def listar(usuario_id: UUID) -> list[ExtratoModeloRead]:
    if not _pasta().is_dir():
        return []
    meus = [
        registro
        for pasta in _pasta().iterdir()
        if pasta.is_dir() and (registro := _ler(pasta)) and registro.get("usuario_id") == str(usuario_id)
    ]
    return [_leitura(r) for r in sorted(meus, key=lambda r: r["enviado_em"], reverse=True)]


def apagar(protocolo: str, usuario_id: UUID) -> None:
    """A pessoa apaga o próprio envio antes do prazo. De outra pessoa: 404."""
    pasta = _pasta() / protocolo
    registro = _ler(pasta) if _PROTOCOLO.match(protocolo) else None
    if registro is None or registro.get("usuario_id") != str(usuario_id):
        raise NaoEncontradoError("Envio não encontrado")
    shutil.rmtree(pasta, ignore_errors=True)
    logger.warning("Extrato de exemplo %s apagado a pedido", protocolo)


def apagar_da_pessoa(usuario_id: UUID) -> None:
    """Na exclusão da conta do usuário: nada dele fica para trás."""
    for envio in listar(usuario_id):
        shutil.rmtree(_pasta() / envio.protocolo, ignore_errors=True)


def expurgar(agora: datetime | None = None) -> int:
    """Apaga o que passou do prazo. Devolve quantos envios foram apagados.

    Pasta sem envio.json legível também sai, depois do prazo contado pela
    data do diretório: sem o registro não há como saber de quem é, e o
    arquivo não pode ficar para sempre.
    """
    if not _pasta().is_dir():
        return 0
    agora = agora or datetime.now(timezone.utc)
    retencao = timedelta(days=config.EXTRATO_MODELO_RETENCAO_DIAS)
    apagados = 0
    for pasta in _pasta().iterdir():
        if not pasta.is_dir():
            continue
        registro = _ler(pasta)
        if registro is not None:
            vencido = datetime.fromisoformat(registro["expira_em"]) <= agora
        else:
            criada = datetime.fromtimestamp(pasta.stat().st_mtime, timezone.utc)
            vencido = criada + retencao <= agora
        if vencido:
            shutil.rmtree(pasta, ignore_errors=True)
            apagados += 1
    if apagados:
        logger.info("Expurgo de extratos de exemplo: %s apagados", apagados)
    return apagados
