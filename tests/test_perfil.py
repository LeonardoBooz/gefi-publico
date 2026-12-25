"""Identidade pública, foto de perfil e exclusão de conta.

O assunto central aqui é o que a API NÃO entrega: até esta mudança,
`GET /usuarios/` devolvia nome e e-mail da base inteira para qualquer
pessoa autenticada.
"""

import base64
import struct
import zlib

import pytest

from src.service import apelidos


def png(largura: int = 2, altura: int = 2) -> str:
    """PNG válido em base64, sem depender de Pillow."""

    def bloco(tipo: bytes, dados: bytes) -> bytes:
        return (
            struct.pack(">I", len(dados))
            + tipo
            + dados
            + struct.pack(">I", zlib.crc32(tipo + dados))
        )

    cabecalho = struct.pack(">IIBBBBB", largura, altura, 8, 2, 0, 0, 0)
    pixel = b"\x2f\x6b\xd0"
    linhas = b"".join(b"\x00" + pixel * largura for _ in range(altura))
    bruto = (
        b"\x89PNG\r\n\x1a\n"
        + bloco(b"IHDR", cabecalho)
        + bloco(b"IDAT", zlib.compress(linhas))
        + bloco(b"IEND", b"")
    )
    return base64.b64encode(bruto).decode()


@pytest.fixture
def fotos_em(tmp_path, monkeypatch):
    from src.service import fotos

    destino = tmp_path / "fotos"
    destino.mkdir()
    monkeypatch.setattr(fotos, "FOTOS_DIRETORIO", str(destino))
    return destino


# --- o diretório que deixou de existir ------------------------------------


def test_nao_existe_listagem_de_usuarios(client, autenticado):
    """A rota que entregava a base inteira foi removida, não restringida.

    Enquanto o endpoint existir, alguém volta a chamá-lo.
    """
    from src.main import app

    caminhos = app.openapi()["paths"]
    assert "get" not in caminhos.get("/usuarios/", {})

    resposta = client.get("/usuarios/", headers=autenticado)
    assert resposta.status_code == 405


def test_perfil_publico_nao_traz_email(client, autenticado, novo_usuario):
    """O e-mail identifica a pessoa FORA do GEFI; o apelido, não."""
    outro = novo_usuario("bruno@gefi.dev", nome="Bruno")

    resposta = client.get(
        f"/usuarios/buscar?identificador=@{outro.apelido}", headers=autenticado
    )

    assert resposta.status_code == 200
    corpo = resposta.json()
    assert corpo["apelido"] == outro.apelido
    assert corpo["nome"] == "Bruno"
    assert "email" not in corpo


def test_busca_e_exata_e_nao_por_pedaco(client, autenticado, novo_usuario):
    """Busca parcial devolveria lista — e lista é o diretório de volta."""
    novo_usuario("bruno@gefi.dev", nome="Bruno")

    assert (
        client.get(
            "/usuarios/buscar?identificador=bru", headers=autenticado
        ).status_code
        == 404
    )


def test_busca_aceita_email_completo(client, autenticado, novo_usuario):
    outro = novo_usuario("bruno@gefi.dev", nome="Bruno")

    resposta = client.get(
        "/usuarios/buscar?identificador=BRUNO@gefi.dev", headers=autenticado
    )

    assert resposta.status_code == 200
    assert resposta.json()["id"] == str(outro.id)


def test_perfil_de_estranho_da_404(client, autenticado, novo_usuario):
    """Sem conta em comum, nem se confirma que aquele id existe."""
    estranho = novo_usuario("estranho@gefi.dev", nome="Estranho")

    assert (
        client.get(f"/usuarios/{estranho.id}", headers=autenticado).status_code
        == 404
    )


def test_perfil_de_quem_divide_conta_aparece(
    client, autenticado, novo_usuario, por_dentro
):
    colega = novo_usuario("colega@gefi.dev", nome="Colega")
    conta = client.post(
        "/contas/", json={"nome": "Conta Casa"}, headers=autenticado
    ).json()
    por_dentro(conta["id"], colega.id)

    resposta = client.get(f"/usuarios/{colega.id}", headers=autenticado)

    assert resposta.status_code == 200
    assert resposta.json()["apelido"] == colega.apelido


def test_membro_ja_vem_com_a_identidade(
    client, autenticado, novo_usuario, por_dentro
):
    """É isto que tirou a razão de existir da listagem de usuários."""
    colega = novo_usuario("colega@gefi.dev", nome="Colega")
    conta = client.post(
        "/contas/", json={"nome": "Conta Casa"}, headers=autenticado
    ).json()
    por_dentro(conta["id"], colega.id)

    membros = client.get(
        f"/contas/{conta['id']}/membros", headers=autenticado
    ).json()

    dele = next(m for m in membros if m["membro"] == str(colega.id))
    assert dele["usuario"]["nome"] == "Colega"
    assert dele["usuario"]["apelido"] == colega.apelido
    assert "email" not in dele["usuario"]
    assert dele["email_confirmado"] is True


# --- apelido ---------------------------------------------------------------


def test_cadastro_sem_apelido_ganha_um(client):
    resposta = client.post(
        "/usuarios/",
        json={
            "nome": "Maria",
            "ultimo_nome": "Silva",
            "email": "maria.silva@provedor.com",
            "senha": "senhaforte123",
        },
    )

    assert resposta.status_code == 201
    assert resposta.json()["apelido"] == "maria.silva"


def test_apelidos_iguais_nao_colidem(client):
    corpo = {
        "nome": "Maria",
        "ultimo_nome": "Silva",
        "senha": "senhaforte123",
    }
    client.post("/usuarios/", json={**corpo, "email": "maria@um.com"})

    segunda = client.post("/usuarios/", json={**corpo, "email": "maria@dois.com"})

    assert segunda.status_code == 201
    assert segunda.json()["apelido"] == "maria2"


def test_apelido_escolhido_e_normalizado(client):
    resposta = client.post(
        "/usuarios/",
        json={
            "nome": "Joao",
            "ultimo_nome": "Souza",
            "email": "joao@gefi.dev",
            "senha": "senhaforte123",
            "apelido": "joao.souza",
        },
    )

    assert resposta.status_code == 201
    assert resposta.json()["apelido"] == "joao.souza"


def test_apelido_repetido_diz_qual_campo_falhou(client, usuario_confirmado):
    """"E-mail já cadastrado" para quem errou o apelido não ajuda ninguém."""
    resposta = client.post(
        "/usuarios/",
        json={
            "nome": "Outra",
            "ultimo_nome": "Pessoa",
            "email": "outra@gefi.dev",
            "senha": "senhaforte123",
            "apelido": usuario_confirmado.apelido,
        },
    )

    assert resposta.status_code == 409
    assert "apelido" in resposta.json()["detail"].lower()


def test_apelido_com_maiuscula_e_recusado(client):
    resposta = client.post(
        "/usuarios/",
        json={
            "nome": "Joao",
            "ultimo_nome": "Souza",
            "email": "joao@gefi.dev",
            "senha": "senhaforte123",
            "apelido": "Joao",
        },
    )

    assert resposta.status_code == 422


def test_normalizar_tira_acento_e_arroba():
    assert apelidos.normalizar("@Ana.Souça") == "ana.souca"
    assert apelidos.normalizar("  maria  silva ") == "mariasilva"


# --- foto ------------------------------------------------------------------


def test_troca_e_serve_a_foto(
    client, autenticado, usuario_confirmado, fotos_em
):
    resposta = client.put(
        f"/usuarios/{usuario_confirmado.id}/foto",
        json={"imagem": f"data:image/png;base64,{png()}"},
        headers=autenticado,
    )

    assert resposta.status_code == 200
    assert resposta.json()["foto_url"] == f"/usuarios/{usuario_confirmado.id}/foto"
    assert len(list(fotos_em.iterdir())) == 1

    baixada = client.get(
        f"/usuarios/{usuario_confirmado.id}/foto", headers=autenticado
    )
    assert baixada.status_code == 200
    assert baixada.headers["content-type"] == "image/png"
    assert baixada.content.startswith(b"\x89PNG\r\n\x1a\n")


def test_trocar_a_foto_apaga_a_anterior(
    client, autenticado, usuario_confirmado, fotos_em
):
    """Sem isto, cada troca deixa um arquivo para sempre no disco."""
    caminho = f"/usuarios/{usuario_confirmado.id}/foto"
    client.put(caminho, json={"imagem": png()}, headers=autenticado)
    client.put(caminho, json={"imagem": png(3, 3)}, headers=autenticado)

    assert len(list(fotos_em.iterdir())) == 1


def test_recusa_arquivo_que_nao_e_imagem(
    client, autenticado, usuario_confirmado, fotos_em
):
    disfarcado = base64.b64encode(b"<?php echo 1; ?>").decode()

    resposta = client.put(
        f"/usuarios/{usuario_confirmado.id}/foto",
        json={"imagem": f"data:image/png;base64,{disfarcado}"},
        headers=autenticado,
    )

    assert resposta.status_code == 409
    assert not list(fotos_em.iterdir())


def test_ninguem_troca_a_foto_de_outro(
    client, autenticado, novo_usuario, fotos_em
):
    alvo = novo_usuario("alvo@gefi.dev", nome="Alvo")

    resposta = client.put(
        f"/usuarios/{alvo.id}/foto",
        json={"imagem": png()},
        headers=autenticado,
    )

    assert resposta.status_code == 403


def test_foto_de_estranho_nao_e_servida(
    client, autenticado, novo_usuario, navegador_de, fotos_em
):
    estranho = novo_usuario("estranho@gefi.dev", nome="Estranho")
    dele = navegador_de(estranho.email)
    dele.put(f"/usuarios/{estranho.id}/foto", json={"imagem": png()})

    assert (
        client.get(f"/usuarios/{estranho.id}/foto", headers=autenticado).status_code
        == 404
    )


# --- exclusão --------------------------------------------------------------


def test_excluir_anonimiza_e_preserva_o_lancamento(
    client, autenticado, usuario_confirmado, session, fotos_em
):
    """Quem sai não leva junto o extrato de quem fica."""
    from src.orm.models import Usuario

    conta = client.post(
        "/contas/", json={"nome": "Conta Casa"}, headers=autenticado
    ).json()
    client.put(
        f"/usuarios/{usuario_confirmado.id}/foto",
        json={"imagem": png()},
        headers=autenticado,
    )
    client.post(
        "/transacoes/",
        json={
            "descricao": "Mercado",
            "conta_id": conta["id"],
            "data_efetivacao": "2026-09-01T10:00:00Z",
            "valor": "80.00",
            "credito": False,
        },
        headers=autenticado,
    )
    alvo = usuario_confirmado.id

    resposta = client.delete(f"/usuarios/{alvo}", headers=autenticado)
    assert resposta.status_code == 204

    session.expire_all()
    depois = session.get(Usuario, alvo)
    assert depois is not None, "a linha continua: o lançamento aponta para ela"
    assert depois.nome == "Usuário"
    assert "ana@gefi.dev" not in depois.email
    assert depois.apelido.startswith("removido.")
    assert depois.senha is None
    assert depois.foto is None
    assert depois.conta_excluida is True
    assert not list(fotos_em.iterdir()), "o arquivo da foto some do disco"


def test_excluir_encerra_a_sessao(client, autenticado, usuario_confirmado):
    client.delete(f"/usuarios/{usuario_confirmado.id}", headers=autenticado)

    assert client.get("/auth/eu").status_code == 401


def test_ninguem_exclui_a_conta_de_outro(client, autenticado, novo_usuario):
    alvo = novo_usuario("alvo@gefi.dev", nome="Alvo")

    assert (
        client.delete(f"/usuarios/{alvo.id}", headers=autenticado).status_code == 403
    )
