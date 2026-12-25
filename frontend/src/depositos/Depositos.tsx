import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";

import { chamar } from "../api/cliente";
import type { ContaRead, DepositoRead, LancamentoLivre } from "../api/tipos";
import { mensagemDoErro } from "../autenticacao/useSessao";
import { CHAVE_CONTAS, useContas } from "../contas/useContas";
import { SeletorDeConta } from "../contas/SeletorDeConta";
import { data, moeda } from "../formato";
import { Alerta } from "../ui/Alerta";
import { Botao } from "../ui/Botao";
import { Campo } from "../ui/Campo";
import { Cartao, Vazio } from "../ui/Cartao";
import { TextosDoExtrato } from "./TextosDoExtrato";

/**
 * Depósitos de valor: poupança, fundos, aplicações e títulos.
 *
 * Não são lançamentos, mas todo dinheiro que entra ou sai deles passa por
 * um lançamento da conta — apontado (já lançado ou do extrato) ou criado
 * agora. O rendimento aparece quando a pessoa informa o saldo que o banco
 * mostra. Regras em docs/origem-do-dinheiro.md.
 */

const CHAVE = ["depositos"];

const TIPOS: Record<string, string> = {
  poupanca: "Poupança",
  fundo: "Fundo",
  aplicacao: "Aplicação",
  titulo: "Título",
  cotas: "Cotas de capital",
};

const MOVIMENTOS: Record<string, string> = {
  aporte: "Aporte",
  resgate: "Resgate",
  atualizacao: "Saldo informado",
};

export function Depositos() {
  const [criando, setCriando] = useState(false);
  const contas = useContas();
  const depositos = useQuery({ queryKey: CHAVE, queryFn: () => chamar<DepositoRead[]>("/depositos") });

  const abertos = (depositos.data ?? []).filter((d) => !d.encerrado_em);
  const encerrados = (depositos.data ?? []).filter((d) => d.encerrado_em);
  const guardado = abertos.reduce((soma, d) => soma + Number(d.saldo), 0);
  const rendeu = abertos.reduce((soma, d) => soma + Number(d.rendimento), 0);

  return (
    <div className="mx-auto flex max-w-4xl flex-col gap-6">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-conteudo">Depósitos de valor</h1>
          <p className="mt-1 max-w-2xl text-sm text-conteudo-sutil">
            Poupança, fundos, aplicações e títulos. O dinheiro sai da conta por um lançamento e
            volta por outro; o que rendeu no meio aparece quando você informa o saldo do banco.
          </p>
        </div>
        {!criando && <Botao onClick={() => setCriando(true)}>Novo depósito</Botao>}
      </header>

      {abertos.length > 0 && (
        <div className="grid gap-3 sm:grid-cols-2">
          <Resumo rotulo="Guardado" valor={moeda(guardado)} />
          <Resumo
            rotulo="Rendimento"
            valor={moeda(rendeu)}
            cor={rendeu >= 0 ? "text-sucesso" : "text-perigo"}
          />
        </div>
      )}

      {criando && contas.data && (
        <NovoDeposito contas={contas.data} aoConcluir={() => setCriando(false)} />
      )}

      {depositos.isError && <Alerta tom="erro">{mensagemDoErro(depositos.error)}</Alerta>}

      {depositos.isSuccess && depositos.data.length === 0 && !criando && (
        <Vazio titulo="Nenhum depósito ainda">
          Registre a poupança, o fundo ou o CDB onde você guarda dinheiro. O valor inicial sai de
          uma saída da conta: dinheiro não aparece do nada.
        </Vazio>
      )}

      <div className="flex flex-col gap-4">
        {abertos.map((d) => (
          <CartaoDeposito key={d.id} deposito={d} />
        ))}
      </div>

      {encerrados.length > 0 && (
        <details className="rounded-lg border border-borda p-4">
          <summary className="cursor-pointer text-sm font-medium text-conteudo-sutil">
            Encerrados ({encerrados.length})
          </summary>
          <div className="mt-3 flex flex-col gap-3">
            {encerrados.map((d) => (
              <CartaoDeposito key={d.id} deposito={d} />
            ))}
          </div>
        </details>
      )}
    </div>
  );
}

function Resumo({ rotulo, valor, cor = "text-conteudo" }: { rotulo: string; valor: string; cor?: string }) {
  return (
    <div className="rounded-lg border border-borda bg-superficie p-4">
      <p className="text-xs font-medium tracking-wide text-conteudo-fraco uppercase">{rotulo}</p>
      <p className={`numerico mt-1 text-2xl font-semibold ${cor}`}>{valor}</p>
    </div>
  );
}

function useRecarregar() {
  const clienteQuery = useQueryClient();
  return () => {
    clienteQuery.invalidateQueries({ queryKey: CHAVE });
    // O aporte e o resgate mexem no saldo e nos lançamentos da conta.
    clienteQuery.invalidateQueries({ queryKey: CHAVE_CONTAS });
    clienteQuery.invalidateQueries({ queryKey: ["transacoes"] });
  };
}

// --- de onde vem (ou para onde vai) o dinheiro ------------------------------

type Origem = { modo: "registrar" | "apontar" | "extrato"; origemId: string };

/**
 * "Registrar agora" cria o lançamento; "Já lancei" aponta um que existe —
 * é o que evita contar o mesmo dinheiro duas vezes.
 */
function EscolhaDeOrigem({
  contaId,
  credito,
  origem,
  aoMudar,
  comExtrato = false,
}: {
  contaId: string;
  credito: boolean;
  origem: Origem;
  aoMudar: (o: Origem) => void;
  /** Só na criação: o montante inicial são os débitos que o texto reconhece. */
  comExtrato?: boolean;
}) {
  const livres = useQuery({
    queryKey: ["depositos", "livres", contaId, credito],
    queryFn: () =>
      chamar<LancamentoLivre[]>(
        `/contas/${contaId}/depositos/lancamentos-livres?credito=${credito}`,
      ),
    enabled: origem.modo === "apontar" && Boolean(contaId),
  });

  return (
    <div className="flex flex-col gap-2">
      <div
        role="radiogroup"
        aria-label="De onde vem o dinheiro"
        className={`grid gap-2 ${comExtrato ? "sm:grid-cols-3" : "sm:grid-cols-2"}`}
      >
        {[
          { valor: "registrar" as const, rotulo: credito ? "Registrar a entrada agora" : "Registrar a saída agora" },
          { valor: "apontar" as const, rotulo: credito ? "Já lancei a entrada" : "Já lancei a saída" },
          ...(comExtrato ? [{ valor: "extrato" as const, rotulo: "Já está no extrato (débito automático)" }] : []),
        ].map((opcao) => (
          <button
            key={opcao.valor}
            type="button"
            role="radio"
            aria-checked={origem.modo === opcao.valor}
            onClick={() => aoMudar({ modo: opcao.valor, origemId: "" })}
            className={[
              "h-9 rounded-md border px-3 text-xs font-medium transition-colors",
              origem.modo === opcao.valor
                ? "border-marca bg-marca-fraca text-marca"
                : "border-borda text-conteudo-sutil hover:border-borda-forte",
            ].join(" ")}
          >
            {opcao.rotulo}
          </button>
        ))}
      </div>

      {origem.modo === "extrato" ? (
        <p className="text-xs text-conteudo-fraco">
          Todas as saídas já importadas desta conta que contêm o texto abaixo viram os aportes
          deste depósito. As próximas, também, a cada importação.
        </p>
      ) : origem.modo === "registrar" ? (
        <p className="text-xs text-conteudo-fraco">
          O Gefi lança {credito ? "a entrada" : "a saída"} na conta. Se o extrato trouxer o mesmo
          movimento depois, ele é reconhecido, sem duplicar.
        </p>
      ) : !contaId ? (
        <p className="text-xs text-conteudo-fraco">Escolha a conta primeiro.</p>
      ) : livres.isPending ? (
        <p className="text-sm text-conteudo-sutil">Carregando lançamentos…</p>
      ) : (livres.data ?? []).length === 0 ? (
        <Alerta tom="atencao">
          Não há {credito ? "entrada" : "saída"} livre nos últimos meses desta conta. Lançamentos
          que já são origem de outra coisa não aparecem.
        </Alerta>
      ) : (
        <select
          required
          value={origem.origemId}
          onChange={(e) => aoMudar({ ...origem, origemId: e.target.value })}
          aria-label="Lançamento"
          className={[
            "h-10 rounded-md border border-borda-forte bg-superficie px-3 text-sm",
            origem.origemId ? "text-conteudo" : "text-conteudo-fraco",
          ].join(" ")}
        >
          <option value="">Escolha o lançamento…</option>
          {(livres.data ?? []).map((t) => (
            <option key={t.id} value={t.id} className="text-conteudo">
              {data(t.data)} · {t.descricao} · {moeda(t.valor)}
            </option>
          ))}
        </select>
      )}
    </div>
  );
}

// --- criar ------------------------------------------------------------------

function NovoDeposito({ contas, aoConcluir }: { contas: ContaRead[]; aoConcluir: () => void }) {
  const [contaId, setContaId] = useState("");
  const [nome, setNome] = useState("");
  const [tipo, setTipo] = useState("poupanca");
  const [instituicao, setInstituicao] = useState("");
  const [textos, setTextos] = useState<string[]>([]);
  const [valor, setValor] = useState("");
  const [origem, setOrigem] = useState<Origem>({ modo: "registrar", origemId: "" });
  const recarregar = useRecarregar();

  const criar = useMutation({
    mutationFn: () =>
      chamar<DepositoRead>(`/contas/${contaId}/depositos`, {
        metodo: "POST",
        corpo: {
          nome,
          tipo,
          instituicao,
          textos,
          ...(origem.modo === "apontar"
            ? { origem_id: origem.origemId }
            : origem.modo === "registrar"
              ? { valor_inicial: valor }
              : {}),
        },
      }),
    onSuccess: () => {
      recarregar();
      aoConcluir();
    },
  });

  function enviar(e: FormEvent) {
    e.preventDefault();
    criar.mutate();
  }

  return (
    <Cartao titulo="Novo depósito">
      <form onSubmit={enviar} className="flex flex-col gap-4">
        {criar.isError && <Alerta tom="erro">{mensagemDoErro(criar.error)}</Alerta>}
        <SeletorDeConta
          contas={contas}
          valor={contaId}
          aoMudar={(id) => {
            setContaId(id);
            setOrigem({ ...origem, origemId: "" });
          }}
          rotulo="De qual conta sai o dinheiro"
        />
        <div className="grid gap-4 sm:grid-cols-2">
          <Campo
            rotulo="Nome"
            required
            minLength={2}
            maxLength={50}
            placeholder="Reserva de emergência"
            value={nome}
            onChange={(e) => setNome(e.target.value)}
          />
          <label className="flex flex-col gap-1.5">
            <span className="text-sm font-medium text-conteudo">Tipo</span>
            <select
              value={tipo}
              onChange={(e) => setTipo(e.target.value)}
              className="h-10 rounded-md border border-borda-forte bg-superficie px-3 text-sm text-conteudo"
            >
              {Object.entries(TIPOS).map(([id, rotulo]) => (
                <option key={id} value={id}>
                  {rotulo}
                </option>
              ))}
            </select>
          </label>
        </div>
        <Campo
          rotulo="Instituição"
          maxLength={50}
          placeholder="opcional — banco ou corretora"
          value={instituicao}
          onChange={(e) => setInstituicao(e.target.value)}
        />
        <TextosDoExtrato textos={textos} aoMudar={setTextos} />

        <fieldset className="flex flex-col gap-3 rounded-lg border border-borda p-3">
          <legend className="px-1 text-sm font-medium text-conteudo">Montante inicial</legend>
          <EscolhaDeOrigem
            contaId={contaId}
            credito={false}
            origem={origem}
            aoMudar={setOrigem}
            comExtrato
          />
          {origem.modo === "registrar" && (
            <Campo
              rotulo="Valor"
              type="number"
              step="0.01"
              min="0.01"
              required
              value={valor}
              onChange={(e) => setValor(e.target.value)}
            />
          )}
        </fieldset>

        <div className="flex gap-2">
          <Botao
            type="submit"
            carregando={criar.isPending}
            disabled={
              !contaId ||
              (origem.modo === "apontar" && !origem.origemId) ||
              (origem.modo === "extrato" && textos.length === 0)
            }
          >
            Criar depósito
          </Botao>
          <Botao variante="discreto" type="button" onClick={aoConcluir}>
            Cancelar
          </Botao>
        </div>
      </form>
    </Cartao>
  );
}

// --- um depósito ------------------------------------------------------------

function CartaoDeposito({ deposito }: { deposito: DepositoRead }) {
  const [aberto, setAberto] = useState(false);
  const [acao, setAcao] = useState<"aporte" | "resgate" | "atualizacao" | null>(null);
  const [editandoTexto, setEditandoTexto] = useState(false);
  const [textos, setTextos] = useState<string[]>(deposito.textos);
  const [aviso, setAviso] = useState("");
  const recarregar = useRecarregar();

  const detalhe = useQuery({
    queryKey: [...CHAVE, deposito.id],
    queryFn: () => chamar<DepositoRead>(`/depositos/${deposito.id}`),
    enabled: aberto,
  });

  const encerrar = useMutation({
    mutationFn: () => chamar<DepositoRead>(`/depositos/${deposito.id}/encerrar`, { metodo: "POST" }),
    onSuccess: recarregar,
  });
  const excluir = useMutation({
    mutationFn: () => chamar<void>(`/depositos/${deposito.id}`, { metodo: "DELETE" }),
    onSuccess: recarregar,
  });
  const desfazer = useMutation({
    mutationFn: (movimentoId: string) =>
      chamar<DepositoRead>(`/depositos/${deposito.id}/movimentos/${movimentoId}`, { metodo: "DELETE" }),
    onSuccess: recarregar,
  });

  const salvarTexto = useMutation({
    mutationFn: () =>
      chamar<DepositoRead>(`/depositos/${deposito.id}`, { metodo: "PUT", corpo: { textos } }),
    onSuccess: () => {
      setEditandoTexto(false);
      recarregar();
    },
  });
  const reconhecer = useMutation({
    mutationFn: () =>
      chamar<{ aportes: number; resgates: number }>(`/depositos/${deposito.id}/reconhecer`, {
        metodo: "POST",
      }),
    onSuccess: (r) => {
      const total = r.aportes + r.resgates;
      setAviso(
        total === 0
          ? "Nenhum lançamento novo com esses textos."
          : `${r.aportes} ${r.aportes === 1 ? "aporte" : "aportes"} e ${r.resgates} ${r.resgates === 1 ? "resgate" : "resgates"} vinculados.`,
      );
      recarregar();
    },
  });

  const rendimento = Number(deposito.rendimento);
  const erro = encerrar.error ?? excluir.error ?? desfazer.error ?? salvarTexto.error ?? reconhecer.error;

  return (
    <Cartao>
      <div className="flex flex-col gap-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <p className="text-xs text-conteudo-fraco">
              {TIPOS[deposito.tipo]}
              {deposito.instituicao && ` · ${deposito.instituicao}`} · {deposito.conta_nome}
            </p>
            <h2 className="truncate text-lg font-semibold text-conteudo">{deposito.nome}</h2>
            {deposito.encerrado_em && (
              <p className="text-xs text-conteudo-fraco">Encerrado em {data(deposito.encerrado_em)}</p>
            )}
          </div>
          <div className="text-right">
            <p className="numerico text-2xl font-semibold text-conteudo">{moeda(deposito.saldo)}</p>
            <p className="text-xs text-conteudo-sutil">
              rendeu{" "}
              <span className={`numerico ${rendimento >= 0 ? "text-sucesso" : "text-perigo"}`}>
                {moeda(rendimento)}
              </span>
              {deposito.atualizado_em
                ? ` · saldo de ${data(deposito.atualizado_em)}`
                : " · saldo nunca informado"}
            </p>
          </div>
        </div>

        <dl className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-3">
          <div>
            <dt className="text-xs text-conteudo-fraco">Aportado</dt>
            <dd className="numerico text-conteudo">{moeda(deposito.aportado)}</dd>
          </div>
          <div>
            <dt className="text-xs text-conteudo-fraco">Resgatado</dt>
            <dd className="numerico text-conteudo">{moeda(deposito.resgatado)}</dd>
          </div>
        </dl>

        {deposito.posso_movimentar &&
          (editandoTexto ? (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                salvarTexto.mutate();
              }}
              className="flex flex-wrap items-end gap-2"
            >
              <div className="min-w-0 basis-full">
                <TextosDoExtrato textos={textos} aoMudar={setTextos} autoFocus />
              </div>
              <Botao tamanho="sm" type="submit" carregando={salvarTexto.isPending}>
                Salvar
              </Botao>
              <Botao tamanho="sm" variante="discreto" type="button" onClick={() => setEditandoTexto(false)}>
                Cancelar
              </Botao>
            </form>
          ) : (
            <p className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-conteudo-sutil">
              {deposito.textos.length ? (
                <>
                  <span className="flex flex-wrap items-center gap-1">
                    Reconhece no extrato:
                    {deposito.textos.map((t) => (
                      <code key={t} className="rounded bg-fundo-sutil px-1.5 py-0.5 text-conteudo">
                        {t}
                      </code>
                    ))}
                  </span>
                  <button
                    type="button"
                    onClick={() => reconhecer.mutate()}
                    disabled={reconhecer.isPending}
                    className="font-medium text-marca hover:underline"
                  >
                    Procurar nos lançamentos
                  </button>
                </>
              ) : (
                <span>Débito automático? Defina o texto que aparece no extrato.</span>
              )}
              <button
                type="button"
                onClick={() => {
                  setTextos(deposito.textos);
                  setEditandoTexto(true);
                }}
                className="text-conteudo-fraco hover:text-conteudo hover:underline"
              >
                {deposito.textos.length ? "alterar" : "definir"}
              </button>
            </p>
          ))}
        {aviso && <Alerta tom="sucesso">{aviso}</Alerta>}

        {erro && <Alerta tom="erro">{mensagemDoErro(erro)}</Alerta>}

        {deposito.posso_movimentar && !acao && (
          <div className="flex flex-wrap gap-2">
            <Botao tamanho="sm" onClick={() => setAcao("aporte")}>
              Aportar
            </Botao>
            <Botao tamanho="sm" variante="secundario" onClick={() => setAcao("resgate")}>
              Resgatar
            </Botao>
            <Botao tamanho="sm" variante="secundario" onClick={() => setAcao("atualizacao")}>
              Informar saldo
            </Botao>
            {Number(deposito.saldo) === 0 && (
              <Botao tamanho="sm" variante="discreto" onClick={() => encerrar.mutate()} carregando={encerrar.isPending}>
                Encerrar
              </Botao>
            )}
          </div>
        )}

        {acao && (
          <Movimentar
            deposito={deposito}
            tipo={acao}
            aoConcluir={() => {
              setAcao(null);
              recarregar();
            }}
          />
        )}

        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-borda pt-3">
          <button
            type="button"
            onClick={() => setAberto((v) => !v)}
            aria-expanded={aberto}
            className="text-sm font-medium text-marca hover:underline"
          >
            {aberto ? "Esconder movimentos" : "Ver movimentos"}
          </button>
          {deposito.posso_movimentar && (
            <button
              type="button"
              onClick={() => {
                if (
                  window.confirm(
                    "Excluir este depósito? Use só para registro feito por engano: os lançamentos criados por ele também saem da conta.",
                  )
                )
                  excluir.mutate();
              }}
              className="text-xs text-conteudo-fraco hover:text-perigo hover:underline"
            >
              Excluir (registrado por engano)
            </button>
          )}
        </div>

        {aberto && (
          <ul className="flex flex-col divide-y divide-borda">
            {(detalhe.data?.movimentos ?? []).map((m) => (
              <li key={m.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2 text-sm">
                <span className="w-24 shrink-0 text-conteudo-sutil tabular-nums">{data(m.data)}</span>
                <span className="w-32 shrink-0 font-medium text-conteudo">{MOVIMENTOS[m.tipo]}</span>
                <span className="min-w-0 flex-1 truncate text-xs text-conteudo-fraco">
                  {m.transacao_descricao ? `lançamento: ${m.transacao_descricao}` : m.observacao}
                </span>
                <span className="numerico shrink-0 text-conteudo">
                  {m.tipo === "resgate" ? "− " : m.tipo === "aporte" ? "+ " : "= "}
                  {moeda(m.valor)}
                </span>
                {m.posso_desfazer && (
                  <button
                    type="button"
                    onClick={() => desfazer.mutate(m.id)}
                    className="text-xs text-conteudo-fraco hover:text-perigo hover:underline"
                  >
                    desfazer
                  </button>
                )}
              </li>
            ))}
          </ul>
        )}
      </div>
    </Cartao>
  );
}

function Movimentar({
  deposito,
  tipo,
  aoConcluir,
}: {
  deposito: DepositoRead;
  tipo: "aporte" | "resgate" | "atualizacao";
  aoConcluir: () => void;
}) {
  const [valor, setValor] = useState(tipo === "atualizacao" ? String(Number(deposito.saldo).toFixed(2)) : "");
  const [origem, setOrigem] = useState<Origem>({ modo: "registrar", origemId: "" });
  const [observacao, setObservacao] = useState("");

  const enviar = useMutation({
    mutationFn: () =>
      chamar<DepositoRead>(`/depositos/${deposito.id}/movimentos`, {
        metodo: "POST",
        corpo: {
          tipo,
          observacao,
          ...(tipo !== "atualizacao" && origem.modo === "apontar"
            ? { origem_id: origem.origemId }
            : { valor }),
        },
      }),
    onSuccess: aoConcluir,
  });

  function submeter(e: FormEvent) {
    e.preventDefault();
    enviar.mutate();
  }

  const titulo = {
    aporte: "Aportar: dinheiro sai da conta para o depósito",
    resgate: "Resgatar: dinheiro volta do depósito para a conta",
    atualizacao: "Informar o saldo que o banco mostra hoje",
  }[tipo];

  return (
    <form onSubmit={submeter} className="flex flex-col gap-3 rounded-lg border border-borda p-3">
      <p className="text-sm font-medium text-conteudo">{titulo}</p>
      {enviar.isError && <Alerta tom="erro">{mensagemDoErro(enviar.error)}</Alerta>}
      {tipo !== "atualizacao" && (
        <EscolhaDeOrigem
          contaId={deposito.conta_id}
          credito={tipo === "resgate"}
          origem={origem}
          aoMudar={setOrigem}
        />
      )}
      {(tipo === "atualizacao" || origem.modo === "registrar") && (
        <Campo
          rotulo={tipo === "atualizacao" ? "Saldo atual" : "Valor"}
          type="number"
          step="0.01"
          min={tipo === "atualizacao" ? "0" : "0.01"}
          required
          autoFocus
          ajuda={
            tipo === "atualizacao"
              ? "A diferença para o que você aportou é o rendimento. Não mexe no saldo da conta."
              : undefined
          }
          value={valor}
          onChange={(e) => setValor(e.target.value)}
        />
      )}
      <Campo
        rotulo="Observação (opcional)"
        maxLength={200}
        value={observacao}
        onChange={(e) => setObservacao(e.target.value)}
      />
      <div className="flex gap-2">
        <Botao
          tamanho="sm"
          type="submit"
          carregando={enviar.isPending}
          disabled={tipo !== "atualizacao" && origem.modo === "apontar" && !origem.origemId}
        >
          {{ aporte: "Aportar", resgate: "Resgatar", atualizacao: "Salvar saldo" }[tipo]}
        </Botao>
        <Botao tamanho="sm" variante="discreto" type="button" onClick={aoConcluir}>
          Cancelar
        </Botao>
      </div>
    </form>
  );
}
