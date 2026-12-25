"""Retrospectiva: o ano das contas escolhidas contado em destaques."""

from datetime import date, datetime, timezone
from decimal import Decimal
from uuid import UUID

import pytest

from sqlalchemy import select

from src.orm.models import PROJETO_CONCLUIDO, Membros, Projeto, Reserva
from src.service.retrospectiva import ServiceRetrospectiva
from tests.test_categorizar import lancar


@pytest.fixture
def casa(client, autenticado):
    return client.post("/contas/", json={"nome": "Casa"}).json()


@pytest.fixture
def categorias(session, client, casa):
    from src.service.categorias import semear_predefinidas

    semear_predefinidas(session)
    return {c["nome"]: c for c in client.get(f"/contas/{casa['id']}/categorias").json()}


def retro(client, ano=2025, contas=()):
    resposta = client.get("/painel/retrospectiva", params={"ano": ano, "contas": [c["id"] for c in contas]})
    assert resposta.status_code == 200, resposta.text
    return resposta.json()


def test_ano_fechado_em_destaques(client, casa, categorias):
    mercado, lazer = categorias["Mercado"]["id"], categorias["Lazer"]["id"]
    # 2024: a base de comparação.
    lancar(client, casa, "Salário", "2000.00", credito=True, data="2024-05-05T12:00:00Z")
    lancar(client, casa, "Mercado", "300.00", data="2024-05-10T12:00:00Z", categoria_id=mercado)
    lancar(client, casa, "Cinema", "800.00", data="2024-05-11T12:00:00Z", categoria_id=lazer)
    # 2025: começa em março.
    lancar(client, casa, "Salário", "5000.00", credito=True, data="2025-03-05T12:00:00Z")
    lancar(client, casa, "Mercado", "900.00", data="2025-03-10T12:00:00Z", categoria_id=mercado)  # segunda
    lancar(client, casa, "Mercado", "400.00", data="2025-04-14T12:00:00Z", categoria_id=mercado)  # segunda
    lancar(client, casa, "Cinema", "100.00", data="2025-05-03T12:00:00Z", categoria_id=lazer)
    lancar(client, casa, "Avulso", "50.00", data="2025-05-04T12:00:00Z")

    dados = retro(client, 2025, [casa])

    assert dados["completo"] is True and dados["lancamentos"] == 5
    assert (Decimal(dados["entradas"]), Decimal(dados["saidas"]), Decimal(dados["resultado"])) == (5000, 1450, 3550)
    assert Decimal(dados["poupanca"]) == Decimal("0.71")
    assert Decimal(dados["resultado_ano_anterior"]) == 900
    # Os meses contam do primeiro com lançamento (março): os vazios depois dele são "leves".
    assert dados["mes_mais_caro"] == {"mes": 3, "valor": "900.00"}
    assert dados["mes_mais_leve"]["mes"] == 6 and Decimal(dados["mes_mais_leve"]["valor"]) == 0
    nomes = [c["nome"] for c in dados["categorias"]]
    assert nomes == ["Mercado", "Lazer"], "sem categoria não entra no ranking"
    assert Decimal(dados["categorias"][0]["parte"]) == Decimal("0.8966")
    assert dados["cresceu"]["nome"] == "Mercado" and Decimal(dados["cresceu"]["ano_anterior"]) == 300
    assert dados["caiu"]["nome"] == "Lazer" and Decimal(dados["caiu"]["total"]) == 100
    assert dados["maior_saida"]["descricao"] == "Mercado" and dados["maior_saida"]["data"] == "2025-03-10"
    assert dados["maior_entrada"]["descricao"] == "Salário"
    # De 05/03 a 31/12: 302 dias, 4 com gasto.
    assert (dados["dias_considerados"], dados["dias_sem_gastar"]) == (302, 298)
    assert dados["dia_da_semana"] == 0
    assert dados["categorizadas_por_voce"] == 0, "categorizou em 2026, não em 2025"
    assert dados["plano"] is None and dados["metas_concluidas"] == []


def test_ano_corrente_vai_ate_hoje(session, client, casa, categorias, usuario_confirmado):
    lancar(client, casa, "Mercado", "100.00", data="2026-01-10T12:00:00Z")
    lancar(client, casa, "Mercado", "500.00", data="2026-02-10T12:00:00Z")
    lancar(client, casa, "Futuro", "999.00", data="2026-03-20T12:00:00Z")

    dados = ServiceRetrospectiva(session).do_ano(
        usuario_confirmado.id, 2026, [UUID(casa["id"])], hoje=date(2026, 3, 15)
    )

    assert dados.completo is False and dados.lancamentos == 2
    assert dados.mes_mais_caro.mes == 2
    # Março ainda corre: o "mais leve" é entre os meses fechados.
    assert dados.mes_mais_leve.mes == 1
    assert dados.dias_considerados == 65 and dados.resultado_ano_anterior is None


def test_plano_metas_e_categorizacao(session, client, casa, categorias, usuario_confirmado):
    mercado, lazer = categorias["Mercado"], categorias["Lazer"]
    client.put(f"/contas/{casa['id']}/plano/{mercado['id']}?ano=2026", json={"valor": "1000.00"})
    client.put(f"/contas/{casa['id']}/plano/{lazer['id']}?ano=2026", json={"valor": "100.00"})
    lancar(client, casa, "Mercado", "700.00", data="2026-03-10T12:00:00Z", categoria_id=mercado["id"])
    lancar(client, casa, "Show", "300.00", data="2026-04-10T12:00:00Z", categoria_id=lazer["id"])
    casa_id = UUID(casa["id"])
    membro = session.scalar(select(Membros.id).where(Membros.conta == casa_id))
    feito = Projeto(conta_id=casa_id, nome="Geladeira", situacao=PROJETO_CONCLUIDO, criado_por=membro,
                    data_conclusao=datetime(2026, 6, 1, tzinfo=timezone.utc))
    antigo = Projeto(conta_id=casa_id, nome="Sofá", situacao=PROJETO_CONCLUIDO, criado_por=membro,
                     data_conclusao=datetime(2025, 6, 1, tzinfo=timezone.utc))
    session.add_all([feito, antigo])
    session.flush()
    session.add(Reserva(projeto_id=feito.id, valor=Decimal("250"), feita_por=usuario_confirmado.id,
                        feita_em=datetime(2026, 5, 1, tzinfo=timezone.utc)))
    session.commit()

    dados = ServiceRetrospectiva(session).do_ano(
        usuario_confirmado.id, 2026, [casa_id], hoje=date(2027, 1, 2)
    )

    assert dados.plano.planejadas == 2 and dados.plano.dentro == 1
    assert dados.plano.estouradas == ["Lazer"] and dados.plano.folga == 300
    assert dados.metas_concluidas == ["Geladeira"] and dados.reservado_no_ano == 250
    assert dados.categorizadas_por_voce == 2


def test_conta_dos_outros_nao_entra(client, casa, novo_usuario, navegador_de):
    bia = novo_usuario("bia@gefi.dev", nome="Bia")
    dela = navegador_de(bia.email).post("/contas/", json={"nome": "Da Bia"}).json()

    resposta = client.get("/painel/retrospectiva", params={"ano": 2025, "contas": [dela["id"]]})

    assert resposta.status_code == 404


def test_sem_lancamentos(client, casa):
    dados = retro(client, 2025, [casa])

    assert dados["lancamentos"] == 0 and dados["mes_mais_caro"] is None
    assert dados["poupanca"] is None and dados["categorias"] == []
