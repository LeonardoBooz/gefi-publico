import { useMutation } from "@tanstack/react-query";
import { type FormEvent, useEffect, useRef, useState } from "react";
import { useLocation } from "react-router-dom";

import { chamar } from "../api/cliente";
import { mensagemDoErro } from "../autenticacao/useSessao";
import { Alerta } from "../ui/Alerta";
import { Botao } from "../ui/Botao";
import { Campo } from "../ui/Campo";
import { IconeCamera, IconeInseto, IconeLixeira } from "../ui/Icones";
import { CapturaIndisponivel, capturaDisponivel, capturar, pesoEmKb } from "./capturar";

type Recebido = { protocolo: string; com_tela: boolean };

/**
 * Botão de reporte e a tela de preenchimento.
 *
 * Fica num canto, discreto: um relato de problema é exceção, não uma ação
 * do fluxo, e ocupar espaço permanente na interface custaria mais do que
 * rende. Só que precisa estar sempre ao alcance — quem acabou de ver o
 * defeito não deve ter de procurar onde reclamar dele, senão não reclama.
 */
export function ReportarProblema() {
  const [aberto, setAberto] = useState(false);

  return (
    <>
      <button
        type="button"
        onClick={() => setAberto(true)}
        aria-label="Reportar um problema"
        title="Reportar um problema"
        className={[
          "fixed bottom-4 right-4 z-30 flex items-center gap-2 rounded-full",
          "border border-borda bg-superficie px-3 py-2 text-xs font-medium",
          "text-conteudo-sutil shadow-flutuante",
          // Discreto parado, presente quando procurado.
          "opacity-60 transition hover:opacity-100 hover:text-conteudo",
          "focus-visible:opacity-100",
        ].join(" ")}
      >
        <IconeInseto className="shrink-0" />
        <span className="hidden sm:inline">Reportar problema</span>
      </button>

      {aberto && <Formulario aoFechar={() => setAberto(false)} />}
    </>
  );
}

function Formulario({ aoFechar }: { aoFechar: () => void }) {
  const caixa = useRef<HTMLDialogElement>(null);
  const local = useLocation();

  const [titulo, setTitulo] = useState("");
  const [descricao, setDescricao] = useState("");
  const [esperado, setEsperado] = useState("");
  const [tela, setTela] = useState<string | null>(null);
  const [erroDaCaptura, setErroDaCaptura] = useState<string | null>(null);
  const [capturando, setCapturando] = useState(false);
  const [protocolo, setProtocolo] = useState<string | null>(null);

  // Mesmo motivo de `ui/Confirmar`: o <dialog> nativo já entrega prisão de
  // foco, Esc e fundo inerte. Aqui isso pesa mais ainda, porque o
  // formulário tem vários campos por onde o Tab passeia.
  useEffect(() => {
    const dialogo = caixa.current;
    if (dialogo && !dialogo.open) dialogo.showModal();
  }, []);

  const enviar = useMutation({
    mutationFn: () =>
      chamar<Recebido>("/reportes/", {
        metodo: "POST",
        corpo: {
          titulo,
          descricao,
          esperado,
          // A rota do SPA não chega ao servidor de outro jeito.
          url: `${window.location.origin}${local.pathname}${local.search}`,
          navegador: `${navigator.userAgent} · janela ${window.innerWidth}x${window.innerHeight}`,
          tela,
        },
      }),
    onSuccess: (recebido) => setProtocolo(recebido.protocolo),
  });

  async function tirarFoto() {
    setErroDaCaptura(null);
    setCapturando(true);
    // O diálogo é modal e fica por cima de tudo: sem sair da frente, a foto
    // seria a foto dele, e não da tela com o defeito.
    const dialogo = caixa.current;
    dialogo?.close();
    try {
      setTela(await capturar());
    } catch (erro) {
      setErroDaCaptura(
        erro instanceof CapturaIndisponivel
          ? erro.message
          : "Não foi possível capturar a tela.",
      );
    } finally {
      setCapturando(false);
      if (dialogo && !dialogo.open) dialogo.showModal();
    }
  }

  function submeter(evento: FormEvent) {
    evento.preventDefault();
    enviar.mutate();
  }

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
        "m-auto w-[min(34rem,calc(100vw-2rem))] max-h-[calc(100dvh-4rem)]",
        "overflow-y-auto rounded-xl border border-borda bg-superficie p-5",
        "text-conteudo shadow-flutuante backdrop:bg-black/50",
      ].join(" ")}
    >
      {protocolo ? (
        <Recibo protocolo={protocolo} comTela={tela !== null} aoFechar={aoFechar} />
      ) : (
        <form onSubmit={submeter} className="flex flex-col gap-4">
          <header>
            <h2 className="text-base font-semibold">Reportar um problema</h2>
            <p className="mt-1 text-sm text-conteudo-sutil">
              Descreva o que aconteceu. Quanto mais específico, mais rápido o
              problema é encontrado.
            </p>
          </header>

          {enviar.isError && (
            <Alerta tom="erro">{mensagemDoErro(enviar.error)}</Alerta>
          )}

          <Campo
            rotulo="O que deu errado?"
            required
            minLength={3}
            maxLength={120}
            autoFocus
            placeholder="O saldo da conta aparece dobrado"
            value={titulo}
            onChange={(e) => setTitulo(e.target.value)}
          />

          <AreaDeTexto
            rotulo="O que você fez, passo a passo"
            required
            linhas={4}
            maxLength={4000}
            placeholder={
              "1. Entrei em Transações\n2. Lancei uma saída de R$ 10\n3. O cartão da conta mostrou R$ 20"
            }
            valor={descricao}
            aoMudar={setDescricao}
          />

          <AreaDeTexto
            rotulo="O que você esperava que acontecesse"
            linhas={2}
            maxLength={2000}
            ajuda="Opcional, mas ajuda a separar defeito de mal-entendido."
            placeholder="O saldo deveria baixar R$ 10"
            valor={esperado}
            aoMudar={setEsperado}
          />

          <Captura
            tela={tela}
            erro={erroDaCaptura}
            capturando={capturando}
            aoCapturar={tirarFoto}
            aoDescartar={() => {
              setTela(null);
              setErroDaCaptura(null);
            }}
          />

          <ContextoEnviado url={`${local.pathname}${local.search}`} />

          <div className="flex justify-end gap-2">
            <Botao variante="secundario" onClick={aoFechar}>
              Cancelar
            </Botao>
            <Botao
              type="submit"
              carregando={enviar.isPending}
              disabled={titulo.trim().length < 3 || descricao.trim().length < 3}
            >
              Enviar relato
            </Botao>
          </div>
        </form>
      )}
    </dialog>
  );
}

function Captura({
  tela,
  erro,
  capturando,
  aoCapturar,
  aoDescartar,
}: {
  tela: string | null;
  erro: string | null;
  capturando: boolean;
  aoCapturar: () => void;
  aoDescartar: () => void;
}) {
  if (!capturaDisponivel()) {
    return (
      <p className="text-xs text-conteudo-fraco">
        Este navegador não permite anexar uma captura de tela por aqui.
      </p>
    );
  }

  return (
    <div className="flex flex-col gap-2 rounded-lg border border-borda p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-sm font-medium">Captura de tela</span>
        {tela ? (
          <Botao
            tamanho="sm"
            variante="discreto"
            icone={<IconeLixeira />}
            className="text-perigo"
            onClick={aoDescartar}
          >
            Descartar
          </Botao>
        ) : (
          <Botao
            tamanho="sm"
            variante="secundario"
            icone={<IconeCamera />}
            carregando={capturando}
            onClick={aoCapturar}
          >
            Capturar a tela
          </Botao>
        )}
      </div>

      {/* O aviso é o ponto todo desta seção: a foto sai com os valores e os
          nomes reais que estiverem na tela naquele instante, e o arquivo
          depois é aberto por outra pessoa. */}
      <Alerta tom="atencao" titulo="A imagem vai junto como está">
        A captura mostra a tela exatamente como ela aparece — saldos, nomes e
        e-mails de verdade, inclusive de outras pessoas da conta. Confira a
        pré-visualização antes de enviar e feche o que não quiser mostrar.
      </Alerta>

      {erro && <p className="text-xs text-perigo">{erro}</p>}

      {tela ? (
        <figure className="flex flex-col gap-1">
          <img
            src={tela}
            alt="Pré-visualização da captura de tela anexada ao relato"
            className="max-h-56 w-full rounded-md border border-borda object-contain"
          />
          <figcaption className="text-xs text-conteudo-fraco">
            Anexada · {pesoEmKb(tela)} KB. Esta é a imagem que será enviada.
          </figcaption>
        </figure>
      ) : (
        <p className="text-xs text-conteudo-fraco">
          O navegador vai pedir que você escolha a janela ou a aba. Nada é
          capturado sem essa escolha.
        </p>
      )}
    </div>
  );
}

/**
 * Nada de contexto oculto: o que o relato leva além do texto fica escrito.
 * Um formulário que manda dados por baixo é o que faz alguém deixar de
 * usá-lo.
 */
function ContextoEnviado({ url }: { url: string }) {
  return (
    <details className="rounded-lg bg-fundo-sutil p-3 text-xs text-conteudo-sutil">
      <summary className="cursor-pointer font-medium text-conteudo">
        O que mais é enviado com o relato
      </summary>
      <ul className="mt-2 flex list-disc flex-col gap-1 pl-4">
        <li>A página onde você está: {url}</li>
        <li>Seu nome de usuário e e-mail, para podermos voltar e perguntar</li>
        <li>Navegador, versão e tamanho da janela</li>
        <li>A captura de tela, só se você anexar uma</li>
      </ul>
      <p className="mt-2">
        Sua senha e o cookie da sessão não são enviados. O relato fica guardado
        num arquivo do servidor.
      </p>
    </details>
  );
}

function Recibo({
  protocolo,
  comTela,
  aoFechar,
}: {
  protocolo: string;
  comTela: boolean;
  aoFechar: () => void;
}) {
  return (
    <div className="flex flex-col gap-4">
      <Alerta tom="sucesso" titulo="Relato recebido">
        Obrigado — isso é o que faz o problema virar conserto.
      </Alerta>
      <p className="text-sm text-conteudo-sutil">
        Protocolo <strong className="numerico text-conteudo">{protocolo}</strong>
        {comTela ? ", com a captura de tela anexada." : "."}
      </p>
      <div className="flex justify-end">
        <Botao onClick={aoFechar}>Fechar</Botao>
      </div>
    </div>
  );
}

/** `Campo` é de uma linha só; relato precisa de espaço para respirar. */
function AreaDeTexto({
  rotulo,
  valor,
  aoMudar,
  ajuda,
  linhas = 3,
  ...resto
}: {
  rotulo: string;
  valor: string;
  aoMudar: (v: string) => void;
  ajuda?: string;
  linhas?: number;
  required?: boolean;
  maxLength?: number;
  placeholder?: string;
}) {
  return (
    <label className="flex flex-col gap-1.5">
      <span className="text-sm font-medium text-conteudo">{rotulo}</span>
      <textarea
        rows={linhas}
        value={valor}
        onChange={(e) => aoMudar(e.target.value)}
        className={[
          "w-full rounded-md border border-borda-forte bg-superficie px-3 py-2",
          "text-sm text-conteudo placeholder:text-conteudo-fraco",
          "transition-colors duration-150 hover:border-conteudo-fraco",
        ].join(" ")}
        {...resto}
      />
      {ajuda && <span className="text-xs text-conteudo-sutil">{ajuda}</span>}
    </label>
  );
}
