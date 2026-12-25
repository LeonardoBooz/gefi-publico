import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";

import { Anexos, enviarArquivo } from "../anexos/Anexos";
import { Destravar } from "../cofre/Destravar";
import { ImagemInvalida } from "../perfil/imagem";
import { useCofre } from "../cofre/useCofre";
import { chamar } from "../api/cliente";
import type { ContaRead, ContribuicaoRead, OrigemPossivel, PagamentoRead } from "../api/tipos";
import { mensagemDoErro, useSessao } from "../autenticacao/useSessao";
import { data, moeda } from "../formato";
import { Alerta } from "../ui/Alerta";
import { Botao } from "../ui/Botao";
import { Campo } from "../ui/Campo";
import { Cartao } from "../ui/Cartao";

/**
 * A contribuição mensal do caixa, numa tela só, em três partes:
 *
 * - a SUA: quanto deve este mês, o botão de declarar e o histórico;
 * - a fila "a confirmar", só para a tesouraria;
 * - o quadro do mês: quem pagou e quem falta. É de todos, como os
 *   lançamentos: o dinheiro é do grupo.
 */

const MESES = [
  "janeiro", "fevereiro", "março", "abril", "maio", "junho",
  "julho", "agosto", "setembro", "outubro", "novembro", "dezembro",
];

/** "2026-12-01" → "Dezembro de 2026". Sem `new Date`: a data vem sem hora,
 * e lida como meia-noite UTC ela vira o dia anterior em Brasília. */
export function mesPorExtenso(iso: string): string {
  const [ano = 0, mes = 1] = iso.split("-").map(Number);
  const nome = MESES[mes - 1] ?? "";
  return `${nome.charAt(0).toUpperCase()}${nome.slice(1)} de ${ano}`;
}

function diaMes(iso: string): string {
  const [, mes, dia] = iso.split("-");
  return `${dia}/${mes}`;
}

function deslocarMes(iso: string, delta: number): string {
  const [ano = 0, mes = 1] = iso.split("-").map(Number);
  const total = ano * 12 + (mes - 1) + delta;
  return `${Math.floor(total / 12)}-${String((total % 12) + 1).padStart(2, "0")}-01`;
}

const SITUACAO: Record<string, { rotulo: string; classe: string }> = {
  em_dia: { rotulo: "Em dia", classe: "bg-sucesso-fraco text-sucesso" },
  aguardando: { rotulo: "Aguardando confirmação", classe: "bg-marca-fraca text-marca" },
  parcial: { rotulo: "Parcial", classe: "bg-alerta-fraco text-alerta" },
  atrasado: { rotulo: "Atrasado", classe: "bg-perigo-fraco text-perigo" },
  a_vencer: { rotulo: "A vencer", classe: "bg-fundo-sutil text-conteudo-sutil" },
};

function Selo({ situacao }: { situacao: string }) {
  const s = SITUACAO[situacao] ?? { rotulo: "A vencer", classe: "bg-fundo-sutil text-conteudo-sutil" };
  return (
    <span className={`whitespace-nowrap rounded-full px-2 py-0.5 text-[0.7rem] font-medium ${s.classe}`}>
      {s.rotulo}
    </span>
  );
}

function nome(p: { nome: string; ultimo_nome?: string | null }) {
  return `${p.nome} ${p.ultimo_nome ?? ""}`.trim();
}

export function Contribuicao({ conta }: { conta: ContaRead }) {
  const chave = ["contribuicoes", conta.id];

  const minhas = useQuery({
    queryKey: [...chave, "minhas"],
    queryFn: () => chamar<ContribuicaoRead[]>(`/contas/${conta.id}/contribuicoes/minhas`),
  });

  return (
    <Cartao
      titulo="Contribuição"
      acao={
        conta.contribuicao_valor != null && (
          <span className="text-xs text-conteudo-fraco">
            {moeda(conta.contribuicao_valor)} por mês · vence dia {conta.contribuicao_dia}
          </span>
        )
      }
    >
      <div className="flex flex-col gap-6">
        <Minha conta={conta} contribuicoes={minhas.data ?? []} carregando={minhas.isLoading} />
        {conta.posso_movimentar && <AConfirmar conta={conta} />}
        <Quadro conta={conta} />
      </div>
    </Cartao>
  );
}

function useRecarregar(contaId: string) {
  const clienteQuery = useQueryClient();
  return () => {
    clienteQuery.invalidateQueries({ queryKey: ["contribuicoes", contaId] });
    // A confirmação lança a entrada: saldo e lançamentos mudam.
    clienteQuery.invalidateQueries({ queryKey: ["conta", contaId] });
    clienteQuery.invalidateQueries({ queryKey: ["transacoes"] });
  };
}

// --- a minha ---------------------------------------------------------------

function Minha({
  conta,
  contribuicoes,
  carregando,
}: {
  conta: ContaRead;
  contribuicoes: ContribuicaoRead[];
  carregando: boolean;
}) {
  const [verTudo, setVerTudo] = useState(false);
  if (carregando) return null;
  if (contribuicoes.length === 0) {
    return (
      <p className="text-sm text-conteudo-sutil">
        Você ainda não tem contribuição a pagar neste caixa.
      </p>
    );
  }

  // Primeiro o que pede ação: em aberto, do mais antigo para o mais novo.
  const abertas = contribuicoes
    .filter((c) => c.situacao !== "em_dia")
    .sort((a, b) => a.competencia.localeCompare(b.competencia));
  const historico = contribuicoes.filter((c) => c.situacao === "em_dia");

  return (
    <section className="flex flex-col gap-3">
      <h3 className="text-sm font-medium text-conteudo">Sua contribuição</h3>
      {abertas.length === 0 && (
        <Alerta tom="sucesso">Tudo em dia. Obrigado!</Alerta>
      )}
      {abertas.map((c) => (
        <MinhaLinha key={c.id} conta={conta} contribuicao={c} />
      ))}
      {historico.length > 0 && (
        <div>
          <button
            type="button"
            onClick={() => setVerTudo((v) => !v)}
            className="text-xs text-conteudo-sutil underline-offset-2 hover:underline"
          >
            {verTudo ? "Esconder meses pagos" : `Ver ${historico.length} ${historico.length === 1 ? "mês pago" : "meses pagos"}`}
          </button>
          {verTudo && (
            <ul className="mt-2 flex flex-col gap-1.5">
              {historico.map((c) => (
                <li key={c.id} className="flex items-center justify-between gap-2 text-sm">
                  <span className="text-conteudo-sutil">{mesPorExtenso(c.competencia)}</span>
                  <span className="flex items-center gap-2">
                    <span className="text-conteudo">{moeda(c.valor_confirmado)}</span>
                    <Selo situacao={c.situacao} />
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </section>
  );
}

function MinhaLinha({ conta, contribuicao: c }: { conta: ContaRead; contribuicao: ContribuicaoRead }) {
  const [declarando, setDeclarando] = useState(false);
  const contestado = [...c.pagamentos].reverse().find((p) => p.situacao === "contestado");
  const declarado = c.pagamentos.find((p) => p.situacao === "declarado");
  const pendente = Boolean(declarado);

  return (
    <div className="rounded-lg border border-borda p-3">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <p className="text-sm font-medium text-conteudo">{mesPorExtenso(c.competencia)}</p>
          <p className="text-xs text-conteudo-fraco">
            Falta {moeda(c.falta)} de {moeda(c.valor_devido)} · vence {diaMes(c.vencimento)}
          </p>
        </div>
        <Selo situacao={c.situacao} />
      </div>

      {contestado && !pendente && (
        <p className="mt-2 rounded-md bg-perigo-fraco p-2 text-xs text-perigo">
          Pagamento de {moeda(contestado.valor_declarado)} contestado: “{contestado.motivo}”
        </p>
      )}

      {declarado && (
        <div className="mt-3 border-t border-borda pt-3">
          <p className="mb-2 text-xs text-conteudo-sutil">
            {moeda(declarado.valor_declarado)} declarado, aguardando a tesouraria. Comprovante (só
            você e a tesouraria veem):
          </p>
          <Anexos
            caminho={`/contas/${conta.id}/pagamentos/${declarado.id}`}
            editavel
            tipos={["imagem", "documento"]}
            rotuloAdicionar="Anexar comprovante"
          />
        </div>
      )}

      {declarando ? (
        <Declarar
          conta={conta}
          contribuicao={c}
          aoConcluir={() => setDeclarando(false)}
        />
      ) : (
        !pendente && (
          <div className="mt-3">
            <Botao tamanho="sm" onClick={() => setDeclarando(true)}>
              Declarar pagamento
            </Botao>
          </div>
        )
      )}
    </div>
  );
}

function Declarar({
  conta,
  contribuicao,
  aoConcluir,
  jaRecebido = false,
}: {
  conta: ContaRead;
  contribuicao: ContribuicaoRead;
  aoConcluir: () => void;
  jaRecebido?: boolean;
}) {
  const [valor, setValor] = useState(String(Number(contribuicao.falta).toFixed(2)));
  const [observacao, setObservacao] = useState("");
  const [origemId, setOrigemId] = useState("");
  const [arquivo, setArquivo] = useState<File | null>(null);
  const [aviso, setAviso] = useState("");
  const cofre = useCofre();
  const recarregar = useRecarregar(conta.id);
  const { usuario } = useSessao();
  // Só quem deve aponta de onde o dinheiro saiu: é a conta pessoal dela.
  const propria = usuario?.id === contribuicao.usuario.id;

  const origens = useQuery({
    queryKey: ["contribuicao", contribuicao.id, "origens"],
    queryFn: () =>
      chamar<OrigemPossivel[]>(`/contas/${conta.id}/contribuicoes/${contribuicao.id}/origens`),
    enabled: propria,
  });

  // O comprovante vai depois do pagamento existir. Se só ele falhar, a
  // declaração já está feita: avisa e deixa anexar de novo pela linha do mês.
  const enviar = useMutation({
    mutationFn: async () => {
      const pagamento = await chamar<PagamentoRead>(
        `/contas/${conta.id}/contribuicoes/${contribuicao.id}/pagamentos`,
        {
          metodo: "POST",
          corpo: { valor, observacao, ja_recebido: jaRecebido, origem_id: origemId || null },
        },
      );
      if (arquivo) {
        try {
          await enviarArquivo(
            `/contas/${conta.id}/pagamentos/${pagamento.id}`,
            arquivo,
            cofre.privada,
            "Comprovante",
          );
        } catch (erro) {
          return `Pagamento declarado, mas o comprovante não foi: ${erro instanceof ImagemInvalida ? erro.message : mensagemDoErro(erro)}`;
        }
      }
      return "";
    },
    onSuccess: (problema) => {
      recarregar();
      if (problema) setAviso(problema);
      else aoConcluir();
    },
  });

  function submeter(e: FormEvent) {
    e.preventDefault();
    enviar.mutate();
  }

  return (
    <form onSubmit={submeter} className="mt-3 flex flex-col gap-3 border-t border-borda pt-3">
      {enviar.isError && <Alerta tom="erro">{mensagemDoErro(enviar.error)}</Alerta>}
      <Campo
        rotulo={jaRecebido ? "Valor recebido" : "Quanto você pagou"}
        type="number"
        step="0.01"
        min="0.01"
        required
        value={valor}
        onChange={(e) => setValor(e.target.value)}
      />
      <Campo
        rotulo="Observação (opcional)"
        maxLength={200}
        placeholder={jaRecebido ? "Em dinheiro, na reunião" : "PIX feito em 05/12"}
        value={observacao}
        onChange={(e) => setObservacao(e.target.value)}
      />
      {propria && (
        <label className="flex flex-col gap-1.5">
          <span className="text-sm font-medium text-conteudo">De onde saiu o dinheiro</span>
          <select
            value={origemId}
            onChange={(e) => {
              setOrigemId(e.target.value);
              const escolhida = origens.data?.find((o) => o.id === e.target.value);
              if (escolhida) setValor(Number(escolhida.valor).toFixed(2));
            }}
            className="h-10 rounded-md border border-borda-forte bg-superficie px-3 text-sm text-conteudo"
          >
            <option value="">Ainda não lancei: o Gefi registra a saída em Minhas finanças</option>
            {(origens.data ?? []).map((o) => (
              <option key={o.id} value={o.id}>
                {data(o.data)} · {o.descricao} · {moeda(o.valor)}
              </option>
            ))}
          </select>
          <span className="text-xs text-conteudo-fraco">
            {origemId
              ? "Esse lançamento passa a ser a origem do pagamento. Nada novo é criado."
              : "Ao confirmar, a saída entra em Minhas finanças. Se o extrato trouxer o mesmo débito depois, ele é reconhecido, sem duplicar."}
          </span>
        </label>
      )}
      <label className="flex flex-col gap-1.5">
        <span className="text-sm font-medium text-conteudo">
          {jaRecebido ? "Recibo (opcional)" : "Comprovante (opcional)"}
        </span>
        <input
          type="file"
          accept="image/png,image/jpeg,image/webp,application/pdf"
          onChange={(e) => setArquivo(e.target.files?.[0] ?? null)}
          className="text-sm text-conteudo-sutil file:mr-3 file:rounded-md file:border file:border-borda-forte file:bg-superficie file:px-3 file:py-1.5 file:text-conteudo"
        />
        <span className="text-xs text-conteudo-fraco">
          Foto ou PDF do Pix, da transferência ou do recibo. Cifrado no seu aparelho: só você e a
          tesouraria abrem.
        </span>
      </label>
      {arquivo && (
        <Destravar motivo="O comprovante é cifrado antes de sair do seu aparelho." />
      )}
      {aviso && <Alerta tom="atencao">{aviso}</Alerta>}
      {!jaRecebido && (
        <p className="text-xs text-conteudo-fraco">
          A tesouraria confere no extrato do caixa e confirma. Só então entra no saldo.
        </p>
      )}
      <div className="flex gap-2">
        <Botao
          tamanho="sm"
          type="submit"
          carregando={enviar.isPending}
          disabled={Boolean(arquivo) && cofre.estado !== "aberto"}
        >
          {jaRecebido ? "Registrar" : "Declarar"}
        </Botao>
        <Botao tamanho="sm" variante="secundario" type="button" onClick={aoConcluir}>
          Cancelar
        </Botao>
      </div>
    </form>
  );
}

// --- a fila da tesouraria --------------------------------------------------

function AConfirmar({ conta }: { conta: ContaRead }) {
  const fila = useQuery({
    queryKey: ["contribuicoes", conta.id, "fila"],
    queryFn: () => chamar<PagamentoRead[]>(`/contas/${conta.id}/pagamentos`),
  });

  if (!fila.data?.length) return null;

  return (
    <section className="flex flex-col gap-3">
      <h3 className="text-sm font-medium text-conteudo">
        A confirmar <span className="text-conteudo-fraco">({fila.data.length})</span>
      </h3>
      {fila.data.map((p) => (
        <Conferir key={p.id} conta={conta} pagamento={p} />
      ))}
    </section>
  );
}

function Conferir({ conta, pagamento: p }: { conta: ContaRead; pagamento: PagamentoRead }) {
  const { usuario } = useSessao();
  const [modo, setModo] = useState<"nada" | "confirmar" | "contestar">("nada");
  const [valor, setValor] = useState(String(Number(p.valor_declarado).toFixed(2)));
  const [motivo, setMotivo] = useState("");
  const recarregar = useRecarregar(conta.id);
  const proprio = p.devedor.id === usuario?.id;

  const conferir = useMutation({
    mutationFn: (acao: "confirmar" | "contestar") =>
      chamar<PagamentoRead>(`/contas/${conta.id}/pagamentos/${p.id}/${acao}`, {
        metodo: "POST",
        corpo: acao === "confirmar" ? { valor_recebido: valor } : { motivo },
      }),
    onSuccess: recarregar,
  });

  function submeter(e: FormEvent) {
    e.preventDefault();
    if (modo !== "nada") conferir.mutate(modo);
  }

  return (
    <div className="rounded-lg border border-borda p-3">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="text-sm text-conteudo">
            <strong className="font-medium">{nome(p.devedor)}</strong> declarou{" "}
            <strong className="font-medium">{moeda(p.valor_declarado)}</strong>
          </p>
          <p className="text-xs text-conteudo-fraco">{mesPorExtenso(p.competencia)}</p>
          {p.observacao && (
            <p className="mt-1 text-xs text-conteudo-sutil">“{p.observacao}”</p>
          )}
          {p.comprovantes === 0 && (
            <p className="mt-1 text-xs text-conteudo-fraco">Sem comprovante anexado.</p>
          )}
        </div>
        {modo === "nada" && (
          <div className="flex gap-2">
            <Botao tamanho="sm" onClick={() => setModo("confirmar")}>Confirmar</Botao>
            <Botao tamanho="sm" variante="secundario" onClick={() => setModo("contestar")}>
              Contestar
            </Botao>
          </div>
        )}
      </div>

      {p.comprovantes > 0 && (
        <div className="mt-3">
          <Anexos caminho={`/contas/${conta.id}/pagamentos/${p.id}`} editavel={false} />
        </div>
      )}

      {modo !== "nada" && (
        <form onSubmit={submeter} className="mt-3 flex flex-col gap-3 border-t border-borda pt-3">
          {conferir.isError && <Alerta tom="erro">{mensagemDoErro(conferir.error)}</Alerta>}
          {modo === "confirmar" ? (
            <>
              <Campo
                rotulo="Valor que caiu no caixa"
                type="number"
                step="0.01"
                min="0.01"
                required
                value={valor}
                onChange={(e) => setValor(e.target.value)}
              />
              <p className="text-xs text-conteudo-fraco">
                Confirmar lança esta entrada no caixa.
                {proprio && " Como o pagamento é seu, ficará marcado como autoconfirmado para todos verem."}
              </p>
            </>
          ) : (
            <Campo
              rotulo="Por que contestar"
              required
              minLength={3}
              maxLength={200}
              placeholder="Não encontrei no extrato"
              value={motivo}
              onChange={(e) => setMotivo(e.target.value)}
            />
          )}
          <div className="flex gap-2">
            <Botao
              tamanho="sm"
              type="submit"
              variante={modo === "contestar" ? "perigo" : "primario"}
              carregando={conferir.isPending}
            >
              {modo === "confirmar" ? "Confirmar recebimento" : "Contestar"}
            </Botao>
            <Botao tamanho="sm" variante="secundario" type="button" onClick={() => setModo("nada")}>
              Voltar
            </Botao>
          </div>
        </form>
      )}
    </div>
  );
}

// --- o quadro do mês -------------------------------------------------------

function mesAtual(): string {
  // Em Brasília, como o servidor: virar o mês às 21h no fuso UTC confundiria.
  const agora = new Date(Date.now() - 3 * 60 * 60 * 1000);
  return `${agora.getUTCFullYear()}-${String(agora.getUTCMonth() + 1).padStart(2, "0")}-01`;
}

function Quadro({ conta }: { conta: ContaRead }) {
  const [competencia, setCompetencia] = useState(mesAtual);
  const quadro = useQuery({
    queryKey: ["contribuicoes", conta.id, "quadro", competencia],
    queryFn: () =>
      chamar<ContribuicaoRead[]>(`/contas/${conta.id}/contribuicoes?competencia=${competencia}`),
  });
  const linhas = quadro.data ?? [];
  const pagos = linhas.filter((c) => c.situacao === "em_dia").length;
  const arrecadado = linhas.reduce((t, c) => t + Number(c.valor_confirmado), 0);
  const esperado = linhas.reduce((t, c) => t + Number(c.valor_devido), 0);

  return (
    <section className="flex flex-col gap-3">
      <div className="flex items-center justify-between gap-2">
        <h3 className="text-sm font-medium text-conteudo">Quadro do mês</h3>
        <div className="flex items-center gap-1">
          <Botao tamanho="sm" variante="discreto" aria-label="Mês anterior" onClick={() => setCompetencia((c) => deslocarMes(c, -1))}>
            ‹
          </Botao>
          <span className="min-w-36 text-center text-sm text-conteudo-sutil">
            {mesPorExtenso(competencia)}
          </span>
          <Botao
            tamanho="sm"
            variante="discreto"
            aria-label="Próximo mês"
            disabled={competencia >= mesAtual()}
            onClick={() => setCompetencia((c) => deslocarMes(c, 1))}
          >
            ›
          </Botao>
        </div>
      </div>

      {linhas.length === 0 ? (
        <p className="text-sm text-conteudo-sutil">Nenhuma cobrança neste mês.</p>
      ) : (
        <>
          <p className="text-xs text-conteudo-fraco">
            {pagos} de {linhas.length} em dia · {moeda(arrecadado)} de {moeda(esperado)} confirmados
          </p>
          <ul className="flex flex-col gap-2">
            {linhas.map((c) => (
              <LinhaDoQuadro key={c.id} conta={conta} contribuicao={c} />
            ))}
          </ul>
        </>
      )}
    </section>
  );
}

function LinhaDoQuadro({ conta, contribuicao: c }: { conta: ContaRead; contribuicao: ContribuicaoRead }) {
  const [registrando, setRegistrando] = useState(false);
  const autoconfirmado = c.pagamentos.some((p) => p.autoconfirmado);

  return (
    <li className="rounded-lg border border-borda px-3 py-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-sm text-conteudo">{nome(c.usuario)}</span>
        <span className="flex items-center gap-2">
          {c.situacao !== "em_dia" && Number(c.falta) < Number(c.valor_devido) && (
            <span className="text-xs text-conteudo-fraco">falta {moeda(c.falta)}</span>
          )}
          {autoconfirmado && (
            <span className="rounded-full bg-alerta-fraco px-2 py-0.5 text-[0.7rem] text-alerta" title="Confirmado pela própria pessoa">
              Autoconfirmado
            </span>
          )}
          <Selo situacao={c.situacao} />
          {/* Com declaração na fila, o caminho é conferir ela: registrar
              outro pagamento lançaria o mesmo dinheiro duas vezes. */}
          {conta.posso_movimentar && c.situacao !== "em_dia" && c.situacao !== "aguardando" && !registrando && (
            <Botao tamanho="sm" variante="discreto" onClick={() => setRegistrando(true)}>
              Registrar recebido
            </Botao>
          )}
          {conta.posso_movimentar && c.situacao === "aguardando" && (
            <span className="text-xs text-conteudo-fraco">Declaração na fila acima</span>
          )}
        </span>
      </div>
      {registrando && (
        <Declarar conta={conta} contribuicao={c} jaRecebido aoConcluir={() => setRegistrando(false)} />
      )}
    </li>
  );
}
