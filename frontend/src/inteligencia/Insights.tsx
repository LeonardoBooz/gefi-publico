import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";

import { chamar } from "../api/cliente";
import type { InsightRead } from "../api/tipos";
import { IconeAlerta, IconeFaisca, IconeFechar, IconeInfo } from "../ui/Icones";
import { Mascote } from "../ui/Marca";
import { usePainelGefi } from "./PainelGefi";
import { atraso } from "../ui/Movimento";

/**
 * O que o Gefi notou, sem ninguém perguntar: cartões no topo de um caixa
 * (ou de Minhas finanças). Cada um traz o próximo passo e pode ser
 * dispensado; dispensado, não volta (a chave inclui o mês, então um aviso
 * que continue valendo reaparece no mês seguinte).
 */

const TIPOS = {
  alerta: { rotulo: "Atenção", classe: "bg-alerta-fraco text-alerta", Icone: IconeAlerta },
  sugestao: { rotulo: "Sugestão", classe: "bg-marca-fraca text-marca", Icone: IconeFaisca },
  observacao: { rotulo: "Observação", classe: "bg-realce-fraco text-realce", Icone: IconeInfo },
} as const;

export function chaveInsights(contaId?: string) {
  return ["inteligencia", "insights", contaId ?? "todos"];
}

export function Insights({ contaId, maximo = 3 }: { contaId?: string; maximo?: number }) {
  const clienteQuery = useQueryClient();
  const { abrir } = usePainelGefi();
  const chave = chaveInsights(contaId);
  const insights = useQuery({
    queryKey: chave,
    queryFn: () =>
      chamar<InsightRead[]>(
        contaId ? `/inteligencia/insights?conta_id=${contaId}` : "/inteligencia/insights",
      ),
    // Não é crítico: se falhar, a tela segue sem os cartões.
    retry: false,
  });
  const dispensar = useMutation({
    mutationFn: (insight: InsightRead) =>
      chamar<void>("/inteligencia/insights/dispensados", {
        metodo: "POST",
        corpo: { chave: insight.chave },
      }),
    onMutate: (insight) => {
      clienteQuery.setQueryData<InsightRead[]>(chave, (atual) =>
        atual?.filter((i) => i.chave !== insight.chave),
      );
    },
    onSettled: () => clienteQuery.invalidateQueries({ queryKey: ["inteligencia", "insights"] }),
  });

  const lista = insights.data?.slice(0, maximo) ?? [];
  if (lista.length === 0) return null;

  return (
    <section aria-label="O que o Gefi notou" className="flex flex-col gap-2">
      <div className="flex items-center justify-between">
        <h2 className="flex items-center gap-1.5 text-sm font-medium text-conteudo-sutil">
          <Mascote pose="ideia" exibido={28} className="size-7" /> O Gefi notou
        </h2>
        <button
          type="button"
          onClick={() => abrir("O que você me recomenda?")}
          className="text-xs text-conteudo-sutil underline hover:text-conteudo"
        >
          Conversar sobre isso
        </button>
      </div>
      <ul className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
        {lista.map((insight, i) => {
          const tipo = TIPOS[insight.tipo];
          return (
            <li
              key={insight.chave}
              style={atraso(i * 80)}
              className="entrar levantar relative flex flex-col rounded-xl border border-borda bg-superficie p-4 shadow-cartao"
            >
              <button
                type="button"
                aria-label={`Dispensar: ${insight.titulo}`}
                title="Dispensar"
                onClick={() => dispensar.mutate(insight)}
                className="absolute top-3 right-3 rounded-md p-1 text-conteudo-fraco transition-colors hover:bg-fundo-sutil hover:text-conteudo"
              >
                <IconeFechar width="1em" height="1em" />
              </button>
              <span
                className={`inline-flex w-fit items-center gap-1 rounded-full px-2 py-0.5 text-[0.7rem] font-medium ${tipo.classe}`}
              >
                <tipo.Icone width="1em" height="1em" /> {tipo.rotulo}
              </span>
              <p className="mt-2 pr-6 text-sm font-medium text-conteudo">{insight.titulo}</p>
              <p className="mt-1 flex-1 text-sm text-conteudo-sutil">{insight.texto}</p>
              <div className="mt-3 flex items-center justify-between gap-2 text-xs">
                {!contaId && insight.conta_nome ? (
                  <span className="truncate text-conteudo-fraco">{insight.conta_nome}</span>
                ) : (
                  <span />
                )}
                {insight.acao && (
                  <Link to={insight.acao.link} className="shrink-0 font-medium text-marca hover:underline">
                    {insight.acao.rotulo} →
                  </Link>
                )}
              </div>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
