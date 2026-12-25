"""Exemplos interativos: montam de verdade, ficam isolados e somem."""

from datetime import timedelta

import pytest
from sqlalchemy import func, select

from src.exemplos import servico as exemplos
from src.service import contribuicoes
from src.exemplos.cenarios import CENARIOS
from src.orm.models import Conta, Usuario, agora


def entrar_no_exemplo(client, modelo):
    resposta = client.post(f"/exemplos/{modelo}")
    assert resposta.status_code == 201, resposta.text
    client.headers["X-CSRF-Token"] = next(
        v for k, v in client.cookies.items() if k.endswith("gefi_csrf")
    )
    return resposta.json()


def pessoas_de_exemplo(session):
    session.expire_all()
    return session.scalar(
        select(func.count()).select_from(Usuario).where(Usuario.exemplo_expira_em.is_not(None))
    )


def test_lista_publica(client):
    exemplos_ = client.get("/exemplos").json()

    assert [e["id"] for e in exemplos_] == ["sozinho", "casal", "departamento", "republica", "grupo"]
    assert all(e["descricao"] for e in exemplos_)


@pytest.mark.parametrize("modelo", list(CENARIOS))
def test_cada_exemplo_abre_pronto(client, modelo):
    aberto = entrar_no_exemplo(client, modelo)

    eu = client.get("/auth/eu").json()
    assert eu["exemplo_expira_em"] is not None
    assert eu["nome"] == "Alex"

    contas = client.get("/contas/").json()
    assert len(contas) == 1 + len(CENARIOS[modelo].caixas)
    if aberto["destino"].startswith("/contas/"):
        conta_id = aberto["destino"].removeprefix("/contas/")
        conta = client.get(f"/contas/{conta_id}").json()
        assert conta["nome"] == CENARIOS[modelo].caixas[0].nome
        assert float(conta["saldo"]) > 0
        assert float(conta["livre"]) >= 0
        assert client.get(f"/contas/{conta_id}/projetos").status_code == 200
    else:
        assert aberto["destino"] == "/minhas-financas"
    # E tudo funciona: inclusive o Gefi.
    assert client.get("/inteligencia/insights").status_code == 200


def test_da_para_mexer(client):
    aberto = entrar_no_exemplo(client, "republica")
    conta_id = aberto["destino"].removeprefix("/contas/")

    resposta = client.post(
        "/transacoes/",
        json={"descricao": "Pizza", "conta_id": conta_id, "valor": "80.00",
              "data_efetivacao": agora().isoformat()},
    )

    assert resposta.status_code == 201, resposta.text


def test_nada_sai_do_exemplo(client, novo_usuario):
    real = novo_usuario("alguem@gefi.dev")
    aberto = entrar_no_exemplo(client, "casal")
    conta_id = aberto["destino"].removeprefix("/contas/")
    eu = client.get("/auth/eu").json()

    convite = client.post(f"/contas/{conta_id}/convites", json={"convidado": str(real.id)})
    assert convite.status_code == 403
    assert "exemplo" in convite.json()["detail"]
    assert client.put(f"/usuarios/{eu['id']}", json={"email": "eu@gefi.dev"}).status_code == 403
    assert client.delete(f"/usuarios/{eu['id']}").status_code == 403
    assert eu["pesquisavel"] is False


def test_exemplo_nao_aparece_na_busca(client, autenticado, session):
    from src.exemplos.servico import MontagemExemplo

    MontagemExemplo(session, CENARIOS["casal"], agora() + timedelta(hours=1)).montar()

    julia = session.scalar(select(Usuario).where(Usuario.nome == "Júlia"))

    # Nem pelo apelido exato: não dá para convidar quem é de exemplo.
    resposta = client.get("/usuarios/buscar", params={"identificador": "@" + julia.apelido})

    assert resposta.status_code == 404


def test_sair_apaga_na_hora(client, session):
    entrar_no_exemplo(client, "grupo")
    assert pessoas_de_exemplo(session) == 5

    assert client.delete("/exemplos/atual").status_code == 204

    assert pessoas_de_exemplo(session) == 0
    assert session.scalar(select(func.count()).select_from(Conta)) == 0
    assert client.get("/auth/eu").status_code == 401


def test_expurgo_apaga_so_os_vencidos(client, autenticado, session):
    meu_caixa = client.post("/contas/", json={"nome": "Caixa real"}).json()
    exemplos.MontagemExemplo(session, CENARIOS["departamento"], agora() - timedelta(minutes=1)).montar()
    exemplos.MontagemExemplo(session, CENARIOS["sozinho"], agora() + timedelta(hours=1)).montar()

    apagadas = exemplos.expurgar(session)

    assert apagadas == len(CENARIOS["departamento"].pessoas)
    assert pessoas_de_exemplo(session) == 1
    assert client.get(f"/contas/{meu_caixa['id']}").status_code == 200


def test_exemplo_inexistente(client):
    assert client.post("/exemplos/castelo").status_code == 404


def test_limite_por_ip(client, monkeypatch, com_limites):
    from src import config

    monkeypatch.setattr(config, "LIMITE_EXEMPLO_IP", (2, 3600))
    assert client.post("/exemplos/sozinho").status_code == 201
    assert client.post("/exemplos/sozinho").status_code == 201
    assert client.post("/exemplos/sozinho").status_code == 429


def test_exemplos_mostram_o_que_o_gefi_faz_hoje(client, session):
    """Painel com plano, depósito, alertas, conversa e fechamento: o visitante vê tudo funcionando."""
    from src.service.categorias import semear_predefinidas

    semear_predefinidas(session)  # em produção, a inicialização semeia
    entrar_no_exemplo(client, "sozinho")

    alertas = {a["titulo"]: a for a in client.get("/alertas/").json()}
    assert {"Aniversário da mãe", "Fatura do cartão", "IPVA do carro"} <= set(alertas)
    ipva = alertas["IPVA do carro"]
    assert ipva["projeto_id"] and float(ipva["reservado"]) == 600
    assert alertas["Aniversário da mãe"]["tarefas"][0]["feito"] is True
    assert any(n["titulo"].startswith("Faltam 5 dias") for n in client.get("/notificacoes/").json()["itens"])

    painel = client.get("/painel/anual").json()
    assert any(c["planejado"] is not None for c in painel["saidas_por_categoria"])
    [deposito] = client.get("/depositos").json()
    assert deposito["textos"] == ["APLICACAO CDB", "RESGATE CDB"] and float(deposito["rendimento"]) > 0
    hoje = contribuicoes.hoje()
    ano, mes = divmod(hoje.month - 3, 12)
    fechado = client.get("/painel/fechamento", params={"mes": f"{hoje.year + ano}-{mes + 1:02d}-01"}).json()["fechado"]
    assert "aplicativos de entrega" in fechado["nota"]
    pendencias = client.get("/painel/fechamento").json()["passos"]
    assert pendencias[0]["chave"] == "categorizar" and pendencias[0]["estado"] == "pendente"


def test_casal_tem_o_aniversario_de_casamento_e_a_conversa(client):
    entrar_no_exemplo(client, "casal")

    [casamento] = [a for a in client.get("/alertas/").json() if a["modelo"] == "aniversario_casamento"]
    assert casamento["conta_tipo"] != "pessoal" and float(casamento["reservado"]) == 450
    assert casamento["dias"] == 40 and casamento["repeticao"] == "anual"
    avisos = client.get("/notificacoes/").json()["itens"]
    assert any(n["tipo"] == "mencao" for n in avisos), "a Júlia mencionou o Alex"
