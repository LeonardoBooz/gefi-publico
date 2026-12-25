from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from src.decisao.regra_decisao import RegraCreate, RegraRead, RegraUpdate
from src.orm.models import Conta as ContaORM
from src.orm.models import Decisao as DecisaoORM
from src.orm.models import RegraDecisao as RegraORM
from src.service.erros import ConflitoError, NaoEncontradoError, ProibidoError

# Predefinições semeadas no startup. A descrição é a chave natural.
PREDEFINIDAS = [
    {
        "descricao": "Maioria simples entre todos",
        "quem_vota": "todos",
        "metodo_apuracao": "borda",
        "tipo": "maioria_simples",
        "ao_vencer_prazo": "rejeita",
    },
    {
        "descricao": "Unanimidade entre todos",
        "quem_vota": "todos",
        "metodo_apuracao": "primeira_escolha",
        "tipo": "unanimidade",
        "ao_vencer_prazo": "rejeita",
    },
    {
        "descricao": "Administradores decidem",
        "quem_vota": "administradores",
        "metodo_apuracao": "primeira_escolha",
        "tipo": "qualquer_um",
        "ao_vencer_prazo": "mantem_aberta",
    },
    {
        "descricao": "Todos votam, vence quem tiver mais apoio",
        "quem_vota": "todos",
        "metodo_apuracao": "eliminacao_sucessiva",
        "tipo": "maioria_simples",
        "ao_vencer_prazo": "maioria_dos_votantes",
    },
    {
        "descricao": "Votacao anonima entre todos",
        "quem_vota": "todos",
        "metodo_apuracao": "borda",
        "tipo": "maioria_simples",
        "ao_vencer_prazo": "maioria_dos_votantes",
        "voto_anonimo": True,
    },
]


def semear_predefinidas(session: Session) -> int:
    """Cria as predefinições que ainda não existem. Idempotente."""
    existentes = {
        regra.descricao
        for regra in session.scalars(
            select(RegraORM).where(RegraORM.conta_id.is_(None))
        )
    }
    novas = [p for p in PREDEFINIDAS if p["descricao"] not in existentes]
    for predefinida in novas:
        session.add(RegraORM(conta_id=None, **predefinida))
    if novas:
        session.commit()
    return len(novas)


class ServiceRegras:
    def __init__(self, session: Session) -> None:
        self._session = session

    @property
    def session(self) -> Session:
        return self._session

    @staticmethod
    def _para_leitura(regra: RegraORM) -> RegraRead:
        return RegraRead.model_validate(regra).model_copy(
            update={"predefinida": regra.conta_id is None}
        )

    def _buscar_orm(self, regra_id: UUID) -> RegraORM:
        regra = self.session.get(RegraORM, regra_id)
        if regra is None:
            raise NaoEncontradoError(f"Regra {regra_id} não encontrada")
        return regra

    def listar_predefinidas(self) -> list[RegraRead]:
        stmt = (
            select(RegraORM)
            .where(RegraORM.conta_id.is_(None))
            .order_by(RegraORM.descricao)
        )
        return [self._para_leitura(r) for r in self.session.scalars(stmt)]

    def listar_da_conta(self, conta_id: UUID) -> list[RegraRead]:
        """As da conta mais as predefinições, que servem a qualquer uma."""
        stmt = (
            select(RegraORM)
            .where(or_(RegraORM.conta_id == conta_id, RegraORM.conta_id.is_(None)))
            .order_by(RegraORM.conta_id.is_(None).desc(), RegraORM.descricao)
        )
        return [self._para_leitura(r) for r in self.session.scalars(stmt)]

    def buscar(self, regra_id: UUID) -> RegraRead:
        return self._para_leitura(self._buscar_orm(regra_id))

    def criar(self, conta_id: UUID, dados: RegraCreate) -> RegraRead:
        regra = RegraORM(conta_id=conta_id, **dados.model_dump())
        self.session.add(regra)
        self.session.commit()
        self.session.refresh(regra)
        return self._para_leitura(regra)

    def atualizar(self, regra_id: UUID, dados: RegraUpdate) -> RegraRead:
        regra = self._buscar_orm(regra_id)
        if regra.conta_id is None:
            raise ProibidoError(
                "Predefinição do sistema não pode ser alterada; "
                "crie uma regra própria na conta"
            )

        for campo, valor in dados.model_dump(exclude_unset=True).items():
            setattr(regra, campo, valor)

        if regra.tipo == "quorum_minimo" and regra.quorum_minimo is None:
            self.session.rollback()
            raise ValueError("tipo 'quorum_minimo' exige quorum_minimo")

        self.session.commit()
        self.session.refresh(regra)
        return self._para_leitura(regra)

    def remover(self, regra_id: UUID) -> None:
        regra = self._buscar_orm(regra_id)
        if regra.conta_id is None:
            raise ProibidoError("Predefinição do sistema não pode ser removida")

        em_uso_por_conta = self.session.scalars(
            select(ContaORM).where(ContaORM.regras_decisao_id == regra_id)
        ).first()
        em_uso_por_decisao = self.session.scalars(
            select(DecisaoORM).where(DecisaoORM.regra_id == regra_id)
        ).first()
        if em_uso_por_conta or em_uso_por_decisao:
            raise ConflitoError("Regra em uso; troque quem a usa antes de remover")

        self.session.delete(regra)
        self.session.commit()

    def garantir_utilizavel(self, regra_id: UUID, conta_id: UUID | None) -> RegraORM:
        """A regra tem de ser predefinição ou pertencer à própria conta.

        Sem isto, apontar `regra_id` de outra conta vazaria a configuração
        dela — e, pior, deixaria um terceiro mudar como esta conta decide.
        """
        regra = self._buscar_orm(regra_id)
        if regra.conta_id is not None and regra.conta_id != conta_id:
            raise NaoEncontradoError(f"Regra {regra_id} não encontrada")
        return regra
