import { useQuery } from "@tanstack/react-query";
import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { chamar } from "../api/cliente";
import type { RetrospectivaRead } from "../api/tipos";
import { IconeCategoria } from "../categorias/IconesCategoria";
import { moeda } from "../formato";
import { MESES_LONGOS } from "./Graficos";
import { lerGuardadas } from "./Painel";

const DIAS = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo"];

function porcento(parte: string | number) {
  return `${Math.round(Number(parte) * 100)}%`;
}

function dataCurta(iso: string) {
  const [, mes, dia] = iso.split("-").map(Number);
  return `${dia} de ${MESES_LONGOS[(mes ?? 1) - 1]?.toLowerCase()}`;
}

/** Conta de zero até o valor quando o cartão aparece (sem animação se a pessoa pediu menos movimento). */
function useContagem(alvo: number, duracao = 900) {
  const [valor, setValor] = useState(alvo);
  useEffect(() => {
    if (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) {
      setValor(alvo);
      return;
    }
    let quadro = 0;
    const inicio = performance.now();
    const passo = (agora: number) => {
      const t = Math.min((agora - inicio) / duracao, 1);
      setValor(alvo * (1 - (1 - t) ** 3));
      if (t < 1) quadro = requestAnimationFrame(passo);
    };
    quadro = requestAnimationFrame(passo);
    return () => cancelAnimationFrame(quadro);
  }, [alvo, duracao]);
  return valor;
}

function Numero({ valor, formato = moeda }: { valor: number; formato?: (v: number) => string }) {
  return <>{formato(useContagem(valor))}</>;
}

function Destaque({ rotulo, children, tom = "text-conteudo" }: { rotulo: string; children: ReactNode; tom?: string }) {
  return (
    <div className="flex flex-col gap-1">
      <span className="text-xs font-medium tracking-wide text-conteudo-fraco uppercase">{rotulo}</span>
      <span className={`text-2xl font-semibold tabular-nums sm:text-3xl ${tom}`}>{children}</span>
    </div>
  );
}

type Slide = { chave: string; titulo: string; corpo: ReactNode };

/**
 * A retrospectiva: o ano contado em cartões, um destaque por vez.
 *
 * Fecha o ano olhando para trás (quanto sobrou, para onde foi, o que mudou,
 * se o plano foi cumprido) e termina apontando para o planejamento do
 * próximo: no Gefi, o ano é a unidade.
 */
export function Retrospectiva() {
  const [params] = useSearchParams();
  const anoAtual = new Date().getFullYear();
  const ano = Number(params.get("ano")) || anoAtual;
  const escolhidas = useMemo(lerGuardadas, []);

  const consulta = useQuery({
    queryKey: ["retrospectiva", ano, [...escolhidas].sort()],
    queryFn: () => {
      const busca = new URLSearchParams({ ano: String(ano) });
      escolhidas.forEach((c) => busca.append("contas", c));
      return chamar<RetrospectivaRead>(`/painel/retrospectiva?${busca}`);
    },
  });
  const dados = consulta.data;
  const slides = useMemo(() => (dados ? montarSlides(dados) : []), [dados]);
  const [indice, setIndice] = useState(0);
  const total = slides.length;

  const ir = useCallback((passo: number) => setIndice((i) => Math.min(Math.max(i + passo, 0), Math.max(total - 1, 0))), [total]);
  useEffect(() => {
    const tecla = (e: KeyboardEvent) => {
      if (e.key === "ArrowRight") ir(1);
      if (e.key === "ArrowLeft") ir(-1);
    };
    window.addEventListener("keydown", tecla);
    return () => window.removeEventListener("keydown", tecla);
  }, [ir]);

  const atual = slides[indice];

  return (
    <div className="mx-auto flex max-w-2xl flex-col gap-4">
      <header className="flex items-center justify-between gap-3">
        <Link to="/painel" className="text-sm text-conteudo-sutil hover:text-conteudo">← Painel</Link>
        {dados && dados.contas.length < dados.disponiveis.length && (
          <span className="text-xs text-conteudo-fraco">
            {dados.contas.length === 1 ? "1 conta" : `${dados.contas.length} contas`} do filtro do painel
          </span>
        )}
      </header>

      {!dados ? (
        <p className="py-24 text-center text-sm text-conteudo-sutil">
          {consulta.isError ? "Não foi possível montar a retrospectiva." : `Relembrando o seu ${ano}…`}
        </p>
      ) : (
        <>
          <div className="flex gap-1" aria-hidden>
            {slides.map((s, i) => (
              <button
                key={s.chave}
                type="button"
                tabIndex={-1}
                onClick={() => setIndice(i)}
                className={["h-1 flex-1 rounded-full transition-colors", i <= indice ? "bg-marca" : "bg-borda"].join(" ")}
              />
            ))}
          </div>

          {atual && (
            <section
              key={atual.chave}
              aria-live="polite"
              className="surgir flex min-h-[26rem] flex-col gap-6 rounded-2xl border border-borda bg-superficie p-6 shadow-cartao sm:p-10"
            >
              <h1 className="text-xl font-semibold tracking-tight text-conteudo sm:text-2xl">{atual.titulo}</h1>
              <div className="flex flex-1 flex-col justify-center gap-6">{atual.corpo}</div>
            </section>
          )}

          <nav className="flex items-center justify-between gap-3">
            <button
              type="button"
              onClick={() => ir(-1)}
              disabled={indice === 0}
              className="rounded-lg border border-borda px-4 py-2 text-sm text-conteudo hover:bg-superficie-sutil disabled:opacity-40"
            >
              Anterior
            </button>
            <span className="text-xs text-conteudo-fraco tabular-nums">{indice + 1} de {total}</span>
            {indice < total - 1 ? (
              <button
                type="button"
                onClick={() => ir(1)}
                className="rounded-lg bg-marca px-4 py-2 text-sm font-medium text-marca-conteudo hover:bg-marca-forte"
              >
                Próximo
              </button>
            ) : (
              <Link to="/painel" className="rounded-lg border border-borda px-4 py-2 text-sm text-conteudo hover:bg-superficie-sutil">
                Fechar
              </Link>
            )}
          </nav>
        </>
      )}
    </div>
  );
}

function montarSlides(d: RetrospectivaRead): Slide[] {
  const slides: Slide[] = [];
  const contas = d.contas.length === 1 ? "1 conta" : `${d.contas.length} contas`;

  slides.push({
    chave: "capa",
    titulo: `Seu ${d.ano} no Gefi`,
    corpo: d.lancamentos === 0 ? (
      <p className="text-conteudo-sutil">
        Nenhum lançamento em {d.ano} nas contas escolhidas. Importe um extrato ou lance o que já aconteceu, e a
        retrospectiva ganha história.
      </p>
    ) : (
      <>
        <p className="text-5xl font-semibold tracking-tight text-marca tabular-nums sm:text-6xl">
          <Numero valor={d.lancamentos} formato={(v) => Math.round(v).toLocaleString("pt-BR")} />
        </p>
        <p className="text-lg text-conteudo-sutil">
          lançamentos em {contas}
          {!d.completo && ", até hoje"}. Vamos ver o que eles contam.
        </p>
        {!d.completo && (
          <p className="text-sm text-conteudo-fraco">O ano ainda não acabou: os números vão até hoje.</p>
        )}
      </>
    ),
  });
  if (d.lancamentos === 0) return [...slides, fecho(d)];

  const resultado = Number(d.resultado);
  const anterior = d.resultado_ano_anterior === null ? null : Number(d.resultado_ano_anterior);
  slides.push({
    chave: "saldo",
    titulo: resultado >= 0 ? "Quanto sobrou" : "Quanto faltou",
    corpo: (
      <>
        <div className="grid grid-cols-2 gap-6">
          <Destaque rotulo="Entrou" tom="text-[var(--gefi-serie-entrada)]"><Numero valor={Number(d.entradas)} /></Destaque>
          <Destaque rotulo="Saiu" tom="text-[var(--gefi-serie-saida)]"><Numero valor={Number(d.saidas)} /></Destaque>
        </div>
        <Destaque rotulo={resultado >= 0 ? "Sobrou" : "Faltou"} tom={resultado >= 0 ? "text-sucesso" : "text-perigo"}>
          <Numero valor={Math.abs(resultado)} />
        </Destaque>
        {d.poupanca !== null && Number(d.poupanca) > 0 && (
          <p className="text-conteudo-sutil">
            Você guardou <strong className="text-conteudo">{porcento(d.poupanca)}</strong> do que entrou.
          </p>
        )}
        {anterior !== null && (
          <p className="text-sm text-conteudo-sutil">
            Em {d.ano - 1}, {anterior >= 0 ? `sobraram ${moeda(anterior)}` : `faltaram ${moeda(-anterior)}`}
            {resultado !== anterior && (
              <>: {resultado > anterior ? "um ano melhor, " : "um ano mais apertado, "}
                {moeda(Math.abs(resultado - anterior))} de diferença</>
            )}.
          </p>
        )}
      </>
    ),
  });

  if (d.mes_mais_caro) {
    const caro = d.mes_mais_caro;
    const leve = d.mes_mais_leve;
    slides.push({
      chave: "meses",
      titulo: "Os meses do ano",
      corpo: (
        <>
          <Destaque rotulo="O mês mais caro" tom="text-[var(--gefi-serie-saida)]">
            {MESES_LONGOS[caro.mes - 1]}: <Numero valor={Number(caro.valor)} />
          </Destaque>
          {leve && leve.mes !== caro.mes && (
            <Destaque rotulo="O mais leve">
              {MESES_LONGOS[leve.mes - 1]}: {moeda(leve.valor)}
            </Destaque>
          )}
          <p className="text-sm text-conteudo-sutil">
            Mês caro se repete? Vale olhar o que pesou em {MESES_LONGOS[caro.mes - 1]?.toLowerCase()} e deixar
            reservado para ele no plano do ano que vem.
          </p>
        </>
      ),
    });
  }

  if (d.categorias.length) {
    const maior = Math.max(...d.categorias.map((c) => Number(c.total)));
    slides.push({
      chave: "categorias",
      titulo: "Para onde foi o dinheiro",
      corpo: (
        <ol className="flex flex-col gap-4">
          {d.categorias.map((c, i) => (
            <li key={c.nome} className="flex flex-col gap-1.5">
              <div className="flex items-center justify-between gap-3 text-sm">
                <span className="flex min-w-0 items-center gap-2 text-conteudo">
                  <span className="w-4 text-conteudo-fraco tabular-nums">{i + 1}</span>
                  <IconeCategoria icone={c.icone} animar={i === 0} className="h-5 w-5 shrink-0 text-conteudo-sutil" />
                  <span className="truncate font-medium">{c.nome}</span>
                </span>
                <span className="shrink-0 text-conteudo-sutil tabular-nums">
                  {moeda(c.total)} · {porcento(c.parte)}
                </span>
              </div>
              <div className="h-2 rounded-full bg-fundo-sutil">
                <div
                  className="h-2 rounded-full bg-[var(--gefi-serie-saida)] transition-[width] duration-700"
                  style={{ width: `${(Number(c.total) / maior) * 100}%` }}
                />
              </div>
            </li>
          ))}
        </ol>
      ),
    });
  }

  if (d.cresceu || d.caiu) {
    slides.push({
      chave: "mudou",
      titulo: `O que mudou desde ${d.ano - 1}`,
      corpo: (
        <>
          {d.cresceu && (
            <Mudanca categoria={d.cresceu} texto="subiu" tom="text-perigo" />
          )}
          {d.caiu && (
            <Mudanca categoria={d.caiu} texto="caiu" tom="text-sucesso" />
          )}
        </>
      ),
    });
  }

  if (d.maior_saida || d.maior_entrada) {
    slides.push({
      chave: "momentos",
      titulo: "Os maiores momentos",
      corpo: (
        <>
          {d.maior_entrada && (
            <Destaque rotulo={`Maior entrada · ${dataCurta(d.maior_entrada.data)}`} tom="text-[var(--gefi-serie-entrada)]">
              {moeda(d.maior_entrada.valor)}
              <span className="block text-base font-normal text-conteudo-sutil">{d.maior_entrada.descricao}</span>
            </Destaque>
          )}
          {d.maior_saida && (
            <Destaque rotulo={`Maior saída · ${dataCurta(d.maior_saida.data)}`} tom="text-[var(--gefi-serie-saida)]">
              {moeda(d.maior_saida.valor)}
              <span className="block text-base font-normal text-conteudo-sutil">
                {d.maior_saida.descricao}
                {d.maior_saida.categoria && ` · ${d.maior_saida.categoria}`}
              </span>
            </Destaque>
          )}
        </>
      ),
    });
  }

  slides.push({
    chave: "habitos",
    titulo: "Seus hábitos",
    corpo: (
      <>
        <Destaque rotulo="Dias sem gastar nada">
          <Numero valor={d.dias_sem_gastar} formato={(v) => String(Math.round(v))} />
          <span className="text-base font-normal text-conteudo-sutil"> de {d.dias_considerados}</span>
        </Destaque>
        {d.dia_da_semana !== null && (
          <p className="text-conteudo-sutil">
            O dia em que mais sai dinheiro é <strong className="text-conteudo">{DIAS[d.dia_da_semana]}</strong>.
          </p>
        )}
        {d.categorizadas_por_voce > 0 && (
          <p className="text-conteudo-sutil">
            Você deu categoria a <strong className="text-conteudo">{d.categorizadas_por_voce.toLocaleString("pt-BR")}</strong>{" "}
            {d.categorizadas_por_voce === 1 ? "lançamento" : "lançamentos"}. É isso que faz o painel saber para onde o dinheiro vai.
          </p>
        )}
      </>
    ),
  });

  if (d.plano) {
    const p = d.plano;
    slides.push({
      chave: "plano",
      titulo: "E o plano?",
      corpo: (
        <>
          <Destaque rotulo="Categorias dentro do plano" tom={p.dentro === p.planejadas ? "text-sucesso" : "text-conteudo"}>
            {p.dentro} de {p.planejadas}
          </Destaque>
          {Number(p.folga) > 0 && (
            <p className="text-conteudo-sutil">
              Nelas, sobraram <strong className="text-conteudo">{moeda(p.folga)}</strong> do que estava previsto.
            </p>
          )}
          {p.estouradas.length > 0 && (
            <p className="text-sm text-conteudo-sutil">
              Passaram do plano: {p.estouradas.join(", ")}. Um bom ponto de partida para o plano de {d.ano + 1}.
            </p>
          )}
        </>
      ),
    });
  }

  if (d.metas_concluidas.length || Number(d.reservado_no_ano) > 0) {
    slides.push({
      chave: "metas",
      titulo: "Metas",
      corpo: (
        <>
          {Number(d.reservado_no_ano) > 0 && (
            <Destaque rotulo="Reservado para metas no ano" tom="text-sucesso">
              <Numero valor={Number(d.reservado_no_ano)} />
            </Destaque>
          )}
          {d.metas_concluidas.length > 0 && (
            <div className="flex flex-col gap-2">
              <span className="text-xs font-medium tracking-wide text-conteudo-fraco uppercase">Conquistadas</span>
              <ul className="flex flex-wrap gap-2">
                {d.metas_concluidas.map((m) => (
                  <li key={m} className="rounded-full bg-sucesso-fraco px-3 py-1 text-sm text-sucesso">{m}</li>
                ))}
              </ul>
            </div>
          )}
        </>
      ),
    });
  }

  return [...slides, fecho(d)];
}

function Mudanca({ categoria, texto, tom }: {
  categoria: RetrospectivaRead["categorias"][number]; texto: string; tom: string;
}) {
  const diferenca = Math.abs(Number(categoria.total) - Number(categoria.ano_anterior));
  return (
    <div className="flex items-start gap-3">
      <IconeCategoria icone={categoria.icone} animar className="mt-1 h-6 w-6 shrink-0 text-conteudo-sutil" />
      <div className="flex flex-col gap-0.5">
        <span className="font-medium text-conteudo">{categoria.nome}</span>
        <span className={`text-2xl font-semibold tabular-nums ${tom}`}>
          {texto} {moeda(diferenca)}
        </span>
        <span className="text-sm text-conteudo-sutil">
          de {moeda(categoria.ano_anterior)} para {moeda(categoria.total)}
        </span>
      </div>
    </div>
  );
}

function fecho(d: RetrospectivaRead): Slide {
  const proximo = d.ano + 1;
  const conta = d.contas.length === 1 ? `&conta=${d.contas[0]}` : "";
  return {
    chave: "fecho",
    titulo: `E ${proximo}?`,
    corpo: (
      <>
        <p className="text-lg text-conteudo-sutil">
          O melhor jeito de fechar um ano é já ter o próximo desenhado: quanto vai para cada categoria, mês a mês,
          com o Gefi avisando quando o ritmo sair do trilho.
        </p>
        <div className="flex flex-wrap gap-3">
          <Link
            to={`/planejar?ano=${proximo}${conta}`}
            className="rounded-lg bg-marca px-4 py-2 text-sm font-medium text-marca-conteudo hover:bg-marca-forte"
          >
            Planejar {proximo}
          </Link>
          <Link to="/painel" className="rounded-lg border border-borda px-4 py-2 text-sm text-conteudo hover:bg-superficie-sutil">
            Voltar ao painel
          </Link>
        </div>
      </>
    ),
  };
}
