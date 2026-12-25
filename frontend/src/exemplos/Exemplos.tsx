import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";

import { chamar } from "../api/cliente";
import type { ExemploAberto, ExemploRead } from "../api/tipos";
import { CHAVE_SESSAO, mensagemDoErro, useSessao } from "../autenticacao/useSessao";
import { Alerta } from "../ui/Alerta";
import { IconeCarteira, IconeContas, IconeDecisoes, IconeMembros, IconeProjetos } from "../ui/Icones";

/**
 * "Experimente sem criar conta": cada cartão monta, no servidor, um Gefi
 * de mentira só para quem clicou (ver src/exemplos no backend) e já entra
 * nele. Dá para mexer em tudo; nada sai dali e tudo some no prazo.
 */

const ICONES: Record<string, typeof IconeCarteira> = {
  sozinho: IconeCarteira,
  casal: IconeContas,
  departamento: IconeProjetos,
  republica: IconeMembros,
  grupo: IconeDecisoes,
};

export function useEntrarNoExemplo() {
  const clienteQuery = useQueryClient();
  const navegar = useNavigate();
  return useMutation({
    mutationFn: (modelo: string) =>
      chamar<ExemploAberto>(`/exemplos/${modelo}`, { metodo: "POST" }),
    onSuccess: ({ usuario, destino }) => {
      // Outra pessoa entrou neste navegador: nada do cache anterior serve.
      clienteQuery.clear();
      clienteQuery.setQueryData(CHAVE_SESSAO, usuario);
      navegar(destino);
    },
  });
}

export function Exemplos() {
  const { usuario } = useSessao();
  const entrar = useEntrarNoExemplo();
  const exemplos = useQuery({
    queryKey: ["exemplos"],
    queryFn: () => chamar<ExemploRead[]>("/exemplos"),
    staleTime: Infinity,
  });

  const abrir = (modelo: string) => {
    const deVerdade = usuario && !usuario.exemplo_expira_em;
    if (
      deVerdade &&
      !window.confirm("Abrir um exemplo encerra a sua sessão neste navegador. Continuar?")
    ) {
      return;
    }
    entrar.mutate(modelo);
  };

  if (!exemplos.data) return null;

  return (
    <section id="exemplos" aria-labelledby="titulo-exemplos" className="flex scroll-mt-6 flex-col gap-6">
      <div>
        <h2 id="titulo-exemplos" className="text-2xl font-semibold tracking-tight">
          Experimente sem criar conta
        </h2>
        <p className="mt-1.5 max-w-2xl text-sm text-conteudo-sutil">
          Escolha um jeito de usar e entre num Gefi já preenchido, como se fosse seu. Lance,
          reserve, vote, converse com o Gefi: pode mexer à vontade. Nada é de verdade e tudo é
          apagado quando você sai.
        </p>
      </div>
      {entrar.isError && <Alerta tom="erro">{mensagemDoErro(entrar.error)}</Alerta>}
      <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {exemplos.data.map((e) => {
          const Icone = ICONES[e.id] ?? IconeContas;
          const abrindo = entrar.isPending && entrar.variables === e.id;
          return (
            <li key={e.id}>
              <button
                type="button"
                onClick={() => abrir(e.id)}
                disabled={entrar.isPending}
                className="group flex h-full w-full flex-col rounded-xl border border-borda bg-superficie p-5 text-left shadow-cartao transition-colors hover:border-marca disabled:opacity-60"
              >
                <span className="flex size-10 items-center justify-center rounded-lg bg-marca-fraca text-marca">
                  <Icone />
                </span>
                <span className="mt-3 font-semibold text-conteudo">{e.titulo}</span>
                <span className="mt-1 flex-1 text-sm text-conteudo-sutil">{e.descricao}</span>
                <span className="mt-3 flex items-center justify-between text-xs">
                  <span className="text-conteudo-fraco">
                    {e.pessoas === 1 ? "Só você" : `${e.pessoas} pessoas`}
                  </span>
                  <span className="font-medium text-marca group-hover:underline">
                    {abrindo ? "Montando…" : "Abrir exemplo →"}
                  </span>
                </span>
              </button>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

/** Faixa no topo do app enquanto a pessoa está num exemplo. */
export function FaixaExemplo() {
  const { usuario } = useSessao();
  const clienteQuery = useQueryClient();
  const navegar = useNavigate();
  const sair = useMutation({
    mutationFn: () => chamar<void>("/exemplos/atual", { metodo: "DELETE" }),
    onSettled: () => {
      clienteQuery.clear();
      navegar("/", { replace: true });
    },
  });
  const criarConta = useMutation({
    mutationFn: () => chamar<void>("/exemplos/atual", { metodo: "DELETE" }),
    onSettled: () => {
      clienteQuery.clear();
      navegar("/cadastrar");
    },
  });

  if (!usuario?.exemplo_expira_em) return null;
  const minutos = Math.max(
    0,
    Math.round((new Date(usuario.exemplo_expira_em).getTime() - Date.now()) / 60000),
  );

  return (
    <div className="sticky top-0 z-20 flex flex-wrap items-center justify-between gap-x-4 gap-y-2 border-b border-marca/30 bg-marca-fraca px-4 py-2 text-sm sm:px-6 lg:px-8">
      <p className="text-conteudo">
        <strong className="font-medium">Você está num exemplo.</strong>{" "}
        <span className="text-conteudo-sutil">
          Mexa à vontade: as pessoas são fictícias e tudo é apagado
          {minutos > 0 ? ` em ${minutos} min` : " em instantes"} ou quando você sair.
        </span>
      </p>
      <div className="flex shrink-0 gap-2">
        <button
          type="button"
          onClick={() => criarConta.mutate()}
          className="rounded-md bg-marca px-3 py-1 text-xs font-medium text-marca-conteudo hover:bg-marca-forte"
        >
          Criar minha conta
        </button>
        <button
          type="button"
          onClick={() => sair.mutate()}
          className="rounded-md border border-borda-forte px-3 py-1 text-xs text-conteudo hover:bg-superficie"
        >
          Sair do exemplo
        </button>
      </div>
    </div>
  );
}
