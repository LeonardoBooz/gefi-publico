/**
 * Preparo da foto de perfil antes do envio.
 *
 * O servidor não tem decodificador de imagem instalado — ele confere a
 * assinatura e o tamanho em bytes, e recusa o que não cabe. Quem reduz é
 * o navegador, que já tem canvas e faz isso sem biblioteca nenhuma.
 *
 * Não é confiar no cliente: é dividir o trabalho. Se alguém contornar isto
 * e mandar o original de 12 MP, a API recusa por tamanho. O que a redução
 * evita é que a pessoa honesta receba esse "não".
 */

/** Lado do quadrado final. Avatar grande na tela tem 44px; 256 cobre telas retina com folga. */
const LADO = 256;

/** Acima disso o navegador trava ao decodificar antes mesmo de reduzir. */
const ORIGINAL_MAX_BYTES = 12 * 1024 * 1024;

export class ImagemInvalida extends Error {}

function carregar(arquivo: File): Promise<HTMLImageElement> {
  return new Promise((resolver, rejeitar) => {
    const endereco = URL.createObjectURL(arquivo);
    const imagem = new Image();
    imagem.onload = () => {
      URL.revokeObjectURL(endereco);
      resolver(imagem);
    };
    imagem.onerror = () => {
      URL.revokeObjectURL(endereco);
      rejeitar(new ImagemInvalida("Não consegui abrir esse arquivo como imagem."));
    };
    imagem.src = endereco;
  });
}

/**
 * Recorta o centro num quadrado e reduz para 256×256.
 *
 * Recorte central e não deformação: espremer um retrato para caber num
 * quadrado deixa a pessoa com a cara achatada, que é pior do que cortar
 * as bordas.
 */
export async function prepararFoto(arquivo: File): Promise<string> {
  if (!arquivo.type.startsWith("image/")) {
    throw new ImagemInvalida("Escolha um arquivo de imagem.");
  }
  if (arquivo.size > ORIGINAL_MAX_BYTES) {
    throw new ImagemInvalida("Essa imagem é grande demais — escolha uma menor.");
  }

  const imagem = await carregar(arquivo);
  const lado = Math.min(imagem.naturalWidth, imagem.naturalHeight);
  if (!lado) throw new ImagemInvalida("Essa imagem parece estar vazia.");

  const tela = document.createElement("canvas");
  tela.width = LADO;
  tela.height = LADO;

  const pincel = tela.getContext("2d");
  if (!pincel) throw new ImagemInvalida("O navegador não abriu o canvas.");

  pincel.drawImage(
    imagem,
    (imagem.naturalWidth - lado) / 2,
    (imagem.naturalHeight - lado) / 2,
    lado,
    lado,
    0,
    0,
    LADO,
    LADO,
  );

  // JPEG e não PNG: foto de pessoa é tom contínuo, onde o JPEG fica muito
  // menor sem diferença visível. (No reporte de problema é o contrário —
  // lá é texto e linha fina, e o JPEG borraria.)
  return tela.toDataURL("image/jpeg", 0.85);
}

/** Lado maior de uma imagem anexada: nítida em tela cheia, leve no envio. */
const ANEXO_LADO_MAX = 1600;

/**
 * Reduz a imagem de um anexo mantendo a proporção (nada de recorte: aqui a
 * foto inteira importa). JPEG pelo mesmo motivo da foto de perfil.
 */
export async function prepararAnexo(arquivo: File): Promise<string> {
  if (!arquivo.type.startsWith("image/")) {
    throw new ImagemInvalida("Escolha um arquivo de imagem.");
  }
  if (arquivo.size > ORIGINAL_MAX_BYTES) {
    throw new ImagemInvalida("Essa imagem é grande demais — escolha uma menor.");
  }
  const imagem = await carregar(arquivo);
  const { naturalWidth: largura, naturalHeight: altura } = imagem;
  if (!largura || !altura) throw new ImagemInvalida("Essa imagem parece estar vazia.");

  const escala = Math.min(1, ANEXO_LADO_MAX / Math.max(largura, altura));
  const tela = document.createElement("canvas");
  tela.width = Math.round(largura * escala);
  tela.height = Math.round(altura * escala);
  const pincel = tela.getContext("2d");
  if (!pincel) throw new ImagemInvalida("O navegador não abriu o canvas.");
  // Fundo branco: PNG transparente viraria preto no JPEG.
  pincel.fillStyle = "#fff";
  pincel.fillRect(0, 0, tela.width, tela.height);
  pincel.drawImage(imagem, 0, 0, tela.width, tela.height);
  return tela.toDataURL("image/jpeg", 0.85);
}
