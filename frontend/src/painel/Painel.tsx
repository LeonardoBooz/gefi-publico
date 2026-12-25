import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";

import { chamar } from "../api/cliente";
import type { CategoriaDoPainel, PainelAnualRead } from "../api/tipos";
import { IconeCategoria } from "../categorias/IconesCategoria";
import { moeda } from "../formato";
import { Cartao } from "../ui/Cartao";
import { IconeAlerta } from "../ui/Icones";
import { BarrasDoAno, MESES_LONGOS, SaldoDoAno } from "./Graficos";
import { saldosDoCenario, Simulador, type Cenario, CENARIO_VAZIO } from "./Simulador";
import { Contador, atraso } from "../ui/Movimento";
import { tutoriaisVistos, useTutorial } from "../tutoriais/Guia";
import { GefiDiz } from "../ui/Marca";

const GUARDADAS = "gefi.painel.contas";

export function lerGuardadas(): string[] {
  try {
    const valor = JSON.parse(localStorage.getItem(GUARDADAS) ?? "[]");
    return Array.isArray(valor) ? valor.filter((v) => typeof v === "string") : [];
  } catch {
    return [];
  }
}

/**
 * O painel anual: a primeira tela de quem entra.
 *
 * O Gefi acredita em planejar o ano inteiro, não o mês. Por isso a visão é
 * sempre de janeiro a dezembro: o que já aconteceu, como o ano se compara
 * ao anterior e, no ano corrente, aonde o ritmo atual leva em dezembro.
 */
export function Painel() {
  const anoAtual = new Date().getFullYear();
  const [ano, setAno] = useState(anoAtual);
  // Vazio = todas as minhas contas. A escolha fica guardada neste aparelho.
  const [escolhidas, setEscolhidas] = useState<string[]>(lerGuardadas);

  useEffect(() => {
    localStorage.setItem(GUARDADAS, JSON.stringify(escolhidas));
  }, [escolhidas]);

  const consulta = useQuery({
    queryKey: ["painel", ano, [...escolhidas].sort()],
    queryFn: () => {
      const params = new URLSearchParams({ ano: String(ano) });
      escolhidas.forEach((c) => params.append("contas", c));
      return chamar<PainelAnualRead>(`/painel/anual?${params}`);
    },
    placeholderData: keepPreviousData,
    retry: (falhas, erro) => !(erro && typeof erro === "object" && "status" in erro && erro.status === 404) && falhas < 2,
  });

  // Conta guardada que não existe mais (saí dela, foi apagada): some do filtro.
  useEffect(() => {
    if (consulta.isError && escolhidas.length) setEscolhidas([]);
  }, [consulta.isError, escolhidas.length]);

  const dados = consulta.data;
  // O cenário do "e se…" vale para o recorte que está na tela.
  const [cenario, setCenario] = useState<Cenario>(CENARIO_VAZIO);
  useEffect(() => setCenario(CENARIO_VAZIO), [ano, escolhidas]);
  const simulado = useMemo(() => (dados ? saldosDoCenario(dados, cenario) : null), [dados, cenario]);
  const contaUnica = dados && dados.contas.length === 1 ? dados.contas[0] : undefined;

  return (
    <div className="mx-auto flex max-w-6xl flex-col gap-5">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div className="flex flex-col gap-1">
          <h1 className="text-2xl font-semibold tracking-tight text-conteudo">Painel de {ano}</h1>
          <p className="text-sm text-conteudo-sutil">
            Pense no ano inteiro: o que já passou, e aonde o seu ritmo leva até dezembro.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link
            to="/fechamento"
            data-tutorial="painel-fechar"
            className="rounded-lg border border-borda bg-superficie px-4 py-2 text-sm font-medium text-conteudo hover:bg-superficie-sutil"
          >
            Fechar o mês
          </Link>
          {/* A retrospectiva abre com o ano acabando (dezembro) ou já fechado. */}
          {(ano < anoAtual || (ano === anoAtual && new Date().getMonth() === 11)) && (
            <Link
              to={`/retrospectiva?ano=${ano}`}
              className="rounded-lg border border-borda bg-superficie px-4 py-2 text-sm font-medium text-conteudo hover:bg-superficie-sutil"
            >
              Seu {ano} no Gefi
            </Link>
          )}
          <Link
            data-tutorial="painel-planejar"
            to={`/planejar?ano=${ano}${contaUnica ? `&conta=${contaUnica}` : ""}`}
            className="rounded-lg bg-marca px-4 py-2 text-sm font-medium text-marca-conteudo hover:bg-marca-forte"
          >
            Planejar {ano}
          </Link>
        </div>
      </header>

      <OfertaDeTour />

      <Filtros
        ano={ano}
        anoAtual={anoAtual}
        aoMudarAno={setAno}
        dados={dados}
        escolhidas={escolhidas}
        aoEscolher={setEscolhidas}
      />

      {!dados ? (
        <p className="py-16 text-center text-sm text-conteudo-sutil">
          {consulta.isError ? "Não foi possível carregar o painel." : "Carregando o seu ano…"}
        </p>
      ) : dados.disponiveis.length === 0 ? (
        <Cartao>
          <p className="text-sm text-conteudo-sutil">
            Você ainda não tem contas. <Link to="/minhas-financas" className="text-marca underline">Comece pelas suas finanças</Link>{" "}
            ou <Link to="/importar" className="text-marca underline">importe um extrato</Link>.
          </p>
        </Cartao>
      ) : (
        <div className={["flex flex-col gap-5 transition-opacity", consulta.isFetching ? "opacity-70" : ""].join(" ")}>
          <div data-tutorial="painel-indicadores">
            <Indicadores dados={dados} />
          </div>
          <div className="grid gap-5 lg:grid-cols-2">
            <Cartao
              tutorial="painel-graficos"
              titulo="Entradas e saídas por mês"
              acao={<Legenda />}
            >
              <BarrasDoAno meses={dados.meses} ano={dados.ano} />
            </Cartao>
            <Cartao titulo="Saldo ao fim de cada mês">
              <SaldoDoAno
                meses={dados.meses}
                inicial={Number(dados.totais.saldo_inicial)}
                ano={dados.ano}
                simulado={simulado}
              />
              {dados.meses.some((m) => m.previsto) && (
                <p className="mt-2 text-xs text-conteudo-fraco">
                  Tracejado: previsão pelo ritmo atual (a média dos meses já fechados).
                  {simulado && " Pontilhado: o seu cenário."}
                </p>
              )}
            </Cartao>
          </div>
          {dados.meses.some((m) => m.previsto) && (
            <Simulador dados={dados} cenario={cenario} aoMudar={setCenario} simulado={simulado} contaUnica={contaUnica} />
          )}
          <div className="grid gap-5 lg:grid-cols-[3fr_2fr]">
            <Categorias dados={dados} />
            <Metas dados={dados} />
          </div>
          <MesAMes dados={dados} />
        </div>
      )}
    </div>
  );
}

function Filtros({
  ano,
  anoAtual,
  aoMudarAno,
  dados,
  escolhidas,
  aoEscolher,
}: {
  ano: number;
  anoAtual: number;
  aoMudarAno: (a: number) => void;
  dados?: PainelAnualRead;
  escolhidas: string[];
  aoEscolher: (c: string[]) => void;
}) {
  const todas = escolhidas.length === 0;
  function alternar(id: string) {
    const nova = escolhidas.includes(id) ? escolhidas.filter((c) => c !== id) : [...escolhidas, id];
    // Marcar todas uma a uma é o mesmo que "Todas".
    aoEscolher(dados && nova.length === dados.disponiveis.length ? [] : nova);
  }
  const chip = (ativo: boolean) =>
    [
      "rounded-full border px-3 py-1 text-sm transition-colors",
      ativo
        ? "border-marca bg-marca-fraca font-medium text-marca"
        : "border-borda text-conteudo-sutil hover:border-borda-forte hover:text-conteudo",
    ].join(" ");

  return (
    <div className="flex flex-wrap items-center gap-3">
      <div className="flex items-center rounded-lg border border-borda bg-superficie" role="group" aria-label="Ano">
        <button type="button" onClick={() => aoMudarAno(ano - 1)} aria-label="Ano anterior" className="px-3 py-1.5 text-conteudo-sutil hover:text-conteudo">
          ‹
        </button>
        <span className="min-w-14 text-center text-sm font-semibold tabular-nums text-conteudo">{ano}</span>
        <button
          type="button"
          onClick={() => aoMudarAno(ano + 1)}
          disabled={ano >= anoAtual + 1}
          aria-label="Próximo ano"
          className="px-3 py-1.5 text-conteudo-sutil hover:text-conteudo disabled:opacity-30"
        >
          ›
        </button>
      </div>
      {ano !== anoAtual && (
        <button type="button" onClick={() => aoMudarAno(anoAtual)} className="text-sm text-marca hover:underline">
          Voltar para {anoAtual}
        </button>
      )}
      <span className="mx-1 hidden h-6 w-px bg-borda sm:block" />
      <div data-tutorial="painel-contas" className="flex flex-wrap items-center gap-2" role="group" aria-label="Contas consideradas">
        <button type="button" aria-pressed={todas} onClick={() => aoEscolher([])} className={chip(todas)}>
          Todas as contas
        </button>
        {dados?.disponiveis.map((c) => (
          <button
            key={c.id}
            type="button"
            aria-pressed={!todas && escolhidas.includes(c.id)}
            onClick={() => alternar(c.id)}
            className={chip(!todas && escolhidas.includes(c.id))}
          >
            {c.tipo === "pessoal" ? "Minhas finanças" : c.nome}
          </button>
        ))}
      </div>
    </div>
  );
}

function Legenda() {
  return (
    <div className="flex items-center gap-3 text-xs text-conteudo-sutil">
      <span className="flex items-center gap-1.5">
        <span className="h-2.5 w-2.5 rounded-sm bg-serie-entrada" /> Entradas
      </span>
      <span className="flex items-center gap-1.5">
        <span className="h-2.5 w-2.5 rounded-sm bg-serie-saida" /> Saídas
      </span>
    </div>
  );
}

function Indicador({
  rotulo,
  valor,
  detalhe,
  ordem = 0,
}: {
  rotulo: string;
  valor: string | number;
  detalhe?: React.ReactNode;
  ordem?: number;
}) {
  return (
    <div style={atraso(ordem * 70)} className="entrar levantar rounded-xl border border-borda bg-superficie p-4 shadow-cartao">
      <p className="text-xs font-medium tracking-wide text-conteudo-sutil uppercase">{rotulo}</p>
      <p className="mt-1 text-2xl font-semibold tabular-nums tracking-tight text-conteudo">
        {/* O valor conta até o número e desliza quando o ano ou a conta mudam. */}
        <Contador valor={Number(valor)} formatar={moeda} />
      </p>
      {detalhe && <p className="mt-1 text-xs text-conteudo-fraco">{detalhe}</p>}
    </div>
  );
}

function Indicadores({ dados }: { dados: PainelAnualRead }) {
  const t = dados.totais;
  const corrente = dados.mes_atual !== null;
  const ateQuando = corrente ? `até ${MESES_LONGOS[dados.mes_atual! - 1]?.toLowerCase()}` : "no ano";
  const poupanca = t.poupanca === null ? null : Math.round(Number(t.poupanca) * 100);
  if (dados.meses.every((m) => m.previsto)) {
    // Ano que ainda não começou: tudo é previsão pelo ritmo de hoje.
    const sobra = Number(t.entradas_projetadas) - Number(t.saidas_projetadas);
    return (
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Indicador rotulo="Entradas previstas" valor={t.entradas_projetadas} detalhe="no ritmo de hoje" />
        <Indicador ordem={1} rotulo="Saídas previstas" valor={t.saidas_projetadas} detalhe={`${moeda(t.media_saidas)} por mês`} />
        <Indicador ordem={2} rotulo="Sobra prevista" valor={sobra} detalhe="se nada mudar" />
        <Indicador ordem={3} rotulo="Saldo previsto em dezembro" valor={t.saldo_final} detalhe={`partindo de ${moeda(t.saldo_inicial)} hoje`} />
      </div>
    );
  }
  return (
    <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
      <Indicador rotulo="Entradas" valor={t.entradas} detalhe={ateQuando} />
      <Indicador ordem={1} rotulo="Saídas" valor={t.saidas} detalhe={`média de ${moeda(t.media_saidas)} por mês`} />
      <Indicador ordem={2}
        rotulo="Sobrou"
        valor={t.resultado}
        detalhe={poupanca === null ? ateQuando : `${poupanca}% do que entrou`}
      />
      <Indicador ordem={3}
        rotulo={dados.meses.some((m) => m.previsto) ? "Saldo previsto em dezembro" : "Saldo em dezembro"}
        valor={t.saldo_final}
        detalhe={`começou o ano com ${moeda(t.saldo_inicial)}`}
      />
    </div>
  );
}

function Categorias({ dados }: { dados: PainelAnualRead }) {
  const [lado, setLado] = useState<"saidas" | "entradas">("saidas");
  // Ano que ainda não começou: o que se mostra é a previsão.
  const futuro = dados.meses.every((m) => m.previsto);
  const itens: CategoriaDoPainel[] = (lado === "saidas" ? dados.saidas_por_categoria : dados.entradas_por_categoria).filter(
    (c) => !futuro || Number(c.projetado) > 0 || c.planejado !== null,
  );
  const total = itens.reduce((s, c) => s + Number(futuro ? c.projetado : c.total), 0);
  const maior = Math.max(...itens.flatMap((c) => [Number(c.total), Number(c.projetado), Number(c.planejado ?? 0)]), 1);
  const haPrevisao = dados.meses.some((m) => m.previsto);
  const comPlano = itens.some((c) => c.planejado !== null);
  const cor = lado === "saidas" ? "bg-serie-saida" : "bg-serie-entrada";

  return (
    <Cartao
      titulo={
        futuro
          ? `Previsto por categoria em ${dados.ano}`
          : comPlano
            ? `Plano e realizado em ${dados.ano}`
            : `Para onde foi o dinheiro em ${dados.ano}`
      }
      acao={
        <div className="flex rounded-lg border border-borda p-0.5 text-xs" role="group" aria-label="Lado">
          {(["saidas", "entradas"] as const).map((l) => (
            <button
              key={l}
              type="button"
              aria-pressed={lado === l}
              onClick={() => setLado(l)}
              className={["rounded-md px-2.5 py-1", lado === l ? "bg-marca-fraca font-medium text-marca" : "text-conteudo-sutil"].join(" ")}
            >
              {l === "saidas" ? "Saídas" : "Entradas"}
            </button>
          ))}
        </div>
      }
    >
      {itens.length === 0 ? (
        <p className="py-6 text-center text-sm text-conteudo-sutil">Nenhum lançamento neste ano.</p>
      ) : (
        <ul className="flex flex-col gap-3.5">
          {itens.map((c) => {
            const real = Number(c.total);
            const ritmo = Number(c.projetado);
            const plano = c.planejado === null ? null : Number(c.planejado);
            const fora = plano !== null && haPrevisao && (lado === "saidas" ? ritmo > plano : ritmo < plano);
            const barra = c.categoria_id || c.nome === "Outras" ? cor : "bg-borda-forte";
            return (
              <li key={c.nome}>
                <div className="flex items-center justify-between gap-3 text-sm">
                  <span className="flex min-w-0 items-center gap-2 text-conteudo">
                    <IconeCategoria icone={c.icone} className="h-4 w-4 shrink-0 text-conteudo-sutil" />
                    <span className="truncate">{c.nome}</span>
                  </span>
                  <span className="shrink-0 tabular-nums text-conteudo">
                    {moeda(futuro ? ritmo : real)}
                    {futuro && plano === null && <span className="ml-1 text-xs text-conteudo-fraco">previsto</span>}
                    {plano !== null ? (
                      <span className="ml-1 text-xs text-conteudo-sutil">de {moeda(plano)}</span>
                    ) : (
                      <span className="ml-2 text-xs text-conteudo-fraco">
                        {total ? Math.round(((futuro ? ritmo : real) / total) * 100) : 0}%
                      </span>
                    )}
                  </span>
                </div>
                <div className="relative mt-1.5 h-2 rounded-full bg-fundo-sutil">
                  {/* Vazado: até onde o ritmo leva. Cheio: o que já aconteceu. */}
                  {haPrevisao && ritmo > real && (
                    <div className={["absolute inset-y-0 left-0 rounded-full opacity-25", barra].join(" ")} style={{ width: `${(ritmo / maior) * 100}%` }} />
                  )}
                  <div className={["absolute inset-y-0 left-0 rounded-full", barra].join(" ")} style={{ width: `${(real / maior) * 100}%` }} />
                  {plano !== null && (
                    <div
                      className="absolute -top-1 -bottom-1 w-0.5 rounded-full bg-conteudo"
                      style={{ left: `calc(${(plano / maior) * 100}% - 1px)` }}
                      title={`Plano: ${moeda(plano)}`}
                    />
                  )}
                </div>
                {(haPrevisao || fora) && plano !== null && (
                  <p className={["mt-1 flex items-center gap-1 text-xs", fora ? "text-alerta" : "text-conteudo-fraco"].join(" ")}>
                    {fora && <IconeAlerta className="h-3.5 w-3.5" />}
                    {futuro ? `Previsto: ${moeda(ritmo)} no ano` : `No ritmo atual, ${moeda(ritmo)} em dezembro`}
                    {fora ? (lado === "saidas" ? " · acima do plano" : " · abaixo da meta") : " · dentro do plano"}
                  </p>
                )}
              </li>
            );
          })}
        </ul>
      )}
      {comPlano && (
        <p className="mt-4 flex items-center gap-3 text-[0.7rem] text-conteudo-fraco">
          {!futuro && <span className="flex items-center gap-1"><span className={["h-2 w-3 rounded-full", cor].join(" ")} /> realizado</span>}
          {haPrevisao && <span className="flex items-center gap-1"><span className={["h-2 w-3 rounded-full opacity-25", cor].join(" ")} /> {futuro ? "previsto" : "ritmo até dezembro"}</span>}
          <span className="flex items-center gap-1"><span className="h-3 w-0.5 rounded-full bg-conteudo" /> plano</span>
        </p>
      )}
      {dados.totais.sem_categoria > 0 && (
        <p className="mt-4 rounded-lg bg-realce-fraco px-3 py-2 text-xs text-conteudo-sutil">
          {dados.totais.sem_categoria} lançamento{dados.totais.sem_categoria > 1 ? "s" : ""} deste ano ainda sem categoria.{" "}
          <Link to="/categorizar" className="font-medium text-marca hover:underline">
            Categorizar agora
          </Link>
        </p>
      )}
    </Cartao>
  );
}

function Metas({ dados }: { dados: PainelAnualRead }) {
  return (
    <Cartao titulo="Metas em andamento" acao={<Link to="/projetos" className="text-xs text-marca hover:underline">Ver projetos</Link>}>
      {dados.metas.length === 0 ? (
        <p className="py-6 text-center text-sm text-conteudo-sutil">
          Nenhuma meta aberta. Um projeto com valor alvo vira meta do ano.
        </p>
      ) : (
        <ul className="flex flex-col gap-4">
          {dados.metas.map((m) => {
            const alvo = m.valor_alvo ? Number(m.valor_alvo) : null;
            const pct = alvo ? Math.min(Number(m.reservado) / alvo, 1) : null;
            return (
              <li key={m.id}>
                <div className="flex items-baseline justify-between gap-3 text-sm">
                  <span className="min-w-0 truncate text-conteudo">
                    {m.nome} <span className="text-xs text-conteudo-fraco">· {m.conta_nome}</span>
                  </span>
                  <span className="shrink-0 text-xs tabular-nums text-conteudo-sutil">
                    {moeda(m.reservado)}
                    {alvo !== null && <> de {moeda(alvo)}</>}
                  </span>
                </div>
                {pct !== null && (
                  <div className="mt-1.5 h-2 rounded-full bg-fundo-sutil" role="progressbar" aria-valuenow={Math.round(pct * 100)} aria-valuemin={0} aria-valuemax={100}>
                    <div className="h-2 rounded-full bg-marca" style={{ width: `${pct * 100}%` }} />
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </Cartao>
  );
}

function MesAMes({ dados }: { dados: PainelAnualRead }) {
  const temAnterior = useMemo(() => dados.meses.some((m) => Number(m.saidas_ano_anterior) || Number(m.entradas_ano_anterior)), [dados]);
  return (
    <Cartao titulo="Mês a mês">
      <div className="-mx-5 overflow-x-auto">
        <table className="w-full min-w-[40rem] text-sm">
          <thead>
            <tr className="border-b border-borda text-left text-xs text-conteudo-sutil">
              <th className="px-5 py-2 font-medium">Mês</th>
              <th className="px-3 py-2 text-right font-medium">Entradas</th>
              <th className="px-3 py-2 text-right font-medium">Saídas</th>
              <th className="px-3 py-2 text-right font-medium">Sobrou</th>
              <th className="px-3 py-2 text-right font-medium">Saldo no fim</th>
              {temAnterior && <th className="px-5 py-2 text-right font-medium">Saídas em {dados.ano - 1}</th>}
            </tr>
          </thead>
          <tbody>
            {dados.meses.map((m) => (
              <tr
                key={m.mes}
                className={[
                  "border-b border-borda last:border-0",
                  m.previsto ? "text-conteudo-fraco italic" : "text-conteudo",
                  dados.mes_atual === m.mes ? "bg-marca-fraca/40" : "",
                ].join(" ")}
              >
                <td className="px-5 py-2">
                  {MESES_LONGOS[m.mes - 1]}
                  {m.previsto && <span className="ml-1.5 text-xs not-italic">previsto</span>}
                  {dados.mes_atual === m.mes && <span className="ml-1.5 text-xs text-marca">agora</span>}
                </td>
                <td className="px-3 py-2 text-right tabular-nums">{moeda(m.entradas)}</td>
                <td className="px-3 py-2 text-right tabular-nums">{moeda(m.saidas)}</td>
                <td className={["px-3 py-2 text-right tabular-nums", Number(m.resultado) < 0 && !m.previsto ? "text-perigo" : ""].join(" ")}>
                  {moeda(m.resultado)}
                </td>
                <td className="px-3 py-2 text-right tabular-nums">{moeda(m.saldo_final)}</td>
                {temAnterior && <td className="px-5 py-2 text-right tabular-nums text-conteudo-sutil">{moeda(m.saidas_ano_anterior)}</td>}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Cartao>
  );
}

const CHAVE_OFERTA = "gefi.tutoriais.oferta-dispensada";

/** No primeiro acesso, o Gefi oferece o tour (uma vez; dispensado, não volta). */
function OfertaDeTour() {
  const { iniciar, ativo } = useTutorial();
  const [dispensada, setDispensada] = useState(
    () => localStorage.getItem(CHAVE_OFERTA) === "1" || tutoriaisVistos().includes("primeiros-passos"),
  );
  if (dispensada || ativo) return null;
  const dispensar = () => {
    localStorage.setItem(CHAVE_OFERTA, "1");
    setDispensada(true);
  };
  return (
    <div className="entrar" data-oferta-tutorial>
      <GefiDiz humor="saudacao" titulo="Primeira vez por aqui?">
        <p>Te mostro o essencial em um minuto. Os tutoriais também ficam na aba Tutoriais, no menu.</p>
        <div className="mt-2 flex gap-3">
          <button
            type="button"
            onClick={() => {
              dispensar();
              iniciar("primeiros-passos");
            }}
            className="font-medium text-marca hover:underline"
          >
            Fazer o tour
          </button>
          <button type="button" onClick={dispensar} className="text-conteudo-fraco hover:underline">
            Agora não
          </button>
        </div>
      </GefiDiz>
    </div>
  );
}
