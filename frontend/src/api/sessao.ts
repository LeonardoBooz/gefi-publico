/**
 * A sessão não mora mais aqui.
 *
 * Antes este arquivo guardava o token no `localStorage` e serializava a
 * renovação numa promessa única. Nada disso existe agora:
 *
 * - o token virou um cookie `HttpOnly`, que o navegador anexa sozinho e
 *   que JavaScript nenhum consegue ler — nem o nosso, nem o de um XSS;
 * - o prazo desliza no servidor a cada requisição, então não há o que
 *   renovar pelo cliente e não há corrida para serializar.
 *
 * O que sobrou é o token CSRF. Ele vem num cookie legível de propósito:
 * o cliente precisa copiá-lo para o cabeçalho `X-CSRF-Token`, e é essa
 * cópia que prova que a requisição partiu da nossa página. Outro site não
 * lê nossos cookies, logo não consegue fazer essa cópia.
 */

// Em produção o cookie sai com o prefixo `__Host-`, que o navegador só
// aceita com Secure + Path=/ e sem Domain. Em desenvolvimento, sobre http,
// o prefixo não pode existir — por isso os dois nomes.
const NOMES_CSRF = ["__Host-gefi_csrf", "gefi_csrf"];

export function tokenCsrf(): string | null {
  for (const nome of NOMES_CSRF) {
    const achado = document.cookie
      .split("; ")
      .find((parte) => parte.startsWith(`${nome}=`));
    if (achado) return decodeURIComponent(achado.slice(nome.length + 1));
  }
  return null;
}

/**
 * Há sessão aparente neste navegador?
 *
 * "Aparente" é o termo certo: o cookie de CSRF é apenas um indício, e o
 * cookie de sessão — o que vale — é invisível daqui. Serve para escolher
 * a primeira tela sem piscar, nunca como controle de acesso. Quem decide
 * é o servidor, e a resposta dele é 401.
 */
export function pareceAutenticado(): boolean {
  return tokenCsrf() !== null;
}
