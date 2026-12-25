"""Categorias de lançamento.

Mesmo arranjo das regras de decisão: predefinição do sistema com
`conta_id` nulo, mais as que cada conta cria. A conta começa usável no
primeiro dia e ajusta depois, em vez de encarar uma lista vazia.

Quem pode o quê é assimétrico de propósito. Criar é de qualquer membro:
classificar um lançamento é trabalho do dia a dia, e travar isso no
administrador faria a pessoa desistir e deixar o lançamento sem categoria —
que é justamente o que se quer evitar. Renomear e remover são do
administrador, porque mexem no significado do histórico de todo mundo.
"""

import logging
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.orm.models import (
    CATEGORIA_AMBAS,
    CATEGORIA_CREDITO,
    CATEGORIA_DEBITO,
)
from src.orm.models import Categoria as CategoriaORM
from src.orm.models import Conta as ContaORM
from src.orm.models import Transacao as TransacaoORM
from src.service.erros import ConflitoError, NaoEncontradoError, ProibidoError
from src.transacao.categoria import CategoriaCreate, CategoriaRead, CategoriaUpdate

logger = logging.getLogger("gefi.categorias")

# Cobertura de partida para uma conta doméstica brasileira. Não pretende
# ser exaustiva — o ponto é que a conta nasça utilizável e a pessoa
# acrescente o que falta, não que a lista adivinhe tudo.
# (nome, lado, ícone). As genéricas vieram primeiro e continuam (há
# lançamentos nelas); as específicas acertam mais e alimentam a sugestão
# por palavra-chave do modo Categorizar (src/categorizacao/sugestao.py).
PREDEFINIDAS: list[tuple[str, str, str]] = [
    ("Alimentação", CATEGORIA_DEBITO, "maca"),
    ("Mercado", CATEGORIA_DEBITO, "carrinho"),
    ("Restaurante", CATEGORIA_DEBITO, "talheres"),
    ("Delivery", CATEGORIA_DEBITO, "moto"),
    ("Café e padaria", CATEGORIA_DEBITO, "cafe"),
    ("Moradia", CATEGORIA_DEBITO, "casa"),
    ("Aluguel", CATEGORIA_DEBITO, "chave"),
    ("Contas da casa", CATEGORIA_DEBITO, "raio"),
    ("Internet e telefone", CATEGORIA_DEBITO, "wifi"),
    ("Transporte", CATEGORIA_DEBITO, "onibus"),
    ("App de transporte", CATEGORIA_DEBITO, "carro"),
    ("Combustível", CATEGORIA_DEBITO, "bomba"),
    ("Estacionamento e pedágio", CATEGORIA_DEBITO, "estacionamento"),
    ("Saúde", CATEGORIA_DEBITO, "coracao"),
    ("Farmácia", CATEGORIA_DEBITO, "pilula"),
    ("Academia", CATEGORIA_DEBITO, "haltere"),
    ("Educação", CATEGORIA_DEBITO, "livro"),
    ("Lazer", CATEGORIA_DEBITO, "joystick"),
    ("Streaming", CATEGORIA_DEBITO, "play"),
    ("Viagem", CATEGORIA_DEBITO, "aviao"),
    ("Compras", CATEGORIA_DEBITO, "sacola"),
    ("Roupas", CATEGORIA_DEBITO, "camiseta"),
    ("Pets", CATEGORIA_DEBITO, "pata"),
    ("Serviços e assinaturas", CATEGORIA_DEBITO, "assinatura"),
    ("Impostos e taxas", CATEGORIA_DEBITO, "recibo"),
    ("Outras despesas", CATEGORIA_DEBITO, "etiqueta"),
    ("Salário", CATEGORIA_CREDITO, "moedas"),
    ("Serviços prestados", CATEGORIA_CREDITO, "maleta"),
    ("Vendas", CATEGORIA_CREDITO, "loja"),
    ("Rendimentos", CATEGORIA_CREDITO, "grafico"),
    ("Reembolso", CATEGORIA_CREDITO, "retorno"),
    ("Presente", CATEGORIA_CREDITO, "presente"),
    ("Outras receitas", CATEGORIA_CREDITO, "estrela"),
    # Serve aos dois lados: sai de uma conta e entra em outra.
    ("Transferência", CATEGORIA_AMBAS, "setas"),
]


def semear_predefinidas(session: Session) -> int:
    """Cria as predefinições que faltam e acerta o ícone das que existem. Idempotente."""
    existentes = {
        c.nome: c
        for c in session.scalars(select(CategoriaORM).where(CategoriaORM.conta_id.is_(None)))
    }
    novas = 0
    mudou = False
    for nome, aplica_a, icone in PREDEFINIDAS:
        atual = existentes.get(nome)
        if atual is None:
            session.add(CategoriaORM(conta_id=None, nome=nome, aplica_a=aplica_a, icone=icone))
            novas += 1
        elif atual.icone != icone:
            atual.icone = icone
            mudou = True
    if novas or mudou:
        session.commit()
    return novas


class ServiceCategorias:
    def __init__(self, session: Session) -> None:
        self._session = session

    @property
    def session(self) -> Session:
        return self._session

    @staticmethod
    def _para_leitura(categoria: CategoriaORM) -> CategoriaRead:
        return CategoriaRead.model_validate(categoria).model_copy(
            update={"predefinida": categoria.conta_id is None}
        )

    def _buscar_orm(self, categoria_id: UUID) -> CategoriaORM:
        categoria = self.session.get(CategoriaORM, categoria_id)
        if categoria is None:
            raise NaoEncontradoError(f"Categoria {categoria_id} não encontrada")
        return categoria

    def listar_da_conta(self, conta_id: UUID) -> list[CategoriaRead]:
        """As da conta mais as predefinições, que servem a qualquer uma."""
        stmt = (
            select(CategoriaORM)
            .where(
                or_(
                    CategoriaORM.conta_id == conta_id,
                    CategoriaORM.conta_id.is_(None),
                )
            )
            # As da conta primeiro: foram escolhidas por alguém de lá, e
            # por isso acertam mais do que a lista genérica.
            .order_by(CategoriaORM.conta_id.is_(None), CategoriaORM.nome)
        )
        return [self._para_leitura(c) for c in self.session.scalars(stmt)]

    def criar(self, conta_id: UUID, dados: CategoriaCreate) -> CategoriaRead:
        if self.session.get(ContaORM, conta_id) is None:
            raise NaoEncontradoError(f"Conta {conta_id} não encontrada")

        categoria = CategoriaORM(
            conta_id=conta_id,
            nome=dados.nome.strip(),
            aplica_a=dados.aplica_a,
            icone=dados.icone,
        )
        self.session.add(categoria)
        try:
            self.session.commit()
        except IntegrityError as exc:
            self.session.rollback()
            raise ConflitoError(
                f"Esta conta já tem uma categoria chamada “{dados.nome}”"
            ) from exc
        self.session.refresh(categoria)
        return self._para_leitura(categoria)

    def atualizar(
        self, categoria_id: UUID, dados: CategoriaUpdate
    ) -> CategoriaRead:
        categoria = self._buscar_orm(categoria_id)
        if categoria.conta_id is None:
            raise ProibidoError(
                "Categoria predefinida não pode ser alterada; crie uma "
                "própria na conta"
            )

        for campo, valor in dados.model_dump(exclude_unset=True).items():
            setattr(categoria, campo, valor.strip() if campo == "nome" else valor)

        try:
            self.session.commit()
        except IntegrityError as exc:
            self.session.rollback()
            raise ConflitoError(
                "Esta conta já tem uma categoria com esse nome"
            ) from exc
        self.session.refresh(categoria)
        return self._para_leitura(categoria)

    def remover(self, categoria_id: UUID) -> None:
        categoria = self._buscar_orm(categoria_id)
        if categoria.conta_id is None:
            raise ProibidoError("Categoria predefinida não pode ser removida")

        em_uso = self.session.scalar(
            select(func.count())
            .select_from(TransacaoORM)
            .where(TransacaoORM.categoria_id == categoria_id)
        )
        if em_uso:
            # Apagar em cascata deixaria lançamentos órfãos e mudaria o
            # relatório de meses fechados sem ninguém pedir.
            raise ConflitoError(
                f"{em_uso} lançamento(s) usam esta categoria. Reclassifique-os "
                "antes de removê-la."
            )

        self.session.delete(categoria)
        self.session.commit()

    def garantir_utilizavel(
        self, categoria_id: UUID, conta_id: UUID, credito: bool
    ) -> CategoriaORM:
        """A categoria serve a esta conta E a este lado do extrato.

        As duas metades importam. Sem a primeira, apontar o `categoria_id`
        de outra conta vazaria como ela organiza as próprias finanças. Sem
        a segunda, "Salário" apareceria somando no relatório de despesas.
        """
        categoria = self.session.get(CategoriaORM, categoria_id)
        if categoria is None or (
            categoria.conta_id is not None and categoria.conta_id != conta_id
        ):
            raise NaoEncontradoError(
                f"Categoria {categoria_id} não encontrada nesta conta"
            )

        lado = CATEGORIA_CREDITO if credito else CATEGORIA_DEBITO
        if categoria.aplica_a not in (lado, CATEGORIA_AMBAS):
            esperado = "entradas" if credito else "saídas"
            raise ConflitoError(
                f"A categoria “{categoria.nome}” não se aplica a {esperado}"
            )
        return categoria
