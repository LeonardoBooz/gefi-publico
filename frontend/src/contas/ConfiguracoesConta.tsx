import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { useNavigate } from "react-router-dom";

import { chamar } from "../api/cliente";
import type { ContaRead, RegraRead } from "../api/tipos";
import { mensagemDoErro } from "../autenticacao/useSessao";
import { CHAVE_CONTAS } from "./useContas";
import { moeda } from "../formato";
import { Alerta } from "../ui/Alerta";
import { Botao } from "../ui/Botao";
import { Campo } from "../ui/Campo";
import { Cartao } from "../ui/Cartao";
import { Confirmar } from "../ui/Confirmar";

/**
 * As configurações que a conta sempre teve e ninguém conseguia mexer.
 *
 * `PUT /contas/{id}` aceita seis campos; a interface mandava só o nome na
 * criação e nunca mais tocava neles. Aqui ficam a política de lançamento
 * ("só a tesouraria" ou "todos"), o comportamento dos projetos e a regra
 * de decisão padrão.
 *
 * Fica recolhido: é ajuste que se faz uma vez, não parte do uso diário.
 */
export function ConfiguracoesConta({ conta }: { conta: ContaRead }) {
  const [aberto, setAberto] = useState(false);

  return (
    <Cartao
      titulo="Configurações da conta"
      acao={
        <Botao
          tamanho="sm"
          variante="discreto"
          onClick={() => setAberto((v) => !v)}
        >
          {aberto ? "Fechar" : "Ajustar"}
        </Botao>
      }
    >
      {aberto ? (
        <Formulario conta={conta} />
      ) : (
        <Resumo conta={conta} />
      )}
    </Cartao>
  );
}

/** O estado atual em uma linha, para não ter de abrir o painel só para ver. */
function Resumo({ conta }: { conta: ContaRead }) {
  const itens = [
    ...(conta.tipo === "pessoal"
      ? []
      : [
          conta.quem_lanca === "todos"
            ? "Qualquer membro lança entradas e saídas"
            : "Só a tesouraria lança entradas e saídas",
        ]),
    ...(conta.tipo === "pessoal"
      ? []
      : [
          conta.contribuicao_valor != null
            ? `Contribuição de ${moeda(conta.contribuicao_valor)} por mês, vencendo dia ${conta.contribuicao_dia}`
            : "Sem contribuição mensal",
          conta.reserva_votacao_acima != null
            ? `Reserva em projeto acima de ${moeda(conta.reserva_votacao_acima)} passa por votação`
            : "A tesouraria reserva em projetos sem votação",
        ]),
    conta.exige_alvo_para_concluir
      ? "Projeto só conclui com o alvo inteiro reservado"
      : "Projeto conclui a qualquer momento",
    conta.ao_exceder_reservado === "bloqueia"
      ? "Compra acima do reservado é recusada"
      : "Compra acima do reservado puxa do saldo livre",
  ];

  return (
    <ul className="flex flex-col gap-1.5 text-sm text-conteudo-sutil">
      {itens.map((texto) => (
        <li key={texto}>{texto}</li>
      ))}
    </ul>
  );
}

function Formulario({ conta }: { conta: ContaRead }) {
  const [nome, setNome] = useState(conta.nome);
  const [quemLanca, setQuemLanca] = useState(conta.quem_lanca);
  const [limitaReserva, setLimitaReserva] = useState(conta.reserva_votacao_acima != null);
  const [limiteReserva, setLimiteReserva] = useState(
    conta.reserva_votacao_acima != null ? String(Number(conta.reserva_votacao_acima).toFixed(2)) : "",
  );
  const [cobra, setCobra] = useState(conta.contribuicao_valor != null);
  const [valorContrib, setValorContrib] = useState(
    conta.contribuicao_valor != null ? String(Number(conta.contribuicao_valor).toFixed(2)) : "",
  );
  const [diaContrib, setDiaContrib] = useState(String(conta.contribuicao_dia ?? 10));
  // <input type="month"> fala "AAAA-MM"; a API guarda o dia 1.
  const [inicioContrib, setInicioContrib] = useState(
    (conta.contribuicao_inicio ?? new Date().toISOString()).slice(0, 7),
  );
  const [exigeAlvo, setExigeAlvo] = useState(conta.exige_alvo_para_concluir);
  const [aoExceder, setAoExceder] = useState(conta.ao_exceder_reservado);
  const [regraId, setRegraId] = useState(conta.regras_decisao_id ?? "");
  const [salvo, setSalvo] = useState(false);
  const clienteQuery = useQueryClient();

  const regras = useQuery({
    queryKey: ["regras", conta.id],
    queryFn: () => chamar<RegraRead[]>(`/contas/${conta.id}/regras`),
  });

  const salvar = useMutation({
    mutationFn: () =>
      chamar<ContaRead>(`/contas/${conta.id}`, {
        metodo: "PUT",
        corpo: {
          nome,
          quem_lanca: quemLanca,
          ...(conta.tipo === "pessoal"
            ? {}
            : cobra
              ? {
                  contribuicao_valor: valorContrib,
                  contribuicao_dia: Number(diaContrib),
                  contribuicao_inicio: `${inicioContrib}-01`,
                }
              : { contribuicao_valor: null }),
          ...(conta.tipo === "pessoal"
            ? {}
            : { reserva_votacao_acima: limitaReserva ? limiteReserva : null }),
          exige_alvo_para_concluir: exigeAlvo,
          ao_exceder_reservado: aoExceder,
          regras_decisao_id: regraId || null,
        },
      }),
    onSuccess: () => {
      clienteQuery.invalidateQueries({ queryKey: ["conta", conta.id] });
      clienteQuery.invalidateQueries({ queryKey: CHAVE_CONTAS });
      clienteQuery.invalidateQueries({ queryKey: ["contribuicoes", conta.id] });
      setSalvo(true);
    },
  });

  function enviar(evento: FormEvent) {
    evento.preventDefault();
    setSalvo(false);
    salvar.mutate();
  }

  const mudou =
    nome !== conta.nome ||
    quemLanca !== conta.quem_lanca ||
    limitaReserva !== (conta.reserva_votacao_acima != null) ||
    (limitaReserva && Number(limiteReserva) !== Number(conta.reserva_votacao_acima)) ||
    cobra !== (conta.contribuicao_valor != null) ||
    (cobra &&
      (Number(valorContrib) !== Number(conta.contribuicao_valor) ||
        Number(diaContrib) !== conta.contribuicao_dia ||
        `${inicioContrib}-01` !== conta.contribuicao_inicio)) ||
    exigeAlvo !== conta.exige_alvo_para_concluir ||
    aoExceder !== conta.ao_exceder_reservado ||
    regraId !== (conta.regras_decisao_id ?? "");

  return (
    <form onSubmit={enviar} className="flex flex-col gap-5">
      {salvar.isError && (
        <Alerta tom="erro">{mensagemDoErro(salvar.error)}</Alerta>
      )}
      {salvo && !mudou && <Alerta tom="sucesso">Configurações salvas.</Alerta>}

      <Campo
        rotulo="Nome"
        required
        minLength={2}
        maxLength={50}
        value={nome}
        onChange={(e) => setNome(e.target.value)}
      />

      {/* Na pessoal só há o dono: não há a quem restringir. */}
      {conta.tipo !== "pessoal" && (
        <Escolha
          rotulo="Quem lança entradas e saídas"
          ajuda="Tesoureiros e administradores sempre lançam. A escolha é se os membros comuns também lançam."
          valor={quemLanca}
          aoMudar={setQuemLanca}
          opcoes={[
            { valor: "tesouraria", rotulo: "Só a tesouraria" },
            { valor: "todos", rotulo: "Todos os membros" },
          ]}
        />
      )}

      {conta.tipo !== "pessoal" && (
        <fieldset className="flex flex-col gap-3 rounded-lg border border-borda p-3">
          <label className="flex items-start gap-2.5 text-sm">
            <input
              type="checkbox"
              checked={limitaReserva}
              onChange={(e) => setLimitaReserva(e.target.checked)}
              className="mt-0.5 size-4 shrink-0 accent-[var(--gefi-marca)]"
            />
            <span className="min-w-0">
              <span className="block text-conteudo">Reservas grandes passam por votação</span>
              <span className="block text-xs text-conteudo-fraco">
                Até o limite, a tesouraria reserva direto. Acima, o pedido vira uma
                decisão do grupo, e a aprovação faz a reserva.
              </span>
            </span>
          </label>
          {limitaReserva && (
            <Campo
              rotulo="Votação acima de"
              type="number"
              step="0.01"
              min="0.01"
              required
              value={limiteReserva}
              onChange={(e) => setLimiteReserva(e.target.value)}
            />
          )}
        </fieldset>
      )}

      {conta.tipo !== "pessoal" && (
        <fieldset className="flex flex-col gap-3 rounded-lg border border-borda p-3">
          <label className="flex items-start gap-2.5 text-sm">
            <input
              type="checkbox"
              checked={cobra}
              onChange={(e) => setCobra(e.target.checked)}
              className="mt-0.5 size-4 shrink-0 accent-[var(--gefi-marca)]"
            />
            <span className="min-w-0">
              <span className="block text-conteudo">Cobrar contribuição mensal</span>
              <span className="block text-xs text-conteudo-fraco">
                Todos pagam o mesmo valor, inclusive tesouraria e administração. Cada um
                declara o que pagou e a tesouraria confirma.
              </span>
            </span>
          </label>
          {cobra && (
            <div className="grid gap-3 sm:grid-cols-3">
              <Campo
                rotulo="Valor por mês"
                type="number"
                step="0.01"
                min="0.01"
                required
                value={valorContrib}
                onChange={(e) => setValorContrib(e.target.value)}
              />
              <Campo
                rotulo="Vence no dia"
                type="number"
                min="1"
                max="28"
                required
                value={diaContrib}
                onChange={(e) => setDiaContrib(e.target.value)}
              />
              <Campo
                rotulo="A partir de"
                type="month"
                required
                value={inicioContrib}
                onChange={(e) => setInicioContrib(e.target.value)}
              />
            </div>
          )}
        </fieldset>
      )}

      <Escolha
        rotulo="Compra acima do que estava reservado"
        ajuda="Sobra sempre volta para o livre; o que se configura aqui é o excesso."
        valor={aoExceder}
        aoMudar={setAoExceder}
        opcoes={[
          { valor: "usa_livre", rotulo: "Puxa do saldo livre" },
          { valor: "bloqueia", rotulo: "Recusa e exige nova decisão" },
        ]}
      />

      <label className="flex items-start gap-2.5 text-sm">
        <input
          type="checkbox"
          checked={exigeAlvo}
          onChange={(e) => setExigeAlvo(e.target.checked)}
          className="mt-0.5 size-4 shrink-0 accent-[var(--gefi-marca)]"
        />
        <span className="min-w-0">
          <span className="block text-conteudo">
            Só concluir projeto com o valor alvo inteiro reservado
          </span>
          <span className="block text-xs text-conteudo-fraco">
            Impede registrar a compra antes de o grupo ter guardado tudo.
          </span>
        </span>
      </label>

      <label className="flex flex-col gap-1.5">
        <span className="text-sm font-medium text-conteudo">
          Regra de decisão padrão
        </span>
        <select
          value={regraId}
          onChange={(e) => setRegraId(e.target.value)}
          className="h-10 rounded-md border border-borda-forte bg-superficie px-3 text-sm text-conteudo"
        >
          <option value="">
            Padrão do sistema (todos votam, maioria simples)
          </option>
          {regras.data?.map((regra) => (
            <option key={regra.id} value={regra.id}>
              {regra.descricao}
              {regra.predefinida ? "" : " (desta conta)"}
            </option>
          ))}
        </select>
        <span className="text-xs text-conteudo-sutil">
          Vale para as decisões novas que não escolherem uma própria.
        </span>
      </label>

      <div>
        <Botao type="submit" carregando={salvar.isPending} disabled={!mudou}>
          Salvar
        </Botao>
      </div>

      <div className="border-t border-borda pt-5">
        {/* A pessoal só vai embora junto com o usuário. */}
        {conta.tipo !== "pessoal" && <Remover conta={conta} />}
      </div>
    </form>
  );
}

function Escolha<T extends string>({
  rotulo,
  ajuda,
  valor,
  aoMudar,
  opcoes,
}: {
  rotulo: string;
  ajuda?: string;
  valor: T;
  aoMudar: (v: T) => void;
  opcoes: { valor: T; rotulo: string }[];
}) {
  return (
    <div className="flex flex-col gap-1.5">
      <span className="text-sm font-medium text-conteudo">{rotulo}</span>
      {/* Dois botões lado a lado em vez de um <select>: são duas opções
          com consequências diferentes, e o que está valendo precisa ficar
          visível sem abrir nada. */}
      <div role="radiogroup" aria-label={rotulo} className="grid gap-2 sm:grid-cols-2">
        {opcoes.map((opcao) => (
          <button
            key={opcao.valor}
            type="button"
            role="radio"
            aria-checked={valor === opcao.valor}
            onClick={() => aoMudar(opcao.valor)}
            className={[
              "h-10 rounded-md border px-3 text-sm font-medium transition-colors",
              valor === opcao.valor
                ? "border-marca bg-marca-fraca text-marca"
                : "border-borda text-conteudo-sutil hover:border-borda-forte",
            ].join(" ")}
          >
            {opcao.rotulo}
          </button>
        ))}
      </div>
      {ajuda && <span className="text-xs text-conteudo-sutil">{ajuda}</span>}
    </div>
  );
}

function Remover({ conta }: { conta: ContaRead }) {
  const [confirmando, setConfirmando] = useState(false);
  const navegar = useNavigate();
  const clienteQuery = useQueryClient();

  const remover = useMutation({
    mutationFn: () => chamar<void>(`/contas/${conta.id}`, { metodo: "DELETE" }),
    onSuccess: () => {
      clienteQuery.invalidateQueries({ queryKey: CHAVE_CONTAS });
      navegar("/contas", { replace: true });
    },
  });

  return (
    <>
      <p className="text-sm text-conteudo-sutil">
        Apagar a conta remove os membros, os projetos e as decisões dela.
        Conta com lançamentos não pode ser apagada — o histórico financeiro
        não se descarta por engano.
      </p>
      <div className="mt-3">
        <Botao variante="perigo" onClick={() => setConfirmando(true)}>
          Apagar esta conta
        </Botao>
      </div>

      <Confirmar
        aberto={confirmando}
        titulo={`Apagar ${conta.nome}?`}
        confirmar="Apagar"
        destrutivo
        carregando={remover.isPending}
        aoConfirmar={() => remover.mutate()}
        aoCancelar={() => {
          setConfirmando(false);
          remover.reset();
        }}
      >
        <p>
          Todos os membros perdem o acesso, e os projetos e decisões desta
          conta são apagados. Não dá para desfazer.
        </p>
        {remover.isError && (
          <div className="mt-3">
            <Alerta tom="erro">{mensagemDoErro(remover.error)}</Alerta>
          </div>
        )}
      </Confirmar>
    </>
  );
}
