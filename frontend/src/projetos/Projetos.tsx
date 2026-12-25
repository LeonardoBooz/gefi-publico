import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Anexos } from "../anexos/Anexos";
import { ConversaRecolhida } from "../comentarios/Conversa";
import { type FormEvent, useState } from "react";
import { Link } from "react-router-dom";

import { chamar } from "../api/cliente";
import type {
  ContaRead,
  ProjetoRead,
  ReservaRead,
  ReservaResultado,
  TransacaoRead,
} from "../api/tipos";
import { mensagemDoErro } from "../autenticacao/useSessao";
import { useContas, useDeTodasAsContas } from "../contas/useContas";
import { data, moeda } from "../formato";
import { Alerta } from "../ui/Alerta";
import { Botao } from "../ui/Botao";
import { Campo } from "../ui/Campo";
import { Cartao, Vazio } from "../ui/Cartao";
import { SeletorDeConta } from "../contas/SeletorDeConta";
import { IconeMais } from "../ui/Icones";

const SITUACOES: Record<string, string> = {
  aberto: "Aberto",
  concluido: "Concluído",
  cancelado: "Cancelado",
};

export function Projetos() {
  const [criando, setCriando] = useState(false);
  const { itens, carregando, erro } = useDeTodasAsContas<ProjetoRead>(
    "projetos",
    "projetos",
  );
  const contas = useContas();

  const abertos = itens.filter(({ item }) => item.situacao === "aberto");
  const encerrados = itens.filter(({ item }) => item.situacao !== "aberto");

  return (
    <div className="mx-auto flex max-w-5xl flex-col gap-6">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-conteudo">
            Projetos
          </h1>
          <p className="mt-1 text-sm text-conteudo-sutil">
            Objetivos de compra que reservam parte do saldo até acontecerem.
          </p>
        </div>
        <Botao
          onClick={() => setCriando((v) => !v)}
          icone={<IconeMais />}
          variante={criando ? "secundario" : "primario"}
          disabled={!contas.data?.length}
        >
          {criando ? "Cancelar" : "Novo projeto"}
        </Botao>
      </header>

      {erro != null && <Alerta tom="erro">{mensagemDoErro(erro)}</Alerta>}

      {criando && contas.data && (
        <FormularioProjeto
          contas={contas.data}
          aoConcluir={() => setCriando(false)}
        />
      )}

      {carregando && (
        <p className="text-sm text-conteudo-sutil">Carregando projetos…</p>
      )}

      {!carregando && itens.length === 0 && (
        <Cartao>
          <Vazio
            titulo="Nenhum projeto ainda"
            acao={
              contas.data?.length ? (
                <Botao onClick={() => setCriando(true)} icone={<IconeMais />}>
                  Criar o primeiro
                </Botao>
              ) : undefined
            }
          >
            Um projeto guarda dinheiro para um objetivo — a viagem, a troca
            da geladeira. A tesouraria reserva o dinheiro direto; valores
            acima do limite do caixa passam por votação.
          </Vazio>
        </Cartao>
      )}

      {abertos.length > 0 && (
        <section className="flex flex-col gap-3">
          <h2 className="text-sm font-medium text-conteudo-sutil">
            Em aberto
          </h2>
          <ul className="grid gap-4 sm:grid-cols-2">
            {abertos.map(({ conta, item }) => (
              <li key={item.id}>
                <CartaoProjeto conta={conta} projeto={item} />
              </li>
            ))}
          </ul>
        </section>
      )}

      {encerrados.length > 0 && (
        <section className="flex flex-col gap-3">
          <h2 className="text-sm font-medium text-conteudo-sutil">
            Encerrados
          </h2>
          <ul className="grid gap-4 sm:grid-cols-2">
            {encerrados.map(({ conta, item }) => (
              <li key={item.id}>
                <CartaoProjeto conta={conta} projeto={item} />
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}

function CartaoProjeto({
  conta,
  projeto,
}: {
  conta: ContaRead;
  projeto: ProjetoRead;
}) {
  const [editando, setEditando] = useState(false);
  const [concluindo, setConcluindo] = useState(false);
  const [reservando, setReservando] = useState<"reservar" | "liberar" | null>(null);
  const [historico, setHistorico] = useState(false);
  const clienteQuery = useQueryClient();

  const recarregar = () => {
    clienteQuery.invalidateQueries({ queryKey: ["projetos", conta.id] });
    clienteQuery.invalidateQueries({ queryKey: ["contas"] });
    clienteQuery.invalidateQueries({ queryKey: ["conta", conta.id] });
    clienteQuery.invalidateQueries({ queryKey: ["reservas", projeto.id] });
    clienteQuery.invalidateQueries({ queryKey: ["decisoes"] });
  };

  const acao = useMutation({
    mutationFn: (caminho: string) =>
      chamar<ProjetoRead>(caminho, { metodo: "POST", corpo: {} }),
    onSuccess: recarregar,
  });

  const aberto = projeto.situacao === "aberto";
  const alvo = projeto.valor_alvo ? Number(projeto.valor_alvo) : 0;
  const reservado = Number(projeto.reservado ?? 0);
  const progresso = alvo > 0 ? Math.min(100, (reservado / alvo) * 100) : 0;

  return (
    <Cartao className="h-full">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="truncate font-medium text-conteudo">{projeto.nome}</p>
          <p className="truncate text-xs text-conteudo-fraco">{conta.nome}</p>
        </div>
        <span className="shrink-0 rounded-full bg-fundo-sutil px-2 py-0.5 text-[0.7rem] text-conteudo-sutil">
          {SITUACOES[projeto.situacao] ?? projeto.situacao}
        </span>
      </div>

      {projeto.descricao && (
        <p className="mt-2 text-sm text-conteudo-sutil">{projeto.descricao}</p>
      )}

      <div className="mt-3">
        <Anexos caminho={`/projetos/${projeto.id}`} editavel />
      </div>

      <div className="mt-3">
        <ConversaRecolhida caminho={`/projetos/${projeto.id}`} />
      </div>

      {alvo === 0 && reservado > 0 && (
        <p className="numerico mt-4 text-sm text-conteudo">
          {moeda(reservado)} <span className="text-xs text-conteudo-fraco">reservado</span>
        </p>
      )}

      {alvo > 0 && (
        <div className="mt-4">
          <div className="flex items-baseline justify-between text-sm">
            <span className="numerico font-medium text-conteudo">
              {moeda(reservado)}
            </span>
            <span className="numerico text-xs text-conteudo-fraco">
              de {moeda(alvo)}
            </span>
          </div>
          {/* Barra de progresso: é o único gráfico que se justifica aqui —
              responde "quanto falta?" de relance. */}
          <div
            className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-fundo-sutil"
            role="progressbar"
            aria-valuenow={Math.round(progresso)}
            aria-valuemin={0}
            aria-valuemax={100}
            aria-label={`Reservado para ${projeto.nome}`}
          >
            <div
              className="h-full rounded-full bg-sucesso transition-[width] duration-300"
              style={{ width: `${progresso}%` }}
            />
          </div>
        </div>
      )}

      {acao.isError && (
        <div className="mt-3">
          <Alerta tom="erro">{mensagemDoErro(acao.error)}</Alerta>
        </div>
      )}

      {aberto && conta.posso_movimentar && (
        <div className="mt-4 flex flex-wrap gap-2">
          <Botao
            tamanho="sm"
            variante={reservando === "reservar" ? "secundario" : "primario"}
            onClick={() => {
              setReservando((v) => (v === "reservar" ? null : "reservar"));
              setConcluindo(false);
              setEditando(false);
            }}
          >
            Reservar
          </Botao>
          {reservado > 0 && (
            <Botao
              tamanho="sm"
              variante="secundario"
              onClick={() => {
                setReservando((v) => (v === "liberar" ? null : "liberar"));
                setConcluindo(false);
                setEditando(false);
              }}
            >
              Liberar
            </Botao>
          )}
          <Botao
            tamanho="sm"
            variante="secundario"
            onClick={() => {
              setConcluindo((v) => !v);
              setEditando(false);
              setReservando(null);
            }}
          >
            {concluindo ? "Fechar" : "Concluir"}
          </Botao>
          <Botao
            tamanho="sm"
            variante="secundario"
            onClick={() => {
              setEditando((v) => !v);
              setConcluindo(false);
              setReservando(null);
            }}
          >
            {editando ? "Fechar" : "Editar"}
          </Botao>
          <Botao
            tamanho="sm"
            variante="discreto"
            carregando={acao.isPending}
            onClick={() => acao.mutate(`/projetos/${projeto.id}/cancelar`)}
          >
            Cancelar projeto
          </Botao>
        </div>
      )}

      {/* Quem não é da tesouraria pede dinheiro para o projeto como
          sempre: propondo uma decisão. */}
      {aberto && !conta.posso_movimentar && conta.tipo !== "pessoal" && (
        <p className="mt-4 text-xs text-conteudo-fraco">
          Para pôr dinheiro aqui, proponha uma decisão em{" "}
          <Link to="/decisoes" className="underline underline-offset-2">Decisões</Link>.
        </p>
      )}

      <button
        type="button"
        onClick={() => setHistorico((v) => !v)}
        className="mt-3 text-xs text-conteudo-sutil underline-offset-2 hover:underline"
      >
        {historico ? "Esconder histórico" : "Histórico de reservas"}
      </button>
      {historico && <HistoricoReservas projetoId={projeto.id} />}

      {reservando && (
        <div className="mt-4 border-t border-borda pt-4">
          <FormularioReserva
            conta={conta}
            projeto={projeto}
            operacao={reservando}
            aoConcluir={() => {
              setReservando(null);
              recarregar();
            }}
          />
        </div>
      )}

      {projeto.valor_efetivo && (
        <p className="numerico mt-3 text-xs text-conteudo-sutil">
          Concluído por {moeda(projeto.valor_efetivo)}
        </p>
      )}

      {editando && (
        <div className="mt-4 border-t border-borda pt-4">
          <EdicaoProjeto
            projeto={projeto}
            aoConcluir={() => {
              setEditando(false);
              recarregar();
            }}
          />
        </div>
      )}

      {concluindo && (
        <div className="mt-4 border-t border-borda pt-4">
          <ConclusaoProjeto
            projeto={projeto}
            conta={conta}
            aoConcluir={() => {
              setConcluindo(false);
              recarregar();
            }}
          />
        </div>
      )}
    </Cartao>
  );
}

function EdicaoProjeto({
  projeto,
  aoConcluir,
}: {
  projeto: ProjetoRead;
  aoConcluir: () => void;
}) {
  const [nome, setNome] = useState(projeto.nome);
  const [descricao, setDescricao] = useState(projeto.descricao);
  const [alvo, setAlvo] = useState(
    projeto.valor_alvo ? String(projeto.valor_alvo) : "",
  );

  const salvar = useMutation({
    mutationFn: () =>
      chamar<ProjetoRead>(`/projetos/${projeto.id}`, {
        metodo: "PUT",
        corpo: {
          nome,
          descricao,
          valor_alvo: alvo ? alvo : null,
        },
      }),
    onSuccess: aoConcluir,
  });

  function enviar(evento: FormEvent) {
    evento.preventDefault();
    salvar.mutate();
  }

  return (
    <form onSubmit={enviar} className="flex flex-col gap-3">
      {salvar.isError && (
        <Alerta tom="erro">{mensagemDoErro(salvar.error)}</Alerta>
      )}
      <Campo
        rotulo="Nome"
        required
        minLength={2}
        value={nome}
        onChange={(e) => setNome(e.target.value)}
      />
      <Campo
        rotulo="Descrição"
        value={descricao}
        onChange={(e) => setDescricao(e.target.value)}
      />
      <Campo
        rotulo="Valor alvo"
        type="number"
        step="0.01"
        min="0.01"
        placeholder="opcional"
        value={alvo}
        onChange={(e) => setAlvo(e.target.value)}
      />
      <div>
        <Botao type="submit" tamanho="sm" carregando={salvar.isPending}>
          Salvar
        </Botao>
      </div>
    </form>
  );
}

function FormularioProjeto({
  contas,
  aoConcluir,
}: {
  contas: ContaRead[];
  aoConcluir: () => void;
}) {
  // Vazio de propósito: ver contas/SeletorDeConta.
  const [contaId, setContaId] = useState("");
  const [nome, setNome] = useState("");
  const [descricao, setDescricao] = useState("");
  const [alvo, setAlvo] = useState("");
  const clienteQuery = useQueryClient();

  const criar = useMutation({
    mutationFn: () =>
      chamar<ProjetoRead>(`/contas/${contaId}/projetos`, {
        metodo: "POST",
        corpo: {
          nome,
          descricao,
          ...(alvo ? { valor_alvo: alvo } : {}),
        },
      }),
    onSuccess: () => {
      clienteQuery.invalidateQueries({ queryKey: ["projetos", contaId] });
      aoConcluir();
    },
  });

  function enviar(evento: FormEvent) {
    evento.preventDefault();
    criar.mutate();
  }

  return (
    <Cartao titulo="Novo projeto">
      <form onSubmit={enviar} className="flex flex-col gap-4">
        {criar.isError && (
          <Alerta tom="erro">{mensagemDoErro(criar.error)}</Alerta>
        )}

        <SeletorDeConta contas={contas} valor={contaId} aoMudar={setContaId} />

        <Campo
          rotulo="Nome"
          required
          minLength={2}
          autoFocus
          placeholder="Trocar a geladeira"
          value={nome}
          onChange={(e) => setNome(e.target.value)}
        />
        <Campo
          rotulo="Descrição"
          placeholder="opcional"
          value={descricao}
          onChange={(e) => setDescricao(e.target.value)}
        />
        <Campo
          rotulo="Valor alvo"
          type="number"
          step="0.01"
          min="0.01"
          placeholder="opcional"
          ajuda="Referência de quanto a compra deve custar."
          value={alvo}
          onChange={(e) => setAlvo(e.target.value)}
        />

        <div className="flex gap-2">
          <Botao
            type="submit"
            carregando={criar.isPending}
            disabled={!contaId}
          >
            Criar projeto
          </Botao>
          <Botao variante="discreto" onClick={aoConcluir}>
            Cancelar
          </Botao>
        </div>
      </form>
    </Cartao>
  );
}

/**
 * A compra aconteceu — por um de dois caminhos.
 *
 * Gerar o débito agora é o caso comum. Apontar um lançamento que já existe
 * é o que evita um erro de contabilidade real: quem lançou a compra no
 * extrato e depois concluiu o projeto ficava com a despesa EM DOBRO, uma
 * vez no lançamento e outra no débito gerado aqui. A API sempre soube
 * anexar; faltava a tela oferecer.
 */
function ConclusaoProjeto({
  projeto,
  conta,
  aoConcluir,
}: {
  projeto: ProjetoRead;
  conta: ContaRead;
  aoConcluir: () => void;
}) {
  const [modo, setModo] = useState<"gerar" | "anexar">("gerar");
  const [valor, setValor] = useState(
    projeto.valor_alvo ? String(projeto.valor_alvo) : "",
  );
  const [transacaoId, setTransacaoId] = useState("");

  // Candidatas: saídas desta conta. O servidor recusa crédito, transação
  // de outra conta e transação já usada por outro projeto — o filtro aqui
  // é para não oferecer o que vai falhar.
  const saidas = useQuery({
    queryKey: ["transacoes", `conta_id=${conta.id}&credito=false`],
    queryFn: () =>
      chamar<TransacaoRead[]>(
        `/transacoes/?conta_id=${conta.id}&credito=false&limite=50`,
      ),
    enabled: modo === "anexar",
  });

  const projetos = useQuery({
    queryKey: ["projetos", conta.id],
    queryFn: () => chamar<ProjetoRead[]>(`/contas/${conta.id}/projetos`),
    enabled: modo === "anexar",
  });

  const jaUsadas = new Set(
    (projetos.data ?? []).map((p) => p.transacao_id).filter(Boolean),
  );
  const disponiveis = (saidas.data ?? []).filter((t) => !jaUsadas.has(t.id));

  const concluir = useMutation({
    mutationFn: () =>
      chamar<ProjetoRead>(`/projetos/${projeto.id}/concluir`, {
        metodo: "POST",
        // Um OU outro, nunca os dois: a API recusa a combinação.
        corpo:
          modo === "anexar"
            ? { transacao_id: transacaoId }
            : { valor_efetivo: valor },
      }),
    onSuccess: aoConcluir,
  });

  function enviar(evento: FormEvent) {
    evento.preventDefault();
    concluir.mutate();
  }

  const podeEnviar = modo === "anexar" ? Boolean(transacaoId) : Boolean(valor);

  return (
    <form onSubmit={enviar} className="flex flex-col gap-3">
      {concluir.isError && (
        <Alerta tom="erro">{mensagemDoErro(concluir.error)}</Alerta>
      )}

      <div role="radiogroup" aria-label="Como concluir" className="grid gap-2 sm:grid-cols-2">
        {[
          { valor: "gerar" as const, rotulo: "Registrar a compra agora" },
          { valor: "anexar" as const, rotulo: "Já lancei esta compra" },
        ].map((opcao) => (
          <button
            key={opcao.valor}
            type="button"
            role="radio"
            aria-checked={modo === opcao.valor}
            onClick={() => setModo(opcao.valor)}
            className={[
              "h-9 rounded-md border px-3 text-xs font-medium transition-colors",
              modo === opcao.valor
                ? "border-marca bg-marca-fraca text-marca"
                : "border-borda text-conteudo-sutil hover:border-borda-forte",
            ].join(" ")}
          >
            {opcao.rotulo}
          </button>
        ))}
      </div>

      {modo === "gerar" ? (
        <>
          <p className="text-sm text-conteudo-sutil">
            Gera o débito na conta pelo valor que a compra realmente custou —
            que pode ser diferente do alvo.
          </p>
          <Campo
            rotulo="Quanto custou"
            type="number"
            step="0.01"
            min="0.01"
            required
            autoFocus
            value={valor}
            onChange={(e) => setValor(e.target.value)}
          />
        </>
      ) : (
        <>
          <p className="text-sm text-conteudo-sutil">
            Nenhum débito novo é criado: o projeto passa a apontar o
            lançamento que você já fez. É assim que a despesa não conta duas
            vezes.
          </p>

          {saidas.isPending || projetos.isPending ? (
            <p className="text-sm text-conteudo-sutil">Carregando saídas…</p>
          ) : disponiveis.length === 0 ? (
            <Alerta tom="atencao">
              Não há saída disponível nesta conta. Lançamentos já usados por
              outro projeto não aparecem aqui.
            </Alerta>
          ) : (
            <label className="flex flex-col gap-1.5">
              <span className="text-sm font-medium text-conteudo">
                Qual lançamento foi esta compra
              </span>
              <select
                value={transacaoId}
                onChange={(e) => setTransacaoId(e.target.value)}
                className={[
                  "h-10 rounded-md border border-borda-forte bg-superficie px-3 text-sm",
                  transacaoId ? "text-conteudo" : "text-conteudo-fraco",
                ].join(" ")}
              >
                <option value="">Escolha um lançamento…</option>
                {disponiveis.map((t) => (
                  <option key={t.id} value={t.id} className="text-conteudo">
                    {data(t.data_efetivacao)} · {t.descricao} ·{" "}
                    {moeda(t.valor)}
                  </option>
                ))}
              </select>
            </label>
          )}
        </>
      )}

      <div>
        <Botao
          type="submit"
          tamanho="sm"
          carregando={concluir.isPending}
          disabled={!podeEnviar}
        >
          Concluir projeto
        </Botao>
      </div>
    </form>
  );
}

function FormularioReserva({
  conta,
  projeto,
  operacao,
  aoConcluir,
}: {
  conta: ContaRead;
  projeto: ProjetoRead;
  operacao: "reservar" | "liberar";
  aoConcluir: () => void;
}) {
  const [valor, setValor] = useState("");
  const [motivo, setMotivo] = useState("");
  const [votacao, setVotacao] = useState<string | null>(null);
  const limite = conta.reserva_votacao_acima != null ? Number(conta.reserva_votacao_acima) : null;
  const vaiAVotacao = operacao === "reservar" && limite !== null && Number(valor) > limite;

  const enviar = useMutation({
    mutationFn: () =>
      chamar<ReservaResultado>(`/projetos/${projeto.id}/reservas`, {
        metodo: "POST",
        corpo: { valor, operacao, motivo },
      }),
    onSuccess: (resultado) => {
      if (resultado.decisao_id) setVotacao(resultado.decisao_id);
      else aoConcluir();
    },
  });

  if (votacao) {
    return (
      <div className="flex flex-col gap-3">
        <Alerta tom="info">
          Passou do limite de {moeda(limite ?? 0)} sem votação, então abrimos uma
          decisão para o grupo. Aprovada, a reserva é feita sozinha.
        </Alerta>
        <div className="flex gap-2">
          <Link to="/decisoes" className="text-sm font-medium text-marca underline-offset-2 hover:underline">
            Ver a votação
          </Link>
          <Botao tamanho="sm" variante="discreto" onClick={aoConcluir}>Fechar</Botao>
        </div>
      </div>
    );
  }

  function submeter(e: FormEvent) {
    e.preventDefault();
    enviar.mutate();
  }

  return (
    <form onSubmit={submeter} className="flex flex-col gap-3">
      {enviar.isError && <Alerta tom="erro">{mensagemDoErro(enviar.error)}</Alerta>}
      <Campo
        rotulo={operacao === "reservar" ? "Quanto reservar" : "Quanto liberar"}
        type="number"
        step="0.01"
        min="0.01"
        required
        value={valor}
        onChange={(e) => setValor(e.target.value)}
        ajuda={
          operacao === "reservar"
            ? `Sai do saldo livre do caixa (${moeda(conta.livre)}).`
            : `Volta para o saldo livre. Reservado: ${moeda(projeto.reservado ?? 0)}.`
        }
      />
      <Campo
        rotulo="Motivo (opcional)"
        maxLength={200}
        value={motivo}
        onChange={(e) => setMotivo(e.target.value)}
      />
      {vaiAVotacao && (
        <Alerta tom="atencao">
          Acima de {moeda(limite ?? 0)} a reserva precisa de votação: ao enviar,
          abrimos uma decisão em vez de reservar.
        </Alerta>
      )}
      <div className="flex gap-2">
        <Botao tamanho="sm" type="submit" carregando={enviar.isPending}>
          {vaiAVotacao ? "Abrir votação" : operacao === "reservar" ? "Reservar" : "Liberar"}
        </Botao>
        <Botao tamanho="sm" variante="discreto" type="button" onClick={aoConcluir}>
          Cancelar
        </Botao>
      </div>
    </form>
  );
}

function HistoricoReservas({ projetoId }: { projetoId: string }) {
  const reservas = useQuery({
    queryKey: ["reservas", projetoId],
    queryFn: () => chamar<ReservaRead[]>(`/projetos/${projetoId}/reservas`),
  });

  if (reservas.isLoading) return null;
  if (!reservas.data?.length) {
    return <p className="mt-2 text-xs text-conteudo-fraco">Nada reservado ainda.</p>;
  }
  return (
    <ul className="mt-2 flex flex-col gap-1.5">
      {reservas.data.map((r) => {
        const positivo = Number(r.valor) > 0;
        return (
          <li key={r.id} className="flex items-start justify-between gap-2 text-xs">
            <span className="min-w-0 text-conteudo-sutil">
              {data(r.feita_em)} · {r.feita_por.nome}
              {r.decisao_id ? " · por votação" : ""}
              {r.motivo && <span className="block truncate text-conteudo-fraco">{r.motivo}</span>}
            </span>
            <span className={`numerico shrink-0 ${positivo ? "text-sucesso" : "text-conteudo-sutil"}`}>
              {positivo ? "+" : "−"} {moeda(Math.abs(Number(r.valor)))}
            </span>
          </li>
        );
      })}
    </ul>
  );
}
