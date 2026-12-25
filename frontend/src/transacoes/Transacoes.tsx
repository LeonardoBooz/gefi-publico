import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { chamar } from "../api/cliente";
import type { ResumoTransacoes, TransacaoRead } from "../api/tipos";
import { mensagemDoErro } from "../autenticacao/useSessao";
import { useContas } from "../contas/useContas";
import { moeda } from "../formato";
import { Alerta } from "../ui/Alerta";
import { Botao } from "../ui/Botao";
import { Cartao, Vazio } from "../ui/Cartao";
import { IconeMais } from "../ui/Icones";
import {
  Filtros,
  RECORTE_VAZIO,
  type Recorte,
  comoParametros,
  temFiltro,
} from "./Filtros";
import { FormularioTransacao } from "./FormularioTransacao";
import { Lancamento } from "./Lancamento";
import { Link } from "react-router-dom";
import { IconeCategoria } from "../categorias/IconesCategoria";

/**
 * Quantos lançamentos por página.
 *
 * A API aceita `limite` e `deslocamento` desde sempre; esta tela pedia sem
 * nenhum dos dois e recebia os 100 do padrão. Passando de 100, a lista
 * simplesmente parava — sem aviso, sem botão, sem nada que dissesse que
 * havia mais. Cortar em silêncio é pior do que paginar.
 */
const TAMANHO = 50;

export function Transacoes() {
  const [recorte, setRecorte] = useState<Recorte>(RECORTE_VAZIO);
  const [lancando, setLancando] = useState(false);

  const contas = useContas();
  const parametros = comoParametros(recorte).toString();

  const transacoes = useInfiniteQuery({
    queryKey: ["transacoes", parametros],
    // Pede um a mais do que vai mostrar. É o sinal de "existe próxima
    // página" sem a API precisar devolver um total — contar tudo a cada
    // rolagem custa uma varredura na tabela inteira.
    queryFn: ({ pageParam }) => {
      const p = comoParametros(recorte);
      p.set("limite", String(TAMANHO + 1));
      p.set("deslocamento", String(pageParam));
      return chamar<TransacaoRead[]>(`/transacoes/?${p}`);
    },
    initialPageParam: 0,
    getNextPageParam: (ultima, todas) =>
      ultima.length > TAMANHO ? todas.length * TAMANHO : undefined,
  });

  // O total vem do servidor, sobre o MESMO recorte. Somar o que veio na
  // página daria o total da página, e a pessoa leria como o total do
  // filtro.
  const resumo = useQuery({
    queryKey: ["transacoes-resumo", parametros],
    queryFn: () =>
      chamar<ResumoTransacoes>(`/transacoes/resumo?${parametros}`),
  });

  // O item extra de cada página é só o sinalizador; não vai para a tela.
  const itens =
    transacoes.data?.pages.flatMap((pagina) => pagina.slice(0, TAMANHO)) ?? [];

  return (
    <div className="mx-auto flex max-w-4xl flex-col gap-6">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-conteudo">
            Transações
          </h1>
          <p className="mt-1 text-sm text-conteudo-sutil">
            Todos os lançamentos das contas em que você participa.
          </p>
        </div>

        <div className="flex gap-2">
        <Link
          data-tutorial="transacoes-categorizar"
          to={recorte.contaId ? `/categorizar?conta=${recorte.contaId}` : "/categorizar"}
          className="inline-flex h-10 items-center gap-2 rounded-md border border-borda-forte bg-superficie px-4 text-sm font-medium text-conteudo hover:bg-fundo-sutil"
        >
          <IconeCategoria icone="etiqueta" />
          Categorizar
        </Link>
        <Botao
          data-tutorial="transacoes-lancar"
          onClick={() => setLancando((v) => !v)}
          icone={<IconeMais />}
          variante={lancando ? "secundario" : "primario"}
          disabled={!contas.data?.length}
        >
          {lancando ? "Cancelar" : "Lançar"}
        </Botao>
        </div>
      </header>

      {contas.data && contas.data.length > 0 && (
        <div data-tutorial="transacoes-filtros">
        <Filtros
          contas={contas.data}
          recorte={recorte}
          aoMudar={setRecorte}
        />
        </div>
      )}

      {resumo.data && resumo.data.quantidade > 0 && (
        <Resumo dados={resumo.data} filtrado={temFiltro(recorte)} />
      )}

      {transacoes.isError && (
        <Alerta tom="erro">{mensagemDoErro(transacoes.error)}</Alerta>
      )}

      {lancando && contas.data && (
        <FormularioTransacao
          contas={contas.data}
          contaSelecionada={recorte.contaId || undefined}
          aoConcluir={() => setLancando(false)}
        />
      )}

      <Cartao>
        {transacoes.isPending && (
          <p className="py-6 text-center text-sm text-conteudo-sutil">
            Carregando lançamentos…
          </p>
        )}

        {!transacoes.isPending && itens.length === 0 && (
          <Vazio
            titulo={
              temFiltro(recorte)
                ? "Nenhum lançamento com esses filtros"
                : "Nenhum lançamento"
            }
            acao={
              temFiltro(recorte) ? (
                <Botao
                  variante="secundario"
                  onClick={() => setRecorte(RECORTE_VAZIO)}
                >
                  Limpar filtros
                </Botao>
              ) : contas.data?.length ? (
                <Botao onClick={() => setLancando(true)} icone={<IconeMais />}>
                  Lançar o primeiro
                </Botao>
              ) : undefined
            }
          >
            {temFiltro(recorte)
              ? "Experimente um período maior ou outra categoria."
              : "Quando houver movimentação nas suas contas, ela aparece aqui."}
          </Vazio>
        )}

        {itens.length > 0 && (
          <>
            <ul>
              {itens.map((transacao) => (
                <Lancamento
                  key={transacao.id}
                  transacao={transacao}
                  contaId={transacao.conta_id ?? undefined}
                />
              ))}
            </ul>

            <div className="flex flex-col items-center gap-2 pt-4">
              {transacoes.hasNextPage ? (
                <Botao
                  variante="secundario"
                  carregando={transacoes.isFetchingNextPage}
                  onClick={() => transacoes.fetchNextPage()}
                >
                  Carregar mais
                </Botao>
              ) : (
                // Dizer que acabou, e não só parar de mostrar botão: é a
                // diferença entre "fim da lista" e "a tela travou".
                <p className="text-xs text-conteudo-fraco">
                  {itens.length}{" "}
                  {itens.length === 1 ? "lançamento" : "lançamentos"} · fim da
                  lista
                </p>
              )}
            </div>
          </>
        )}
      </Cartao>
    </div>
  );
}

/** Quanto o recorte atual soma. É o que dá sentido a filtrar. */
function Resumo({
  dados,
  filtrado,
}: {
  dados: ResumoTransacoes;
  filtrado: boolean;
}) {
  const saldo = Number(dados.saldo);

  return (
    <div className="grid gap-3 sm:grid-cols-3">
      <Numero rotulo="Entradas" valor={dados.entradas} cor="text-sucesso" />
      <Numero rotulo="Saídas" valor={dados.saidas} cor="text-perigo" />
      <Numero
        rotulo={filtrado ? "Saldo do recorte" : "Saldo"}
        valor={dados.saldo}
        cor={saldo < 0 ? "text-perigo" : "text-conteudo"}
        detalhe={`${dados.quantidade} ${
          dados.quantidade === 1 ? "lançamento" : "lançamentos"
        }`}
      />
    </div>
  );
}

function Numero({
  rotulo,
  valor,
  cor,
  detalhe,
}: {
  rotulo: string;
  valor: string | number;
  cor: string;
  detalhe?: string;
}) {
  return (
    <div className="rounded-xl border border-borda bg-superficie p-4 shadow-cartao">
      <p className="text-xs text-conteudo-fraco">{rotulo}</p>
      <p className={`numerico mt-1 text-xl font-semibold tracking-tight ${cor}`}>
        {moeda(valor)}
      </p>
      {detalhe && (
        <p className="mt-0.5 text-xs text-conteudo-fraco">{detalhe}</p>
      )}
    </div>
  );
}
