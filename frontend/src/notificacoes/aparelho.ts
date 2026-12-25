/**
 * Inscrever este navegador no Web Push. A chave pública VAPID vem do
 * servidor; a inscrição (endpoint + chaves do aparelho) volta para ele.
 */

import { chamar } from "../api/cliente";
import type { PreferenciasRead } from "../api/tipos";

export function pushSuportado(): boolean {
  return "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;
}

function chaveParaBytes(base64url: string): Uint8Array<ArrayBuffer> {
  const base64 = (base64url + "=".repeat((4 - (base64url.length % 4)) % 4)).replace(/-/g, "+").replace(/_/g, "/");
  const bruto = atob(base64);
  return Uint8Array.from(bruto, (c) => c.charCodeAt(0));
}

/**
 * O service worker do PWA (que importa public/push-sw.js). Em
 * desenvolvimento o PWA não registra nenhum, então registra só o de push.
 */
async function registro(): Promise<ServiceWorkerRegistration> {
  const existente = await navigator.serviceWorker.getRegistration("/");
  if (existente) return existente;
  if (import.meta.env.DEV) return navigator.serviceWorker.register("/push-sw.js");
  return navigator.serviceWorker.ready;
}

export async function inscricaoAtual(): Promise<PushSubscription | null> {
  if (!pushSuportado()) return null;
  const reg = await navigator.serviceWorker.getRegistration("/");
  return reg ? reg.pushManager.getSubscription() : null;
}

function nomeDoAparelho(): string {
  const ua = navigator.userAgent;
  const sistema = /Android/.test(ua) ? "Android" : /iPhone|iPad/.test(ua) ? "iPhone" : /Windows/.test(ua) ? "Windows" : /Mac/.test(ua) ? "Mac" : /Linux/.test(ua) ? "Linux" : "";
  const navegador = /Edg\//.test(ua) ? "Edge" : /Firefox\//.test(ua) ? "Firefox" : /Chrome\//.test(ua) ? "Chrome" : /Safari\//.test(ua) ? "Safari" : "Navegador";
  return [navegador, sistema].filter(Boolean).join(" no ");
}

export class PushNegado extends Error {}

export async function ativarNesteAparelho(chavePublica: string): Promise<PreferenciasRead> {
  const permissao = await Notification.requestPermission();
  if (permissao !== "granted") {
    throw new PushNegado("O navegador não deu permissão para notificações. Libere nas configurações do site.");
  }
  const reg = await registro();
  const inscricao =
    (await reg.pushManager.getSubscription()) ??
    (await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: chaveParaBytes(chavePublica) }));
  const json = inscricao.toJSON();
  return chamar<PreferenciasRead>("/notificacoes/aparelhos", {
    metodo: "POST",
    corpo: { endpoint: json.endpoint, p256dh: json.keys?.p256dh, auth: json.keys?.auth, aparelho: nomeDoAparelho() },
  });
}

export async function desativarNesteAparelho(): Promise<PreferenciasRead | null> {
  const inscricao = await inscricaoAtual();
  if (!inscricao) return null;
  const endpoint = inscricao.endpoint;
  await inscricao.unsubscribe();
  return chamar<PreferenciasRead>("/notificacoes/aparelhos/remover", { metodo: "POST", corpo: { endpoint } });
}
