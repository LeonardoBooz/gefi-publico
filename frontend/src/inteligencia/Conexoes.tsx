import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { chamar } from "../api/cliente";
import type { ProvedorRead } from "../api/tipos";
import { mensagemDoErro } from "../autenticacao/useSessao";
import { Alerta } from "../ui/Alerta";
import { Botao } from "../ui/Botao";
import { IconeCheque, IconeFaisca } from "../ui/Icones";
import { usePainelGefi } from "./PainelGefi";

/**
 * De onde vêm as respostas do Gefi, e o que cada fonte pode ver.
 *
 * Hoje só a inteligência por regras está ativa. As outras aparecem como
 * "em breve" com o que vão poder acessar, para que a pessoa saiba antes
 * de ligar (e para o desenho já ter lugar para elas).
 */
export function Conexoes() {
  const { abrir } = usePainelGefi();
  const clienteQuery = useQueryClient();
  const [aceite, setAceite] = useState(false);
  const alternarIa = useMutation({
    mutationFn: (ligar: boolean) =>
      chamar<void>("/inteligencia/ia", { metodo: ligar ? "POST" : "DELETE" }),
    onSuccess: () => {
      setAceite(false);
      clienteQuery.invalidateQueries({ queryKey: ["inteligencia", "provedores"] });
    },
  });
  const provedores = useQuery({
    queryKey: ["inteligencia", "provedores"],
    queryFn: () => chamar<ProvedorRead[]>("/inteligencia/provedores"),
  });

  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-6">
      <header>
        <h1 className="text-2xl font-semibold tracking-tight text-conteudo">Inteligência e conexões</h1>
        <p className="mt-1 text-sm text-conteudo-sutil">
          De onde vêm as observações e respostas do Gefi, e o que cada fonte pode ver. Nenhuma
          delas lança, move dinheiro ou vota por você.
        </p>
      </header>

      <ul className="flex flex-col gap-3">
        {provedores.data?.map((p) => (
          <li
            key={p.id}
            className={[
              "rounded-xl border bg-superficie p-5 shadow-cartao",
              p.estado === "ativo" ? "border-marca/40" : "border-borda",
            ].join(" ")}
          >
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0 flex-1">
                <h2 className="font-semibold text-conteudo">{p.nome}</h2>
                <p className="mt-1 text-sm text-conteudo-sutil">{p.descricao}</p>
              </div>
              {p.estado === "disponivel" ? (
                <span className="shrink-0 rounded-full bg-marca-fraca px-2.5 py-1 text-xs font-medium text-marca">
                  Desligada
                </span>
              ) : p.estado === "ativo" ? (
                <span className="inline-flex shrink-0 items-center gap-1 rounded-full bg-sucesso-fraco px-2.5 py-1 text-xs font-medium text-sucesso">
                  <IconeCheque width="1em" height="1em" /> Ativa
                </span>
              ) : (
                <span className="shrink-0 rounded-full bg-fundo-sutil px-2.5 py-1 text-xs font-medium uppercase tracking-wide text-conteudo-sutil">
                  Em breve
                </span>
              )}
            </div>
            <ul className="mt-3 flex flex-col gap-1 border-t border-borda pt-3">
              {p.acessos.map((a) => (
                <li key={a} className="flex gap-2 text-xs text-conteudo-sutil">
                  <span aria-hidden="true" className="text-conteudo-fraco">•</span>
                  {a}
                </li>
              ))}
            </ul>
            {p.id === "ia" && p.estado === "disponivel" && (
              <div className="mt-4 flex flex-col gap-3 rounded-lg bg-superficie-sutil p-4">
                <label className="flex cursor-pointer items-start gap-2 text-sm text-conteudo">
                  <input
                    type="checkbox"
                    checked={aceite}
                    onChange={(e) => setAceite(e.target.checked)}
                    className="mt-0.5 accent-marca"
                  />
                  Entendo que, ao perguntar, minha pergunta, a conversa e os dados do Gefi
                  necessários para responder são enviados à Anthropic, que gera a resposta.
                </label>
                <div>
                  <Botao
                    tamanho="sm"
                    disabled={!aceite}
                    carregando={alternarIa.isPending}
                    onClick={() => alternarIa.mutate(true)}
                  >
                    Ligar respostas por IA
                  </Botao>
                </div>
              </div>
            )}
            {p.id === "ia" && p.estado === "ativo" && (
              <div className="mt-4">
                <Botao
                  tamanho="sm"
                  variante="secundario"
                  carregando={alternarIa.isPending}
                  onClick={() => alternarIa.mutate(false)}
                >
                  Desligar
                </Botao>
              </div>
            )}
            {p.id === "ia" && alternarIa.isError && (
              <div className="mt-3">
                <Alerta tom="erro">{mensagemDoErro(alternarIa.error)}</Alerta>
              </div>
            )}
            {p.id === "regras" && (
              <button
                type="button"
                onClick={() => abrir()}
                className="mt-4 inline-flex items-center gap-1.5 text-sm font-medium text-marca hover:underline"
              >
                <IconeFaisca /> Conversar com o Gefi
              </button>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}
