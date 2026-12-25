import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  createContext,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type FormEvent,
  type ReactNode,
} from "react";
import { Link, useMatch } from "react-router-dom";

import { chamar } from "../api/cliente";
import type { ConversaRead, ConversaResumo, MensagemRead } from "../api/tipos";
import { mensagemDoErro } from "../autenticacao/useSessao";
import { useContaPessoal, useContas } from "../contas/useContas";
import { desde } from "../formato";
import { Alerta } from "../ui/Alerta";
import { IconeEnviar, IconeFaisca, IconeFechar, IconeHistorico, IconeMais } from "../ui/Icones";
import { Mascote } from "../ui/Marca";

/**
 * O painel de conversa com o Gefi.
 *
 * Abre de qualquer tela e já sabe onde a pessoa está: dentro de um caixa
 * (ou em Minhas finanças), a conversa nasce focada nele, e as respostas
 * falam só dele. A pessoa pode trocar para "tudo" antes de perguntar.
 *
 * A conversa só é criada no servidor na primeira pergunta: abrir e fechar
 * o painel não deixa conversas vazias para trás.
 */

type Painel = {
  aberto: boolean;
  abrir: (pergunta?: string) => void;
  fechar: () => void;
};

const ContextoPainel = createContext<Painel | null>(null);

export function usePainelGefi(): Painel {
  const painel = useContext(ContextoPainel);
  if (!painel) throw new Error("usePainelGefi fora do ProvedorPainelGefi");
  return painel;
}

export function ProvedorPainelGefi({ children }: { children: ReactNode }) {
  const [aberto, setAberto] = useState(false);
  const [pendente, setPendente] = useState<string | null>(null);
  const painel = useMemo<Painel>(
    () => ({
      aberto,
      abrir: (pergunta) => {
        setPendente(pergunta ?? null);
        setAberto(true);
      },
      fechar: () => setAberto(false),
    }),
    [aberto],
  );
  return (
    <ContextoPainel.Provider value={painel}>
      {children}
      {aberto && <PainelGefi pendente={pendente} aoConsumir={() => setPendente(null)} />}
    </ContextoPainel.Provider>
  );
}

/** O caixa da tela atual, se houver: é o foco sugerido da conversa. */
function useCaixaDaTela(): { id: string; nome: string } | null {
  const caixa = useMatch("/contas/:contaId");
  const pessoal = useMatch("/minhas-financas");
  const contas = useContas();
  const minha = useContaPessoal();
  const id = caixa?.params.contaId ?? (pessoal ? minha.data?.id : undefined);
  if (!id) return null;
  const nome = contas.data?.find((c) => c.id === id)?.nome ?? minha.data?.nome ?? "este caixa";
  return { id, nome };
}

export function BotaoGefi() {
  const { aberto, abrir } = usePainelGefi();
  if (aberto) return null;
  return (
    <button
      type="button"
      data-tutorial="perguntar-gefi"
      onClick={() => abrir()}
      className={[
        // Acima do botão de reporte, que ocupa o canto.
        "saltar group fixed right-4 bottom-16 z-30 flex items-center gap-2 rounded-full",
        "bg-marca px-4 py-2.5 text-sm font-medium text-marca-conteudo shadow-cartao",
        "transition-[background-color,transform,box-shadow] duration-300 ease-[var(--gefi-curva-mola)]",
        "hover:-translate-y-0.5 hover:bg-marca-forte hover:shadow-flutuante active:scale-95",
      ].join(" ")}
    >
      <span className="-my-1 -ml-2 grid size-8 place-items-center overflow-hidden rounded-full bg-superficie">
        <Mascote pose="rosto" exibido={32} className="size-8 transition-transform duration-300 ease-[var(--gefi-curva-mola)] group-hover:-rotate-12 group-hover:scale-110" />
      </span>
      Perguntar ao Gefi
    </button>
  );
}

function PainelGefi({ pendente, aoConsumir }: { pendente: string | null; aoConsumir: () => void }) {
  const { fechar } = usePainelGefi();
  const clienteQuery = useQueryClient();
  const caixa = useCaixaDaTela();
  const contas = useContas();
  const minha = useContaPessoal();
  const nomeDa = (id: string) =>
    contas.data?.find((c) => c.id === id)?.nome ?? (minha.data?.id === id ? minha.data.nome : "um caixa");
  const [focado, setFocado] = useState(true);
  const [conversaId, setConversaId] = useState<string | null>(null);
  const [historico, setHistorico] = useState(false);
  const [texto, setTexto] = useState("");
  const fim = useRef<HTMLDivElement>(null);
  const campo = useRef<HTMLTextAreaElement>(null);

  const foco = focado ? caixa : null;

  const conversa = useQuery({
    queryKey: ["inteligencia", "conversa", conversaId],
    queryFn: () => chamar<ConversaRead>(`/inteligencia/conversas/${conversaId}`),
    enabled: conversaId !== null,
  });
  // As sugestões iniciais vêm da API; sem conversa ainda, uma lista
  // provisória igual à do servidor evita um painel vazio.
  const sugestoesIniciais = conversa.data?.sugestoes_iniciais ?? SUGESTOES_INICIAIS;
  const mensagens = conversa.data?.mensagens ?? [];

  const enviar = useMutation({
    mutationFn: async (pergunta: string) => {
      let id = conversaId;
      if (id === null) {
        const nova = await chamar<ConversaRead>("/inteligencia/conversas", {
          metodo: "POST",
          corpo: { conta_id: foco?.id ?? null },
        });
        id = nova.id;
        clienteQuery.setQueryData(["inteligencia", "conversa", id], nova);
        setConversaId(id);
      }
      const novas = await chamar<MensagemRead[]>(`/inteligencia/conversas/${id}/mensagens`, {
        metodo: "POST",
        corpo: { texto: pergunta },
      });
      return { id, novas };
    },
    onSuccess: ({ id, novas }) => {
      clienteQuery.setQueryData<ConversaRead>(["inteligencia", "conversa", id], (atual) =>
        atual ? { ...atual, mensagens: [...atual.mensagens, ...novas] } : atual,
      );
      clienteQuery.invalidateQueries({ queryKey: ["inteligencia", "conversas"] });
    },
  });

  const perguntar = (pergunta: string) => {
    const limpa = pergunta.trim();
    if (!limpa || enviar.isPending) return;
    setTexto("");
    enviar.mutate(limpa);
  };

  // Pergunta vinda de fora (um cartão de insight, por exemplo).
  useEffect(() => {
    if (pendente) {
      perguntar(pendente);
      aoConsumir();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pendente]);

  useEffect(() => {
    fim.current?.scrollIntoView({ block: "end" });
  }, [mensagens.length, enviar.isPending]);

  useEffect(() => {
    campo.current?.focus();
    const aoTeclar = (e: KeyboardEvent) => e.key === "Escape" && fechar();
    window.addEventListener("keydown", aoTeclar);
    return () => window.removeEventListener("keydown", aoTeclar);
  }, [fechar]);

  const novaConversa = () => {
    setConversaId(null);
    setHistorico(false);
    enviar.reset();
    campo.current?.focus();
  };

  const aoEnviar = (e: FormEvent) => {
    e.preventDefault();
    perguntar(texto);
  };

  const emAndamento = enviar.isPending ? enviar.variables : null;
  const ultima = mensagens[mensagens.length - 1];
  const sugestoes = ultima?.autor === "gefi" ? ultima.sugestoes : mensagens.length ? [] : sugestoesIniciais;
  // O foco de uma conversa já começada é o dela, não o da tela.
  const focoExibido = conversa.data
    ? conversa.data.conta_id
      ? { id: conversa.data.conta_id, nome: nomeDa(conversa.data.conta_id) }
      : null
    : foco;

  return (
    <>
      <button
        type="button"
        aria-label="Fechar o Gefi"
        onClick={fechar}
        className="aparecer fixed inset-0 z-40 bg-black/30 backdrop-blur-[2px] sm:hidden"
      />
      <aside
        role="dialog"
        aria-label="Conversa com o Gefi"
        className="da-direita fixed inset-y-0 right-0 z-50 flex w-full flex-col border-l border-borda bg-superficie shadow-cartao sm:w-[26rem]"
      >
        <header className="flex items-center gap-2 border-b border-borda px-4 py-3">
          <Mascote pose="rosto" exibido={36} className="size-9" />
          <div className="min-w-0 flex-1">
            <p className="text-sm font-semibold text-conteudo">Gefi</p>
            <p className="truncate text-xs text-conteudo-fraco">
              {focoExibido ? `Falando de ${focoExibido.nome}` : "Falando de tudo o que você vê"}
            </p>
          </div>
          <BotaoIcone rotulo="Conversas anteriores" ativo={historico} onClick={() => setHistorico((v) => !v)}>
            <IconeHistorico />
          </BotaoIcone>
          <BotaoIcone rotulo="Nova conversa" onClick={novaConversa}>
            <IconeMais />
          </BotaoIcone>
          <BotaoIcone rotulo="Fechar" onClick={fechar}>
            <IconeFechar />
          </BotaoIcone>
        </header>

        {historico ? (
          <Historico
            atual={conversaId}
            aoEscolher={(id) => {
              setConversaId(id);
              setHistorico(false);
            }}
            aoApagar={(id) => id === conversaId && novaConversa()}
          />
        ) : (
          <div className="flex-1 overflow-y-auto px-4 py-4">
            {mensagens.length === 0 && !emAndamento && (
              <BoasVindas
                caixa={conversaId ? null : caixa}
                focado={focado}
                aoTrocarFoco={() => setFocado((v) => !v)}
              />
            )}
            <ul className="flex flex-col gap-3">
              {mensagens.map((m) => (
                <li key={m.id} className="surgir">
                  <Balao mensagem={m} aoNavegar={() => window.innerWidth < 640 && fechar()} />
                </li>
              ))}
              {emAndamento && (
                <>
                  <li>
                    <BalaoPessoa texto={emAndamento} />
                  </li>
                  <li className="flex items-center gap-2 text-sm text-conteudo-fraco">
                    <IconeFaisca className="animate-pulse text-marca" /> Olhando os seus dados…
                  </li>
                </>
              )}
            </ul>
            {enviar.isError && (
              <div className="mt-3">
                <Alerta tom="erro">{mensagemDoErro(enviar.error)}</Alerta>
              </div>
            )}
            <div ref={fim} />
          </div>
        )}

        {!historico && (
          <footer className="border-t border-borda px-4 pt-3 pb-4">
            {sugestoes.length > 0 && !enviar.isPending && (
              <div className="mb-3 flex flex-wrap gap-1.5">
                {sugestoes.map((s) => (
                  <button
                    key={s}
                    type="button"
                    onClick={() => perguntar(s)}
                    className="rounded-full border border-borda-forte px-3 py-1 text-xs text-conteudo-sutil transition-colors hover:border-marca hover:text-marca"
                  >
                    {s}
                  </button>
                ))}
              </div>
            )}
            <form onSubmit={aoEnviar} className="flex items-end gap-2">
              <textarea
                ref={campo}
                value={texto}
                onChange={(e) => setTexto(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    perguntar(texto);
                  }
                }}
                rows={1}
                maxLength={1000}
                placeholder="Pergunte sobre o seu dinheiro…"
                aria-label="Sua pergunta"
                className="max-h-32 min-h-10 flex-1 resize-none rounded-lg border border-borda-forte bg-fundo px-3 py-2 text-sm text-conteudo placeholder:text-conteudo-fraco focus:border-marca focus:outline-none"
              />
              <button
                type="submit"
                aria-label="Enviar"
                disabled={!texto.trim() || enviar.isPending}
                className="flex size-10 shrink-0 items-center justify-center rounded-lg bg-marca text-marca-conteudo transition-colors hover:bg-marca-forte disabled:opacity-40"
              >
                <IconeEnviar />
              </button>
            </form>
            <p className="mt-2 flex justify-between text-[0.7rem] text-conteudo-fraco">
              <span>O Gefi só lê. Não lança, não move dinheiro, não vota.</span>
              <Link to="/inteligencia" onClick={fechar} className="underline hover:text-conteudo">
                Conexões
              </Link>
            </p>
          </footer>
        )}
      </aside>
    </>
  );
}

const SUGESTOES_INICIAIS = [
  "Qual é o meu saldo?",
  "Onde gastei mais este mês?",
  "Tenho contribuição para pagar?",
  "O que você me recomenda?",
];

function BoasVindas({
  caixa,
  focado,
  aoTrocarFoco,
}: {
  caixa: { id: string; nome: string } | null;
  focado: boolean;
  aoTrocarFoco: () => void;
}) {
  return (
    <div className="mb-4 rounded-xl bg-superficie-sutil p-4">
      <Mascote pose="saudacao" exibido={96} className="mascote-vivo mx-auto mb-2 size-24" />
      <p className="text-sm font-medium text-conteudo">Oi! Como posso ajudar?</p>
      <p className="mt-1 text-sm text-conteudo-sutil">
        Eu olho os seus lançamentos, projetos, contribuições e decisões e respondo com os
        números de verdade.
      </p>
      {caixa && (
        <label className="mt-3 flex cursor-pointer items-center gap-2 text-xs text-conteudo-sutil">
          <input type="checkbox" checked={focado} onChange={aoTrocarFoco} className="accent-marca" />
          Falar só de <strong className="font-medium text-conteudo">{caixa.nome}</strong>
        </label>
      )}
    </div>
  );
}

function BalaoPessoa({ texto }: { texto: string }) {
  return (
    <div className="ml-10 rounded-2xl rounded-br-md bg-marca px-3.5 py-2 text-sm whitespace-pre-line text-marca-conteudo">
      {texto}
    </div>
  );
}

function Balao({ mensagem: m, aoNavegar }: { mensagem: MensagemRead; aoNavegar: () => void }) {
  if (m.autor === "pessoa") return <BalaoPessoa texto={m.texto} />;
  return (
    <div className="mr-6">
      <div className="rounded-2xl rounded-bl-md bg-superficie-sutil px-3.5 py-2.5 text-sm whitespace-pre-line text-conteudo">
        {m.texto}
      </div>
      {m.provedor === "ia" && (
        <p className="mt-1 px-1 text-[0.7rem] text-conteudo-fraco">Respondido por IA (Claude) · confira os números no app</p>
      )}
      {m.acoes.length > 0 && (
        <div className="mt-1.5 flex flex-wrap gap-1.5">
          {m.acoes.map((a) => (
            <Link
              key={a.link + a.rotulo}
              to={a.link}
              onClick={aoNavegar}
              className="rounded-md bg-marca-fraca px-2.5 py-1 text-xs font-medium text-marca hover:underline"
            >
              {a.rotulo} →
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}

function Historico({
  atual,
  aoEscolher,
  aoApagar,
}: {
  atual: string | null;
  aoEscolher: (id: string) => void;
  aoApagar: (id: string) => void;
}) {
  const clienteQuery = useQueryClient();
  const conversas = useQuery({
    queryKey: ["inteligencia", "conversas"],
    queryFn: () => chamar<ConversaResumo[]>("/inteligencia/conversas"),
  });
  const apagar = useMutation({
    mutationFn: (id: string) => chamar<void>(`/inteligencia/conversas/${id}`, { metodo: "DELETE" }),
    onSuccess: (_, id) => {
      aoApagar(id);
      clienteQuery.invalidateQueries({ queryKey: ["inteligencia", "conversas"] });
    },
  });

  return (
    <div className="flex-1 overflow-y-auto px-2 py-3">
      <p className="px-2 pb-2 text-xs font-medium text-conteudo-fraco">Conversas anteriores</p>
      {conversas.data?.length === 0 && (
        <p className="px-2 text-sm text-conteudo-sutil">Nenhuma conversa ainda.</p>
      )}
      <ul>
        {conversas.data?.map((c) => (
          <li key={c.id} className="group flex items-center gap-1">
            <button
              type="button"
              onClick={() => aoEscolher(c.id)}
              className={[
                "min-w-0 flex-1 rounded-md px-2 py-2 text-left transition-colors hover:bg-fundo-sutil",
                c.id === atual ? "bg-marca-fraca" : "",
              ].join(" ")}
            >
              <p className="truncate text-sm text-conteudo">{c.titulo}</p>
              <p className="text-xs text-conteudo-fraco">{desde(c.atualizada_em)}</p>
            </button>
            <button
              type="button"
              aria-label={`Apagar a conversa ${c.titulo}`}
              onClick={() => apagar.mutate(c.id)}
              className="rounded-md p-2 text-conteudo-fraco opacity-0 transition-opacity group-hover:opacity-100 hover:text-perigo focus:opacity-100"
            >
              <IconeFechar />
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}

function BotaoIcone({
  rotulo,
  ativo = false,
  onClick,
  children,
}: {
  rotulo: string;
  ativo?: boolean;
  onClick: () => void;
  children: ReactNode;
}) {
  return (
    <button
      type="button"
      aria-label={rotulo}
      title={rotulo}
      onClick={onClick}
      className={[
        "rounded-md p-1.5 transition-colors hover:bg-fundo-sutil hover:text-conteudo",
        ativo ? "bg-fundo-sutil text-conteudo" : "text-conteudo-sutil",
      ].join(" ")}
    >
      {children}
    </button>
  );
}
