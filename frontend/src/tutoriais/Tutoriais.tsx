import { useState } from "react";
import { Link } from "react-router-dom";

import { Mascote } from "../ui/Marca";
import { atraso } from "../ui/Movimento";
import { buscar } from "./conteudo";
import { tutoriaisVistos, useTutorial } from "./Guia";

/**
 * Aba Tutoriais: consultar de novo ou procurar um assunto específico.
 *
 * Funciona só por texto: cada tutorial abre como leitura, passo a passo,
 * com as falas do Gefi. O tour guiado pela tela usa o mesmo roteiro.
 */
export function Tutoriais() {
  const [consulta, setConsulta] = useState("");
  const [aberto, setAberto] = useState<string | null>(null);
  const lista = buscar(consulta);
  const { iniciar } = useTutorial();
  const vistos = tutoriaisVistos();

  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-6">
      <header className="flex items-center gap-4">
        <Mascote pose="apresentando" exibido={72} className="flutuar-leve size-18 shrink-0" />
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-conteudo">Tutoriais</h1>
          <p className="mt-1 text-sm text-conteudo-sutil">O essencial do Gefi, para ler quando quiser.</p>
        </div>
      </header>

      <label className="flex flex-col gap-1.5">
        <span className="sr-only">Procurar nos tutoriais</span>
        <input
          type="search"
          value={consulta}
          onChange={(e) => setConsulta(e.target.value)}
          placeholder="Procurar: extrato, categoria, convite…"
          className="h-11 rounded-lg border border-borda-forte bg-superficie px-4 text-sm text-conteudo placeholder:text-conteudo-fraco"
        />
      </label>

      {lista.length === 0 && (
        <p className="py-8 text-center text-sm text-conteudo-sutil">
          Nada encontrado para “{consulta}”. Tente outra palavra ou pergunte ao Gefi.
        </p>
      )}

      <ul className="flex flex-col gap-3">
        {lista.map((t, i) => {
          const expandido = aberto === t.id;
          return (
            <li key={t.id} style={atraso(i * 60)} className="entrar rounded-xl border border-borda bg-superficie shadow-cartao">
              <button
                type="button"
                aria-expanded={expandido}
                onClick={() => setAberto(expandido ? null : t.id)}
                className="flex w-full items-start justify-between gap-3 p-5 text-left"
              >
                <span>
                  <span className="text-xs font-semibold uppercase tracking-wide text-folha">{t.tema}</span>
                  <span className="mt-1 block font-semibold text-conteudo">{t.titulo}</span>
                  <span className="mt-1 block text-sm text-conteudo-sutil">{t.resumo}</span>
                </span>
                <span className="flex shrink-0 flex-col items-end gap-1 text-xs text-conteudo-fraco">
                  {t.passos.length} passos
                  {vistos.includes(t.id) && <span className="rounded-full bg-sucesso-fraco px-2 py-0.5 font-medium text-sucesso">visto</span>}
                </span>
              </button>
              {expandido && (
                <div className="surgir border-t border-borda px-5 py-4">
                  <ol className="flex flex-col gap-4">
                    {t.passos.map((p, k) => (
                      <li key={k} className="flex gap-3">
                        <Mascote pose={p.pose ?? "rosto"} exibido={40} className="size-10 shrink-0" />
                        <div className="text-sm">
                          <p className="font-semibold text-conteudo">
                            {k + 1}. {p.titulo}
                          </p>
                          <p className="mt-0.5 text-conteudo-sutil">{p.fala}</p>
                        </div>
                      </li>
                    ))}
                  </ol>
                  <div className="mt-4 flex flex-wrap items-center gap-4">
                    <button
                      type="button"
                      onClick={() => iniciar(t.id)}
                      className="brilho rounded-md bg-marca px-4 py-2 text-sm font-medium text-marca-conteudo hover:bg-marca-forte active:scale-[0.97]"
                    >
                      Fazer o tour na tela
                    </button>
                    <Link to={t.rota} className="text-sm font-medium text-marca hover:underline">
                      Só ir para a tela →
                    </Link>
                  </div>
                </div>
              )}
            </li>
          );
        })}
      </ul>
    </div>
  );
}
