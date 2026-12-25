from datetime import date, datetime, timezone
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, ForeignKey, Index, LargeBinary, Numeric, String, Text, UniqueConstraint, event, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.orm.engine import Base
from src.texto import dobrar


def agora() -> datetime:
    return datetime.now(timezone.utc)


# Para que serve um token enviado por e-mail.
FINALIDADE_CONFIRMACAO = "confirmacao"
FINALIDADE_REDEFINICAO = "redefinicao"
# Prova de que a pessoa tem o e-mail corporativo que quer vincular.
FINALIDADE_VINCULO = "vinculo"


class Usuario(Base):
    __tablename__ = "USUARIO"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    nome: Mapped[str] = mapped_column(String(50))
    meio_nome: Mapped[str | None] = mapped_column(String(100))
    # Opcional: o Google nem sempre devolve `family_name`.
    ultimo_nome: Mapped[str | None] = mapped_column(String(50))
    # Identificador PÚBLICO. É por ele que alguém é encontrado para entrar
    # numa conta, para que o e-mail não precise circular (ver
    # src/service/apelidos.py). Único, e por isso indexado.
    apelido: Mapped[str] = mapped_column(String(20), unique=True, index=True)
    # Nome do arquivo em FOTOS_DIRETORIO, não a imagem. Guardar o blob aqui
    # inflaria toda consulta de usuário — e são consultas que rodam em cada
    # requisição autenticada.
    foto: Mapped[str | None] = mapped_column(String(64), default=None)
    email: Mapped[str] = mapped_column(String(320), unique=True)
    # Nulo para quem entrou só pelo Google: essa conta não tem senha local.
    senha: Mapped[str | None] = mapped_column(String(1000))
    # Confirmação é nossa, sempre — nem a claim do Google substitui.
    email_verificado: Mapped[bool] = mapped_column(default=False)
    data_inscricao: Mapped[datetime] = mapped_column(default=agora)
    conta_ativa: Mapped[bool] = mapped_column(default=True)
    conta_excluida: Mapped[bool] = mapped_column(default=False)
    # Aparece na busca por aproximação (GET /usuarios/procurar). Desligado,
    # a pessoa só é achada por quem já sabe o apelido exato ou o e-mail.
    pesquisavel: Mapped[bool] = mapped_column(default=True)
    # Apelido e nome numa forma só, sem acento e minúscula, para a busca
    # por aproximação. Derivado: preenchido sozinho ao gravar (ver
    # `_indexar_busca` no fim deste arquivo), nunca escrito à mão.
    busca: Mapped[str] = mapped_column(String(260), default="")
    # Força bruta, em dois estágios. O contador zera a cada acerto.
    #
    # `bloqueado_ate` é a trava TEMPORÁRIA: dobra a cada novo erro e se
    # solta sozinha. É ela que segura o atacante no dia a dia.
    #
    # `bloqueado_em` é a trava PERMANENTE, só depois de muita insistência,
    # e só a redefinição confirmada por e-mail destrava. Cara de propósito:
    # bloqueio permanente barato vira negação de serviço contra quem só
    # precisa saber o seu endereço de e-mail.
    tentativas_falhas: Mapped[int] = mapped_column(default=0)
    # Canais das notificações (src/service/notificacoes.py). O sino no app
    # sempre recebe; estes dizem se vai também por e-mail e para os aparelhos.
    notificar_email: Mapped[bool] = mapped_column(default=True, server_default=text("true"))
    notificar_dispositivo: Mapped[bool] = mapped_column(default=True, server_default=text("true"))
    bloqueado_ate: Mapped[datetime | None] = mapped_column(default=None)
    bloqueado_em: Mapped[datetime | None] = mapped_column(default=None)
    # Pessoa de um EXEMPLO interativo da página inicial (ver src/exemplos):
    # nasce com tudo pronto, não recebe e-mail, não é achada na busca e é
    # apagada, com os caixas do exemplo, quando este prazo passa.
    exemplo_expira_em: Mapped[datetime | None] = mapped_column(default=None, index=True)
    # Quando a pessoa ligou as respostas por IA (ver src/inteligencia/ia.py).
    # Nulo = desligado: nada dela vai para o provedor de IA.
    ia_consentida_em: Mapped[datetime | None] = mapped_column(default=None)
    # Reconhecimento de quem apoia o Gefi (ver src/apoio/). O selo é o nível
    # que os OUTROS veem: nulo se a pessoa não apoiou ou preferiu não
    # aparecer. Guardado aqui para a lista de membros não somar apoios.
    apoio_visivel: Mapped[bool] = mapped_column(default=True, server_default="true")
    apoio_selo: Mapped[str | None] = mapped_column(String(20), default=None)
    # Quem trouxe esta pessoa para o Gefi, pelo link de convite (ver
    # src/service/indicacoes.py). Só conta depois do e-mail confirmado.
    convidado_por: Mapped[UUID | None] = mapped_column(
        ForeignKey("USUARIO.id", ondelete="SET NULL"), index=True, default=None
    )
    # Aparecer (nome, apelido e quantos trouxe) no ranking de quem mais
    # trouxe gente. Desligado por padrão: o Gefi não expõe a base.
    ranking_convites: Mapped[bool] = mapped_column(default=False, server_default="false")
    # Resumo (sha256) do segredo do endereço da agenda (.ics) que o Google
    # Agenda assina. Nulo = sem agenda. O segredo em si só aparece uma vez.
    agenda_hash: Mapped[str | None] = mapped_column(String(64), unique=True, default=None)

    membros: Mapped[list["Membros"]] = relationship(back_populates="usuario")
    identidades: Mapped[list["IdentidadeExterna"]] = relationship(
        back_populates="usuario", cascade="all, delete-orphan"
    )

    @property
    def tem_senha(self) -> bool:
        return self.senha is not None

    @property
    def em_exemplo(self) -> bool:
        return self.exemplo_expira_em is not None

    @property
    def administra_plataforma(self) -> bool:
        """Se lê a área de administração (ver config.ADMINS_PLATAFORMA)."""
        from src import config

        return self.email.lower() in config.ADMINS_PLATAFORMA

    @property
    def foto_url(self) -> str | None:
        """Endereço pelo qual a foto é servida, ou nulo se não há foto.

        Derivado aqui, e não no schema, porque tanto UsuarioRead quanto
        UsuarioPublico precisam dele — e porque aponta para o endpoint, que
        confere o acesso, e não para o arquivo no disco.
        """
        return f"/usuarios/{self.id}/foto" if self.foto else None


class IdentidadeExterna(Base):
    """Vínculo com um provedor externo (Google hoje, outros depois).

    A chave é (provedor, sub) e nunca o e-mail: no Google o `sub` é estável
    e imutável, enquanto o endereço pode trocar de dono em domínio Workspace.
    """

    __tablename__ = "IDENTIDADE_EXTERNA"
    __table_args__ = (
        UniqueConstraint("provedor", "sub", name="IDENTIDADE_EXTERNA_provedor_sub_uq"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    provedor: Mapped[str] = mapped_column(String(20))
    sub: Mapped[str] = mapped_column(String(255))
    usuario_id: Mapped[UUID] = mapped_column(ForeignKey("USUARIO.id"), index=True)
    email_no_provedor: Mapped[str | None] = mapped_column(String(320))
    criada_em: Mapped[datetime] = mapped_column(default=agora)

    usuario: Mapped["Usuario"] = relationship(back_populates="identidades")


class TokenEmail(Base):
    """Token de confirmação de e-mail. Guarda só o hash, como a sessão."""

    __tablename__ = "TOKEN_EMAIL"
    __table_args__ = (
        Index("ix_TOKEN_EMAIL_expira_em", "expira_em"),
        Index(
            "ix_TOKEN_EMAIL_usado_em",
            "usado_em",
            postgresql_where=text("usado_em IS NOT NULL"),
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    usuario_id: Mapped[UUID] = mapped_column(ForeignKey("USUARIO.id"), index=True)
    email: Mapped[str] = mapped_column(String(320))
    finalidade: Mapped[str] = mapped_column(
        String(20), default=FINALIDADE_CONFIRMACAO
    )
    criada_em: Mapped[datetime] = mapped_column(default=agora)
    expira_em: Mapped[datetime]
    usado_em: Mapped[datetime | None] = mapped_column(default=None)

    usuario: Mapped["Usuario"] = relationship()

    def esta_valido(self, momento: datetime | None = None) -> bool:
        momento = momento or agora()
        return self.usado_em is None and momento < self.expira_em


class Sessao(Base):
    """Sessão de login. Guarda o hash do token, nunca o token em claro."""

    __tablename__ = "SESSAO"
    # Índices para o expurgo varrer por data em vez da tabela inteira.
    # O de revogada_em é parcial: sessão viva tem NULL ali e não interessa.
    __table_args__ = (
        Index("ix_SESSAO_expira_em_absoluto", "expira_em_absoluto"),
        Index(
            "ix_SESSAO_revogada_em",
            "revogada_em",
            postgresql_where=text("revogada_em IS NOT NULL"),
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    # Segredo CSRF desta sessão, também só como hash. Vai ao navegador num
    # cookie LEGÍVEL por JS e volta no cabeçalho X-CSRF-Token; o atacante
    # de outro site não consegue ler o cookie nem forjar o cabeçalho.
    csrf_hash: Mapped[str] = mapped_column(String(64))
    usuario_id: Mapped[UUID] = mapped_column(ForeignKey("USUARIO.id"), index=True)
    criada_em: Mapped[datetime] = mapped_column(default=agora)
    # Granularidade de até meia janela de inatividade: só é gravado quando
    # o prazo desliza, para não fazer de toda leitura uma escrita.
    ultimo_acesso_em: Mapped[datetime] = mapped_column(default=agora)
    # Para o dono reconhecer a sessão na lista ("isto fui eu?"). São dados
    # pessoais: saem no expurgo junto com a sessão morta.
    user_agent: Mapped[str | None] = mapped_column(String(255), default=None)
    ip: Mapped[str | None] = mapped_column(String(45), default=None)
    expira_em: Mapped[datetime]
    expira_em_absoluto: Mapped[datetime]
    revogada_em: Mapped[datetime | None] = mapped_column(default=None)
    # Sessão aberta pela troca de conta (vínculo pessoal → corporativa):
    # a conta pessoal de onde veio. Só uma sessão assim pode voltar.
    veio_de: Mapped[UUID | None] = mapped_column(
        ForeignKey("USUARIO.id", ondelete="SET NULL"), default=None
    )

    usuario: Mapped["Usuario"] = relationship(foreign_keys=[usuario_id])

    def esta_ativa(self, momento: datetime | None = None) -> bool:
        momento = momento or agora()
        return (
            self.revogada_em is None
            and momento < self.expira_em
            and momento < self.expira_em_absoluto
        )


class LimiteTaxa(Base):
    """Contador de janela fixa para o limite de requisições (429).

    Uma linha por (escopo, identificador). O incremento é um único UPSERT
    atômico, então vários workers uvicorn compartilham o mesmo contador —
    o que um limitador em memória não faria.
    """

    __tablename__ = "LIMITE_TAXA"
    __table_args__ = (Index("ix_LIMITE_TAXA_janela_inicio", "janela_inicio"),)

    chave: Mapped[str] = mapped_column(String(200), primary_key=True)
    janela_inicio: Mapped[datetime] = mapped_column(default=agora)
    contagem: Mapped[int] = mapped_column(default=0)


# Quem tem direito a voto numa decisão.
VOTANTES_TODOS = "todos"
VOTANTES_ADMINISTRADORES = "administradores"

# Que condição valida o resultado (independe de como se apura).
TIPO_MAIORIA_SIMPLES = "maioria_simples"
TIPO_UNANIMIDADE = "unanimidade"
TIPO_QUORUM_MINIMO = "quorum_minimo"
TIPO_QUALQUER_UM = "qualquer_um"

# O que fazer quando `data_limite` passa sem o resultado estar fechado.
PRAZO_REJEITA = "rejeita"
PRAZO_MAIORIA_DOS_VOTANTES = "maioria_dos_votantes"
PRAZO_MANTEM_ABERTA = "mantem_aberta"

# Situação de uma decisão.
DECISAO_ABERTA = "aberta"
DECISAO_APROVADA = "aprovada"
DECISAO_REJEITADA = "rejeitada"

# Papel de cada pessoa num caixa (ver docs/redesenho-caixas.md).
# Administrador gere o caixa e as pessoas; tesoureiro movimenta o dinheiro
# (lança, confirma contribuição, reserva em projeto); membro participa.
PAPEL_ADMINISTRADOR = "administrador"
PAPEL_TESOUREIRO = "tesoureiro"
PAPEL_MEMBRO = "membro"
PAPEIS = (PAPEL_ADMINISTRADOR, PAPEL_TESOUREIRO, PAPEL_MEMBRO)
# Quem movimenta dinheiro: os dois papéis de cima.
PAPEIS_DA_TESOURARIA = frozenset({PAPEL_ADMINISTRADOR, PAPEL_TESOUREIRO})

# Quem lança entradas e saídas no caixa. A única política que sobrou:
# "tesouraria" para o caixa em que o membro só contribui; "todos" para a
# casa ou a república em que cada um registra o que gastou.
LANCA_TESOURARIA = "tesouraria"
LANCA_TODOS = "todos"

# Tipo de conta. `pessoal` é a "Minhas finanças" de cada usuário, que só
# o dono vê; `caixa` é o dinheiro compartilhado de um grupo.
TIPO_CONTA_PESSOAL = "pessoal"
TIPO_CONTA_CAIXA = "caixa"

# O que fazer quando a compra sai mais cara do que o reservado.
# Sobra sempre volta para o livre — dinheiro preso num projeto concluído
# não serve a ninguém. O que se configura é o excesso.
EXCESSO_USA_LIVRE = "usa_livre"
EXCESSO_BLOQUEIA = "bloqueia"

# De onde veio a transação.
# `importada` é fato consumado vindo de extrato (OFX, CSV, XLSX, PDF);
# `projeto` é a que nasce da conclusão de uma poupança;
# `manual` é lançamento na mão. Todas passam pela política de promoção da
# conta — importar também é movimentar dinheiro.
ORIGEM_MANUAL = "manual"
ORIGEM_IMPORTADA = "importada"
ORIGEM_PROJETO = "projeto"
# Entrada gerada ao confirmar um pagamento de contribuição.
ORIGEM_CONTRIBUICAO = "contribuicao"
# A saída correspondente, na conta pessoal de quem pagou, quando a pessoa
# não apontou um lançamento dela como origem (docs/origem-do-dinheiro.md).
ORIGEM_REPASSE = "repasse"
# Saída para um depósito de valor (aporte) ou entrada vinda dele (resgate).
ORIGEM_DEPOSITO = "deposito"
# Enviado por um sistema da empresa, pela API (src/api).
ORIGEM_API = "api"
# Lançamentos que o Gefi criou em nome da pessoa e que o extrato do banco,
# quando chegar, deve ADOTAR em vez de duplicar.
ORIGENS_CONCILIAVEIS = frozenset({ORIGEM_REPASSE, ORIGEM_DEPOSITO})

# Situação de um convite para entrar numa conta.
# Ciclo de um pagamento de contribuição (docs/redesenho-caixas.md).
PAGAMENTO_DECLARADO = "declarado"
PAGAMENTO_CONFIRMADO = "confirmado"
PAGAMENTO_CONTESTADO = "contestado"

CONVITE_PENDENTE = "pendente"
CONVITE_ACEITO = "aceito"
CONVITE_RECUSADO = "recusado"
CONVITE_CANCELADO = "cancelado"

# A que lado do extrato uma categoria serve. "Salário" só faz sentido em
# entrada e "Mercado" só em saída; oferecer as duas listas inteiras nos
# dois casos faz a pessoa procurar no meio do que não se aplica.
CATEGORIA_DEBITO = "debito"
CATEGORIA_CREDITO = "credito"
CATEGORIA_AMBAS = "ambas"

# Situação de um projeto (poupança).
PROJETO_ABERTO = "aberto"
PROJETO_CONCLUIDO = "concluido"
PROJETO_CANCELADO = "cancelado"


class RegraDecisao(Base):
    """Como uma conta (ou um tópico) resolve suas votações.

    Guarda os parâmetros, e não só um rótulo: sem isso a regra teria de ser
    inferida do texto da descrição, que quebra ao primeiro erro de digitação.
    """

    __tablename__ = "REGRA_DECISAO"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    # Nulo = predefinição do sistema, visível a todos e imutável. Com conta,
    # a regra pertence àquela conta e só os administradores dela mexem — sem
    # isso, editar uma regra compartilhada mudaria em silêncio como outras
    # contas decidem.
    # CONTA aponta para REGRA_DECISAO e vice-versa: o ciclo exige use_alter,
    # e o nome explícito é o que permite derrubar a constraint depois.
    conta_id: Mapped[UUID | None] = mapped_column(
        ForeignKey(
            "CONTA.id", use_alter=True, name="REGRA_DECISAO_conta_id_fkey"
        ),
        index=True,
    )
    descricao: Mapped[str] = mapped_column(String(50))
    # Quatro eixos independentes: quem pode votar, como se apura o vencedor,
    # que condição valida o resultado, e o que fazer quando o prazo estoura.
    quem_vota: Mapped[str] = mapped_column(String(20), default=VOTANTES_TODOS)
    # Valores válidos em src/service/apuracao.py (METODOS).
    metodo_apuracao: Mapped[str] = mapped_column(String(30), default="borda")
    tipo: Mapped[str] = mapped_column(String(20), default=TIPO_MAIORIA_SIMPLES)
    quorum_minimo: Mapped[int | None] = mapped_column(default=None)
    ao_vencer_prazo: Mapped[str] = mapped_column(String(30), default=PRAZO_REJEITA)
    # Em votação anônima o vínculo membro -> opção não é exposto pela API.
    # A coluna continua existindo: é ela que impede voto duplicado.
    voto_anonimo: Mapped[bool] = mapped_column(default=False)


class Conta(Base):
    __tablename__ = "CONTA"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    nome: Mapped[str] = mapped_column(String(50))
    data_criacao: Mapped[datetime] = mapped_column(default=agora)
    criador: Mapped[UUID] = mapped_column(ForeignKey("USUARIO.id"))
    tipo: Mapped[str] = mapped_column(String(10), default=TIPO_CONTA_CAIXA)
    # Caixa da empresa: os administradores da entidade gerem os membros.
    entidade_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("ENTIDADE.id", ondelete="SET NULL"), index=True, default=None
    )
    regras_decisao_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("REGRA_DECISAO.id")
    )
    quem_lanca: Mapped[str] = mapped_column(String(12), default=LANCA_TESOURARIA)
    # Se verdadeiro, só dá para concluir o projeto depois de reservar o
    # valor_alvo inteiro.
    exige_alvo_para_concluir: Mapped[bool] = mapped_column(default=False)
    ao_exceder_reservado: Mapped[str] = mapped_column(
        String(20), default=EXCESSO_USA_LIVRE
    )
    # Contribuição mensal. Valor nulo = desligada. Igual para todos, por
    # enquanto; o dia vai de 1 a 28 para existir em todo mês, e o início
    # é sempre o dia 1 de um mês.
    contribuicao_valor: Mapped[Decimal | None] = mapped_column(
        Numeric(15, 2), default=None
    )
    contribuicao_dia: Mapped[int | None] = mapped_column(default=None)
    contribuicao_inicio: Mapped[date | None] = mapped_column(default=None)
    # Reserva em projeto acima deste valor vira votação. Nulo: a tesouraria
    # reserva direto, qualquer valor.
    reserva_votacao_acima: Mapped[Decimal | None] = mapped_column(
        Numeric(15, 2), default=None
    )

    membros: Mapped[list["Membros"]] = relationship(back_populates="conta_rel")

    __table_args__ = (
        # Uma conta pessoal por usuário. Índice parcial: caixas não contam.
        Index(
            "uq_conta_pessoal_por_usuario",
            "criador",
            unique=True,
            postgresql_where=text("tipo = 'pessoal'"),
        ),
    )


class Membros(Base):
    """Vínculo usuário <-> conta.

    A PK é um id próprio (e não ``membro``) para que um mesmo usuário possa
    participar de várias contas; a unicidade real é o par (membro, conta).
    """

    __tablename__ = "MEMBROS"
    __table_args__ = (
        UniqueConstraint("membro", "conta", name="MEMBROS_membro_conta_uq"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    membro: Mapped[UUID] = mapped_column(ForeignKey("USUARIO.id"))
    conta: Mapped[UUID] = mapped_column(ForeignKey("CONTA.id"))
    papel: Mapped[str] = mapped_column(String(15), default=PAPEL_MEMBRO)
    # Primeiro mês em que a pessoa deve contribuição. Nulo = desde o início
    # da contribuição do caixa (quem já estava lá quando ela foi ligada).
    contribui_desde: Mapped[date | None] = mapped_column(default=None)

    usuario: Mapped["Usuario"] = relationship(back_populates="membros")
    conta_rel: Mapped["Conta"] = relationship(back_populates="membros")


class Convite(Base):
    """Convite para entrar numa conta, pendente de resposta.

    Existe porque entrar numa conta compartilhada não pode ser algo que
    acontece COM alguém: quem convida vê saldos e lançamentos do convidado
    a partir do aceite, e o convidado passa a responder por uma conta que
    não escolheu. O vínculo em MEMBROS só nasce quando a resposta chega.

    Guarda `convidado` (o usuário) e não um e-mail solto: quem convida
    achou a pessoa pelo apelido, então ela já tem cadastro. Convidar quem
    ainda não se cadastrou é outro problema, e pede outro fluxo.
    """

    __tablename__ = "CONVITE"
    __table_args__ = (
        # Um convite pendente por par. Repetir o convite deve atualizar o
        # que existe, não empilhar notificações.
        Index(
            "ix_CONVITE_pendente_unico",
            "conta_id",
            "convidado",
            unique=True,
            postgresql_where=text("situacao = 'pendente'"),
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    conta_id: Mapped[UUID] = mapped_column(ForeignKey("CONTA.id"), index=True)
    convidado: Mapped[UUID] = mapped_column(ForeignKey("USUARIO.id"), index=True)
    # Quem convidou, como USUÁRIO e não como vínculo: o convite sobrevive a
    # quem o enviou sair da conta.
    convidou: Mapped[UUID] = mapped_column(ForeignKey("USUARIO.id"))
    situacao: Mapped[str] = mapped_column(String(20), default=CONVITE_PENDENTE)
    # Papel proposto, aplicado no aceite.
    papel: Mapped[str] = mapped_column(String(15), default=PAPEL_MEMBRO)
    # Primeiro mês de contribuição, escolhido por quem convida. Nulo = o
    # mês seguinte ao aceite.
    contribui_desde: Mapped[date | None] = mapped_column(default=None)
    mensagem: Mapped[str] = mapped_column(String(200), default="")
    criado_em: Mapped[datetime] = mapped_column(default=agora)
    respondido_em: Mapped[datetime | None] = mapped_column(default=None)

    conta: Mapped["Conta"] = relationship()
    quem_convidou: Mapped["Usuario"] = relationship(foreign_keys=[convidou])
    quem_foi_convidado: Mapped["Usuario"] = relationship(foreign_keys=[convidado])


class Categoria(Base):
    """Em que o dinheiro entra ou sai: "Alimentação", "Salário".

    Nulo em `conta_id` é predefinição do sistema, oferecida a toda conta e
    imutável — mesmo arranjo de RegraDecisao. Com conta, pertence àquela
    conta, e é isso que importa: "Alimentação" da casa não é a do ateliê, e
    uma lista global faria o relatório de uma somar com o da outra.

    Uma categoria por transação, não várias. Multi-rótulo parece mais
    flexível e destrói a pergunta que a categoria existe para responder:
    um lançamento de R$ 100 em duas categorias conta R$ 200 no total, ou
    R$ 50 em cada? Não há resposta boa, então não se abre a porta.
    """

    __tablename__ = "CATEGORIA"
    __table_args__ = (
        UniqueConstraint("conta_id", "nome", name="CATEGORIA_conta_nome_uq"),
        # O UNIQUE acima não cobre as predefinidas: no Postgres dois NULL
        # não são iguais entre si, então nada impediria duas "Alimentação"
        # do sistema. O índice parcial fecha exatamente esse caso.
        Index(
            "ix_CATEGORIA_predefinida_unica",
            "nome",
            unique=True,
            postgresql_where=text("conta_id IS NULL"),
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    conta_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("CONTA.id"), index=True
    )
    nome: Mapped[str] = mapped_column(String(40))
    aplica_a: Mapped[str] = mapped_column(String(10), default=CATEGORIA_DEBITO)
    # Chave de um ícone desenhado do Gefi (src/transacao/categoria.py:ICONES),
    # cada um com a sua animação. Não é emoji: fica igual em todo aparelho.
    icone: Mapped[str] = mapped_column(String(30), default="etiqueta", server_default="etiqueta")


class Projeto(Base):
    """Uma poupança com objetivo: "lava-louça", "cadeira gamer".

    O dinheiro destinado a um projeto fica reservado na conta — sai do saldo
    livre, mas continua no saldo efetivo. Só vira transação quando o projeto
    é concluído, isto é, quando a compra acontece de fato.
    """

    __tablename__ = "PROJETO"
    # Nomeada de propósito: constraint sem nome não pode ser derrubada,
    # o que quebra tanto o downgrade quanto o drop_all dos testes.
    __table_args__ = (
        UniqueConstraint("transacao_id", name="PROJETO_transacao_id_uq"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    conta_id: Mapped[UUID] = mapped_column(ForeignKey("CONTA.id"), index=True)
    nome: Mapped[str] = mapped_column(String(50))
    descricao: Mapped[str] = mapped_column(String(500), default="")
    # Estimativa do que vai custar.
    valor_alvo: Mapped[Decimal | None] = mapped_column(Numeric(15, 5))
    # Quanto custou de fato, informado na conclusão. Pode ficar acima ou
    # abaixo do alvo e do que estava reservado.
    valor_efetivo: Mapped[Decimal | None] = mapped_column(Numeric(15, 5))
    situacao: Mapped[str] = mapped_column(String(20), default=PROJETO_ABERTO)
    criado_por: Mapped[UUID] = mapped_column(ForeignKey("MEMBROS.id"))
    data_criacao: Mapped[datetime] = mapped_column(default=agora)
    data_conclusao: Mapped[datetime | None] = mapped_column(default=None)
    # A despesa do projeto. Dois caminhos: a conclusão gera a transação, ou
    # anexa uma que já chegou pelo extrato. Uma transação importada só pode
    # ser anexada a um projeto — daí o unique.
    transacao_id: Mapped[UUID | None] = mapped_column(ForeignKey("TRANSACAO.id"))


ANEXO_IMAGEM = "imagem"
ANEXO_DOCUMENTO = "documento"
ANEXO_LINK = "link"
ANEXO_VIDEO = "video"
ANEXO_INCORPORACAO = "incorporacao"


class Anexo(Base):
    """Imagem, documento, link, vídeo ou incorporação numa decisão, projeto,
    transação ou pagamento de contribuição.

    Pertence a exatamente um deles. No pagamento, é o COMPROVANTE que quem
    pagou manda para a tesouraria conferir: só os dois lados o veem. `conta_id` repetido de propósito: a
    autorização de leitura é por caixa, e assim ela não precisa descobrir
    o caixa passando pela decisão ou pelo projeto.
    """

    __tablename__ = "ANEXO"
    __table_args__ = (
        CheckConstraint(
            "num_nonnulls(decisao_id, projeto_id, transacao_id, pagamento_id) = 1",
            name="ANEXO_um_dono_ck",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    conta_id: Mapped[UUID] = mapped_column(ForeignKey("CONTA.id"), index=True)
    decisao_id: Mapped[UUID | None] = mapped_column(ForeignKey("DECISAO.id"), index=True)
    projeto_id: Mapped[UUID | None] = mapped_column(ForeignKey("PROJETO.id"), index=True)
    transacao_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("TRANSACAO.id"), index=True, default=None
    )
    pagamento_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("PAGAMENTO_CONTRIBUICAO.id"), index=True, default=None
    )
    tipo: Mapped[str] = mapped_column(String(20))
    titulo: Mapped[str] = mapped_column(String(150), default="")
    # Link: o endereço. Vídeo e incorporação: o endereço do player, já
    # validado (nunca o HTML colado). Imagem: nulo.
    url: Mapped[str | None] = mapped_column(String(2000))
    # LEGADO: imagem enviada antes da criptografia, em ANEXOS_DIRETORIO e
    # sem cifra. Some na primeira vez que alguém autorizado a abre com o
    # cofre destravado: o navegador cifra e devolve (ver ServiceAnexos).
    arquivo: Mapped[str | None] = mapped_column(String(64))
    # Imagem e documento: o arquivo CIFRADO no navegador (AES-256-GCM) antes
    # de sair do aparelho. O servidor guarda e entrega, mas não tem a chave:
    # ela fica em ANEXO_CHAVE, cifrada para cada pessoa autorizada
    # (docs/cofre.md).
    cifrado: Mapped[bytes | None] = mapped_column(LargeBinary, default=None, deferred=True)
    iv: Mapped[str | None] = mapped_column(String(24), default=None)
    mime: Mapped[str | None] = mapped_column(String(40), default=None)
    # Sai junto com a pessoa sem levar o anexo: o grupo continua vendo.
    adicionado_por: Mapped[UUID | None] = mapped_column(
        ForeignKey("USUARIO.id", ondelete="SET NULL")
    )
    criado_em: Mapped[datetime] = mapped_column(default=agora)


class PlanoCategoria(Base):
    """Quanto se quer gastar (ou receber) numa categoria ao longo de um ano.

    O plano é do ano inteiro, não do mês: é a política do Gefi. O painel
    compara o realizado e o ritmo com ele, e o sino avisa quando o ritmo
    passa do plano, antes de estourar.
    """

    __tablename__ = "PLANO_CATEGORIA"
    __table_args__ = (
        UniqueConstraint("conta_id", "categoria_id", "ano", name="PLANO_CATEGORIA_conta_categoria_ano_uq"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    conta_id: Mapped[UUID] = mapped_column(ForeignKey("CONTA.id", ondelete="CASCADE"), index=True)
    categoria_id: Mapped[UUID] = mapped_column(ForeignKey("CATEGORIA.id", ondelete="CASCADE"))
    ano: Mapped[int]
    valor: Mapped[Decimal] = mapped_column(Numeric(15, 2))
    definido_por: Mapped[UUID | None] = mapped_column(
        ForeignKey("USUARIO.id", ondelete="SET NULL"), default=None
    )
    atualizado_em: Mapped[datetime] = mapped_column(default=agora)
    # O último aviso dado ("", "ritmo" ou "estourou"): cada nível avisa uma
    # vez só. Mudar o valor do plano zera.
    aviso: Mapped[str] = mapped_column(String(10), default="", server_default="")


class Comentario(Base):
    """Uma conversa curta em volta de um lançamento, decisão ou projeto.

    Exatamente um dos três alvos. A conta vem junto para autorizar e para
    saber quem pode ser mencionado (só membros dela). Apagar o alvo apaga
    a conversa.
    """

    __tablename__ = "COMENTARIO"
    __table_args__ = (
        CheckConstraint(
            "(transacao_id IS NOT NULL)::int + (decisao_id IS NOT NULL)::int"
            " + (projeto_id IS NOT NULL)::int = 1",
            name="COMENTARIO_um_alvo_ck",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    conta_id: Mapped[UUID] = mapped_column(ForeignKey("CONTA.id", ondelete="CASCADE"), index=True)
    transacao_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("TRANSACAO.id", ondelete="CASCADE"), index=True, default=None
    )
    decisao_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("DECISAO.id", ondelete="CASCADE"), index=True, default=None
    )
    projeto_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("PROJETO.id", ondelete="CASCADE"), index=True, default=None
    )
    autor_id: Mapped[UUID] = mapped_column(ForeignKey("USUARIO.id", ondelete="CASCADE"))
    texto: Mapped[str] = mapped_column(String(1000))
    criado_em: Mapped[datetime] = mapped_column(default=agora)
    editado_em: Mapped[datetime | None] = mapped_column(default=None)

    autor: Mapped["Usuario"] = relationship()


class Reacao(Base):
    """Um emoji de uma pessoa num lançamento, decisão, projeto ou comentário.

    Exatamente um alvo; a mesma pessoa põe cada emoji uma vez por alvo
    (NULLS NOT DISTINCT: os alvos vazios contam como iguais).
    """

    __tablename__ = "REACAO"
    __table_args__ = (
        CheckConstraint(
            "(transacao_id IS NOT NULL)::int + (decisao_id IS NOT NULL)::int"
            " + (projeto_id IS NOT NULL)::int + (comentario_id IS NOT NULL)::int = 1",
            name="REACAO_um_alvo_ck",
        ),
        UniqueConstraint(
            "usuario_id", "emoji", "transacao_id", "decisao_id", "projeto_id", "comentario_id",
            name="REACAO_unica_uq", postgresql_nulls_not_distinct=True,
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    conta_id: Mapped[UUID] = mapped_column(ForeignKey("CONTA.id", ondelete="CASCADE"), index=True)
    transacao_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("TRANSACAO.id", ondelete="CASCADE"), index=True, default=None
    )
    decisao_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("DECISAO.id", ondelete="CASCADE"), index=True, default=None
    )
    projeto_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("PROJETO.id", ondelete="CASCADE"), index=True, default=None
    )
    comentario_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("COMENTARIO.id", ondelete="CASCADE"), index=True, default=None
    )
    usuario_id: Mapped[UUID] = mapped_column(ForeignKey("USUARIO.id", ondelete="CASCADE"))
    emoji: Mapped[str] = mapped_column(String(8))
    criado_em: Mapped[datetime] = mapped_column(default=agora)


class VisitaConvite(Base):
    """Uma pessoa (um endereço de rede) que abriu o link de convite de alguém.

    Guardamos só um resumo do endereço, misturado com o dono do link: dá
    para contar pessoas diferentes sem guardar o IP de ninguém.
    """

    __tablename__ = "VISITA_CONVITE"
    __table_args__ = (UniqueConstraint("dono_id", "chave", name="VISITA_CONVITE_dono_chave_uq"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    dono_id: Mapped[UUID] = mapped_column(ForeignKey("USUARIO.id", ondelete="CASCADE"), index=True)
    chave: Mapped[str] = mapped_column(String(64))
    criada_em: Mapped[datetime] = mapped_column(default=agora)


class FechamentoMes(Base):
    """Um mês que a pessoa fechou: revisou, conferiu e anotou o que fica.

    Por pessoa, não por conta: o fechamento olha as contas que ela escolheu
    no painel. Os números não são guardados (saem dos lançamentos); fica só
    o marco e a nota.
    """

    __tablename__ = "FECHAMENTO_MES"
    __table_args__ = (
        UniqueConstraint("usuario_id", "competencia", name="FECHAMENTO_MES_usuario_competencia_uq"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    usuario_id: Mapped[UUID] = mapped_column(ForeignKey("USUARIO.id", ondelete="CASCADE"), index=True)
    # Sempre o dia 1 do mês fechado.
    competencia: Mapped[date]
    nota: Mapped[str] = mapped_column(String(500), default="")
    fechado_em: Mapped[datetime] = mapped_column(default=agora)


class Alerta(Base):
    """Uma data que importa, com avisos antes dela (ver src/service/alertas.py).

    Aniversário, fatura, viagem, IPVA: a data, a repetição e quantos dias
    antes avisar. Opcionalmente o dinheiro a preparar (com um projeto onde
    guardá-lo), tarefas que voltam a cada ocorrência e textos do extrato que
    mostram que a conta foi paga.
    """

    __tablename__ = "ALERTA"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    conta_id: Mapped[UUID] = mapped_column(ForeignKey("CONTA.id", ondelete="CASCADE"), index=True)
    criado_por: Mapped[UUID | None] = mapped_column(ForeignKey("USUARIO.id", ondelete="SET NULL"), index=True)
    modelo: Mapped[str] = mapped_column(String(30), default="personalizado")
    titulo: Mapped[str] = mapped_column(String(80))
    descricao: Mapped[str] = mapped_column(String(500), default="")
    icone: Mapped[str] = mapped_column(String(30), default="sino")
    # A primeira ocorrência; as seguintes saem da repetição.
    data: Mapped[date]
    repeticao: Mapped[str] = mapped_column(String(10), default="nenhuma")
    # Dias antes da data em que avisar; 0 é no próprio dia.
    antecedencias: Mapped[list[int]] = mapped_column(JSONB, default=list, server_default="[]")
    valor: Mapped[Decimal | None] = mapped_column(Numeric(15, 2), default=None)
    projeto_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("PROJETO.id", ondelete="SET NULL"), default=None
    )
    textos: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default="[]")
    # [{"texto": ..., "feito": bool}]; o "feito" vale para `tarefas_de`.
    tarefas: Mapped[list[dict]] = mapped_column(JSONB, default=list, server_default="[]")
    tarefas_de: Mapped[date | None] = mapped_column(default=None)
    ativo: Mapped[bool] = mapped_column(default=True, server_default="true")
    criado_em: Mapped[datetime] = mapped_column(default=agora)


class AlertaDisparo(Base):
    """O que já aconteceu numa ocorrência de um alerta: cada aviso uma vez só,
    o pagamento reconhecido no extrato, o atraso avisado."""

    __tablename__ = "ALERTA_DISPARO"
    __table_args__ = (
        UniqueConstraint("alerta_id", "ocorrencia", "chave", name="ALERTA_DISPARO_uq"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    alerta_id: Mapped[UUID] = mapped_column(ForeignKey("ALERTA.id", ondelete="CASCADE"), index=True)
    ocorrencia: Mapped[date]
    # "antes_<n>", "pago" ou "atrasado".
    chave: Mapped[str] = mapped_column(String(20))
    transacao_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("TRANSACAO.id", ondelete="SET NULL"), default=None
    )
    criado_em: Mapped[datetime] = mapped_column(default=agora)


ENTIDADE_ADMINISTRADOR = "administrador"
ENTIDADE_MEMBRO = "membro"
ENTIDADE_PENDENTE = "pendente"
ENTIDADE_ATIVO = "ativo"
ENTIDADE_SUSPENSO = "suspenso"
ENTIDADE_RECUSADO = "recusado"


class Entidade(Base):
    """Uma empresa: um nome e o domínio de e-mail que ela provou ser dela
    (registro DNS). Organiza as contas desse domínio (docs/entidades.md)."""

    __tablename__ = "ENTIDADE"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    nome: Mapped[str] = mapped_column(String(80))
    dominio: Mapped[str] = mapped_column(String(253), unique=True)
    # O valor que a empresa publica no TXT `_gefi.<domínio>`. Não é segredo:
    # só prova quem controla o DNS.
    codigo: Mapped[str] = mapped_column(String(64))
    verificada_em: Mapped[datetime | None] = mapped_column(default=None)
    criada_por: Mapped[UUID | None] = mapped_column(ForeignKey("USUARIO.id", ondelete="SET NULL"))
    criada_em: Mapped[datetime] = mapped_column(default=agora)


class MembroEntidade(Base):
    """Uma conta do domínio dentro da entidade. Nasce pendente; um
    administrador aprova, recusa ou suspende."""

    __tablename__ = "MEMBRO_ENTIDADE"
    # Uma conta pertence a no máximo uma entidade: o domínio é um só.
    __table_args__ = (UniqueConstraint("usuario_id", name="MEMBRO_ENTIDADE_usuario_uq"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    entidade_id: Mapped[UUID] = mapped_column(ForeignKey("ENTIDADE.id", ondelete="CASCADE"), index=True)
    usuario_id: Mapped[UUID] = mapped_column(ForeignKey("USUARIO.id", ondelete="CASCADE"))
    papel: Mapped[str] = mapped_column(String(15), default=ENTIDADE_MEMBRO)
    situacao: Mapped[str] = mapped_column(String(12), default=ENTIDADE_PENDENTE)
    criado_em: Mapped[datetime] = mapped_column(default=agora)
    decidido_por: Mapped[UUID | None] = mapped_column(ForeignKey("USUARIO.id", ondelete="SET NULL"), default=None)
    decidido_em: Mapped[datetime | None] = mapped_column(default=None)


class VinculoConta(Base):
    """A conta pessoal que provou ter o e-mail de uma conta corporativa.

    A troca vai só da pessoal para a corporativa (docs/entidades.md): quem
    controla o e-mail corporativo não pode, por ele, entrar na pessoal.
    """

    __tablename__ = "VINCULO_CONTA"
    __table_args__ = (
        UniqueConstraint("pessoal_id", "corporativa_id", name="VINCULO_CONTA_uq"),
        CheckConstraint("pessoal_id <> corporativa_id", name="VINCULO_CONTA_distintas_ck"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    pessoal_id: Mapped[UUID] = mapped_column(ForeignKey("USUARIO.id", ondelete="CASCADE"), index=True)
    corporativa_id: Mapped[UUID] = mapped_column(ForeignKey("USUARIO.id", ondelete="CASCADE"), index=True)
    criado_em: Mapped[datetime] = mapped_column(default=agora)


class ChaveApi(Base):
    """Chave da API para empresas (src/api). Guardamos só o resumo; a
    chave aparece inteira uma vez, na criação."""

    __tablename__ = "CHAVE_API"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    entidade_id: Mapped[UUID] = mapped_column(ForeignKey("ENTIDADE.id", ondelete="CASCADE"), index=True)
    nome: Mapped[str] = mapped_column(String(60))
    # Começo visível da chave, para a empresa reconhecer qual é qual.
    prefixo: Mapped[str] = mapped_column(String(16))
    chave_hash: Mapped[str] = mapped_column(String(64), unique=True)
    escopos: Mapped[list] = mapped_column(JSONB, default=list)
    criada_por: Mapped[UUID | None] = mapped_column(ForeignKey("USUARIO.id", ondelete="SET NULL"))
    criada_em: Mapped[datetime] = mapped_column(default=agora)
    ultimo_uso_em: Mapped[datetime | None] = mapped_column(default=None)
    revogada_em: Mapped[datetime | None] = mapped_column(default=None)


class EnvioApi(Base):
    """Lançamento recebido pela API, pela chave de idempotência: reenviar
    o mesmo não duplica."""

    __tablename__ = "ENVIO_API"
    __table_args__ = (UniqueConstraint("entidade_id", "idempotencia", name="ENVIO_API_uq"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    entidade_id: Mapped[UUID] = mapped_column(ForeignKey("ENTIDADE.id", ondelete="CASCADE"))
    idempotencia: Mapped[str] = mapped_column(String(100))
    transacao_id: Mapped[UUID | None] = mapped_column(ForeignKey("TRANSACAO.id", ondelete="SET NULL"))
    criado_em: Mapped[datetime] = mapped_column(default=agora)


class Notificacao(Base):
    """Algo que aconteceu e interessa a uma pessoa: o sino do app.

    Uma linha por destinatário. O e-mail e o push saem dela, se a pessoa
    quiser (Usuario.notificar_email / notificar_dispositivo); a linha fica
    de qualquer jeito, para quem abrir o app depois.
    """

    __tablename__ = "NOTIFICACAO"
    __table_args__ = (Index("ix_NOTIFICACAO_usuario_criada", "usuario_id", "criada_em"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    usuario_id: Mapped[UUID] = mapped_column(ForeignKey("USUARIO.id", ondelete="CASCADE"))
    conta_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("CONTA.id", ondelete="CASCADE"), index=True, default=None
    )
    tipo: Mapped[str] = mapped_column(String(40))
    titulo: Mapped[str] = mapped_column(String(150))
    texto: Mapped[str] = mapped_column(String(500), default="")
    # Caminho do app ("/contas/..."), não URL: o e-mail monta a URL inteira.
    link: Mapped[str] = mapped_column(String(300), default="/")
    criada_em: Mapped[datetime] = mapped_column(default=agora)
    lida_em: Mapped[datetime | None] = mapped_column(default=None)


class InscricaoPush(Base):
    """Um navegador/aparelho que aceitou receber notificações (Web Push).

    `endpoint` é o endereço do serviço de push do navegador; `p256dh` e
    `auth` cifram o conteúdo para aquele aparelho (RFC 8291).
    """

    __tablename__ = "INSCRICAO_PUSH"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    usuario_id: Mapped[UUID] = mapped_column(
        ForeignKey("USUARIO.id", ondelete="CASCADE"), index=True
    )
    endpoint: Mapped[str] = mapped_column(String(1000), unique=True)
    p256dh: Mapped[str] = mapped_column(String(200))
    auth: Mapped[str] = mapped_column(String(100))
    aparelho: Mapped[str] = mapped_column(String(120), default="")
    criada_em: Mapped[datetime] = mapped_column(default=agora)


class AnexoChave(Base):
    """A chave de um arquivo, cifrada com a chave pública de uma pessoa.

    Uma linha por pessoa autorizada. Quem não tem linha não abre o arquivo,
    mesmo que o servidor lhe entregue os bytes. Quem entra depois (novo
    tesoureiro, novo membro) recebe a sua quando alguém que já tem acesso
    abre o anexo: o navegador dessa pessoa repassa.
    """

    __tablename__ = "ANEXO_CHAVE"

    anexo_id: Mapped[UUID] = mapped_column(
        ForeignKey("ANEXO.id", ondelete="CASCADE"), primary_key=True
    )
    usuario_id: Mapped[UUID] = mapped_column(
        ForeignKey("USUARIO.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    chave: Mapped[str] = mapped_column(Text)
    criada_em: Mapped[datetime] = mapped_column(default=agora)


class ChaveUsuario(Base):
    """O par de chaves de uma pessoa, para o cofre de arquivos.

    A pública fica aberta: é com ela que os outros cifram para a pessoa. A
    privada só existe aqui CIFRADA, duas vezes: pela frase de segurança e
    pelo código de recuperação, ambos derivados no navegador (PBKDF2). O
    servidor nunca vê a frase, o código nem a privada aberta.
    """

    __tablename__ = "CHAVE_USUARIO"

    usuario_id: Mapped[UUID] = mapped_column(
        ForeignKey("USUARIO.id", ondelete="CASCADE"), primary_key=True
    )
    publica: Mapped[str] = mapped_column(Text)
    # {"cifrado", "iv", "sal", "iteracoes"}, tudo em base64 menos o número.
    privada_frase: Mapped[dict] = mapped_column(JSONB)
    privada_recuperacao: Mapped[dict] = mapped_column(JSONB)
    criada_em: Mapped[datetime] = mapped_column(default=agora)
    atualizada_em: Mapped[datetime] = mapped_column(default=agora, onupdate=agora)


APOIO_PENDENTE = "pendente"
APOIO_APROVADO = "aprovado"
APOIO_EXPIRADO = "expirado"
APOIO_RECUSADO = "recusado"


class Apoio(Base):
    """Um apoio financeiro ao Gefi, pago por Pix ou pelo Mercado Pago.

    O registro fica mesmo se a pessoa apagar a conta (dinheiro recebido
    não some do caixa do projeto): só perde o vínculo com ela.
    """

    __tablename__ = "APOIO"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    usuario_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("USUARIO.id", ondelete="SET NULL"), index=True
    )
    valor: Mapped[Decimal] = mapped_column(Numeric(15, 2))
    situacao: Mapped[str] = mapped_column(String(20), default=APOIO_PENDENTE, index=True)
    # Pix direto: o que a tela mostra. Nulos quando só há o link.
    pix_copia_e_cola: Mapped[str | None] = mapped_column(String(1000))
    pix_qr_base64: Mapped[str | None] = mapped_column(Text)
    checkout_url: Mapped[str | None] = mapped_column(String(500))
    mp_pagamento_id: Mapped[str | None] = mapped_column(String(40), index=True)
    criado_em: Mapped[datetime] = mapped_column(default=agora)
    expira_em: Mapped[datetime]
    verificado_em: Mapped[datetime | None] = mapped_column(default=None)
    aprovado_em: Mapped[datetime | None] = mapped_column(default=None)


class Reserva(Base):
    """Dinheiro posto num projeto (valor positivo) ou tirado dele (negativo).

    O reservado de um projeto é a soma das suas reservas. Nasce de dois
    jeitos: direto, pela tesouraria, ou da aprovação de uma decisão cuja
    opção vencedora aponta o projeto (`decisao_id`, uma reserva por decisão).
    """

    __tablename__ = "RESERVA"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    projeto_id: Mapped[UUID] = mapped_column(ForeignKey("PROJETO.id"), index=True)
    valor: Mapped[Decimal] = mapped_column(Numeric(15, 5))
    feita_por: Mapped[UUID] = mapped_column(ForeignKey("USUARIO.id"))
    feita_em: Mapped[datetime] = mapped_column(default=agora)
    motivo: Mapped[str] = mapped_column(String(200), default="")
    decisao_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("DECISAO.id"), unique=True, default=None
    )

    quem_fez: Mapped["Usuario"] = relationship()


class Decisao(Base):
    """Um tópico em votação: "o que compramos com R$200?".

    As opções concorrem pelo mesmo dinheiro (`valor_em_disputa`), e por isso
    a decisão aponta para a conta, não para uma transação.
    """

    __tablename__ = "DECISAO"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    conta_id: Mapped[UUID] = mapped_column(ForeignKey("CONTA.id"), index=True)
    titulo: Mapped[str] = mapped_column(String(100))
    descricao: Mapped[str] = mapped_column(String(500), default="")
    valor_em_disputa: Mapped[Decimal | None] = mapped_column(Numeric(15, 5))
    # Nulo = herda a regra da conta.
    regra_id: Mapped[UUID | None] = mapped_column(ForeignKey("REGRA_DECISAO.id"))
    situacao: Mapped[str] = mapped_column(String(20), default=DECISAO_ABERTA)
    proposta_por: Mapped[UUID] = mapped_column(ForeignKey("MEMBROS.id"))
    data_proposicao: Mapped[datetime] = mapped_column(default=agora)
    data_limite: Mapped[datetime]
    data_efetivacao: Mapped[datetime | None] = mapped_column(default=None)
    # FK nomeada de propósito: com use_alter e sem nome, o SQLAlchemy não
    # consegue emitir o DROP CONSTRAINT que o ciclo com OPCAO_DECISAO exige.
    # O nome é o mesmo que o Postgres geraria sozinho.
    opcao_vencedora_id: Mapped[UUID | None] = mapped_column(
        ForeignKey(
            "OPCAO_DECISAO.id",
            use_alter=True,
            name="DECISAO_opcao_vencedora_id_fkey",
        )
    )

    conta: Mapped["Conta"] = relationship()
    regra: Mapped["RegraDecisao | None"] = relationship()
    opcoes: Mapped[list["OpcaoDecisao"]] = relationship(
        back_populates="decisao",
        cascade="all, delete-orphan",
        foreign_keys="OpcaoDecisao.decisao_id",
    )


class OpcaoDecisao(Base):
    """Uma alternativa dentro de uma decisão."""

    __tablename__ = "OPCAO_DECISAO"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    decisao_id: Mapped[UUID] = mapped_column(ForeignKey("DECISAO.id"), index=True)
    # Nulo quando a opção é avulsa e não vira poupança.
    projeto_id: Mapped[UUID | None] = mapped_column(ForeignKey("PROJETO.id"))
    titulo: Mapped[str] = mapped_column(String(100))
    valor: Mapped[Decimal | None] = mapped_column(Numeric(15, 5))
    # Se vencer, nasce um projeto com o título da opção (e `projeto_id`
    # passa a apontar para ele). Perder não cria nada.
    cria_projeto: Mapped[bool] = mapped_column(default=False, server_default="false")
    # Custo estimado do projeto que a opção cria. Só com `cria_projeto`.
    projeto_alvo: Mapped[Decimal | None] = mapped_column(Numeric(15, 5))

    decisao: Mapped["Decisao"] = relationship(
        back_populates="opcoes", foreign_keys=[decisao_id]
    )
    projeto: Mapped["Projeto | None"] = relationship()
    votos: Mapped[list["Voto"]] = relationship(
        back_populates="opcao", cascade="all, delete-orphan"
    )


class Voto(Base):
    """Voto por ordem de preferência.

    Uma linha por (membro, opção) com a posição que o membro deu àquela
    opção — 1 é a primeira escolha. A apuração usa contagem de Borda.
    """

    __tablename__ = "VOTO"
    __table_args__ = (
        UniqueConstraint(
            "membro_id", "opcao_id", name="VOTO_membro_opcao_uq"
        ),
        UniqueConstraint(
            "membro_id", "decisao_id", "posicao", name="VOTO_membro_posicao_uq"
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    membro_id: Mapped[UUID] = mapped_column(ForeignKey("MEMBROS.id"), index=True)
    decisao_id: Mapped[UUID] = mapped_column(ForeignKey("DECISAO.id"), index=True)
    opcao_id: Mapped[UUID] = mapped_column(ForeignKey("OPCAO_DECISAO.id"))
    posicao: Mapped[int]
    data_voto: Mapped[datetime] = mapped_column(default=agora)

    opcao: Mapped["OpcaoDecisao"] = relationship(back_populates="votos")


class Transacao(Base):
    __tablename__ = "TRANSACAO"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    descricao: Mapped[str] = mapped_column(String(50))
    usuario_id: Mapped[UUID] = mapped_column(ForeignKey("USUARIO.id"))
    data_criacao: Mapped[datetime] = mapped_column(default=agora)
    data_efetivacao: Mapped[datetime]
    # Nulo na maioria dos casos: só faz sentido em transação que prevê
    # devolução. Compra de projeto, por exemplo, não tem retorno.
    data_retorno: Mapped[datetime | None] = mapped_column(default=None)
    origem: Mapped[str] = mapped_column(String(20), default=ORIGEM_MANUAL)
    # Impressão digital da linha do extrato, para não importar duas vezes o
    # mesmo arquivo. Deve incluir a conta no cálculo: a unicidade aqui é
    # global, porque TRANSACAO não carrega conta_id (o vínculo é via
    # TRANSAO_CONTA).
    # Em que este dinheiro entrou ou saiu. Nulo é estado legítimo e comum:
    # lançamento importado do extrato chega sem categoria, e classificar
    # depois é o fluxo normal. Sem nulo, a importação teria de inventar
    # uma categoria para cada linha.
    categoria_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("CATEGORIA.id"), index=True
    )
    # Quem pôs a categoria, e quando: é o que conta para as conquistas de
    # quem categoriza (src/categorizacao/). Nulos nos antigos e nos sem
    # categoria.
    categorizada_por: Mapped[UUID | None] = mapped_column(
        ForeignKey("USUARIO.id", ondelete="SET NULL"), index=True, default=None
    )
    categorizada_em: Mapped[datetime | None] = mapped_column(default=None)
    identificador_externo: Mapped[str | None] = mapped_column(
        String(128), unique=True, index=True
    )

    financeira: Mapped["TransacaoFinanceira | None"] = relationship(
        back_populates="transacao_rel", cascade="all, delete-orphan"
    )
    categoria: Mapped["Categoria | None"] = relationship()


class TransacaoFinanceira(Base):
    __tablename__ = "TRANSACAO_FINANCEIRA"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    valor: Mapped[Decimal] = mapped_column(Numeric(15, 5))
    credito: Mapped[bool] = mapped_column(default=False)
    transacao: Mapped[UUID] = mapped_column(ForeignKey("TRANSACAO.id"), unique=True)

    transacao_rel: Mapped["Transacao"] = relationship(back_populates="financeira")


class TransaoConta(Base):
    __tablename__ = "TRANSAO_CONTA"

    transacao_id: Mapped[UUID] = mapped_column(
        ForeignKey("TRANSACAO.id"), primary_key=True
    )
    conta_id: Mapped[UUID] = mapped_column(ForeignKey("CONTA.id"), primary_key=True)


class ArquivoImportado(Base):
    """Um arquivo de extrato que alguém já importou.

    Primeira barreira contra duplicação: o hash SHA-256 dos BYTES do
    arquivo, único por usuário. Mandar o mesmo arquivo duas vezes é
    recusado antes de se ler uma linha.

    Não é a única barreira, e nem poderia ser. Dois extratos de períodos
    que se sobrepõem têm hashes diferentes e linhas em comum; outro membro
    da conta pode importar o mesmo arquivo. Quem segura esses casos é a
    impressão digital de cada linha (TRANSACAO.identificador_externo).
    """

    __tablename__ = "ARQUIVO_IMPORTADO"
    __table_args__ = (
        UniqueConstraint(
            "usuario_id", "hash_sha256", name="ARQUIVO_IMPORTADO_usuario_hash_uq"
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    usuario_id: Mapped[UUID] = mapped_column(ForeignKey("USUARIO.id"))
    conta_id: Mapped[UUID] = mapped_column(ForeignKey("CONTA.id"), index=True)
    hash_sha256: Mapped[str] = mapped_column(String(64))
    nome_arquivo: Mapped[str] = mapped_column(String(255), default="")
    banco: Mapped[str] = mapped_column(String(20))
    formato: Mapped[str] = mapped_column(String(10))
    importado_em: Mapped[datetime] = mapped_column(default=agora)
    linhas_importadas: Mapped[int] = mapped_column(default=0)
    # Linhas que já existiam na conta (períodos sobrepostos, outro membro
    # que importou antes). Fica registrado para a pessoa entender por que
    # um extrato de 40 linhas trouxe só 12.
    linhas_ignoradas: Mapped[int] = mapped_column(default=0)


@event.listens_for(Usuario, "before_insert")
@event.listens_for(Usuario, "before_update")
def _indexar_busca(_mapper, _conexao, usuario: Usuario) -> None:
    """Mantém `busca` em dia com apelido e nome, por qualquer caminho.

    No evento do ORM, e não no serviço: usuário nasce no cadastro, no login
    pelo Google e no seed, e é editado no perfil. Lembrar de atualizar a
    coluna em cada um desses lugares é o tipo de coisa que se esquece.
    """
    usuario.busca = dobrar(
        " ".join(
            parte
            for parte in (
                usuario.apelido,
                usuario.nome,
                usuario.meio_nome,
                usuario.ultimo_nome,
            )
            if parte
        )
    )


class Contribuicao(Base):
    """O que uma pessoa deve ao caixa num mês.

    Por USUÁRIO e não por vínculo: quem sai do caixa leva o vínculo, mas o
    histórico do que devia e pagou fica. O valor e o vencimento são
    copiados na criação da linha, para que mudar a configuração depois não
    reescreva o passado. As linhas nascem quando alguém abre o caixa (ver
    `ServiceContribuicoes.sincronizar`), sem tarefa agendada.
    """

    __tablename__ = "CONTRIBUICAO"
    __table_args__ = (
        UniqueConstraint(
            "conta_id", "usuario_id", "competencia", name="uq_contribuicao_mes"
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    conta_id: Mapped[UUID] = mapped_column(ForeignKey("CONTA.id"), index=True)
    usuario_id: Mapped[UUID] = mapped_column(ForeignKey("USUARIO.id"), index=True)
    # Sempre o dia 1 do mês a que se refere.
    competencia: Mapped[date]
    vencimento: Mapped[date]
    valor_devido: Mapped[Decimal] = mapped_column(Numeric(15, 2))
    criada_em: Mapped[datetime] = mapped_column(default=agora)

    usuario: Mapped["Usuario"] = relationship()
    pagamentos: Mapped[list["PagamentoContribuicao"]] = relationship(
        back_populates="contribuicao", order_by="PagamentoContribuicao.declarado_em"
    )


class PagamentoContribuicao(Base):
    """Um pagamento declarado (ou registrado direto) de uma contribuição.

    Um mês pode ter vários: metade agora, metade depois. Só os confirmados
    contam para a situação do mês, e cada confirmação gera a entrada no
    caixa (`transacao_id`).

    Mas só UM aberto (declarado) por vez: com dois, a tesouraria confirmava
    os dois e o dinheiro entrava em dobro no caixa.
    """

    __tablename__ = "PAGAMENTO_CONTRIBUICAO"
    __table_args__ = (
        Index(
            "PAGAMENTO_CONTRIBUICAO_um_aberto_uq",
            "contribuicao_id",
            unique=True,
            postgresql_where=text("situacao = 'declarado'"),
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    contribuicao_id: Mapped[UUID] = mapped_column(
        ForeignKey("CONTRIBUICAO.id"), index=True
    )
    valor_declarado: Mapped[Decimal] = mapped_column(Numeric(15, 2))
    # O que a tesouraria conferiu no extrato. Pode diferir do declarado.
    valor_recebido: Mapped[Decimal | None] = mapped_column(
        Numeric(15, 2), default=None
    )
    situacao: Mapped[str] = mapped_column(String(12), default=PAGAMENTO_DECLARADO)
    observacao: Mapped[str] = mapped_column(String(200), default="")
    declarado_por: Mapped[UUID] = mapped_column(ForeignKey("USUARIO.id"))
    declarado_em: Mapped[datetime] = mapped_column(default=agora)
    conferido_por: Mapped[UUID | None] = mapped_column(
        ForeignKey("USUARIO.id"), default=None
    )
    conferido_em: Mapped[datetime | None] = mapped_column(default=None)
    # Obrigatório na contestação: quem declarou precisa saber o que corrigir.
    motivo: Mapped[str | None] = mapped_column(String(200), default=None)
    transacao_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("TRANSACAO.id"), default=None, index=True
    )
    # De onde saiu o dinheiro: a saída na conta pessoal de quem pagou. A
    # pessoa aponta um lançamento dela (já lançado ou vindo do extrato) ou,
    # sem isso, o Gefi cria a saída ao confirmar. Um lançamento é origem de
    # um pagamento só. SET NULL: apagar a própria saída é direito da pessoa,
    # e não pode desfazer o que o caixa recebeu.
    origem_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("TRANSACAO.id", ondelete="SET NULL"), default=None, unique=True
    )

    contribuicao: Mapped["Contribuicao"] = relationship(back_populates="pagamentos")
    quem_declarou: Mapped["Usuario"] = relationship(foreign_keys=[declarado_por])
    quem_conferiu: Mapped["Usuario | None"] = relationship(foreign_keys=[conferido_por])


# Depósitos de valor: onde o dinheiro fica guardado fora do saldo da conta.
DEPOSITO_TIPOS = ("poupanca", "fundo", "aplicacao", "titulo", "cotas")
MOVIMENTO_APORTE = "aporte"
MOVIMENTO_RESGATE = "resgate"
MOVIMENTO_ATUALIZACAO = "atualizacao"


class Deposito(Base):
    """Poupança, fundo, aplicação ou título: dinheiro guardado de uma conta.

    Não é lançamento. Tem regras próprias (docs/origem-do-dinheiro.md):

    - todo dinheiro que entra (APORTE) sai de um lançamento de saída da
      conta, e todo que volta (RESGATE) entra por um lançamento de entrada.
      Inclusive o montante inicial: depósito não nasce do nada;
    - o rendimento não é lançamento: a pessoa informa o saldo atual de
      tempos em tempos (ATUALIZAÇÃO), como vê no app do banco;
    - o saldo é derivado dos movimentos, nunca guardado.
    """

    __tablename__ = "DEPOSITO"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    conta_id: Mapped[UUID] = mapped_column(ForeignKey("CONTA.id"), index=True)
    nome: Mapped[str] = mapped_column(String(50))
    tipo: Mapped[str] = mapped_column(String(12))
    instituicao: Mapped[str] = mapped_column(String(50), default="")
    # Textos que identificam as movimentações deste depósito no extrato,
    # como "COTA CAPITAL", "APLICACAO RDC" e "RESGATE RDC": comum em
    # cooperativa, onde a cota e a aplicação são debitadas sozinhas todo
    # mês. Linha importada que contém um deles vira aporte, se for saída da
    # conta (dinheiro indo para o depósito), ou resgate, se for entrada.
    textos: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default="[]")
    criado_por: Mapped[UUID | None] = mapped_column(
        ForeignKey("USUARIO.id", ondelete="SET NULL"), default=None
    )
    criado_em: Mapped[datetime] = mapped_column(default=agora)
    encerrado_em: Mapped[datetime | None] = mapped_column(default=None)

    movimentos: Mapped[list["MovimentoDeposito"]] = relationship(
        back_populates="deposito",
        order_by="[MovimentoDeposito.data, MovimentoDeposito.criado_em]",
        cascade="all, delete-orphan",
    )


class MovimentoDeposito(Base):
    """Aporte, resgate ou atualização do saldo de um depósito.

    Aporte e resgate têm SEMPRE o lançamento correspondente na conta
    (`transacao_id`); a checagem garante isso no banco. RESTRICT na chave:
    apagar o lançamento deixaria dinheiro surgindo do nada, então se
    desfaz pelo depósito.
    """

    __tablename__ = "MOVIMENTO_DEPOSITO"
    __table_args__ = (
        CheckConstraint(
            "(tipo = 'atualizacao') = (transacao_id IS NULL)",
            name="MOVIMENTO_DEPOSITO_origem_ck",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    deposito_id: Mapped[UUID] = mapped_column(ForeignKey("DEPOSITO.id"), index=True)
    tipo: Mapped[str] = mapped_column(String(12))
    # Aporte e resgate: quanto entrou ou saiu. Atualização: o saldo informado.
    valor: Mapped[Decimal] = mapped_column(Numeric(15, 2))
    data: Mapped[datetime]
    transacao_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("TRANSACAO.id"), default=None, unique=True
    )
    observacao: Mapped[str] = mapped_column(String(200), default="")
    criado_por: Mapped[UUID | None] = mapped_column(
        ForeignKey("USUARIO.id", ondelete="SET NULL"), default=None
    )
    criado_em: Mapped[datetime] = mapped_column(default=agora)

    deposito: Mapped["Deposito"] = relationship(back_populates="movimentos")


# Quem escreveu uma mensagem na conversa com o Gefi.
AUTOR_PESSOA = "pessoa"
AUTOR_GEFI = "gefi"


class Conversa(Base):
    """Uma conversa da pessoa com o Gefi (ver src/inteligencia).

    `conta_id` é o foco: aberta de dentro de um caixa, a conversa fala dele.
    Nula, fala de tudo o que a pessoa vê. Só a dona lê e apaga.
    """

    __tablename__ = "CONVERSA"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    usuario_id: Mapped[UUID] = mapped_column(ForeignKey("USUARIO.id"), index=True)
    conta_id: Mapped[UUID | None] = mapped_column(ForeignKey("CONTA.id"), default=None)
    titulo: Mapped[str] = mapped_column(String(100), default="Nova conversa")
    criada_em: Mapped[datetime] = mapped_column(default=agora)
    atualizada_em: Mapped[datetime] = mapped_column(default=agora)

    mensagens: Mapped[list["Mensagem"]] = relationship(
        back_populates="conversa",
        order_by="Mensagem.criada_em",
        cascade="all, delete-orphan",
    )


class Mensagem(Base):
    __tablename__ = "MENSAGEM"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    conversa_id: Mapped[UUID] = mapped_column(ForeignKey("CONVERSA.id"), index=True)
    autor: Mapped[str] = mapped_column(String(10))
    texto: Mapped[str] = mapped_column(String(4000))
    # Qual provedor respondeu ("regras", e depois "inferencia", "mcp"...).
    provedor: Mapped[str | None] = mapped_column(String(30), default=None)
    # Complementos estruturados da resposta: ações (links) e sugestões de
    # pergunta. JSON porque cada provedor pode trazer o seu.
    extras: Mapped[dict] = mapped_column(JSONB, default=dict)
    criada_em: Mapped[datetime] = mapped_column(default=agora)

    conversa: Mapped["Conversa"] = relationship(back_populates="mensagens")


class InsightDispensado(Base):
    """Um insight que a pessoa dispensou, para não voltar a mostrá-lo.

    Insights são calculados na hora, não guardados; o que se guarda é só a
    recusa, pela chave estável do insight (que inclui o mês, então o mesmo
    tipo de aviso volta no mês seguinte se ainda valer).
    """

    __tablename__ = "INSIGHT_DISPENSADO"
    __table_args__ = (
        UniqueConstraint("usuario_id", "chave", name="uq_insight_dispensado"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    usuario_id: Mapped[UUID] = mapped_column(ForeignKey("USUARIO.id"), index=True)
    chave: Mapped[str] = mapped_column(String(200))
    dispensado_em: Mapped[datetime] = mapped_column(default=agora)
