import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";

import { chamar } from "../api/cliente";
import type {
  ContaRead,
  DecisaoRead,
  ProjetoRead,
  TransacaoRead,
} from "../api/tipos";
import { mensagemDoErro } from "../autenticacao/useSessao";
import { CategoriasDaConta } from "./CategoriasDaConta";
import { ConfiguracoesConta } from "./ConfiguracoesConta";
import { RegrasDaConta } from "./RegrasDaConta";
import { Membros } from "./Membros";
import { Contribuicao } from "../contribuicoes/Contribuicao";
import { rotuloDoPapel } from "./papeis";
import { useContaPessoal } from "./useContas";
import { data, moeda, moedaComSinal } from "../formato";
import { Insights } from "../inteligencia/Insights";
import { Alerta } from "../ui/Alerta";
import { Cartao, Vazio } from "../ui/Cartao";

/** A "Minhas finanças" no menu: a mesma tela, sem precisar saber o id. */
export function MinhasFinancas() {
  const pessoal = useContaPessoal();
  if (pessoal.isPending) {
    return <p className="text-sm text-conteudo-sutil">Carregando…</p>;
  }
  if (pessoal.isError) {
    return <Alerta tom="erro">{mensagemDoErro(pessoal.error)}</Alerta>;
  }
  return <DetalheConta id={pessoal.data.id} />;
}

export function DetalheConta({ id }: { id?: string }) {
  const parametros = useParams();
  const contaId = id ?? parametros.contaId ?? "";

  const conta = useQuery({
    queryKey: ["conta", contaId],
    queryFn: () => chamar<ContaRead>(`/contas/${contaId}`),
  });

  if (conta.isPending) {
    return <p className="text-sm text-conteudo-sutil">Carregando conta…</p>;
  }

  if (conta.isError) {
    return (
      <div className="mx-auto max-w-2xl">
        <Alerta tom="erro" titulo="Conta indisponível">
          {mensagemDoErro(conta.error)}
        </Alerta>
        <Link
          to="/contas"
          className="mt-4 inline-block text-sm text-marca underline"
        >
          Voltar para contas
        </Link>
      </div>
    );
  }

  const pessoal = conta.data.tipo === "pessoal";

  return (
    <div className="mx-auto flex max-w-5xl flex-col gap-6">
      <header>
        {pessoal ? (
          <p className="text-sm text-conteudo-sutil">Só você vê esta conta.</p>
        ) : (
          <Link to="/contas" className="text-sm text-conteudo-sutil underline">
            Compartilhadas
          </Link>
        )}
        <h1 className="mt-1 text-2xl font-semibold tracking-tight text-conteudo">
          {conta.data.nome}
        </h1>
        {!pessoal && conta.data.meu_papel && (
          <p className="mt-1 text-sm text-conteudo-sutil">
            Você é <strong className="font-medium text-conteudo">{rotuloDoPapel(conta.data.meu_papel)}</strong>
            {" · "}
            {conta.data.quem_lanca === "todos"
              ? "todos os membros lançam"
              : "só a tesouraria lança"}
          </p>
        )}
      </header>

      <Insights contaId={contaId} />

      <div className="grid gap-4 sm:grid-cols-3">
        <Indicador rotulo="Saldo" valor={conta.data.saldo} destaque />
        <Indicador rotulo="Reservado" valor={conta.data.reservado} />
        <Indicador rotulo="Livre" valor={conta.data.livre} />
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        {/* O que posso aqui vem resolvido da API (`posso_*`). Antes a tela
            deduzia de `criador === eu`, e quem era promovido depois ficava
            sem acesso à gestão. Na pessoal não há com quem dividir nem com
            quem votar. */}
        {!pessoal && (
          <Membros contaId={contaId} souAdministrador={conta.data.posso_gerir} />
        )}
        {!pessoal && conta.data.contribuicao_valor != null && (
          <Contribuicao conta={conta.data} />
        )}
        <Lancamentos contaId={contaId} />
        <Projetos contaId={contaId} />
        {!pessoal && <Decisoes contaId={contaId} />}
        {/* Categorias são de todo membro, não só de quem administra:
            classificar lançamento é trabalho do dia a dia. */}
        <CategoriasDaConta contaId={contaId} />
      </div>

      {/* Só para quem administra, e por último: configurar é ajuste que se
          faz uma vez, não parte do uso diário da conta. */}
      {conta.data.posso_gerir && (
        <>
          {!pessoal && <RegrasDaConta contaId={contaId} />}
          <ConfiguracoesConta conta={conta.data} />
        </>
      )}
    </div>
  );
}

function Indicador({
  rotulo,
  valor,
  destaque = false,
}: {
  rotulo: string;
  valor: string | number;
  destaque?: boolean;
}) {
  return (
    <div className="rounded-xl border border-borda bg-superficie p-4 shadow-cartao">
      <p className="text-xs text-conteudo-fraco">{rotulo}</p>
      <p
        className={`numerico mt-1 font-semibold tracking-tight text-conteudo ${
          destaque ? "text-2xl" : "text-xl"
        }`}
      >
        {moeda(valor)}
      </p>
    </div>
  );
}

function Lancamentos({ contaId }: { contaId: string }) {
  const transacoes = useQuery({
    queryKey: ["transacoes", contaId],
    queryFn: () =>
      chamar<TransacaoRead[]>(`/transacoes/?conta_id=${contaId}&limite=8`),
  });

  return (
    <Cartao
      titulo="Últimos lançamentos"
      acao={
        <Link to="/transacoes" className="text-sm text-marca underline">
          Ver todos
        </Link>
      }
    >
      {transacoes.data?.length === 0 && (
        <Vazio titulo="Nenhum lançamento nesta conta" />
      )}
      <ul className="divide-y divide-borda">
        {transacoes.data?.map((transacao) => (
          <li
            key={transacao.id}
            className="flex items-center justify-between gap-3 py-2.5 first:pt-0 last:pb-0 text-sm"
          >
            <div className="min-w-0">
              <p className="truncate text-conteudo">{transacao.descricao}</p>
              <p className="text-xs text-conteudo-fraco">
                {data(transacao.data_efetivacao)}
              </p>
            </div>
            <span
              className={`numerico shrink-0 font-medium ${
                transacao.credito ? "text-sucesso" : "text-perigo"
              }`}
            >
              {moedaComSinal(transacao.valor, transacao.credito)}
            </span>
          </li>
        ))}
      </ul>
    </Cartao>
  );
}

function Projetos({ contaId }: { contaId: string }) {
  const projetos = useQuery({
    queryKey: ["projetos", contaId],
    queryFn: () => chamar<ProjetoRead[]>(`/contas/${contaId}/projetos`),
  });

  return (
    <Cartao titulo="Projetos">
      {projetos.data?.length === 0 && (
        <Vazio titulo="Nenhum projeto">
          Projetos reservam parte do saldo para um objetivo — a viagem, a
          troca da geladeira.
        </Vazio>
      )}
      <ul className="flex flex-col gap-3">
        {projetos.data?.map((projeto) => (
          <li key={projeto.id} className="text-sm">
            <div className="flex items-center justify-between gap-3">
              <span className="truncate text-conteudo">{projeto.nome}</span>
              <Selo>{projeto.situacao}</Selo>
            </div>
            {projeto.valor_alvo && (
              <p className="numerico mt-0.5 text-xs text-conteudo-fraco">
                Alvo: {moeda(projeto.valor_alvo)}
              </p>
            )}
          </li>
        ))}
      </ul>
    </Cartao>
  );
}

function Decisoes({ contaId }: { contaId: string }) {
  const decisoes = useQuery({
    queryKey: ["decisoes", contaId],
    queryFn: () => chamar<DecisaoRead[]>(`/contas/${contaId}/decisoes`),
  });

  return (
    <Cartao titulo="Decisões">
      {decisoes.data?.length === 0 && (
        <Vazio titulo="Nenhuma decisão aberta">
          Decisões deixam o grupo votar em que gastar, por ordem de
          preferência.
        </Vazio>
      )}
      <ul className="flex flex-col gap-3">
        {decisoes.data?.map((decisao) => (
          <li key={decisao.id} className="text-sm">
            <div className="flex items-center justify-between gap-3">
              <span className="truncate text-conteudo">{decisao.titulo}</span>
              <Selo>{decisao.situacao}</Selo>
            </div>
            <p className="mt-0.5 text-xs text-conteudo-fraco">
              {decisao.opcoes?.length ?? 0} opções · até{" "}
              {data(decisao.data_limite)}
            </p>
          </li>
        ))}
      </ul>
    </Cartao>
  );
}

function Selo({ children }: { children: React.ReactNode }) {
  return (
    <span className="rounded-full bg-fundo-sutil px-2 py-0.5 text-[0.7rem] text-conteudo-sutil">
      {children}
    </span>
  );
}
