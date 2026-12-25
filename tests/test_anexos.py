"""Anexos em decisões, projetos e transações: imagens, documentos, links, vídeos e incorporações.

Imagens e documentos vão cifrados de ponta a ponta (tests/cofre_cliente.py
faz o papel do navegador).
"""

import base64

import pytest

from src import config
from src.anexos import midia
from src.service.erros import ConflitoError
from src.orm.models import Anexo as AnexoORM
from tests.cofre_cliente import Cofre
from tests.test_decisoes import FUTURO, novo_membro

PNG_BRUTO = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
PNG = base64.b64encode(PNG_BRUTO).decode()


@pytest.fixture(autouse=True)
def pasta_temporaria(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "ANEXOS_DIRETORIO", str(tmp_path / "anexos"))


class Dono:
    """O `client` autenticado do conftest com a interface de navegador."""

    def __init__(self, client, autenticado):
        self.client, self.cab = client, autenticado

    def get(self, url):
        return self.client.get(url)

    def post(self, url, json):
        return self.client.post(url, json=json, headers=self.cab)


@pytest.fixture
def cofre(client, autenticado):
    return Cofre(Dono(client, autenticado))


@pytest.fixture
def conta(client, autenticado):
    return client.post("/contas/", json={"nome": "Casa"}, headers=autenticado).json()


@pytest.fixture
def decisao(client, autenticado, conta):
    return client.post(
        f"/contas/{conta['id']}/decisoes",
        json={"titulo": "Qual sofá?", "data_limite": FUTURO, "opcoes": [{"titulo": "A"}, {"titulo": "B"}]},
        headers=autenticado,
    ).json()


@pytest.fixture
def projeto(client, autenticado, conta):
    return client.post(
        f"/contas/{conta['id']}/projetos", json={"nome": "Sofá"}, headers=autenticado
    ).json()


# ------------------------------------------------------------------ mídia --


@pytest.mark.parametrize(
    "entrada",
    [
        "https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=10",
        "https://youtu.be/dQw4w9WgXcQ",
        "https://m.youtube.com/shorts/dQw4w9WgXcQ",
        "https://www.youtube.com/embed/dQw4w9WgXcQ",
    ],
)
def test_youtube_vira_player_sem_cookie(entrada):
    assert midia.video(entrada) == "https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ"


def test_vimeo_e_loom():
    assert midia.video("https://vimeo.com/76979871") == "https://player.vimeo.com/video/76979871"
    assert midia.video("https://vimeo.com/76979871/abc123ef") == "https://player.vimeo.com/video/76979871?h=abc123ef"
    loom = "0123456789abcdef0123456789abcdef"
    assert midia.video(f"https://www.loom.com/share/{loom}") == f"https://www.loom.com/embed/{loom}"


def test_outro_site_nao_e_video():
    assert midia.video("https://exemplo.com/video") is None
    with pytest.raises(ConflitoError):
        midia.exigir_video("https://exemplo.com/video")


def test_iframe_colado_aproveita_so_o_src():
    codigo = (
        '<iframe src="https://www.google.com/maps/embed?pb=!1m18&amp;x=1" width="600" '
        'onload="alert(1)"></iframe><script>alert(2)</script>'
    )
    assert midia.incorporacao(codigo) == "https://www.google.com/maps/embed?pb=!1m18&x=1"


@pytest.mark.parametrize(
    "entrada",
    [
        '<iframe src="https://site-qualquer.com/pagina"></iframe>',
        "http://docs.google.com/document/d/1/preview",  # sem TLS
        "https://www.google.com/search?q=x",  # host conhecido, caminho não
        "javascript:alert(1)",
        "https://usuario:senha@docs.google.com/x",
    ],
)
def test_incorporacao_recusada(entrada):
    with pytest.raises(ConflitoError):
        midia.incorporacao(entrada)


@pytest.mark.parametrize("entrada", ["javascript:alert(1)", "data:text/html,oi", "ftp://x.com/a", "exemplo.com"])
def test_link_so_http(entrada):
    with pytest.raises(ConflitoError):
        midia.link(entrada)


# ----------------------------------------------------------------- rotas --


def test_anexa_os_quatro_tipos_na_decisao(client, autenticado, decisao, cofre):
    url = f"/decisoes/{decisao['id']}/anexos"
    foto = cofre.cifrar(f"{url}/destinatarios", PNG_BRUTO, "image/png")
    corpos = [
        {"tipo": "link", "url": "https://loja.com/sofa", "titulo": "Sofá cinza"},
        {"tipo": "video", "url": "https://youtu.be/dQw4w9WgXcQ"},
        {"tipo": "incorporacao", "url": '<iframe src="https://open.spotify.com/embed/track/1"></iframe>'},
        {"tipo": "imagem", "arquivo": foto, "titulo": "Foto"},
    ]
    for corpo in corpos:
        resposta = client.post(url, json=corpo, headers=autenticado)
        assert resposta.status_code == 201, resposta.text

    anexos = client.get(url).json()
    assert [a["tipo"] for a in anexos] == ["link", "video", "incorporacao", "imagem"]
    assert anexos[0]["dominio"] == "loja.com"
    assert anexos[1]["url"] == "https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ"
    assert anexos[2]["url"] == "https://open.spotify.com/embed/track/1"
    assert all(a["posso_remover"] for a in anexos)
    assert anexos[3]["cifrado"] and anexos[3]["tenho_chave"]
    assert cofre.abrir(anexos[3]) == PNG_BRUTO


def test_o_banco_so_guarda_o_arquivo_cifrado(client, autenticado, session, projeto, cofre):
    url = f"/projetos/{projeto['id']}/anexos"
    segredo = b"%PDF-1.7\nconta 12345-6 agencia 0001\n%%EOF"
    criado = client.post(
        url, json={"tipo": "documento", "arquivo": cofre.cifrar(f"{url}/destinatarios", segredo, "application/pdf")},
        headers=autenticado,
    ).json()

    linha = session.get(AnexoORM, criado["id"])
    assert b"12345-6" not in linha.cifrado and b"%PDF" not in linha.cifrado
    assert linha.arquivo is None
    assert cofre.abrir(criado) == segredo


def test_sem_a_propria_chave_ou_sem_cofre_nao_anexa(client, autenticado, projeto, cofre):
    url = f"/projetos/{projeto['id']}/anexos"
    arquivo = cofre.cifrar(f"{url}/destinatarios", PNG_BRUTO, "image/png")

    sem_chaves = {**arquivo, "chaves": []}
    assert client.post(url, json={"tipo": "imagem", "arquivo": sem_chaves}, headers=autenticado).status_code == 422
    # PDF não passa por imagem, nem o contrário.
    trocado = {**arquivo, "mime": "application/pdf"}
    assert client.post(url, json={"tipo": "imagem", "arquivo": trocado}, headers=autenticado).status_code == 422
    # O formato antigo, com o arquivo aberto, não é mais aceito.
    assert client.post(url, json={"tipo": "imagem", "imagem": PNG}, headers=autenticado).status_code == 422


def test_chave_para_quem_nao_pode_ver_e_recusada(client, autenticado, projeto, cofre, novo_usuario, navegador_de):
    url = f"/projetos/{projeto['id']}/anexos"
    fora = novo_usuario("fora@gefi.dev")
    Cofre(navegador_de(fora.email))
    arquivo = cofre.cifrar(f"{url}/destinatarios", PNG_BRUTO, "image/png")
    arquivo["chaves"].append({"usuario_id": str(fora.id), "chave": arquivo["chaves"][0]["chave"]})

    assert client.post(url, json={"tipo": "imagem", "arquivo": arquivo}, headers=autenticado).status_code == 403


def test_quem_nao_e_do_caixa_nao_ve(client, autenticado, projeto, cofre, novo_usuario, navegador_de):
    url = f"/projetos/{projeto['id']}/anexos"
    criado = client.post(
        url, json={"tipo": "imagem", "arquivo": cofre.cifrar(f"{url}/destinatarios", PNG_BRUTO, "image/png")},
        headers=autenticado,
    ).json()
    fora = navegador_de(novo_usuario("fora@gefi.dev").email)

    assert fora.get(url).status_code == 404
    assert fora.get(criado["url"]).status_code == 404
    assert fora.get(f"{url}/destinatarios").status_code == 404
    assert fora.delete(f"/anexos/{criado['id']}").status_code == 404


def test_quem_chega_depois_recebe_a_chave_de_quem_ja_tem(client, session, autenticado, conta, projeto, cofre):
    url = f"/projetos/{projeto['id']}/anexos"
    client.post(
        url, json={"tipo": "imagem", "arquivo": cofre.cifrar(f"{url}/destinatarios", PNG_BRUTO, "image/png")},
        headers=autenticado,
    )
    navegador = novo_membro(client, session, autenticado, conta, "membro@gefi.dev")
    novato = Cofre(navegador)

    [visto] = navegador.get(url).json()
    assert visto["cifrado"] and not visto["tenho_chave"] and visto["faltam"] == []
    assert navegador.get(visto["url"]).json()["chave"] is None
    # Quem não tem a chave não pode "repassar" nada.
    assert navegador.post(f"/anexos/{visto['id']}/chaves", json=[]).status_code == 403

    [do_dono] = client.get(url).json()
    assert [f["nome"] for f in do_dono["faltam"]] == ["Fulano Silva"]
    assert cofre.repassar(do_dono).status_code == 200

    assert novato.abrir(visto) == PNG_BRUTO
    assert client.get(url).json()[0]["faltam"] == []


def test_imagem_de_antes_do_cofre_volta_cifrada(client, autenticado, session, projeto, cofre, tmp_path):
    from uuid import UUID

    pasta = tmp_path / "anexos"
    pasta.mkdir()
    (pasta / f"{'a' * 32}.png").write_bytes(PNG_BRUTO)
    anexo = AnexoORM(conta_id=UUID(projeto["conta_id"]), projeto_id=UUID(projeto["id"]), tipo="imagem",
                     titulo="", arquivo=f"{'a' * 32}.png")
    session.add(anexo)
    session.commit()
    url = f"/projetos/{projeto['id']}/anexos"

    [legado] = client.get(url).json()
    assert legado["legado"] and not legado["cifrado"]
    aberto = client.get(legado["url"]).json()
    assert aberto["legado"] and base64.b64decode(aberto["cifrado"]) == PNG_BRUTO

    arquivo = cofre.cifrar(f"{url}/destinatarios", PNG_BRUTO, "image/png")
    assert client.post(f"/anexos/{legado['id']}/cifrar", json=arquivo, headers=autenticado).status_code == 200

    [agora] = client.get(url).json()
    assert agora["cifrado"] and not agora["legado"]
    assert cofre.abrir(agora) == PNG_BRUTO
    assert list(pasta.iterdir()) == []


def test_membro_anexa_mas_so_remove_o_seu(client, session, autenticado, conta, projeto):
    membro = novo_membro(client, session, autenticado, conta, "membro@gefi.dev")
    do_dono = client.post(
        f"/projetos/{projeto['id']}/anexos", json={"tipo": "link", "url": "https://a.com"}, headers=autenticado
    ).json()
    meu = membro.post(f"/projetos/{projeto['id']}/anexos", json={"tipo": "link", "url": "https://b.com"})
    assert meu.status_code == 201

    assert membro.delete(f"/anexos/{do_dono['id']}").status_code == 403
    assert membro.delete(f"/anexos/{meu.json()['id']}").status_code == 204
    # O administrador (tesouraria) remove o de qualquer um.
    assert client.delete(f"/anexos/{do_dono['id']}", headers=autenticado).status_code == 204


def test_decisao_encerrada_nao_muda_anexos(client, autenticado, decisao):
    url = f"/decisoes/{decisao['id']}/anexos"
    anexo = client.post(url, json={"tipo": "link", "url": "https://a.com"}, headers=autenticado).json()
    client.post(
        f"/decisoes/{decisao['id']}/votos",
        json={"preferencias": [decisao["opcoes"][0]["id"]]},
        headers=autenticado,
    )
    client.post(f"/decisoes/{decisao['id']}/apurar", headers=autenticado)

    assert client.post(url, json={"tipo": "link", "url": "https://b.com"}, headers=autenticado).status_code == 409
    assert client.delete(f"/anexos/{anexo['id']}", headers=autenticado).status_code == 409


def test_teto_por_item(client, autenticado, projeto, monkeypatch):
    monkeypatch.setattr(config, "ANEXOS_POR_ITEM", 2)
    url = f"/projetos/{projeto['id']}/anexos"
    for i in range(2):
        client.post(url, json={"tipo": "link", "url": f"https://a.com/{i}"}, headers=autenticado)

    resposta = client.post(url, json={"tipo": "link", "url": "https://a.com/3"}, headers=autenticado)

    assert resposta.status_code == 409


# ------------------------------------------------------------- transações --

PDF = base64.b64encode(b"%PDF-1.7\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF").decode()


@pytest.fixture
def lancamento(client, autenticado, conta):
    return client.post(
        "/transacoes/",
        json={"descricao": "Mercado", "conta_id": conta["id"], "data_efetivacao": "2026-12-01T10:00:00Z",
              "valor": "89.90", "credito": False},
        headers=autenticado,
    ).json()


def test_comprovante_em_foto_e_pdf_na_transacao(client, autenticado, lancamento, cofre):
    url = f"/transacoes/{lancamento['id']}/anexos"
    pdf = base64.b64decode(PDF)

    foto = client.post(url, json={"tipo": "imagem", "titulo": "Recibo",
                                  "arquivo": cofre.cifrar(f"{url}/destinatarios", PNG_BRUTO, "image/png")},
                       headers=autenticado)
    nota = client.post(url, json={"tipo": "documento", "titulo": "Nota fiscal",
                                  "arquivo": cofre.cifrar(f"{url}/destinatarios", pdf, "application/pdf")},
                       headers=autenticado)

    assert foto.status_code == 201, foto.text
    assert nota.status_code == 201, nota.text
    assert [a["tipo"] for a in client.get(url).json()] == ["imagem", "documento"]
    assert cofre.abrir(nota.json()) == pdf
    assert client.get(f"/transacoes/{lancamento['id']}").json()["anexos"] == 2
    listado = client.get(f"/transacoes/?conta_id={lancamento['conta_id']}").json()
    assert listado[0]["anexos"] == 2


def test_pdf_maior_que_o_limite(client, autenticado, lancamento, monkeypatch, cofre):
    monkeypatch.setattr(config, "ANEXO_DOCUMENTO_MAX_BYTES", 10)
    url = f"/transacoes/{lancamento['id']}/anexos"
    arquivo = cofre.cifrar(f"{url}/destinatarios", base64.b64decode(PDF), "application/pdf")

    assert client.post(url, json={"tipo": "documento", "arquivo": arquivo}, headers=autenticado).status_code == 409


def test_apagar_o_lancamento_leva_os_anexos(client, autenticado, session, lancamento, cofre):
    url = f"/transacoes/{lancamento['id']}/anexos"
    arquivo = cofre.cifrar(f"{url}/destinatarios", base64.b64decode(PDF), "application/pdf")
    criado = client.post(url, json={"tipo": "documento", "arquivo": arquivo}, headers=autenticado).json()

    assert client.delete(f"/transacoes/{lancamento['id']}", headers=autenticado).status_code == 204

    session.expire_all()
    assert session.get(AnexoORM, criado["id"]) is None


def test_comprovante_de_lancamento_alheio_nao_aparece(client, autenticado, lancamento, novo_usuario, navegador_de, cofre):
    url = f"/transacoes/{lancamento['id']}/anexos"
    criado = client.post(
        url, json={"tipo": "imagem", "arquivo": cofre.cifrar(f"{url}/destinatarios", PNG_BRUTO, "image/png")},
        headers=autenticado,
    ).json()
    fora = navegador_de(novo_usuario("fora@gefi.dev").email)

    assert fora.get(url).status_code == 404
    assert fora.post(url, json={"tipo": "link", "url": "https://a.com"}).status_code == 404
    assert fora.get(criado["url"]).status_code == 404
