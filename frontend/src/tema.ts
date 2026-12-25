/**
 * Modo claro e escuro.
 *
 * O tema fica em `data-tema` no <html>, que é onde os tokens de
 * `estilos.css` são redefinidos. Aqui só se decide qual valor pôr lá.
 *
 * `localStorage` é o lugar certo para isto — e um dos poucos: é
 * preferência por dispositivo, não dado de sessão, não precisa chegar ao
 * servidor e perder não tem consequência. Sessão continua no cookie
 * `HttpOnly`, fora do alcance do JavaScript.
 */

import { useEffect, useState } from "react";

export type Tema = "claro" | "escuro";

const CHAVE = "gefi.tema";

function preferenciaDoSistema(): Tema {
  return window.matchMedia?.("(prefers-color-scheme: dark)").matches
    ? "escuro"
    : "claro";
}

export function temaInicial(): Tema {
  try {
    const salvo = localStorage.getItem(CHAVE);
    if (salvo === "claro" || salvo === "escuro") return salvo;
  } catch {
    // Modo privado pode recusar a leitura. Cai na preferência do sistema.
  }
  return preferenciaDoSistema();
}

/** Aplica sem passar pelo React: usado antes da primeira renderização. */
export function aplicarTema(tema: Tema): void {
  document.documentElement.dataset.tema = tema;
}

export function useTema() {
  const [tema, definir] = useState<Tema>(temaInicial);

  useEffect(() => {
    aplicarTema(tema);
    try {
      localStorage.setItem(CHAVE, tema);
    } catch {
      // Sem persistência, o tema vale enquanto a aba viver.
    }
  }, [tema]);

  return {
    tema,
    alternar: () => definir((atual) => (atual === "claro" ? "escuro" : "claro")),
  };
}
