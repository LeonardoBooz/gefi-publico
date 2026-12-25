import { useEffect, useRef } from "react";
import type { ReactNode } from "react";

import { Botao } from "./Botao";

/**
 * Confirmação para ações que não têm volta.
 *
 * Usa o `<dialog>` nativo em vez de uma `div` posicionada: o navegador já
 * entrega prender o foco dentro da caixa, fechar no Esc, e marcar o resto
 * da página como inerte. Reimplementar isso à mão quase sempre sai pior —
 * é onde as caixas de diálogo caseiras costumam deixar o teclado preso ou
 * o leitor de tela lendo o que está atrás.
 */
export function Confirmar({
  aberto,
  titulo,
  confirmar = "Confirmar",
  destrutivo = false,
  carregando = false,
  podeConfirmar = true,
  aoConfirmar,
  aoCancelar,
  children,
}: {
  aberto: boolean;
  titulo: string;
  confirmar?: string;
  destrutivo?: boolean;
  carregando?: boolean;
  /** Falso bloqueia o botão — para confirmações que exigem algo digitado. */
  podeConfirmar?: boolean;
  aoConfirmar: () => void;
  aoCancelar: () => void;
  children?: ReactNode;
}) {
  const caixa = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const dialogo = caixa.current;
    if (!dialogo) return;

    if (aberto && !dialogo.open) dialogo.showModal();
    if (!aberto && dialogo.open) dialogo.close();
  }, [aberto]);

  return (
    <dialog
      ref={caixa}
      // O Esc fecha sozinho, mas o React precisa saber para não reabrir.
      onCancel={(evento) => {
        evento.preventDefault();
        aoCancelar();
      }}
      // Clique no fundo cancela. O alvo é o próprio <dialog> só quando o
      // clique caiu fora do conteúdo.
      onClick={(evento) => {
        if (evento.target === caixa.current) aoCancelar();
      }}
      className={[
        "m-auto w-[min(26rem,calc(100vw-2rem))] rounded-xl border border-borda",
        "bg-superficie p-5 text-conteudo shadow-flutuante",
        "backdrop:bg-black/50",
      ].join(" ")}
    >
      <h2 className="text-base font-semibold text-conteudo">{titulo}</h2>
      {children && (
        <div className="mt-2 text-sm text-conteudo-sutil">{children}</div>
      )}

      <div className="mt-5 flex justify-end gap-2">
        <Botao variante="secundario" onClick={aoCancelar}>
          Cancelar
        </Botao>
        <Botao
          variante={destrutivo ? "perigo" : "primario"}
          carregando={carregando}
          disabled={!podeConfirmar}
          onClick={aoConfirmar}
          // O foco começa no botão seguro, não no destrutivo: um Enter
          // desatento não deve apagar nada.
          autoFocus={!destrutivo}
        >
          {confirmar}
        </Botao>
      </div>
    </dialog>
  );
}
