"""Quem chama a API: a chave no cabeçalho Authorization."""

from dataclasses import dataclass
from datetime import timedelta
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import select

from src.config import LIMITE_API_CHAVE
from src.orm.deps import SessionDep
from src.orm.models import ChaveApi as ChaveORM
from src.orm.models import Entidade as EntidadeORM
from src.orm.models import agora
from src.security import hash_token
from src.service.erros import NaoAutenticadoError, ProibidoError
from src.service.limites import consumir


@dataclass
class Chamador:
    chave: ChaveORM
    entidade: EntidadeORM

    def exigir(self, escopo: str) -> None:
        if escopo not in self.chave.escopos:
            raise ProibidoError(f"Esta chave não tem o escopo '{escopo}'")


def chamador(request: Request, session: SessionDep) -> Chamador:
    cabecalho = request.headers.get("authorization", "")
    tipo, _, valor = cabecalho.partition(" ")
    if tipo.lower() != "bearer" or not valor.strip():
        raise NaoAutenticadoError("Envie a chave em Authorization: Bearer gefi_...")
    chave = session.scalars(select(ChaveORM).where(ChaveORM.chave_hash == hash_token(valor.strip()))).first()
    if chave is None or chave.revogada_em is not None:
        raise NaoAutenticadoError("Chave inválida ou revogada")
    entidade = session.get(EntidadeORM, chave.entidade_id)
    if entidade is None or entidade.verificada_em is None:
        raise NaoAutenticadoError("Chave inválida ou revogada")
    consumir(session, "api:chave", str(chave.id), LIMITE_API_CHAVE)
    # O "último uso" é para a empresa reconhecer chave esquecida: minuto
    # de precisão basta, e poupa uma escrita por chamada.
    momento = agora()
    if chave.ultimo_uso_em is None or momento - chave.ultimo_uso_em > timedelta(minutes=1):
        chave.ultimo_uso_em = momento
        session.commit()
    return Chamador(chave=chave, entidade=entidade)


ChamadorDep = Annotated[Chamador, Depends(chamador)]
