import logging
from uuid import UUID, uuid4

from sqlalchemy import case, delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.contas.usuario import UsuarioCreate, UsuarioUpdate
from src.orm.models import IdentidadeExterna as IdentidadeORM
from src.orm.models import Membros as MembroORM
from src.orm.models import TokenEmail as TokenEmailORM
from src.orm.models import Usuario as UsuarioORM
from src.security import hash_senha
from src.inteligencia import servico as inteligencia
from src.service import apelidos, conta_pessoal, extratos_modelo, fotos, indicacoes
from src.service.erros import ConflitoError, NaoEncontradoError
from src.service.verificacao_email import ServiceVerificacaoEmail
from src.texto import dobrar

logger = logging.getLogger("gefi.usuarios")

# Teto da busca por aproximação. Pequeno de propósito: é para achar quem
# se procura, não para folhear a base — com 5, varrer o diretório inteiro
# exigiria milhares de buscas, e o limite por taxa corta antes.
MAXIMO_PROCURA = 5
MINIMO_PROCURA = 3


def _escapar_like(termo: str) -> str:
    """`%` e `_` digitados são literais, não curingas."""
    return termo.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class ServiceUsuarios:
    def __init__(self, session: Session) -> None:
        self._session = session

    @property
    def session(self) -> Session:
        return self._session

    def buscar(self, usuario_id: UUID) -> UsuarioORM:
        usuario = self.session.get(UsuarioORM, usuario_id)
        if usuario is None or usuario.conta_excluida:
            raise NaoEncontradoError(f"Usuário {usuario_id} não encontrado")
        return usuario

    def por_identificador(self, bruto: str) -> UsuarioORM:
        """Acha UMA pessoa por apelido exato ou e-mail exato.

        Exato, e nunca por prefixo ou parte do nome: busca parcial devolve
        uma lista, e uma lista é o diretório de usuários que este endpoint
        existe para não ser. Quem procura precisa já saber quem procura.

        Aceita e-mail porque é o que se sabe de alguém de fora do GEFI. O
        resíduo — descobrir se um endereço tem cadastro — é o motivo de a
        chamada ser limitada por taxa, e de o convite por e-mail ser o
        caminho definitivo.
        """
        alvo = bruto.strip()
        if "@" in alvo and "." in alvo.split("@")[-1]:
            usuario = self.session.scalars(
                select(UsuarioORM).where(
                    func.lower(UsuarioORM.email) == alvo.lower()
                )
            ).first()
        else:
            usuario = self.session.scalars(
                select(UsuarioORM).where(
                    UsuarioORM.apelido == apelidos.normalizar(alvo)
                )
            ).first()

        # Gente de exemplo interativo não existe fora dele.
        if usuario is None or usuario.conta_excluida or usuario.em_exemplo:
            raise NaoEncontradoError("Ninguém encontrado com esse identificador")
        return usuario

    def procurar(self, termo: str, quem_procura: UUID) -> list[UsuarioORM]:
        """Busca por aproximação no apelido e no nome. No máximo 5.

        Cada palavra do termo precisa aparecer em algum lugar do apelido ou
        do nome, em qualquer ordem: "joao sil" acha "João Silva". Sem
        acento e sem caixa dos dois lados (ver `src/texto.py`).

        E-mail não entra por aproximação, nunca: "@gmail" listaria quem usa
        Gmail. Um termo com cara de e-mail só acha o endereço completo, como
        a busca exata sempre fez.

        Fica de fora quem desligou `pesquisavel`, quem ainda não confirmou o
        e-mail (não pode entrar em conta nenhuma), contas removidas e a
        própria pessoa.
        """
        bruto = termo.strip()
        if "@" in bruto.lstrip("@"):
            try:
                achado = self.por_identificador(bruto)
            except NaoEncontradoError:
                return []
            return [] if achado.id == quem_procura else [achado]

        palavras = dobrar(bruto.lstrip("@")).split()
        if len("".join(palavras)) < MINIMO_PROCURA:
            return []

        consulta = select(UsuarioORM).where(
            UsuarioORM.pesquisavel.is_(True),
            UsuarioORM.exemplo_expira_em.is_(None),
            UsuarioORM.email_verificado.is_(True),
            UsuarioORM.conta_excluida.is_(False),
            UsuarioORM.conta_ativa.is_(True),
            UsuarioORM.id != quem_procura,
        )
        for palavra in palavras:
            consulta = consulta.where(
                UsuarioORM.busca.like(f"%{_escapar_like(palavra)}%", escape="\\")
            )

        # Quem tem apelido começando pelo que se digitou primeiro: é o caso
        # de quem já sabe mais ou menos quem procura.
        primeiro = _escapar_like(palavras[0])
        consulta = consulta.order_by(
            case((UsuarioORM.apelido.like(f"{primeiro}%", escape="\\"), 0), else_=1),
            UsuarioORM.nome,
            UsuarioORM.apelido,
        ).limit(MAXIMO_PROCURA)
        return list(self.session.scalars(consulta))

    def companheiros_de_conta(self, usuario_id: UUID) -> set[UUID]:
        """Ids de quem divide alguma conta com este usuário.

        É o critério para alguém poder consultar o perfil público de outro:
        fora de uma conta em comum, não há por que um usuário resolver o id
        de outro.
        """
        minhas = select(MembroORM.conta).where(MembroORM.membro == usuario_id)
        vizinhos = self.session.scalars(
            select(MembroORM.membro).where(MembroORM.conta.in_(minhas))
        )
        return set(vizinhos)

    def criar(self, dados: UsuarioCreate) -> UsuarioORM:
        campos = dados.model_dump(exclude={"senha", "convite"})
        quem = indicacoes.quem_convida(self.session, dados.convite)
        campos["convidado_por"] = quem.id if quem else None
        escolhido = campos.pop("apelido", None)
        campos["apelido"] = (
            apelidos.normalizar(escolhido)
            if escolhido
            else apelidos.sugerir(self.session, dados.email, dados.nome)
        )

        usuario = UsuarioORM(**campos, senha=hash_senha(dados.senha))
        self.session.add(usuario)
        try:
            self.session.flush()
            conta_pessoal.criar(self.session, usuario.id)
            self.session.commit()
        except IntegrityError as exc:
            self.session.rollback()
            raise self._conflito(exc, dados.email, campos["apelido"]) from exc
        self.session.refresh(usuario)

        # Nasce sem confirmação; o login só libera depois do link.
        ServiceVerificacaoEmail(self.session).emitir(usuario)
        return usuario

    @staticmethod
    def _conflito(erro: IntegrityError, email: str, apelido: str) -> ConflitoError:
        """Diz QUAL dos dois únicos falhou, e não só que algo colidiu.

        Sem isto, quem escolhe um apelido já usado recebe "e-mail já
        cadastrado" e não tem como adivinhar o que corrigir.
        """
        detalhe = str(getattr(erro, "orig", erro))
        if "apelido" in detalhe:
            return ConflitoError(f"O apelido @{apelido} já está em uso")
        return ConflitoError(f"E-mail {email} já cadastrado")

    def atualizar(self, usuario_id: UUID, dados: UsuarioUpdate) -> UsuarioORM:
        usuario = self.buscar(usuario_id)

        alteracoes = dados.model_dump(exclude_unset=True)
        if "senha" in alteracoes:
            alteracoes["senha"] = hash_senha(alteracoes.pop("senha"))
        if alteracoes.get("apelido"):
            alteracoes["apelido"] = apelidos.normalizar(alteracoes["apelido"])

        # Endereço novo volta a ser não confirmado: a posse precisa ser
        # provada de novo, senão dava para migrar a conta para um e-mail
        # qualquer e continuar entrando.
        trocou_email = (
            "email" in alteracoes and alteracoes["email"] != usuario.email
        )

        for campo, valor in alteracoes.items():
            setattr(usuario, campo, valor)

        if trocou_email:
            usuario.email_verificado = False

        try:
            self.session.commit()
        except IntegrityError as exc:
            self.session.rollback()
            raise self._conflito(
                exc, alteracoes.get("email", ""), alteracoes.get("apelido", "")
            ) from exc
        self.session.refresh(usuario)

        if trocou_email:
            ServiceVerificacaoEmail(self.session).emitir(usuario)

        return usuario

    def _marca_livre(self) -> str:
        """Sufixo de anonimização que ainda não está em uso."""
        for _ in range(100):
            marca = uuid4().hex[:11]
            existe = self.session.scalars(
                select(UsuarioORM.id).where(
                    UsuarioORM.apelido == f"removido.{marca}"
                )
            ).first()
            if existe is None:
                return marca
        raise RuntimeError("Sem marca de anonimização livre")

    def remover(self, usuario_id: UUID) -> None:
        """Anonimiza a pessoa e mantém o histórico financeiro de pé.

        Apagar a linha não é opção: o lançamento aponta para o usuário, o
        voto aponta para o vínculo, e derrubar isso reescreveria o saldo e
        o resultado de votações de OUTRAS pessoas. Quem saiu não leva junto
        o extrato de quem ficou.

        O que some é o que identifica: nome, sobrenome, e-mail, apelido,
        foto e as identidades externas. O que fica é um registro sem dono
        reconhecível — "Usuário removido" ao lado dos lançamentos antigos.

        A senha vai a nulo e as identidades são cortadas para que não haja
        nenhum caminho de volta para dentro desta conta.
        """
        usuario = self.buscar(usuario_id)

        # Marca única e opaca: e-mail e apelido continuam com restrição de
        # unicidade, e duas exclusões não podem colidir entre si. O sufixo
        # não diz nada sobre quem era.
        #
        # O laço não é zelo excessivo: `apelido` tem 20 caracteres, então
        # sobram 11 para a marca, e sufixo curto colide antes do que a
        # intuição sugere. Falhar aqui deixaria a pessoa sem conseguir
        # excluir a conta.
        marca = self._marca_livre()

        fotos.apagar(usuario.foto)
        # Extrato de exemplo é extrato real: não espera os 30 dias.
        extratos_modelo.apagar_da_pessoa(usuario_id)
        # As conversas com o Gefi também: são perguntas sobre o dinheiro dela.
        inteligencia.apagar_da_pessoa(self.session, usuario_id)

        usuario.nome = "Usuário"
        usuario.meio_nome = None
        usuario.ultimo_nome = "removido"
        usuario.email = f"removido+{marca}@invalido.gefi"
        usuario.apelido = f"removido.{marca}"
        usuario.foto = None
        usuario.senha = None
        usuario.email_verificado = False
        usuario.conta_excluida = True
        usuario.conta_ativa = False
        usuario.bloqueado_ate = None
        usuario.bloqueado_em = None
        usuario.tentativas_falhas = 0

        # Sem isto, entrar de novo pelo Google recriaria o acesso a uma
        # conta que a pessoa pediu para excluir.
        self.session.execute(
            delete(IdentidadeORM).where(IdentidadeORM.usuario_id == usuario_id)
        )
        # Tokens de confirmação/redefinição pendentes viram chaves órfãs
        # para uma conta que não existe mais.
        self.session.execute(
            delete(TokenEmailORM).where(TokenEmailORM.usuario_id == usuario_id)
        )

        self.session.commit()
        logger.warning("Usuário %s anonimizado", usuario_id)

    def sugerir_apelido(self, email: str, nome: str = "") -> str:
        return apelidos.sugerir(self.session, email, nome)

    def trocar_foto(self, usuario_id: UUID, imagem: str) -> UsuarioORM:
        usuario = self.buscar(usuario_id)
        usuario.foto = fotos.guardar(imagem, anterior=usuario.foto)
        self.session.commit()
        self.session.refresh(usuario)
        return usuario

    def remover_foto(self, usuario_id: UUID) -> UsuarioORM:
        usuario = self.buscar(usuario_id)
        fotos.apagar(usuario.foto)
        usuario.foto = None
        self.session.commit()
        self.session.refresh(usuario)
        return usuario
