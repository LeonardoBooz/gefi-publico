from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from src.decisao.decisao import (
    DecisaoCreate,
    DecisaoRead,
    OpcaoRead,
    ResultadoRead,
    VotoCreate,
    VotoRead,
)
from src.orm.models import (
    DECISAO_ABERTA,
    DECISAO_APROVADA,
    DECISAO_REJEITADA,
    PRAZO_MAIORIA_DOS_VOTANTES,
    PRAZO_MANTEM_ABERTA,
    PRAZO_REJEITA,
    PROJETO_ABERTO,
    TIPO_MAIORIA_SIMPLES,
    TIPO_QUALQUER_UM,
    TIPO_QUORUM_MINIMO,
    TIPO_UNANIMIDADE,
    PAPEL_ADMINISTRADOR,
    VOTANTES_ADMINISTRADORES,
    VOTANTES_TODOS,
)
from src.orm.models import Conta as ContaORM
from src.orm.models import Decisao as DecisaoORM
from src.orm.models import Membros as MembroORM
from src.orm.models import OpcaoDecisao as OpcaoORM
from src.orm.models import Projeto as ProjetoORM
from src.orm.models import RegraDecisao as RegraORM
from src.orm.models import Reserva as ReservaORM
from src.orm.models import Voto as VotoORM
from src.orm.models import agora
from src.service.apuracao import BORDA, apurar
from src.service.contas import ServiceContas
from src.service import conta_pessoal
from src.service.autorizacao import tem_voto
from src.service.erros import ConflitoError, NaoEncontradoError, ProibidoError
from src.service.regras import ServiceRegras
from src.service import notificacoes

@dataclass(frozen=True)
class RegraPadrao:
    """Regra usada quando nem o tópico nem a conta definem uma.

    Não é uma instância de RegraORM de propósito: um objeto ORM transitório
    vem com todos os campos em None, porque default de coluna só se aplica
    no INSERT. Os valores aqui são os mesmos defaults declarados no model.
    """

    descricao: str = "padrão"
    quem_vota: str = VOTANTES_TODOS
    metodo_apuracao: str = BORDA
    tipo: str = TIPO_MAIORIA_SIMPLES
    quorum_minimo: int | None = None
    ao_vencer_prazo: str = PRAZO_REJEITA
    voto_anonimo: bool = False


REGRA_PADRAO = RegraPadrao()


class ServiceDecisoes:
    def __init__(self, session: Session) -> None:
        self._session = session

    @property
    def session(self) -> Session:
        return self._session

    # --- leitura ---------------------------------------------------------

    def _buscar_orm(self, decisao_id: UUID) -> DecisaoORM:
        decisao = self.session.get(DecisaoORM, decisao_id)
        if decisao is None:
            raise NaoEncontradoError(f"Decisão {decisao_id} não encontrada")
        return decisao

    def _regra(self, decisao: DecisaoORM) -> RegraORM:
        """A regra do tópico, ou a da conta, ou o padrão do sistema."""
        if decisao.regra is not None:
            return decisao.regra
        conta = self.session.get(ContaORM, decisao.conta_id)
        if conta.regras_decisao_id is not None:
            return self.session.get(RegraORM, conta.regras_decisao_id)
        return REGRA_PADRAO

    def _para_leitura(
        self, decisao: DecisaoORM, para: UUID | None = None
    ) -> DecisaoRead:
        """`para` é o usuário que está lendo, se houver um.

        `posso_votar` sai daqui e não do cliente porque quem conhece a
        regra é o servidor: o direito a voto depende do `quem_vota` da
        regra da decisão, ou da conta, ou do padrão do sistema. Sem isto a
        tela oferecia as opções a quem não vota e só depois, no envio,
        respondia "você não tem direito a voto nesta decisão".
        """
        return DecisaoRead.model_validate(decisao).model_copy(
            update={
                "voto_anonimo": self._regra(decisao).voto_anonimo,
                "opcoes": [self._opcao_para_leitura(o) for o in decisao.opcoes],
                "posso_votar": (
                    para is not None and self._tem_voto(decisao, para)
                ),
            }
        )

    @staticmethod
    def _opcao_para_leitura(opcao: OpcaoORM) -> OpcaoRead:
        return OpcaoRead.model_validate(opcao).model_copy(
            update={
                "projeto_nome": opcao.projeto.nome if opcao.projeto else None
            }
        )

    def _tem_voto(self, decisao: DecisaoORM, usuario_id: UUID) -> bool:
        return any(
            m.membro == usuario_id for m in self._elegiveis(decisao)
        )

    def listar(
        self,
        conta_id: UUID,
        situacao: str | None = None,
        para: UUID | None = None,
    ) -> list[DecisaoRead]:
        stmt = select(DecisaoORM).where(DecisaoORM.conta_id == conta_id)
        if situacao is not None:
            stmt = stmt.where(DecisaoORM.situacao == situacao)
        stmt = stmt.order_by(DecisaoORM.data_proposicao)
        return [self._para_leitura(d, para) for d in self.session.scalars(stmt)]

    def buscar(self, decisao_id: UUID, para: UUID | None = None) -> DecisaoRead:
        return self._para_leitura(self._buscar_orm(decisao_id), para)

    # --- proposição ------------------------------------------------------

    def pode_votar_na_conta(self, conta_id: UUID, membro: MembroORM) -> bool:
        """Se este vínculo teria voto numa decisão padrão desta conta.

        Usa a regra da conta porque é a que a decisão nova vai herdar. Não
        é a palavra final — uma decisão pode apontar `regra_id` própria e
        mudar quem vota — mas é o critério certo para saber quem abre a
        votação.
        """
        conta = self.session.get(ContaORM, conta_id)
        regra = REGRA_PADRAO
        if conta is not None and conta.regras_decisao_id is not None:
            regra = self.session.get(RegraORM, conta.regras_decisao_id)

        return tem_voto(regra.quem_vota, membro.papel)

    def propor(
        self,
        conta_id: UUID,
        dados: DecisaoCreate,
        membro_id: UUID,
        para: UUID | None = None,
    ) -> DecisaoRead:
        # Quem não vota não propõe. Abrir uma votação é ato de governança
        # da conta, não uso dela: sem isto, o membro sem direito a voto
        # criava a pauta que os outros eram obrigados a decidir — e depois
        # recebia "você não tem direito a voto nesta decisão" na própria
        # decisão que acabou de abrir.
        conta_pessoal.recusar_se_pessoal(
            self.session.get(ContaORM, conta_id), "decisões"
        )
        membro = self.session.get(MembroORM, membro_id)
        if membro is None or not self.pode_votar_na_conta(conta_id, membro):
            raise ProibidoError(
                "Só quem tem direito a voto nesta conta pode propor uma decisão"
            )

        if dados.data_limite <= agora():
            raise ValueError("data_limite precisa estar no futuro")

        if dados.regra_id is not None:
            ServiceRegras(self.session).garantir_utilizavel(dados.regra_id, conta_id)

        for opcao in dados.opcoes:
            if opcao.projeto_id is None:
                continue
            projeto = self.session.get(ProjetoORM, opcao.projeto_id)
            if projeto is None or projeto.conta_id != conta_id:
                raise NaoEncontradoError(
                    f"Projeto {opcao.projeto_id} não encontrado nesta conta"
                )
            if projeto.situacao != PROJETO_ABERTO:
                raise ConflitoError(f"Projeto '{projeto.nome}' não está aberto")

        # Falha cedo: se nem hoje cabe no livre, não vale abrir a votação.
        # A checagem que vale mesmo é a da apuração, porque o saldo muda.
        livre = ServiceContas(self.session).livre(conta_id)
        maior = max((o.valor or Decimal(0)) for o in dados.opcoes)
        if maior > livre:
            raise ConflitoError(
                f"A maior opção ({maior}) não cabe no saldo livre ({livre})"
            )

        decisao = DecisaoORM(
            conta_id=conta_id,
            titulo=dados.titulo,
            descricao=dados.descricao,
            valor_em_disputa=dados.valor_em_disputa,
            regra_id=dados.regra_id,
            data_limite=dados.data_limite,
            proposta_por=membro_id,
        )
        self.session.add(decisao)
        self.session.flush()

        for opcao in dados.opcoes:
            self.session.add(OpcaoORM(decisao_id=decisao.id, **opcao.model_dump()))

        self.session.commit()
        self.session.refresh(decisao)
        conta = self.session.get(ContaORM, conta_id)
        notificacoes.notificar(
            self.session,
            {m.membro for m in self._elegiveis(decisao) if m.id != membro_id},
            "decisao_aberta",
            f"Nova votação em {conta.nome}: {decisao.titulo}",
            f"Vote até {decisao.data_limite:%d/%m às %H:%M}.",
            "/decisoes",
            conta_id,
        )
        return self._para_leitura(decisao, para)

    # --- votação ---------------------------------------------------------

    def _elegiveis(self, decisao: DecisaoORM) -> list[MembroORM]:
        regra = self._regra(decisao)
        stmt = select(MembroORM).where(MembroORM.conta == decisao.conta_id)
        if regra.quem_vota == VOTANTES_ADMINISTRADORES:
            stmt = stmt.where(MembroORM.papel == PAPEL_ADMINISTRADOR)
        return list(self.session.scalars(stmt))

    def votar(
        self, decisao_id: UUID, dados: VotoCreate, usuario_id: UUID
    ) -> list[VotoRead]:
        decisao = self._buscar_orm(decisao_id)
        if decisao.situacao != DECISAO_ABERTA:
            raise ConflitoError(f"Decisão já está {decisao.situacao}")
        if decisao.data_limite <= agora():
            raise ConflitoError("O prazo desta decisão já venceu")

        elegiveis = self._elegiveis(decisao)
        eu = next((m for m in elegiveis if m.membro == usuario_id), None)
        if eu is None:
            raise ProibidoError("Você não tem direito a voto nesta decisão")

        validas = {o.id for o in decisao.opcoes}
        desconhecidas = set(dados.preferencias) - validas
        if desconhecidas:
            raise NaoEncontradoError("Há opções que não pertencem a esta decisão")

        # Votar de novo substitui o voto anterior por inteiro.
        self.session.execute(
            delete(VotoORM).where(
                VotoORM.decisao_id == decisao_id, VotoORM.membro_id == eu.id
            )
        )
        for posicao, opcao_id in enumerate(dados.preferencias, start=1):
            self.session.add(
                VotoORM(
                    membro_id=eu.id,
                    decisao_id=decisao_id,
                    opcao_id=opcao_id,
                    posicao=posicao,
                )
            )
        self.session.commit()
        return self.listar_votos(decisao_id)

    def listar_votos(self, decisao_id: UUID) -> list[VotoRead]:
        """Com voto anônimo, mostra quem votou mas não em quê."""
        decisao = self._buscar_orm(decisao_id)
        anonimo = self._regra(decisao).voto_anonimo

        cedulas = self._cedulas(decisao_id)
        return [
            VotoRead(
                membro_id=membro_id,
                preferencias=[] if anonimo else preferencias,
            )
            for membro_id, preferencias in cedulas.items()
        ]

    def _cedulas(self, decisao_id: UUID) -> dict[UUID, list[UUID]]:
        stmt = (
            select(VotoORM)
            .where(VotoORM.decisao_id == decisao_id)
            .order_by(VotoORM.membro_id, VotoORM.posicao)
        )
        cedulas: dict[UUID, list[UUID]] = {}
        for voto in self.session.scalars(stmt):
            cedulas.setdefault(voto.membro_id, []).append(voto.opcao_id)
        return cedulas

    # --- apuração --------------------------------------------------------

    def apurar(self, decisao_id: UUID) -> ResultadoRead:
        """Apura e, se a regra validar, aprova e reserva o valor.

        Se a votação terminou aqui (aprovada ou rejeitada), avisa o caixa.
        """
        antes = self._buscar_orm(decisao_id).situacao
        resultado = self._apurar(decisao_id)
        decisao = self._buscar_orm(decisao_id)
        if antes == DECISAO_ABERTA and decisao.situacao != DECISAO_ABERTA:
            conta = self.session.get(ContaORM, decisao.conta_id)
            membros = self.session.scalars(
                select(MembroORM.membro).where(MembroORM.conta == decisao.conta_id)
            ).all()
            notificacoes.notificar(
                self.session,
                membros,
                "decisao_encerrada",
                f"Votação encerrada em {conta.nome}: {decisao.titulo}",
                f"Resultado: {decisao.situacao}.",
                "/decisoes",
                decisao.conta_id,
            )
        return resultado

    def _apurar(self, decisao_id: UUID) -> ResultadoRead:
        decisao = self._buscar_orm(decisao_id)
        regra = self._regra(decisao)
        elegiveis = self._elegiveis(decisao)
        cedulas = self._cedulas(decisao_id)
        opcoes = [o.id for o in decisao.opcoes]

        resultado = apurar(regra.metodo_apuracao, list(cedulas.values()), opcoes)
        base = ResultadoRead(
            vencedora=resultado.vencedora,
            placar=resultado.placar,
            empatadas=resultado.empatadas,
            observacao=resultado.observacao,
            metodo=regra.metodo_apuracao,
            votantes=len(cedulas),
            elegiveis=len(elegiveis),
        )

        if decisao.situacao != DECISAO_ABERTA:
            return base.model_copy(update={"observacao": f"já {decisao.situacao}"})

        venceu_prazo = decisao.data_limite <= agora()
        motivo = self._validar(regra, cedulas, elegiveis, resultado, venceu_prazo)

        if motivo is not None:
            if venceu_prazo and regra.ao_vencer_prazo == PRAZO_REJEITA:
                decisao.situacao = DECISAO_REJEITADA
                decisao.data_efetivacao = agora()
                self.session.commit()
                return base.model_copy(
                    update={"observacao": f"rejeitada no prazo: {motivo}"}
                )
            return base.model_copy(update={"observacao": motivo})

        self._aprovar(decisao, resultado.vencedora)
        return base.model_copy(update={"observacao": "aprovada"})

    def _validar(self, regra, cedulas, elegiveis, resultado, venceu_prazo) -> str | None:
        """Devolve o motivo de não fechar, ou None se pode aprovar."""
        if resultado.vencedora is None:
            return resultado.observacao or "sem vencedora"

        votantes, total = len(cedulas), len(elegiveis)

        # Depois do prazo, essas duas políticas dispensam o quórum e
        # decidem com quem apareceu.
        if venceu_prazo and regra.ao_vencer_prazo == PRAZO_MAIORIA_DOS_VOTANTES:
            return None if votantes > 0 else "ninguém votou"
        if venceu_prazo and regra.ao_vencer_prazo == PRAZO_MANTEM_ABERTA:
            pass  # segue exigindo a condição normal

        if regra.tipo == TIPO_QUALQUER_UM:
            return None if votantes > 0 else "ninguém votou"

        if regra.tipo == TIPO_UNANIMIDADE:
            if votantes < total:
                return f"faltam votar {total - votantes} de {total}"
            topos = {c[0] for c in cedulas.values() if c}
            return None if len(topos) == 1 else "não há unanimidade na 1ª escolha"

        if regra.tipo == TIPO_QUORUM_MINIMO:
            minimo = regra.quorum_minimo or 1
            return None if votantes >= minimo else f"quórum: {votantes} de {minimo}"

        # maioria simples
        return None if votantes * 2 > total else f"maioria: {votantes} de {total}"

    def _aprovar(self, decisao: DecisaoORM, opcao_id: UUID) -> None:
        opcao = self.session.get(OpcaoORM, opcao_id)
        destina = opcao.projeto_id is not None or opcao.cria_projeto

        if opcao.valor is not None and destina:
            livre = ServiceContas(self.session).livre(decisao.conta_id)
            if opcao.valor > livre:
                raise ConflitoError(
                    f"A opção vencedora reserva {opcao.valor}, mas há só "
                    f"{livre} livre; alguém precisa creditar a conta"
                )

        decisao.opcao_vencedora_id = opcao_id
        decisao.situacao = DECISAO_APROVADA
        decisao.data_efetivacao = agora()
        # Opção que cria projeto: ele nasce agora, só porque venceu. Fica no
        # nome de quem propôs, como a reserva logo abaixo.
        if opcao.cria_projeto and opcao.projeto_id is None:
            projeto = ProjetoORM(
                conta_id=decisao.conta_id,
                nome=opcao.titulo.strip()[:50],
                descricao=f"Criado pela decisão: {decisao.titulo}"[:500],
                valor_alvo=opcao.projeto_alvo,
                criado_por=decisao.proposta_por,
            )
            self.session.add(projeto)
            self.session.flush()
            opcao.projeto_id = projeto.id
        # A decisão que destina valor a um projeto RESERVA esse valor: vira
        # uma linha em RESERVA, como a reserva direta da tesouraria. Assinada
        # por quem propôs, que é quem pediu o dinheiro.
        if opcao.valor is not None and opcao.projeto_id is not None:
            proponente = self.session.get(MembroORM, decisao.proposta_por)
            self.session.add(
                ReservaORM(
                    projeto_id=opcao.projeto_id,
                    valor=opcao.valor,
                    feita_por=proponente.membro,
                    motivo=f"Decisão: {decisao.titulo}"[:200],
                    decisao_id=decisao.id,
                    feita_em=decisao.data_efetivacao,
                )
            )
        self.session.commit()
