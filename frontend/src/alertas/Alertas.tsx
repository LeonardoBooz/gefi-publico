import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useMemo, useState } from "react";

import { chamar } from "../api/cliente";
import type { AgendaRead, AlertaRead, ModeloDeAlerta } from "../api/tipos";
import { mensagemDoErro } from "../autenticacao/useSessao";
import { IconeCategoria } from "../categorias/IconesCategoria";
import { useContaPessoal, useContas } from "../contas/useContas";
import { TextosDoExtrato } from "../depositos/TextosDoExtrato";
import { moeda } from "../formato";
import { Alerta as Aviso } from "../ui/Alerta";
import { Cartao } from "../ui/Cartao";
import { IconeCheque, IconeLixeira, IconeMais } from "../ui/Icones";

const CHAVE = ["alertas"];
const REPETICOES = { nenhuma: "Uma vez", semanal: "Toda semana", mensal: "Todo mês", anual: "Todo ano" } as const;
type Repeticao = keyof typeof REPETICOES;

function dataBr(iso: string) {
  const [a, m, d] = iso.split("-");
  return `${d}/${m}/${a}`;
}

function quando(dias: number | null | undefined) {
  if (dias === null || dias === undefined) return "Já passou";
  if (dias === 0) return "Hoje";
  if (dias === 1) return "Amanhã";
  if (dias < 60) return `Em ${dias} dias`;
  return `Em ${Math.round(dias / 30)} meses`;
}

/**
 * Alertas: as datas que importam, com aviso antes e o dinheiro preparado.
 *
 * Começa de um modelo pronto (aniversário de casamento, fatura, viagem…)
 * ou do zero. Cada alerta pode guardar dinheiro num projeto, ter tarefas
 * que voltam a cada vez e reconhecer o pagamento no extrato. Tudo vai para
 * o Google Agenda num toque, ou de uma vez pelo endereço da agenda.
 */
export function Alertas() {
  const lista = useQuery({ queryKey: CHAVE, queryFn: () => chamar<AlertaRead[]>("/alertas/") });
  const [novo, setNovo] = useState(false);

  return (
    <div className="mx-auto flex max-w-4xl flex-col gap-5">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div className="flex flex-col gap-1">
          <h1 className="text-2xl font-semibold tracking-tight text-conteudo">Alertas</h1>
          <p className="text-sm text-conteudo-sutil">
            Aniversários, faturas, viagens: o Gefi avisa antes e ajuda a ter o dinheiro pronto no dia.
          </p>
        </div>
        {!novo && (
          <button
            type="button"
            onClick={() => setNovo(true)}
            className="flex items-center gap-2 rounded-lg bg-marca px-4 py-2 text-sm font-medium text-marca-conteudo hover:bg-marca-forte"
          >
            <IconeMais className="size-4" /> Novo alerta
          </button>
        )}
      </header>

      {novo && <NovoAlerta aoTerminar={() => setNovo(false)} />}

      {lista.isError && <Aviso tom="erro">{mensagemDoErro(lista.error)}</Aviso>}
      {lista.data && lista.data.length === 0 && !novo && (
        <Cartao>
          <p className="text-sm text-conteudo-sutil">
            Nenhum alerta ainda. Comece por uma data que você não pode esquecer: um aniversário, a fatura do cartão, a
            próxima viagem.
          </p>
        </Cartao>
      )}
      {lista.data?.map((a) => <CartaoAlerta key={a.id} alerta={a} />)}

      <Agenda />
    </div>
  );
}

function NovoAlerta({ aoTerminar }: { aoTerminar: () => void }) {
  const modelos = useQuery({ queryKey: ["alertas", "modelos"], queryFn: () => chamar<ModeloDeAlerta[]>("/alertas/modelos") });
  const [modelo, setModelo] = useState<ModeloDeAlerta | "zero" | null>(null);

  if (modelo === null) {
    return (
      <Cartao titulo="Escolha um ponto de partida" acao={<button type="button" onClick={aoTerminar} className="text-sm text-conteudo-sutil hover:text-conteudo">Cancelar</button>}>
        <div className="grid gap-2 sm:grid-cols-2">
          {modelos.data?.map((m) => (
            <button
              key={m.chave}
              type="button"
              onClick={() => setModelo(m)}
              className="flex items-start gap-3 rounded-lg border border-borda p-3 text-left hover:border-marca hover:bg-marca-fraca"
            >
              <span className="grid size-9 shrink-0 place-items-center rounded-lg bg-superficie-sutil text-marca">
                <IconeCategoria icone={m.icone} className="size-5" />
              </span>
              <span>
                <span className="block text-sm font-medium text-conteudo">{m.titulo}</span>
                <span className="block text-xs text-conteudo-sutil">{m.descricao}</span>
              </span>
            </button>
          ))}
          <button
            type="button"
            onClick={() => setModelo("zero")}
            className="flex items-center gap-3 rounded-lg border border-dashed border-borda-forte p-3 text-left hover:border-marca"
          >
            <span className="grid size-9 shrink-0 place-items-center rounded-lg text-conteudo-sutil">
              <IconeMais className="size-5" />
            </span>
            <span className="text-sm font-medium text-conteudo">Criar do zero</span>
          </button>
        </div>
      </Cartao>
    );
  }
  return <FormularioAlerta modelo={modelo === "zero" ? null : modelo} aoVoltar={() => setModelo(null)} aoTerminar={aoTerminar} />;
}

function FormularioAlerta({ modelo, aoVoltar, aoTerminar }: {
  modelo: ModeloDeAlerta | null; aoVoltar: () => void; aoTerminar: () => void;
}) {
  const clienteQuery = useQueryClient();
  const pessoal = useContaPessoal();
  const contas = useContas();
  const opcoes = useMemo(
    () => [...(pessoal.data ? [pessoal.data] : []), ...(contas.data ?? []).filter((c) => c.id !== pessoal.data?.id)],
    [pessoal.data, contas.data],
  );
  const [titulo, setTitulo] = useState(modelo?.titulo ?? "");
  const [data, setData] = useState("");
  const [repeticao, setRepeticao] = useState<Repeticao>(modelo?.repeticao ?? "nenhuma");
  const [antecedencias, setAntecedencias] = useState((modelo?.antecedencias ?? [7, 1, 0]).join(", "));
  const [valor, setValor] = useState("");
  const [textos, setTextos] = useState<string[]>(modelo?.textos ?? []);
  const [tarefas, setTarefas] = useState<string[]>(modelo?.tarefas ?? []);
  const [contaId, setContaId] = useState("");

  const criar = useMutation({
    mutationFn: () =>
      chamar<AlertaRead>("/alertas/", {
        metodo: "POST",
        corpo: {
          modelo: modelo?.chave ?? "personalizado",
          icone: modelo?.icone ?? "sino",
          titulo,
          data,
          repeticao,
          antecedencias: antecedencias.split(/[,\s]+/).filter(Boolean).map(Number).filter((n) => Number.isFinite(n)),
          valor: valor ? valor.replace(",", ".") : null,
          textos,
          tarefas,
          conta_id: contaId || null,
        },
      }),
    onSuccess: () => {
      clienteQuery.invalidateQueries({ queryKey: CHAVE });
      clienteQuery.invalidateQueries({ queryKey: ["notificacoes"] });
      aoTerminar();
    },
  });

  const enviar = (e: FormEvent) => {
    e.preventDefault();
    criar.mutate();
  };

  const campo = "h-10 w-full rounded-md border border-borda-forte bg-superficie px-3 text-sm text-conteudo";
  return (
    <Cartao titulo={modelo ? modelo.titulo : "Novo alerta"} acao={<button type="button" onClick={aoVoltar} className="text-sm text-conteudo-sutil hover:text-conteudo">Voltar</button>}>
      <form onSubmit={enviar} className="flex flex-col gap-4">
        <div className="grid gap-4 sm:grid-cols-2">
          <label className="flex flex-col gap-1.5 text-sm font-medium text-conteudo">
            Nome
            <input value={titulo} onChange={(e) => setTitulo(e.target.value)} maxLength={80} required className={campo}
              placeholder={modelo?.chave === "aniversario" ? "Aniversário da Ana" : "Do que lembrar"} />
          </label>
          <label className="flex flex-col gap-1.5 text-sm font-medium text-conteudo">
            {repeticao === "mensal" ? "Primeiro vencimento" : "Data"}
            <input type="date" value={data} onChange={(e) => setData(e.target.value)} required className={campo} />
          </label>
          <label className="flex flex-col gap-1.5 text-sm font-medium text-conteudo">
            Repete
            <select value={repeticao} onChange={(e) => setRepeticao(e.target.value as Repeticao)} className={campo}>
              {Object.entries(REPETICOES).map(([v, r]) => <option key={v} value={v}>{r}</option>)}
            </select>
          </label>
          <label className="flex flex-col gap-1.5 text-sm font-medium text-conteudo">
            Avisar quantos dias antes
            <input value={antecedencias} onChange={(e) => setAntecedencias(e.target.value)} className={campo} placeholder="30, 7, 1, 0" />
            <span className="text-xs font-normal text-conteudo-fraco">0 é no próprio dia.</span>
          </label>
          {(modelo === null || modelo.pede_valor) && (
            <label className="flex flex-col gap-1.5 text-sm font-medium text-conteudo">
              Quanto vai precisar (opcional)
              <input value={valor} onChange={(e) => setValor(e.target.value)} inputMode="decimal" className={campo} placeholder="1.500,00" />
              <span className="text-xs font-normal text-conteudo-fraco">Depois dá para começar a guardar num projeto.</span>
            </label>
          )}
          {opcoes.length > 1 && (
            <label className="flex flex-col gap-1.5 text-sm font-medium text-conteudo">
              Conta
              <select value={contaId} onChange={(e) => setContaId(e.target.value)} className={campo}>
                {opcoes.map((c) => <option key={c.id} value={c.id === pessoal.data?.id ? "" : c.id}>{c.nome}</option>)}
              </select>
              <span className="text-xs font-normal text-conteudo-fraco">Num caixa, todos os membros recebem o aviso.</span>
            </label>
          )}
        </div>

        {(modelo === null || modelo.pede_textos) && (
          <div className="flex flex-col gap-1.5">
            <span className="text-sm font-medium text-conteudo">Como o pagamento aparece no extrato (opcional)</span>
            <TextosDoExtrato textos={textos} aoMudar={setTextos} />
            <span className="text-xs text-conteudo-fraco">
              Quando um lançamento com um destes textos chegar, o Gefi marca como pago. Se a data passar sem ele, avisa.
            </span>
          </div>
        )}

        <Tarefas tarefas={tarefas} aoMudar={setTarefas} />

        {criar.isError && <Aviso tom="erro">{mensagemDoErro(criar.error)}</Aviso>}
        <div className="flex gap-3">
          <button type="submit" disabled={criar.isPending || !titulo.trim() || !data}
            className="rounded-lg bg-marca px-4 py-2 text-sm font-medium text-marca-conteudo hover:bg-marca-forte disabled:opacity-50">
            Criar alerta
          </button>
          <button type="button" onClick={aoTerminar} className="text-sm text-conteudo-sutil hover:text-conteudo">Cancelar</button>
        </div>
      </form>
    </Cartao>
  );
}

function Tarefas({ tarefas, aoMudar }: { tarefas: string[]; aoMudar: (t: string[]) => void }) {
  const [nova, setNova] = useState("");
  const adicionar = () => {
    const texto = nova.trim();
    if (texto && !tarefas.includes(texto) && tarefas.length < 15) aoMudar([...tarefas, texto]);
    setNova("");
  };
  return (
    <div className="flex flex-col gap-1.5">
      <span className="text-sm font-medium text-conteudo">O que fazer antes (opcional)</span>
      <ul className="flex flex-col gap-1">
        {tarefas.map((t) => (
          <li key={t} className="flex items-center gap-2 text-sm text-conteudo">
            <span className="size-1.5 rounded-full bg-conteudo-fraco" />
            <span className="flex-1">{t}</span>
            <button type="button" aria-label={`Tirar ${t}`} onClick={() => aoMudar(tarefas.filter((x) => x !== t))}
              className="text-conteudo-fraco hover:text-perigo">
              <IconeLixeira className="size-4" />
            </button>
          </li>
        ))}
      </ul>
      <input
        value={nova}
        onChange={(e) => setNova(e.target.value)}
        onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); adicionar(); } }}
        onBlur={adicionar}
        maxLength={80}
        placeholder="Comprar o presente… (Enter adiciona)"
        className="h-10 rounded-md border border-borda-forte bg-superficie px-3 text-sm text-conteudo"
      />
      <span className="text-xs text-conteudo-fraco">As tarefas recomeçam a cada vez que a data volta.</span>
    </div>
  );
}

function CartaoAlerta({ alerta }: { alerta: AlertaRead }) {
  const clienteQuery = useQueryClient();
  const atualizar = (novo: AlertaRead) =>
    clienteQuery.setQueryData<AlertaRead[]>(CHAVE, (lista) => lista?.map((a) => (a.id === novo.id ? novo : a)));
  const tarefa = useMutation({
    mutationFn: ({ i, feito }: { i: number; feito: boolean }) =>
      chamar<AlertaRead>(`/alertas/${alerta.id}/tarefas/${i}`, { metodo: "PUT", corpo: { feito } }),
    onSuccess: atualizar,
  });
  const preparar = useMutation({
    mutationFn: (valor: string | null) =>
      chamar<AlertaRead>(`/alertas/${alerta.id}/preparar`, { metodo: "POST", corpo: { valor } }),
    onSuccess: atualizar,
  });
  const apagar = useMutation({
    mutationFn: () => chamar<void>(`/alertas/${alerta.id}`, { metodo: "DELETE" }),
    onSuccess: () => clienteQuery.invalidateQueries({ queryKey: CHAVE }),
  });
  const [valorNovo, setValorNovo] = useState("");

  const valor = alerta.valor ? Number(alerta.valor) : null;
  const reservado = alerta.reservado ? Number(alerta.reservado) : 0;
  const perto = alerta.dias !== null && alerta.dias !== undefined && alerta.dias <= 7;
  const feitas = alerta.tarefas.filter((t) => t.feito).length;

  return (
    <section className={["rounded-xl border bg-superficie p-5 shadow-cartao", perto ? "border-marca" : "border-borda", alerta.proxima ? "" : "opacity-60"].join(" ")}>
      <div className="flex items-start gap-4">
        <span className="grid size-11 shrink-0 place-items-center rounded-xl bg-marca-fraca text-marca">
          <IconeCategoria icone={alerta.icone} className="size-6" animar={perto} />
        </span>
        <div className="min-w-0 flex-1">
          <p className="text-xs text-conteudo-fraco">
            {REPETICOES[alerta.repeticao]}
            {alerta.conta_tipo !== "pessoal" && ` · ${alerta.conta_nome}`}
          </p>
          <h2 className="truncate text-lg font-semibold text-conteudo">{alerta.titulo}</h2>
          <p className="text-sm text-conteudo-sutil">
            <strong className={perto ? "text-marca" : "text-conteudo"}>{quando(alerta.dias)}</strong>
            {alerta.proxima && ` · ${dataBr(alerta.proxima)}`}
            {alerta.antecedencias.length > 0 && ` · avisa ${alerta.antecedencias.map((d) => (d === 0 ? "no dia" : `${d}d antes`)).join(", ")}`}
          </p>
        </div>
        {alerta.pagamento && (
          <span className={[
            "shrink-0 rounded-full px-2.5 py-1 text-xs font-medium",
            alerta.pagamento.situacao === "pago" ? "bg-sucesso-fraco text-sucesso"
              : alerta.pagamento.situacao === "atrasado" ? "bg-perigo-fraco text-perigo" : "bg-superficie-sutil text-conteudo-sutil",
          ].join(" ")}
            title={alerta.pagamento.descricao ?? undefined}>
            {alerta.pagamento.situacao === "pago" ? `Pago${alerta.pagamento.valor ? ` · ${moeda(alerta.pagamento.valor)}` : ""}`
              : alerta.pagamento.situacao === "atrasado" ? "Pagamento não encontrado" : `Vence ${dataBr(alerta.pagamento.ocorrencia)}`}
          </span>
        )}
      </div>

      {valor !== null && (
        <div className="mt-4 flex flex-col gap-1.5">
          {alerta.projeto_id ? (
            <>
              <div className="flex justify-between text-xs text-conteudo-sutil">
                <span>Guardado em “{alerta.projeto_nome}”</span>
                <span className="tabular-nums">{moeda(reservado)} de {moeda(valor)}</span>
              </div>
              <div className="h-2 rounded-full bg-superficie-sutil">
                <div className="h-2 rounded-full bg-marca" style={{ width: `${Math.min(100, (reservado / valor) * 100)}%` }} />
              </div>
              {alerta.por_mes && Number(alerta.por_mes) > 0 && (
                <p className="text-xs text-conteudo-sutil">Guarde {moeda(alerta.por_mes)} por mês para chegar lá.</p>
              )}
            </>
          ) : (
            <div className="flex flex-wrap items-center gap-3 text-sm">
              <span className="text-conteudo-sutil">Previsto {moeda(valor)}{alerta.por_mes && ` · ${moeda(alerta.por_mes)} por mês até lá`}</span>
              {alerta.pode_editar && (
                <button type="button" onClick={() => preparar.mutate(null)} disabled={preparar.isPending}
                  className="rounded-lg border border-borda px-3 py-1.5 text-xs font-medium text-conteudo hover:bg-superficie-sutil">
                  Começar a guardar
                </button>
              )}
            </div>
          )}
        </div>
      )}
      {valor === null && alerta.pode_editar && alerta.modelo !== "fatura" && alerta.modelo !== "conta" && (
        <form className="mt-3 flex items-center gap-2" onSubmit={(e) => { e.preventDefault(); if (valorNovo) preparar.mutate(valorNovo.replace(",", ".")); }}>
          <input value={valorNovo} onChange={(e) => setValorNovo(e.target.value)} inputMode="decimal" placeholder="Valor a guardar"
            className="h-8 w-36 rounded-md border border-borda-forte bg-superficie px-2 text-xs text-conteudo" />
          <button type="submit" disabled={!valorNovo || preparar.isPending} className="text-xs font-medium text-marca hover:underline disabled:opacity-50">
            Guardar dinheiro para isso
          </button>
        </form>
      )}
      {preparar.isError && <div className="mt-2"><Aviso tom="erro">{mensagemDoErro(preparar.error)}</Aviso></div>}

      {alerta.tarefas.length > 0 && (
        <div className="mt-4">
          <p className="mb-1.5 text-xs font-medium text-conteudo-sutil">Antes da data · {feitas}/{alerta.tarefas.length}</p>
          <ul className="flex flex-col gap-1">
            {alerta.tarefas.map((t, i) => (
              <li key={t.texto}>
                <label className="flex cursor-pointer items-center gap-2 text-sm text-conteudo">
                  <input type="checkbox" checked={t.feito} onChange={(e) => tarefa.mutate({ i, feito: e.target.checked })}
                    className="size-4 accent-[var(--color-marca)]" />
                  <span className={t.feito ? "text-conteudo-fraco line-through" : ""}>{t.texto}</span>
                </label>
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className="mt-4 flex flex-wrap items-center gap-3 border-t border-borda pt-3 text-xs">
        <a href={alerta.google_agenda} target="_blank" rel="noreferrer" className="font-medium text-marca hover:underline">
          Adicionar ao Google Agenda
        </a>
        {alerta.textos.length > 0 && (
          <span className="text-conteudo-fraco">Reconhece: {alerta.textos.map((t) => <code key={t} className="mr-1">{t}</code>)}</span>
        )}
        {alerta.pode_editar && (
          <button type="button" onClick={() => { if (confirm(`Apagar o alerta “${alerta.titulo}”?`)) apagar.mutate(); }}
            className="ml-auto text-conteudo-fraco hover:text-perigo">
            Apagar
          </button>
        )}
      </div>
    </section>
  );
}

function Agenda() {
  const clienteQuery = useQueryClient();
  const estado = useQuery({ queryKey: ["alertas", "agenda"], queryFn: () => chamar<AgendaRead>("/alertas/agenda") });
  const [url, setUrl] = useState<string | null>(null);
  const [copiado, setCopiado] = useState(false);
  const gerar = useMutation({
    mutationFn: () => chamar<AgendaRead>("/alertas/agenda", { metodo: "POST" }),
    onSuccess: (r) => { setUrl(r.url ?? null); clienteQuery.invalidateQueries({ queryKey: ["alertas", "agenda"] }); },
  });
  const desligar = useMutation({
    mutationFn: () => chamar<void>("/alertas/agenda", { metodo: "DELETE" }),
    onSuccess: () => { setUrl(null); clienteQuery.invalidateQueries({ queryKey: ["alertas", "agenda"] }); },
  });
  const ativa = estado.data?.ativa;

  return (
    <Cartao titulo="Todos os alertas no Google Agenda">
      <div className="flex flex-col gap-3 text-sm text-conteudo-sutil">
        <p>
          Um endereço só seu, que o Google Agenda assina: os alertas aparecem lá e se atualizam sozinhos. No Google
          Agenda, vá em <strong className="text-conteudo">Outras agendas → + → Do URL</strong> e cole o endereço.
        </p>
        {url && (
          <div className="flex flex-wrap items-center gap-2">
            <code className="min-w-0 flex-1 truncate rounded-lg border border-borda bg-fundo-sutil px-3 py-2 text-xs text-conteudo">{url}</code>
            <button type="button" onClick={() => navigator.clipboard.writeText(url).then(() => { setCopiado(true); setTimeout(() => setCopiado(false), 2000); })}
              className="rounded-lg bg-marca px-3 py-2 text-xs font-medium text-marca-conteudo hover:bg-marca-forte">
              {copiado ? "Copiado!" : "Copiar"}
            </button>
          </div>
        )}
        {url && <p className="text-xs text-conteudo-fraco">Guarde este endereço: por segurança, ele não aparece de novo. Quem tiver o endereço vê os seus alertas.</p>}
        <div className="flex flex-wrap items-center gap-3">
          <button type="button" onClick={() => gerar.mutate()} disabled={gerar.isPending}
            className="flex items-center gap-1.5 rounded-lg border border-borda px-3 py-1.5 text-xs font-medium text-conteudo hover:bg-superficie-sutil">
            {ativa ? "Gerar um novo endereço" : "Gerar o endereço da agenda"}
          </button>
          {ativa && (
            <>
              <span className="flex items-center gap-1 text-xs text-sucesso"><IconeCheque className="size-3.5" /> Agenda ligada</span>
              <button type="button" onClick={() => desligar.mutate()} className="text-xs text-conteudo-fraco hover:text-perigo">Desligar</button>
            </>
          )}
        </div>
        {ativa && !url && <p className="text-xs text-conteudo-fraco">Gerar um novo endereço desliga o anterior.</p>}
      </div>
    </Cartao>
  );
}
