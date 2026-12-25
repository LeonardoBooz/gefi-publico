"""O cofre: chaves de cada pessoa para os arquivos cifrados de ponta a ponta.

Desenho completo em docs/cofre.md. Aqui, o lado do servidor, que é guardar
e entregar coisas que ele não consegue abrir:

- a chave PÚBLICA de cada pessoa, para os outros cifrarem para ela;
- a chave PRIVADA, só cifrada (pela frase e pelo código de recuperação);
- quem está autorizado a receber a chave de cada arquivo. Essa decisão é
  do servidor, e é a única coisa que ele controla: sem a chave, o arquivo
  é ruído.
"""

from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from src.cofre.esquemas import ChaveCreate, ChaveRead, Destinatario, FraseUpdate, PrivadaCifrada
from src.orm.models import PAPEIS_DA_TESOURARIA, agora
from src.orm.models import Anexo as AnexoORM
from src.orm.models import AnexoChave as AnexoChaveORM
from src.orm.models import ChaveUsuario as ChaveUsuarioORM
from src.orm.models import Contribuicao as ContribuicaoORM
from src.orm.models import Membros as MembroORM
from src.orm.models import PagamentoContribuicao as PagamentoORM
from src.orm.models import Usuario as UsuarioORM
from src.service.erros import ConflitoError, NaoEncontradoError


def autorizados(session: Session, conta_id: UUID, pagamento_id: UUID | None = None) -> set[UUID]:
    """Quem pode abrir os arquivos de um item.

    Decisão, projeto e transação: todos os membros do caixa (na conta
    pessoal, só o dono). Comprovante de pagamento: quem deve, quem declarou
    e a tesouraria — costuma trazer dados bancários.
    """
    membros = session.execute(
        select(MembroORM.membro, MembroORM.papel).where(MembroORM.conta == conta_id)
    ).all()
    if pagamento_id is None:
        return {m for m, _ in membros}
    pagamento = session.get(PagamentoORM, pagamento_id)
    contribuicao = session.get(ContribuicaoORM, pagamento.contribuicao_id)
    return {m for m, papel in membros if papel in PAPEIS_DA_TESOURARIA} | {
        contribuicao.usuario_id,
        pagamento.declarado_por,
    }


def autorizados_do_anexo(session: Session, anexo: AnexoORM) -> set[UUID]:
    return autorizados(session, anexo.conta_id, anexo.pagamento_id)


def destinatarios(session: Session, ids: set[UUID]) -> list[Destinatario]:
    if not ids:
        return []
    publicas = dict(
        session.execute(
            select(ChaveUsuarioORM.usuario_id, ChaveUsuarioORM.publica).where(
                ChaveUsuarioORM.usuario_id.in_(ids)
            )
        ).all()
    )
    pessoas = session.scalars(select(UsuarioORM).where(UsuarioORM.id.in_(ids))).all()
    return sorted(
        (
            Destinatario(
                usuario_id=p.id,
                nome=" ".join(x for x in (p.nome, p.ultimo_nome) if x),
                publica=publicas.get(p.id),
            )
            for p in pessoas
        ),
        key=lambda d: d.nome,
    )


def faltam(session: Session, anexo: AnexoORM) -> list[Destinatario]:
    """Autorizados com cofre que ainda não têm a chave deste arquivo."""
    ja_tem = set(
        session.scalars(select(AnexoChaveORM.usuario_id).where(AnexoChaveORM.anexo_id == anexo.id))
    )
    return [
        d
        for d in destinatarios(session, autorizados_do_anexo(session, anexo) - ja_tem)
        if d.publica is not None
    ]


class ServiceCofre:
    def __init__(self, session: Session) -> None:
        self.session = session

    def minha(self, usuario_id: UUID) -> ChaveRead:
        chave = self.session.get(ChaveUsuarioORM, usuario_id)
        if chave is None:
            raise NaoEncontradoError("Você ainda não criou o seu cofre")
        return ChaveRead(
            publica=chave.publica,
            frase=PrivadaCifrada(**chave.privada_frase),
            recuperacao=PrivadaCifrada(**chave.privada_recuperacao),
        )

    def criar(self, usuario_id: UUID, dados: ChaveCreate) -> ChaveRead:
        if self.session.get(ChaveUsuarioORM, usuario_id) is not None:
            raise ConflitoError("O cofre já existe. Para recomeçar, redefina as chaves.")
        self._gravar(usuario_id, dados)
        self.session.commit()
        return self.minha(usuario_id)

    def trocar_frase(self, usuario_id: UUID, dados: FraseUpdate) -> ChaveRead:
        """Nova frase (ou recuperação pelo código): a mesma chave, cifrada de novo."""
        chave = self.session.get(ChaveUsuarioORM, usuario_id)
        if chave is None:
            raise NaoEncontradoError("Você ainda não criou o seu cofre")
        chave.privada_frase = dados.frase.model_dump()
        chave.atualizada_em = agora()
        self.session.commit()
        return self.minha(usuario_id)

    def redefinir(self, usuario_id: UUID, dados: ChaveCreate) -> ChaveRead:
        """Chaves novas, para quem perdeu a frase E o código.

        As chaves de arquivo cifradas para o par antigo deixam de servir e
        saem. Os arquivos de grupo voltam quando alguém que tem acesso os
        abrir (o navegador dessa pessoa repassa para a chave nova); os que
        só a própria pessoa podia abrir se perdem.
        """
        self.session.execute(delete(AnexoChaveORM).where(AnexoChaveORM.usuario_id == usuario_id))
        self.session.execute(delete(ChaveUsuarioORM).where(ChaveUsuarioORM.usuario_id == usuario_id))
        self._gravar(usuario_id, dados)
        self.session.commit()
        return self.minha(usuario_id)

    def _gravar(self, usuario_id: UUID, dados: ChaveCreate) -> None:
        self.session.add(
            ChaveUsuarioORM(
                usuario_id=usuario_id,
                publica=dados.publica,
                privada_frase=dados.frase.model_dump(),
                privada_recuperacao=dados.recuperacao.model_dump(),
            )
        )
