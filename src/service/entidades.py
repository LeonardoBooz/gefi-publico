"""Entidades (empresas por domínio) e o vínculo entre conta pessoal e corporativa.

O desenho está em docs/entidades.md. Em resumo:

- a entidade prova o domínio por um registro DNS TXT;
- toda conta com e-mail confirmado do domínio entra como pendente, e um
  administrador aprova; pendente, recusada ou suspensa, não entra no Gefi;
- a pessoa vincula a conta corporativa à pessoal provando que tem o e-mail
  (link enviado a ele); a troca vai só da pessoal para a corporativa.
"""

import logging
import secrets
from datetime import timedelta
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from src.config import CONFIRMACAO_EMAIL_VALIDADE_HORAS, LIMITE_EMAIL_CONTA
from src.contas.usuario import UsuarioPublico
from src.contas.membros import MembroCreate
from src.entidades.esquemas import (
    AcessoEmLote,
    AcessoResultado,
    CaixaDaEntidade,
    ChaveApiCreate,
    ChaveApiCriada,
    ChaveApiRead,
    PessoaNoCaixa,
    Recusa,
    EntidadeCreate,
    EntidadeRead,
    MembroDaEntidade,
    MembroDaEntidadeUpdate,
    MinhaEntidadeRead,
    VinculoRead,
)
from src.notificacao.email import enviar_vinculo
from src.orm.models import (
    ENTIDADE_ADMINISTRADOR,
    ENTIDADE_ATIVO,
    ENTIDADE_MEMBRO,
    ENTIDADE_PENDENTE,
    ENTIDADE_RECUSADO,
    ENTIDADE_SUSPENSO,
    FINALIDADE_VINCULO,
    PAPEL_ADMINISTRADOR,
    agora,
)
from src.orm.models import ChaveApi as ChaveORM
from src.orm.models import Conta as ContaORM
from src.orm.models import Entidade as EntidadeORM
from src.orm.models import Membros as MembroCaixaORM
from src.orm.models import MembroEntidade as MembroORM
from src.orm.models import TokenEmail as TokenEmailORM
from src.orm.models import Usuario as UsuarioORM
from src.orm.models import VinculoConta as VinculoORM
from src.security import gerar_token, hash_token
from src.service import apelidos, conta_pessoal
from src.service.contas import ServiceContas
from src.service.erros import ConflitoError, NaoEncontradoError, ProibidoError
from src.service.limites import consumir
from src.service.notificacoes import notificar

logger = logging.getLogger("gefi.entidades")

REGISTRO_DNS = "_gefi"
PREFIXO_DNS = "gefi-verificacao="

# Domínio de e-mail gratuito não é de empresa nenhuma: ninguém pode
# reivindicar gmail.com, nem vincular uma "conta corporativa" nele.
DOMINIOS_GRATUITOS = frozenset({
    "gmail.com", "googlemail.com", "outlook.com", "outlook.com.br", "hotmail.com", "hotmail.com.br",
    "live.com", "msn.com", "yahoo.com", "yahoo.com.br", "ymail.com", "icloud.com", "me.com", "mac.com",
    "aol.com", "proton.me", "protonmail.com", "pm.me", "gmx.com", "gmx.net", "zoho.com", "yandex.com",
    "mail.com", "tutanota.com", "bol.com.br", "uol.com.br", "terra.com.br", "ig.com.br", "globo.com",
    "globomail.com", "r7.com", "exemplo.invalid",
})


def dominio_de(email: str) -> str:
    return email.rsplit("@", 1)[-1].strip().lower()


def eh_gratuito(dominio: str) -> bool:
    return dominio in DOMINIOS_GRATUITOS


def consultar_txt(nome: str) -> list[str]:
    """Os valores TXT de um nome. Separado para os testes trocarem."""
    import dns.exception
    import dns.resolver

    try:
        respostas = dns.resolver.resolve(nome, "TXT", lifetime=5)
    except (dns.exception.DNSException, OSError):
        return []
    return [b"".join(r.strings).decode(errors="replace") for r in respostas]


def entidade_do_dominio(session: Session, dominio: str) -> EntidadeORM | None:
    """A entidade VERIFICADA que é dona do domínio, se houver."""
    return session.scalars(
        select(EntidadeORM).where(EntidadeORM.dominio == dominio, EntidadeORM.verificada_em.is_not(None))
    ).first()


def _admins(session: Session, entidade_id: UUID) -> set[UUID]:
    return set(session.scalars(select(MembroORM.usuario_id).where(
        MembroORM.entidade_id == entidade_id, MembroORM.papel == ENTIDADE_ADMINISTRADOR,
        MembroORM.situacao == ENTIDADE_ATIVO)))


def _vinculo_do_usuario(session: Session, usuario_id: UUID) -> MembroORM | None:
    return session.scalars(select(MembroORM).where(MembroORM.usuario_id == usuario_id)).first()


def ao_confirmar_email(session: Session, usuario: UsuarioORM) -> None:
    """E-mail do domínio de uma entidade confirmado: a conta pede para entrar."""
    if usuario.em_exemplo or not usuario.email_verificado:
        return
    entidade = entidade_do_dominio(session, dominio_de(usuario.email))
    if entidade is None or _vinculo_do_usuario(session, usuario.id) is not None:
        return
    session.add(MembroORM(entidade_id=entidade.id, usuario_id=usuario.id))
    session.commit()
    notificar(session, _admins(session, entidade.id), "entidade_pedido",
              f"{usuario.nome} {usuario.ultimo_nome or ''}".strip() + f" pede para entrar em {entidade.nome}",
              f"{usuario.email} confirmou o e-mail. Aprove ou recuse.", "/empresa")


def bloqueio(session: Session, usuario: UsuarioORM) -> str | None:
    """Por que a conta não pode entrar no Gefi agora, ou None.

    Conta do domínio de uma entidade verificada só entra ativa. Quem não
    tem registro ainda (domínio verificado depois do e-mail) ganha o
    pedido aqui mesmo.
    """
    # E-mail não confirmado ainda não prova nada: quem barra é a confirmação.
    if not usuario.email_verificado or usuario.em_exemplo:
        return None
    entidade = entidade_do_dominio(session, dominio_de(usuario.email))
    if entidade is None:
        return None
    membro = _vinculo_do_usuario(session, usuario.id)
    if membro is None:
        ao_confirmar_email(session, usuario)
        membro = _vinculo_do_usuario(session, usuario.id)
    if membro is None or membro.entidade_id != entidade.id:
        return f"Esta conta é de {entidade.nome}. Peça acesso à administração da empresa."
    if membro.situacao == ENTIDADE_PENDENTE:
        return f"Seu acesso a {entidade.nome} aguarda a aprovação da administração da empresa."
    if membro.situacao in (ENTIDADE_SUSPENSO, ENTIDADE_RECUSADO):
        return f"O acesso desta conta foi bloqueado pela administração de {entidade.nome}."
    return None


class ServiceEntidades:
    def __init__(self, session: Session) -> None:
        self.session = session

    # --- leitura ---------------------------------------------------------

    def _ler(self, entidade: EntidadeORM, membro: MembroORM | None) -> EntidadeRead:
        admin = membro is not None and membro.papel == ENTIDADE_ADMINISTRADOR and membro.situacao == ENTIDADE_ATIVO
        return EntidadeRead(
            id=entidade.id, nome=entidade.nome, dominio=entidade.dominio,
            verificada=entidade.verificada_em is not None, verificada_em=entidade.verificada_em,
            registro_dns=f"{REGISTRO_DNS}.{entidade.dominio}" if admin else None,
            valor_dns=f"{PREFIXO_DNS}{entidade.codigo}" if admin else None,
            membros_ativos=self.session.scalar(select(func.count()).where(
                MembroORM.entidade_id == entidade.id, MembroORM.situacao == ENTIDADE_ATIVO)) or 0,
            pendentes=self.session.scalar(select(func.count()).where(
                MembroORM.entidade_id == entidade.id, MembroORM.situacao == ENTIDADE_PENDENTE)) or 0,
        )

    def minha(self, usuario: UsuarioORM) -> MinhaEntidadeRead:
        dominio = dominio_de(usuario.email)
        membro = _vinculo_do_usuario(self.session, usuario.id)
        entidade = self.session.get(EntidadeORM, membro.entidade_id) if membro else None
        return MinhaEntidadeRead(
            dominio=dominio,
            dominio_gratuito=eh_gratuito(dominio),
            pode_criar=membro is None and not eh_gratuito(dominio) and usuario.email_verificado
            and entidade_do_dominio(self.session, dominio) is None and not usuario.em_exemplo,
            entidade=self._ler(entidade, membro) if entidade else None,
            papel=membro.papel if membro else None,
            situacao=membro.situacao if membro else None,
        )

    def _admin(self, entidade_id: UUID, usuario: UsuarioORM) -> tuple[EntidadeORM, MembroORM]:
        membro = _vinculo_do_usuario(self.session, usuario.id)
        entidade = self.session.get(EntidadeORM, entidade_id)
        if entidade is None or membro is None or membro.entidade_id != entidade_id:
            raise NaoEncontradoError("Entidade não encontrada")
        if membro.papel != ENTIDADE_ADMINISTRADOR or membro.situacao != ENTIDADE_ATIVO:
            raise ProibidoError("Só a administração da empresa faz isso")
        return entidade, membro

    def membros(self, entidade_id: UUID, usuario: UsuarioORM) -> list[MembroDaEntidade]:
        self._admin(entidade_id, usuario)
        linhas = self.session.execute(
            select(MembroORM, UsuarioORM).join(UsuarioORM, UsuarioORM.id == MembroORM.usuario_id)
            .where(MembroORM.entidade_id == entidade_id)
            .order_by(MembroORM.situacao != ENTIDADE_PENDENTE, UsuarioORM.nome)
        ).all()
        return [MembroDaEntidade(id=m.id, usuario=UsuarioPublico.model_validate(u), email=u.email, papel=m.papel,
                                 situacao=m.situacao, desde=m.criado_em, eu=u.id == usuario.id)
                for m, u in linhas]

    # --- criar e verificar ----------------------------------------------

    def criar(self, dados: EntidadeCreate, usuario: UsuarioORM) -> EntidadeRead:
        dominio = dominio_de(usuario.email)
        if usuario.em_exemplo:
            raise ProibidoError("No exemplo não dá para criar uma empresa")
        if not usuario.email_verificado:
            raise ConflitoError("Confirme o seu e-mail antes")
        if eh_gratuito(dominio):
            raise ConflitoError(f"{dominio} é um e-mail gratuito: a empresa precisa do próprio domínio. "
                                "Entre com o seu e-mail corporativo.")
        if entidade_do_dominio(self.session, dominio) is not None:
            raise ConflitoError(f"{dominio} já pertence a uma empresa no Gefi. Peça acesso à administração dela.")
        if _vinculo_do_usuario(self.session, usuario.id) is not None:
            raise ConflitoError("Esta conta já faz parte de uma empresa")
        entidade = EntidadeORM(nome=dados.nome, dominio=dominio, codigo=secrets.token_urlsafe(24),
                               criada_por=usuario.id)
        self.session.add(entidade)
        self.session.flush()
        self.session.add(MembroORM(entidade_id=entidade.id, usuario_id=usuario.id, papel=ENTIDADE_ADMINISTRADOR,
                                   situacao=ENTIDADE_ATIVO, decidido_por=usuario.id, decidido_em=agora()))
        self.session.commit()
        return self._ler(entidade, _vinculo_do_usuario(self.session, usuario.id))

    def verificar(self, entidade_id: UUID, usuario: UsuarioORM) -> EntidadeRead:
        entidade, membro = self._admin(entidade_id, usuario)
        if entidade.verificada_em is not None:
            return self._ler(entidade, membro)
        valores = consultar_txt(f"{REGISTRO_DNS}.{entidade.dominio}")
        if f"{PREFIXO_DNS}{entidade.codigo}" not in [v.strip() for v in valores]:
            raise ConflitoError(
                f"Ainda não encontramos o registro TXT em {REGISTRO_DNS}.{entidade.dominio}. "
                "Mudanças de DNS podem levar alguns minutos (às vezes horas) para aparecer."
            )
        if entidade_do_dominio(self.session, entidade.dominio) is not None:
            raise ConflitoError("Outra empresa verificou este domínio antes")
        entidade.verificada_em = agora()
        # Os outros pedidos do mesmo domínio, não verificados, perdem a vez.
        outras = select(EntidadeORM.id).where(EntidadeORM.dominio == entidade.dominio, EntidadeORM.id != entidade.id)
        self.session.execute(delete(MembroORM).where(MembroORM.entidade_id.in_(outras)))
        self.session.execute(delete(EntidadeORM).where(EntidadeORM.id.in_(outras)))
        self.session.commit()
        # Quem já tem e-mail confirmado do domínio passa a pedir para entrar.
        contas = self.session.scalars(select(UsuarioORM).where(
            func.lower(UsuarioORM.email).like(f"%@{entidade.dominio}"),
            UsuarioORM.email_verificado.is_(True), UsuarioORM.conta_excluida.is_(False),
            UsuarioORM.exemplo_expira_em.is_(None), UsuarioORM.id != usuario.id))
        novos = [c.id for c in contas if _vinculo_do_usuario(self.session, c.id) is None]
        for conta_id in novos:
            self.session.add(MembroORM(entidade_id=entidade.id, usuario_id=conta_id))
        self.session.commit()
        # Daqui em diante essas contas só entram aprovadas: o que estava
        # aberto fecha agora, não no próximo login.
        from src.service.sessoes import ServiceSessoes

        for conta_id in novos:
            ServiceSessoes(self.session).encerrar_todas(conta_id)
        if novos:
            notificar(self.session, {usuario.id}, "entidade_pedido",
                      f"{len(novos)} conta(s) de {entidade.dominio} aguardam aprovação",
                      "Aprove quem é da empresa.", "/empresa")
        logger.info("Entidade %s verificou %s", entidade.id, entidade.dominio)
        return self._ler(entidade, membro)

    def decidir(self, entidade_id: UUID, membro_id: UUID, dados: MembroDaEntidadeUpdate, usuario: UsuarioORM) -> MembroDaEntidade:
        entidade, _ = self._admin(entidade_id, usuario)
        alvo = self.session.get(MembroORM, membro_id)
        if alvo is None or alvo.entidade_id != entidade_id:
            raise NaoEncontradoError("Membro não encontrado")
        papel = dados.papel or alvo.papel
        situacao = dados.situacao or alvo.situacao
        deixa_de_ser_admin = alvo.papel == ENTIDADE_ADMINISTRADOR and alvo.situacao == ENTIDADE_ATIVO and (
            papel != ENTIDADE_ADMINISTRADOR or situacao != ENTIDADE_ATIVO)
        if deixa_de_ser_admin and len(_admins(self.session, entidade_id)) <= 1:
            raise ConflitoError("A empresa precisa de pelo menos um administrador ativo")
        mudou_situacao = situacao != alvo.situacao
        alvo.papel, alvo.situacao = papel, situacao
        alvo.decidido_por, alvo.decidido_em = usuario.id, agora()
        self.session.commit()
        if mudou_situacao and situacao in (ENTIDADE_SUSPENSO, ENTIDADE_RECUSADO):
            # Bloqueio vale já, não no próximo login.
            from src.service.sessoes import ServiceSessoes

            ServiceSessoes(self.session).encerrar_todas(alvo.usuario_id)
        if mudou_situacao and situacao == ENTIDADE_ATIVO:
            notificar(self.session, {alvo.usuario_id}, "entidade_aprovado", f"Acesso liberado em {entidade.nome}",
                      "A administração da empresa aprovou a sua conta.", "/painel")
        return next(m for m in self.membros(entidade_id, usuario) if m.id == membro_id)

    # --- vínculo de contas ---------------------------------------------

    def pedir_vinculo(self, usuario: UsuarioORM, email: str) -> None:
        """Manda o link de prova ao e-mail corporativo. Silencioso sobre a conta existir."""
        email = email.strip().lower()
        if usuario.em_exemplo:
            raise ProibidoError("No exemplo não dá para vincular contas")
        if email == usuario.email.lower():
            raise ConflitoError("Este já é o e-mail desta conta")
        if eh_gratuito(dominio_de(email)):
            raise ConflitoError("Informe o e-mail corporativo inteiro (o domínio da empresa, não um e-mail gratuito)")
        if _vinculo_do_usuario(self.session, usuario.id) is not None:
            raise ConflitoError("Vincule a partir da sua conta pessoal, não da conta da empresa")
        consumir(self.session, "email:conta", email, LIMITE_EMAIL_CONTA)
        for pendente in self.session.scalars(select(TokenEmailORM).where(
                TokenEmailORM.usuario_id == usuario.id, TokenEmailORM.finalidade == FINALIDADE_VINCULO,
                TokenEmailORM.usado_em.is_(None))):
            pendente.usado_em = agora()
        token = gerar_token()
        self.session.add(TokenEmailORM(
            token_hash=hash_token(token), usuario_id=usuario.id, email=email, finalidade=FINALIDADE_VINCULO,
            expira_em=agora() + timedelta(hours=CONFIRMACAO_EMAIL_VALIDADE_HORAS)))
        self.session.commit()
        enviar_vinculo(email, token)

    def confirmar_vinculo(self, token: str, usuario: UsuarioORM) -> VinculoRead:
        """Abrir o link prova a caixa de e-mail; estar logado na conta que
        pediu prova quem pediu. Só as duas juntas criam o vínculo: sem a
        segunda, bastaria pedir o vínculo com o e-mail de outra pessoa e
        esperar que ela clicasse."""
        registro = self.session.scalars(select(TokenEmailORM).where(
            TokenEmailORM.token_hash == hash_token(token), TokenEmailORM.finalidade == FINALIDADE_VINCULO)).first()
        if registro is None or not registro.esta_valido() or registro.usuario_id != usuario.id:
            raise NaoEncontradoError("Link inválido ou expirado. Abra-o logado na conta pessoal que pediu o vínculo.")
        pessoal = registro.usuario
        registro.usado_em = agora()
        corporativa = self.session.scalars(
            select(UsuarioORM).where(func.lower(UsuarioORM.email) == registro.email)).first()
        if corporativa is not None and corporativa.conta_excluida:
            self.session.commit()
            raise ConflitoError("A conta deste e-mail foi excluída")
        if corporativa is None:
            # Abrir o link provou a caixa de e-mail: a conta nasce confirmada.
            corporativa = UsuarioORM(
                nome=pessoal.nome, meio_nome=pessoal.meio_nome, ultimo_nome=pessoal.ultimo_nome,
                email=registro.email, apelido=apelidos.sugerir(self.session, registro.email, pessoal.nome),
                senha=None, email_verificado=True)
            self.session.add(corporativa)
            self.session.flush()
            conta_pessoal.criar(self.session, corporativa.id)
        corporativa.email_verificado = True
        existente = self.session.scalars(select(VinculoORM).where(
            VinculoORM.pessoal_id == pessoal.id, VinculoORM.corporativa_id == corporativa.id)).first()
        if existente is None:
            existente = VinculoORM(pessoal_id=pessoal.id, corporativa_id=corporativa.id)
            self.session.add(existente)
        self.session.commit()
        ao_confirmar_email(self.session, corporativa)
        return self._vinculo(existente)

    def _vinculo(self, vinculo: VinculoORM) -> VinculoRead:
        corporativa = self.session.get(UsuarioORM, vinculo.corporativa_id)
        motivo = bloqueio(self.session, corporativa) if not corporativa.conta_excluida else "Conta excluída"
        membro = _vinculo_do_usuario(self.session, corporativa.id)
        entidade = self.session.get(EntidadeORM, membro.entidade_id) if membro else None
        return VinculoRead(id=vinculo.id, email=corporativa.email, nome=corporativa.nome,
                           empresa=entidade.nome if entidade and entidade.verificada_em else None,
                           pode_entrar=motivo is None, motivo=motivo, desde=vinculo.criado_em)

    def vinculos(self, usuario: UsuarioORM) -> list[VinculoRead]:
        """Só a conta pessoal enxerga os vínculos: a corporativa nem sabe deles."""
        return [self._vinculo(v) for v in self.session.scalars(
            select(VinculoORM).where(VinculoORM.pessoal_id == usuario.id).order_by(VinculoORM.criado_em))]

    def destino_da_troca(self, usuario: UsuarioORM, vinculo_id: UUID) -> UsuarioORM:
        vinculo = self.session.get(VinculoORM, vinculo_id)
        if vinculo is None or vinculo.pessoal_id != usuario.id:
            raise NaoEncontradoError("Vínculo não encontrado")
        corporativa = self.session.get(UsuarioORM, vinculo.corporativa_id)
        motivo = "Conta excluída" if corporativa.conta_excluida else bloqueio(self.session, corporativa)
        if motivo:
            raise ProibidoError(motivo)
        return corporativa

    def pode_voltar(self, corporativa: UsuarioORM, pessoal: UsuarioORM) -> bool:
        return self.session.scalars(select(VinculoORM).where(
            VinculoORM.pessoal_id == pessoal.id, VinculoORM.corporativa_id == corporativa.id)).first() is not None

    def desfazer(self, usuario: UsuarioORM, vinculo_id: UUID) -> None:
        vinculo = self.session.get(VinculoORM, vinculo_id)
        if vinculo is None or vinculo.pessoal_id != usuario.id:
            raise NaoEncontradoError("Vínculo não encontrado")
        self.session.delete(vinculo)
        self.session.commit()

    # --- caixas da empresa ----------------------------------------------

    def caixas(self, entidade_id: UUID, usuario: UsuarioORM) -> list[CaixaDaEntidade]:
        self._admin(entidade_id, usuario)
        contas = self.session.scalars(select(ContaORM).where(ContaORM.entidade_id == entidade_id)
                                      .order_by(ContaORM.nome)).all()
        saida = []
        for conta in contas:
            linhas = self.session.execute(
                select(MembroCaixaORM, UsuarioORM).join(UsuarioORM, UsuarioORM.id == MembroCaixaORM.membro)
                .where(MembroCaixaORM.conta == conta.id).order_by(UsuarioORM.nome)).all()
            saida.append(CaixaDaEntidade(id=conta.id, nome=conta.nome, pessoas=[
                PessoaNoCaixa(membro_id=m.id, usuario=UsuarioPublico.model_validate(u), papel=m.papel)
                for m, u in linhas]))
        return saida

    def anexar_caixa(self, entidade_id: UUID, conta_id: UUID, usuario: UsuarioORM) -> list[CaixaDaEntidade]:
        """Só quem administra o caixa o entrega à empresa."""
        self._admin(entidade_id, usuario)
        conta = self.session.get(ContaORM, conta_id)
        papel = self.session.scalar(select(MembroCaixaORM.papel).where(
            MembroCaixaORM.conta == conta_id, MembroCaixaORM.membro == usuario.id))
        if conta is None or papel is None:
            raise NaoEncontradoError("Caixa não encontrado")
        conta_pessoal.recusar_se_pessoal(conta, "empresa")
        if papel != PAPEL_ADMINISTRADOR:
            raise ProibidoError("Só quem administra o caixa pode entregá-lo à empresa")
        if conta.entidade_id not in (None, entidade_id):
            raise ConflitoError("Este caixa já é de outra empresa")
        conta.entidade_id = entidade_id
        self.session.commit()
        return self.caixas(entidade_id, usuario)

    def soltar_caixa(self, entidade_id: UUID, conta_id: UUID, usuario: UsuarioORM) -> None:
        self._admin(entidade_id, usuario)
        conta = self.session.get(ContaORM, conta_id)
        if conta is None or conta.entidade_id != entidade_id:
            raise NaoEncontradoError("Caixa não encontrado")
        conta.entidade_id = None
        self.session.commit()

    def acesso(self, entidade_id: UUID, conta_id: UUID, dados: AcessoEmLote, usuario: UsuarioORM) -> AcessoResultado:
        """Dá e tira acesso de várias pessoas da empresa num caixa da empresa.

        Só entram pessoas ativas da entidade: o lote não é porta para quem
        está fora dela. Cada recusa volta com o motivo, sem parar o resto.
        """
        self._admin(entidade_id, usuario)
        conta = self.session.get(ContaORM, conta_id)
        if conta is None or conta.entidade_id != entidade_id:
            raise NaoEncontradoError("Caixa não encontrado")
        ativos = set(self.session.scalars(select(MembroORM.usuario_id).where(
            MembroORM.entidade_id == entidade_id, MembroORM.situacao == ENTIDADE_ATIVO)))
        servico = ServiceContas(self.session)
        adicionados = removidos = 0
        recusados: list[Recusa] = []
        for pessoa in dict.fromkeys(dados.dar):
            if pessoa not in ativos:
                recusados.append(Recusa(usuario_id=pessoa, motivo="Não é uma pessoa ativa da empresa"))
                continue
            try:
                servico.adicionar_membro(conta_id, MembroCreate(membro=pessoa, papel=dados.papel))
                adicionados += 1
            except (ConflitoError, NaoEncontradoError) as erro:
                recusados.append(Recusa(usuario_id=pessoa, motivo=str(erro)))
        for pessoa in dict.fromkeys(dados.tirar):
            membro_id = self.session.scalar(select(MembroCaixaORM.id).where(
                MembroCaixaORM.conta == conta_id, MembroCaixaORM.membro == pessoa))
            if membro_id is None:
                recusados.append(Recusa(usuario_id=pessoa, motivo="Não está neste caixa"))
                continue
            try:
                servico.remover_membro(conta_id, membro_id)
                removidos += 1
            except (ConflitoError, ProibidoError) as erro:
                self.session.rollback()
                recusados.append(Recusa(usuario_id=pessoa, motivo=str(erro)))
        return AcessoResultado(adicionados=adicionados, removidos=removidos, recusados=recusados)

    # --- chaves da API ---------------------------------------------------

    @staticmethod
    def _chave(c: ChaveORM) -> ChaveApiRead:
        return ChaveApiRead(id=c.id, nome=c.nome, prefixo=c.prefixo, escopos=c.escopos, criada_em=c.criada_em,
                         ultimo_uso_em=c.ultimo_uso_em, revogada_em=c.revogada_em)

    def chaves(self, entidade_id: UUID, usuario: UsuarioORM) -> list[ChaveApiRead]:
        self._admin(entidade_id, usuario)
        return [self._chave(c) for c in self.session.scalars(
            select(ChaveORM).where(ChaveORM.entidade_id == entidade_id).order_by(ChaveORM.criada_em.desc()))]

    def criar_chave(self, entidade_id: UUID, dados: ChaveApiCreate, usuario: UsuarioORM) -> ChaveApiCriada:
        entidade, _ = self._admin(entidade_id, usuario)
        if entidade.verificada_em is None:
            raise ConflitoError("Verifique o domínio antes de criar chaves")
        chave = PREFIXO_CHAVE + secrets.token_urlsafe(32)
        registro = ChaveORM(entidade_id=entidade_id, nome=dados.nome.strip(), prefixo=chave[:12],
                            chave_hash=hash_token(chave), escopos=sorted(set(dados.escopos)), criada_por=usuario.id)
        self.session.add(registro)
        self.session.commit()
        return ChaveApiCriada(**self._chave(registro).model_dump(), chave=chave)

    def revogar_chave(self, entidade_id: UUID, chave_id: UUID, usuario: UsuarioORM) -> None:
        self._admin(entidade_id, usuario)
        chave = self.session.get(ChaveORM, chave_id)
        if chave is None or chave.entidade_id != entidade_id:
            raise NaoEncontradoError("Chave não encontrada")
        chave.revogada_em = chave.revogada_em or agora()
        self.session.commit()


PREFIXO_CHAVE = "gefi_"

# Papel e situação válidos para a administração escolher.
PAPEIS = (ENTIDADE_ADMINISTRADOR, ENTIDADE_MEMBRO)
SITUACOES = (ENTIDADE_ATIVO, ENTIDADE_SUSPENSO, ENTIDADE_RECUSADO)
