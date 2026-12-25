/**
 * Captura de tela, sem biblioteca nova.
 *
 * Usa `getDisplayMedia`, a API de compartilhamento de tela do navegador, em
 * vez de redesenhar o DOM num canvas (o que html2canvas faz). A diferença
 * importa justamente aqui: quem redesenha o DOM produz uma aproximação, e
 * erra exatamente nos casos que interessam num relato visual — sombra,
 * `backdrop-filter`, fonte que não carregou, elemento fora de posição. O
 * que sai daqui é o pixel que a pessoa está vendo.
 *
 * O preço é o consentimento explícito: o navegador mostra o seletor de
 * janela a cada captura, e a pessoa escolhe o que compartilhar. Isso é uma
 * garantia, não um defeito — ninguém tira foto da tela de alguém sem que
 * essa pessoa aponte o que vai ser fotografado.
 *
 * Exige contexto seguro (https ou localhost). Onde não houver, `capturar`
 * lança com uma mensagem que a tela mostra, e o relato segue sem imagem.
 */

/** Maior lado da imagem final. Acima disso não se enxerga mais nada novo. */
const LADO_MAXIMO = 1600;

export class CapturaIndisponivel extends Error {}

type MediaComPreferencia = DisplayMediaStreamOptions & {
  /** Só no Chromium: já deixa a aba atual em primeiro na lista. */
  preferCurrentTab?: boolean;
};

function suportada(): boolean {
  return typeof navigator !== "undefined"
    && navigator.mediaDevices?.getDisplayMedia !== undefined;
}

export const capturaDisponivel = suportada;

/** Espera o vídeo ter dimensão e um quadro pronto para desenhar. */
function primeiroQuadro(video: HTMLVideoElement): Promise<void> {
  return new Promise((resolver, rejeitar) => {
    // `requestVideoFrameCallback` garante um quadro desenhável; onde não
    // existir, `loadeddata` é a melhor aproximação disponível.
    const comQuadro = video as HTMLVideoElement & {
      requestVideoFrameCallback?: (cb: () => void) => number;
    };

    const pronto = () => resolver();
    const falhou = () => rejeitar(new CapturaIndisponivel("O vídeo da captura não carregou."));

    video.addEventListener("error", falhou, { once: true });

    if (comQuadro.requestVideoFrameCallback) {
      comQuadro.requestVideoFrameCallback(pronto);
    } else {
      video.addEventListener("loadeddata", pronto, { once: true });
    }
  });
}

/**
 * Pede uma captura e devolve um PNG em data URL.
 *
 * Lança `CapturaIndisponivel` quando o navegador não suporta ou a pessoa
 * cancela o seletor — os dois casos em que a tela deve seguir sem imagem.
 */
export async function capturar(): Promise<string> {
  if (!suportada()) {
    throw new CapturaIndisponivel(
      "Este navegador não permite capturar a tela por aqui.",
    );
  }

  let fluxo: MediaStream;
  try {
    const opcoes: MediaComPreferencia = {
      video: { displaySurface: "browser" },
      audio: false,
      preferCurrentTab: true,
    };
    fluxo = await navigator.mediaDevices.getDisplayMedia(opcoes);
  } catch {
    // Inclui o cancelamento no seletor, que não é erro nenhum.
    throw new CapturaIndisponivel("Captura cancelada.");
  }

  const video = document.createElement("video");
  video.srcObject = fluxo;
  video.muted = true;

  try {
    await video.play();
    await primeiroQuadro(video);

    const largura = video.videoWidth;
    const altura = video.videoHeight;
    if (!largura || !altura) {
      throw new CapturaIndisponivel("A captura veio vazia.");
    }

    const escala = Math.min(1, LADO_MAXIMO / Math.max(largura, altura));
    const tela = document.createElement("canvas");
    tela.width = Math.round(largura * escala);
    tela.height = Math.round(altura * escala);

    const pincel = tela.getContext("2d");
    if (!pincel) throw new CapturaIndisponivel("O navegador não abriu o canvas.");
    pincel.drawImage(video, 0, 0, tela.width, tela.height);

    // PNG e não JPEG: a tela é texto e linha fina, que o JPEG borra —
    // e borrão é o que impede de ler o número errado no relato.
    return tela.toDataURL("image/png");
  } finally {
    // Sem isto o navegador continua mostrando "esta aba está sendo
    // compartilhada" para sempre.
    for (const trilha of fluxo.getTracks()) trilha.stop();
    video.srcObject = null;
  }
}

/** Tamanho aproximado, em KB, de uma data URL base64. */
export function pesoEmKb(dataUrl: string): number {
  const base64 = dataUrl.slice(dataUrl.indexOf(",") + 1);
  return Math.round((base64.length * 3) / 4 / 1024);
}
