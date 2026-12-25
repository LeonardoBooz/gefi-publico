import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { chamar } from "../api/cliente";
import type { CategoriaDoPainel, PainelAnualRead } from "../api/tipos";
import { mensagemDoErro } from "../autenticacao/useSessao";
import { IconeCategoria } from "../categorias/IconesCategoria";
import { moeda } from "../formato";
import { Cartao } from "../ui/Cartao";
import { MESES_LONGOS } from "./Graficos";

/**
 * O "e se…": mexe no ritmo dos meses que ainda não chegaram e mostra, na
 * hora, aonde o ano vai. Nada é gravado até a pessoa pedir para virar plano.
 */
export type Cenario = {
  /** Variação do ritmo, em %, por categoria (chave: "saida:Nome" / "entrada:Nome"). */
  ajustes: Record<string, number>;
  rendaExtra: number;
  pontual: number;
  mesPontual: number;
};

export const CENARIO_VAZIO: Cenario = { ajustes: {}, rendaExtra: 0, pontual: 0, mesPontual: 12 };
const CATEGORIAS_NO_SIMULADOR = 6;

function chave(lado: "saida" | "entrada", c: CategoriaDoPainel) {
  return `${lado}:${c.nome}`;
}

function vazio(c: Cenario) {
  return !c.rendaExtra && !c.pontual && Object.values(c.ajustes).every((v) => !v);
}

/** A variação por mês previsto que o cenário causa no saldo. */
function efeitoMensal(dados: PainelAnualRead, c: Cenario): number {
  let efeito = c.rendaExtra;
  for (const cat of dados.saidas_por_categoria) efeito -= (Number(cat.media_mensal) * (c.ajustes[chave("saida", cat)] ?? 0)) / 100;
  for (const cat of dados.entradas_por_categoria) efeito += (Number(cat.media_mensal) * (c.ajustes[chave("entrada", cat)] ?? 0)) / 100;
  return efeito;
}

/** O saldo de cada mês com o cenário; nulo se o cenário não muda nada. */
export function saldosDoCenario(dados: PainelAnualRead, c: Cenario): number[] | null {
  if (vazio(c)) return null;
  const porMes = efeitoMensal(dados, c);
  let acumulado = 0;
  return dados.meses.map((m) => {
    if (m.previsto) {
      acumulado += porMes + (m.mes === c.mesPontual ? c.pontual : 0);
    }
    return Number(m.saldo_final) + acumulado;
  });
}

function paraCima(valor: number) {
  return Math.ceil(valor / 10) * 10;
}

export function Simulador({
  dados,
  cenario,
  aoMudar,
  simulado,
  contaUnica,
}: {
  dados: PainelAnualRead;
  cenario: Cenario;
  aoMudar: (c: Cenario) => void;
  simulado: number[] | null;
  contaUnica?: string;
}) {
  const clienteQuery = useQueryClient();
  const [aviso, setAviso] = useState("");
  const previstos = dados.meses.filter((m) => m.previsto);
  const n = previstos.length;
  const mexiveis = dados.saidas_por_categoria
    .filter((c) => Number(c.media_mensal) > 0 && c.nome !== "Outras")
    .slice(0, CATEGORIAS_NO_SIMULADOR);
  const fimAtual = Number(dados.meses[11]?.saldo_final ?? 0);
  const fimCenario = simulado?.[11] ?? fimAtual;
  const diferenca = fimCenario - fimAtual;

  function ajustar(cat: CategoriaDoPainel, pct: number) {
    setAviso("");
    aoMudar({ ...cenario, ajustes: { ...cenario.ajustes, [chave("saida", cat)]: pct } });
  }

  const ajustadas = mexiveis
    .map((cat) => {
      const pct = cenario.ajustes[chave("saida", cat)] ?? 0;
      const novo = Number(cat.projetado) + (Number(cat.media_mensal) * pct * n) / 100;
      return { cat, pct, novo };
    })
    .filter((a) => a.pct !== 0);

  const salvar = useMutation({
    mutationFn: async () => {
      const comId = ajustadas.filter((a) => a.cat.categoria_id);
      for (const a of comId) {
        await chamar<void>(`/contas/${contaUnica}/plano/${a.cat.categoria_id}?ano=${dados.ano}`, {
          metodo: "PUT",
          corpo: { valor: paraCima(Math.max(a.novo, 10)).toFixed(2) },
        });
      }
      return comId.length;
    },
    onSuccess: (quantas) => {
      setAviso(`Plano de ${dados.ano} salvo para ${quantas} categoria${quantas > 1 ? "s" : ""}.`);
      aoMudar(CENARIO_VAZIO);
      clienteQuery.invalidateQueries({ queryKey: ["painel"] });
    },
    onError: (e) => setAviso(mensagemDoErro(e)),
  });

  return (
    <Cartao
      titulo={
        <div>
          <h2 className="text-base font-semibold text-conteudo">E se…?</h2>
          <p className="text-xs text-conteudo-sutil">
            Mexa no ritmo dos {n === 12 ? "doze meses" : `${n} meses que faltam`} e veja como dezembro muda.
          </p>
        </div>
      }
      acao={
        !vazio(cenario) && (
          <button type="button" onClick={() => aoMudar(CENARIO_VAZIO)} className="text-xs text-marca hover:underline">
            Zerar
          </button>
        )
      }
    >
      <div className="grid gap-6 lg:grid-cols-[3fr_2fr]">
        <div className="flex flex-col gap-4">
          {mexiveis.length === 0 && (
            <p className="text-sm text-conteudo-sutil">Categorize os lançamentos para simular cortes por categoria.</p>
          )}
          {mexiveis.map((cat) => {
            const pct = cenario.ajustes[chave("saida", cat)] ?? 0;
            const porMes = (Number(cat.media_mensal) * pct) / 100;
            return (
              <label key={cat.nome} className="flex flex-col gap-1.5">
                <span className="flex items-center justify-between gap-3 text-sm">
                  <span className="flex min-w-0 items-center gap-2 text-conteudo">
                    <IconeCategoria icone={cat.icone} className="h-4 w-4 shrink-0 text-conteudo-sutil" />
                    <span className="truncate">{cat.nome}</span>
                    <span className="text-xs text-conteudo-fraco">{moeda(cat.media_mensal)}/mês</span>
                  </span>
                  <span className="shrink-0 text-xs tabular-nums text-conteudo-sutil">
                    {pct === 0 ? "como está" : `${pct > 0 ? "+" : "−"}${Math.abs(pct)}% · ${pct > 0 ? "+" : "−"}${moeda(Math.abs(porMes))}/mês`}
                  </span>
                </span>
                <input
                  type="range"
                  min={-50}
                  max={50}
                  step={5}
                  value={pct}
                  onChange={(e) => ajustar(cat, Number(e.target.value))}
                  aria-label={`Variação de ${cat.nome}`}
                  className="w-full accent-[var(--color-serie-saida)]"
                />
              </label>
            );
          })}
          <div className="grid gap-3 border-t border-borda pt-4 sm:grid-cols-2">
            <label className="flex flex-col gap-1 text-sm text-conteudo-sutil">
              Renda extra por mês
              <input
                type="number"
                min={0}
                step={50}
                inputMode="decimal"
                value={cenario.rendaExtra || ""}
                placeholder="R$ 0"
                onChange={(e) => aoMudar({ ...cenario, rendaExtra: Math.max(Number(e.target.value) || 0, 0) })}
                className="rounded-lg border border-borda bg-superficie px-3 py-2 text-conteudo"
              />
            </label>
            <div className="flex flex-col gap-1 text-sm text-conteudo-sutil">
              <span>Entrada única (13º, bônus…)</span>
              <div className="flex gap-2">
                <input
                  type="number"
                  min={0}
                  step={100}
                  inputMode="decimal"
                  value={cenario.pontual || ""}
                  placeholder="R$ 0"
                  aria-label="Valor da entrada única"
                  onChange={(e) => aoMudar({ ...cenario, pontual: Math.max(Number(e.target.value) || 0, 0) })}
                  className="min-w-0 flex-1 rounded-lg border border-borda bg-superficie px-3 py-2 text-conteudo"
                />
                <select
                  value={cenario.mesPontual}
                  aria-label="Mês da entrada única"
                  onChange={(e) => aoMudar({ ...cenario, mesPontual: Number(e.target.value) })}
                  className="rounded-lg border border-borda bg-superficie px-2 py-2 text-conteudo"
                >
                  {previstos.map((m) => (
                    <option key={m.mes} value={m.mes}>
                      {MESES_LONGOS[m.mes - 1]}
                    </option>
                  ))}
                </select>
              </div>
            </div>
          </div>
        </div>

        <div className="flex flex-col gap-4 rounded-xl bg-superficie-sutil p-4">
          <div>
            <p className="text-xs font-medium tracking-wide text-conteudo-sutil uppercase">Saldo em dezembro</p>
            <p className="mt-1 text-sm text-conteudo-sutil tabular-nums">No ritmo atual: {moeda(fimAtual)}</p>
            <p className="mt-0.5 text-2xl font-semibold tabular-nums text-conteudo">{moeda(fimCenario)}</p>
            <p className="text-sm tabular-nums text-conteudo-sutil">
              {vazio(cenario)
                ? "Mexa em algo ao lado para ver a diferença."
                : `${diferenca >= 0 ? "+" : "−"}${moeda(Math.abs(diferenca))} com o cenário`}
            </p>
          </div>
          {ajustadas.length > 0 && (
            <ul className="flex flex-col gap-1.5 border-t border-borda pt-3 text-xs">
              {ajustadas.map(({ cat, novo }) => (
                <li key={cat.nome} className="flex justify-between gap-3 text-conteudo-sutil">
                  <span className="truncate">{cat.nome} no ano</span>
                  <span className="shrink-0 tabular-nums text-conteudo">
                    {moeda(novo)}
                    {cat.planejado !== null && <span className="text-conteudo-fraco"> · plano {moeda(cat.planejado)}</span>}
                  </span>
                </li>
              ))}
            </ul>
          )}
          {ajustadas.some((a) => a.cat.categoria_id) &&
            (contaUnica ? (
              <button
                type="button"
                onClick={() => salvar.mutate()}
                disabled={salvar.isPending}
                className="rounded-lg bg-marca px-4 py-2 text-sm font-medium text-marca-conteudo hover:bg-marca-forte disabled:opacity-60"
              >
                {salvar.isPending ? "Salvando…" : `Salvar como plano de ${dados.ano}`}
              </button>
            ) : (
              <p className="text-xs text-conteudo-fraco">
                Para salvar o cenário como plano, escolha uma conta só no filtro acima.
              </p>
            ))}
          {aviso && <p className="text-xs text-conteudo-sutil" role="status">{aviso}</p>}
        </div>
      </div>
    </Cartao>
  );
}
