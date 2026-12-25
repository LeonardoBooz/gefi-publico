import { useEffect, useRef, useState, type ReactNode } from "react";

import type { MesDoPainel } from "../api/tipos";
import { moeda } from "../formato";
import { atraso } from "../ui/Movimento";

export const MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"];
export const MESES_LONGOS = [
  "Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho",
  "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro",
];

const COMPACTO = new Intl.NumberFormat("pt-BR", { notation: "compact", maximumFractionDigits: 1 });

/** "R$ 3,2 mil": eixo e rótulos curtos. O valor exato fica no tooltip e na tabela. */
export function moedaCurta(valor: number): string {
  return `R$ ${COMPACTO.format(valor)}`;
}

function useLargura<T extends HTMLElement>() {
  const ref = useRef<T>(null);
  const [largura, setLargura] = useState(0);
  useEffect(() => {
    if (!ref.current) return;
    const observador = new ResizeObserver(([e]) => setLargura(e?.contentRect.width ?? 0));
    observador.observe(ref.current);
    return () => observador.disconnect();
  }, []);
  return [ref, largura] as const;
}

/** Até 4 marcas "redondas" no eixo, sempre incluindo o zero. */
function escala(minimo: number, maximo: number) {
  const amplitude = Math.max(maximo - minimo, 1);
  const bruto = amplitude / 4;
  const potencia = 10 ** Math.floor(Math.log10(bruto));
  const passo = [1, 2, 2.5, 5, 10].map((m) => m * potencia).find((p) => p >= bruto) ?? bruto;
  const de = Math.floor(minimo / passo) * passo;
  const ate = Math.ceil(maximo / passo) * passo;
  const marcas: number[] = [];
  for (let v = de; v <= ate + passo / 2; v += passo) marcas.push(Math.round(v * 100) / 100);
  return { de, ate, marcas };
}

/** Topo arredondado (4px), base reta no eixo. */
function barra(x: number, y: number, largura: number, altura: number) {
  if (altura <= 0) return "";
  const r = Math.min(4, largura / 2, altura);
  return `M${x},${y + altura}V${y + r}Q${x},${y} ${x + r},${y}H${x + largura - r}Q${x + largura},${y} ${x + largura},${y + r}V${y + altura}Z`;
}

const ALTURA = 240;
const MARGEM = { topo: 12, base: 26, esquerda: 56, direita: 8 };

function Dica({ x, largura, children }: { x: number; largura: number; children: ReactNode }) {
  // Do lado que couber: nunca cortada na borda do cartão.
  const aEsquerda = x > largura / 2;
  return (
    <div
      role="status"
      className="pointer-events-none absolute top-2 z-10 min-w-44 rounded-lg border border-borda bg-superficie-alta px-3 py-2 text-xs shadow-lg"
      style={aEsquerda ? { right: largura - x + 12 } : { left: x + 12 }}
    >
      {children}
    </div>
  );
}

function Linha({ cor, rotulo, valor, tracejado = false }: { cor: string; rotulo: string; valor: string; tracejado?: boolean }) {
  return (
    <div className="flex items-center justify-between gap-4">
      <span className="flex items-center gap-1.5 text-conteudo-sutil">
        <span
          className="inline-block h-2.5 w-2.5 rounded-sm"
          style={tracejado ? { border: `1.5px dashed ${cor}` } : { background: cor }}
        />
        {rotulo}
      </span>
      <span className="font-medium tabular-nums text-conteudo">{valor}</span>
    </div>
  );
}

function Variacao({ atual, antes }: { atual: number; antes: number }) {
  if (!antes) return null;
  const pct = ((atual - antes) / antes) * 100;
  return (
    <span className="text-conteudo-fraco">
      {pct >= 0 ? "+" : "−"}
      {Math.abs(pct).toFixed(0)}% vs. ano anterior
    </span>
  );
}

/**
 * Entradas e saídas, mês a mês. Mês previsto (ainda não chegou) aparece
 * vazado e tracejado: é estimativa, não fato.
 */
export function BarrasDoAno({ meses, ano }: { meses: MesDoPainel[]; ano: number }) {
  const [ref, largura] = useLargura<HTMLDivElement>();
  const [foco, setFoco] = useState<number | null>(null);
  const valores = meses.flatMap((m) => [Number(m.entradas), Number(m.saidas)]);
  const { ate, marcas } = escala(0, Math.max(...valores, 1));
  const area = { l: Math.max(largura - MARGEM.esquerda - MARGEM.direita, 0), a: ALTURA - MARGEM.topo - MARGEM.base };
  const grupo = area.l / 12;
  const larguraBarra = Math.max(Math.min(grupo * 0.32, 22), 3);
  const y = (v: number) => MARGEM.topo + area.a - (v / ate) * area.a;
  const emFoco = foco === null ? undefined : meses[foco];

  return (
    <div ref={ref} className="relative" onMouseLeave={() => setFoco(null)}>
      {largura > 0 && (
        <svg width={largura} height={ALTURA} role="img" aria-label={`Entradas e saídas por mês em ${ano}`}>
          {marcas.map((v) => (
            <g key={v}>
              <line x1={MARGEM.esquerda} x2={largura - MARGEM.direita} y1={y(v)} y2={y(v)} className="stroke-borda" strokeWidth={v === 0 ? 1.25 : 1} />
              <text x={MARGEM.esquerda - 8} y={y(v)} dy="0.32em" textAnchor="end" className="fill-conteudo-fraco text-[11px] tabular-nums">
                {moedaCurta(v)}
              </text>
            </g>
          ))}
          {meses.map((m, i) => {
            const x0 = MARGEM.esquerda + i * grupo + grupo / 2;
            const e = Number(m.entradas);
            const s = Number(m.saidas);
            const previsto = m.previsto;
            return (
              <g key={m.mes} opacity={foco === null || foco === i ? 1 : 0.45}>
                {foco === i && (
                  <rect x={x0 - grupo / 2 + 2} y={MARGEM.topo} width={grupo - 4} height={area.a} rx={6} className="fill-fundo-sutil" />
                )}
                {[{ v: e, cor: "var(--color-serie-entrada)", dx: -larguraBarra - 1 }, { v: s, cor: "var(--color-serie-saida)", dx: 1 }].map(
                  ({ v, cor, dx }, k) => (
                    <path
                      key={k}
                      // Cresce da base, em onda pelos meses.
                      className="barra-crescer"
                      style={atraso(i * 45 + k * 20)}
                      d={barra(x0 + dx, y(v), larguraBarra, y(0) - y(v))}
                      fill={cor}
                      fillOpacity={previsto ? 0.18 : 1}
                      stroke={previsto ? cor : "none"}
                      strokeDasharray={previsto ? "3 2" : undefined}
                      strokeWidth={previsto ? 1.25 : 0}
                    />
                  ),
                )}
                <text x={x0} y={ALTURA - 8} textAnchor="middle" className={["text-[11px]", previsto ? "fill-conteudo-fraco" : "fill-conteudo-sutil"].join(" ")}>
                  {MESES[i]}
                </text>
                {/* Alvo do mouse maior que a barra: o mês inteiro. */}
                <rect
                  x={x0 - grupo / 2}
                  y={0}
                  width={grupo}
                  height={ALTURA}
                  fill="transparent"
                  onMouseEnter={() => setFoco(i)}
                  onFocus={() => setFoco(i)}
                  tabIndex={0}
                  aria-label={`${MESES_LONGOS[i]}: entradas ${moeda(e)}, saídas ${moeda(s)}${previsto ? " (previsto)" : ""}`}
                />
              </g>
            );
          })}
        </svg>
      )}
      {foco !== null && emFoco && (
        <Dica x={MARGEM.esquerda + foco * grupo + grupo / 2} largura={largura}>
          <p className="mb-1.5 font-semibold text-conteudo">
            {MESES_LONGOS[foco]} {emFoco.previsto && <span className="font-normal text-conteudo-fraco">· previsto</span>}
          </p>
          <div className="flex flex-col gap-1">
            <Linha cor="var(--color-serie-entrada)" rotulo="Entradas" valor={moeda(emFoco.entradas)} tracejado={emFoco.previsto} />
            <Linha cor="var(--color-serie-saida)" rotulo="Saídas" valor={moeda(emFoco.saidas)} tracejado={emFoco.previsto} />
            <div className="mt-1 border-t border-borda pt-1">
              <Linha cor="transparent" rotulo="Sobrou" valor={moeda(emFoco.resultado)} />
            </div>
            {!emFoco.previsto && (
              <Variacao atual={Number(emFoco.saidas)} antes={Number(emFoco.saidas_ano_anterior)} />
            )}
          </div>
        </Dica>
      )}
    </div>
  );
}

/**
 * O saldo ao fim de cada mês, com a projeção até dezembro tracejada.
 * É a pergunta do ano: "como chego em dezembro?".
 */
export function SaldoDoAno({
  meses,
  inicial,
  ano,
  simulado,
}: {
  meses: MesDoPainel[];
  inicial: number;
  ano: number;
  /** Saldo de cada mês no cenário do simulador "e se…", quando há um. */
  simulado?: number[] | null;
}) {
  const [ref, largura] = useLargura<HTMLDivElement>();
  const [foco, setFoco] = useState<number | null>(null);
  const saldos = meses.map((m) => Number(m.saldo_final));
  const extras = simulado ?? [];
  const { de, ate, marcas } = escala(
    Math.min(0, inicial, ...saldos, ...extras),
    Math.max(inicial, ...saldos, ...extras, 1),
  );
  const area = { l: Math.max(largura - MARGEM.esquerda - MARGEM.direita, 0), a: ALTURA - MARGEM.topo - MARGEM.base };
  const passo = area.l / 12;
  const x = (i: number) => MARGEM.esquerda + i * passo + passo / 2;
  const y = (v: number) => MARGEM.topo + area.a - ((v - de) / (ate - de)) * area.a;
  const ultimoReal = meses.reduce((ultimo, m, i) => (m.previsto ? ultimo : i), -1);
  const pontos = saldos.map((v, i) => `${x(i)},${y(v)}`);
  const real = ultimoReal >= 0 ? pontos.slice(0, ultimoReal + 1).join(" ") : "";
  const previsto = ultimoReal < 11 ? pontos.slice(Math.max(ultimoReal, 0)).join(" ") : "";
  const cor = "var(--color-marca)";
  const fim = saldos[11] ?? 0;
  const fimPrevisto = meses[11]?.previsto ?? false;
  const previstoEm = (i: number) => meses[i]?.previsto ?? false;
  const cenario =
    simulado && simulado.length === 12
      ? simulado
          .map((v, i) => `${x(i)},${y(v)}`)
          .slice(Math.max(ultimoReal, 0))
          .join(" ")
      : "";
  const fimCenario = simulado?.[11];
  const saldoEm = (i: number) => saldos[i] ?? 0;

  return (
    <div ref={ref} className="relative" onMouseLeave={() => setFoco(null)}>
      {largura > 0 && (
        <svg width={largura} height={ALTURA} role="img" aria-label={`Saldo ao fim de cada mês em ${ano}`}>
          {marcas.map((v) => (
            <g key={v}>
              <line x1={MARGEM.esquerda} x2={largura - MARGEM.direita} y1={y(v)} y2={y(v)} className="stroke-borda" strokeWidth={v === 0 ? 1.25 : 1} />
              <text x={MARGEM.esquerda - 8} y={y(v)} dy="0.32em" textAnchor="end" className="fill-conteudo-fraco text-[11px] tabular-nums">
                {moedaCurta(v)}
              </text>
            </g>
          ))}
          {MESES.map((nome, i) => (
            <text key={nome} x={x(i)} y={ALTURA - 8} textAnchor="middle" className={["text-[11px]", previstoEm(i) ? "fill-conteudo-fraco" : "fill-conteudo-sutil"].join(" ")}>
              {nome}
            </text>
          ))}
          {foco !== null && <line x1={x(foco)} x2={x(foco)} y1={MARGEM.topo} y2={MARGEM.topo + area.a} className="stroke-borda-forte" />}
          <g className="varrer">
          {real && <polyline points={real} fill="none" stroke={cor} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />}
          {previsto && <polyline points={previsto} fill="none" stroke={cor} strokeWidth={2} strokeDasharray="5 4" strokeLinecap="round" opacity={0.75} />}
          {cenario && (
            <>
              <polyline points={cenario} fill="none" stroke="var(--color-serie-entrada)" strokeWidth={2} strokeDasharray="2 3" strokeLinecap="round" />
              {fimCenario !== undefined && (
                <text x={x(11)} y={y(fimCenario) + (fimCenario < fim ? 16 : -24)} textAnchor="end" className="fill-conteudo text-[11px] font-medium tabular-nums">
                  cenário: {moedaCurta(fimCenario)}
                </text>
              )}
            </>
          )}
          {saldos.map((v, i) => (
            <circle
              key={i}
              cx={x(i)}
              cy={y(v)}
              r={foco === i ? 5 : i === 11 || i === ultimoReal ? 4 : 0}
              fill={previstoEm(i) ? "var(--color-superficie)" : cor}
              stroke={previstoEm(i) ? cor : "var(--color-superficie)"}
              strokeWidth={2}
            />
          ))}
          </g>
          {/* Rótulo direto só no fim do ano: o resto fica no tooltip. */}
          <text x={x(11)} y={y(fim) - 10} textAnchor="end" className="fill-conteudo text-[11px] font-medium tabular-nums">
            {moedaCurta(fim)}
            {fimPrevisto ? " previsto" : ""}
          </text>
          {MESES.map((nome, i) => (
            <rect
              key={nome}
              x={x(i) - passo / 2}
              y={0}
              width={passo}
              height={ALTURA}
              fill="transparent"
              tabIndex={0}
              onMouseEnter={() => setFoco(i)}
              onFocus={() => setFoco(i)}
              aria-label={`${MESES_LONGOS[i]}: saldo ${moeda(saldoEm(i))}${previstoEm(i) ? " (previsto)" : ""}`}
            />
          ))}
        </svg>
      )}
      {foco !== null && (
        <Dica x={x(foco)} largura={largura}>
          <p className="mb-1 font-semibold text-conteudo">
            Fim de {MESES_LONGOS[foco]?.toLowerCase()}
            {previstoEm(foco) && <span className="font-normal text-conteudo-fraco"> · previsto</span>}
          </p>
          <Linha cor={cor} rotulo="Saldo" valor={moeda(saldoEm(foco))} tracejado={previstoEm(foco)} />
          {simulado?.[foco] !== undefined && previstoEm(foco) && (
            <Linha cor="var(--color-serie-entrada)" rotulo="No cenário" valor={moeda(simulado[foco])} tracejado />
          )}
        </Dica>
      )}
    </div>
  );
}
