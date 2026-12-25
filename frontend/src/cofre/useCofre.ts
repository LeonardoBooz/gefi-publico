import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useSyncExternalStore } from "react";

import { chamar, ErroDaApi } from "../api/cliente";
import type { ChaveRead } from "../api/tipos";
import {
  codigoDeRecuperacao,
  destrancar,
  gerarPar,
  normalizarCodigo,
  trancar,
} from "./cripto";

/**
 * A privada destravada vive só aqui, na memória da aba: nada de
 * localStorage, cookie ou servidor. Recarregar a página ou sair tranca.
 */
let privada: CryptoKey | null = null;
const ouvintes = new Set<() => void>();

function definir(chave: CryptoKey | null) {
  privada = chave;
  ouvintes.forEach((ouvir) => ouvir());
}

export function trancarCofre() {
  definir(null);
}

function assinar(ouvir: () => void) {
  ouvintes.add(ouvir);
  return () => ouvintes.delete(ouvir);
}

export const CHAVE_COFRE = ["cofre", "chave"];

export type EstadoCofre = "carregando" | "sem-cofre" | "trancado" | "aberto";

export function useCofre() {
  const clienteQuery = useQueryClient();
  const aberta = useSyncExternalStore(assinar, () => privada);
  const minha = useQuery({
    queryKey: CHAVE_COFRE,
    queryFn: async () => {
      try {
        return await chamar<ChaveRead>("/cofre/chave");
      } catch (erro) {
        if (erro instanceof ErroDaApi && erro.status === 404) return null;
        throw erro;
      }
    },
    staleTime: Infinity,
  });

  const estado: EstadoCofre = aberta
    ? "aberto"
    : minha.isPending
      ? "carregando"
      : minha.data
        ? "trancado"
        : "sem-cofre";

  async function gravar(metodo: "POST" | "PUT", frase: string) {
    const { privada: nova, publica } = await gerarPar();
    const codigo = codigoDeRecuperacao();
    const corpo = { publica, frase: await trancar(nova, frase), recuperacao: await trancar(nova, codigo) };
    const salva = await chamar<ChaveRead>("/cofre/chave", { metodo, corpo });
    clienteQuery.setQueryData(CHAVE_COFRE, salva);
    definir(nova);
    // Anexos voltam a perguntar quem tem a chave de quê.
    clienteQuery.invalidateQueries({ queryKey: ["anexos"] });
    return codigo;
  }

  return {
    estado,
    privada: aberta,
    /** Primeiro uso: gera o par e devolve o código de recuperação para guardar. */
    criar: (frase: string) => gravar("POST", frase),
    /** Perdeu frase e código: chaves novas. Devolve o código novo. */
    redefinir: (frase: string) => gravar("PUT", frase),
    async destravar(frase: string) {
      definir(await destrancar(minha.data!.frase, frase));
      clienteQuery.invalidateQueries({ queryKey: ["anexos"] });
    },
    /** Esqueceu a frase: abre pelo código e já tranca com a frase nova. */
    async recuperar(codigo: string, novaFrase: string) {
      const chave = await destrancar(minha.data!.recuperacao, normalizarCodigo(codigo));
      const salva = await chamar<ChaveRead>("/cofre/chave/frase", {
        metodo: "PUT",
        corpo: { frase: await trancar(chave, novaFrase) },
      });
      clienteQuery.setQueryData(CHAVE_COFRE, salva);
      definir(chave);
      clienteQuery.invalidateQueries({ queryKey: ["anexos"] });
    },
    async trocarFrase(novaFrase: string) {
      const salva = await chamar<ChaveRead>("/cofre/chave/frase", {
        metodo: "PUT",
        corpo: { frase: await trancar(aberta!, novaFrase) },
      });
      clienteQuery.setQueryData(CHAVE_COFRE, salva);
    },
    trancar: trancarCofre,
  };
}
