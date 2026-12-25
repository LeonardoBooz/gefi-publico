import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";

import { chamar } from "../api/cliente";
import type { ApoioConfig, ApoioRead, MeuApoio } from "../api/tipos";
import { CHAVE_SESSAO, mensagemDoErro } from "../autenticacao/useSessao";
import { moeda } from "../formato";
import { Alerta } from "../ui/Alerta";
import { Botao } from "../ui/Botao";
import { Cartao } from "../ui/Cartao";
import { IconeCheque } from "../ui/Icones";
import { SeloApoio } from "./Selo";

const CHAVE_MEU = ["apoio", "meu"];

/**
 * Apoiar o Gefi: escolher o valor, pagar o Pix e ver o reconhecimento.
 *
 * A tela pergunta ao servidor de tempos em tempos até o pagamento cair; o
 * servidor relê no Mercado Pago a cada pergunta. Voltando do Checkout Pro,
 * o `?apoio=` na URL retoma a espera do mesmo apoio.
 */
export function Apoiar() {
  const [busca] = useSearchParams();
  const [apoioId, setApoioId] = useState<string | null>(busca.get("apoio"));
  const clienteQuery = useQueryClient();

  const configuracao = useQuery({
    queryKey: ["apoio", "config"],
    queryFn: () => chamar<ApoioConfig>("/apoios/config"),
  });
  const meu = useQuery({ queryKey: CHAVE_MEU, queryFn: () => chamar<MeuApoio>("/apoios/meu") });

  const visibilidade = useMutation({
    mutationFn: (visivel: boolean) =>
      chamar<MeuApoio>("/apoios/visibilidade", { metodo: "PUT", corpo: { visivel } }),
    onSuccess: (dados) => {
      clienteQuery.setQueryData(CHAVE_MEU, dados);
      clienteQuery.invalidateQueries({ queryKey: CHAVE_SESSAO });
    },
  });

  const habilitado = configuracao.data?.habilitado;

  return (
    <div className="mx-auto flex max-w-4xl flex-col gap-6">
      <header>
        <h1 className="text-2xl font-semibold tracking-tight text-conteudo">Apoie o Gefi</h1>
        <p className="mt-1 text-sm text-conteudo-sutil">
          O Gefi é independente e gratuito. Servidor, domínio e e-mail têm custo: o seu apoio
          mantém o projeto no ar, e quem apoia ganha reconhecimento aqui dentro.
        </p>
      </header>

      {meu.data && (
        <Reconhecimento
          meu={meu.data}
          aoMudarVisibilidade={(v) => visibilidade.mutate(v)}
          mudando={visibilidade.isPending}
        />
      )}

      {configuracao.isSuccess && !habilitado && (
        <Alerta tom="info">O apoio financeiro ainda não está disponível. Volte em breve!</Alerta>
      )}

      {habilitado && configuracao.data &&
        (apoioId ? (
          <Pagamento
            apoioId={apoioId}
            aoTerminar={() => {
              setApoioId(null);
              window.history.replaceState(null, "", "/apoiar");
            }}
          />
        ) : (
          <EscolherValor configuracao={configuracao.data} aoCriar={(a) => setApoioId(a.id)} />
        ))}

      {meu.data && meu.data.historico.length > 0 && (
        <Cartao titulo="Seus apoios">
          <ul className="flex flex-col divide-y divide-borda">
            {meu.data.historico.map((a) => (
              <li key={a.id} className="flex items-center justify-between py-2 text-sm">
                <span className="text-conteudo-sutil">
                  {new Date(a.aprovado_em ?? a.criado_em).toLocaleDateString("pt-BR")}
                </span>
                <span className="numerico text-conteudo">{moeda(a.valor)}</span>
                <span
                  className={
                    a.situacao === "aprovado" ? "text-xs text-sucesso" : "text-xs text-conteudo-fraco"
                  }
                >
                  {{ aprovado: "confirmado", expirado: "expirou", recusado: "recusado", pendente: "aguardando" }[a.situacao]}
                </span>
              </li>
            ))}
          </ul>
        </Cartao>
      )}

      <p className="text-xs text-conteudo-fraco">
        Apoio voluntário, sem contrapartida comercial. O pagamento é processado pelo Mercado Pago,
        que recebe o seu e-mail para emitir o Pix. O Gefi não vê nem guarda dados bancários.
      </p>
    </div>
  );
}

function Reconhecimento({
  meu,
  aoMudarVisibilidade,
  mudando,
}: {
  meu: MeuApoio;
  aoMudarVisibilidade: (visivel: boolean) => void;
  mudando: boolean;
}) {
  const total = Number(meu.total);
  const proximoEm = meu.proximo ? Number(meu.proximo.a_partir_de) : 0;
  const base = meu.nivel ? Number(meu.nivel.a_partir_de) : 0;
  const progresso = meu.proximo ? Math.min(100, ((total - base) / (proximoEm - base)) * 100) : 100;

  return (
    <Cartao>
      <div className="grid gap-6 md:grid-cols-[1fr_1.2fr]">
        <div className="flex flex-col gap-3">
          <p className="text-xs font-medium tracking-wide text-conteudo-fraco uppercase">Seu nível</p>
          {meu.nivel ? (
            <div className="flex flex-col gap-2">
              <div>
                <SeloApoio nivel={meu.nivel.id} tamanho="lg" />
              </div>
              <p className="text-sm text-conteudo-sutil">{meu.nivel.descricao}</p>
            </div>
          ) : (
            <p className="text-sm text-conteudo-sutil">
              Você ainda não apoiou. Qualquer valor já vira o selo <strong>Cofrinho</strong>.
            </p>
          )}
          {meu.proximo && (
            <div>
              <div className="flex justify-between text-xs text-conteudo-fraco">
                <span>
                  Rumo a <strong className="text-conteudo">{meu.proximo.nome}</strong>
                </span>
                <span className="numerico">faltam {moeda(meu.falta_para_proximo ?? 0)}</span>
              </div>
              <div
                className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-fundo-sutil"
                role="progressbar"
                aria-valuenow={Math.round(progresso)}
                aria-valuemin={0}
                aria-valuemax={100}
                aria-label={`Progresso até ${meu.proximo.nome}`}
              >
                <div className="h-full rounded-full bg-marca" style={{ width: `${progresso}%` }} />
              </div>
            </div>
          )}
          <label className="mt-1 flex cursor-pointer items-center gap-2 text-sm text-conteudo-sutil">
            <input
              type="checkbox"
              checked={meu.visivel}
              disabled={mudando}
              onChange={(e) => aoMudarVisibilidade(e.target.checked)}
              className="accent-marca"
            />
            Mostrar meu selo para os outros e meu nome no mural de apoiadores
          </label>
        </div>

        <div>
          <p className="mb-2 text-xs font-medium tracking-wide text-conteudo-fraco uppercase">Conquistas</p>
          <ul className="grid gap-2 sm:grid-cols-2">
            {meu.conquistas.map((c) => (
              <li
                key={c.id}
                className={[
                  "rounded-lg border p-3",
                  c.conquistada ? "border-marca/40 bg-marca-fraca/40" : "border-borda opacity-60",
                ].join(" ")}
              >
                <p className="flex items-center gap-1.5 text-sm font-medium text-conteudo">
                  {c.conquistada ? <IconeCheque width="1em" height="1em" className="text-sucesso" /> : <span aria-hidden>🔒</span>}
                  {c.titulo}
                </p>
                <p className="mt-0.5 text-xs text-conteudo-sutil">{c.descricao}</p>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </Cartao>
  );
}

function EscolherValor({
  configuracao,
  aoCriar,
}: {
  configuracao: ApoioConfig;
  aoCriar: (apoio: ApoioRead) => void;
}) {
  const [valor, setValor] = useState(String(configuracao.sugeridos[1] ?? configuracao.minimo));
  const criar = useMutation({
    mutationFn: () => chamar<ApoioRead>("/apoios", { metodo: "POST", corpo: { valor } }),
    onSuccess: aoCriar,
  });

  function enviar(evento: FormEvent) {
    evento.preventDefault();
    criar.mutate();
  }

  return (
    <Cartao titulo="Quanto você quer apoiar?">
      <form onSubmit={enviar} className="flex flex-col gap-4">
        <div className="flex flex-wrap gap-2">
          {configuracao.sugeridos.map((v) => (
            <button
              key={v}
              type="button"
              onClick={() => setValor(String(v))}
              aria-pressed={Number(valor) === v}
              className={[
                "numerico h-10 rounded-md border px-4 text-sm font-medium",
                Number(valor) === v
                  ? "border-marca bg-marca text-marca-conteudo"
                  : "border-borda-forte bg-superficie text-conteudo hover:bg-superficie-sutil",
              ].join(" ")}
            >
              {moeda(v)}
            </button>
          ))}
          <label className="flex items-center gap-2 text-sm text-conteudo-sutil">
            outro:
            <input
              type="number"
              min={configuracao.minimo}
              max={configuracao.maximo}
              step="0.01"
              required
              value={valor}
              onChange={(e) => setValor(e.target.value)}
              aria-label="Outro valor"
              className="numerico h-10 w-28 rounded-md border border-borda-forte bg-superficie px-3 text-sm text-conteudo"
            />
          </label>
        </div>
        <p className="text-xs text-conteudo-fraco">
          Níveis pelo total apoiado:{" "}
          {configuracao.niveis.map((n, i) => (
            <span key={n.id}>
              {i > 0 && " · "}
              {n.nome} a partir de {moeda(n.a_partir_de)}
            </span>
          ))}
        </p>
        {criar.isError && <Alerta tom="erro">{mensagemDoErro(criar.error)}</Alerta>}
        <div>
          <Botao type="submit" carregando={criar.isPending}>
            Gerar Pix de {moeda(Number(valor) || 0)}
          </Botao>
        </div>
      </form>
    </Cartao>
  );
}

function Pagamento({ apoioId, aoTerminar }: { apoioId: string; aoTerminar: () => void }) {
  const clienteQuery = useQueryClient();
  const [copiado, setCopiado] = useState(false);
  const [agora, setAgora] = useState(() => Date.now());

  const apoio = useQuery({
    queryKey: ["apoio", apoioId],
    queryFn: () => chamar<ApoioRead>(`/apoios/${apoioId}`),
    // Pergunta enquanto espera; para quando o pagamento cai ou vence.
    refetchInterval: (consulta) => (consulta.state.data?.situacao === "pendente" ? 5000 : false),
  });
  const dados = apoio.data;

  useEffect(() => {
    const relogio = window.setInterval(() => setAgora(Date.now()), 1000);
    return () => window.clearInterval(relogio);
  }, []);

  useEffect(() => {
    if (dados?.situacao === "aprovado") {
      clienteQuery.invalidateQueries({ queryKey: CHAVE_MEU });
      clienteQuery.invalidateQueries({ queryKey: CHAVE_SESSAO });
      clienteQuery.invalidateQueries({ queryKey: ["apoio", "mural"] });
    }
  }, [dados?.situacao, clienteQuery]);

  if (apoio.isError) return <Alerta tom="erro">{mensagemDoErro(apoio.error)}</Alerta>;
  if (!dados) return <Cartao>Carregando o pagamento…</Cartao>;

  if (dados.situacao === "aprovado") {
    return (
      <Cartao>
        <div className="flex flex-col items-center gap-3 py-6 text-center">
          <span className="text-4xl" aria-hidden>
            🎉
          </span>
          <h2 className="text-xl font-semibold text-conteudo">Obrigado pelo apoio!</h2>
          <p className="text-sm text-conteudo-sutil">
            Recebemos {moeda(dados.valor)}. Seu nível e suas conquistas já foram atualizados.
          </p>
          <Botao variante="secundario" onClick={aoTerminar}>
            Apoiar de novo
          </Botao>
        </div>
      </Cartao>
    );
  }

  if (dados.situacao !== "pendente") {
    return (
      <Cartao>
        <div className="flex flex-col gap-3">
          <Alerta tom="info">
            {dados.situacao === "expirado"
              ? "O prazo desse Pix acabou sem pagamento. Nada foi cobrado."
              : "O pagamento não foi aprovado. Nada foi cobrado."}
          </Alerta>
          <div>
            <Botao onClick={aoTerminar}>Gerar outro</Botao>
          </div>
        </div>
      </Cartao>
    );
  }

  const restante = Math.max(0, new Date(dados.expira_em).getTime() - agora);
  const minutos = Math.floor(restante / 60000);
  const segundos = Math.floor((restante % 60000) / 1000);

  return (
    <Cartao titulo={`Pix de ${moeda(dados.valor)}`}>
      <div className="grid gap-6 md:grid-cols-[auto_1fr]">
        {dados.pix_qr_base64 && (
          <img
            src={`data:image/png;base64,${dados.pix_qr_base64}`}
            alt="QR code do Pix"
            width={220}
            height={220}
            className="mx-auto rounded-lg bg-white p-2"
          />
        )}
        <div className="flex flex-col gap-3">
          {dados.pix_copia_e_cola ? (
            <>
              <p className="text-sm text-conteudo-sutil">
                Abra o app do seu banco, escolha pagar com Pix e leia o QR code, ou copie o código:
              </p>
              <div className="flex gap-2">
                <input
                  readOnly
                  value={dados.pix_copia_e_cola}
                  aria-label="Pix copia e cola"
                  onFocus={(e) => e.target.select()}
                  className="h-10 min-w-0 flex-1 rounded-md border border-borda-forte bg-superficie-sutil px-3 font-mono text-xs text-conteudo"
                />
                <Botao
                  variante="secundario"
                  onClick={() =>
                    navigator.clipboard?.writeText(dados.pix_copia_e_cola ?? "").then(() => setCopiado(true))
                  }
                >
                  {copiado ? "Copiado" : "Copiar"}
                </Botao>
              </div>
            </>
          ) : (
            <p className="text-sm text-conteudo-sutil">
              Continue no Mercado Pago para pagar com Pix, cartão ou saldo.
            </p>
          )}
          <p className="flex items-center gap-2 text-sm text-conteudo">
            <span className="size-2 animate-pulse rounded-full bg-marca" aria-hidden />
            Aguardando o pagamento… expira em{" "}
            <span className="numerico">
              {minutos}:{String(segundos).padStart(2, "0")}
            </span>
          </p>
          {dados.checkout_url && (
            <a
              href={dados.checkout_url}
              className="text-sm font-medium text-marca underline"
              rel="noopener noreferrer"
            >
              {dados.pix_copia_e_cola ? "Prefere cartão? Pague no Mercado Pago" : "Pagar no Mercado Pago"}
            </a>
          )}
          <div>
            <Botao variante="discreto" tamanho="sm" onClick={aoTerminar}>
              Cancelar
            </Botao>
          </div>
        </div>
      </div>
    </Cartao>
  );
}
