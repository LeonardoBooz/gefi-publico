import logging
from datetime import timedelta
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from src.autenticacao.sessao import (
    LoginRequest,
    OrigemSessao,
    SessaoEmitida,
)
from src.config import (
    BLOQUEIO_TEMPORARIO_BASE_SEG,
    BLOQUEIO_TEMPORARIO_MAX_SEG,
    LIMITE_LOGIN_CONTA,
    MAX_SESSOES_POR_USUARIO,
    MAX_TENTATIVAS_BLOQUEIO,
    MAX_TENTATIVAS_LOGIN,
    SESSAO_DURACAO_MINUTOS,
    SESSAO_VIDA_MAXIMA_HORAS,
)
from src.orm.models import FINALIDADE_REDEFINICAO
from src.orm.models import Sessao as SessaoORM
from src.orm.models import Usuario as UsuarioORM
from src.orm.models import agora
from src.security import (
    conferir_hash,
    gerar_token,
    hash_senha,
    hash_token,
    verificar_senha,
)
from src.service.erros import (
    ContaBloqueadaError,
    ContaTravadaError,
    CsrfInvalidoError,
    EmailNaoConfirmadoError,
    NaoAutenticadoError,
    NaoEncontradoError,
    ProibidoError,
)
from src.service import entidades
from src.service.google import verificar_id_token
from src.service.identidades import resolver_usuario_google
from src.service.limites import consumir, liberar
from src.service.verificacao_email import ServiceVerificacaoEmail

logger = logging.getLogger("gefi.sessoes")

CREDENCIAIS_INVALIDAS = "E-mail ou senha inválidos"


class ServiceSessoes:
    def __init__(
        self, session: Session, origem: OrigemSessao | None = None
    ) -> None:
        self._session = session
        # De onde veio a requisição que está abrindo a sessão. Só o
        # controller sabe disso; o resto do serviço não depende de HTTP.
        self._origem = origem or OrigemSessao()

    @property
    def session(self) -> Session:
        return self._session

    # --- emissão ---------------------------------------------------------

    def _preparar(
        self,
        usuario: UsuarioORM,
        expira_em_absoluto=None,
        origem: OrigemSessao | None = None,
        veio_de: UUID | None = None,
    ) -> SessaoEmitida:
        """Enfileira a sessão nova na transação corrente. NÃO faz commit."""
        momento = agora()
        token = gerar_token()
        csrf = gerar_token()
        expira_em = momento + timedelta(minutes=SESSAO_DURACAO_MINUTOS)
        limite = expira_em_absoluto or (
            momento + timedelta(hours=SESSAO_VIDA_MAXIMA_HORAS)
        )
        # Deslizar não pode esticar a sessão além do teto absoluto.
        expira_em = min(expira_em, limite)

        self._respeitar_teto(usuario.id)

        de = origem or self._origem
        self.session.add(
            SessaoORM(
                token_hash=hash_token(token),
                csrf_hash=hash_token(csrf),
                usuario_id=usuario.id,
                ultimo_acesso_em=momento,
                # O User-Agent vem do cliente e pode ter qualquer tamanho:
                # cortar aqui evita que um cabeçalho gigante derrube o
                # INSERT contra o limite da coluna.
                user_agent=(de.user_agent or None) and de.user_agent[:255],
                ip=de.ip,
                expira_em=expira_em,
                expira_em_absoluto=limite,
                veio_de=veio_de,
            )
        )
        return SessaoEmitida(
            token=token,
            csrf=csrf,
            expira_em=expira_em,
            expira_em_absoluto=limite,
        )

    def _respeitar_teto(self, usuario_id: UUID) -> None:
        """Revoga as mais antigas até caber espaço para mais uma.

        Sem teto, a lista de sessões cresce com tudo que o usuário abriu e
        esqueceu, e cada uma é uma credencial viva. O corte é pela mais
        antiga, que é a com maior chance de estar num aparelho esquecido.
        """
        vivas = self.session.scalars(
            select(SessaoORM)
            .where(
                SessaoORM.usuario_id == usuario_id,
                SessaoORM.revogada_em.is_(None),
            )
            .order_by(SessaoORM.criada_em)
        ).all()

        excedentes = len(vivas) - MAX_SESSOES_POR_USUARIO + 1
        for sessao in vivas[:excedentes] if excedentes > 0 else []:
            sessao.revogada_em = agora()
            logger.info(
                "Sessao %s revogada: teto de %s sessoes por usuario",
                sessao.id,
                MAX_SESSOES_POR_USUARIO,
            )

    def emitir_para(self, usuario: UsuarioORM, expira_em_absoluto) -> SessaoEmitida:
        """Sessão sem credencial: só os exemplos interativos chegam aqui,
        e a sessão morre junto com o exemplo."""
        return self._emitir(usuario, expira_em_absoluto)

    def trocar(self, atual: SessaoORM, para: UsuarioORM, veio_de: UUID | None) -> SessaoEmitida:
        """Troca de conta entre contas vinculadas: encerra a sessão atual e
        abre a da outra conta, sem passar do teto absoluto da original."""
        atual.revogada_em = agora()
        emitida = self._preparar(para, atual.expira_em_absoluto, veio_de=veio_de)
        self.session.commit()
        return emitida

    def _emitir(self, usuario: UsuarioORM, expira_em_absoluto=None) -> SessaoEmitida:
        emitida = self._preparar(usuario, expira_em_absoluto)
        self.session.commit()
        return emitida

    # --- login -----------------------------------------------------------

    def login(self, dados: LoginRequest) -> tuple[SessaoEmitida, UsuarioORM]:
        # Limite por conta, antes de qualquer verificação: a chave é o hash
        # do e-mail SUBMETIDO, exista ele ou não. Limitar só contas reais
        # entregaria, pela diferença de resposta, quais e-mails existem.
        consumir(self.session, "login:conta", dados.email, LIMITE_LOGIN_CONTA)

        usuario = self.session.scalars(
            select(UsuarioORM).where(UsuarioORM.email == dados.email)
        ).first()

        # Hash falso quando o e-mail não existe: mantém o tempo de resposta
        # parecido e evita revelar quais e-mails estão cadastrados.
        if usuario is None or usuario.senha is None:
            hash_senha(dados.senha)
            raise NaoAutenticadoError(CREDENCIAIS_INVALIDAS)

        senha_correta = verificar_senha(dados.senha, usuario.senha)

        # A trava temporária é conferida DEPOIS de comparar a senha, e só é
        # revelada a quem acertou. Para quem errou, a resposta continua
        # sendo a genérica: a trava não pode virar oráculo de e-mails.
        travada_ate = self._travada_ate(usuario)
        if travada_ate is not None:
            if senha_correta:
                falta = int((travada_ate - agora()).total_seconds())
                raise ContaTravadaError(
                    "Tentativas demais. A conta está travada por alguns "
                    "minutos e destrava sozinha.",
                    falta,
                )
            raise NaoAutenticadoError(CREDENCIAIS_INVALIDAS)

        if not senha_correta:
            self._contar_falha(usuario)
            raise NaoAutenticadoError(CREDENCIAIS_INVALIDAS)

        # A senha está certa. Só aqui vale dizer que a conta está bloqueada:
        # antes disso, a mensagem entregaria que o e-mail existe.
        if usuario.bloqueado_em is not None:
            raise ContaBloqueadaError(
                "Conta bloqueada por tentativas seguidas de senha errada. "
                "Redefina a senha pelo link enviado ao seu e-mail."
            )

        if usuario.tentativas_falhas or usuario.bloqueado_ate is not None:
            usuario.tentativas_falhas = 0
            usuario.bloqueado_ate = None
            self.session.commit()

        # Acertou: a cota por conta volta ao zero. Quem sabe a senha não é
        # o atacante que o limite existe para segurar, e sem isto entrar de
        # vários dispositivos seguidos daria 429.
        liberar(self.session, "login:conta", dados.email)

        return self._liberar(usuario)

    @staticmethod
    def _travada_ate(usuario: UsuarioORM):
        """Fim da trava temporária, ou None se ela já passou."""
        if usuario.bloqueado_ate is None:
            return None
        return usuario.bloqueado_ate if agora() < usuario.bloqueado_ate else None

    def _contar_falha(self, usuario: UsuarioORM) -> None:
        """Escala a punição: trava curta que dobra, bloqueio só no fim.

        O bloqueio permanente ficou caro de alcançar de propósito. Antes ele
        vinha no quinto erro, então qualquer pessoa que soubesse o seu e-mail
        trancava a sua conta em cinco requisições e você só voltava indo ao
        e-mail. Agora o caminho até lá passa por esperas que somam dezenas de
        minutos, e o dono da conta se recupera sozinho no meio do caminho.
        """
        if usuario.bloqueado_em is not None:
            return

        usuario.tentativas_falhas += 1
        erros = usuario.tentativas_falhas

        if erros >= MAX_TENTATIVAS_BLOQUEIO:
            usuario.bloqueado_em = agora()
            usuario.bloqueado_ate = None
            self.session.commit()
            self.encerrar_todas(usuario.id)
            logger.warning(
                "Conta %s bloqueada apos %s tentativas", usuario.email, erros
            )
            ServiceVerificacaoEmail(self.session).emitir(
                usuario, FINALIDADE_REDEFINICAO
            )
            return

        if erros >= MAX_TENTATIVAS_LOGIN:
            espera = min(
                BLOQUEIO_TEMPORARIO_BASE_SEG * 2 ** (erros - MAX_TENTATIVAS_LOGIN),
                BLOQUEIO_TEMPORARIO_MAX_SEG,
            )
            usuario.bloqueado_ate = agora() + timedelta(seconds=espera)
            logger.info(
                "Conta %s travada por %ss apos %s erros",
                usuario.email,
                espera,
                erros,
            )

        self.session.commit()

    def login_google(self, credencial: str, convite: str | None = None) -> tuple[SessaoEmitida, UsuarioORM]:
        identidade = verificar_id_token(credencial)
        usuario = resolver_usuario_google(self.session, identidade, convite)
        return self._liberar(usuario)

    def _liberar(self, usuario: UsuarioORM) -> tuple[SessaoEmitida, UsuarioORM]:
        """Barreiras comuns a qualquer meio de entrada."""
        if usuario.conta_excluida or not usuario.conta_ativa:
            raise NaoAutenticadoError("Conta inativa ou excluída")

        # Conta do domínio de uma empresa só entra aprovada (docs/entidades.md).
        motivo = entidades.bloqueio(self.session, usuario)
        if motivo:
            raise ProibidoError(motivo)

        # Exigido de todo mundo, inclusive de quem entrou pelo Google.
        if not usuario.email_verificado:
            ServiceVerificacaoEmail(self.session).emitir(usuario)
            raise EmailNaoConfirmadoError(
                "E-mail ainda não confirmado. Enviamos um novo link de "
                "confirmação para o seu endereço."
            )

        return self._emitir(usuario), usuario

    # --- uso -------------------------------------------------------------

    def resolver(self, token: str) -> tuple[SessaoORM, UsuarioORM]:
        """Valida o token, desliza o prazo de inatividade e devolve a sessão.

        O deslize é o que substituiu o antigo endpoint de renovação: em vez
        de o cliente pedir um token novo (e precisar serializar as chamadas
        para não perder a corrida), o prazo estica sozinho enquanto houver
        uso. O identificador da sessão não muda aqui — rotacioná-lo a cada
        meia hora não protegia de nada e criava a corrida.

        Só grava quando já se passou metade da janela, para não transformar
        toda requisição de leitura numa escrita no banco.
        """
        sessao = self.session.scalars(
            select(SessaoORM).where(SessaoORM.token_hash == hash_token(token))
        ).first()

        if sessao is None or not sessao.esta_ativa():
            raise NaoAutenticadoError("Sessão inválida ou expirada")

        usuario = sessao.usuario
        if usuario.conta_excluida or not usuario.conta_ativa:
            raise NaoAutenticadoError("Conta inativa ou excluída")

        self._deslizar(sessao)
        return sessao, usuario

    def _deslizar(self, sessao: SessaoORM) -> None:
        momento = agora()
        janela = timedelta(minutes=SESSAO_DURACAO_MINUTOS)
        if sessao.expira_em - momento > janela / 2:
            return

        novo_prazo = min(momento + janela, sessao.expira_em_absoluto)
        if novo_prazo <= sessao.expira_em:
            # Encostou no teto absoluto: não há mais o que esticar.
            return

        sessao.expira_em = novo_prazo
        sessao.ultimo_acesso_em = momento
        self.session.commit()

    @staticmethod
    def validar_csrf(sessao: SessaoORM, enviado: str | None) -> None:
        """Confere o token CSRF de uma requisição que muda estado.

        Vale só para quem se autenticou por cookie: o navegador anexa o
        cookie sozinho, então a posse dele não prova que a requisição partiu
        da nossa página. O cabeçalho prova, porque outro site não consegue
        nem ler o cookie de CSRF nem mandar cabeçalho próprio sem preflight.
        """
        if not enviado or not conferir_hash(enviado, sessao.csrf_hash):
            raise CsrfInvalidoError("Token CSRF ausente ou inválido")

    # --- encerramento ----------------------------------------------------

    def rotacionar(self, sessao: SessaoORM, usuario: UsuarioORM) -> SessaoEmitida:
        """Revoga a sessão atual e abre outra, preservando o teto absoluto.

        Usada na troca de senha, que é mudança de privilégio. O UPDATE é
        condicional pelo mesmo motivo de sempre: duas chamadas simultâneas
        disputam a linha e só uma casa com `revogada_em IS NULL`.
        """
        resultado = self.session.execute(
            update(SessaoORM)
            .where(SessaoORM.id == sessao.id, SessaoORM.revogada_em.is_(None))
            .values(revogada_em=agora())
        )
        if resultado.rowcount != 1:
            self.session.rollback()
            raise NaoAutenticadoError("Sessão inválida ou expirada")

        # Mesma transação da revogação: ou os dois efeitos valem, ou nenhum.
        # A origem vem da sessão antiga: é o mesmo aparelho, na mesma
        # requisição, e assim não é preciso levar o contexto HTTP até aqui.
        nova = self._preparar(
            usuario,
            expira_em_absoluto=sessao.expira_em_absoluto,
            origem=OrigemSessao(ip=sessao.ip, user_agent=sessao.user_agent),
        )
        self.session.commit()
        return nova

    def encerrar_por_id(self, sessao_id: UUID) -> None:
        """Revoga a sessão já resolvida pela dependência de autenticação."""
        self.session.execute(
            update(SessaoORM)
            .where(SessaoORM.id == sessao_id, SessaoORM.revogada_em.is_(None))
            .values(revogada_em=agora())
        )
        self.session.commit()

    def listar(self, usuario_id: UUID) -> list[SessaoORM]:
        """Sessões vivas do usuário, da mais recente para a mais antiga."""
        return list(
            self.session.scalars(
                select(SessaoORM)
                .where(
                    SessaoORM.usuario_id == usuario_id,
                    SessaoORM.revogada_em.is_(None),
                    SessaoORM.expira_em > agora(),
                    SessaoORM.expira_em_absoluto > agora(),
                )
                .order_by(SessaoORM.criada_em.desc())
            ).all()
        )

    def encerrar_uma(self, usuario_id: UUID, sessao_id: UUID) -> None:
        """Revoga UMA sessão, desde que ela seja do próprio usuário.

        404 e não 403 quando a sessão é de outra pessoa: confirmar que o id
        existe já seria contar algo sobre a conta alheia. É a mesma escolha
        feita em `autorizacao.garantir`.
        """
        resultado = self.session.execute(
            update(SessaoORM)
            .where(
                SessaoORM.id == sessao_id,
                SessaoORM.usuario_id == usuario_id,
                SessaoORM.revogada_em.is_(None),
            )
            .values(revogada_em=agora())
        )
        if resultado.rowcount != 1:
            self.session.rollback()
            raise NaoEncontradoError(f"Sessão {sessao_id} não encontrada")
        self.session.commit()

    def encerrar_todas(self, usuario_id: UUID, exceto: UUID | None = None) -> int:
        """Revoga as sessões vivas do usuário, menos a apontada em `exceto`.

        `exceto` serve à troca de senha: derruba os outros dispositivos sem
        deslogar quem está fazendo a troca.
        """
        filtros = [
            SessaoORM.usuario_id == usuario_id,
            SessaoORM.revogada_em.is_(None),
        ]
        if exceto is not None:
            filtros.append(SessaoORM.id != exceto)

        sessoes = self.session.scalars(select(SessaoORM).where(*filtros)).all()
        for sessao in sessoes:
            sessao.revogada_em = agora()
        self.session.commit()
        return len(sessoes)
