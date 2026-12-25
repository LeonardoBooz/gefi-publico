/**
 * O apelido de quem convidou, guardado neste aparelho desde que a pessoa
 * abriu o link até ela se cadastrar (às vezes ela volta no dia seguinte).
 */
const CHAVE = "gefi.convite";

export function guardarConvite(apelido: string) {
  try {
    localStorage.setItem(CHAVE, apelido);
  } catch {
    // Sem armazenamento (aba anônima, bloqueio): o convite só não conta.
  }
}

export function conviteGuardado(): string | undefined {
  try {
    return localStorage.getItem(CHAVE) ?? undefined;
  } catch {
    return undefined;
  }
}

export function esquecerConvite() {
  try {
    localStorage.removeItem(CHAVE);
  } catch {
    /* idem */
  }
}
