/**
 * Cliente HTTP da API.
 *
 * O cookie de sessão viaja sozinho (`credentials: same-origin`); o que
 * este módulo acrescenta é o token CSRF nos métodos que mudam estado.
 *
 * Não há mais renovação de token nem repetição da requisição após 401: o
 * prazo da sessão desliza no servidor enquanto houver uso, e um 401 aqui
 * significa sessão de fato encerrada — insistir só gastaria requisição.
 */

import { tokenCsrf } from "./sessao";

/**
 * Caminho da API como o navegador precisa pedir.
 *
 * A API se conhece montada na raiz e devolve caminhos assim
 * (`/usuarios/{id}/foto`), mas ela é servida sob `/api` — pelo proxy do
 * Vite em desenvolvimento e pelo nginx em produção. Sem o prefixo, o
 * pedido cai no SPA e volta HTML: uma chamada `fetch` quebra com erro de
 * JSON, e um `<img src>` simplesmente não carrega, sem dizer por quê.
 *
 * Existe exportado porque `<img>` e `<a download>` não passam por
 * `chamar()` e precisam montar o endereço do mesmo jeito.
 */
export function enderecoDaApi(caminho: string): string {
  return `/api${caminho}`;
}

export class ErroDaApi extends Error {
  constructor(
    readonly status: number,
    readonly detalhe: string,
    readonly codigo?: string,
    /**
     * Segundos até valer a pena tentar de novo, quando o servidor disse
     * (Retry-After, RFC 9110 §10.2.3).
     */
    readonly esperarSegundos?: number,
  ) {
    super(detalhe);
    this.name = "ErroDaApi";
  }

  /** 403/429 com código: e-mail não confirmado, conta travada, CSRF... */
  get precisaDeAcao(): boolean {
    return this.codigo !== undefined;
  }

  /** Sessão encerrada: a tela deve mandar o usuário para o login. */
  get expirou(): boolean {
    return this.status === 401;
  }
}

type Opcoes = {
  metodo?: "GET" | "POST" | "PUT" | "DELETE";
  corpo?: unknown;
};

// RFC 9110 §9.2.1: não mudam estado, logo não precisam de prova de origem.
const METODOS_SEGUROS = new Set(["GET", "HEAD", "OPTIONS"]);

async function extrairErro(resposta: Response): Promise<ErroDaApi> {
  let detalhe = resposta.statusText;
  let codigo: string | undefined;
  try {
    const corpo = await resposta.json();
    // O FastAPI devolve `detail` como string ou como lista de erros de
    // validação; nos dois casos queremos algo legível.
    if (typeof corpo?.detail === "string") {
      detalhe = corpo.detail;
    } else if (Array.isArray(corpo?.detail)) {
      detalhe = corpo.detail
        .map((e: { msg?: string }) => e.msg ?? "")
        .filter(Boolean)
        .join("; ");
    }
    codigo = corpo?.codigo;
  } catch {
    // Resposta sem JSON: fica o statusText.
  }

  const esperar = resposta.headers.get("Retry-After");
  return new ErroDaApi(
    resposta.status,
    detalhe,
    codigo,
    esperar ? Number(esperar) : undefined,
  );
}

export async function chamar<T>(caminho: string, opcoes: Opcoes = {}): Promise<T> {
  const metodo = opcoes.metodo ?? "GET";
  const cabecalhos = new Headers();

  if (opcoes.corpo !== undefined) {
    // Exigir JSON também fecha a porta do CSRF por formulário: um <form>
    // só consegue emitir urlencoded, multipart ou text/plain.
    cabecalhos.set("Content-Type", "application/json");
  }

  if (!METODOS_SEGUROS.has(metodo)) {
    const csrf = tokenCsrf();
    if (csrf) cabecalhos.set("X-CSRF-Token", csrf);
  }

  const resposta = await fetch(enderecoDaApi(caminho), {
    method: metodo,
    headers: cabecalhos,
    // O cookie é HttpOnly: só chega ao servidor se pedirmos que as
    // credenciais acompanhem a requisição.
    credentials: "same-origin",
    body: opcoes.corpo === undefined ? undefined : JSON.stringify(opcoes.corpo),
  });

  if (!resposta.ok) throw await extrairErro(resposta);

  if (resposta.status === 204) return undefined as T;
  return (await resposta.json()) as T;
}
