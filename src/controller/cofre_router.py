from fastapi import APIRouter

from src.cofre.esquemas import ChaveCreate, ChaveRead, FraseUpdate
from src.exemplos.servico import recusar_no_exemplo
from src.orm.deps import SessionDep, UsuarioDep
from src.service.cofre import ServiceCofre

router = APIRouter(prefix="/cofre", tags=["Cofre"])


@router.get("/chave")
def minha_chave(session: SessionDep, usuario: UsuarioDep) -> ChaveRead:
    """A pública e a privada CIFRADA: quem destrava é o navegador, com a frase."""
    return ServiceCofre(session).minha(usuario.id)


@router.post("/chave", status_code=201)
def criar_cofre(dados: ChaveCreate, session: SessionDep, usuario: UsuarioDep) -> ChaveRead:
    recusar_no_exemplo(usuario, "criar o cofre")
    return ServiceCofre(session).criar(usuario.id, dados)


@router.put("/chave/frase")
def trocar_frase(dados: FraseUpdate, session: SessionDep, usuario: UsuarioDep) -> ChaveRead:
    """Nova frase, ou recuperação pelo código: a mesma chave, cifrada de novo."""
    return ServiceCofre(session).trocar_frase(usuario.id, dados)


@router.put("/chave")
def redefinir_cofre(dados: ChaveCreate, session: SessionDep, usuario: UsuarioDep) -> ChaveRead:
    """Perdeu frase e código: chaves novas; o que só você abria se perde."""
    return ServiceCofre(session).redefinir(usuario.id, dados)
