import type { ButtonHTMLAttributes, ReactNode } from "react";

type Variante = "primario" | "secundario" | "discreto" | "perigo";
type Tamanho = "md" | "sm";

type Props = ButtonHTMLAttributes<HTMLButtonElement> & {
  variante?: Variante;
  tamanho?: Tamanho;
  /** Bloqueia o botão e troca o rótulo por um indicador de progresso. */
  carregando?: boolean;
  larguraTotal?: boolean;
  icone?: ReactNode;
};

const VARIANTES: Record<Variante, string> = {
  primario:
    "bg-marca text-marca-conteudo hover:bg-marca-forte border-transparent",
  secundario:
    "bg-superficie text-conteudo border-borda-forte hover:bg-superficie-sutil",
  discreto:
    "bg-transparent text-conteudo-sutil border-transparent hover:bg-fundo-sutil hover:text-conteudo",
  perigo: "bg-perigo text-white hover:brightness-95 border-transparent",
};

const TAMANHOS: Record<Tamanho, string> = {
  md: "h-10 px-4 text-sm gap-2",
  sm: "h-8 px-3 text-sm gap-1.5",
};

export function Botao({
  variante = "primario",
  tamanho = "md",
  carregando = false,
  larguraTotal = false,
  icone,
  children,
  className = "",
  disabled,
  ...resto
}: Props) {
  return (
    <button
      // `type` explícito: o padrão do HTML é "submit", e um botão de ação
      // qualquer dentro de um formulário acabaria enviando o formulário.
      type="button"
      disabled={disabled || carregando}
      // aria-busy avisa o leitor de tela que a ação está em andamento; o
      // spinner sozinho é informação apenas visual.
      aria-busy={carregando || undefined}
      className={[
        "inline-flex items-center justify-center rounded-md border font-medium",
        // Afunda um pouco ao clicar: o toque tem resposta física.
        "transition-[color,background-color,border-color,transform,box-shadow] duration-150",
        "enabled:active:scale-[0.97]",
        "disabled:opacity-55 disabled:cursor-not-allowed",
        VARIANTES[variante],
        TAMANHOS[tamanho],
        larguraTotal ? "w-full" : "",
        className,
      ].join(" ")}
      {...resto}
    >
      {carregando ? <Girando /> : icone}
      {children}
    </button>
  );
}

function Girando() {
  return (
    <svg
      viewBox="0 0 24 24"
      width="1em"
      height="1em"
      aria-hidden="true"
      className="animate-spin"
    >
      <circle
        cx="12"
        cy="12"
        r="9"
        fill="none"
        stroke="currentColor"
        strokeWidth="3"
        opacity="0.25"
      />
      <path
        d="M21 12a9 9 0 0 0-9-9"
        fill="none"
        stroke="currentColor"
        strokeWidth="3"
        strokeLinecap="round"
      />
    </svg>
  );
}
