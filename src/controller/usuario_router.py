from uuid import UUID

from fastapi import APIRouter, Query, Response

from src.exemplos.servico import recusar_no_exemplo
from src.config import LIMITE_BUSCA_USUARIO, LIMITE_CADASTRO_IP
from src.contas.conta import ContaRead
from src.contas.usuario import (
    FotoCreate,
    UsuarioCreate,
    UsuarioPublico,
    UsuarioRead,
    UsuarioUpdate,
)
from src.orm.deps import IpDep, SessionDep, UsuarioDep
from src.service import fotos
from src.service.autorizacao import garantir_proprio_usuario
from src.service.contas import ServiceContas
from src.service.erros import NaoEncontradoError
from src.service.limites import consumir
from src.service.sessoes import ServiceSessoes
from src.service.usuarios import ServiceUsuarios

router = APIRouter(prefix="/usuarios", tags=["Usuarios"])


@router.post("/", status_code=201)
def criar_usuario(
    usuario: UsuarioCreate, session: SessionDep, ip: IpDep
) -> UsuarioRead:
    """Cadastro é o único endpoint de usuário aberto."""
    consumir(session, "cadastro:ip", ip, LIMITE_CADASTRO_IP)
    return UsuarioRead.model_validate(ServiceUsuarios(session).criar(usuario))


# NÃO existe GET /usuarios/.
#
# Existia, e devolvia nome e e-mail de TODA a base para qualquer pessoa
# autenticada — bastava se cadastrar para baixar o diretório inteiro. Era o
# que a tela de adicionar membro consumia. A troca foi por este `buscar`,
# que resolve um identificador exato de cada vez, e pela identidade já
# embutida em MembroRead, que tirou a razão de existir da listagem.
@router.get("/buscar")
def buscar_por_identificador(
    session: SessionDep,
    usuario: UsuarioDep,
    identificador: str = Query(
        min_length=3,
        max_length=320,
        description="Apelido exato (@fulano) ou endereço de e-mail completo",
    ),
) -> UsuarioPublico:
    """Resolve UMA pessoa. Não lista, não completa, não sugere."""
    consumir(session, "busca:usuario", str(usuario.id), LIMITE_BUSCA_USUARIO)
    achado = ServiceUsuarios(session).por_identificador(identificador)
    return UsuarioPublico.model_validate(achado)


@router.get("/procurar")
def procurar_usuarios(
    session: SessionDep,
    usuario: UsuarioDep,
    termo: str = Query(
        min_length=3,
        max_length=60,
        description="Parte do apelido ou do nome (mín. 3 letras), ou e-mail completo",
    ),
) -> list[UsuarioPublico]:
    """Até 5 pessoas por aproximação, para convidar.

    Divide o limite por taxa com a busca exata: as duas servem ao mesmo
    gesto, e somadas é que dizem quanto alguém está varrendo a base. Sem
    e-mail na resposta, como em todo UsuarioPublico.
    """
    consumir(session, "busca:usuario", str(usuario.id), LIMITE_BUSCA_USUARIO)
    return [
        UsuarioPublico.model_validate(u)
        for u in ServiceUsuarios(session).procurar(termo, usuario.id)
    ]


@router.get("/{usuario_id}")
def buscar_usuario(
    usuario_id: UUID, session: SessionDep, usuario: UsuarioDep
) -> UsuarioPublico:
    """Perfil público de alguém com quem se divide uma conta.

    Fora disso é 404: sem conta em comum, não há motivo legítimo para um
    usuário resolver o id de outro, e responder 403 já confirmaria que
    aquele id existe.
    """
    servico = ServiceUsuarios(session)
    if usuario_id != usuario.id and usuario_id not in servico.companheiros_de_conta(
        usuario.id
    ):
        raise NaoEncontradoError(f"Usuário {usuario_id} não encontrado")
    return UsuarioPublico.model_validate(servico.buscar(usuario_id))


@router.get("/{usuario_id}/foto")
def baixar_foto(
    usuario_id: UUID, session: SessionDep, usuario: UsuarioDep
) -> Response:
    """Serve a foto de quem divide uma conta com quem pede.

    Passa pelo endpoint em vez de ficar num diretório estático porque o
    acesso é conferido a cada leitura — e porque, ao trocar a foto, o
    arquivo antigo deixa de ser alcançável por quem guardou o endereço.
    """
    servico = ServiceUsuarios(session)
    if usuario_id != usuario.id and usuario_id not in servico.companheiros_de_conta(
        usuario.id
    ):
        raise NaoEncontradoError("Foto não encontrada")

    alvo = servico.buscar(usuario_id)
    if not alvo.foto:
        raise NaoEncontradoError("Foto não encontrada")

    bruto, tipo = fotos.ler(alvo.foto)
    return Response(
        content=bruto,
        media_type=tipo,
        # `private` porque a resposta depende de quem pediu; o nome do
        # arquivo muda a cada troca, então uma hora no cache do navegador
        # não deixa foto velha aparecendo.
        headers={"Cache-Control": "private, max-age=3600"},
    )


@router.put("/{usuario_id}/foto")
def trocar_foto(
    usuario_id: UUID,
    dados: FotoCreate,
    session: SessionDep,
    usuario: UsuarioDep,
) -> UsuarioRead:
    garantir_proprio_usuario(usuario_id, usuario.id)
    recusar_no_exemplo(usuario, "trocar a foto")
    atualizado = ServiceUsuarios(session).trocar_foto(usuario_id, dados.imagem)
    return UsuarioRead.model_validate(atualizado)


@router.delete("/{usuario_id}/foto")
def remover_foto(
    usuario_id: UUID, session: SessionDep, usuario: UsuarioDep
) -> UsuarioRead:
    garantir_proprio_usuario(usuario_id, usuario.id)
    return UsuarioRead.model_validate(
        ServiceUsuarios(session).remover_foto(usuario_id)
    )


@router.get("/{usuario_id}/contas")
def listar_contas_do_usuario(
    usuario_id: UUID, session: SessionDep, usuario: UsuarioDep
) -> list[ContaRead]:
    garantir_proprio_usuario(usuario_id, usuario.id)
    return ServiceContas(session).listar_contas_de_um_usuario(usuario_id)


@router.put("/{usuario_id}")
def atualizar_usuario(
    usuario_id: UUID,
    dados: UsuarioUpdate,
    session: SessionDep,
    usuario: UsuarioDep,
) -> UsuarioRead:
    garantir_proprio_usuario(usuario_id, usuario.id)
    # Senha não passa por aqui: ver POST /auth/senha/alterar, que exige a
    # senha atual antes de trocar.
    if dados.email is not None:
        recusar_no_exemplo(usuario, "trocar o e-mail")
    atualizado = ServiceUsuarios(session).atualizar(usuario_id, dados)
    return UsuarioRead.model_validate(atualizado)


@router.delete("/{usuario_id}", status_code=204)
def remover_usuario(
    usuario_id: UUID, session: SessionDep, usuario: UsuarioDep
) -> None:
    garantir_proprio_usuario(usuario_id, usuario.id)
    # No exemplo, "excluir a conta" é sair dele (DELETE /exemplos/atual).
    recusar_no_exemplo(usuario, "excluir a conta")
    ServiceUsuarios(session).remover(usuario_id)
    ServiceSessoes(session).encerrar_todas(usuario_id)
