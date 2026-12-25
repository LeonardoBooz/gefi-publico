"""Decisões: proposta, voto por preferência e os eixos da regra."""

from datetime import timedelta

import pytest
from sqlalchemy import select

from src.main import app
from src.orm.models import agora
from src.security import hash_senha

from tests.conftest import SENHA, Navegador, entrar

FUTURO = "2027-01-01T00:00:00Z"


@pytest.fixture
def conta(client, autenticado):
    conta = client.post(
        "/contas/", json={"nome": "Conta Casa"}, headers=autenticado
    ).json()
    client.post(
        "/transacoes/",
        json={
            "descricao": "Aporte",
            "conta_id": conta["id"],
            "data_efetivacao": "2026-09-01T10:00:00Z",
            "valor": "1000.00",
            "credito": True,
        },
        headers=autenticado,
    )
    return conta


def so_administradores_votam(client, conta):
    """Põe no caixa uma regra em que só administrador vota.

    O papel de decisor deixou de existir: quem fica sem voto agora é quem
    não é administrador, numa regra "administradores decidem".
    """
    regra = client.post(
        f"/contas/{conta['id']}/regras",
        json={
            "descricao": "Só administradores",
            "quem_vota": "administradores",
            "metodo_apuracao": "borda",
            "tipo": "maioria_simples",
        },
    ).json()
    resposta = client.put(f"/contas/{conta['id']}", json={"regras_decisao_id": regra["id"]})
    assert resposta.status_code == 200, resposta.text


def novo_membro(client, session, autenticado, conta, email, papel="membro"):
    """Cria o membro e devolve o dispositivo dele, já logado.

    Um cliente por pessoa: a sessão vive num cookie, então dois logins no
    mesmo cliente derrubariam um ao outro.
    """
    from src.orm.models import Usuario

    usuario = Usuario(
        nome="Fulano",
        ultimo_nome="Silva",
        email=email,
        apelido=email.split("@")[0].replace("+", "."),
        senha=hash_senha(SENHA),
        email_verificado=True,
    )
    session.add(usuario)
    session.commit()
    session.refresh(usuario)

    # Direto no banco: o caminho de produção é o convite, coberto em
    # test_convites.py. Aqui o assunto é a votação.
    from src.orm.models import Membros
    from uuid import UUID

    session.add(
        Membros(
            conta=UUID(str(conta["id"])),
            membro=usuario.id,
            papel=papel,
        )
    )
    session.commit()

    votante = Navegador(app)
    entrar(votante, email)
    return votante


def propor(client, cabecalho, conta_id, opcoes, **extra):
    corpo = {
        "titulo": "O que compramos?",
        "data_limite": FUTURO,
        "opcoes": opcoes,
        **extra,
    }
    return client.post(
        f"/contas/{conta_id}/decisoes", json=corpo, headers=cabecalho
    )


TRES_OPCOES = [
    {"titulo": "cafeteira"},
    {"titulo": "teclado"},
    {"titulo": "brinde"},
]


def test_propor_cria_decisao_aberta_com_opcoes(client, autenticado, conta):
    resposta = propor(client, autenticado, conta["id"], TRES_OPCOES)

    assert resposta.status_code == 201
    corpo = resposta.json()
    assert corpo["situacao"] == "aberta"
    assert len(corpo["opcoes"]) == 3


def test_decisao_exige_pelo_menos_duas_opcoes(client, autenticado, conta):
    resposta = propor(client, autenticado, conta["id"], [{"titulo": "unica"}])

    assert resposta.status_code == 422


def test_opcoes_com_titulo_repetido_sao_recusadas(client, autenticado, conta):
    resposta = propor(
        client, autenticado, conta["id"], [{"titulo": "x"}, {"titulo": "X"}]
    )

    assert resposta.status_code == 422


def test_prazo_no_passado_e_recusado(client, autenticado, conta):
    resposta = propor(
        client,
        autenticado,
        conta["id"],
        TRES_OPCOES,
        data_limite="2020-01-01T00:00:00Z",
    )

    assert resposta.status_code == 422


def test_voto_registra_ordem_de_preferencia(client, autenticado, conta):
    decisao = propor(client, autenticado, conta["id"], TRES_OPCOES).json()
    ids = [o["id"] for o in decisao["opcoes"]]

    resposta = client.post(
        f"/decisoes/{decisao['id']}/votos",
        json={"preferencias": ids[:2]},
        headers=autenticado,
    )

    assert resposta.status_code == 200
    assert resposta.json()[0]["preferencias"] == ids[:2]


def test_votar_de_novo_substitui_o_voto(client, autenticado, conta):
    decisao = propor(client, autenticado, conta["id"], TRES_OPCOES).json()
    ids = [o["id"] for o in decisao["opcoes"]]
    client.post(
        f"/decisoes/{decisao['id']}/votos",
        json={"preferencias": [ids[0]]},
        headers=autenticado,
    )

    client.post(
        f"/decisoes/{decisao['id']}/votos",
        json={"preferencias": [ids[1]]},
        headers=autenticado,
    )

    votos = client.get(f"/decisoes/{decisao['id']}/votos", headers=autenticado).json()
    assert len(votos) == 1
    assert votos[0]["preferencias"] == [ids[1]]


def test_opcao_repetida_no_voto_e_recusada(client, autenticado, conta):
    decisao = propor(client, autenticado, conta["id"], TRES_OPCOES).json()
    ids = [o["id"] for o in decisao["opcoes"]]

    resposta = client.post(
        f"/decisoes/{decisao['id']}/votos",
        json={"preferencias": [ids[0], ids[0]]},
        headers=autenticado,
    )

    assert resposta.status_code == 422


def test_sem_voto_pela_regra_nao_vota(client, session, autenticado, conta):
    so_administradores_votam(client, conta)
    observador = novo_membro(client, session, autenticado, conta, "obs@gefi.dev")
    decisao = propor(client, autenticado, conta["id"], TRES_OPCOES).json()

    resposta = observador.post(
        f"/decisoes/{decisao['id']}/votos",
        json={"preferencias": [decisao["opcoes"][0]["id"]]},
    )

    assert resposta.status_code == 403


def test_apuracao_usa_borda_por_padrao(client, session, autenticado, conta):
    outro = novo_membro(client, session, autenticado, conta, "outro@gefi.dev")
    decisao = propor(client, autenticado, conta["id"], TRES_OPCOES).json()
    ids = [o["id"] for o in decisao["opcoes"]]

    client.post(
        f"/decisoes/{decisao['id']}/votos",
        json={"preferencias": [ids[0], ids[1]]},
        headers=autenticado,
    )
    outro.post(
        f"/decisoes/{decisao['id']}/votos",
        json={"preferencias": [ids[1], ids[0]]},
    )

    resultado = client.post(
        f"/decisoes/{decisao['id']}/apurar", headers=autenticado
    ).json()

    assert resultado["metodo"] == "borda"
    assert resultado["votantes"] == 2
    assert resultado["elegiveis"] == 2


def test_maioria_simples_bloqueia_sem_quorum(client, session, autenticado, conta):
    """Dois elegíveis, um vota: metade não é maioria."""
    novo_membro(client, session, autenticado, conta, "outro@gefi.dev")
    decisao = propor(client, autenticado, conta["id"], TRES_OPCOES).json()
    client.post(
        f"/decisoes/{decisao['id']}/votos",
        json={"preferencias": [decisao["opcoes"][0]["id"]]},
        headers=autenticado,
    )

    resultado = client.post(
        f"/decisoes/{decisao['id']}/apurar", headers=autenticado
    ).json()

    assert "maioria" in resultado["observacao"]
    atual = client.get(f"/decisoes/{decisao['id']}", headers=autenticado).json()
    assert atual["situacao"] == "aberta"


def test_apuracao_aprovada_fecha_a_decisao(client, autenticado, conta):
    decisao = propor(client, autenticado, conta["id"], TRES_OPCOES).json()
    escolhida = decisao["opcoes"][0]["id"]
    client.post(
        f"/decisoes/{decisao['id']}/votos",
        json={"preferencias": [escolhida]},
        headers=autenticado,
    )

    resultado = client.post(
        f"/decisoes/{decisao['id']}/apurar", headers=autenticado
    ).json()

    assert resultado["observacao"] == "aprovada"
    assert resultado["vencedora"] == escolhida
    atual = client.get(f"/decisoes/{decisao['id']}", headers=autenticado).json()
    assert atual["situacao"] == "aprovada"
    assert atual["opcao_vencedora_id"] == escolhida


def test_nao_vota_depois_do_prazo(client, session, autenticado, conta):
    from src.orm.models import Decisao

    decisao = propor(client, autenticado, conta["id"], TRES_OPCOES).json()
    alvo = session.scalars(
        select(Decisao).where(Decisao.id == decisao["id"])
    ).one()
    alvo.data_limite = agora() - timedelta(minutes=1)
    session.commit()

    resposta = client.post(
        f"/decisoes/{decisao['id']}/votos",
        json={"preferencias": [decisao["opcoes"][0]["id"]]},
        headers=autenticado,
    )

    assert resposta.status_code == 409


def test_prazo_vencido_sem_quorum_rejeita(client, session, autenticado, conta):
    """Política padrão: silêncio conta como não."""
    from src.orm.models import Decisao

    novo_membro(client, session, autenticado, conta, "ausente@gefi.dev")
    decisao = propor(client, autenticado, conta["id"], TRES_OPCOES).json()
    client.post(
        f"/decisoes/{decisao['id']}/votos",
        json={"preferencias": [decisao["opcoes"][0]["id"]]},
        headers=autenticado,
    )
    alvo = session.scalars(
        select(Decisao).where(Decisao.id == decisao["id"])
    ).one()
    alvo.data_limite = agora() - timedelta(minutes=1)
    session.commit()

    resultado = client.post(
        f"/decisoes/{decisao['id']}/apurar", headers=autenticado
    ).json()

    assert "rejeitada no prazo" in resultado["observacao"]
    atual = client.get(f"/decisoes/{decisao['id']}", headers=autenticado).json()
    assert atual["situacao"] == "rejeitada"


def test_opcao_de_outra_decisao_e_recusada(client, autenticado, conta):
    uma = propor(client, autenticado, conta["id"], TRES_OPCOES).json()
    outra = propor(client, autenticado, conta["id"], TRES_OPCOES).json()

    resposta = client.post(
        f"/decisoes/{uma['id']}/votos",
        json={"preferencias": [outra["opcoes"][0]["id"]]},
        headers=autenticado,
    )

    assert resposta.status_code == 404


def test_opcao_acima_do_livre_nao_abre_votacao(client, autenticado, conta):
    projeto = client.post(
        f"/contas/{conta['id']}/projetos",
        json={"nome": "Carro"},
        headers=autenticado,
    ).json()

    resposta = propor(
        client,
        autenticado,
        conta["id"],
        [
            {"titulo": "carro", "projeto_id": projeto["id"], "valor": "5000.00"},
            {"titulo": "nada"},
        ],
    )

    assert resposta.status_code == 409
    assert "livre" in resposta.json()["detail"]


# --- quem abre a pauta -----------------------------------------------------


def test_membro_sem_direito_a_voto_nao_propoe(
    client, session, autenticado, conta
):
    """Abrir uma votação é governança, não uso da conta.

    Sem esta trava, o membro sem direito a voto criava a pauta que os
    outros eram obrigados a decidir — e depois levava "você não tem
    direito a voto nesta decisão" na própria decisão que abriu.
    """
    so_administradores_votam(client, conta)
    sem_voto = novo_membro(client, session, autenticado, conta, "semvoto@gefi.dev")

    resposta = propor(
        client, {}, conta["id"], [{"titulo": "a"}, {"titulo": "b"}]
    )
    assert resposta.status_code == 201, "o dono continua propondo"

    dele = propor(
        sem_voto, {}, conta["id"], [{"titulo": "x"}, {"titulo": "y"}]
    )
    assert dele.status_code == 403
    assert "voto" in dele.json()["detail"].lower()


def test_membro_com_voto_propoe(client, session, autenticado, conta):
    """Na regra padrão todos votam, então o membro comum também propõe."""
    votante = novo_membro(client, session, autenticado, conta, "votante@gefi.dev")

    resposta = propor(
        votante, {}, conta["id"], [{"titulo": "a"}, {"titulo": "b"}]
    )

    assert resposta.status_code == 201


# --- o ciclo que a interface destravou ------------------------------------


def test_opcao_vencedora_reserva_o_valor_na_conta(client, autenticado, conta):
    """Decisão → aprovação → reserva, de ponta a ponta.

    É o circuito que ficava aberto: a tela não mandava `projeto_id` nem
    `valor` nas opções, então `reservado` era sempre zero e a barra de
    progresso do projeto nunca saía do lugar.
    """
    projeto = client.post(
        f"/contas/{conta['id']}/projetos",
        json={"nome": "Geladeira", "valor_alvo": "800.00"},
        headers=autenticado,
    ).json()

    antes = client.get(f"/contas/{conta['id']}", headers=autenticado).json()
    assert float(antes["reservado"]) == 0

    decisao = propor(
        client,
        autenticado,
        conta["id"],
        [
            {
                "titulo": "Reservar para a geladeira",
                "projeto_id": projeto["id"],
                "valor": "500.00",
            },
            {"titulo": "Deixar para depois"},
        ],
    ).json()

    # O nome do projeto acompanha a opção, para a tela não ter de traduzir
    # o uuid sozinha.
    reservar = decisao["opcoes"][0]
    assert reservar["projeto_nome"] == "Geladeira"

    client.post(
        f"/decisoes/{decisao['id']}/votos",
        json={"preferencias": [reservar["id"]]},
        headers=autenticado,
    )
    client.post(f"/decisoes/{decisao['id']}/apurar", headers=autenticado)

    depois = client.get(f"/contas/{conta['id']}", headers=autenticado).json()
    assert float(depois["reservado"]) == 500.0
    assert float(depois["livre"]) == float(depois["saldo"]) - 500.0

    # E o projeto sabe quanto já tem guardado.
    atualizado = client.get(f"/projetos/{projeto['id']}", headers=autenticado).json()
    assert float(atualizado["reservado"]) == 500.0


def test_opcao_avulsa_nao_traz_nome_de_projeto(client, autenticado, conta):
    decisao = propor(
        client, autenticado, conta["id"], [{"titulo": "A"}, {"titulo": "B"}]
    ).json()

    assert all(o["projeto_nome"] is None for o in decisao["opcoes"])


def _aprovar(client, cabecalho, decisao, indice):
    opcao = decisao["opcoes"][indice]
    client.post(
        f"/decisoes/{decisao['id']}/votos",
        json={"preferencias": [opcao["id"]]},
        headers=cabecalho,
    )
    return client.post(f"/decisoes/{decisao['id']}/apurar", headers=cabecalho)


def test_opcao_vencedora_cria_projeto_e_reserva(client, autenticado, conta):
    decisao = propor(
        client,
        autenticado,
        conta["id"],
        [
            {"titulo": "Sofá novo", "cria_projeto": True, "valor": "300.00", "projeto_alvo": "2500.00"},
            {"titulo": "Nada por enquanto"},
        ],
    ).json()
    assert decisao["opcoes"][0]["cria_projeto"] is True
    assert decisao["opcoes"][0]["projeto_nome"] is None

    assert _aprovar(client, autenticado, decisao, 0).status_code == 200

    projetos = client.get(f"/contas/{conta['id']}/projetos", headers=autenticado).json()
    assert len(projetos) == 1
    sofa = projetos[0]
    assert sofa["nome"] == "Sofá novo"
    assert float(sofa["valor_alvo"]) == 2500.0
    assert float(sofa["reservado"]) == 300.0
    final = client.get(f"/decisoes/{decisao['id']}", headers=autenticado).json()
    # Pelo título: a ordem das opções não é garantida entre respostas.
    (sofa_opcao,) = [o for o in final["opcoes"] if o["titulo"] == "Sofá novo"]
    assert sofa_opcao["projeto_nome"] == "Sofá novo"


def test_opcao_que_cria_projeto_e_perde_nao_cria_nada(client, autenticado, conta):
    decisao = propor(
        client,
        autenticado,
        conta["id"],
        [{"titulo": "Sofá novo", "cria_projeto": True}, {"titulo": "Nada"}],
    ).json()

    _aprovar(client, autenticado, decisao, 1)

    assert client.get(f"/contas/{conta['id']}/projetos", headers=autenticado).json() == []


def test_cria_projeto_sem_valor_so_cria(client, autenticado, conta):
    decisao = propor(
        client,
        autenticado,
        conta["id"],
        [{"titulo": "Viagem de fim de ano", "cria_projeto": True}, {"titulo": "Nada"}],
    ).json()

    _aprovar(client, autenticado, decisao, 0)

    (projeto,) = client.get(f"/contas/{conta['id']}/projetos", headers=autenticado).json()
    assert float(projeto["reservado"]) == 0


@pytest.mark.parametrize(
    "opcao",
    [
        {"titulo": "Sofá", "cria_projeto": True, "projeto_id": "00000000-0000-0000-0000-000000000000"},
        {"titulo": "Sofá", "projeto_alvo": "100.00"},
        {"titulo": "x" * 60, "cria_projeto": True},
    ],
)
def test_opcao_que_cria_projeto_mal_formada(client, autenticado, conta, opcao):
    resposta = propor(client, autenticado, conta["id"], [opcao, {"titulo": "Nada"}])

    assert resposta.status_code == 422
