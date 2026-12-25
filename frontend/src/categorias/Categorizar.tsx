import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type CSSProperties, useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";

import { chamar } from "../api/cliente";
import type {
  AplicadaRead,
  CategoriaRead,
  CategorizarRead,
  ConquistaDeCategorizar,
  ContaRead,
  Pendente,
  ResumoRead,
} from "../api/tipos";
import { mensagemDoErro } from "../autenticacao/useSessao";
import { useContaPessoal, useContas } from "../contas/useContas";
import { data, moedaComSinal } from "../formato";
import { useCategorias } from "../transacoes/SeletorDeCategoria";
import { Alerta } from "../ui/Alerta";
import { Botao } from "../ui/Botao";
import { Cartao } from "../ui/Cartao";
import { IconeCategoria } from "./IconesCategoria";

/**
 * O modo Categorizar: os lançamentos sem categoria, um por vez.
 *
 * Um toque na categoria (ou Enter na sugestão) e vem o próximo. Cada
 * categoria comemora com a animação do seu ícone; acertos seguidos viram
 * combo; marcos viram conquistas (src/categorizacao/conquistas.py).
 */
export function Categorizar() {
  const contas = useContas();
  const pessoal = useContaPessoal();
  const [parametros, setParametros] = useSearchParams();

  const disponiveis = useMemo(() => {
    const todas = [...(pessoal.data ? [pessoal.data] : []), ...(contas.data ?? [])];
    const vistas = new Set<string>();
    return todas.filter((c) => c.posso_lancar && !vistas.has(c.id) && vistas.add(c.id));
  }, [contas.data, pessoal.data]);

  const contaId = parametros.get("conta") ?? disponiveis[0]?.id ?? "";
  const conta = disponiveis.find((c) => c.id === contaId);

  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-6">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-conteudo">Categorizar</h1>
          <p className="mt-1 text-sm text-conteudo-sutil">
            Um lançamento por vez. Toque na categoria e vem o próximo.
          </p>
        </div>
        {disponiveis.length > 1 && (
          <select
            aria-label="Conta"
            value={contaId}
            onChange={(e) => setParametros({ conta: e.target.value })}
            className="h-10 rounded-md border border-borda-forte bg-superficie px-3 text-sm text-conteudo"
          >
            {disponiveis.map((c) => (
              <option key={c.id} value={c.id}>
                {c.nome}
              </option>
            ))}
          </select>
        )}
      </header>

      <Conquistas />
      {conta && <Sessao key={conta.id} conta={conta} />}
    </div>
  );
}

const CHAVE_RESUMO = ["categorizar", "conquistas"];

function Conquistas() {
  const resumo = useQuery({
    queryKey: CHAVE_RESUMO,
    queryFn: () => chamar<ResumoRead>("/categorizar/conquistas"),
  });
  if (!resumo.data) return null;
  const { conquistas, total, semanas_seguidas } = resumo.data;
  const feitas = conquistas.filter((c) => c.conquistada).length;

  return (
    <Cartao>
      <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-sm font-semibold text-conteudo">
          Conquistas <span className="font-normal text-conteudo-fraco">· {feitas} de {conquistas.length}</span>
        </h2>
        <p className="text-xs text-conteudo-sutil">
          {total} categorizados por você
          {semanas_seguidas > 1 && ` · ${semanas_seguidas} semanas seguidas`}
        </p>
      </div>
      <ul className="grid grid-cols-3 gap-2 sm:grid-cols-7">
        {conquistas.map((c) => (
          <li
            key={c.id}
            title={`${c.titulo}: ${c.descricao}`}
            className={[
              "group flex flex-col items-center gap-1 rounded-lg p-2 text-center",
              c.conquistada ? "bg-marca-fraca text-marca" : "text-conteudo-fraco opacity-50",
            ].join(" ")}
          >
            <Animavel icone={c.icone} tamanho="1.75em" ativo={c.conquistada} />
            <span className="text-[0.7rem] leading-tight">{c.titulo}</span>
          </li>
        ))}
      </ul>
    </Cartao>
  );
}

/** Ícone que anima ao passar o mouse (ou ao focar). */
function Animavel({ icone, tamanho, ativo = true }: { icone: string; tamanho: string; ativo?: boolean }) {
  const [animar, setAnimar] = useState(false);
  return (
    <span onMouseEnter={() => ativo && setAnimar(true)} onAnimationEnd={() => setAnimar(false)}>
      <IconeCategoria icone={icone} width={tamanho} height={tamanho} animar={animar} />
    </span>
  );
}

function Sessao({ conta }: { conta: ContaRead }) {
  const clienteQuery = useQueryClient();
  const chave = ["categorizar", conta.id];
  const fila = useQuery({
    queryKey: chave,
    queryFn: () => chamar<CategorizarRead>(`/contas/${conta.id}/categorizar`),
  });
  const categorias = useCategorias(conta.id);
  // Categorizados não voltam do servidor; pulados voltam, e são filtrados aqui.
  const [aplicados, setAplicados] = useState<Set<string>>(new Set());
  const [pulados, setPulados] = useState<Set<string>>(new Set());
  const [combo, setCombo] = useState(0);
  const [festa, setFesta] = useState<{ icone: string; nome: string; id: number } | null>(null);
  const [novas, setNovas] = useState<ConquistaDeCategorizar[]>([]);
  const [progresso, setProgresso] = useState(fila.data?.progresso);

  useEffect(() => {
    if (fila.data) setProgresso(fila.data.progresso);
  }, [fila.data]);

  const restantes = (fila.data?.pendentes ?? []).filter(
    (p) => !aplicados.has(p.transacao_id) && !pulados.has(p.transacao_id),
  );
  const atual = restantes[0];

  const aplicar = useMutation({
    mutationFn: ({ pendente, categoria }: { pendente: Pendente; categoria: CategoriaRead }) =>
      chamar<AplicadaRead>(`/contas/${conta.id}/categorizar/${pendente.transacao_id}`, {
        metodo: "POST",
        corpo: { categoria_id: categoria.id },
      }),
    onSuccess: (resposta, { pendente, categoria }) => {
      setAplicados((s) => new Set(s).add(pendente.transacao_id));
      setCombo((c) => c + 1);
      setFesta({ icone: categoria.icone, nome: categoria.nome, id: Date.now() });
      setProgresso(resposta.progresso);
      if (resposta.conquistas_novas.length) {
        setNovas(resposta.conquistas_novas);
        clienteQuery.invalidateQueries({ queryKey: CHAVE_RESUMO });
      }
      clienteQuery.invalidateQueries({ queryKey: ["transacoes"] });
    },
  });

  function pular() {
    if (!atual) return;
    setPulados((s) => new Set(s).add(atual.transacao_id));
    setCombo(0);
  }

  // Acabou a leva e ela veio cheia: pode haver mais no servidor.
  const levaCheia = (fila.data?.pendentes.length ?? 0) >= 30;
  useEffect(() => {
    if (fila.data && !atual && levaCheia && aplicados.size > 0) {
      setAplicados(new Set());
      clienteQuery.invalidateQueries({ queryKey: chave });
    }
  });

  const servem = (categorias.data ?? []).filter((c) =>
    atual ? c.aplica_a === (atual.credito ? "credito" : "debito") || c.aplica_a === "ambas" : false,
  );
  const ordenadas = [...servem.filter((c) => !c.predefinida), ...servem.filter((c) => c.predefinida)];
  const sugerida = ordenadas.find((c) => c.id === atual?.sugestao_id);

  useEffect(() => {
    function tecla(e: KeyboardEvent) {
      if (!atual || aplicar.isPending) return;
      const alvo = e.target as HTMLElement;
      if (alvo.tagName === "INPUT" || alvo.tagName === "SELECT" || alvo.tagName === "TEXTAREA") return;
      if (e.key === "Enter" && sugerida) {
        e.preventDefault();
        aplicar.mutate({ pendente: atual, categoria: sugerida });
      } else if (e.key === "ArrowRight") {
        e.preventDefault();
        pular();
      }
    }
    window.addEventListener("keydown", tecla);
    return () => window.removeEventListener("keydown", tecla);
  });

  return (
    <div className="flex flex-col gap-4">
      {progresso && <BarraDoMes progresso={progresso} combo={combo} />}

      {novas.length > 0 && <NovasConquistas conquistas={novas} aoFechar={() => setNovas([])} />}

      {fila.isError && <Alerta tom="erro">{mensagemDoErro(fila.error)}</Alerta>}
      {aplicar.isError && <Alerta tom="erro">{mensagemDoErro(aplicar.error)}</Alerta>}

      <div className="relative">
        {festa && <Festa key={festa.id} icone={festa.icone} nome={festa.nome} aoAcabar={() => setFesta(null)} />}

        {fila.isPending ? (
          <Cartao>
            <p className="py-10 text-center text-sm text-conteudo-sutil">Carregando…</p>
          </Cartao>
        ) : atual ? (
          <Cartao key={atual.transacao_id} className="surgir">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="min-w-0">
                <p className="text-xs text-conteudo-fraco">{data(atual.data)}</p>
                <p className="mt-1 text-lg font-medium break-words text-conteudo">{atual.descricao}</p>
              </div>
              <p
                className={[
                  "text-xl font-semibold tabular-nums",
                  atual.credito ? "text-sucesso" : "text-perigo",
                ].join(" ")}
              >
                {moedaComSinal(atual.valor, atual.credito)}
              </p>
            </div>

            {sugerida && (
              <div className="mt-4 flex flex-wrap items-center gap-3 rounded-lg border border-marca/40 bg-marca-fraca p-3">
                <span className="text-marca">
                  <IconeCategoria icone={sugerida.icone} width="2em" height="2em" animar continuo />
                </span>
                <div className="min-w-0 flex-1">
                  <p className="text-sm font-medium text-conteudo">{sugerida.nome}?</p>
                  <p className="text-xs text-conteudo-sutil">
                    {atual.sugestao_motivo === "historico"
                      ? "Você já categorizou essa descrição assim antes."
                      : "Pela descrição."}
                  </p>
                </div>
                <Botao
                  tamanho="sm"
                  carregando={aplicar.isPending}
                  onClick={() => aplicar.mutate({ pendente: atual, categoria: sugerida })}
                >
                  Isso mesmo <kbd className="ml-1 hidden text-[0.65rem] opacity-70 sm:inline">Enter</kbd>
                </Botao>
              </div>
            )}

            <ul className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-4">
              {ordenadas.map((c) => (
                <li key={c.id}>
                  <EscolhaDeCategoria
                    categoria={c}
                    desativada={aplicar.isPending}
                    aoEscolher={() => aplicar.mutate({ pendente: atual, categoria: c })}
                  />
                </li>
              ))}
            </ul>

            <div className="mt-4 flex items-center justify-between gap-2 text-xs text-conteudo-fraco">
              <span>{restantes.length > 1 ? `Mais ${restantes.length - 1} nesta leva` : "Último desta leva"}</span>
              <Botao tamanho="sm" variante="discreto" onClick={pular}>
                Pular <kbd className="ml-1 hidden opacity-70 sm:inline">→</kbd>
              </Botao>
            </div>
          </Cartao>
        ) : (
          <Cartao className="surgir">
            <div className="flex flex-col items-center gap-3 py-8 text-center">
              <span className="text-marca">
                <IconeCategoria icone="estrela" width="3.5em" height="3.5em" animar continuo />
              </span>
              <p className="text-lg font-medium text-conteudo">
                {progresso?.pendentes ? "Fim desta leva" : "Tudo categorizado!"}
              </p>
              <p className="text-sm text-conteudo-sutil">
                {progresso?.pendentes
                  ? `Os que você pulou continuam esperando (${progresso.pendentes}).`
                  : `Nenhum lançamento sem categoria em ${conta.nome}.`}
              </p>
              {progresso?.pendentes ? (
                <Botao
                  variante="secundario"
                  onClick={() => {
                    setPulados(new Set());
                    setAplicados(new Set());
                    clienteQuery.invalidateQueries({ queryKey: chave });
                  }}
                >
                  Ver de novo
                </Botao>
              ) : null}
            </div>
          </Cartao>
        )}
      </div>
    </div>
  );
}

function EscolhaDeCategoria({
  categoria,
  desativada,
  aoEscolher,
}: {
  categoria: CategoriaRead;
  desativada: boolean;
  aoEscolher: () => void;
}) {
  const [animar, setAnimar] = useState(false);
  return (
    <button
      type="button"
      disabled={desativada}
      onClick={aoEscolher}
      onMouseEnter={() => setAnimar(true)}
      onFocus={() => setAnimar(true)}
      onAnimationEnd={() => setAnimar(false)}
      className="flex w-full items-center gap-2 rounded-lg border border-borda px-2.5 py-2 text-left text-sm text-conteudo transition-colors hover:border-marca hover:bg-marca-fraca focus-visible:border-marca disabled:opacity-50"
    >
      <span className="shrink-0 text-marca">
        <IconeCategoria icone={categoria.icone} width="1.4em" height="1.4em" animar={animar} />
      </span>
      <span className="min-w-0 truncate">{categoria.nome}</span>
    </button>
  );
}

function BarraDoMes({ progresso, combo }: { progresso: NonNullable<CategorizarRead["progresso"]>; combo: number }) {
  const pct = progresso.total ? Math.round((progresso.categorizados / progresso.total) * 100) : 100;
  const mes = new Date(`${progresso.mes}T12:00:00`).toLocaleDateString("pt-BR", { month: "long" });
  return (
    <div className="flex flex-col gap-1.5">
      <div className="flex items-baseline justify-between gap-2 text-sm">
        <span className="text-conteudo">
          {mes}: <strong className="font-semibold">{pct}%</strong> categorizado
          <span className="text-conteudo-fraco">
            {" "}
            · {progresso.categorizados} de {progresso.total}
          </span>
        </span>
        {combo >= 2 && (
          <span key={combo} className="surgir rounded-full bg-realce-fraco px-2.5 py-0.5 text-xs font-semibold text-realce">
            Combo ×{combo}
          </span>
        )}
      </div>
      <div className="h-2.5 overflow-hidden rounded-full bg-fundo-sutil" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}>
        <div className="h-full rounded-full bg-marca transition-[width] duration-500" style={{ width: `${pct}%` }} />
      </div>
      {progresso.pendentes > 0 && (
        <p className="text-xs text-conteudo-fraco">
          {progresso.pendentes} sem categoria nesta conta, somando todos os meses.
        </p>
      )}
    </div>
  );
}

const CORES = ["var(--gefi-marca)", "var(--gefi-realce)", "var(--gefi-sucesso)", "var(--gefi-alerta)"];

/** A comemoração: o ícone da categoria animando, com confete. */
function Festa({ icone, nome, aoAcabar }: { icone: string; nome: string; aoAcabar: () => void }) {
  useEffect(() => {
    const t = window.setTimeout(aoAcabar, 1100);
    return () => window.clearTimeout(t);
  }, [aoAcabar]);
  const pedacos = useMemo(
    () =>
      Array.from({ length: 18 }, (_, i) => {
        const angulo = (i / 18) * Math.PI * 2;
        const raio = 70 + Math.random() * 50;
        return {
          "--dx": `${Math.cos(angulo) * raio}px`,
          "--dy": `${Math.sin(angulo) * raio}px`,
          "--giro": `${Math.random() * 540}deg`,
          background: CORES[i % CORES.length],
        } as CSSProperties;
      }),
    [],
  );
  return (
    <div
      aria-live="polite"
      className="pointer-events-none absolute inset-0 z-10 flex items-center justify-center"
    >
      <div className="surgir relative flex flex-col items-center gap-1 rounded-2xl border border-marca/40 bg-superficie-alta px-8 py-5 shadow-xl">
        {pedacos.map((estilo, i) => (
          <span key={i} className="confete absolute top-1/2 left-1/2 h-2 w-1.5 rounded-sm" style={estilo} />
        ))}
        <span className="text-marca">
          <IconeCategoria icone={icone} width="3.5em" height="3.5em" animar />
        </span>
        <span className="text-sm font-medium text-conteudo">{nome}</span>
      </div>
    </div>
  );
}

function NovasConquistas({ conquistas, aoFechar }: { conquistas: ConquistaDeCategorizar[]; aoFechar: () => void }) {
  return (
    <div role="status" className="surgir flex flex-wrap items-center gap-3 rounded-lg border border-realce bg-realce-fraco p-3">
      {conquistas.map((c) => (
        <span key={c.id} className="flex items-center gap-2">
          <span className="text-realce">
            <IconeCategoria icone={c.icone} width="2em" height="2em" animar continuo />
          </span>
          <span>
            <span className="block text-sm font-semibold text-conteudo">Conquista: {c.titulo}</span>
            <span className="block text-xs text-conteudo-sutil">{c.descricao}</span>
          </span>
        </span>
      ))}
      <Botao tamanho="sm" variante="discreto" onClick={aoFechar} className="ml-auto">
        Fechar
      </Botao>
    </div>
  );
}
