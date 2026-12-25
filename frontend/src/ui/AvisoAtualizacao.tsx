import { useRegisterSW } from "virtual:pwa-register/react";

import { Botao } from "./Botao";

/** De quanto em quanto tempo um app aberto procura versão nova. */
const INTERVALO_VERIFICACAO = 60 * 60 * 1000;

/**
 * Registra o service worker e avisa quando há versão nova do Gefi.
 *
 * Sem isto, quem deixa o app instalado aberto continuaria na versão
 * antiga depois de um deploy. A troca espera o clique de propósito:
 * recarregar sozinho no meio de um lançamento perderia o que foi digitado.
 */
export function AvisoAtualizacao() {
  const {
    needRefresh: [temVersaoNova, setTemVersaoNova],
    updateServiceWorker,
  } = useRegisterSW({
    onRegisteredSW(_url, registro) {
      // O navegador só confere sozinho ao navegar; app instalado pode
      // ficar dias aberto sem isso acontecer.
      if (registro) {
        setInterval(() => void registro.update(), INTERVALO_VERIFICACAO);
      }
    },
  });

  if (!temVersaoNova) return null;

  return (
    <div
      role="status"
      className={[
        "fixed inset-x-4 bottom-4 z-50 mx-auto flex max-w-md items-center gap-3",
        "rounded-xl border border-borda bg-superficie p-3 pl-4 shadow-flutuante",
      ].join(" ")}
    >
      <p className="min-w-0 flex-1 text-sm text-conteudo">
        Há uma versão nova do Gefi.
      </p>
      <Botao tamanho="sm" variante="discreto" onClick={() => setTemVersaoNova(false)}>
        Depois
      </Botao>
      <Botao tamanho="sm" onClick={() => void updateServiceWorker(true)}>
        Atualizar
      </Botao>
    </div>
  );
}
