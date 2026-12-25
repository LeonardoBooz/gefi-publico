"""Importação de extrato: prévia, gravação e histórico.

As duas camadas contra duplicação estão descritas em
`src/integracoes/importadores/extrato.py`. Aqui elas viram regra:

- Arquivo repetido (mesmo hash, mesmo usuário): a importação é RECUSADA
  com 409. A prévia avisa antes, para a pessoa não descobrir no clique.
- Linha repetida (mesma digital na conta): é PULADA em silêncio e contada.
  Recusar o arquivo inteiro por uma linha em comum tornaria impossível
  importar dois extratos de períodos que se tocam — que é o uso normal.

A importação é tudo ou nada: ou entram todas as linhas novas e o registro
do arquivo, ou nada entra. Metade de um extrato gravado é pior do que
nenhum, porque a próxima tentativa já não sabe o que faltou.

Linha que corresponde a um lançamento que o Gefi criou em nome da pessoa
(a saída de uma contribuição, o aporte num depósito) não vira lançamento
novo: o existente é ADOTADO, ganha a digital e a data do banco. Sem isso o
mesmo dinheiro sairia duas vezes (ver src/service/origem.py).
"""

import base64
import binascii
from dataclasses import dataclass
from datetime import timedelta, timezone
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.integracoes.importadores.bancos import LEITORES
from src.integracoes.importadores.extrato import (
    ExtratoInvalidoError,
    ExtratoLido,
    digitais_do_extrato,
    hash_do_arquivo,
)
from src.orm.models import ORIGEM_IMPORTADA
from src.orm.models import ArquivoImportado as ArquivoORM
from src.orm.models import Conta as ContaORM
from src.orm.models import Transacao as TransacaoORM
from src.orm.models import TransacaoFinanceira as TransacaoFinanceiraORM
from src.orm.models import TransaoConta as TransaoContaORM
from src.service import alertas, depositos, origem
from src.service.erros import ConflitoError, NaoEncontradoError
from src.transacao.importacao import (
    ARQUIVO_MAX_BYTES,
    ArquivoImportadoRead,
    ImportacaoCreate,
    ImportacaoPrevia,
    LinhaPrevia,
)

# TRANSACAO.descricao é String(50); descrição de PIX passa disso fácil.
DESCRICAO_MAX = 50

# Para exibir datas em mensagem. O contêiner roda em UTC, e uma importação
# às 22h viraria "amanhã" na frase.
BRASILIA = timezone(timedelta(hours=-3))


@dataclass(frozen=True)
class ArquivoLido:
    banco: str
    nome: str
    hash: str
    extrato: ExtratoLido


class ServiceImportacao:
    def __init__(self, session: Session) -> None:
        self._session = session

    @property
    def session(self) -> Session:
        return self._session

    @staticmethod
    def ler(dados: ImportacaoCreate) -> ArquivoLido:
        """Decodifica e interpreta. Não toca no banco."""
        conteudo = dados.conteudo.strip()
        if conteudo.startswith("data:") and "," in conteudo:
            conteudo = conteudo.split(",", 1)[1]
        try:
            bruto = base64.b64decode(conteudo, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise ConflitoError("O arquivo não pôde ser lido") from exc

        if len(bruto) > ARQUIVO_MAX_BYTES:
            raise ConflitoError(
                "Arquivo grande demais. Exporte um período menor do extrato."
            )

        try:
            extrato = LEITORES[dados.banco](bruto)
        except ExtratoInvalidoError as exc:
            raise ConflitoError(str(exc)) from exc

        return ArquivoLido(
            banco=dados.banco,
            nome=dados.nome_arquivo.strip(),
            hash=hash_do_arquivo(bruto),
            extrato=extrato,
        )

    def _ja_importado(self, usuario_id: UUID, hash_: str) -> ArquivoORM | None:
        return self.session.scalars(
            select(ArquivoORM).where(
                ArquivoORM.usuario_id == usuario_id,
                ArquivoORM.hash_sha256 == hash_,
            )
        ).first()

    def _existentes(self, digitais: list[str]) -> set[str]:
        if not digitais:
            return set()
        return set(
            self.session.scalars(
                select(TransacaoORM.identificador_externo).where(
                    TransacaoORM.identificador_externo.in_(digitais)
                )
            )
        )

    def previa(
        self, conta_id: UUID, usuario_id: UUID, lido: ArquivoLido
    ) -> ImportacaoPrevia:
        linhas = lido.extrato.linhas
        digitais = digitais_do_extrato(conta_id, lido.banco, linhas)
        existentes = self._existentes(digitais)
        anterior = self._ja_importado(usuario_id, lido.hash)

        adotados: set[UUID] = set()
        previa = []
        for linha, digital in zip(linhas, digitais):
            duplicada = digital in existentes
            adota = None
            if not duplicada:
                adota = origem.conciliar(
                    self.session, conta_id, linha.data, linha.valor, linha.credito, adotados
                )
                if adota is not None:
                    adotados.add(adota.id)
            reconhecido = None
            if not duplicada and adota is None:
                reconhecido = depositos.que_reconhece(self.session, conta_id, linha.descricao)
            previa.append(
                LinhaPrevia(
                    data=linha.data,
                    descricao=linha.descricao,
                    valor=linha.valor,
                    credito=linha.credito,
                    duplicada=duplicada,
                    conciliada_com=adota.descricao if adota is not None else None,
                    deposito=reconhecido.nome if reconhecido is not None else None,
                )
            )
        # Conciliada não é nova: o lançamento já existe e já pesa no saldo.
        novas = [p for p in previa if not p.duplicada and p.conciliada_com is None]
        return ImportacaoPrevia(
            banco=lido.banco,
            formato=lido.extrato.formato,
            linhas=previa,
            novas=len(novas),
            duplicadas=sum(1 for p in previa if p.duplicada),
            conciliadas=len(adotados),
            # Só o que vai entrar: é o efeito no saldo que a pessoa está
            # prestes a confirmar.
            entradas=sum((p.valor for p in novas if p.credito), Decimal(0)),
            saidas=sum((p.valor for p in novas if not p.credito), Decimal(0)),
            arquivo_ja_importado=anterior is not None,
            importado_em=anterior.importado_em if anterior else None,
        )

    def importar(
        self, conta_id: UUID, usuario_id: UUID, lido: ArquivoLido
    ) -> ArquivoImportadoRead:
        if self.session.get(ContaORM, conta_id) is None:
            raise NaoEncontradoError(f"Conta {conta_id} não encontrada")

        anterior = self._ja_importado(usuario_id, lido.hash)
        if anterior is not None:
            raise ConflitoError(_mensagem_repetido(anterior))

        linhas = lido.extrato.linhas
        digitais = digitais_do_extrato(conta_id, lido.banco, linhas)
        existentes = self._existentes(digitais)

        importadas = 0
        adotados: set[UUID] = set()
        for linha, digital in zip(linhas, digitais):
            if digital in existentes:
                continue
            adota = origem.conciliar(
                self.session, conta_id, linha.data, linha.valor, linha.credito, adotados
            )
            if adota is not None:
                adotados.add(adota.id)
                adota.identificador_externo = digital
                adota.data_efetivacao = linha.data
                importadas += 1
                continue
            transacao = TransacaoORM(
                descricao=linha.descricao[:DESCRICAO_MAX],
                usuario_id=usuario_id,
                data_efetivacao=linha.data,
                origem=ORIGEM_IMPORTADA,
                identificador_externo=digital,
            )
            self.session.add(transacao)
            self.session.flush()
            self.session.add(
                TransacaoFinanceiraORM(
                    valor=linha.valor, credito=linha.credito, transacao=transacao.id
                )
            )
            self.session.add(
                TransaoContaORM(transacao_id=transacao.id, conta_id=conta_id)
            )
            self.session.flush()
            depositos.ao_importar(self.session, conta_id, transacao, linha.credito, linha.valor)
            importadas += 1

        arquivo = ArquivoORM(
            usuario_id=usuario_id,
            conta_id=conta_id,
            hash_sha256=lido.hash,
            nome_arquivo=lido.nome[:255],
            banco=lido.banco,
            formato=lido.extrato.formato,
            linhas_importadas=importadas,
            linhas_ignoradas=len(linhas) - importadas,
        )
        self.session.add(arquivo)
        try:
            self.session.commit()
        except IntegrityError as exc:
            # Duas importações simultâneas: a outra gravou primeiro o mesmo
            # arquivo ou as mesmas linhas. O rollback desfaz tudo desta.
            self.session.rollback()
            raise ConflitoError(
                "Este extrato acabou de ser importado por outra requisição. "
                "Confira os lançamentos antes de tentar de novo."
            ) from exc
        self.session.refresh(arquivo)
        lido_arquivo = ArquivoImportadoRead.model_validate(arquivo)
        # A fatura paga pode ter chegado neste extrato.
        alertas.depois_de_lancar(self.session, conta_id)
        return lido_arquivo

    def listar(self, conta_id: UUID) -> list[ArquivoImportadoRead]:
        arquivos = self.session.scalars(
            select(ArquivoORM)
            .where(ArquivoORM.conta_id == conta_id)
            .order_by(ArquivoORM.importado_em.desc())
        )
        return [ArquivoImportadoRead.model_validate(a) for a in arquivos]


def _mensagem_repetido(anterior: ArquivoORM) -> str:
    quando = anterior.importado_em.astimezone(BRASILIA).strftime("%d/%m/%Y")
    return (
        f"Você já importou este arquivo em {quando}. Para trazer lançamentos "
        "novos, exporte o extrato de novo no banco — os que já estiverem "
        "aqui são ignorados."
    )
