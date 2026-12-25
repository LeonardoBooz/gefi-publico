/**
 * Quem está logado.
 *
 * A única fonte de verdade é o servidor: `GET /auth/eu`. O cookie de
 * sessão é `HttpOnly` e o JavaScript não consegue lê-lo, então não há como
 * (nem por que) deduzir o estado localmente. Um 401 aqui significa
 * exatamente uma coisa: não há sessão.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";

import { ErroDaApi, chamar } from "../api/cliente";
import type { LoginRequest, UsuarioRead } from "../api/tipos";
import { trancarCofre } from "../cofre/useCofre";

export const CHAVE_SESSAO = ["sessao"] as const;

export function useSessao() {
  const consulta = useQuery({
    queryKey: CHAVE_SESSAO,
    queryFn: () => chamar<UsuarioRead>("/auth/eu"),
    // 401 não é falha transitória: repetir não traz sessão de volta e
    // ainda consome o limite de requisições.
    retry: false,
    staleTime: 5 * 60 * 1000,
  });

  const expirada =
    consulta.error instanceof ErroDaApi && consulta.error.expirou;

  return {
    usuario: consulta.data ?? null,
    carregando: consulta.isPending,
    /** Erro que não é "não está logado" — rede fora, servidor de pé? */
    falhou: consulta.isError && !expirada,
    autenticado: Boolean(consulta.data),
  };
}

export function useEntrar() {
  const clienteQuery = useQueryClient();
  const navegar = useNavigate();

  return useMutation({
    mutationFn: (dados: LoginRequest) =>
      chamar<UsuarioRead>("/auth/login", { metodo: "POST", corpo: dados }),
    onSuccess: (usuario) => {
      // Semeia o cache com o usuário que o login já devolveu: evita um
      // GET /auth/eu redundante logo em seguida.
      clienteQuery.setQueryData(CHAVE_SESSAO, usuario);
      navegar("/painel", { replace: true });
    },
  });
}

export function useSair() {
  const clienteQuery = useQueryClient();
  const navegar = useNavigate();

  return useMutation({
    // Num exemplo, sair também o apaga na hora (em vez de esperar o prazo).
    mutationFn: () => {
      const usuario = clienteQuery.getQueryData<UsuarioRead>(CHAVE_SESSAO);
      return usuario?.exemplo_expira_em
        ? chamar<void>("/exemplos/atual", { metodo: "DELETE" })
        : chamar<void>("/auth/logout", { metodo: "POST" });
    },
    // `onSettled` e não `onSuccess`: mesmo que a chamada falhe, o usuário
    // pediu para sair. Limpar o cache local é o mínimo — e o servidor
    // revoga a sessão de verdade quando a requisição chega.
    onSettled: () => {
      trancarCofre();
      clienteQuery.clear();
      navegar("/entrar", { replace: true });
    },
  });
}

/** Mensagem legível de um erro da API, para exibir no formulário. */
export function mensagemDoErro(erro: unknown): string {
  if (erro instanceof ErroDaApi) return erro.detalhe;
  return "Não foi possível completar a ação. Tente novamente.";
}
