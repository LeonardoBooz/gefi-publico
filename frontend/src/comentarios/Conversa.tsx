import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Fragment, type KeyboardEvent, useMemo, useRef, useState } from "react";

import { chamar } from "../api/cliente";
import type { ComentarioRead, DiscussaoRead, ReacaoResumo } from "../api/tipos";
import { mensagemDoErro } from "../autenticacao/useSessao";
import { desde, dataHora } from "../formato";
import { Alerta } from "../ui/Alerta";
import { Avatar } from "../ui/Avatar";
import { IconeBalao, IconeEnviar, IconeSorriso } from "../ui/Icones";

const EMOJIS = ["👍", "❤️", "😂", "😮", "🎉", "🙏"] as const;
type Emoji = (typeof EMOJIS)[number];

/** O "@ap" que a pessoa está digitando agora, se houver. */
function mencaoEmCurso(texto: string, cursor: number): { inicio: number; busca: string } | null {
  const antes = texto.slice(0, cursor);
  const achado = /(^|[\s(])@([a-z0-9._]{0,20})$/i.exec(antes);
  if (!achado) return null;
  return { inicio: cursor - achado[2]!.length - 1, busca: achado[2]!.toLowerCase() };
}

/** O texto com as menções válidas em destaque. */
function ComMencoes({ texto, mencoes }: { texto: string; mencoes: string[] }) {
  if (!mencoes.length) return <>{texto}</>;
  const validas = new Set(mencoes);
  const partes = texto.split(/(@[a-z0-9][a-z0-9._]{1,18}[a-z0-9])/i);
  return (
    <>
      {partes.map((parte, i) =>
        parte.startsWith("@") && validas.has(parte.slice(1).toLowerCase()) ? (
          <span key={i} className="rounded bg-marca-fraca px-0.5 font-medium text-marca">{parte}</span>
        ) : (
          <Fragment key={i}>{parte}</Fragment>
        ),
      )}
    </>
  );
}

function Reacoes({
  reacoes,
  aoReagir,
  ocupado,
}: {
  reacoes: ReacaoResumo[];
  aoReagir: (emoji: Emoji) => void;
  ocupado: boolean;
}) {
  const [escolhendo, setEscolhendo] = useState(false);
  return (
    <div className="relative flex flex-wrap items-center gap-1">
      {reacoes.map((r) => (
        <button
          key={r.emoji}
          type="button"
          disabled={ocupado}
          onClick={() => aoReagir(r.emoji as Emoji)}
          title={r.quem.join(", ")}
          aria-pressed={r.minha}
          className={[
            "inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs tabular-nums transition-colors",
            r.minha ? "border-marca bg-marca-fraca text-marca" : "border-borda text-conteudo-sutil hover:bg-fundo-sutil",
          ].join(" ")}
        >
          <span aria-hidden>{r.emoji}</span>
          {r.total}
        </button>
      ))}
      <button
        type="button"
        onClick={() => setEscolhendo((v) => !v)}
        aria-label="Reagir"
        aria-expanded={escolhendo}
        className="grid size-6 place-items-center rounded-full text-conteudo-fraco hover:bg-fundo-sutil hover:text-conteudo"
      >
        <IconeSorriso width="1rem" height="1rem" />
      </button>
      {escolhendo && (
        <div className="surgir absolute bottom-full left-0 z-10 mb-1 flex gap-0.5 rounded-full border border-borda bg-superficie-alta p-1 shadow-cartao">
          {EMOJIS.map((emoji) => (
            <button
              key={emoji}
              type="button"
              onClick={() => {
                aoReagir(emoji);
                setEscolhendo(false);
              }}
              className="grid size-8 place-items-center rounded-full text-lg transition-transform hover:scale-125 hover:bg-fundo-sutil"
            >
              {emoji}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

function Comentario({
  comentario,
  chave,
}: {
  comentario: ComentarioRead;
  chave: unknown[];
}) {
  const clienteQuery = useQueryClient();
  const [editando, setEditando] = useState(false);
  const [rascunho, setRascunho] = useState(comentario.texto);
  const atualizar = () => clienteQuery.invalidateQueries({ queryKey: chave });

  const reagir = useMutation({
    mutationFn: (emoji: Emoji) =>
      chamar<ReacaoResumo[]>(`/comentarios/${comentario.id}/reacoes`, { metodo: "POST", corpo: { emoji } }),
    onSuccess: atualizar,
  });
  const salvar = useMutation({
    mutationFn: () => chamar<ComentarioRead>(`/comentarios/${comentario.id}`, { metodo: "PUT", corpo: { texto: rascunho } }),
    onSuccess: () => {
      setEditando(false);
      atualizar();
    },
  });
  const apagar = useMutation({
    mutationFn: () => chamar<void>(`/comentarios/${comentario.id}`, { metodo: "DELETE" }),
    onSuccess: atualizar,
  });

  const autor = comentario.autor;
  return (
    <li className="flex gap-2.5">
      <Avatar nome={autor.nome} sobrenome={autor.ultimo_nome} semente={autor.id} foto={autor.foto_url} tamanho="sm" />
      <div className="flex min-w-0 flex-1 flex-col gap-1">
        <div className="flex flex-wrap items-baseline gap-x-2 text-xs">
          <span className="font-medium text-conteudo">{autor.nome}</span>
          <span className="text-conteudo-fraco">@{autor.apelido}</span>
          <time className="text-conteudo-fraco" dateTime={comentario.criado_em} title={dataHora(comentario.criado_em)}>
            {desde(comentario.criado_em)}
          </time>
          {comentario.editado_em && <span className="text-conteudo-fraco">(editado)</span>}
        </div>
        {editando ? (
          <div className="flex flex-col gap-2">
            <textarea
              value={rascunho}
              onChange={(e) => setRascunho(e.target.value)}
              maxLength={1000}
              rows={2}
              className="w-full resize-y rounded-lg border border-borda bg-superficie px-3 py-2 text-sm text-conteudo focus:border-marca focus:outline-none"
            />
            <div className="flex gap-2 text-xs">
              <button type="button" onClick={() => salvar.mutate()} disabled={!rascunho.trim() || salvar.isPending}
                className="rounded-md bg-marca px-2.5 py-1 font-medium text-marca-conteudo disabled:opacity-50">
                Salvar
              </button>
              <button type="button" onClick={() => { setEditando(false); setRascunho(comentario.texto); }}
                className="rounded-md px-2.5 py-1 text-conteudo-sutil hover:bg-fundo-sutil">
                Cancelar
              </button>
            </div>
          </div>
        ) : (
          <p className="text-sm break-words whitespace-pre-wrap text-conteudo">
            <ComMencoes texto={comentario.texto} mencoes={comentario.mencoes} />
          </p>
        )}
        <div className="flex flex-wrap items-center gap-3">
          <Reacoes reacoes={comentario.reacoes} aoReagir={(e) => reagir.mutate(e)} ocupado={reagir.isPending} />
          {!editando && (comentario.meu || comentario.pode_apagar) && (
            <span className="flex gap-2 text-xs text-conteudo-fraco">
              {comentario.meu && (
                <button type="button" onClick={() => setEditando(true)} className="hover:text-conteudo">Editar</button>
              )}
              {comentario.pode_apagar && (
                <button type="button" onClick={() => apagar.mutate()} disabled={apagar.isPending} className="hover:text-perigo">
                  Apagar
                </button>
              )}
            </span>
          )}
        </div>
      </div>
    </li>
  );
}

/**
 * A conversa de um lançamento, decisão ou projeto: comentários com
 * @menção (avisa no sino) e reações.
 *
 * `caminho` é o do item na API (`/transacoes/{id}`), como em `Anexos`.
 */
export function Conversa({ caminho, aoMudar }: { caminho: string; aoMudar?: () => void }) {
  const clienteQuery = useQueryClient();
  const chave = ["conversa", caminho];
  const consulta = useQuery({
    queryKey: chave,
    queryFn: () => chamar<DiscussaoRead>(`${caminho}/comentarios`),
  });
  const atualizar = () => clienteQuery.invalidateQueries({ queryKey: chave });

  const [texto, setTexto] = useState("");
  const [mencao, setMencao] = useState<{ inicio: number; busca: string } | null>(null);
  const [destaque, setDestaque] = useState(0);
  const campo = useRef<HTMLTextAreaElement>(null);

  const sugestoes = useMemo(() => {
    if (!mencao || !consulta.data) return [];
    return consulta.data.mencionaveis
      .filter((p) => p.apelido.startsWith(mencao.busca) || p.nome.toLowerCase().startsWith(mencao.busca))
      .slice(0, 5);
  }, [mencao, consulta.data]);

  const enviar = useMutation({
    mutationFn: () => chamar<ComentarioRead>(`${caminho}/comentarios`, { metodo: "POST", corpo: { texto } }),
    onSuccess: () => {
      setTexto("");
      setMencao(null);
      atualizar();
      aoMudar?.();
    },
  });
  const reagir = useMutation({
    mutationFn: (emoji: Emoji) => chamar<ReacaoResumo[]>(`${caminho}/reacoes`, { metodo: "POST", corpo: { emoji } }),
    onSuccess: atualizar,
  });

  const escolher = (apelido: string) => {
    if (!mencao) return;
    const fim = mencao.inicio + 1 + mencao.busca.length;
    const novo = `${texto.slice(0, mencao.inicio)}@${apelido} ${texto.slice(fim)}`;
    setTexto(novo);
    setMencao(null);
    const cursor = mencao.inicio + apelido.length + 2;
    requestAnimationFrame(() => {
      campo.current?.focus();
      campo.current?.setSelectionRange(cursor, cursor);
    });
  };

  const tecla = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (sugestoes.length) {
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault();
        setDestaque((d) => (d + (e.key === "ArrowDown" ? 1 : sugestoes.length - 1)) % sugestoes.length);
        return;
      }
      if (e.key === "Enter" || e.key === "Tab") {
        e.preventDefault();
        escolher(sugestoes[destaque]?.apelido ?? sugestoes[0]!.apelido);
        return;
      }
      if (e.key === "Escape") {
        setMencao(null);
        return;
      }
    }
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      if (texto.trim() && !enviar.isPending) enviar.mutate();
    }
  };

  const dados = consulta.data;
  return (
    <div className="flex flex-col gap-3">
      {dados && (
        <Reacoes reacoes={dados.reacoes} aoReagir={(e) => reagir.mutate(e)} ocupado={reagir.isPending} />
      )}
      {consulta.isError && <Alerta tom="erro">{mensagemDoErro(consulta.error)}</Alerta>}
      {dados && dados.comentarios.length > 0 && (
        <ul className="flex flex-col gap-3">
          {dados.comentarios.map((c) => (
            <Comentario key={c.id} comentario={c} chave={chave} />
          ))}
        </ul>
      )}
      <div className="relative">
        {sugestoes.length > 0 && (
          <ul
            role="listbox"
            className="absolute bottom-full left-0 z-10 mb-1 w-64 overflow-hidden rounded-lg border border-borda bg-superficie-alta shadow-cartao"
          >
            {sugestoes.map((p, i) => (
              <li key={p.id} role="option" aria-selected={i === destaque}>
                <button
                  type="button"
                  onMouseDown={(e) => {
                    e.preventDefault();
                    escolher(p.apelido);
                  }}
                  className={[
                    "flex w-full items-center gap-2 px-3 py-2 text-left text-sm",
                    i === destaque ? "bg-marca-fraca" : "hover:bg-fundo-sutil",
                  ].join(" ")}
                >
                  <Avatar nome={p.nome} sobrenome={p.ultimo_nome} semente={p.id} foto={p.foto_url} tamanho="sm" />
                  <span className="truncate text-conteudo">{p.nome}</span>
                  <span className="text-xs text-conteudo-fraco">@{p.apelido}</span>
                </button>
              </li>
            ))}
          </ul>
        )}
        <div className="flex items-end gap-2">
          <textarea
            ref={campo}
            value={texto}
            onChange={(e) => {
              setTexto(e.target.value);
              setMencao(mencaoEmCurso(e.target.value, e.target.selectionStart));
              setDestaque(0);
            }}
            onKeyDown={tecla}
            onBlur={() => setMencao(null)}
            maxLength={1000}
            rows={1}
            placeholder={dados?.mencionaveis.length ? "Comente… use @ para chamar alguém" : "Comente…"}
            aria-label="Escrever comentário"
            className="min-h-9 flex-1 resize-y rounded-lg border border-borda bg-superficie px-3 py-2 text-sm text-conteudo placeholder:text-conteudo-fraco focus:border-marca focus:outline-none"
          />
          <button
            type="button"
            onClick={() => enviar.mutate()}
            disabled={!texto.trim() || enviar.isPending}
            aria-label="Enviar comentário"
            className="grid size-9 shrink-0 place-items-center rounded-lg bg-marca text-marca-conteudo hover:bg-marca-forte disabled:opacity-40"
          >
            <IconeEnviar width="1rem" height="1rem" />
          </button>
        </div>
        {enviar.isError && <p className="mt-1 text-xs text-perigo">{mensagemDoErro(enviar.error)}</p>}
      </div>
    </div>
  );
}

/** A conversa atrás de um botão: em listas de cartões, só busca quando abre. */
export function ConversaRecolhida({ caminho }: { caminho: string }) {
  const [aberta, setAberta] = useState(false);
  return (
    <div className="flex flex-col gap-3">
      <button
        type="button"
        onClick={() => setAberta((v) => !v)}
        aria-expanded={aberta}
        className="inline-flex w-fit items-center gap-1.5 text-sm text-conteudo-sutil hover:text-conteudo"
      >
        <IconeBalao width="1rem" height="1rem" />
        {aberta ? "Fechar conversa" : "Conversa"}
      </button>
      {aberta && <Conversa caminho={caminho} />}
    </div>
  );
}
