import { useQueries, useQuery } from "@tanstack/react-query";

import { chamar } from "../api/cliente";
import type { ContaRead } from "../api/tipos";

export const CHAVE_CONTAS = ["contas"] as const;

/**
 * A "Minhas finanças" de quem está logado.
 *
 * Fica sob CHAVE_CONTAS de propósito: invalidar as contas (depois de um
 * lançamento, por exemplo) atualiza o saldo dela junto.
 */
export function useContaPessoal() {
  return useQuery({
    queryKey: [...CHAVE_CONTAS, "pessoal"],
    queryFn: () => chamar<ContaRead>("/contas/pessoal"),
    staleTime: 60_000,
  });
}

export function useContas() {
  return useQuery({
    queryKey: CHAVE_CONTAS,
    queryFn: () => chamar<ContaRead[]>("/contas/"),
  });
}

/**
 * Junta, de todas as contas do usuário, um recurso que a API só expõe por
 * conta (`/contas/{id}/projetos`, `/contas/{id}/decisoes`).
 *
 * São N+1 requisições, e isso é deliberado: um usuário tem um punhado de
 * contas, não centenas, e a alternativa seria obrigar a escolher uma conta
 * antes de ver qualquer coisa — pior de usar para resolver um problema que
 * ainda não existe. Se o número de contas crescer a ponto de incomodar, o
 * conserto é do lado da API: um endpoint que já devolva o agregado.
 */
export function useDeTodasAsContas<T>(
  recurso: string,
  chave: string,
): {
  itens: { conta: ContaRead; item: T }[];
  carregando: boolean;
  erro: unknown;
} {
  const contas = useContas();

  const consultas = useQueries({
    queries: (contas.data ?? []).map((conta) => ({
      queryKey: [chave, conta.id],
      queryFn: () => chamar<T[]>(`/contas/${conta.id}/${recurso}`),
    })),
  });

  const itens = consultas.flatMap((consulta, indice) => {
    const conta = contas.data?.[indice];
    if (!conta || !consulta.data) return [];
    return consulta.data.map((item) => ({ conta, item }));
  });

  return {
    itens,
    carregando: contas.isPending || consultas.some((c) => c.isPending),
    erro: contas.error ?? consultas.find((c) => c.error)?.error ?? null,
  };
}
