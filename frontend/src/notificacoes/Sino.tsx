import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";

import { chamar } from "../api/cliente";
import type { NotificacaoRead, NotificacoesRead, PreferenciasRead } from "../api/tipos";
import { mensagemDoErro } from "../autenticacao/useSessao";
import { IconeSino } from "../ui/Icones";
import { ativarNesteAparelho, desativarNesteAparelho, inscricaoAtual, pushSuportado } from "./aparelho";

const CHAVE = ["notificacoes"];
const CHAVE_PREFERENCIAS = ["notificacoes", "preferencias"];

function haQuanto(iso: string): string {
  const minutos = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
  if (minutos < 1) return "agora";
  if (minutos < 60) return `há ${minutos} min`;
  const horas = Math.round(minutos / 60);
  if (horas < 24) return `há ${horas} h`;
  const dias = Math.round(horas / 24);
  return dias === 1 ? "ontem" : `há ${dias} dias`;
}

/**
 * O sino, no canto superior esquerdo: o que aconteceu nas suas contas.
 *
 * Confere a cada minuto (e ao voltar para a aba). O painel também liga e
 * desliga o e-mail e o aviso neste aparelho.
 */
export function Sino({ alinhar = "esquerda" }: { alinhar?: "esquerda" | "direita" }) {
  const [aberto, setAberto] = useState(false);
  const caixa = useRef<HTMLDivElement>(null);
  const notificacoes = useQuery({
    queryKey: CHAVE,
    queryFn: () => chamar<NotificacoesRead>("/notificacoes/"),
    refetchInterval: 60_000,
  });
  const naoLidas = notificacoes.data?.nao_lidas ?? 0;

  useEffect(() => {
    if (!aberto) return;
    function fora(e: MouseEvent) {
      if (caixa.current && !caixa.current.contains(e.target as Node)) setAberto(false);
    }
    function esc(e: KeyboardEvent) {
      if (e.key === "Escape") setAberto(false);
    }
    document.addEventListener("mousedown", fora);
    document.addEventListener("keydown", esc);
    return () => {
      document.removeEventListener("mousedown", fora);
      document.removeEventListener("keydown", esc);
    };
  }, [aberto]);

  useEffect(() => {
    document.title = naoLidas ? `(${naoLidas}) Gefi` : "Gefi";
  }, [naoLidas]);

  return (
    <div ref={caixa} className="relative">
      <button
        type="button"
        data-tutorial="sino"
        onClick={() => setAberto((v) => !v)}
        aria-label={naoLidas ? `Notificações: ${naoLidas} não lidas` : "Notificações"}
        aria-expanded={aberto}
        className="relative rounded-md p-2 text-conteudo-sutil hover:bg-fundo-sutil hover:text-conteudo"
      >
        <IconeSino />
        {naoLidas > 0 && (
          <span className="absolute -top-0.5 -right-0.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-perigo px-1 text-[0.65rem] font-semibold text-white">
            {naoLidas > 9 ? "9+" : naoLidas}
          </span>
        )}
      </button>
      {aberto && (
        <Painel
          dados={notificacoes.data}
          alinhar={alinhar}
          aoFechar={() => setAberto(false)}
        />
      )}
    </div>
  );
}

function Painel({
  dados,
  alinhar,
  aoFechar,
}: {
  dados?: NotificacoesRead;
  alinhar: "esquerda" | "direita";
  aoFechar: () => void;
}) {
  const clienteQuery = useQueryClient();
  const navegar = useNavigate();
  const recarregar = () => clienteQuery.invalidateQueries({ queryKey: CHAVE });
  const lida = useMutation({
    mutationFn: (id: string) => chamar<void>(`/notificacoes/${id}/lida`, { metodo: "POST" }),
    onSuccess: recarregar,
  });
  const todas = useMutation({
    mutationFn: () => chamar<void>("/notificacoes/lidas", { metodo: "POST" }),
    onSuccess: recarregar,
  });

  function abrir(n: NotificacaoRead) {
    if (!n.lida_em) lida.mutate(n.id);
    aoFechar();
    navegar(n.link);
  }

  return (
    <div
      role="dialog"
      aria-label="Notificações"
      className={[
        "cair absolute top-full z-50 mt-2 flex max-h-[min(36rem,80dvh)] w-[min(24rem,calc(100vw-1.5rem))] flex-col overflow-hidden rounded-xl border border-borda bg-superficie shadow-xl",
        alinhar === "esquerda" ? "left-0" : "right-0",
      ].join(" ")}
    >
      <div className="flex items-center justify-between border-b border-borda px-4 py-3">
        <h2 className="text-sm font-semibold text-conteudo">Notificações</h2>
        {(dados?.nao_lidas ?? 0) > 0 && (
          <button type="button" onClick={() => todas.mutate()} className="text-xs text-marca hover:underline">
            Marcar todas como lidas
          </button>
        )}
      </div>
      <ul className="flex-1 overflow-y-auto">
        {!dados?.itens.length && (
          <li className="px-4 py-10 text-center text-sm text-conteudo-sutil">Nada por aqui ainda.</li>
        )}
        {dados?.itens.map((n) => (
          <li key={n.id}>
            <button
              type="button"
              onClick={() => abrir(n)}
              className={[
                "flex w-full gap-3 border-b border-borda px-4 py-3 text-left hover:bg-fundo-sutil",
                n.lida_em ? "" : "bg-marca-fraca/40",
              ].join(" ")}
            >
              <span
                aria-hidden="true"
                className={["mt-1.5 h-2 w-2 shrink-0 rounded-full", n.lida_em ? "bg-transparent" : "bg-marca"].join(" ")}
              />
              <span className="min-w-0">
                <span className="block text-sm text-conteudo">{n.titulo}</span>
                {n.texto && <span className="mt-0.5 line-clamp-2 block text-xs text-conteudo-sutil">{n.texto}</span>}
                <span className="mt-1 block text-[0.7rem] text-conteudo-fraco">{haQuanto(n.criada_em)}</span>
              </span>
            </button>
          </li>
        ))}
      </ul>
      <Canais />
    </div>
  );
}

function Canais() {
  const clienteQuery = useQueryClient();
  const preferencias = useQuery({
    queryKey: CHAVE_PREFERENCIAS,
    queryFn: () => chamar<PreferenciasRead>("/notificacoes/preferencias"),
  });
  const [nesteAparelho, setNesteAparelho] = useState<boolean | null>(null);
  const [erro, setErro] = useState("");

  useEffect(() => {
    inscricaoAtual().then((i) => setNesteAparelho(Boolean(i)));
  }, []);

  const atualizar = useMutation({
    mutationFn: (corpo: { email?: boolean; dispositivo?: boolean }) =>
      chamar<PreferenciasRead>("/notificacoes/preferencias", { metodo: "PUT", corpo }),
    onSuccess: (p) => clienteQuery.setQueryData(CHAVE_PREFERENCIAS, p),
  });
  const aparelho = useMutation({
    mutationFn: async (ligar: boolean) => {
      setErro("");
      return ligar ? ativarNesteAparelho(preferencias.data!.chave_publica!) : desativarNesteAparelho();
    },
    onSuccess: (p, ligar) => {
      setNesteAparelho(ligar);
      if (p) clienteQuery.setQueryData(CHAVE_PREFERENCIAS, p);
    },
    onError: (e) => setErro(e instanceof Error && !("status" in e) ? e.message : mensagemDoErro(e)),
  });

  const p = preferencias.data;
  if (!p) return null;
  const podePush = p.push_disponivel && pushSuportado();

  return (
    <div className="flex flex-col gap-2 border-t border-borda bg-superficie-sutil px-4 py-3 text-xs">
      <Chave
        rotulo="Também por e-mail"
        ligado={p.email}
        aoMudar={(v) => atualizar.mutate({ email: v })}
      />
      {podePush ? (
        <Chave
          rotulo="Avisar neste aparelho"
          ligado={Boolean(nesteAparelho) && p.dispositivo}
          ocupado={aparelho.isPending || nesteAparelho === null}
          aoMudar={(v) => {
            if (v && !p.dispositivo) atualizar.mutate({ dispositivo: true });
            aparelho.mutate(v);
          }}
        />
      ) : (
        <p className="text-conteudo-fraco">
          {p.push_disponivel
            ? "Este navegador não recebe notificações. No iPhone, adicione o Gefi à tela de início."
            : "Avisos no aparelho ainda não foram ligados neste servidor."}
        </p>
      )}
      {erro && <p className="text-perigo">{erro}</p>}
    </div>
  );
}

function Chave({
  rotulo,
  ligado,
  ocupado = false,
  aoMudar,
}: {
  rotulo: string;
  ligado: boolean;
  ocupado?: boolean;
  aoMudar: (v: boolean) => void;
}) {
  return (
    <label className="flex cursor-pointer items-center justify-between gap-3 text-conteudo-sutil">
      {rotulo}
      <button
        type="button"
        role="switch"
        aria-checked={ligado}
        disabled={ocupado}
        onClick={() => aoMudar(!ligado)}
        className={[
          "relative h-5 w-9 shrink-0 rounded-full transition-colors disabled:opacity-50",
          ligado ? "bg-marca" : "bg-borda-forte",
        ].join(" ")}
      >
        <span
          className={[
            "absolute top-0.5 h-4 w-4 rounded-full bg-white transition-[left]",
            ligado ? "left-[1.125rem]" : "left-0.5",
          ].join(" ")}
        />
      </button>
    </label>
  );
}
