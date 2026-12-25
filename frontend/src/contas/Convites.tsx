import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { chamar } from "../api/cliente";
import type { ConviteRead } from "../api/tipos";
import { mensagemDoErro } from "../autenticacao/useSessao";
import { ajudaDoPapel, rotuloDoPapel } from "./papeis";
import { Alerta } from "../ui/Alerta";
import { Avatar } from "../ui/Avatar";
import { Botao } from "../ui/Botao";
import { Cartao } from "../ui/Cartao";

export const CHAVE_CONVITES = ["convites"] as const;

/** Convites pendentes de quem está logado. Vazio não renderiza nada. */
export function useConvites() {
  return useQuery({
    queryKey: CHAVE_CONVITES,
    queryFn: () => chamar<ConviteRead[]>("/convites"),
  });
}

/**
 * Os convites que esperam resposta.
 *
 * Fica no topo da lista de contas, e não numa tela própria: um convite sem
 * resposta é justamente o que a pessoa ainda não sabe que existe. Numa
 * página separada, ninguém ia lá.
 */
export function Convites() {
  const convites = useConvites();

  if (!convites.data?.length) return null;

  return (
    <section className="flex flex-col gap-3">
      <h2 className="text-sm font-medium text-conteudo-sutil">
        {convites.data.length === 1
          ? "Você tem um convite"
          : `Você tem ${convites.data.length} convites`}
      </h2>
      {convites.data.map((convite) => (
        <CartaoConvite key={convite.id} convite={convite} />
      ))}
    </section>
  );
}

function CartaoConvite({ convite }: { convite: ConviteRead }) {
  const clienteQuery = useQueryClient();

  const recarregar = () => {
    clienteQuery.invalidateQueries({ queryKey: CHAVE_CONVITES });
    clienteQuery.invalidateQueries({ queryKey: ["contas"] });
  };

  const responder = useMutation({
    mutationFn: (resposta: "aceitar" | "recusar") =>
      chamar<unknown>(`/convites/${convite.id}/${resposta}`, {
        metodo: "POST",
      }),
    onSuccess: recarregar,
  });

  const quem = `${convite.de.nome} ${convite.de.ultimo_nome ?? ""}`.trim();

  return (
    <Cartao className="border-marca/40">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex min-w-0 items-center gap-3">
          <Avatar
            nome={convite.de.nome}
            sobrenome={convite.de.ultimo_nome}
            semente={convite.de.id}
            foto={convite.de.foto_url}
          />
          <div className="min-w-0">
            <p className="text-sm text-conteudo">
              <strong>{quem}</strong> convidou você para{" "}
              <strong>{convite.conta_nome}</strong>
            </p>
            <p className="text-xs text-conteudo-fraco">@{convite.de.apelido}</p>
          </div>
        </div>
      </div>

      {convite.mensagem && (
        <p className="mt-3 rounded-md bg-fundo-sutil p-3 text-sm text-conteudo-sutil">
          “{convite.mensagem}”
        </p>
      )}

      {/* Dizer o que se está aceitando ANTES do clique. O papel foi
          proposto por quem convidou e só passa a valer no aceite. */}
      <p className="mt-3 text-xs text-conteudo-fraco">
        Ao aceitar você passa a ver os lançamentos, os projetos e as decisões
        deste caixa, como <strong>{rotuloDoPapel(convite.papel)}</strong>:{" "}
        {ajudaDoPapel(convite.papel).toLowerCase()}.
      </p>

      {responder.isError && (
        <div className="mt-3">
          <Alerta tom="erro">{mensagemDoErro(responder.error)}</Alerta>
        </div>
      )}

      <div className="mt-4 flex flex-wrap gap-2">
        <Botao
          tamanho="sm"
          carregando={responder.isPending}
          onClick={() => responder.mutate("aceitar")}
        >
          Aceitar
        </Botao>
        <Botao
          tamanho="sm"
          variante="secundario"
          disabled={responder.isPending}
          onClick={() => responder.mutate("recusar")}
        >
          Recusar
        </Botao>
      </div>
    </Cartao>
  );
}
