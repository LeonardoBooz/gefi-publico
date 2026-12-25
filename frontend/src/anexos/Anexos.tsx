import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useEffect, useState } from "react";

import { chamar } from "../api/cliente";
import type { AnexoRead, ArquivoCifrado, ConteudoRead, Destinatario } from "../api/tipos";
import { mensagemDoErro } from "../autenticacao/useSessao";
import { cifrarArquivo, decifrarArquivo, deBase64, repassarChave } from "../cofre/cripto";
import { Destravar } from "../cofre/Destravar";
import { useCofre } from "../cofre/useCofre";
import { ImagemInvalida, prepararAnexo } from "../perfil/imagem";
import { Alerta } from "../ui/Alerta";
import { Botao } from "../ui/Botao";
import {
  IconeCadeado,
  IconeCamera,
  IconeClipe,
  IconeDocumento,
  IconeFechar,
  IconeLink,
} from "../ui/Icones";

type Tipo = AnexoRead["tipo"];

const TIPOS: { id: Tipo; rotulo: string; dica: string }[] = [
  { id: "imagem", rotulo: "Imagem", dica: "PNG, JPEG ou WebP. Reduzida e cifrada antes do envio." },
  {
    id: "documento",
    rotulo: "Documento",
    dica: "PDF de até 5 MB: nota fiscal, recibo, contrato, boleto. Cifrado antes do envio.",
  },
  { id: "link", rotulo: "Link", dica: "Qualquer página: a loja, o anúncio, o orçamento." },
  { id: "video", rotulo: "Vídeo", dica: "Endereço do YouTube, Vimeo ou Loom." },
  {
    id: "incorporacao",
    rotulo: "Incorporar",
    dica: "Cole o código <iframe> ou o endereço de Google Maps, Docs, Figma, Canva, Spotify e outros.",
  },
];

/**
 * Imagens, links, vídeos e conteúdo incorporado de uma decisão ou projeto.
 *
 * Os iframes são do Gefi, não da pessoa: o servidor só devolve endereços de
 * players e serviços conhecidos, e eles rodam em sandbox. O
 * `referrerPolicy` existe porque a página usa `no-referrer`, e o YouTube
 * recusa tocar sem saber de onde vem o pedido.
 */
// Mesmo limite do servidor (ANEXO_DOCUMENTO_MAX_BYTES): avisar antes de
// mandar 20 MB só para ouvir "grande demais".
const DOCUMENTO_MAX_BYTES = 5 * 1024 * 1024;

/** Data URL (o que `prepararAnexo` devolve) em bytes e tipo. */
function deDataUrl(dataUrl: string): { bytes: Uint8Array<ArrayBuffer>; mime: string } {
  const virgula = dataUrl.indexOf(",");
  const mime = dataUrl.slice(5, virgula).split(";")[0] ?? "";
  return { bytes: deBase64(dataUrl.slice(virgula + 1)), mime };
}

/**
 * Foto ou PDF escolhido pela pessoa, cifrado no aparelho para quem pode
 * vê-lo, e enviado. `caminho` é o dono (`/transacoes/{id}`, ...).
 */
export async function enviarArquivo(
  caminho: string,
  arquivo: File,
  privada: CryptoKey | null,
  titulo = "",
): Promise<AnexoRead> {
  if (!privada) throw new ImagemInvalida("Destrave o seu cofre para enviar arquivos.");
  const pdf = arquivo.type === "application/pdf" || arquivo.name.toLowerCase().endsWith(".pdf");
  let bytes: ArrayBuffer | Uint8Array<ArrayBuffer>;
  let mime: string;
  if (pdf) {
    if (arquivo.size > DOCUMENTO_MAX_BYTES) throw new ImagemInvalida("Esse PDF passa de 5 MB.");
    bytes = await arquivo.arrayBuffer();
    mime = "application/pdf";
  } else {
    ({ bytes, mime } = deDataUrl(await prepararAnexo(arquivo)));
  }
  const destinos = await chamar<Destinatario[]>(`${caminho}/anexos/destinatarios`);
  const cifrado = await cifrarArquivo(bytes, mime as ArquivoCifrado["mime"], destinos);
  return chamar<AnexoRead>(`${caminho}/anexos`, {
    metodo: "POST",
    corpo: { tipo: pdf ? "documento" : "imagem", titulo, arquivo: cifrado },
  });
}

/**
 * Busca e decifra um arquivo do cofre, devolvendo um endereço `blob:` para
 * `<img>` ou para abrir o PDF. De passagem, faz o trabalho de quem tem a
 * chave: repassa a quem chegou depois e cifra a imagem de antes do cofre.
 */
function useArquivoAberto(anexo: AnexoRead, aoMudar: () => void) {
  const { privada } = useCofre();
  const [url, setUrl] = useState<string | null>(null);
  const [falha, setFalha] = useState(false);
  const pode = Boolean(privada) && (anexo.tenho_chave || anexo.legado);

  useEffect(() => {
    if (!pode || !privada) return;
    let cancelado = false;
    let criado: string | null = null;
    (async () => {
      try {
        const conteudo = await chamar<ConteudoRead>(anexo.url);
        let blob: Blob;
        if (conteudo.legado) {
          const bytes = deBase64(conteudo.cifrado);
          blob = new Blob([bytes], { type: conteudo.mime });
          // Ninguém tem chave de um arquivo legado: `faltam` são todos os
          // autorizados com cofre, inclusive eu.
          const novo = await cifrarArquivo(bytes, conteudo.mime as ArquivoCifrado["mime"], anexo.faltam);
          await chamar(`/anexos/${anexo.id}/cifrar`, { metodo: "POST", corpo: novo });
          aoMudar();
        } else {
          blob = await decifrarArquivo(conteudo, privada);
          if (anexo.faltam.length) {
            const chaves = await repassarChave(conteudo, privada, anexo.faltam);
            await chamar(`/anexos/${anexo.id}/chaves`, { metodo: "POST", corpo: chaves });
            aoMudar();
          }
        }
        if (cancelado) return;
        criado = URL.createObjectURL(blob);
        setUrl(criado);
      } catch {
        if (!cancelado) setFalha(true);
      }
    })();
    return () => {
      cancelado = true;
      if (criado) URL.revokeObjectURL(criado);
    };
    // O id e a chave bastam: `faltam` muda depois do próprio repasse.
  }, [anexo.id, anexo.tenho_chave, anexo.legado, privada]);

  return { url, falha, pode };
}

export function Anexos({
  caminho,
  editavel,
  tipos = ["imagem", "documento", "link", "video", "incorporacao"],
  rotuloAdicionar = "Anexar imagem, documento, link ou vídeo",
  aoMudar,
}: {
  caminho: string;
  editavel: boolean;
  /** Quais tipos oferecer, na ordem; o primeiro vem selecionado. */
  tipos?: Tipo[];
  rotuloAdicionar?: string;
  /** Depois de anexar ou remover: quem mostra a contagem recarrega. */
  aoMudar?: () => void;
}) {
  const chave = ["anexos", caminho];
  const clienteQuery = useQueryClient();
  const [adicionando, setAdicionando] = useState(false);
  const [ampliada, setAmpliada] = useState<{ titulo: string; url: string } | null>(null);

  const anexos = useQuery({
    queryKey: chave,
    queryFn: () => chamar<AnexoRead[]>(`${caminho}/anexos`),
  });
  const remover = useMutation({
    mutationFn: (id: string) => chamar<void>(`/anexos/${id}`, { metodo: "DELETE" }),
    onSuccess: () => {
      clienteQuery.invalidateQueries({ queryKey: chave });
      aoMudar?.();
    },
  });

  const lista = anexos.data ?? [];
  const recarregar = () => clienteQuery.invalidateQueries({ queryKey: chave });
  const temArquivo = lista.some((a) => a.cifrado || a.legado);
  const midias = lista.filter((a) => a.tipo !== "link" && a.tipo !== "documento");
  const links = lista.filter((a) => a.tipo === "link" || a.tipo === "documento");

  if (!lista.length && !editavel) return null;

  return (
    <div className="flex flex-col gap-3">
      {temArquivo && !adicionando && (
        <Destravar motivo="Destrave o seu cofre para ver as fotos e documentos." />
      )}
      {midias.length > 0 && (
        <div className="grid gap-3 sm:grid-cols-2">
          {midias.map((a) => (
            <figure key={a.id} className="group relative overflow-hidden rounded-lg border border-borda bg-fundo-sutil">
              {a.tipo === "imagem" ? (
                <ImagemCifrada anexo={a} aoMudar={recarregar} aoAmpliar={setAmpliada} />
              ) : (
                <iframe
                  src={a.url}
                  title={a.titulo || (a.tipo === "video" ? "Vídeo" : "Conteúdo incorporado")}
                  loading="lazy"
                  referrerPolicy="strict-origin-when-cross-origin"
                  sandbox="allow-scripts allow-same-origin allow-popups allow-presentation allow-forms"
                  allow="fullscreen; picture-in-picture; encrypted-media; clipboard-write"
                  allowFullScreen
                  className="aspect-video w-full"
                />
              )}
              {(a.titulo || a.adicionado_por_nome) && (
                <figcaption className="truncate px-2.5 py-1.5 text-xs text-conteudo-sutil">
                  {a.titulo}
                  {a.adicionado_por_nome && (
                    <span className="text-conteudo-fraco">
                      {a.titulo ? " · " : ""}
                      {a.adicionado_por_nome}
                    </span>
                  )}
                </figcaption>
              )}
              {editavel && a.posso_remover && (
                <BotaoRemover aoClicar={() => remover.mutate(a.id)} />
              )}
            </figure>
          ))}
        </div>
      )}

      {links.length > 0 && (
        <ul className="flex flex-col gap-1.5">
          {links.map((a) => (
            <li key={a.id} className="flex items-center gap-2 rounded-lg border border-borda px-3 py-2">
              {a.tipo === "documento" ? (
                <IconeDocumento width="1em" height="1em" className="shrink-0 text-conteudo-fraco" />
              ) : (
                <IconeLink width="1em" height="1em" className="shrink-0 text-conteudo-fraco" />
              )}
              {a.tipo === "documento" ? (
                <DocumentoCifrado anexo={a} aoMudar={recarregar} />
              ) : (
                <a
                  href={a.url}
                  target="_blank"
                  rel="noopener noreferrer nofollow"
                  className="min-w-0 flex-1 truncate text-sm text-marca hover:underline"
                >
                  {a.titulo || a.url}
                </a>
              )}
              <span className="shrink-0 text-xs text-conteudo-fraco">
                {a.tipo === "documento" ? "PDF" : a.dominio}
              </span>
              {editavel && a.posso_remover && (
                <button
                  type="button"
                  onClick={() => remover.mutate(a.id)}
                  aria-label={`Remover ${a.titulo || a.url}`}
                  className="shrink-0 rounded p-1 text-conteudo-fraco hover:bg-fundo-sutil hover:text-perigo"
                >
                  <IconeFechar width="0.9em" height="0.9em" />
                </button>
              )}
            </li>
          ))}
        </ul>
      )}

      {remover.isError && <Alerta tom="erro">{mensagemDoErro(remover.error)}</Alerta>}

      {editavel &&
        (adicionando ? (
          <NovoAnexo
            caminho={caminho}
            tipos={tipos}
            aoFechar={() => setAdicionando(false)}
            aoSalvar={() => {
              clienteQuery.invalidateQueries({ queryKey: chave });
              aoMudar?.();
            }}
          />
        ) : (
          <div>
            <Botao tamanho="sm" variante="discreto" icone={<IconeClipe />} onClick={() => setAdicionando(true)}>
              {rotuloAdicionar}
            </Botao>
          </div>
        ))}

      {ampliada && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label={ampliada.titulo || "Imagem"}
          onClick={() => setAmpliada(null)}
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-4"
        >
          <img
            src={ampliada.url}
            alt={ampliada.titulo || "Imagem anexada"}
            className="max-h-full max-w-full rounded-lg"
          />
        </div>
      )}
    </div>
  );
}

function Trancado({ anexo }: { anexo: AnexoRead }) {
  const { estado } = useCofre();
  return (
    <span className="flex items-center gap-1.5 text-xs text-conteudo-fraco">
      <IconeCadeado width="1em" height="1em" className="shrink-0" />
      {estado !== "aberto"
        ? "Cifrado"
        : anexo.tenho_chave || anexo.legado
          ? "Abrindo…"
          : "Aguardando alguém com acesso abrir para liberar a você"}
    </span>
  );
}

function ImagemCifrada({
  anexo,
  aoMudar,
  aoAmpliar,
}: {
  anexo: AnexoRead;
  aoMudar: () => void;
  aoAmpliar: (imagem: { titulo: string; url: string }) => void;
}) {
  const { url, falha } = useArquivoAberto(anexo, aoMudar);
  if (!url)
    return (
      <div className="flex aspect-video w-full items-center justify-center p-3">
        {falha ? <span className="text-xs text-perigo">Não foi possível abrir.</span> : <Trancado anexo={anexo} />}
      </div>
    );
  return (
    <button type="button" onClick={() => aoAmpliar({ titulo: anexo.titulo, url })} className="block w-full">
      <img
        src={url}
        alt={anexo.titulo || "Imagem anexada"}
        // Inteira, não recortada: recibo e nota são compridos, e
        // cortar justo o total não serve de comprovante.
        className="aspect-video w-full object-contain"
      />
    </button>
  );
}

function DocumentoCifrado({ anexo, aoMudar }: { anexo: AnexoRead; aoMudar: () => void }) {
  const { url, falha } = useArquivoAberto(anexo, aoMudar);
  const nome = anexo.titulo || "Documento PDF";
  if (!url)
    return (
      <span className="flex min-w-0 flex-1 items-center gap-2">
        <span className="truncate text-sm text-conteudo-sutil">{nome}</span>
        {falha ? <span className="text-xs text-perigo">Não foi possível abrir.</span> : <Trancado anexo={anexo} />}
      </span>
    );
  return (
    // `blob:` decifrado aqui; o leitor de PDF do navegador abre isolado.
    <a
      href={url}
      target="_blank"
      rel="noopener noreferrer"
      download={`${nome.replace(/[^\w\- ]+/g, "")}.pdf`}
      onClick={(e) => {
        e.preventDefault();
        window.open(url, "_blank", "noopener");
      }}
      className="min-w-0 flex-1 truncate text-sm text-marca hover:underline"
    >
      {nome}
    </a>
  );
}

function BotaoRemover({ aoClicar }: { aoClicar: () => void }) {
  return (
    <button
      type="button"
      onClick={aoClicar}
      aria-label="Remover anexo"
      className="absolute top-1.5 right-1.5 rounded-full bg-black/60 p-1.5 text-white opacity-0 transition-opacity group-hover:opacity-100 focus:opacity-100"
    >
      <IconeFechar width="0.85em" height="0.85em" />
    </button>
  );
}

function NovoAnexo({
  caminho,
  tipos,
  aoFechar,
  aoSalvar,
}: {
  caminho: string;
  tipos: Tipo[];
  aoFechar: () => void;
  aoSalvar: () => void;
}) {
  const [tipo, setTipo] = useState<Tipo>(tipos[0] ?? "link");
  const [url, setUrl] = useState("");
  const [titulo, setTitulo] = useState("");
  const [arquivo, setArquivo] = useState<File | null>(null);
  const [erroLocal, setErroLocal] = useState("");
  const cofre = useCofre();
  const deArquivo = tipo === "imagem" || tipo === "documento";

  const salvar = useMutation({
    mutationFn: async () => {
      if (deArquivo) {
        if (!arquivo) throw new ImagemInvalida(tipo === "imagem" ? "Escolha uma imagem." : "Escolha o PDF.");
        if (tipo === "documento" && arquivo.type && arquivo.type !== "application/pdf")
          throw new ImagemInvalida("O documento precisa ser PDF.");
        return enviarArquivo(caminho, arquivo, cofre.privada, titulo);
      }
      return chamar<AnexoRead>(`${caminho}/anexos`, { metodo: "POST", corpo: { tipo, titulo, url } });
    },
    onSuccess: () => {
      aoSalvar();
      aoFechar();
    },
    onError: (erro) => setErroLocal(erro instanceof ImagemInvalida ? erro.message : ""),
  });

  function enviar(evento: FormEvent) {
    evento.preventDefault();
    salvar.mutate();
  }

  const atual = TIPOS.find((t) => t.id === tipo)!;
  const oferecidos = tipos.map((id) => TIPOS.find((t) => t.id === id)!).filter(Boolean);
  const seletor =
    "text-sm text-conteudo-sutil file:mr-3 file:rounded-md file:border file:border-borda-forte file:bg-superficie file:px-3 file:py-1.5 file:text-conteudo";
  const campo =
    "rounded-md border border-borda-forte bg-superficie px-3 text-sm text-conteudo placeholder:text-conteudo-fraco";

  return (
    <form onSubmit={enviar} className="flex flex-col gap-3 rounded-lg border border-borda bg-superficie-sutil p-3">
      <div role="tablist" aria-label="Tipo de anexo" className="flex flex-wrap gap-1">
        {oferecidos.map((t) => (
          <button
            key={t.id}
            type="button"
            role="tab"
            aria-selected={tipo === t.id}
            onClick={() => {
              setTipo(t.id);
              setArquivo(null);
            }}
            className={[
              "rounded-md px-3 py-1.5 text-sm",
              tipo === t.id ? "bg-marca text-marca-conteudo" : "text-conteudo-sutil hover:bg-fundo-sutil",
            ].join(" ")}
          >
            {t.rotulo}
          </button>
        ))}
      </div>

      {tipo === "imagem" ? (
        <div className="flex flex-col gap-2">
          <input
            key="imagem"
            type="file"
            accept="image/png,image/jpeg,image/webp"
            aria-label="Escolher imagem"
            onChange={(e) => setArquivo(e.target.files?.[0] ?? null)}
            className={seletor}
          />
          {/* No celular, abre direto a câmera traseira: fotografar o recibo
              na hora é o caso mais comum. No computador, vira outro seletor. */}
          <label className="inline-flex w-fit cursor-pointer items-center gap-2 rounded-md border border-borda-forte bg-superficie px-3 py-1.5 text-sm text-conteudo hover:bg-fundo-sutil">
            <IconeCamera width="1em" height="1em" />
            Tirar foto
            <input
              type="file"
              accept="image/*"
              capture="environment"
              className="sr-only"
              onChange={(e) => setArquivo(e.target.files?.[0] ?? null)}
            />
          </label>
          {arquivo && <p className="truncate text-xs text-conteudo-sutil">{arquivo.name}</p>}
        </div>
      ) : tipo === "documento" ? (
        <input
          key="documento"
          type="file"
          accept="application/pdf"
          required
          aria-label="Escolher PDF"
          onChange={(e) => setArquivo(e.target.files?.[0] ?? null)}
          className={seletor}
        />
      ) : tipo === "incorporacao" ? (
        <textarea
          required
          rows={3}
          value={url}
          onChange={(e) => setUrl(e.target.value)}
          placeholder={'<iframe src="https://..."></iframe>'}
          aria-label="Código ou endereço para incorporar"
          className={`${campo} py-2 font-mono text-xs`}
        />
      ) : (
        <input
          type="url"
          required
          value={url}
          onChange={(e) => setUrl(e.target.value)}
          placeholder="https://"
          aria-label="Endereço"
          className={`${campo} h-9`}
        />
      )}
      <p className="text-xs text-conteudo-fraco">{atual.dica}</p>
      {/* Sempre montado: depois de criar o cofre, é ele que mostra o
          código de recuperação, já com o cofre aberto. */}
      {deArquivo && <Destravar />}

      <input
        value={titulo}
        maxLength={150}
        onChange={(e) => setTitulo(e.target.value)}
        placeholder="Título (opcional)"
        aria-label="Título"
        className={`${campo} h-9`}
      />

      {salvar.isError && (
        <Alerta tom="erro">{erroLocal || mensagemDoErro(salvar.error)}</Alerta>
      )}

      <div className="flex gap-2">
        <Botao
          tamanho="sm"
          type="submit"
          carregando={salvar.isPending}
          disabled={deArquivo && (!arquivo || cofre.estado !== "aberto")}
        >
          Anexar
        </Botao>
        <Botao tamanho="sm" variante="discreto" onClick={aoFechar}>
          Cancelar
        </Botao>
      </div>
    </form>
  );
}
