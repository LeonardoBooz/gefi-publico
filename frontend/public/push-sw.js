/* Notificações no aparelho (Web Push), importadas pelo service worker do
   PWA (vite.config.ts: workbox.importScripts). O conteúdo chega cifrado do
   servidor (RFC 8291); o navegador decifra e entrega aqui já aberto.
   Sem skipWaiting/claim: a troca de versão é do AvisoAtualizacao. */

self.addEventListener("push", (evento) => {
  let dados = {};
  try {
    dados = evento.data ? evento.data.json() : {};
  } catch {
    dados = { titulo: "Gefi", texto: evento.data ? evento.data.text() : "" };
  }
  evento.waitUntil(
    self.registration.showNotification(dados.titulo || "Gefi", {
      body: dados.texto || "",
      icon: "/marca/gefi-192.png",
      badge: "/marca/gefi-96.png",
      tag: dados.tipo || "gefi",
      data: { link: dados.link || "/" },
    }),
  );
});

self.addEventListener("notificationclick", (evento) => {
  evento.notification.close();
  const destino = new URL(evento.notification.data?.link || "/", self.location.origin).href;
  evento.waitUntil(
    self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((abas) => {
      const aberta = abas.find((aba) => aba.url.startsWith(self.location.origin));
      if (aberta) {
        aberta.navigate(destino);
        return aberta.focus();
      }
      return self.clients.openWindow(destino);
    }),
  );
});
