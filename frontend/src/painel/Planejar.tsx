import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { chamar } from "../api/cliente";
import type { ItemDoPlano, PlanoDaContaRead } from "../api/tipos";
import { mensagemDoErro } from "../autenticacao/useSessao";
import { IconeCategoria } from "../categorias/IconesCategoria";
import { useContas } from "../contas/useContas";
import { moeda } from "../formato";
import { Cartao } from "../ui/Cartao";

/**
 * Planejar o ano: quanto gastar (e receber) em cada categoria, de janeiro
 * a dezembro. Cada linha mostra o ano anterior e o ritmo atual, e sugere
 * um ponto de partida; o painel compara o ano com o que ficar aqui.
 */
export function Planejar() {
  const anoAtual = new Date().getFullYear();
  const [busca, setBusca] = useSearchParams();
  const ano = Number(busca.get("ano")) || anoAtual;
  const contas = useContas();
  const contaId = busca.get("conta") ?? contas.data?.find((c) => c.tipo === "pessoal")?.id ?? contas.data?.[0]?.id;

  function mudar(chave: "ano" | "conta", valor: string) {
    const nova = new URLSearchParams(busca);
    nova.set(chave, valor);
    if (contaId && !nova.get("conta")) nova.set("conta", contaId);
    setBusca(nova, { replace: true });
  }

  const plano = useQuery({
    queryKey: ["plano", contaId, ano],
    queryFn: () => chamar<PlanoDaContaRead>(`/contas/${contaId}/plano?ano=${ano}`),
    enabled: Boolean(contaId),
  });

  const itens = plano.data?.itens ?? [];
  const saidas = itens.filter((i) => i.lado === "saida");
  const entradas = itens.filter((i) => i.lado === "entrada");
  const soma = (lista: ItemDoPlano[]) => lista.reduce((s, i) => s + Number(i.planejado ?? 0), 0);
  const limite = soma(saidas);
  const meta = soma(entradas);

  return (
    <div className="mx-auto flex max-w-4xl flex-col gap-5">
      <header className="flex flex-col gap-1">
        <Link to="/painel" className="text-sm text-conteudo-sutil hover:text-conteudo">
          ← Painel
        </Link>
        <h1 className="text-2xl font-semibold tracking-tight text-conteudo">Planejar {ano}</h1>
        <p className="text-sm text-conteudo-sutil">
          Quanto você quer gastar em cada categoria no ano inteiro? Comece pela sugestão, que segue o seu ritmo de hoje, e ajuste.
          O sino avisa quando o ritmo passar do plano, enquanto ainda dá tempo.
        </p>
      </header>

      <div className="flex flex-wrap items-center gap-3">
        <select
          value={contaId ?? ""}
          onChange={(e) => mudar("conta", e.target.value)}
          aria-label="Conta"
          className="rounded-lg border border-borda bg-superficie px-3 py-2 text-sm text-conteudo"
        >
          {contas.data?.map((c) => (
            <option key={c.id} value={c.id}>
              {c.tipo === "pessoal" ? "Minhas finanças" : c.nome}
            </option>
          ))}
        </select>
        <div className="flex rounded-lg border border-borda p-0.5 text-sm" role="group" aria-label="Ano">
          {[anoAtual, anoAtual + 1].map((a) => (
            <button
              key={a}
              type="button"
              aria-pressed={ano === a}
              onClick={() => mudar("ano", String(a))}
              className={["rounded-md px-3 py-1", ano === a ? "bg-marca-fraca font-medium text-marca" : "text-conteudo-sutil"].join(" ")}
            >
              {a}
            </button>
          ))}
        </div>
      </div>

      {plano.data && !plano.data.pode_editar && (
        <p className="rounded-lg bg-realce-fraco px-4 py-3 text-sm text-conteudo-sutil">
          Neste caixa, quem define o plano é a tesouraria. Você vê o plano e o ritmo, mas não muda os valores.
        </p>
      )}

      <div className="grid grid-cols-2 gap-3">
        <Resumo rotulo="Limite de gastos no ano" valor={limite} />
        <Resumo rotulo="Meta de entradas no ano" valor={meta} detalhe={meta && limite ? `sobra planejada de ${moeda(meta - limite)}` : undefined} />
      </div>

      {plano.isLoading && <p className="py-10 text-center text-sm text-conteudo-sutil">Carregando…</p>}
      {plano.data && (
        <>
          <Lista titulo="Saídas: limite de gasto" itens={saidas} plano={plano.data} />
          {entradas.length > 0 && <Lista titulo="Entradas: meta de receber" itens={entradas} plano={plano.data} />}
        </>
      )}
    </div>
  );
}

function Resumo({ rotulo, valor, detalhe }: { rotulo: string; valor: number; detalhe?: string }) {
  return (
    <div className="rounded-xl border border-borda bg-superficie p-4 shadow-cartao">
      <p className="text-xs font-medium tracking-wide text-conteudo-sutil uppercase">{rotulo}</p>
      <p className="mt-1 text-xl font-semibold tabular-nums text-conteudo">{valor ? moeda(valor) : "—"}</p>
      {detalhe && <p className="mt-1 text-xs text-conteudo-fraco">{detalhe}</p>}
    </div>
  );
}

function Lista({ titulo, itens, plano }: { titulo: string; itens: ItemDoPlano[]; plano: PlanoDaContaRead }) {
  const [todas, setTodas] = useState(false);
  const relevantes = itens.filter((i) => i.planejado !== null || Number(i.projetado) > 0 || Number(i.ano_anterior) > 0);
  const visiveis = todas || relevantes.length === 0 ? itens : relevantes;
  return (
    <Cartao titulo={titulo}>
      <div className="-mx-5 divide-y divide-borda border-t border-borda">
        {visiveis.map((item) => (
          <Linha key={item.categoria_id} item={item} plano={plano} />
        ))}
      </div>
      {visiveis.length < itens.length && (
        <button type="button" onClick={() => setTodas(true)} className="mt-3 text-sm text-marca hover:underline">
          Mostrar as outras {itens.length - visiveis.length} categorias
        </button>
      )}
    </Cartao>
  );
}

function Linha({ item, plano }: { item: ItemDoPlano; plano: PlanoDaContaRead }) {
  const clienteQuery = useQueryClient();
  const [texto, setTexto] = useState(item.planejado ?? "");
  const [erro, setErro] = useState("");
  useEffect(() => setTexto(item.planejado ?? ""), [item.planejado]);
  const url = `/contas/${plano.conta_id}/plano/${item.categoria_id}?ano=${plano.ano}`;

  const salvar = useMutation({
    mutationFn: (valor: string | null) =>
      valor === null ? chamar<void>(url, { metodo: "DELETE" }) : chamar<void>(url, { metodo: "PUT", corpo: { valor } }),
    onSuccess: () => {
      setErro("");
      clienteQuery.invalidateQueries({ queryKey: ["plano", plano.conta_id, plano.ano] });
      clienteQuery.invalidateQueries({ queryKey: ["painel"] });
    },
    onError: (e) => setErro(mensagemDoErro(e)),
  });

  function confirmar(valor: string) {
    const numero = Number(valor.replace(",", "."));
    if (!valor.trim()) {
      if (item.planejado !== null) salvar.mutate(null);
      return;
    }
    if (!(numero > 0)) {
      setErro("Use um valor maior que zero, ou deixe vazio para tirar o plano.");
      return;
    }
    if (Number(item.planejado) !== numero) salvar.mutate(numero.toFixed(2));
  }

  const ritmo = Number(item.projetado);
  const alvo = item.planejado === null ? null : Number(item.planejado);
  const fora = alvo !== null && ritmo > 0 && (item.lado === "saida" ? ritmo > alvo : ritmo < alvo);

  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-2 px-5 py-3">
      <div className="flex min-w-48 flex-1 items-center gap-3">
        <IconeCategoria icone={item.icone} className="h-5 w-5 shrink-0 text-conteudo-sutil" />
        <div className="min-w-0">
          <p className="truncate text-sm text-conteudo">{item.nome}</p>
          <p className="text-xs text-conteudo-fraco tabular-nums">
            {plano.ano - 1}: {moeda(item.ano_anterior)}
            {ritmo > 0 && <> · ritmo: {moeda(ritmo)}</>}
          </p>
        </div>
      </div>
      <div className="flex items-center gap-2">
        {plano.pode_editar && item.sugestao && item.planejado === null && (
          <button
            type="button"
            onClick={() => {
              setTexto(item.sugestao!);
              confirmar(item.sugestao!);
            }}
            className="rounded-md border border-borda px-2 py-1 text-xs text-conteudo-sutil hover:border-borda-forte hover:text-conteudo"
            title="Usar o ritmo atual, arredondado, como plano"
          >
            Usar {moeda(item.sugestao)}
          </button>
        )}
        <label className="flex items-center gap-1.5 rounded-lg border border-borda bg-superficie px-2 focus-within:border-marca">
          <span className="text-xs text-conteudo-fraco">R$</span>
          <input
            type="text"
            inputMode="decimal"
            value={texto}
            disabled={!plano.pode_editar || salvar.isPending}
            placeholder="sem plano"
            aria-label={`Plano de ${item.nome} em ${plano.ano}`}
            onChange={(e) => setTexto(e.target.value)}
            onBlur={(e) => confirmar(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && (e.target as HTMLInputElement).blur()}
            className="w-28 bg-transparent py-1.5 text-right text-sm tabular-nums text-conteudo outline-none disabled:opacity-60"
          />
        </label>
      </div>
      {(fora || erro) && (
        <p className={["w-full text-xs", erro ? "text-perigo" : "text-alerta"].join(" ")}>
          {erro || (item.lado === "saida" ? "O ritmo atual passa deste plano." : "O ritmo atual não chega nesta meta.")}
        </p>
      )}
    </div>
  );
}
