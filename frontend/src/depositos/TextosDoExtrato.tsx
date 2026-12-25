import { type KeyboardEvent, useState } from "react";

import { IconeFechar } from "../ui/Icones";

const MAXIMO = 10;

/**
 * Os textos que reconhecem as movimentações de um depósito no extrato.
 *
 * Cada banco escreve de um jeito ("APLICACAO RDC", "RESGATE RDC", "APL.
 * AUTOMATICA"), então são vários. Enter, vírgula ou sair do campo
 * transformam o que foi digitado num texto da lista.
 */
export function TextosDoExtrato({
  textos,
  aoMudar,
  autoFocus,
}: {
  textos: string[];
  aoMudar: (textos: string[]) => void;
  autoFocus?: boolean;
}) {
  const [digitado, setDigitado] = useState("");
  const [erro, setErro] = useState("");

  const confirmar = () => {
    const texto = digitado.replace(/,/g, " ").split(/\s+/).join(" ").trim();
    if (!texto) return;
    if (texto.length < 3) {
      setErro("Use pelo menos 3 letras: texto curto reconheceria qualquer coisa.");
      return;
    }
    if (textos.some((t) => t.toLowerCase() === texto.toLowerCase())) {
      setDigitado("");
      return;
    }
    if (textos.length >= MAXIMO) {
      setErro(`No máximo ${MAXIMO} textos.`);
      return;
    }
    aoMudar([...textos, texto]);
    setDigitado("");
    setErro("");
  };

  const tecla = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Enter" || e.key === ",") {
      e.preventDefault();
      confirmar();
    } else if (e.key === "Backspace" && !digitado && textos.length) {
      aoMudar(textos.slice(0, -1));
    }
  };

  return (
    <div className="flex flex-col gap-1.5">
      <span className="text-sm font-medium text-conteudo">Textos no extrato</span>
      <div className="flex min-h-10 flex-wrap items-center gap-1.5 rounded-lg border border-borda bg-superficie px-2 py-1.5 focus-within:border-marca">
        {textos.map((t) => (
          <span key={t} className="inline-flex items-center gap-1 rounded-md bg-marca-fraca py-0.5 pr-1 pl-2 text-xs font-medium text-marca">
            {t}
            <button
              type="button"
              onClick={() => aoMudar(textos.filter((x) => x !== t))}
              aria-label={`Tirar ${t}`}
              className="grid size-4 place-items-center rounded hover:bg-marca/15"
            >
              <IconeFechar width="0.7rem" height="0.7rem" />
            </button>
          </span>
        ))}
        <input
          value={digitado}
          onChange={(e) => {
            setDigitado(e.target.value);
            setErro("");
          }}
          onKeyDown={tecla}
          onBlur={confirmar}
          maxLength={60}
          autoFocus={autoFocus}
          placeholder={textos.length ? "outro texto…" : "ex.: COTA CAPITAL, APLICACAO RDC, RESGATE RDC"}
          aria-label="Novo texto do extrato"
          className="min-w-40 flex-1 bg-transparent px-1 py-0.5 text-sm text-conteudo placeholder:text-conteudo-fraco focus:outline-none"
        />
      </div>
      {erro ? (
        <span className="text-xs text-perigo">{erro}</span>
      ) : (
        <span className="text-xs text-conteudo-fraco">
          Lançamento importado com um destes textos vira movimento do depósito: saída da conta é aporte (dinheiro indo
          para ele), entrada é resgate. Enter ou vírgula para adicionar.
        </span>
      )}
    </div>
  );
}
