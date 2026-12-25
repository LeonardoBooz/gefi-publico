import type { ReactNode } from "react";

import { Mascote } from "./Marca";

/**
 * Superfície de conteúdo: cantos arredondados, borda discreta, sombra
 * moderada. Nada de card flutuante nem sombra exagerada — o painel deve
 * parecer organizado, não empilhado.
 */
export function Cartao({
  titulo,
  acao,
  children,
  className = "",
  tutorial,
}: {
  /** Âncora para os tutoriais apontarem este cartão (`data-tutorial`). */
  tutorial?: string;
  titulo?: ReactNode;
  /** Canto superior direito: "Ver todas", filtro, botão pequeno. */
  acao?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section
      data-tutorial={tutorial}
      className={[
        "rounded-xl border border-borda bg-superficie shadow-cartao",
        className,
      ].join(" ")}
    >
      {(titulo || acao) && (
        <header className="flex items-center justify-between gap-3 px-5 pt-4 pb-3">
          {typeof titulo === "string" ? (
            <h2 className="text-base font-semibold text-conteudo">{titulo}</h2>
          ) : (
            titulo
          )}
          {acao}
        </header>
      )}
      <div className={titulo || acao ? "px-5 pb-5" : "p-5"}>{children}</div>
    </section>
  );
}

/**
 * Estado vazio. Existe como componente próprio porque lista vazia sem
 * explicação é o ponto em que o usuário acha que o sistema quebrou.
 */
export function Vazio({
  titulo,
  children,
  acao,
}: {
  titulo: string;
  children?: ReactNode;
  acao?: ReactNode;
}) {
  return (
    <div className="entrar flex flex-col items-center gap-2 px-4 py-10 text-center">
      {/* O Gefi pensativo: lista vazia é começo, não erro. */}
      <Mascote pose="reflexivo" exibido={72} className="flutuar-leve mb-1 size-18 opacity-95" />
      <p className="text-sm font-medium text-conteudo">{titulo}</p>
      {children && (
        <p className="max-w-sm text-sm text-conteudo-sutil">{children}</p>
      )}
      {acao && <div className="mt-2">{acao}</div>}
    </div>
  );
}
