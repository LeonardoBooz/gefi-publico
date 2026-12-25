import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";

import { chamar } from "../api/cliente";
import type { RegraRead } from "../api/tipos";
import { mensagemDoErro } from "../autenticacao/useSessao";
import { Alerta } from "../ui/Alerta";
import { Botao } from "../ui/Botao";
import { Cartao } from "../ui/Cartao";
import { Confirmar } from "../ui/Confirmar";
import { IconeMais } from "../ui/Icones";

/**
 * Os seis eixos de uma regra de decisão, em português.
 *
 * As descrições saem do que o código FAZ, ressalvas incluídas — quem
 * escolhe um método de apuração precisa saber onde ele falha, não só o
 * nome dele. "Borda" não diz nada; "favorece consenso, mas é sensível a
 * quantas opções existem" diz.
 */
const QUEM_VOTA = [
  { valor: "todos", rotulo: "Todos os membros" },
  { valor: "administradores", rotulo: "Só os administradores" },
] as const;

const METODOS = [
  {
    valor: "primeira_escolha",
    rotulo: "Primeira escolha",
    ajuda: "Conta só o topo de cada voto. Simples, mas pode eleger algo que a maioria rejeita.",
  },
  {
    valor: "borda",
    rotulo: "Pontos por posição (Borda)",
    ajuda: "Cada posição vale pontos. Favorece consenso, mas é sensível a quantas opções existem.",
  },
  {
    valor: "eliminacao_sucessiva",
    rotulo: "Eliminação sucessiva",
    ajuda: "Elimina a menos votada e redistribui até alguém passar de 50%. É o segundo turno, automatizado.",
  },
  {
    valor: "condorcet",
    rotulo: "Confronto direto (Condorcet)",
    ajuda: "Compara as opções par a par; vence quem ganha de todas. Pode não haver vencedora, e aí cai para Borda.",
  },
] as const;

const TIPOS = [
  {
    valor: "maioria_simples",
    rotulo: "Mais da metade precisa votar",
    ajuda: "Valida pela PARTICIPAÇÃO: mais da metade de quem pode votar precisa ter votado.",
  },
  {
    valor: "unanimidade",
    rotulo: "Unanimidade",
    ajuda: "Todo mundo que pode votar precisa ter votado, e todos com a mesma primeira escolha.",
  },
  {
    valor: "quorum_minimo",
    rotulo: "Um número mínimo de votos",
    ajuda: "Basta atingir a quantidade que você definir.",
  },
  {
    valor: "qualquer_um",
    rotulo: "Basta um voto",
    ajuda: "O primeiro voto já fecha. Útil para conta de uma pessoa só.",
  },
] as const;

const PRAZOS = [
  {
    valor: "rejeita",
    rotulo: "Rejeita a decisão",
    ajuda: "Passou do prazo sem atingir a condição, a proposta cai.",
  },
  {
    valor: "maioria_dos_votantes",
    rotulo: "Decide com quem votou",
    ajuda: "Dispensa a condição e apura com quem apareceu.",
  },
  {
    valor: "mantem_aberta",
    rotulo: "Continua aberta",
    ajuda: "Segue exigindo a condição normal; o prazo não força nada.",
  },
] as const;

type Formulario = {
  descricao: string;
  quem_vota: string;
  metodo_apuracao: string;
  tipo: string;
  quorum_minimo: string;
  ao_vencer_prazo: string;
  voto_anonimo: boolean;
};

const VAZIO: Formulario = {
  descricao: "",
  quem_vota: "todos",
  metodo_apuracao: "borda",
  tipo: "maioria_simples",
  quorum_minimo: "",
  ao_vencer_prazo: "rejeita",
  voto_anonimo: false,
};

export const chaveRegras = (contaId: string) => ["regras", contaId] as const;

/**
 * As regras de decisão desta conta, ao lado das predefinidas.
 *
 * As cinco do sistema cobrem os arranjos comuns e não se mexem: alterar
 * uma delas mudaria em silêncio como outras contas decidem. Quem precisa
 * de outro arranjo cria o seu.
 */
export function RegrasDaConta({ contaId }: { contaId: string }) {
  const [criando, setCriando] = useState(false);

  const regras = useQuery({
    queryKey: chaveRegras(contaId),
    queryFn: () => chamar<RegraRead[]>(`/contas/${contaId}/regras`),
  });

  const proprias = regras.data?.filter((r) => !r.predefinida) ?? [];
  const doSistema = regras.data?.filter((r) => r.predefinida) ?? [];

  return (
    <Cartao
      titulo="Regras de decisão"
      acao={
        <Botao
          tamanho="sm"
          variante={criando ? "secundario" : "primario"}
          icone={criando ? undefined : <IconeMais />}
          onClick={() => setCriando((v) => !v)}
        >
          {criando ? "Fechar" : "Nova"}
        </Botao>
      }
    >
      <p className="mb-4 text-sm text-conteudo-sutil">
        Como esta conta resolve uma votação. A regra escolhida em
        “Configurações da conta” vale para as decisões novas; cada decisão
        também pode usar outra.
      </p>

      {criando && (
        <div className="mb-4 border-b border-borda pb-4">
          <Editor contaId={contaId} aoConcluir={() => setCriando(false)} />
        </div>
      )}

      {regras.isError && (
        <Alerta tom="erro">{mensagemDoErro(regras.error)}</Alerta>
      )}

      {proprias.length > 0 && (
        <section className="mb-4">
          <h3 className="mb-2 text-xs font-medium text-conteudo-sutil">
            Desta conta
          </h3>
          <ul className="flex flex-col gap-2">
            {proprias.map((regra) => (
              <Propria key={regra.id} contaId={contaId} regra={regra} />
            ))}
          </ul>
        </section>
      )}

      <section>
        <h3 className="mb-2 text-xs font-medium text-conteudo-sutil">
          Sugeridas pelo sistema
        </h3>
        <ul className="flex flex-col gap-1.5">
          {doSistema.map((regra) => (
            <li key={regra.id} className="text-sm text-conteudo-sutil">
              {regra.descricao}
              <span className="ml-1.5 text-xs text-conteudo-fraco">
                · {resumir(regra)}
              </span>
            </li>
          ))}
        </ul>
        <p className="mt-2 text-xs text-conteudo-fraco">
          Servem a todas as contas e não podem ser alteradas.
        </p>
      </section>
    </Cartao>
  );
}

/** Uma linha com o essencial da regra, sem abrir o formulário. */
function resumir(regra: RegraRead): string {
  const quem = QUEM_VOTA.find((q) => q.valor === regra.quem_vota)?.rotulo ?? "";
  const metodo =
    METODOS.find((m) => m.valor === regra.metodo_apuracao)?.rotulo ?? "";
  const tipo = TIPOS.find((t) => t.valor === regra.tipo)?.rotulo ?? "";
  return [quem, metodo, tipo, regra.voto_anonimo ? "voto anônimo" : null]
    .filter(Boolean)
    .join(" · ")
    .toLowerCase();
}

function Propria({ contaId, regra }: { contaId: string; regra: RegraRead }) {
  const [editando, setEditando] = useState(false);
  const [confirmando, setConfirmando] = useState(false);
  const clienteQuery = useQueryClient();

  const remover = useMutation({
    mutationFn: () => chamar<void>(`/regras/${regra.id}`, { metodo: "DELETE" }),
    onSuccess: () => {
      setConfirmando(false);
      clienteQuery.invalidateQueries({ queryKey: chaveRegras(contaId) });
    },
  });

  return (
    <li className="rounded-lg border border-borda p-3">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="text-sm text-conteudo">{regra.descricao}</p>
          <p className="text-xs text-conteudo-fraco">{resumir(regra)}</p>
        </div>
        <Botao
          tamanho="sm"
          variante="discreto"
          onClick={() => setEditando((v) => !v)}
        >
          {editando ? "Fechar" : "Editar"}
        </Botao>
      </div>

      {editando && (
        <div className="mt-3 border-t border-borda pt-3">
          <Editor
            contaId={contaId}
            regra={regra}
            aoConcluir={() => setEditando(false)}
            aoRemover={() => setConfirmando(true)}
          />
        </div>
      )}

      <Confirmar
        aberto={confirmando}
        titulo={`Remover “${regra.descricao}”?`}
        confirmar="Remover"
        destrutivo
        carregando={remover.isPending}
        aoConfirmar={() => remover.mutate()}
        aoCancelar={() => {
          setConfirmando(false);
          remover.reset();
        }}
      >
        <p>
          Se a conta ou alguma decisão estiver usando esta regra, a remoção é
          recusada — troque quem a usa antes.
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

function Editor({
  contaId,
  regra,
  aoConcluir,
  aoRemover,
}: {
  contaId: string;
  regra?: RegraRead;
  aoConcluir: () => void;
  aoRemover?: () => void;
}) {
  const [form, setForm] = useState<Formulario>(
    regra
      ? {
          descricao: regra.descricao,
          quem_vota: regra.quem_vota,
          metodo_apuracao: regra.metodo_apuracao,
          tipo: regra.tipo,
          quorum_minimo: regra.quorum_minimo ? String(regra.quorum_minimo) : "",
          ao_vencer_prazo: regra.ao_vencer_prazo,
          voto_anonimo: regra.voto_anonimo,
        }
      : VAZIO,
  );
  const clienteQuery = useQueryClient();

  const salvar = useMutation({
    mutationFn: () => {
      const corpo = {
        descricao: form.descricao.trim(),
        quem_vota: form.quem_vota,
        metodo_apuracao: form.metodo_apuracao,
        tipo: form.tipo,
        // Só vai quando o tipo pede. Mandar sempre deixaria um número
        // preso na regra depois de trocar de tipo, e ele voltaria a valer
        // sozinho se alguém escolhesse quórum de novo.
        quorum_minimo:
          form.tipo === "quorum_minimo" ? Number(form.quorum_minimo) : null,
        ao_vencer_prazo: form.ao_vencer_prazo,
        voto_anonimo: form.voto_anonimo,
      };
      return regra
        ? chamar<RegraRead>(`/regras/${regra.id}`, { metodo: "PUT", corpo })
        : chamar<RegraRead>(`/contas/${contaId}/regras`, {
            metodo: "POST",
            corpo,
          });
    },
    onSuccess: () => {
      clienteQuery.invalidateQueries({ queryKey: chaveRegras(contaId) });
      aoConcluir();
    },
  });

  function mexer<C extends keyof Formulario>(campo: C, valor: Formulario[C]) {
    setForm((atual) => ({ ...atual, [campo]: valor }));
  }

  function enviar(evento: FormEvent) {
    evento.preventDefault();
    salvar.mutate();
  }

  const precisaQuorum = form.tipo === "quorum_minimo";
  const podeEnviar =
    form.descricao.trim().length >= 2 &&
    (!precisaQuorum || Number(form.quorum_minimo) >= 1);

  return (
    <form onSubmit={enviar} className="flex flex-col gap-4">
      {salvar.isError && (
        <Alerta tom="erro">{mensagemDoErro(salvar.error)}</Alerta>
      )}

      <label className="flex flex-col gap-1.5">
        <span className="text-xs font-medium text-conteudo">Nome da regra</span>
        <input
          value={form.descricao}
          autoFocus
          maxLength={50}
          placeholder="Ex.: Unanimidade da casa"
          onChange={(e) => mexer("descricao", e.target.value)}
          className="h-9 rounded-md border border-borda-forte bg-superficie px-3 text-sm text-conteudo placeholder:text-conteudo-fraco"
        />
      </label>

      <Eixo
        rotulo="Quem vota"
        opcoes={QUEM_VOTA}
        valor={form.quem_vota}
        aoMudar={(v) => mexer("quem_vota", v)}
      />

      <Eixo
        rotulo="Como se encontra a vencedora"
        opcoes={METODOS}
        valor={form.metodo_apuracao}
        aoMudar={(v) => mexer("metodo_apuracao", v)}
      />

      <Eixo
        rotulo="O que valida o resultado"
        opcoes={TIPOS}
        valor={form.tipo}
        aoMudar={(v) => mexer("tipo", v)}
      />

      {precisaQuorum && (
        <label className="flex flex-col gap-1.5">
          <span className="text-xs font-medium text-conteudo">
            Quantos votos, no mínimo
          </span>
          <input
            type="number"
            min={1}
            value={form.quorum_minimo}
            onChange={(e) => mexer("quorum_minimo", e.target.value)}
            className="h-9 w-24 rounded-md border border-borda-forte bg-superficie px-3 text-sm text-conteudo"
          />
        </label>
      )}

      <Eixo
        rotulo="Quando o prazo acaba"
        opcoes={PRAZOS}
        valor={form.ao_vencer_prazo}
        aoMudar={(v) => mexer("ao_vencer_prazo", v)}
      />

      <label className="flex items-start gap-2.5 text-sm">
        <input
          type="checkbox"
          checked={form.voto_anonimo}
          onChange={(e) => mexer("voto_anonimo", e.target.checked)}
          className="mt-0.5 size-4 shrink-0 accent-[var(--gefi-marca)]"
        />
        <span className="min-w-0">
          <span className="block text-conteudo">Voto anônimo</span>
          <span className="block text-xs text-conteudo-fraco">
            Esconde quem votou em quê. O sistema continua sabendo, para
            impedir voto duplicado — só não mostra.
          </span>
        </span>
      </label>

      <div className="flex flex-wrap items-center gap-2">
        <Botao
          type="submit"
          tamanho="sm"
          carregando={salvar.isPending}
          disabled={!podeEnviar}
        >
          {regra ? "Salvar" : "Criar regra"}
        </Botao>
        <Botao tamanho="sm" variante="discreto" onClick={aoConcluir}>
          Cancelar
        </Botao>
        {aoRemover && (
          <Botao
            tamanho="sm"
            variante="discreto"
            className="ml-auto text-perigo"
            onClick={aoRemover}
          >
            Remover
          </Botao>
        )}
      </div>
    </form>
  );
}

/** Um dos eixos da regra, com a explicação do que está selecionado. */
function Eixo({
  rotulo,
  opcoes,
  valor,
  aoMudar,
}: {
  rotulo: string;
  opcoes: readonly { valor: string; rotulo: string; ajuda?: string }[];
  valor: string;
  aoMudar: (v: string) => void;
}) {
  const escolhida = opcoes.find((o) => o.valor === valor);

  return (
    <div className="flex flex-col gap-1.5">
      <span className="text-xs font-medium text-conteudo">{rotulo}</span>
      <select
        value={valor}
        onChange={(e) => aoMudar(e.target.value)}
        className="h-9 rounded-md border border-borda-forte bg-superficie px-3 text-sm text-conteudo"
      >
        {opcoes.map((o) => (
          <option key={o.valor} value={o.valor}>
            {o.rotulo}
          </option>
        ))}
      </select>
      {/* A explicação do que está escolhido, e não de todas as opções: um
          parágrafo por item viraria um muro que ninguém lê. */}
      {escolhida?.ajuda && (
        <span className="text-xs text-conteudo-sutil">{escolhida.ajuda}</span>
      )}
    </div>
  );
}
