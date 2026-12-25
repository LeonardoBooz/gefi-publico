/**
 * Criptografia do cofre, toda no navegador (Web Crypto). Desenho em
 * docs/cofre.md; o espelho em Python, para os testes, é
 * tests/cofre_cliente.py.
 *
 * - Cada pessoa tem um par RSA-OAEP 3072/SHA-256. A pública vai aberta ao
 *   servidor; a privada só sai daqui cifrada com AES-256-GCM, por uma
 *   chave derivada da frase (PBKDF2-SHA256, 600 mil iterações). Uma
 *   segunda cópia é cifrada pelo código de recuperação.
 * - Cada arquivo ganha uma chave AES-256-GCM nova. O arquivo vai cifrado
 *   com ela, e ela vai cifrada com a pública de cada pessoa autorizada.
 *
 * O servidor nunca recebe a frase, o código, a privada aberta nem a chave
 * de um arquivo aberta.
 */

import type { ArquivoCifrado, ConteudoRead, Destinatario, PrivadaCifrada } from "../api/tipos";

const ITERACOES = 600_000;
const RSA: RsaHashedKeyGenParams = {
  name: "RSA-OAEP",
  modulusLength: 3072,
  publicExponent: new Uint8Array([1, 0, 1]),
  hash: "SHA-256",
};

export function paraBase64(dados: ArrayBuffer | Uint8Array): string {
  const bytes = dados instanceof Uint8Array ? dados : new Uint8Array(dados);
  let texto = "";
  for (let i = 0; i < bytes.length; i += 0x8000) {
    texto += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  }
  return btoa(texto);
}

export function deBase64(texto: string): Uint8Array<ArrayBuffer> {
  const bruto = atob(texto);
  const bytes = new Uint8Array(bruto.length);
  for (let i = 0; i < bruto.length; i++) bytes[i] = bruto.charCodeAt(i);
  return bytes;
}

function aleatorio(n: number): Uint8Array<ArrayBuffer> {
  return crypto.getRandomValues(new Uint8Array(n));
}

async function chaveDaFrase(segredo: string, sal: Uint8Array<ArrayBuffer>, iteracoes: number) {
  const base = await crypto.subtle.importKey(
    "raw",
    new TextEncoder().encode(segredo.normalize("NFC")),
    "PBKDF2",
    false,
    ["deriveKey"],
  );
  return crypto.subtle.deriveKey(
    { name: "PBKDF2", salt: sal, iterations: iteracoes, hash: "SHA-256" },
    base,
    { name: "AES-GCM", length: 256 },
    false,
    ["encrypt", "decrypt"],
  );
}

/** A privada cifrada por um segredo (a frase ou o código de recuperação). */
export async function trancar(privada: CryptoKey, segredo: string): Promise<PrivadaCifrada> {
  const sal = aleatorio(16);
  const iv = aleatorio(12);
  const chave = await chaveDaFrase(segredo, sal, ITERACOES);
  const der = await crypto.subtle.exportKey("pkcs8", privada);
  const cifrado = await crypto.subtle.encrypt({ name: "AES-GCM", iv }, chave, der);
  return { cifrado: paraBase64(cifrado), iv: paraBase64(iv), sal: paraBase64(sal), iteracoes: ITERACOES };
}

export class SegredoErrado extends Error {}

/**
 * Abre a privada. Fica exportável só para poder ser trancada de novo (troca
 * de frase); vive na memória da aba e some ao sair ou recarregar.
 */
export async function destrancar(trancada: PrivadaCifrada, segredo: string): Promise<CryptoKey> {
  const chave = await chaveDaFrase(segredo, deBase64(trancada.sal), trancada.iteracoes);
  let der: ArrayBuffer;
  try {
    der = await crypto.subtle.decrypt(
      { name: "AES-GCM", iv: deBase64(trancada.iv) },
      chave,
      deBase64(trancada.cifrado),
    );
  } catch {
    // GCM autentica: segredo errado não abre "lixo", simplesmente falha.
    throw new SegredoErrado("Não confere.");
  }
  return crypto.subtle.importKey("pkcs8", der, { name: "RSA-OAEP", hash: "SHA-256" }, true, ["decrypt"]);
}

export async function gerarPar(): Promise<{ privada: CryptoKey; publica: string }> {
  const par = await crypto.subtle.generateKey(RSA, true, ["encrypt", "decrypt"]);
  const publica = await crypto.subtle.exportKey("spki", par.publicKey);
  return { privada: par.privateKey, publica: paraBase64(publica) };
}

/** 24 caracteres sem ambiguidade (sem 0/O, 1/I/L), em grupos de 4. */
export function codigoDeRecuperacao(): string {
  const alfabeto = "ABCDEFGHJKMNPQRSTUVWXYZ23456789";
  const bytes = aleatorio(24);
  const letras = Array.from(bytes, (b) => alfabeto[b % alfabeto.length]);
  return letras.join("").match(/.{4}/g)!.join("-");
}

/** O código como a pessoa digitar: sem espaços nem traços, em maiúsculas. */
export function normalizarCodigo(codigo: string): string {
  return codigo.toUpperCase().replace(/[^A-Z0-9]/g, "").match(/.{1,4}/g)?.join("-") ?? "";
}

async function embrulhar(chaveCrua: ArrayBuffer, publica: string): Promise<string> {
  const chave = await crypto.subtle.importKey(
    "spki",
    deBase64(publica),
    { name: "RSA-OAEP", hash: "SHA-256" },
    false,
    ["encrypt"],
  );
  return paraBase64(await crypto.subtle.encrypt({ name: "RSA-OAEP" }, chave, chaveCrua));
}

async function chavesPara(chaveCrua: ArrayBuffer, destinos: Destinatario[]) {
  return Promise.all(
    destinos
      .filter((d) => d.publica)
      .map(async (d) => ({ usuario_id: d.usuario_id, chave: await embrulhar(chaveCrua, d.publica!) })),
  );
}

/** O arquivo cifrado e a chave dele cifrada para cada autorizado com cofre. */
export async function cifrarArquivo(
  conteudo: ArrayBuffer | Uint8Array<ArrayBuffer>,
  mime: ArquivoCifrado["mime"],
  destinos: Destinatario[],
): Promise<ArquivoCifrado> {
  const chave = await crypto.subtle.generateKey({ name: "AES-GCM", length: 256 }, true, ["encrypt"]);
  const iv = aleatorio(12);
  const cifrado = await crypto.subtle.encrypt({ name: "AES-GCM", iv }, chave, conteudo);
  const crua = await crypto.subtle.exportKey("raw", chave);
  return { cifrado: paraBase64(cifrado), iv: paraBase64(iv), mime, chaves: await chavesPara(crua, destinos) };
}

async function chaveDoArquivo(conteudo: ConteudoRead, privada: CryptoKey): Promise<ArrayBuffer> {
  return crypto.subtle.decrypt({ name: "RSA-OAEP" }, privada, deBase64(conteudo.chave!));
}

export async function decifrarArquivo(conteudo: ConteudoRead, privada: CryptoKey): Promise<Blob> {
  const crua = await chaveDoArquivo(conteudo, privada);
  const chave = await crypto.subtle.importKey("raw", crua, "AES-GCM", false, ["decrypt"]);
  const aberto = await crypto.subtle.decrypt(
    { name: "AES-GCM", iv: deBase64(conteudo.iv!) },
    chave,
    deBase64(conteudo.cifrado),
  );
  return new Blob([aberto], { type: conteudo.mime });
}

/** A chave de um arquivo que eu abro, cifrada para quem chegou depois. */
export async function repassarChave(conteudo: ConteudoRead, privada: CryptoKey, destinos: Destinatario[]) {
  return chavesPara(await chaveDoArquivo(conteudo, privada), destinos);
}
