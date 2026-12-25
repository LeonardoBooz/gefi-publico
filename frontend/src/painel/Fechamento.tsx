import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { chamar } from "../api/cliente";
import type { FechamentoRead, PassoDoFechamento } from "../api/tipos";
import { mensagemDoErro } from "../autenticacao/useSessao";
import { IconeCategoria } from "../categorias/IconesCategoria";
import { dataHora, moeda } from "../formato";
import { Alerta } from "../ui/Alerta";
import { Cartao } from "../ui/Cartao";
import { IconeAlerta, IconeCheque } from "../ui/Icones";
import { MESES_LONGOS } from "./Graficos";
import { lerGuardadas } from "./Painel";

/** "2026-11" → dia 1 do mês; sem nada (ou inválido), o mês anterior ao de hoje. */
function mesDoParametro(valor: string | null): string {
  if (valor && /^\d{4}-\d{2}$/.test(valor)) return `${valor}-01`;
  const hoje = new Date();
  const anterior = new Date(hoje.getFullYear(), hoje.getMonth() - 1, 1);
  return `${anterior.getFullYear()}-${String(anterior.getMonth() + 1).padStart(2, "0")}-01`;
}

function somarMeses(iso: string, n: number): string {
  const [ano, mes] = iso.split("-").map(Number);
  const alvo = new Date(ano!, mes! - 1 + n, 1);
  return `${alvo.getFullYear()}-${String(alvo.getMonth() + 1).padStart(2, "0")}`;
}

function nomeDoMes(iso: string) {
  const [ano, mes] = iso.split("-").map(Number);
  return { nome: MESES_LONGOS[mes! - 1]!.toLowerCase(), ano: ano! };
}

/**
 * Fechar o mês: um roteiro curto para revisar o mês que acabou.
 *
 * Os passos dizem o que falta e levam aonde se resolve; o resumo compara
 * com o mês anterior e as categorias com a média dos três meses antes; a
 * nota guarda o que fica para o próximo. Usa as mesmas contas do painel.
 */
export function Fechamento() {
  const [parametros, setParametros] = useSearchParams();
  const mes = mesDoParametro(parametros.get("mes"));
  const { nome, ano } = nomeDoMes(mes);
  const escolhidas = lerGuardadas();
  const clienteQuery = useQueryClient();

  const consulta = useQuery({
    queryKey: ["fechamento", mes, [...escolhidas].sort()],
    queryFn: () => {
      const params = new URLSearchParams({ mes });
      escolhidas.forEach((c) => params.append("contas", c));
      return chamar<FechamentoRead>(`/painel/fechamento?${params}`);
    },
    placeholderData: keepPreviousData,
  });
  const dados = consulta.data;

  const [nota, setNota] = useState("");
  useEffect(() => setNota(dados?.fechado?.nota ?? ""), [dados?.fechado?.nota, mes]);

  const atualizar = () => clienteQuery.invalidateQueries({ queryKey: ["fechamento"] });
  const fechar = useMutation({
    mutationFn: () => chamar(`/painel/fechamento/${mes}`, { metodo: "PUT", corpo: { nota } }),
    onSuccess: () => {
      atualizar();
      clienteQuery.invalidateQueries({ queryKey: ["notificacoes"] });
    },
  });
  const reabrir = useMutation({
    mutationFn: () => chamar<void>(`/painel/fechamento/${mes}`, { metodo: "DELETE" }),
    onSuccess: atualizar,
  });

  const irPara = (n: number) => setParametros({ mes: somarMeses(mes, n) });
  const hoje = new Date();
  const proximoEhFuturo = somarMeses(mes, 1) > `${hoje.getFullYear()}-${String(hoje.getMonth() + 1).padStart(2, "0")}`;
  const pendentes = dados?.passos.filter((p) => p.estado === "pendente").length ?? 0;
  const resultado = Number(dados?.resultado ?? 0);
  const diferenca = resultado - Number(dados?.resultado_anterior ?? 0);

  return (
    <div className="mx-auto flex max-w-4xl flex-col gap-5">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div className="flex flex-col gap-1">
          <h1 className="text-2xl font-semibold tracking-tight text-conteudo">
            Fechar {nome} de {ano}
          </h1>
          <p className="text-sm text-conteudo-sutil">
            Uns minutos para deixar o mês em ordem e ver como ele fechou.
            {dados && dados.escolhidas.length < dados.contas.length && " Com as contas escolhidas no painel."}
          </p>
        </div>
        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={() => irPara(-1)}
            aria-label="Mês anterior"
            className="rounded-lg border border-borda px-3 py-2 text-sm text-conteudo hover:bg-superficie-sutil"
          >
            ‹
          </button>
          <button
            type="button"
            onClick={() => irPara(1)}
            disabled={proximoEhFuturo}
            aria-label="Próximo mês"
            className="rounded-lg border border-borda px-3 py-2 text-sm text-conteudo hover:bg-superficie-sutil disabled:opacity-40"
          >
            ›
          </button>
        </div>
      </header>

      {consulta.isError && <Alerta tom="erro">{mensagemDoErro(consulta.error)}</Alerta>}

      {dados && (
        <>
          <MesesDoAno ano={ano} atual={mes} fechados={dados.fechados_no_ano} aoEscolher={(m) => setParametros({ mes: m })} />

          <Cartao
            titulo="Antes de fechar"
            acao={
              <span className="text-xs text-conteudo-sutil">
                {pendentes === 0 ? "Tudo em ordem" : `${pendentes} ${pendentes === 1 ? "pendência" : "pendências"}`}
              </span>
            }
          >
            <ol className="flex flex-col divide-y divide-borda">
              {dados.passos.map((p) => (
                <Passo key={p.chave} passo={p} />
              ))}
            </ol>
          </Cartao>

          <div className="grid gap-5 sm:grid-cols-3">
            <Numero rotulo="Entrou" valor={moeda(dados.entradas)} tom="positivo" />
            <Numero rotulo="Saiu" valor={moeda(dados.saidas)} />
            <Numero
              rotulo="Sobrou"
              valor={moeda(dados.resultado)}
              tom={resultado >= 0 ? "positivo" : "negativo"}
              nota={
                dados.lancamentos === 0
                  ? "Nenhum lançamento no mês."
                  : `${diferenca >= 0 ? "+" : "−"}${moeda(Math.abs(diferenca))} em relação ao mês anterior`
              }
            />
          </div>

          {dados.categorias.length > 0 && (
            <Cartao titulo="Para onde foi o dinheiro" acao={<span className="text-xs text-conteudo-sutil">contra a média dos 3 meses antes</span>}>
              <ul className="flex flex-col gap-3">
                {dados.categorias.map((c) => {
                  const variacao = Number(c.variacao);
                  const relevante = Math.abs(variacao) >= Math.max(20, Number(c.media) * 0.1);
                  return (
                    <li key={c.nome} className="flex items-center gap-3">
                      <span className="grid size-8 shrink-0 place-items-center rounded-lg bg-superficie-sutil text-conteudo-sutil">
                        <IconeCategoria icone={c.icone} className="size-4" />
                      </span>
                      <span className="min-w-0 flex-1 truncate text-sm text-conteudo">{c.nome}</span>
                      {relevante && Number(c.media) > 0 && (
                        <span className={["text-xs tabular-nums", variacao > 0 ? "text-perigo" : "text-sucesso"].join(" ")}>
                          {variacao > 0 ? "▲" : "▼"} {moeda(Math.abs(variacao))}
                        </span>
                      )}
                      {Number(c.media) === 0 && <span className="text-xs text-conteudo-fraco">novo</span>}
                      <span className="w-28 text-right text-sm font-medium text-conteudo tabular-nums">{moeda(c.total)}</span>
                    </li>
                  );
                })}
              </ul>
            </Cartao>
          )}

          <Cartao titulo={dados.fechado ? `${nome[0]!.toUpperCase()}${nome.slice(1)} está fechado` : "O que fica deste mês"}>
            <div className="flex flex-col gap-3">
              {dados.fechado && (
                <p className="flex items-center gap-2 text-sm text-sucesso">
                  <IconeCheque className="size-4" /> Fechado em {dataHora(dados.fechado.fechado_em)}.
                </p>
              )}
              <textarea
                value={nota}
                onChange={(e) => setNota(e.target.value)}
                maxLength={500}
                rows={3}
                placeholder="Uma decisão para o próximo mês, um gasto que não se repete, algo que deu certo…"
                className="w-full rounded-lg border border-borda-forte bg-superficie px-3 py-2 text-sm text-conteudo placeholder:text-conteudo-fraco"
              />
              {fechar.isError && <Alerta tom="erro">{mensagemDoErro(fechar.error)}</Alerta>}
              <div className="flex flex-wrap items-center gap-3">
                <button
                  type="button"
                  disabled={!dados.pode_fechar || fechar.isPending || (!!dados.fechado && nota === dados.fechado.nota)}
                  onClick={() => fechar.mutate()}
                  className="rounded-lg bg-marca px-4 py-2 text-sm font-medium text-marca-conteudo hover:bg-marca-forte disabled:opacity-50"
                >
                  {dados.fechado ? "Salvar a nota" : `Fechar ${nome}`}
                </button>
                {dados.fechado ? (
                  <button
                    type="button"
                    onClick={() => reabrir.mutate()}
                    className="text-sm text-conteudo-sutil hover:text-conteudo hover:underline"
                  >
                    Reabrir o mês
                  </button>
                ) : (
                  pendentes > 0 && (
                    <span className="text-xs text-conteudo-fraco">Dá para fechar com pendências; elas continuam aqui.</span>
                  )
                )}
                <Link to="/painel" className="ml-auto text-sm text-marca hover:underline">
                  Ver o ano no painel
                </Link>
              </div>
            </div>
          </Cartao>
        </>
      )}
    </div>
  );
}

function Passo({ passo }: { passo: PassoDoFechamento }) {
  const feito = passo.estado === "feito";
  return (
    <li className="flex items-start gap-3 py-3 first:pt-0 last:pb-0">
      <span
        className={[
          "mt-0.5 grid size-6 shrink-0 place-items-center rounded-full",
          feito ? "bg-sucesso-fraco text-sucesso" : passo.estado === "atencao" ? "bg-alerta-fraco text-alerta" : "bg-marca-fraca text-marca",
        ].join(" ")}
      >
        {feito ? <IconeCheque className="size-3.5" /> : passo.estado === "atencao" ? <IconeAlerta className="size-3.5" /> : (
          <span className="text-xs font-semibold">{passo.pendentes}</span>
        )}
      </span>
      <div className="min-w-0 flex-1">
        <p className={["text-sm font-medium", feito ? "text-conteudo-sutil" : "text-conteudo"].join(" ")}>{passo.titulo}</p>
        <p className="text-xs text-conteudo-sutil">{passo.texto}</p>
      </div>
      {passo.link && passo.acao && (
        <Link
          to={passo.link}
          className={[
            "shrink-0 rounded-lg px-3 py-1.5 text-xs font-medium",
            feito ? "text-conteudo-sutil hover:text-conteudo" : "border border-borda text-conteudo hover:bg-superficie-sutil",
          ].join(" ")}
        >
          {passo.acao}
        </Link>
      )}
    </li>
  );
}

function Numero({ rotulo, valor, tom, nota }: { rotulo: string; valor: string; tom?: "positivo" | "negativo"; nota?: string }) {
  return (
    <div className="rounded-xl border border-borda bg-superficie p-5 shadow-cartao">
      <p className="text-xs font-medium tracking-wide text-conteudo-fraco uppercase">{rotulo}</p>
      <p
        className={[
          "mt-1 text-2xl font-semibold tabular-nums",
          tom === "positivo" ? "text-sucesso" : tom === "negativo" ? "text-perigo" : "text-conteudo",
        ].join(" ")}
      >
        {valor}
      </p>
      {nota && <p className="mt-1 text-xs text-conteudo-sutil">{nota}</p>}
    </div>
  );
}

/** Os doze meses do ano, com os fechados marcados: dá para ver a sequência. */
function MesesDoAno({ ano, atual, fechados, aoEscolher }: {
  ano: number; atual: string; fechados: string[]; aoEscolher: (mes: string) => void;
}) {
  const hoje = new Date();
  return (
    <ol className="grid grid-cols-6 gap-1.5 sm:grid-cols-12" aria-label={`Meses de ${ano}`}>
      {MESES_LONGOS.map((rotulo, i) => {
        const chave = `${ano}-${String(i + 1).padStart(2, "0")}`;
        const futuro = new Date(ano, i, 1) > hoje;
        const fechado = fechados.includes(`${chave}-01`);
        const selecionado = atual.startsWith(chave);
        return (
          <li key={chave}>
            <button
              type="button"
              disabled={futuro}
              onClick={() => aoEscolher(chave)}
              aria-current={selecionado ? "true" : undefined}
              title={fechado ? `${rotulo}: fechado` : rotulo}
              className={[
                "flex w-full flex-col items-center gap-0.5 rounded-lg border px-1 py-1.5 text-xs disabled:opacity-30",
                selecionado ? "border-marca bg-marca-fraca text-marca" : "border-borda text-conteudo-sutil hover:bg-superficie-sutil",
              ].join(" ")}
            >
              {rotulo.slice(0, 3)}
              <span aria-hidden className={["size-1.5 rounded-full", fechado ? "bg-sucesso" : "bg-borda-forte"].join(" ")} />
            </button>
          </li>
        );
      })}
    </ol>
  );
}
