"""Anexos de decisões, projetos e transações.

Na transação, o anexo é o recibo ou a nota: mesmas regras, pelo caixa da
transação.

No PAGAMENTO de contribuição, é o comprovante que quem pagou manda para a
tesouraria conferir. Esse é mais fechado, porque costuma trazer dados
bancários: só veem e anexam quem deve, quem declarou e a tesouraria. Quem
pagou anexa enquanto a declaração espera conferência; a tesouraria, sempre
(no registro do que recebeu em mão, por exemplo).

Quem pode o quê:
- ver: qualquer membro do caixa;
- anexar: qualquer membro (o link do sofá que a pessoa achou é contexto
  para a votação). Numa decisão, só enquanto ela está aberta: depois de
  votada, o contexto em que se votou não muda;
- remover: quem anexou, ou a tesouraria do caixa.

Imagens e documentos são CIFRADOS no navegador (docs/cofre.md). O servidor
guarda os bytes cifrados no banco e entrega a cada pessoa a chave do
arquivo cifrada para ela, se ela estiver autorizada. Ele não consegue
abrir nada: não tem a chave privada de ninguém.
"""

import base64

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src import config
from src.anexos import imagens, midia
from src.anexos.esquemas import AnexoCreate, AnexoRead
from src.cofre.esquemas import ArquivoCifrado, ChaveDeArquivo, ConteudoRead, Destinatario
from src.service import cofre
from src.orm.models import (
    ANEXO_DOCUMENTO,
    ANEXO_IMAGEM,
    ANEXO_INCORPORACAO,
    ANEXO_LINK,
    ANEXO_VIDEO,
    DECISAO_ABERTA,
    PAGAMENTO_DECLARADO,
    PAPEIS_DA_TESOURARIA,
)
from src.orm.models import Anexo as AnexoORM
from src.orm.models import AnexoChave as AnexoChaveORM
from src.orm.models import ChaveUsuario as ChaveUsuarioORM
from src.orm.models import Contribuicao as ContribuicaoORM
from src.orm.models import Decisao as DecisaoORM
from src.orm.models import PagamentoContribuicao as PagamentoORM
from src.orm.models import Projeto as ProjetoORM
from src.orm.models import Usuario as UsuarioORM
from src.service.autorizacao import Permissao, garantir, garantir_acesso_a_transacao
from src.service.erros import ConflitoError, NaoEncontradoError, ProibidoError


class ServiceAnexos:
    def __init__(self, session: Session) -> None:
        self.session = session

    # ------------------------------------------------------------ donos --

    def _decisao(self, decisao_id: UUID, usuario_id: UUID):
        decisao = self.session.get(DecisaoORM, decisao_id)
        if decisao is None:
            raise NaoEncontradoError(f"Decisão {decisao_id} não encontrada")
        membro = garantir(self.session, Permissao.VER_CONTA, decisao.conta_id, usuario_id)
        return decisao, membro

    def _projeto(self, projeto_id: UUID, usuario_id: UUID):
        projeto = self.session.get(ProjetoORM, projeto_id)
        if projeto is None:
            raise NaoEncontradoError(f"Projeto {projeto_id} não encontrado")
        membro = garantir(self.session, Permissao.VER_CONTA, projeto.conta_id, usuario_id)
        return projeto, membro

    def _transacao(self, transacao_id: UUID, usuario_id: UUID):
        conta_id = garantir_acesso_a_transacao(self.session, transacao_id, usuario_id)
        membro = garantir(self.session, Permissao.VER_CONTA, conta_id, usuario_id)
        return conta_id, membro

    def _pagamento(self, conta_id: UUID, pagamento_id: UUID, usuario_id: UUID):
        pagamento = self.session.get(PagamentoORM, pagamento_id)
        contribuicao = (
            self.session.get(ContribuicaoORM, pagamento.contribuicao_id) if pagamento else None
        )
        membro = garantir(self.session, Permissao.VER_CONTA, conta_id, usuario_id)
        if contribuicao is None or contribuicao.conta_id != conta_id:
            raise NaoEncontradoError("Pagamento não encontrado")
        if not self._lado_do_pagamento(pagamento, contribuicao, usuario_id, membro.papel):
            raise ProibidoError("O comprovante é visto só por quem pagou e pela tesouraria")
        return pagamento, membro

    @staticmethod
    def _lado_do_pagamento(pagamento, contribuicao, usuario_id: UUID, papel: str) -> bool:
        return (
            papel in PAPEIS_DA_TESOURARIA
            or usuario_id in (contribuicao.usuario_id, pagamento.declarado_por)
        )

    # ----------------------------------------------------------- leitura --

    def _ler(self, anexos: list[AnexoORM], usuario_id: UUID, papel: str) -> list[AnexoRead]:
        ids = {a.adicionado_por for a in anexos if a.adicionado_por}
        nomes = {
            u.id: " ".join(p for p in (u.nome, u.ultimo_nome) if p)
            for u in self.session.scalars(select(UsuarioORM).where(UsuarioORM.id.in_(ids)))
        } if ids else {}
        tesouraria = papel in PAPEIS_DA_TESOURARIA
        com_chave = set(
            self.session.scalars(
                select(AnexoChaveORM.anexo_id).where(
                    AnexoChaveORM.usuario_id == usuario_id,
                    AnexoChaveORM.anexo_id.in_([a.id for a in anexos]),
                )
            )
        ) if anexos else set()
        lidos = []
        for a in anexos:
            arquivo = a.tipo in (ANEXO_IMAGEM, ANEXO_DOCUMENTO)
            legado = a.arquivo is not None
            tenho = a.id in com_chave
            lidos.append(
                AnexoRead(
                    id=a.id,
                    tipo=a.tipo,
                    titulo=a.titulo,
                    url=f"/anexos/{a.id}/conteudo" if arquivo else a.url,
                    dominio=midia.dominio(a.url) if a.url and not arquivo else None,
                    adicionado_por=a.adicionado_por,
                    adicionado_por_nome=nomes.get(a.adicionado_por),
                    criado_em=a.criado_em,
                    posso_remover=tesouraria or a.adicionado_por == usuario_id,
                    cifrado=arquivo and not legado,
                    tenho_chave=tenho,
                    legado=legado,
                    # Só para quem pode agir: quem tem a chave repassa; no
                    # legado, quem abrir cifra para todos de uma vez.
                    faltam=cofre.faltam(self.session, a) if (tenho or legado) else [],
                )
            )
        return lidos

    def _lista(self, coluna, valor) -> list[AnexoORM]:
        return list(
            self.session.scalars(
                select(AnexoORM).where(coluna == valor).order_by(AnexoORM.criado_em, AnexoORM.id)
            )
        )

    def da_decisao(self, decisao_id: UUID, usuario_id: UUID) -> list[AnexoRead]:
        _, membro = self._decisao(decisao_id, usuario_id)
        return self._ler(self._lista(AnexoORM.decisao_id, decisao_id), usuario_id, membro.papel)

    def do_projeto(self, projeto_id: UUID, usuario_id: UUID) -> list[AnexoRead]:
        _, membro = self._projeto(projeto_id, usuario_id)
        return self._ler(self._lista(AnexoORM.projeto_id, projeto_id), usuario_id, membro.papel)

    def da_transacao(self, transacao_id: UUID, usuario_id: UUID) -> list[AnexoRead]:
        _, membro = self._transacao(transacao_id, usuario_id)
        return self._ler(self._lista(AnexoORM.transacao_id, transacao_id), usuario_id, membro.papel)

    # ------------------------------------------------------------ escrita --

    def anexar_na_decisao(self, decisao_id: UUID, dados: AnexoCreate, usuario_id: UUID) -> AnexoRead:
        decisao, membro = self._decisao(decisao_id, usuario_id)
        if decisao.situacao != DECISAO_ABERTA:
            raise ConflitoError("A votação já terminou: os anexos dela não mudam mais")
        anexo = self._criar(dados, usuario_id, decisao.conta_id, AnexoORM.decisao_id, decisao_id)
        anexo.decisao_id = decisao_id
        return self._salvar(anexo, usuario_id, membro.papel, dados)

    def anexar_no_projeto(self, projeto_id: UUID, dados: AnexoCreate, usuario_id: UUID) -> AnexoRead:
        projeto, membro = self._projeto(projeto_id, usuario_id)
        anexo = self._criar(dados, usuario_id, projeto.conta_id, AnexoORM.projeto_id, projeto_id)
        anexo.projeto_id = projeto_id
        return self._salvar(anexo, usuario_id, membro.papel, dados)

    def do_pagamento(self, conta_id: UUID, pagamento_id: UUID, usuario_id: UUID) -> list[AnexoRead]:
        _, membro = self._pagamento(conta_id, pagamento_id, usuario_id)
        return self._ler(self._lista(AnexoORM.pagamento_id, pagamento_id), usuario_id, membro.papel)

    def anexar_no_pagamento(
        self, conta_id: UUID, pagamento_id: UUID, dados: AnexoCreate, usuario_id: UUID
    ) -> AnexoRead:
        pagamento, membro = self._pagamento(conta_id, pagamento_id, usuario_id)
        if membro.papel not in PAPEIS_DA_TESOURARIA and pagamento.situacao != PAGAMENTO_DECLARADO:
            raise ConflitoError("Este pagamento já foi conferido: o comprovante não muda mais")
        anexo = self._criar(dados, usuario_id, conta_id, AnexoORM.pagamento_id, pagamento_id)
        anexo.pagamento_id = pagamento_id
        return self._salvar(anexo, usuario_id, membro.papel, dados)

    def anexar_na_transacao(self, transacao_id: UUID, dados: AnexoCreate, usuario_id: UUID) -> AnexoRead:
        conta_id, membro = self._transacao(transacao_id, usuario_id)
        anexo = self._criar(dados, usuario_id, conta_id, AnexoORM.transacao_id, transacao_id)
        anexo.transacao_id = transacao_id
        return self._salvar(anexo, usuario_id, membro.papel, dados)

    def _criar(self, dados: AnexoCreate, usuario_id, conta_id, coluna, valor) -> AnexoORM:
        quantos = self.session.scalar(select(func.count()).select_from(AnexoORM).where(coluna == valor))
        if quantos >= config.ANEXOS_POR_ITEM:
            raise ConflitoError(f"Já são {quantos} anexos: remova algum antes de adicionar outro")

        anexo = AnexoORM(
            conta_id=conta_id, tipo=dados.tipo, titulo=dados.titulo.strip(), adicionado_por=usuario_id
        )
        if dados.tipo in (ANEXO_IMAGEM, ANEXO_DOCUMENTO):
            # Quem será autorizado depende do dono, que o chamador põe logo
            # depois; as chaves são conferidas em _salvar.
            anexo.cifrado, anexo.iv, anexo.mime = self._bytes_cifrados(dados.arquivo, dados.tipo)
        elif dados.tipo == ANEXO_LINK:
            anexo.url = midia.link(dados.url)
        elif dados.tipo == ANEXO_VIDEO:
            anexo.url = midia.exigir_video(dados.url)
        elif dados.tipo == ANEXO_INCORPORACAO:
            anexo.url = midia.incorporacao(dados.url)
        return anexo

    @staticmethod
    def _bytes_cifrados(arquivo: ArquivoCifrado, tipo: str) -> tuple[bytes, str, str]:
        """Confere forma e tamanho; o conteúdo, o servidor não tem como ver."""
        bruto = base64.b64decode(arquivo.cifrado)
        maximo = config.ANEXO_DOCUMENTO_MAX_BYTES if tipo == ANEXO_DOCUMENTO else config.ANEXO_MAX_BYTES
        # +16: a etiqueta de autenticação do AES-GCM.
        if len(bruto) > maximo + 16:
            raise ConflitoError("O documento é grande demais" if tipo == ANEXO_DOCUMENTO else "A imagem é grande demais")
        if len(bruto) <= 16:
            raise ConflitoError("O arquivo chegou vazio")
        if len(base64.b64decode(arquivo.iv)) != 12:
            raise ConflitoError("Vetor de inicialização inválido")
        return bruto, arquivo.iv, arquivo.mime

    def _gravar_chaves(
        self, anexo: AnexoORM, chaves: list[ChaveDeArquivo], usuario_id: UUID, exigir_propria: bool
    ) -> None:
        """Só para autorizados que têm cofre; e quem envia tem de incluir a sua."""
        autorizados = cofre.autorizados_do_anexo(self.session, anexo)
        destinos = {c.usuario_id for c in chaves}
        if len(destinos) != len(chaves):
            raise ConflitoError("Chave repetida para a mesma pessoa")
        if exigir_propria and usuario_id not in destinos:
            raise ConflitoError("Inclua a sua própria chave: sem ela, nem você abriria o arquivo")
        if destinos - autorizados:
            raise ProibidoError("Há chave para quem não pode ver este arquivo")
        com_cofre = set(
            self.session.scalars(
                select(ChaveUsuarioORM.usuario_id).where(ChaveUsuarioORM.usuario_id.in_(destinos))
            )
        )
        if destinos - com_cofre:
            raise ConflitoError("Há chave para quem ainda não criou o cofre")
        ja_tem = set(
            self.session.scalars(
                select(AnexoChaveORM.usuario_id).where(AnexoChaveORM.anexo_id == anexo.id)
            )
        )
        for c in chaves:
            if c.usuario_id not in ja_tem:
                self.session.add(AnexoChaveORM(anexo_id=anexo.id, usuario_id=c.usuario_id, chave=c.chave))

    def _salvar(self, anexo: AnexoORM, usuario_id: UUID, papel: str, dados: AnexoCreate) -> AnexoRead:
        self.session.add(anexo)
        if anexo.cifrado is not None:
            self.session.flush()
            try:
                self._gravar_chaves(anexo, dados.arquivo.chaves, usuario_id, exigir_propria=True)
            except Exception:
                self.session.rollback()
                raise
        self.session.commit()
        return self._ler([anexo], usuario_id, papel)[0]

    def _do_caixa(self, anexo_id: UUID, usuario_id: UUID):
        anexo = self.session.get(AnexoORM, anexo_id)
        if anexo is None:
            raise NaoEncontradoError("Anexo não encontrado")
        membro = garantir(self.session, Permissao.VER_CONTA, anexo.conta_id, usuario_id)
        if anexo.pagamento_id is not None:
            pagamento = self.session.get(PagamentoORM, anexo.pagamento_id)
            contribuicao = self.session.get(ContribuicaoORM, pagamento.contribuicao_id)
            # Para os outros membros, o comprovante não existe.
            if not self._lado_do_pagamento(pagamento, contribuicao, usuario_id, membro.papel):
                raise NaoEncontradoError("Anexo não encontrado")
        return anexo, membro

    def remover(self, anexo_id: UUID, usuario_id: UUID) -> None:
        anexo, membro = self._do_caixa(anexo_id, usuario_id)
        if anexo.adicionado_por != usuario_id and membro.papel not in PAPEIS_DA_TESOURARIA:
            raise ProibidoError("Só quem anexou ou a tesouraria pode remover")
        if anexo.decisao_id is not None:
            decisao = self.session.get(DecisaoORM, anexo.decisao_id)
            if decisao.situacao != DECISAO_ABERTA:
                raise ConflitoError("A votação já terminou: os anexos dela não mudam mais")
        if anexo.pagamento_id is not None and membro.papel not in PAPEIS_DA_TESOURARIA:
            pagamento = self.session.get(PagamentoORM, anexo.pagamento_id)
            if pagamento.situacao != PAGAMENTO_DECLARADO:
                raise ConflitoError("Este pagamento já foi conferido: o comprovante fica")
        arquivo = anexo.arquivo
        self.session.delete(anexo)
        self.session.commit()
        imagens.apagar(arquivo)

    # ------------------------------------------------------------- cofre --

    def destinatarios(self, conta_id: UUID, pagamento_id: UUID | None) -> list[Destinatario]:
        """Para quem cifrar um arquivo novo deste item (a autorização já foi conferida)."""
        return cofre.destinatarios(self.session, cofre.autorizados(self.session, conta_id, pagamento_id))

    def destinatarios_da_decisao(self, decisao_id: UUID, usuario_id: UUID) -> list[Destinatario]:
        decisao, _ = self._decisao(decisao_id, usuario_id)
        return self.destinatarios(decisao.conta_id, None)

    def destinatarios_do_projeto(self, projeto_id: UUID, usuario_id: UUID) -> list[Destinatario]:
        projeto, _ = self._projeto(projeto_id, usuario_id)
        return self.destinatarios(projeto.conta_id, None)

    def destinatarios_da_transacao(self, transacao_id: UUID, usuario_id: UUID) -> list[Destinatario]:
        conta_id, _ = self._transacao(transacao_id, usuario_id)
        return self.destinatarios(conta_id, None)

    def destinatarios_do_pagamento(self, conta_id: UUID, pagamento_id: UUID, usuario_id: UUID) -> list[Destinatario]:
        self._pagamento(conta_id, pagamento_id, usuario_id)
        return self.destinatarios(conta_id, pagamento_id)

    def conteudo(self, anexo_id: UUID, usuario_id: UUID) -> ConteudoRead:
        """Os bytes cifrados e a chave do arquivo cifrada para quem pediu."""
        anexo, _ = self._do_caixa(anexo_id, usuario_id)
        if anexo.arquivo is not None:
            bruto, mime = imagens.ler(anexo.arquivo)
            return ConteudoRead(
                cifrado=base64.b64encode(bruto).decode(), iv=None, mime=mime, chave=None, legado=True
            )
        if anexo.cifrado is None:
            raise NaoEncontradoError("Anexo sem arquivo")
        chave = self.session.get(AnexoChaveORM, (anexo.id, usuario_id))
        return ConteudoRead(
            cifrado=base64.b64encode(anexo.cifrado).decode(),
            iv=anexo.iv,
            mime=anexo.mime,
            chave=chave.chave if chave else None,
        )

    def repassar(self, anexo_id: UUID, chaves: list[ChaveDeArquivo], usuario_id: UUID) -> AnexoRead:
        """Quem já abre o arquivo entrega a chave a quem chegou depois."""
        anexo, membro = self._do_caixa(anexo_id, usuario_id)
        if self.session.get(AnexoChaveORM, (anexo.id, usuario_id)) is None:
            raise ProibidoError("Só quem já tem a chave do arquivo pode repassá-la")
        self._gravar_chaves(anexo, chaves, usuario_id, exigir_propria=False)
        self.session.commit()
        return self._ler([anexo], usuario_id, membro.papel)[0]

    def cifrar_legado(self, anexo_id: UUID, arquivo: ArquivoCifrado, usuario_id: UUID) -> AnexoRead:
        """A imagem de antes do cofre volta cifrada; a cópia aberta sai do disco."""
        anexo, membro = self._do_caixa(anexo_id, usuario_id)
        if anexo.arquivo is None:
            raise ConflitoError("Este anexo já está cifrado")
        nome = anexo.arquivo
        anexo.cifrado, anexo.iv, anexo.mime = self._bytes_cifrados(arquivo, anexo.tipo)
        anexo.arquivo = None
        self._gravar_chaves(anexo, arquivo.chaves, usuario_id, exigir_propria=True)
        self.session.commit()
        imagens.apagar(nome)
        return self._ler([anexo], usuario_id, membro.papel)[0]


def apagar_da_transacao(session: Session, transacao_id: UUID) -> None:
    """Para a remoção do lançamento. Não faz commit."""
    arquivos = list(
        session.scalars(
            select(AnexoORM.arquivo).where(
                AnexoORM.transacao_id == transacao_id, AnexoORM.arquivo.is_not(None)
            )
        )
    )
    session.execute(AnexoORM.__table__.delete().where(AnexoORM.transacao_id == transacao_id))
    for nome in arquivos:
        imagens.apagar(nome)


def apagar_do_caixa(session: Session, conta_id: UUID) -> None:
    """Para a remoção do caixa e o expurgo. Não faz commit."""
    arquivos = list(
        session.scalars(
            select(AnexoORM.arquivo).where(AnexoORM.conta_id == conta_id, AnexoORM.arquivo.is_not(None))
        )
    )
    session.execute(AnexoORM.__table__.delete().where(AnexoORM.conta_id == conta_id))
    for nome in arquivos:
        imagens.apagar(nome)
