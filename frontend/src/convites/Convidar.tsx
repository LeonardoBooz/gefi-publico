import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { chamar } from "../api/cliente";
import type { IndicacoesRead, RankingRead } from "../api/tipos";
import { mensagemDoErro } from "../autenticacao/useSessao";
import { data } from "../formato";
import { Alerta } from "../ui/Alerta";
import { Avatar } from "../ui/Avatar";
import { Cartao } from "../ui/Cartao";

/**
 * Convidar para o Gefi: o link de cada pessoa e o reconhecimento de quem
 * traz gente. Visita é quem abriu o link; trazido é quem se cadastrou por
 * ele e confirmou o e-mail. Os trazidos sobem o nível.
 */
export function Convidar() {
  const clienteQuery = useQueryClient();
  const minhas = useQuery({ queryKey: ["indicacoes"], queryFn: () => chamar<IndicacoesRead>("/indicacoes/minhas") });
  const ranking = useQuery({ queryKey: ["indicacoes", "ranking"], queryFn: () => chamar<RankingRead>("/indicacoes/ranking") });
  const [copiado, setCopiado] = useState(false);

  const aparecer = useMutation({
    mutationFn: (sim: boolean) => chamar<RankingRead>("/indicacoes/ranking", { metodo: "PUT", corpo: { aparecer: sim } }),
    onSuccess: () => clienteQuery.invalidateQueries({ queryKey: ["indicacoes"] }),
  });

  const dados = minhas.data;
  const link = dados ? `${window.location.origin}/convite/${dados.apelido}` : "";

  const copiar = async () => {
    try {
      await navigator.clipboard.writeText(link);
      setCopiado(true);
      setTimeout(() => setCopiado(false), 2000);
    } catch {
      /* sem permissão: o link segue visível para copiar à mão */
    }
  };
  const compartilhar = () =>
    navigator
      .share?.({ title: "Gefi", text: "Estou usando o Gefi para organizar o dinheiro do ano. Vem também:", url: link })
      .catch(() => {});

  const progresso =
    dados && dados.proximo_nivel
      ? Math.min(
          100,
          ((dados.trazidos - (dados.nivel?.minimo ?? 0)) / (dados.proximo_nivel.minimo - (dados.nivel?.minimo ?? 0))) * 100,
        )
      : 100;

  return (
    <div className="mx-auto flex max-w-4xl flex-col gap-5">
      <header className="flex flex-col gap-1">
        <h1 className="text-2xl font-semibold tracking-tight text-conteudo">Convide para o Gefi</h1>
        <p className="text-sm text-conteudo-sutil">
          Cada pessoa que entra pelo seu link e confirma o e-mail faz o seu nível crescer. Quem traz mais gente aparece
          no ranking, se quiser.
        </p>
      </header>

      {minhas.isError && <Alerta tom="erro">{mensagemDoErro(minhas.error)}</Alerta>}

      {dados && (
        <>
          <Cartao titulo="Seu link">
            <div className="flex flex-col gap-3">
              <div className="flex flex-wrap items-center gap-2">
                <code className="min-w-0 flex-1 truncate rounded-lg border border-borda bg-fundo-sutil px-3 py-2 text-sm text-conteudo">
                  {link}
                </code>
                <button
                  type="button"
                  onClick={copiar}
                  className="rounded-lg bg-marca px-4 py-2 text-sm font-medium text-marca-conteudo hover:bg-marca-forte"
                >
                  {copiado ? "Copiado!" : "Copiar"}
                </button>
                {"share" in navigator && (
                  <button
                    type="button"
                    onClick={compartilhar}
                    className="rounded-lg border border-borda px-4 py-2 text-sm text-conteudo hover:bg-fundo-sutil"
                  >
                    Compartilhar
                  </button>
                )}
              </div>
            </div>
          </Cartao>

          <div className="grid gap-5 sm:grid-cols-3">
            <Numero rotulo="Abriram o link" valor={dados.visitas} />
            <Numero rotulo="Entraram no Gefi" valor={dados.trazidos} destaque />
            <Numero rotulo="Falta confirmar o e-mail" valor={dados.aguardando_confirmacao} />
          </div>

          <Cartao titulo="Seu nível">
            <div className="flex flex-col gap-4">
              <div className="flex items-center gap-4">
                <span className="text-4xl" aria-hidden>{dados.nivel?.icone ?? "🫘"}</span>
                <div className="flex min-w-0 flex-1 flex-col gap-1.5">
                  <p className="text-lg font-semibold text-conteudo">
                    {dados.nivel ? dados.nivel.nome : "Ainda sem nível"}
                    {dados.posicao && (
                      <span className="ml-2 text-sm font-normal text-conteudo-sutil">{dados.posicao}º no ranking</span>
                    )}
                  </p>
                  {dados.proximo_nivel ? (
                    <>
                      <div className="h-2 rounded-full bg-fundo-sutil">
                        <div className="h-2 rounded-full bg-marca transition-[width] duration-700" style={{ width: `${progresso}%` }} />
                      </div>
                      <p className="text-xs text-conteudo-sutil">
                        Falta{dados.faltam === 1 ? "" : "m"} {dados.faltam}{" "}
                        {dados.faltam === 1 ? "pessoa" : "pessoas"} para {dados.proximo_nivel.icone} {dados.proximo_nivel.nome}.
                      </p>
                    </>
                  ) : (
                    <p className="text-xs text-conteudo-sutil">Você chegou ao último nível. Obrigado por espalhar o Gefi!</p>
                  )}
                </div>
              </div>
              <ol className="flex flex-wrap gap-2">
                {dados.niveis.map((n) => {
                  const alcancado = dados.trazidos >= n.minimo;
                  return (
                    <li
                      key={n.nome}
                      className={[
                        "flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs",
                        alcancado ? "border-marca bg-marca-fraca text-marca" : "border-borda text-conteudo-fraco",
                      ].join(" ")}
                    >
                      <span aria-hidden className={alcancado ? "" : "opacity-40 grayscale"}>{n.icone}</span>
                      {n.nome} · {n.minimo}
                    </li>
                  );
                })}
              </ol>
            </div>
          </Cartao>

          <div className="grid gap-5 lg:grid-cols-2">
            <Cartao titulo="Quem você trouxe">
              <div>
                {dados.pessoas.length === 0 ? (
                  <p className="text-sm text-conteudo-sutil">Ninguém ainda. Mande o link para quem divide contas com você.</p>
                ) : (
                  <ul className="flex flex-col gap-3">
                    {dados.pessoas.map((p) => (
                      <li key={p.usuario.id} className="flex items-center gap-3">
                        <Avatar nome={p.usuario.nome} sobrenome={p.usuario.ultimo_nome} semente={p.usuario.id} foto={p.usuario.foto_url} tamanho="sm" />
                        <span className="min-w-0 flex-1 truncate text-sm text-conteudo">
                          {p.usuario.nome} <span className="text-conteudo-fraco">@{p.usuario.apelido}</span>
                        </span>
                        <span className="text-xs text-conteudo-fraco">{data(p.desde)}</span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </Cartao>

            <Cartao
              titulo="Quem mais trouxe gente"
              acao={
                <label className="flex items-center gap-2 text-xs text-conteudo-sutil">
                  <input
                    type="checkbox"
                    checked={dados.no_ranking}
                    disabled={aparecer.isPending}
                    onChange={(e) => aparecer.mutate(e.target.checked)}
                    className="accent-[var(--gefi-marca)]"
                  />
                  Aparecer no ranking
                </label>
              }
            >
              <div>
                {ranking.data && ranking.data.itens.length > 0 ? (
                  <ol className="flex flex-col gap-2.5">
                    {ranking.data.itens.map((item) => (
                      <li
                        key={item.usuario.id}
                        className={["flex items-center gap-3 rounded-lg px-2 py-1", item.sou_eu ? "bg-marca-fraca" : ""].join(" ")}
                      >
                        <span className="w-6 text-right text-sm font-semibold text-conteudo-sutil tabular-nums">
                          {item.posicao <= 3 ? ["🥇", "🥈", "🥉"][item.posicao - 1] : `${item.posicao}º`}
                        </span>
                        <Avatar nome={item.usuario.nome} sobrenome={item.usuario.ultimo_nome} semente={item.usuario.id} foto={item.usuario.foto_url} tamanho="sm" />
                        <span className="min-w-0 flex-1 truncate text-sm text-conteudo">
                          {item.usuario.nome} <span className="text-conteudo-fraco">@{item.usuario.apelido}</span>
                        </span>
                        <span className="text-sm text-conteudo-sutil tabular-nums">
                          {item.nivel?.icone} {item.trazidos}
                        </span>
                      </li>
                    ))}
                  </ol>
                ) : (
                  <p className="text-sm text-conteudo-sutil">
                    O ranking ainda está vazio. Só aparece quem marcar "Aparecer no ranking".
                  </p>
                )}
                {!dados.no_ranking && (
                  <p className="mt-3 text-xs text-conteudo-fraco">
                    Marcando, outras pessoas do Gefi veem o seu nome, apelido e quantas pessoas você trouxe.
                  </p>
                )}
              </div>
            </Cartao>
          </div>
        </>
      )}
    </div>
  );
}

function Numero({ rotulo, valor, destaque = false }: { rotulo: string; valor: number; destaque?: boolean }) {
  return (
    <div className="rounded-xl border border-borda bg-superficie p-5 shadow-cartao">
      <p className="text-xs font-medium tracking-wide text-conteudo-fraco uppercase">{rotulo}</p>
      <p className={["mt-1 text-3xl font-semibold tabular-nums", destaque ? "text-marca" : "text-conteudo"].join(" ")}>
        {valor}
      </p>
    </div>
  );
}
