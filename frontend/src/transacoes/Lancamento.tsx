import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";

import { chamar } from "../api/cliente";
import { Link } from "react-router-dom";

import { Anexos } from "../anexos/Anexos";
import { Conversa } from "../comentarios/Conversa";
import { IconeBalao, IconeClipe } from "../ui/Icones";

import type { DepositoRead, TransacaoRead } from "../api/tipos";
import { mensagemDoErro } from "../autenticacao/useSessao";
import { data, moeda, moedaComSinal } from "../formato";
import { Alerta } from "../ui/Alerta";
import { Botao } from "../ui/Botao";
import { Campo } from "../ui/Campo";
import { Confirmar } from "../ui/Confirmar";
import { SeletorDeCategoria, SeloCategoria } from "./SeletorDeCategoria";

/** `yyyy-mm-dd` no fuso local — o que o input de data espera. */
function paraInput(iso: string): string {
  const momento = new Date(iso);
  momento.setMinutes(momento.getMinutes() - momento.getTimezoneOffset());
  return momento.toISOString().slice(0, 10);
}

export function Lancamento({
  transacao,
  contaId,
}: {
  transacao: TransacaoRead;
  /** Conta do lançamento, para o seletor de categoria saber o que oferecer. */
  contaId?: string;
}) {
  const [aberto, setAberto] = useState(false);
  const [confirmandoRemocao, setConfirmandoRemocao] = useState(false);
  const clienteQuery = useQueryClient();

  const recarregar = () => {
    clienteQuery.invalidateQueries({ queryKey: ["transacoes"] });
    clienteQuery.invalidateQueries({ queryKey: ["contas"] });
  };

  const remover = useMutation({
    mutationFn: () =>
      chamar<void>(`/transacoes/${transacao.id}`, { metodo: "DELETE" }),
    onSuccess: () => {
      setConfirmandoRemocao(false);
      recarregar();
    },
  });

  return (
    <li className="border-b border-borda last:border-0">
      {/* A linha inteira abre a edição. Antes só havia um botão de remover
          aparecendo no hover — perto demais de um clique acidental para
          uma ação sem volta. */}
      <button
        type="button"
        onClick={() => setAberto((v) => !v)}
        aria-expanded={aberto}
        className="flex w-full items-center justify-between gap-4 py-3 text-left transition-colors hover:bg-fundo-sutil"
      >
        <span className="min-w-0">
          <span className="block truncate text-sm font-medium text-conteudo">
            {transacao.descricao}
          </span>
          <span className="mt-0.5 flex flex-wrap items-center gap-1.5 text-xs text-conteudo-fraco">
            <span>
              {data(transacao.data_efetivacao)}
              {transacao.origem !== "manual" && ` · ${transacao.origem}`}
            </span>
            {transacao.categoria_nome && (
              <SeloCategoria nome={transacao.categoria_nome} icone={transacao.categoria_icone} />
            )}
            {transacao.anexos > 0 && (
              <span
                className="inline-flex items-center gap-0.5 text-conteudo-sutil"
                title={`${transacao.anexos} ${transacao.anexos === 1 ? "anexo" : "anexos"}`}
              >
                <IconeClipe width="0.9em" height="0.9em" aria-hidden />
                {transacao.anexos}
              </span>
            )}
            {transacao.comentarios > 0 && (
              <span
                className="inline-flex items-center gap-0.5 text-conteudo-sutil"
                title={`${transacao.comentarios} ${transacao.comentarios === 1 ? "comentário" : "comentários"}`}
              >
                <IconeBalao width="0.9em" height="0.9em" aria-hidden />
                {transacao.comentarios}
              </span>
            )}
            {transacao.deposito_nome && (
              <span className="rounded-full bg-marca-fraca px-2 py-0.5 text-[0.7rem] text-marca">
                {transacao.deposito_movimento === "resgate" ? "resgate de" : "aporte em"}{" "}
                {transacao.deposito_nome}
              </span>
            )}
            {/* Sem isto o campo seria só escrita: a pessoa registra a
                previsão de devolução e nunca mais a vê. */}
            {transacao.data_retorno && (
              <span className="rounded-full bg-realce-fraco px-2 py-0.5 text-[0.7rem] text-realce">
                volta até {data(transacao.data_retorno)}
              </span>
            )}
          </span>
        </span>

        {/* Verde e vermelho aqui são semânticos: distinguem entrada de
            saída, que é a informação principal da linha. */}
        <span
          className={`numerico shrink-0 text-sm font-medium ${
            transacao.credito ? "text-sucesso" : "text-perigo"
          }`}
        >
          {moedaComSinal(transacao.valor, transacao.credito)}
        </span>
      </button>

      {aberto && (
        <div className="flex flex-col gap-3 pb-4">
          <div className="rounded-lg bg-fundo-sutil p-3">
            <p className="mb-2 text-sm font-medium text-conteudo">Comprovantes</p>
            <Anexos
              caminho={`/transacoes/${transacao.id}`}
              editavel
              tipos={["imagem", "documento", "link"]}
              rotuloAdicionar="Anexar foto, PDF ou link"
              aoMudar={() => clienteQuery.invalidateQueries({ queryKey: ["transacoes"] })}
            />
          </div>
          <div className="rounded-lg bg-fundo-sutil p-3">
            <p className="mb-2 text-sm font-medium text-conteudo">Conversa</p>
            <Conversa
              caminho={`/transacoes/${transacao.id}`}
              aoMudar={() => clienteQuery.invalidateQueries({ queryKey: ["transacoes"] })}
            />
          </div>
          <VinculoDeposito transacao={transacao} aoVincular={recarregar} />
          <Edicao
            transacao={transacao}
            contaId={contaId}
            aoSalvar={() => {
              setAberto(false);
              recarregar();
            }}
            aoRemover={() => setConfirmandoRemocao(true)}
          />
        </div>
      )}

      <Confirmar
        aberto={confirmandoRemocao}
        titulo="Remover este lançamento?"
        confirmar="Remover"
        destrutivo
        carregando={remover.isPending}
        aoConfirmar={() => remover.mutate()}
        aoCancelar={() => setConfirmandoRemocao(false)}
      >
        <p>
          <strong className="text-conteudo">{transacao.descricao}</strong>,{" "}
          {moeda(transacao.valor)} em {data(transacao.data_efetivacao)}.
        </p>
        <p className="mt-2">
          O saldo da conta é recalculado a partir dos lançamentos, então ele
          muda junto. Não dá para desfazer.
        </p>
        {remover.isError && (
          <div className="mt-3">
            <Alerta tom="erro">{mensagemDoErro(remover.error)}</Alerta>
          </div>
        )}
      </Confirmar>
    </li>
  );
}

function Edicao({
  transacao,
  contaId,
  aoSalvar,
  aoRemover,
}: {
  transacao: TransacaoRead;
  contaId?: string;
  aoSalvar: () => void;
  aoRemover: () => void;
}) {
  const [descricao, setDescricao] = useState(transacao.descricao);
  const [valor, setValor] = useState(String(transacao.valor));
  const [credito, setCredito] = useState(transacao.credito);
  const [quando, setQuando] = useState(paraInput(transacao.data_efetivacao));
  const [categoriaId, setCategoriaId] = useState(transacao.categoria_id ?? "");
  const [retorno, setRetorno] = useState(
    transacao.data_retorno ? paraInput(transacao.data_retorno) : "",
  );

  const salvar = useMutation({
    mutationFn: () =>
      chamar<TransacaoRead>(`/transacoes/${transacao.id}`, {
        metodo: "PUT",
        corpo: {
          descricao,
          valor,
          credito,
          categoria_id: categoriaId || null,
          data_retorno: retorno
            ? new Date(`${retorno}T12:00:00`).toISOString()
            : null,
          // Meio-dia: evita que a conversão de fuso jogue o lançamento
          // para o dia vizinho.
          data_efetivacao: new Date(`${quando}T12:00:00`).toISOString(),
        },
      }),
    onSuccess: aoSalvar,
  });

  function enviar(evento: FormEvent) {
    evento.preventDefault();
    salvar.mutate();
  }

  return (
    <form
      onSubmit={enviar}
      className="flex flex-col gap-3 rounded-lg bg-fundo-sutil p-4"
    >
      {salvar.isError && (
        <Alerta tom="erro">{mensagemDoErro(salvar.error)}</Alerta>
      )}

      <div role="radiogroup" aria-label="Tipo" className="grid grid-cols-2 gap-2">
        {[
          { valor: false, rotulo: "Saída", cor: "text-perigo" },
          { valor: true, rotulo: "Entrada", cor: "text-sucesso" },
        ].map((opcao) => (
          <button
            key={opcao.rotulo}
            type="button"
            role="radio"
            aria-checked={credito === opcao.valor}
            onClick={() => {
              setCredito(opcao.valor);
              // A categoria não atravessa a virada: a API recusa
              // "Salário" numa saída.
              setCategoriaId("");
            }}
            className={[
              "h-9 rounded-md border text-sm font-medium transition-colors",
              credito === opcao.valor
                ? `border-borda-forte bg-superficie ${opcao.cor}`
                : "border-borda text-conteudo-sutil hover:border-borda-forte",
            ].join(" ")}
          >
            {opcao.rotulo}
          </button>
        ))}
      </div>

      <Campo
        rotulo="Descrição"
        required
        maxLength={50}
        value={descricao}
        onChange={(e) => setDescricao(e.target.value)}
      />

      <div className="grid grid-cols-2 gap-3">
        <Campo
          rotulo="Valor"
          type="number"
          step="0.01"
          min="0.01"
          required
          value={valor}
          onChange={(e) => setValor(e.target.value)}
        />
        <Campo
          rotulo="Data"
          type="date"
          required
          value={quando}
          onChange={(e) => setQuando(e.target.value)}
        />
      </div>

      <Campo
        rotulo="Devolução prevista para"
        type="date"
        min={quando}
        ajuda="Opcional. Não muda o saldo."
        value={retorno}
        onChange={(e) => setRetorno(e.target.value)}
      />

      {contaId && (
        <SeletorDeCategoria
          compacto
          contaId={contaId}
          credito={credito}
          valor={categoriaId}
          aoMudar={setCategoriaId}
        />
      )}

      <div className="flex flex-wrap items-center gap-2">
        <Botao type="submit" tamanho="sm" carregando={salvar.isPending}>
          Salvar
        </Botao>
        {/* Longe do "Salvar" e com rótulo explícito, porque o próximo
            passo é a caixa de confirmação. */}
        <Botao
          tamanho="sm"
          variante="discreto"
          onClick={aoRemover}
          className="ml-auto text-perigo"
        >
          Remover lançamento
        </Botao>
      </div>
    </form>
  );
}

/**
 * Marcar o lançamento como aporte (saída) ou resgate (entrada) de um
 * depósito: o débito automático da cooperativa para a cota de capital, a
 * aplicação programada. Desfazer é pelo depósito, onde fica o histórico.
 */
function VinculoDeposito({
  transacao,
  aoVincular,
}: {
  transacao: TransacaoRead;
  aoVincular: () => void;
}) {
  const [depositoId, setDepositoId] = useState("");
  const clienteQuery = useQueryClient();
  const depositos = useQuery({
    queryKey: ["depositos"],
    queryFn: () => chamar<DepositoRead[]>("/depositos"),
    enabled: !transacao.deposito_id,
  });
  const tipo = transacao.credito ? "resgate" : "aporte";

  const vincular = useMutation({
    mutationFn: () =>
      chamar<DepositoRead>(`/depositos/${depositoId}/movimentos`, {
        metodo: "POST",
        corpo: { tipo, origem_id: transacao.id },
      }),
    onSuccess: () => {
      clienteQuery.invalidateQueries({ queryKey: ["depositos"] });
      aoVincular();
    },
  });

  if (transacao.deposito_id) {
    return (
      <p className="rounded-lg bg-fundo-sutil p-3 text-sm text-conteudo-sutil">
        Este lançamento é {tipo === "resgate" ? "um resgate de" : "um aporte em"}{" "}
        <strong className="text-conteudo">{transacao.deposito_nome}</strong>. Para desfazer, vá
        ao{" "}
        <Link to="/depositos" className="font-medium text-marca underline">
          depósito
        </Link>
        .
      </p>
    );
  }

  const elegiveis = (depositos.data ?? []).filter(
    (d) => d.conta_id === transacao.conta_id && d.posso_movimentar,
  );
  if (elegiveis.length === 0) return null;

  return (
    <div className="flex flex-col gap-2 rounded-lg bg-fundo-sutil p-3">
      <label className="flex flex-col gap-1.5">
        <span className="text-sm font-medium text-conteudo">
          {transacao.credito
            ? "Este dinheiro veio de um depósito? Marque como resgate"
            : "Este dinheiro foi para um depósito? Marque como aporte"}
        </span>
        <div className="flex flex-wrap gap-2">
          <select
            value={depositoId}
            onChange={(e) => setDepositoId(e.target.value)}
            aria-label="Depósito"
            className={[
              "h-9 min-w-0 flex-1 rounded-md border border-borda-forte bg-superficie px-3 text-sm",
              depositoId ? "text-conteudo" : "text-conteudo-fraco",
            ].join(" ")}
          >
            <option value="">Escolha o depósito…</option>
            {elegiveis.map((d) => (
              <option key={d.id} value={d.id} className="text-conteudo">
                {d.nome} · {moeda(d.saldo)}
              </option>
            ))}
          </select>
          <Botao
            tamanho="sm"
            variante="secundario"
            disabled={!depositoId}
            carregando={vincular.isPending}
            onClick={() => vincular.mutate()}
          >
            {transacao.credito ? "Marcar como resgate" : "Marcar como aporte"}
          </Botao>
        </div>
      </label>
      {vincular.isError && <Alerta tom="erro">{mensagemDoErro(vincular.error)}</Alerta>}
    </div>
  );
}
