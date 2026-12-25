import { useId, useState } from "react";
import type { InputHTMLAttributes, ReactNode } from "react";

import { IconeOlho, IconeOlhoFechado } from "./Icones";

type Props = Omit<InputHTMLAttributes<HTMLInputElement>, "id"> & {
  rotulo: string;
  /** Texto de apoio permanente, abaixo do campo. */
  ajuda?: ReactNode;
  /** Mensagem de erro. Presente, ela substitui a ajuda e marca o campo. */
  erro?: string;
};

export function Campo({
  rotulo,
  ajuda,
  erro,
  type = "text",
  className = "",
  ...resto
}: Props) {
  const id = useId();
  const idApoio = `${id}-apoio`;
  const [revelada, setRevelada] = useState(false);

  const ehSenha = type === "password";
  const tipoEfetivo = ehSenha && revelada ? "text" : type;

  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className="text-sm font-medium text-conteudo">
        {rotulo}
      </label>

      <div className="relative">
        <input
          id={id}
          type={tipoEfetivo}
          // O leitor de tela precisa saber que há erro e qual é: a borda
          // vermelha sozinha é informação só para quem enxerga.
          aria-invalid={erro ? true : undefined}
          aria-describedby={erro || ajuda ? idApoio : undefined}
          className={[
            "h-10 w-full rounded-md border bg-superficie px-3 text-sm",
            "text-conteudo placeholder:text-conteudo-fraco",
            "transition-colors duration-150",
            "disabled:opacity-55 disabled:cursor-not-allowed",
            ehSenha ? "pr-10" : "",
            erro
              ? "border-perigo"
              : "border-borda-forte hover:border-conteudo-fraco",
            className,
          ].join(" ")}
          {...resto}
        />

        {ehSenha && (
          <button
            type="button"
            onClick={() => setRevelada((v) => !v)}
            // O estado precisa estar no rótulo, não só no desenho do ícone.
            aria-label={revelada ? "Ocultar senha" : "Mostrar senha"}
            className="absolute right-2 top-1/2 -translate-y-1/2 rounded p-1 text-conteudo-fraco hover:text-conteudo"
          >
            {revelada ? <IconeOlhoFechado /> : <IconeOlho />}
          </button>
        )}
      </div>

      {(erro || ajuda) && (
        <p
          id={idApoio}
          className={`text-xs ${erro ? "text-perigo" : "text-conteudo-sutil"}`}
        >
          {erro ?? ajuda}
        </p>
      )}
    </div>
  );
}
