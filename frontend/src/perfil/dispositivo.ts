/**
 * Traduz o `User-Agent` para algo que a pessoa reconheça.
 *
 * A pergunta que a lista de sessões existe para responder é "isto fui eu?".
 * Uma string de 120 caracteres com `Mozilla/5.0 (X11; Linux x86_64)
 * AppleWebKit/537.36 (KHTML, like Gecko)` não responde — ninguém compara
 * isso com a própria memória. "Chrome no Linux" responde.
 *
 * É palpite, e assumidamente: o cabeçalho vem do cliente e pode ser
 * forjado. Serve para reconhecer, nunca para autorizar — por isso o
 * servidor também guarda o IP, e por isso encerrar a sessão está a um
 * clique de distância em vez de exigir certeza.
 */

const NAVEGADORES: [RegExp, string][] = [
  // Ordem importa, e é a parte fácil de errar: Edge, Opera, Brave e
  // Samsung Internet TAMBÉM se dizem Chrome, e todo Chromium se diz
  // Safari no fim da string. Quem casar primeiro vence, então o mais
  // específico vem antes.
  [/Edg[A-Z]?\//, "Edge"],
  [/OPR\/|Opera\//, "Opera"],
  [/SamsungBrowser\//, "Samsung Internet"],
  [/Firefox\/|FxiOS\//, "Firefox"],
  [/CriOS\//, "Chrome"],
  // Sem `\b` antes de Chrome: `HeadlessChrome/` tem letra colada e a
  // borda de palavra não casaria — aí a string cairia no `Safari/` do
  // fim e o Chrome apareceria como Safari.
  [/Chrome\/|Chromium\//, "Chrome"],
  [/Safari\//, "Safari"],
];

const SISTEMAS: [RegExp, string][] = [
  [/\bAndroid\b/, "Android"],
  [/\biPhone\b/, "iPhone"],
  [/\biPad\b/, "iPad"],
  [/\bWindows NT\b/, "Windows"],
  // `Mac OS X` aparece no iOS também, então vem depois de iPhone/iPad.
  [/\bMac OS X\b|\bMacintosh\b/, "macOS"],
  [/\bCrOS\b/, "ChromeOS"],
  [/\bLinux\b|\bX11\b/, "Linux"],
];

function achar(tabela: [RegExp, string][], texto: string): string | null {
  for (const [padrao, nome] of tabela) {
    if (padrao.test(texto)) return nome;
  }
  return null;
}

export function descreverDispositivo(
  // `undefined` além de `null`: o campo é opcional no schema da API, e
  // sessão antiga gravada antes da coluna existir vem sem ele.
  userAgent: string | null | undefined,
): string {
  if (!userAgent?.trim()) return "Dispositivo não identificado";

  const navegador = achar(NAVEGADORES, userAgent);
  const sistema = achar(SISTEMAS, userAgent);

  if (navegador && sistema) return `${navegador} no ${sistema}`;
  if (navegador) return navegador;
  if (sistema) return sistema;

  // Nada reconhecido: mostra o começo do cru em vez de mentir um nome.
  // Acontece com cliente de API e navegador exótico, e ver a string é
  // mais útil do que ver "Desconhecido".
  return userAgent.slice(0, 40);
}
