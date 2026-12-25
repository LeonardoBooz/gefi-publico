import { useMutation } from "@tanstack/react-query";
import { type FormEvent, useEffect, useRef, useState } from "react";
import { useLocation } from "react-router-dom";

import { chamar } from "../api/cliente";
import { mensagemDoErro } from "../autenticacao/useSessao";
import { Alerta } from "../ui/Alerta";
import { Botao } from "../ui/Botao";
import { IconeLixeira, IconeMicrofone } from "../ui/Icones";

/** Mesmo teto do servidor (`duracao_segundos` ≤ 180, áudio ≤ 2 MB). */
const DURACAO_MAXIMA = 120;

type Recebida = { protocolo: string; com_audio: boolean };
type Gravacao = { blob: Blob; url: string; segundos: number };

/**
 * Formato que este navegador grava, na ordem de preferência.
 *
 * Opus em WebM (Chrome, Edge) ou Ogg (Firefox) fica pequeno; o Safari só
 * grava MP4/AAC. O servidor confere o formato pelos bytes, então aqui é só
 * escolher o que o navegador sabe fazer.
 */
function formatoSuportado(): string | undefined {
  if (typeof MediaRecorder === "undefined") return undefined;
  return ["audio/webm;codecs=opus", "audio/ogg;codecs=opus", "audio/mp4", "audio/webm"].find(
    (tipo) => MediaRecorder.isTypeSupported(tipo),
  );
}

function paraBase64(blob: Blob): Promise<string> {
  return new Promise((resolver, rejeitar) => {
    const leitor = new FileReader();
    leitor.onload = () => resolver(String(leitor.result).split(",", 2)[1] ?? "");
    leitor.onerror = () => rejeitar(leitor.error);
    leitor.readAsDataURL(blob);
  });
}

function relogio(segundos: number): string {
  return `${Math.floor(segundos / 60)}:${String(segundos % 60).padStart(2, "0")}`;
}

/**
 * Sugestão por texto, por voz, ou pelos dois.
 *
 * Voz existe porque muita ideia boa morre no "depois eu escrevo": falar dois
 * minutos no celular é mais fácil do que digitar. A gravação só começa com
 * um clique e o navegador pede permissão do microfone — nada é ouvido antes
 * disso, e a pessoa escuta o que gravou antes de mandar.
 */
export function EnviarSugestao({ aoFechar }: { aoFechar: () => void }) {
  const caixa = useRef<HTMLDialogElement>(null);
  const local = useLocation();
  const [texto, setTexto] = useState("");
  const [gravacao, setGravacao] = useState<Gravacao | null>(null);
  const [protocolo, setProtocolo] = useState<string | null>(null);

  useEffect(() => {
    const dialogo = caixa.current;
    if (dialogo && !dialogo.open) dialogo.showModal();
  }, []);

  // O endereço do áudio ocupa memória até ser liberado.
  useEffect(() => () => {
    if (gravacao) URL.revokeObjectURL(gravacao.url);
  }, [gravacao]);

  const enviar = useMutation({
    mutationFn: async () =>
      chamar<Recebida>("/sugestoes/", {
        metodo: "POST",
        corpo: {
          texto,
          audio: gravacao ? await paraBase64(gravacao.blob) : null,
          duracao_segundos: gravacao?.segundos ?? null,
          url: `${local.pathname}${local.search}`,
        },
      }),
    onSuccess: (recebida) => setProtocolo(recebida.protocolo),
  });

  function submeter(evento: FormEvent) {
    evento.preventDefault();
    enviar.mutate();
  }

  const podeEnviar = texto.trim().length >= 3 || gravacao !== null;

  return (
    <dialog
      ref={caixa}
      onCancel={(evento) => {
        evento.preventDefault();
        aoFechar();
      }}
      onClick={(evento) => {
        if (evento.target === caixa.current) aoFechar();
      }}
      className={[
        "m-auto w-[min(32rem,calc(100vw-2rem))] max-h-[calc(100dvh-4rem)]",
        "overflow-y-auto rounded-xl border border-borda bg-superficie p-5",
        "text-conteudo shadow-flutuante backdrop:bg-black/50",
      ].join(" ")}
    >
      {protocolo ? (
        <div className="flex flex-col gap-4">
          <Alerta tom="sucesso" titulo="Sugestão enviada">
            Obrigado! Toda sugestão é lida, e é assim que o Gefi decide o que
            vem a seguir.
          </Alerta>
          <Botao className="self-end" onClick={aoFechar}>
            Fechar
          </Botao>
        </div>
      ) : (
        <form onSubmit={submeter} className="flex flex-col gap-4">
          <header>
            <h2 className="text-base font-semibold">Enviar uma sugestão</h2>
            <p className="mt-1 text-sm text-conteudo-sutil">
              Uma ideia, algo que faz falta, algo que poderia ser mais simples.
              Escreva, grave um áudio, ou os dois.
            </p>
          </header>

          {enviar.isError && <Alerta tom="erro">{mensagemDoErro(enviar.error)}</Alerta>}

          <label className="flex flex-col gap-1.5">
            <span className="text-sm font-medium text-conteudo">Sua sugestão</span>
            <textarea
              value={texto}
              autoFocus
              rows={4}
              maxLength={4000}
              placeholder="Seria ótimo se o Gefi…"
              onChange={(e) => setTexto(e.target.value)}
              className="rounded-md border border-borda-forte bg-superficie px-3 py-2 text-sm text-conteudo placeholder:text-conteudo-fraco hover:border-conteudo-fraco"
            />
          </label>

          <Gravador gravacao={gravacao} aoGravar={setGravacao} />

          <div className="flex justify-end gap-2">
            <Botao variante="secundario" onClick={aoFechar}>
              Cancelar
            </Botao>
            <Botao type="submit" carregando={enviar.isPending} disabled={!podeEnviar}>
              Enviar sugestão
            </Botao>
          </div>
        </form>
      )}
    </dialog>
  );
}

function Gravador({
  gravacao,
  aoGravar,
}: {
  gravacao: Gravacao | null;
  aoGravar: (g: Gravacao | null) => void;
}) {
  const [gravando, setGravando] = useState(false);
  const [segundos, setSegundos] = useState(0);
  const [erro, setErro] = useState("");
  const gravador = useRef<MediaRecorder | null>(null);
  const formato = formatoSuportado();

  // Parar ao fechar o diálogo no meio da gravação: senão o microfone fica
  // aberto (e o indicador do navegador aceso) sem ninguém ver.
  useEffect(() => () => gravador.current?.stop(), []);

  useEffect(() => {
    if (!gravando) return;
    const tique = setInterval(() => {
      setSegundos((s) => {
        if (s + 1 >= DURACAO_MAXIMA) gravador.current?.stop();
        return s + 1;
      });
    }, 1000);
    return () => clearInterval(tique);
  }, [gravando]);

  async function comecar() {
    setErro("");
    let fluxo: MediaStream;
    try {
      fluxo = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch {
      setErro("Sem acesso ao microfone. Libere a permissão no navegador para gravar.");
      return;
    }

    const pedacos: Blob[] = [];
    const inicio = Date.now();
    const instancia = new MediaRecorder(fluxo, formato ? { mimeType: formato } : undefined);
    instancia.ondataavailable = (e) => e.data.size > 0 && pedacos.push(e.data);
    instancia.onstop = () => {
      fluxo.getTracks().forEach((faixa) => faixa.stop());
      setGravando(false);
      const blob = new Blob(pedacos, { type: instancia.mimeType });
      if (blob.size > 0) {
        aoGravar({
          blob,
          url: URL.createObjectURL(blob),
          segundos: Math.min(DURACAO_MAXIMA, Math.round((Date.now() - inicio) / 1000)),
        });
      }
    };
    gravador.current = instancia;
    setSegundos(0);
    setGravando(true);
    instancia.start();
  }

  if (!formato) {
    return (
      <p className="text-xs text-conteudo-fraco">
        Este navegador não grava áudio; a sugestão por texto funciona normal.
      </p>
    );
  }

  return (
    <div className="flex flex-col gap-2">
      {erro && <Alerta tom="atencao">{erro}</Alerta>}

      {gravacao ? (
        <div className="flex items-center gap-2 rounded-md border border-borda p-2">
          {/* Ouvir antes de mandar: ninguém envia a própria voz às cegas. */}
          <audio src={gravacao.url} controls className="h-9 min-w-0 flex-1" />
          <Botao
            tamanho="sm"
            variante="discreto"
            icone={<IconeLixeira />}
            aria-label="Descartar áudio"
            onClick={() => aoGravar(null)}
          />
        </div>
      ) : gravando ? (
        <div className="flex items-center justify-between gap-3 rounded-md border border-perigo/40 bg-perigo-fraco p-2 pl-3">
          <span className="flex items-center gap-2 text-sm text-conteudo" role="status">
            <span aria-hidden="true" className="size-2 animate-pulse rounded-full bg-perigo" />
            Gravando · {relogio(segundos)} de {relogio(DURACAO_MAXIMA)}
          </span>
          <Botao tamanho="sm" variante="secundario" onClick={() => gravador.current?.stop()}>
            Parar
          </Botao>
        </div>
      ) : (
        <Botao variante="secundario" icone={<IconeMicrofone />} onClick={comecar} className="self-start">
          Gravar áudio
        </Botao>
      )}
      <p className="text-xs text-conteudo-fraco">Até {DURACAO_MAXIMA / 60} minutos.</p>
    </div>
  );
}
