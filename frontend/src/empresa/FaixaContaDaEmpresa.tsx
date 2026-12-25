import { useMutation, useQuery } from "@tanstack/react-query";

import { chamar } from "../api/cliente";
import type { TrocaRead } from "../api/tipos";

/** Aparece quando a sessão veio da troca: dá para voltar à conta pessoal. */
export function FaixaContaDaEmpresa() {
  const sessao = useQuery({
    queryKey: ["entidades", "sessao"],
    queryFn: () => chamar<TrocaRead>("/entidades/sessao"),
    staleTime: 5 * 60 * 1000,
  });
  const voltar = useMutation({
    mutationFn: () => chamar<TrocaRead>("/entidades/voltar", { metodo: "POST" }),
    onSuccess: () => window.location.assign("/painel"),
  });
  if (!sessao.data?.pode_voltar) return null;

  return (
    <div className="sticky top-0 z-20 flex flex-wrap items-center justify-between gap-x-4 gap-y-2 border-b border-borda-forte bg-superficie-sutil px-4 py-2 text-sm sm:px-6 lg:px-8">
      <p className="text-conteudo">
        <strong className="font-medium">Conta da empresa:</strong>{" "}
        <span className="text-conteudo-sutil">{sessao.data.email}</span>
      </p>
      <button type="button" onClick={() => voltar.mutate()} disabled={voltar.isPending}
        className="rounded-md border border-borda-forte bg-superficie px-3 py-1 text-sm font-medium text-conteudo hover:bg-fundo-sutil">
        Voltar para {sessao.data.voltar_para}
      </button>
    </div>
  );
}
