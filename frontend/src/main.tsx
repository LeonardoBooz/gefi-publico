import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";

import { ErroDaApi } from "./api/cliente";
import { App } from "./App";
import { aplicarTema, temaInicial } from "./tema";
import "./estilos.css";

// Antes da primeira renderização, senão a página pisca no tema errado.
aplicarTema(temaInicial());
// Liga o estado inicial "escondido" das entradas ao rolar (ver <Revelar>):
// sem JavaScript, nada fica invisível.
document.documentElement.classList.add("js-movimento");

const cliente = new QueryClient({
  defaultOptions: {
    queries: {
      retry: (tentativas, erro) => {
        // Estes não melhoram com insistência: 401 é sessão encerrada, 403
        // é permissão, 404 é inexistente, 429 é justamente "pare de
        // tentar" — repetir ainda consome o limite de requisições.
        if (erro instanceof ErroDaApi) {
          if ([401, 403, 404, 422, 429].includes(erro.status)) return false;
        }
        return tentativas < 2;
      },
      staleTime: 30_000,
      refetchOnWindowFocus: false,
    },
  },
});

const raiz = document.getElementById("root");
if (!raiz) {
  throw new Error("Elemento #root não encontrado em index.html");
}

createRoot(raiz).render(
  <StrictMode>
    <QueryClientProvider client={cliente}>
      <BrowserRouter>
        <App />
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
);
