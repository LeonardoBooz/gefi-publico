"""Alertas: as datas que importam, com aviso antes e dinheiro preparado.

Um alerta é uma data (que pode repetir: toda semana, todo mês, todo ano) e
os dias antes dela em que avisar. Em cima disso, três coisas opcionais:

- o valor a preparar e um projeto onde guardá-lo: o aviso diz quanto já
  está guardado e quanto guardar por mês até lá;
- tarefas que voltam a cada ocorrência (o presente, o restaurante);
- textos do extrato: a fatura paga aparece como lançamento, e o Gefi
  reconhece. Se a data passa sem ele, avisa uma vez.

Os avisos saem da verificação periódica (`verificar`, a mesma rodada que
avisa do plano) e, para o pagamento, logo depois de importar ou lançar.
Cada aviso fica registrado em ALERTA_DISPARO, então nada repete.

A agenda: cada alerta tem um link que abre o evento já preenchido no Google
Agenda, e cada pessoa pode ter um endereço .ics secreto que o Google Agenda
assina (Outras agendas > Adicionar por URL).
"""

import calendar
import hashlib
import logging
import secrets
from datetime import date, datetime, timedelta, timezone
from decimal import ROUND_CEILING, Decimal
from urllib.parse import urlencode
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from src.alertas.esquemas import (
    AgendaRead,
    AlertaCreate,
    AlertaRead,
    AlertaUpdate,
    ModeloDeAlerta,
    PagamentoDoAlerta,
    TarefaRead,
)
from src.orm.models import PAPEL_ADMINISTRADOR
from src.orm.models import Alerta as AlertaORM
from src.orm.models import AlertaDisparo as DisparoORM
from src.orm.models import Conta as ContaORM
from src.orm.models import Membros as MembroORM
from src.orm.models import Projeto as ProjetoORM
from src.orm.models import Reserva as ReservaORM
from src.orm.models import Transacao as TransacaoORM
from src.orm.models import TransacaoFinanceira as FinanceiraORM
from src.orm.models import TransaoConta as TransaoContaORM
from src.orm.models import Usuario as UsuarioORM
from src.service import conta_pessoal
from src.service.autorizacao import Permissao, garantir
from src.service.erros import ConflitoError, NaoEncontradoError, ProibidoError
from src.service.notificacoes import notificar
from src.service.painel import FUSO
from src.texto import dobrar

logger = logging.getLogger("gefi.alertas")

TIPO_AVISO = "alerta"
TIPO_PAGO = "alerta_pago"
TIPO_ATRASADO = "alerta_atrasado"
# Janela em volta da data em que um lançamento conta como o pagamento.
PAGO_ANTES = timedelta(days=15)
PAGO_DEPOIS = timedelta(days=10)
# Por quanto tempo, depois da data, a ocorrência ainda é "a atual".
ATUAL_DEPOIS = timedelta(days=10)
HORIZONTE = timedelta(days=400)
ALERTAS_POR_CONTA = 200


def _m(chave, titulo, icone, descricao, repeticao, antecedencias, tarefas=(), textos=(),
       pede_valor=False, pede_textos=False) -> ModeloDeAlerta:
    return ModeloDeAlerta(chave=chave, titulo=titulo, icone=icone, descricao=descricao, repeticao=repeticao,
                          antecedencias=list(antecedencias), tarefas=list(tarefas), textos=list(textos),
                          pede_valor=pede_valor, pede_textos=pede_textos)


MODELOS = [
    _m("aniversario_casamento", "Aniversário de casamento", "coracao",
       "Lembra com folga e já separa o dinheiro da comemoração.", "anual", [30, 14, 7, 1, 0],
       ["Reservar o restaurante", "Comprar o presente", "Marcar o salão", "Escrever o cartão"], pede_valor=True),
    _m("aniversario", "Aniversário", "presente",
       "De quem você não pode esquecer: família, amigos, quem importa.", "anual", [7, 1, 0],
       ["Comprar o presente", "Mandar mensagem"], pede_valor=True),
    _m("fatura", "Fatura do cartão", "recibo",
       "Avisa antes do vencimento e reconhece o pagamento no extrato; se não aparecer, avisa do atraso.",
       "mensal", [3, 0], textos=["PAGTO FATURA", "PAGAMENTO CARTAO"], pede_textos=True),
    _m("conta", "Conta a pagar", "moedas",
       "Aluguel, condomínio, escola: o que vence todo mês e é pago à mão.", "mensal", [3, 0], pede_textos=True),
    _m("evento", "Evento", "estrela",
       "Um compromisso com data: formatura, show, casamento de amigos.", "nenhuma", [14, 3, 0],
       ["Confirmar presença"], pede_valor=True),
    _m("viagem", "Viagem", "aviao",
       "Guarda aos poucos e lembra do que preparar antes de ir.", "nenhuma", [60, 30, 7, 1],
       ["Comprar as passagens", "Reservar a hospedagem", "Seguro viagem"], pede_valor=True),
    _m("imposto", "IPVA ou IPTU", "casa",
       "Imposto anual: dá para guardar por mês e não levar susto.", "anual", [30, 7, 0], pede_valor=True),
    _m("assinatura", "Renovação de assinatura", "assinatura",
       "Anuidade, domínio, seguro: decida se renova antes de cobrar.", "anual", [15, 3],
       ["Decidir se renova"], pede_valor=True),
]
MODELOS_POR_CHAVE = {m.chave: m for m in MODELOS}


# --- datas ------------------------------------------------------------------

def _no_mes(ano: int, mes: int, dia: int) -> date:
    """O dia no mês, ou o último dia dele (31 em fevereiro vira 28 ou 29)."""
    return date(ano, mes, min(dia, calendar.monthrange(ano, mes)[1]))


def ocorrencias(alerta: AlertaORM, de: date, ate: date) -> list[date]:
    """As datas do alerta entre `de` e `ate`, inclusive."""
    base = alerta.data
    if ate < base:
        return []
    inicio = max(de, base)
    saida: list[date] = []
    if alerta.repeticao == "nenhuma":
        return [base] if de <= base <= ate else []
    if alerta.repeticao == "semanal":
        atual = base + timedelta(days=7 * -(-(inicio - base).days // 7))
        while atual <= ate:
            saida.append(atual)
            atual += timedelta(days=7)
        return saida
    if alerta.repeticao == "mensal":
        ano, mes = inicio.year, inicio.month
        while True:
            atual = _no_mes(ano, mes, base.day)
            if atual > ate:
                return saida
            if atual >= inicio:
                saida.append(atual)
            ano, mes = (ano + 1, 1) if mes == 12 else (ano, mes + 1)
    for ano in range(inicio.year, ate.year + 1):  # anual
        atual = _no_mes(ano, base.month, base.day)
        if inicio <= atual <= ate:
            saida.append(atual)
    return saida


def proxima(alerta: AlertaORM, hoje: date) -> date | None:
    datas = ocorrencias(alerta, hoje, hoje + HORIZONTE)
    return datas[0] if datas else None


def anterior(alerta: AlertaORM, hoje: date) -> date | None:
    datas = ocorrencias(alerta, hoje - HORIZONTE, hoje - timedelta(days=1))
    return datas[-1] if datas else None


def _hoje() -> date:
    return datetime.now(FUSO).date()


def _moeda(valor: Decimal) -> str:
    inteiro, centavos = f"{valor:,.2f}".split(".")
    return f"R$ {inteiro.replace(',', '.')},{centavos}"


def _meses_ate(hoje: date, alvo: date) -> int:
    return max(1, (alvo.year - hoje.year) * 12 + alvo.month - hoje.month)


# --- o que já está guardado ----------------------------------------------------

def _reservado(session: Session, alerta: AlertaORM) -> Decimal | None:
    if alerta.projeto_id is None:
        return None
    return session.scalar(
        select(func.coalesce(func.sum(ReservaORM.valor), 0)).where(ReservaORM.projeto_id == alerta.projeto_id)
    )


def _por_mes(alerta: AlertaORM, reservado: Decimal | None, prox: date | None, hoje: date) -> Decimal | None:
    if alerta.valor is None or prox is None:
        return None
    falta = alerta.valor - (reservado or Decimal(0))
    if falta <= 0:
        return Decimal("0.00")
    return (falta / _meses_ate(hoje, prox)).quantize(Decimal("0.01"), rounding=ROUND_CEILING)


# --- pagamento no extrato ------------------------------------------------------

def _pagamento_de(session: Session, alerta: AlertaORM, ocorrencia: date) -> TransacaoORM | None:
    """O lançamento de saída que mostra que esta ocorrência foi paga."""
    if not alerta.textos:
        return None
    usados = select(DisparoORM.transacao_id).where(
        DisparoORM.alerta_id == alerta.id, DisparoORM.transacao_id.is_not(None),
        DisparoORM.ocorrencia != ocorrencia,
    )
    inicio = datetime.combine(ocorrencia - PAGO_ANTES, datetime.min.time(), FUSO)
    fim = datetime.combine(ocorrencia + PAGO_DEPOIS, datetime.max.time(), FUSO)
    candidatas = session.scalars(
        select(TransacaoORM)
        .join(TransaoContaORM, TransaoContaORM.transacao_id == TransacaoORM.id)
        .join(FinanceiraORM, FinanceiraORM.transacao == TransacaoORM.id)
        .where(TransaoContaORM.conta_id == alerta.conta_id,
               FinanceiraORM.credito.is_(False),
               TransacaoORM.data_efetivacao >= inicio,
               TransacaoORM.data_efetivacao <= fim,
               TransacaoORM.id.not_in(usados))
        .order_by(TransacaoORM.data_efetivacao)
    ).all()
    textos = [dobrar(t) for t in alerta.textos]
    return next((t for t in candidatas if any(x in dobrar(t.descricao) for x in textos)), None)


def _disparado(session: Session, alerta_id: UUID, ocorrencia: date, chave: str) -> DisparoORM | None:
    return session.scalars(
        select(DisparoORM).where(DisparoORM.alerta_id == alerta_id, DisparoORM.ocorrencia == ocorrencia,
                                 DisparoORM.chave == chave)
    ).first()


def _registrar(session: Session, alerta_id: UUID, ocorrencia: date, chave: str,
               transacao_id: UUID | None = None) -> bool:
    """Grava o disparo; falso se outra rodada já gravou (então não avisa de novo)."""
    gravado = session.scalar(
        insert(DisparoORM)
        .values(alerta_id=alerta_id, ocorrencia=ocorrencia, chave=chave, transacao_id=transacao_id)
        .on_conflict_do_nothing()
        .returning(DisparoORM.id)
    )
    session.commit()
    return gravado is not None


def _destinatarios(session: Session, alerta: AlertaORM) -> set[UUID]:
    """Na conta pessoal, a pessoa; no caixa, todos os membros."""
    return set(session.scalars(select(MembroORM.membro).where(MembroORM.conta == alerta.conta_id)))


def _ocorrencia_atual(alerta: AlertaORM, hoje: date) -> date | None:
    """A que está em jogo: a que passou há pouco (pode estar atrasada) ou a próxima."""
    antes = anterior(alerta, hoje)
    if antes is not None and hoje - antes <= ATUAL_DEPOIS:
        return antes
    return proxima(alerta, hoje)


# --- a rodada de verificação -----------------------------------------------------

def _texto_do_aviso(session: Session, alerta: AlertaORM, ocorrencia: date, hoje: date) -> tuple[str, str]:
    dias = (ocorrencia - hoje).days
    quando = "Hoje" if dias == 0 else "Amanhã" if dias == 1 else f"Faltam {dias} dias"
    titulo = f"{quando}: {alerta.titulo}" + ("" if dias == 0 else f" ({ocorrencia:%d/%m})")
    partes = []
    if alerta.valor is not None:
        reservado = _reservado(session, alerta)
        if reservado is not None:
            partes.append(f"Guardado {_moeda(reservado)} de {_moeda(alerta.valor)}.")
            por_mes = _por_mes(alerta, reservado, ocorrencia, hoje)
            if por_mes and dias > 31:
                partes.append(f"Guarde {_moeda(por_mes)} por mês para chegar lá.")
        else:
            partes.append(f"Previsto: {_moeda(alerta.valor)}.")
    pendentes = [t["texto"] for t in alerta.tarefas if not t.get("feito")]
    if pendentes and alerta.tarefas_de == ocorrencia:
        partes.append("Falta: " + ", ".join(pendentes[:4]).lower() + ("…" if len(pendentes) > 4 else "."))
    elif pendentes:
        partes.append("Falta: " + ", ".join(pendentes[:4]).lower() + ".")
    return titulo, " ".join(partes)


def _renovar_tarefas(alerta: AlertaORM, ocorrencia: date | None) -> None:
    """As tarefas recomeçam a cada ocorrência: o presente do ano passado não vale."""
    if ocorrencia is not None and alerta.tarefas and alerta.tarefas_de != ocorrencia:
        alerta.tarefas = [{"texto": t["texto"], "feito": False} for t in alerta.tarefas]
        alerta.tarefas_de = ocorrencia


def _conferir_pagamento(session: Session, alerta: AlertaORM, ocorrencia: date, hoje: date) -> None:
    if _disparado(session, alerta.id, ocorrencia, "pago"):
        return
    pago = _pagamento_de(session, alerta, ocorrencia)
    if pago is not None:
        if _registrar(session, alerta.id, ocorrencia, "pago", pago.id):
            valor = session.scalar(select(FinanceiraORM.valor).where(FinanceiraORM.transacao == pago.id))
            notificar(session, _destinatarios(session, alerta), TIPO_PAGO,
                      f"{alerta.titulo}: pagamento reconhecido",
                      f"{pago.descricao} — {_moeda(Decimal(valor))} em {pago.data_efetivacao.astimezone(FUSO):%d/%m}.",
                      "/alertas", alerta.conta_id)
        return
    # Só cobra o que venceu depois de o alerta existir: quem cadastra hoje
    # não recebe "não achei o pagamento" do mês passado.
    if hoje > ocorrencia and hoje - ocorrencia <= PAGO_DEPOIS and ocorrencia >= alerta.criado_em.astimezone(FUSO).date():
        if _registrar(session, alerta.id, ocorrencia, "atrasado"):
            notificar(session, _destinatarios(session, alerta), TIPO_ATRASADO,
                      f"{alerta.titulo}: não achei o pagamento",
                      f"Venceu em {ocorrencia:%d/%m} e nenhum lançamento do extrato bateu com "
                      f"{', '.join(alerta.textos)}. Se já pagou, importe o extrato.",
                      "/alertas", alerta.conta_id)


def verificar(session: Session, hoje: date | None = None, conta_id: UUID | None = None,
              so_pagamentos: bool = False) -> int:
    """Dá os avisos devidos e confere pagamentos. Devolve quantos alertas olhou."""
    hoje = hoje or _hoje()
    consulta = select(AlertaORM).where(AlertaORM.ativo.is_(True))
    if conta_id is not None:
        consulta = consulta.where(AlertaORM.conta_id == conta_id)
    if so_pagamentos:
        consulta = consulta.where(func.jsonb_array_length(AlertaORM.textos) > 0)
    alertas = list(session.scalars(consulta))
    for alerta in alertas:
        prox = proxima(alerta, hoje)
        if alerta.textos:
            for ocorrencia in {o for o in (anterior(alerta, hoje), prox) if o is not None}:
                if ocorrencia - hoje <= PAGO_ANTES:
                    _conferir_pagamento(session, alerta, ocorrencia, hoje)
        if so_pagamentos or prox is None:
            continue
        _renovar_tarefas(alerta, prox)
        session.commit()
        if alerta.textos and _disparado(session, alerta.id, prox, "pago"):
            continue  # já pago: não precisa lembrar
        dias = (prox - hoje).days
        alcancadas = [d for d in alerta.antecedencias if d >= dias]
        if not alcancadas:
            continue
        if _registrar(session, alerta.id, prox, f"antes_{min(alcancadas)}"):
            titulo, texto = _texto_do_aviso(session, alerta, prox, hoje)
            notificar(session, _destinatarios(session, alerta), TIPO_AVISO, titulo, texto, "/alertas", alerta.conta_id)
    return len(alertas)


def depois_de_lancar(session: Session, conta_id: UUID) -> None:
    """Chamado depois de importar extrato ou lançar à mão: a fatura pode ter chegado.

    Nunca falha para quem chama: o lançamento já está gravado, e a rodada
    periódica confere de novo daqui a pouco.
    """
    try:
        verificar(session, conta_id=conta_id, so_pagamentos=True)
    except Exception:
        session.rollback()
        logger.exception("Falha ao conferir pagamentos de alertas da conta %s", conta_id)


# --- Google Agenda ---------------------------------------------------------------

RRULE = {"semanal": "RRULE:FREQ=WEEKLY", "mensal": "RRULE:FREQ=MONTHLY", "anual": "RRULE:FREQ=YEARLY"}


def _detalhes(alerta: AlertaORM) -> str:
    linhas = [alerta.descricao] if alerta.descricao else []
    if alerta.valor is not None:
        linhas.append(f"Valor previsto: {_moeda(alerta.valor)}")
    if alerta.tarefas:
        linhas.append("Tarefas: " + "; ".join(t["texto"] for t in alerta.tarefas))
    linhas.append("Criado no Gefi.")
    return "\n".join(linhas)


def link_google_agenda(alerta: AlertaORM, inicio: date | None = None) -> str:
    """Abre o evento de dia inteiro já preenchido; a pessoa só confirma."""
    dia = inicio or alerta.data
    parametros = {
        "action": "TEMPLATE",
        "text": alerta.titulo,
        "dates": f"{dia:%Y%m%d}/{dia + timedelta(days=1):%Y%m%d}",
        "details": _detalhes(alerta),
    }
    if alerta.repeticao in RRULE:
        parametros["recur"] = RRULE[alerta.repeticao]
    return "https://calendar.google.com/calendar/render?" + urlencode(parametros)


def _escapar_ics(texto: str) -> str:
    return texto.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _dobrar_linha(linha: str) -> str:
    """Linhas de até 75 bytes, continuadas com espaço (RFC 5545)."""
    bruto = linha.encode()
    if len(bruto) <= 75:
        return linha
    partes, atual = [], b""
    for caractere in linha:
        pedaco = caractere.encode()
        if len(atual) + len(pedaco) > (75 if not partes else 74):
            partes.append(atual.decode())
            atual = b""
        atual += pedaco
    partes.append(atual.decode())
    return "\r\n ".join(partes)


def agenda_ics(alertas: list[AlertaORM], agora: datetime) -> str:
    carimbo = agora.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    linhas = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Gefi//Alertas//PT-BR", "CALSCALE:GREGORIAN",
              "METHOD:PUBLISH", "X-WR-CALNAME:Gefi", "X-WR-TIMEZONE:America/Sao_Paulo"]
    for alerta in alertas:
        linhas += [
            "BEGIN:VEVENT",
            f"UID:{alerta.id}@gefi",
            f"DTSTAMP:{carimbo}",
            f"DTSTART;VALUE=DATE:{alerta.data:%Y%m%d}",
            f"DTEND;VALUE=DATE:{alerta.data + timedelta(days=1):%Y%m%d}",
            f"SUMMARY:{_escapar_ics(alerta.titulo)}",
            f"DESCRIPTION:{_escapar_ics(_detalhes(alerta))}",
            "TRANSP:TRANSPARENT",
        ]
        if alerta.repeticao in RRULE:
            linhas.append(RRULE[alerta.repeticao])
        for dias in alerta.antecedencias:
            linhas += ["BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{_escapar_ics(alerta.titulo)}",
                       f"TRIGGER:-P{dias}D" if dias else "TRIGGER:PT9H", "END:VALARM"]
        linhas.append("END:VEVENT")
    linhas.append("END:VCALENDAR")
    return "\r\n".join(_dobrar_linha(l) for l in linhas) + "\r\n"


def _hash(segredo: str) -> str:
    return hashlib.sha256(segredo.encode()).hexdigest()


# --- o serviço --------------------------------------------------------------------

class ServiceAlertas:
    def __init__(self, session: Session) -> None:
        self.session = session

    def _vinculos(self, usuario_id: UUID) -> dict[UUID, tuple[ContaORM, MembroORM]]:
        linhas = self.session.execute(
            select(ContaORM, MembroORM).join(MembroORM, MembroORM.conta == ContaORM.id)
            .where(MembroORM.membro == usuario_id)
        ).all()
        return {conta.id: (conta, membro) for conta, membro in linhas}

    def _alerta(self, alerta_id: UUID, usuario_id: UUID) -> tuple[AlertaORM, MembroORM]:
        alerta = self.session.get(AlertaORM, alerta_id)
        if alerta is None:
            raise NaoEncontradoError("Alerta não encontrado")
        try:
            membro = garantir(self.session, Permissao.VER_CONTA, alerta.conta_id, usuario_id)
        except NaoEncontradoError:
            raise NaoEncontradoError("Alerta não encontrado") from None
        return alerta, membro

    @staticmethod
    def _pode_editar(alerta: AlertaORM, membro: MembroORM) -> bool:
        return alerta.criado_por == membro.membro or membro.papel == PAPEL_ADMINISTRADOR

    def _editavel(self, alerta_id: UUID, usuario_id: UUID) -> AlertaORM:
        alerta, membro = self._alerta(alerta_id, usuario_id)
        if not self._pode_editar(alerta, membro):
            raise ProibidoError("Só quem criou o alerta (ou a administração do caixa) muda ele")
        return alerta

    def modelos(self) -> list[ModeloDeAlerta]:
        return MODELOS

    def listar(self, usuario_id: UUID, hoje: date | None = None) -> list[AlertaRead]:
        hoje = hoje or _hoje()
        vinculos = self._vinculos(usuario_id)
        alertas = self.session.scalars(
            select(AlertaORM).where(AlertaORM.conta_id.in_(list(vinculos)))
        ).all()
        lidos = [self._ler(a, *vinculos[a.conta_id], hoje) for a in alertas]
        # Os próximos primeiro; os que já passaram (sem repetição) no fim.
        return sorted(lidos, key=lambda a: (a.proxima is None, a.proxima or date.max, a.titulo))

    def buscar(self, alerta_id: UUID, usuario_id: UUID) -> AlertaRead:
        alerta, membro = self._alerta(alerta_id, usuario_id)
        return self._ler(alerta, self.session.get(ContaORM, alerta.conta_id), membro, _hoje())

    def _ler(self, alerta: AlertaORM, conta: ContaORM, membro: MembroORM, hoje: date) -> AlertaRead:
        prox = proxima(alerta, hoje)
        reservado = _reservado(self.session, alerta)
        projeto = self.session.get(ProjetoORM, alerta.projeto_id) if alerta.projeto_id else None
        tarefas_valem = alerta.tarefas_de is None or alerta.tarefas_de == prox
        return AlertaRead(
            id=alerta.id, conta_id=conta.id, conta_nome=conta.nome, conta_tipo=conta.tipo,
            modelo=alerta.modelo, titulo=alerta.titulo, descricao=alerta.descricao, icone=alerta.icone,
            data=alerta.data, repeticao=alerta.repeticao, antecedencias=list(alerta.antecedencias or []),
            valor=alerta.valor, textos=list(alerta.textos or []),
            tarefas=[TarefaRead(texto=t["texto"], feito=bool(t.get("feito")) and tarefas_valem)
                     for t in alerta.tarefas or []],
            ativo=alerta.ativo, proxima=prox, dias=(prox - hoje).days if prox else None,
            projeto_id=projeto.id if projeto else None, projeto_nome=projeto.nome if projeto else None,
            reservado=reservado, por_mes=_por_mes(alerta, reservado, prox, hoje),
            pagamento=self._pagamento(alerta, hoje),
            google_agenda=link_google_agenda(alerta),
            meu=alerta.criado_por == membro.membro,
            pode_editar=self._pode_editar(alerta, membro),
        )

    def _pagamento(self, alerta: AlertaORM, hoje: date) -> PagamentoDoAlerta | None:
        if not alerta.textos:
            return None
        ocorrencia = _ocorrencia_atual(alerta, hoje)
        if ocorrencia is None:
            return None
        pago = _disparado(self.session, alerta.id, ocorrencia, "pago")
        if pago is not None:
            transacao = self.session.get(TransacaoORM, pago.transacao_id) if pago.transacao_id else None
            valor = self.session.scalar(
                select(FinanceiraORM.valor).where(FinanceiraORM.transacao == transacao.id)) if transacao else None
            return PagamentoDoAlerta(ocorrencia=ocorrencia, situacao="pago",
                                     transacao_id=transacao.id if transacao else None,
                                     descricao=transacao.descricao if transacao else None,
                                     valor=Decimal(valor).quantize(Decimal("0.01")) if valor is not None else None)
        return PagamentoDoAlerta(ocorrencia=ocorrencia, situacao="atrasado" if ocorrencia < hoje else "aguardando")

    def criar(self, dados: AlertaCreate, usuario_id: UUID) -> AlertaRead:
        conta_id = dados.conta_id or conta_pessoal.garantir(self.session, usuario_id).id
        garantir(self.session, Permissao.VER_CONTA, conta_id, usuario_id)
        quantos = self.session.scalar(select(func.count()).where(AlertaORM.conta_id == conta_id)) or 0
        if quantos >= ALERTAS_POR_CONTA:
            raise ConflitoError(f"Limite de {ALERTAS_POR_CONTA} alertas por conta")
        modelo = MODELOS_POR_CHAVE.get(dados.modelo)
        alerta = AlertaORM(
            conta_id=conta_id, criado_por=usuario_id,
            modelo=modelo.chave if modelo else "personalizado",
            titulo=dados.titulo, descricao=dados.descricao,
            icone=dados.icone if dados.icone != "sino" or not modelo else modelo.icone,
            data=dados.data, repeticao=dados.repeticao, antecedencias=dados.antecedencias,
            valor=dados.valor, textos=dados.textos,
            tarefas=[{"texto": t, "feito": False} for t in dados.tarefas],
        )
        self.session.add(alerta)
        self.session.commit()
        # O aviso que já cabe (um alerta para daqui a 5 dias avisa agora).
        verificar(self.session, conta_id=conta_id)
        return self.buscar(alerta.id, usuario_id)

    def atualizar(self, alerta_id: UUID, dados: AlertaUpdate, usuario_id: UUID) -> AlertaRead:
        alerta = self._editavel(alerta_id, usuario_id)
        campos = dados.model_dump(exclude_unset=True)
        if "titulo" in campos and campos["titulo"] is not None:
            campos["titulo"] = " ".join(campos["titulo"].split())
        if "tarefas" in campos and campos["tarefas"] is not None:
            feitas = {t["texto"] for t in alerta.tarefas if t.get("feito")}
            campos["tarefas"] = [{"texto": t, "feito": t in feitas} for t in campos["tarefas"]]
        for campo, valor in campos.items():
            if valor is None and campo != "valor":
                continue
            setattr(alerta, campo, valor)
        self.session.commit()
        return self.buscar(alerta.id, usuario_id)

    def marcar_tarefa(self, alerta_id: UUID, indice: int, feito: bool, usuario_id: UUID) -> AlertaRead:
        # Marcar tarefa é de quem vê o alerta: no caixa, qualquer um ajuda.
        alerta, _ = self._alerta(alerta_id, usuario_id)
        if not 0 <= indice < len(alerta.tarefas):
            raise NaoEncontradoError("Tarefa não encontrada")
        _renovar_tarefas(alerta, proxima(alerta, _hoje()))
        tarefas = [dict(t) for t in alerta.tarefas]
        tarefas[indice]["feito"] = feito
        alerta.tarefas = tarefas
        self.session.commit()
        return self.buscar(alerta.id, usuario_id)

    def apagar(self, alerta_id: UUID, usuario_id: UUID) -> None:
        alerta = self._editavel(alerta_id, usuario_id)
        self.session.delete(alerta)
        self.session.commit()

    def preparar(self, alerta_id: UUID, valor: Decimal | None, usuario_id: UUID) -> AlertaRead:
        """Cria o projeto onde guardar o dinheiro do alerta (ou devolve o que já existe)."""
        alerta = self._editavel(alerta_id, usuario_id)
        if alerta.projeto_id is not None:
            return self.buscar(alerta.id, usuario_id)
        if valor is not None:
            alerta.valor = valor
        if alerta.valor is None:
            raise ConflitoError("Diga quanto quer guardar para este alerta")
        membro = garantir(self.session, Permissao.VER_CONTA, alerta.conta_id, usuario_id)
        prox = proxima(alerta, _hoje())
        projeto = ProjetoORM(
            conta_id=alerta.conta_id, criado_por=membro.id, nome=alerta.titulo[:50],
            descricao=f"Para {alerta.titulo}" + (f" em {prox:%d/%m/%Y}" if prox else "") + " (alerta do Gefi).",
            valor_alvo=alerta.valor,
        )
        self.session.add(projeto)
        self.session.flush()
        alerta.projeto_id = projeto.id
        self.session.commit()
        return self.buscar(alerta.id, usuario_id)

    # --- agenda ---

    def agenda(self, usuario: UsuarioORM) -> AgendaRead:
        return AgendaRead(ativa=usuario.agenda_hash is not None)

    def criar_agenda(self, usuario: UsuarioORM, base_url: str) -> AgendaRead:
        segredo = secrets.token_urlsafe(24)
        usuario.agenda_hash = _hash(segredo)
        self.session.commit()
        return AgendaRead(ativa=True, url=f"{base_url.rstrip('/')}/alertas/agenda/{segredo}.ics")

    def desligar_agenda(self, usuario: UsuarioORM) -> None:
        usuario.agenda_hash = None
        self.session.commit()

    def agenda_por_segredo(self, segredo: str) -> str | None:
        usuario = self.session.scalars(
            select(UsuarioORM).where(UsuarioORM.agenda_hash == _hash(segredo))
        ).first()
        if usuario is None or usuario.conta_excluida:
            return None
        vinculos = self._vinculos(usuario.id)
        alertas = list(self.session.scalars(
            select(AlertaORM).where(AlertaORM.conta_id.in_(list(vinculos)), AlertaORM.ativo.is_(True))
            .order_by(AlertaORM.data)
        ))
        return agenda_ics(alertas, datetime.now(FUSO))
