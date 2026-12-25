"""Importação de extrato pela API: prévia, gravação e as duas barreiras."""

import base64

import pytest

from tests.extratos_ailos import CSV, OFX


def corpo(texto: str, nome: str = "extrato.ofx") -> dict:
    return {
        "banco": "ailos",
        "nome_arquivo": nome,
        "conteudo": base64.b64encode(texto.encode("cp1252")).decode(),
    }


@pytest.fixture
def conta(client, autenticado):
    return client.post("/contas/", json={"nome": "Conta Casa"}).json()


def importar(client, conta, texto, nome="extrato.ofx"):
    return client.post(f"/contas/{conta['id']}/importacoes", json=corpo(texto, nome))


def transacoes(client, conta):
    return client.get(f"/transacoes/?conta_id={conta['id']}").json()


def test_previa_mostra_sem_gravar(client, conta):
    resposta = client.post(
        f"/contas/{conta['id']}/importacoes/previa", json=corpo(OFX)
    )

    assert resposta.status_code == 200
    previa = resposta.json()
    assert previa["formato"] == "ofx"
    assert previa["novas"] == 4
    assert previa["duplicadas"] == 0
    assert previa["entradas"] == "500.25"
    assert previa["saidas"] == "209.75"
    assert previa["arquivo_ja_importado"] is False
    assert transacoes(client, conta) == []


def test_importa_as_linhas_como_importadas(client, conta):
    resposta = importar(client, conta, OFX)

    assert resposta.status_code == 201
    assert resposta.json()["linhas_importadas"] == 4
    lista = transacoes(client, conta)
    assert len(lista) == 4
    assert {t["origem"] for t in lista} == {"importada"}
    assert all(t["categoria_id"] is None for t in lista)
    # Descrição de PIX passa dos 50 caracteres da coluna.
    assert all(len(t["descricao"]) <= 50 for t in lista)


def test_mesmo_arquivo_duas_vezes_e_recusado(client, conta):
    assert importar(client, conta, OFX).status_code == 201

    previa = client.post(
        f"/contas/{conta['id']}/importacoes/previa", json=corpo(OFX)
    ).json()
    assert previa["arquivo_ja_importado"] is True
    assert previa["importado_em"] is not None

    # Mesmo com outro nome: o que conta são os bytes.
    resposta = importar(client, conta, OFX, nome="renomeado.ofx")
    assert resposta.status_code == 409
    assert "já importou" in resposta.json()["detail"]
    assert len(transacoes(client, conta)) == 4


def test_hash_e_por_usuario(client, conta, novo_usuario, navegador_de, por_dentro):
    """Outro membro manda o mesmo arquivo: o hash não o barra, as linhas sim."""
    outro = novo_usuario("outro@gefi.dev", nome="Outro")
    # Tesoureiro: no caixa padrão, só a tesouraria importa.
    por_dentro(conta["id"], outro.id, papel="tesoureiro")
    assert importar(client, conta, OFX).status_code == 201

    resposta = importar(navegador_de(outro.email), conta, OFX)

    assert resposta.status_code == 201
    assert resposta.json()["linhas_importadas"] == 0
    assert resposta.json()["linhas_ignoradas"] == 4
    assert len(transacoes(client, conta)) == 4


def test_csv_do_mesmo_extrato_nao_duplica(client, conta):
    """Arquivo diferente (hash novo), mesmas linhas: tudo pulado."""
    importar(client, conta, OFX)

    resposta = importar(client, conta, CSV, nome="extrato.csv")

    assert resposta.status_code == 201
    assert resposta.json()["linhas_importadas"] == 0
    assert len(transacoes(client, conta)) == 4


def test_periodo_sobreposto_traz_so_o_que_falta(client, conta):
    importar(client, conta, OFX)
    mais_um = OFX.replace(
        "</BANKTRANLIST>\n</STMTRS>",
        "<STMTTRN>\n<TRNTYPE>DEBIT</TRNTYPE>\n<DTPOSTED>20261111080000"
        "</DTPOSTED>\n<TRNAMT>42</TRNAMT>\n<FITID></FITID>\n"
        "<NAME>CARTAO DEBITO - POSTO</NAME>\n</STMTTRN>\n"
        "</BANKTRANLIST>\n</STMTRS>",
    )

    previa = client.post(
        f"/contas/{conta['id']}/importacoes/previa", json=corpo(mais_um)
    ).json()
    assert (previa["novas"], previa["duplicadas"]) == (1, 4)
    assert previa["saidas"] == "42"

    resposta = importar(client, conta, mais_um)
    assert resposta.json()["linhas_importadas"] == 1
    assert len(transacoes(client, conta)) == 5


def test_mesmo_arquivo_em_outra_conta_tambem_e_recusado(client, conta):
    """O hash é por usuário, não por conta: foi a regra pedida."""
    importar(client, conta, OFX)
    outra = client.post("/contas/", json={"nome": "Outra"}).json()

    assert importar(client, outra, OFX).status_code == 409


def test_historico_da_conta(client, conta):
    importar(client, conta, OFX, nome="novembro.ofx")

    historico = client.get(f"/contas/{conta['id']}/importacoes").json()

    assert len(historico) == 1
    assert historico[0]["nome_arquivo"] == "novembro.ofx"
    assert historico[0]["formato"] == "ofx"


def test_arquivo_que_nao_e_extrato(client, conta):
    resposta = importar(client, conta, "isto não é um extrato")

    assert resposta.status_code == 409
    assert "Ailos" in resposta.json()["detail"]


def test_banco_desconhecido(client, conta):
    resposta = client.post(
        f"/contas/{conta['id']}/importacoes",
        json={**corpo(OFX), "banco": "outro"},
    )
    assert resposta.status_code == 422


def test_politica_da_tesouraria_vale_para_importacao(
    client, conta, novo_usuario, navegador_de, por_dentro
):
    """Importar é movimentar dinheiro: a política do caixa se aplica."""
    client.put(f"/contas/{conta['id']}", json={"quem_lanca": "tesouraria"})
    comum = novo_usuario("comum@gefi.dev", nome="Comum")
    por_dentro(conta["id"], comum.id)

    resposta = importar(navegador_de(comum.email), conta, OFX)

    assert resposta.status_code == 403
    assert transacoes(client, conta) == []


def test_conta_com_importacao_vazia_pode_ser_removida(client, conta):
    so_saldo = OFX.split("</BANKTRANLIST>")[0] + "</BANKTRANLIST>\n</OFX>"
    assert importar(client, conta, so_saldo).json()["linhas_importadas"] == 0

    assert client.delete(f"/contas/{conta['id']}").status_code == 204
