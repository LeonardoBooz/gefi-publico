import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";

import { chamar } from "../api/cliente";
import type { GoogleLoginRequest, UsuarioRead } from "../api/tipos";
import { conviteGuardado, esquecerConvite } from "../convites/conviteGuardado";
import { Alerta } from "../ui/Alerta";
import { CHAVE_SESSAO, mensagemDoErro } from "./useSessao";

/**
 * "Continuar com o Google", pelo Google Identity Services.
 *
 * O botão é o do próprio Google, e não um nosso imitando: é o que as
 * diretrizes de marca deles exigem, e o que a pessoa reconhece como
 * confiável na hora de entregar a conta.
 *
 * O Google devolve um ID Token, que vai para `POST /auth/google` e morre lá:
 * o servidor confere assinatura e audiência e abre a NOSSA sessão, no mesmo
 * cookie HttpOnly do login por senha. O token nunca é guardado aqui.
 *
 * Sem GOOGLE_CLIENT_ID configurado no servidor, o componente não renderiza
 * nada — melhor do que um botão que falha no clique.
 */

const SCRIPT_GSI = "https://accounts.google.com/gsi/client";

type RespostaGoogle = { credential: string };

declare global {
  interface Window {
    google?: {
      accounts: {
        id: {
          initialize(opcoes: {
            client_id: string;
            callback: (resposta: RespostaGoogle) => void;
            ux_mode?: "popup" | "redirect";
            context?: "signin" | "signup" | "use";
          }): void;
          renderButton(
            elemento: HTMLElement,
            opcoes: Record<string, string | number>,
          ): void;
        };
      };
    };
  }
}

let carregando: Promise<void> | null = null;

/** Carrega o script do Google uma vez só, por mais telas que o usem. */
function carregarGsi(): Promise<void> {
  if (window.google?.accounts) return Promise.resolve();
  carregando ??= new Promise((resolver, rejeitar) => {
    const script = document.createElement("script");
    script.src = SCRIPT_GSI;
    script.async = true;
    script.onload = () => resolver();
    script.onerror = () => {
      carregando = null;
      rejeitar(new Error("Não foi possível carregar o login do Google"));
    };
    document.head.appendChild(script);
  });
  return carregando;
}

export function BotaoGoogle({ contexto }: { contexto: "signin" | "signup" }) {
  const alvo = useRef<HTMLDivElement>(null);
  const [falhaScript, setFalhaScript] = useState(false);
  const clienteQuery = useQueryClient();
  const navegar = useNavigate();

  const config = useQuery({
    queryKey: ["google-config"],
    queryFn: () =>
      chamar<{ client_id: string | null }>("/auth/google/config"),
    staleTime: Infinity,
    retry: false,
  });
  const clientId = config.data?.client_id;

  const entrar = useMutation({
    mutationFn: (corpo: GoogleLoginRequest) =>
      chamar<UsuarioRead>("/auth/google", { metodo: "POST", corpo }),
    onSuccess: (usuario) => {
      esquecerConvite();
      clienteQuery.setQueryData(CHAVE_SESSAO, usuario);
      navegar("/painel", { replace: true });
    },
  });

  // O callback do Google é registrado uma vez; a ref mantém a mutação atual
  // sem reinicializar o botão a cada renderização.
  const enviar = useRef(entrar.mutate);
  enviar.current = entrar.mutate;

  useEffect(() => {
    if (!clientId || !alvo.current) return;
    let cancelado = false;

    carregarGsi()
      .then(() => {
        if (cancelado || !alvo.current || !window.google) return;
        window.google.accounts.id.initialize({
          client_id: clientId,
          callback: (resposta) => enviar.current({ credential: resposta.credential, convite: conviteGuardado() }),
          ux_mode: "popup",
          context: contexto,
        });
        const escuro = document.documentElement.dataset.tema === "escuro";
        window.google.accounts.id.renderButton(alvo.current, {
          type: "standard",
          theme: escuro ? "filled_black" : "outline",
          size: "large",
          text: contexto === "signup" ? "signup_with" : "continue_with",
          shape: "rectangular",
          locale: "pt-BR",
          width: Math.min(alvo.current.clientWidth || 320, 400),
        });
      })
      .catch(() => !cancelado && setFalhaScript(true));

    return () => {
      cancelado = true;
    };
  }, [clientId, contexto]);

  if (!clientId) return null;

  return (
    <div className="flex flex-col gap-3">
      <div className="flex items-center gap-3 text-xs text-conteudo-fraco">
        <span className="h-px flex-1 bg-borda" />
        ou
        <span className="h-px flex-1 bg-borda" />
      </div>

      {entrar.isError && (
        <Alerta tom="erro">{mensagemDoErro(entrar.error)}</Alerta>
      )}
      {falhaScript && (
        <Alerta tom="atencao">
          O login do Google não carregou. Um bloqueador de anúncios pode estar
          impedindo; o e-mail e a senha continuam funcionando.
        </Alerta>
      )}

      {/* Altura reservada: sem ela o formulário pula quando o botão chega. */}
      <div ref={alvo} className="flex min-h-11 justify-center" aria-busy={entrar.isPending} />
    </div>
  );
}
