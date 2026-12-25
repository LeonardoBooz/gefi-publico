import { useMutation, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { Link } from "react-router-dom";

import { chamar } from "../api/cliente";
import type { ContaRead } from "../api/tipos";
import { mensagemDoErro } from "../autenticacao/useSessao";
import { CHAVE_CONTAS, useContaPessoal, useContas } from "./useContas";
import { Convites } from "./Convites";
import { moeda } from "../formato";
import { Alerta } from "../ui/Alerta";
import { Botao } from "../ui/Botao";
import { Campo } from "../ui/Campo";
import { Cartao, Vazio } from "../ui/Cartao";
import { IconeMais } from "../ui/Icones";

export function Contas() {
  const [criando, setCriando] = useState(false);

  const contas = useContas();
  // Chamada aqui também para quem é anterior à conta pessoal: a rota cria
  // se faltar, e a lista abaixo passa a mostrá-la.
  const pessoal = useContaPessoal();
  const compartilhadas = (contas.data ?? []).filter((c) => c.tipo !== "pessoal");

  return (
    <div className="mx-auto flex max-w-5xl flex-col gap-6">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-conteudo">
            Contas
          </h1>
          <p className="mt-1 text-sm text-conteudo-sutil">
            A sua, que só você vê, e as que você divide com outras pessoas.
          </p>
        </div>
        <Botao
          data-tutorial="contas-nova"
          onClick={() => setCriando((v) => !v)}
          icone={<IconeMais />}
          variante={criando ? "secundario" : "primario"}
        >
          {criando ? "Cancelar" : "Nova compartilhada"}
        </Botao>
      </header>

      {/* Antes das contas: um convite sem resposta é o que a pessoa
          ainda não sabe que existe. */}
      <Convites />

      {criando && <FormularioNovaConta aoConcluir={() => setCriando(false)} />}

      {pessoal.data && <CartaoPessoal conta={pessoal.data} />}

      <h2 className="text-sm font-semibold uppercase tracking-wide text-conteudo-fraco">
        Compartilhadas
      </h2>

      {contas.isPending && (
        <p className="text-sm text-conteudo-sutil">Carregando contas…</p>
      )}

      {contas.isError && (
        <Alerta tom="erro">{mensagemDoErro(contas.error)}</Alerta>
      )}

      {contas.data && compartilhadas.length === 0 && (
        <Cartao>
          <Vazio
            titulo="Nenhuma conta compartilhada ainda"
            acao={
              <Botao onClick={() => setCriando(true)} icone={<IconeMais />}>
                Criar uma compartilhada
              </Botao>
            }
          >
            Para o dinheiro que você divide: a casa, uma viagem, a república.
            Cada uma tem o próprio saldo, membros e regras.
          </Vazio>
        </Cartao>
      )}

      {compartilhadas.length > 0 && (
        <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {compartilhadas.map((conta) => (
            <li key={conta.id}>
              <CartaoDaConta conta={conta} />
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

/** A pessoal ocupa a largura toda: é a conta do dia a dia de quem está aqui. */
function CartaoPessoal({ conta }: { conta: ContaRead }) {
  return (
    <Link
      to="/minhas-financas"
      className="flex flex-wrap items-end justify-between gap-4 rounded-xl border border-borda bg-superficie p-5 shadow-cartao transition-colors hover:border-borda-forte"
    >
      <div>
        <p className="font-medium text-conteudo">{conta.nome}</p>
        <p className="text-xs text-conteudo-fraco">Só você vê · recebe os extratos importados</p>
      </div>
      <p className="numerico text-2xl font-semibold tracking-tight text-conteudo">
        {moeda(conta.saldo)}
      </p>
    </Link>
  );
}

function CartaoDaConta({ conta }: { conta: ContaRead }) {
  return (
    <Link
      to={`/contas/${conta.id}`}
      className="block h-full rounded-xl border border-borda bg-superficie p-5 shadow-cartao transition-colors hover:border-borda-forte"
    >
      <p className="truncate font-medium text-conteudo">{conta.nome}</p>

      {/* O saldo é o dado principal, então recebe o maior peso visual — e
          fica neutro, não verde: verde aqui é cor semântica de evolução,
          não de "isto é dinheiro". */}
      <p className="numerico mt-3 text-2xl font-semibold tracking-tight text-conteudo">
        {moeda(conta.saldo)}
      </p>

      <dl className="mt-4 flex gap-5 text-xs">
        <div>
          <dt className="text-conteudo-fraco">Reservado</dt>
          <dd className="numerico mt-0.5 text-conteudo-sutil">
            {moeda(conta.reservado)}
          </dd>
        </div>
        <div>
          <dt className="text-conteudo-fraco">Livre</dt>
          <dd className="numerico mt-0.5 text-conteudo-sutil">
            {moeda(conta.livre)}
          </dd>
        </div>
      </dl>
    </Link>
  );
}

function FormularioNovaConta({ aoConcluir }: { aoConcluir: () => void }) {
  const [nome, setNome] = useState("");
  const clienteQuery = useQueryClient();

  const criar = useMutation({
    mutationFn: () =>
      chamar<ContaRead>("/contas/", { metodo: "POST", corpo: { nome } }),
    onSuccess: () => {
      clienteQuery.invalidateQueries({ queryKey: CHAVE_CONTAS });
      aoConcluir();
    },
  });

  function enviar(evento: FormEvent) {
    evento.preventDefault();
    criar.mutate();
  }

  return (
    <Cartao titulo="Nova conta compartilhada">
      <form onSubmit={enviar} className="flex flex-col gap-4">
        {criar.isError && (
          <Alerta tom="erro">{mensagemDoErro(criar.error)}</Alerta>
        )}

        <Campo
          rotulo="Nome da conta"
          required
          autoFocus
          placeholder="Casa, Pessoal, Viagem…"
          ajuda="Quem cria entra como administrador."
          value={nome}
          onChange={(e) => setNome(e.target.value)}
        />

        <div className="flex gap-2">
          <Botao type="submit" carregando={criar.isPending}>
            Criar conta
          </Botao>
          <Botao variante="discreto" onClick={aoConcluir}>
            Cancelar
          </Botao>
        </div>
      </form>
    </Cartao>
  );
}
