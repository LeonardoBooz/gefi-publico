"""Fixtures dos testes.

Os testes rodam contra um banco separado (gefi_test), criado na hora se não
existir. O banco de desenvolvimento nunca é tocado.

A troca de banco acontece ANTES de importar `src`: o `load_dotenv` não
sobrescreve variável já presente no ambiente, então basta definir aqui.
"""

import os
from uuid import UUID

os.environ["POSTGRES_DB"] = os.getenv("POSTGRES_DB_TESTE", "gefi_test")

# Sem TLS no TestClient: com `Secure`, o cookie de sessão nem seria guardado
# pelo cliente, e nada autenticaria. Desligar aqui também tira o prefixo
# `__Host-` do nome, que o navegador recusaria sem `Secure`.
os.environ.setdefault("COOKIE_SECURE", "0")

# O limitador é ligado só nos testes que o medem (fixture `com_limites`).
# Fora deles atrapalharia: vários testes fazem dezenas de logins seguidos.
os.environ.setdefault("LIMITES_HABILITADOS", "0")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, delete, text, update  # noqa: E402

from src.config import (  # noqa: E402
    COOKIE_CSRF,
    POSTGRES_HOST,
    POSTGRES_PASSWORD,
    POSTGRES_PORT,
    POSTGRES_USER,
)
from src.main import app  # noqa: E402
from src.orm.engine import SessionLocal, criar_tabelas, engine  # noqa: E402
from src.service import apelidos  # noqa: E402
from src.orm.models import (  # noqa: E402
    ArquivoImportado,
    ChaveApi,
    Entidade,
    EnvioApi,
    MembroEntidade,
    VinculoConta,
    Categoria,
    Conta,
    Contribuicao,
    Conversa,
    Convite,
    Decisao,
    IdentidadeExterna,
    InsightDispensado,
    LimiteTaxa,
    Membros,
    Anexo,
    Apoio,
    Deposito,
    Mensagem,
    MovimentoDeposito,
    OpcaoDecisao,
    PagamentoContribuicao,
    Projeto,
    RegraDecisao,
    Reserva,
    Sessao,
    TokenEmail,
    Transacao,
    TransacaoFinanceira,
    TransaoConta,
    Usuario,
    Voto,
)

SENHA = "senhaforte123"
CABECALHO_CSRF = "X-CSRF-Token"

# Ordem de limpeza: filhos antes dos pais, por causa das chaves estrangeiras.
TABELAS = [
    # Empresas, vínculos e a API delas: só apontam para fora, saem primeiro.
    EnvioApi,
    ChaveApi,
    VinculoConta,
    MembroEntidade,
    Entidade,
    # Anexos, apoios e conversas com o Gefi apontam usuário e conta: saem primeiro.
    Anexo,
    Apoio,
    # Movimento aponta lançamento e depósito; depósito aponta conta.
    MovimentoDeposito,
    Deposito,
    Mensagem,
    Conversa,
    InsightDispensado,
    Voto,
    # Aponta projeto e decisão: sai antes dos dois.
    Reserva,
    OpcaoDecisao,
    Decisao,
    Projeto,
    # O pagamento aponta a entrada que gerou: sai antes de TRANSACAO.
    PagamentoContribuicao,
    Contribuicao,
    TransaoConta,
    TransacaoFinanceira,
    Transacao,
    # Depois de TRANSACAO, que aponta para ela; antes de CONTA, de quem
    # as categorias próprias dependem.
    Categoria,
    # Aponta para CONTA e USUARIO.
    ArquivoImportado,
    Membros,
    # Aponta para CONTA e USUARIO: sai antes das duas.
    Convite,
    # RegraDecisao antes de Conta: a regra aponta para a conta dona dela.
    RegraDecisao,
    Conta,
    TokenEmail,
    IdentidadeExterna,
    Sessao,
    Usuario,
    # Sem chave estrangeira, mas precisa zerar entre testes: senão o
    # contador de um teste conta como tentativa do seguinte.
    LimiteTaxa,
]


def _garantir_banco_de_teste() -> None:
    admin = create_engine(
        f"postgresql+psycopg://{POSTGRES_USER}:{POSTGRES_PASSWORD}"
        f"@{POSTGRES_HOST}:{POSTGRES_PORT}/postgres",
        isolation_level="AUTOCOMMIT",
    )
    nome = os.environ["POSTGRES_DB"]
    with admin.connect() as conexao:
        existe = conexao.execute(
            text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": nome}
        ).scalar()
        if not existe:
            conexao.execute(text(f'CREATE DATABASE "{nome}"'))
    admin.dispose()


@pytest.fixture(scope="session", autouse=True)
def banco():
    """Recria o schema do zero a cada sessão de testes.

    `DROP SCHEMA` em vez de `drop_all()`: não depende de os models baterem
    com o que está no banco, então uma mudança de schema não deixa o banco
    de teste num estado que o próprio drop_all não consegue desfazer.
    """
    _garantir_banco_de_teste()
    with engine.begin() as conexao:
        conexao.execute(text("DROP SCHEMA public CASCADE"))
        conexao.execute(text("CREATE SCHEMA public"))
    criar_tabelas()
    yield
    engine.dispose()


@pytest.fixture(autouse=True)
def notificacoes_na_mesma_thread(monkeypatch):
    """E-mail e push das notificações saem na hora, para os testes conferirem;
    e o push fica desligado, salvo onde o teste liga."""
    from src import config

    monkeypatch.setattr(config, "NOTIFICACOES_EM_SEGUNDO_PLANO", False)
    monkeypatch.setattr(config, "VAPID_PUBLICA", "")
    monkeypatch.setattr(config, "VAPID_PRIVADA", "")


@pytest.fixture(autouse=True)
def limpar_tabelas():
    """Cada teste começa com o banco vazio."""
    sessao = SessionLocal()
    # Dois ciclos de chave estrangeira precisam ser soltos antes: decisão
    # aponta a opção vencedora que aponta a decisão, e conta aponta a regra
    # que aponta a conta. Sem isso nenhum dos lados pode ser apagado.
    sessao.execute(update(Decisao).values(opcao_vencedora_id=None))
    sessao.execute(update(Conta).values(regras_decisao_id=None))
    for tabela in TABELAS:
        sessao.execute(delete(tabela))
    sessao.commit()
    sessao.close()
    yield


@pytest.fixture
def session():
    sessao = SessionLocal()
    yield sessao
    sessao.close()


class Navegador(TestClient):
    """TestClient que devolve o token CSRF como um navegador devolveria.

    O cookie de sessão o httpx já reenvia sozinho; o que um navegador com
    a nossa página faria além disso é ler o cookie de CSRF e copiá-lo para
    o cabeçalho. Sem isto, todo teste de regra de negócio viraria teste de
    CSRF. Quem está medindo o CSRF usa a fixture `crua`.
    """

    def request(self, method, url, **kwargs):
        csrf = self.cookies.get(COOKIE_CSRF)
        if csrf:
            cabecalhos = dict(kwargs.pop("headers", None) or {})
            cabecalhos.setdefault(CABECALHO_CSRF, csrf)
            kwargs["headers"] = cabecalhos
        return super().request(method, url, **kwargs)


@pytest.fixture
def client():
    """TestClient sem `with`: não dispara o lifespan, então não roda o seed
    nem a tarefa de expurgo em segundo plano."""
    return Navegador(app)


@pytest.fixture
def crua():
    """Cliente sem automação nenhuma, para os testes de sessão e CSRF."""
    return TestClient(app)


@pytest.fixture
def usuario_confirmado(session):
    """Usuário pronto para logar: e-mail já confirmado, senha conhecida."""
    from src.security import hash_senha

    usuario = Usuario(
        nome="Ana",
        ultimo_nome="Souza",
        email="ana@gefi.dev",
        apelido=apelidos.sugerir(session, "ana@gefi.dev", "Ana"),
        senha=hash_senha(SENHA),
        email_verificado=True,
    )
    session.add(usuario)
    session.commit()
    session.refresh(usuario)
    return usuario


def entrar(cliente, email: str, senha: str = SENHA) -> dict[str, str]:
    """Faz login e devolve o cabeçalho CSRF daquele cliente.

    O cookie de sessão fica no cofre do próprio cliente e viaja sozinho,
    como no navegador. O que sobra para o teste carregar à mão é só o
    X-CSRF-Token, exigido nos métodos que mudam estado.
    """
    resposta = cliente.post("/auth/login", json={"email": email, "senha": senha})
    assert resposta.status_code == 200, resposta.text
    return {CABECALHO_CSRF: cliente.cookies[COOKIE_CSRF]}


@pytest.fixture
def autenticado(client, usuario_confirmado):
    """Cliente com sessão aberta; devolve o cabeçalho CSRF."""
    return entrar(client, usuario_confirmado.email)


@pytest.fixture
def navegador_de():
    """Fábrica de 'outro dispositivo', já logado como o usuário pedido.

    Cada sessão precisa do seu próprio cofre de cookies — no mesmo cliente,
    o segundo login simplesmente substituiria o cookie do primeiro, que é o
    que um navegador de verdade também faria.
    """

    def fabricar(email: str, senha: str = SENHA) -> Navegador:
        cliente = Navegador(app)
        entrar(cliente, email, senha)
        return cliente

    return fabricar


@pytest.fixture
def por_dentro(session):
    """Põe alguém numa conta direto no banco, sem passar pelo convite.

    ARRANJO de teste, e só. Não existe mais endpoint que adicione membro
    sem consentimento — o caminho de produção é convidar e aceitar, e quem
    cobre esse caminho é `test_convites.py`. Nos outros testes o assunto é
    outro, e montar o cenário via convite + aceite exigiria um segundo
    cliente logado em cada um deles só para dizer "sim".
    """

    def fabricar(conta_id, usuario_id, **papeis):
        vinculo = Membros(
            conta=UUID(str(conta_id)),
            membro=UUID(str(usuario_id)),
            **papeis,
        )
        session.add(vinculo)
        session.commit()
        session.refresh(vinculo)
        return vinculo

    return fabricar


@pytest.fixture
def novo_usuario(session):
    """Cria um usuário confirmado qualquer, pronto para logar."""
    from src.security import hash_senha

    def fabricar(email: str, nome: str = "Fulano", **campos) -> Usuario:
        campos.setdefault("apelido", apelidos.sugerir(session, email, nome))
        usuario = Usuario(
            nome=nome,
            ultimo_nome="Silva",
            email=email,
            senha=hash_senha(SENHA),
            email_verificado=True,
            **campos,
        )
        session.add(usuario)
        session.commit()
        session.refresh(usuario)
        return usuario

    return fabricar


@pytest.fixture
def com_limites(monkeypatch):
    """Liga o limitador só para o teste que o está medindo."""
    monkeypatch.setattr("src.service.limites.LIMITES_HABILITADOS", True)
