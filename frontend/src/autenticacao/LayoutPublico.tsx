import type { ReactNode } from "react";
import { Link } from "react-router-dom";

import { IconeCheque, IconeLua, IconeSol } from "../ui/Icones";
import { Marca, Mascote, type Pose } from "../ui/Marca";
import { useTema } from "../tema";
import { atraso } from "../ui/Movimento";

/**
 * Moldura das telas de fora da aplicação: entrar, cadastrar, recuperar.
 *
 * Sem sidebar: o usuário ainda não está dentro do produto, e uma navegação
 * que ele não pode usar só confunde. Em telas largas, ao lado do formulário,
 * um painel da marca com o Gefi numa pose que combina com o momento.
 */
export function LayoutPublico({
  titulo,
  subtitulo,
  children,
  rodape,
  pose = "saudacao",
}: {
  titulo: string;
  subtitulo?: string;
  children: ReactNode;
  rodape?: ReactNode;
  pose?: Pose;
}) {
  const { tema, alternar } = useTema();

  return (
    <div className="grid min-h-dvh bg-fundo lg:grid-cols-[1fr_minmax(0,40rem)]">
      <div className="flex min-h-dvh flex-col">
        <header className="flex items-center justify-between px-4 py-5 sm:px-8">
          <Link to="/" aria-label="Página inicial do Gefi" className="rounded-md">
            <Marca />
          </Link>
          <button
            type="button"
            onClick={alternar}
            aria-label={tema === "claro" ? "Usar modo escuro" : "Usar modo claro"}
            className="rounded-md p-2 text-conteudo-sutil hover:bg-fundo-sutil hover:text-conteudo"
          >
            {tema === "claro" ? <IconeLua /> : <IconeSol />}
          </button>
        </header>

        <main className="flex flex-1 items-center justify-center px-4 py-6">
          <div className="w-full max-w-sm">
            {/* No celular o painel some; o Gefi aparece pequeno sobre o título. */}
            <Mascote pose={pose} exibido={88} className="saltar mb-3 size-22 lg:hidden" />
            <div className="entrar mb-6">
              <h1 className="text-2xl font-bold tracking-tight text-conteudo">{titulo}</h1>
              {subtitulo && <p className="mt-1.5 text-sm text-conteudo-sutil">{subtitulo}</p>}
            </div>

            <div className="entrar rounded-2xl border border-borda bg-superficie p-6 shadow-flutuante" style={atraso(120)}>
              {children}
            </div>

            {rodape && (
              <div className="entrar mt-5 text-center text-sm text-conteudo-sutil" style={atraso(240)}>
                {rodape}
              </div>
            )}
          </div>
        </main>

        <footer className="px-4 pb-6 text-center text-xs text-conteudo-fraco">
          Organize hoje. Construa o seu amanhã.
        </footer>
      </div>

      <PainelDaMarca pose={pose} />
    </div>
  );
}

/** Marinho fixo nos dois temas: é a cor do ícone, não uma superfície do tema. */
function PainelDaMarca({ pose }: { pose: Pose }) {
  return (
    <aside
      aria-hidden="true"
      className="relative hidden overflow-hidden bg-[radial-gradient(120%_90%_at_70%_20%,#1d3a6e_0%,#0b1b3d_55%,#061127_100%)] text-white lg:flex lg:flex-col lg:justify-between lg:p-12"
    >
      {/* As duas folhas do ícone, grandes e desfocadas, como luz ambiente. */}
      <span className="derivar absolute -right-16 top-24 h-72 w-40 rotate-[35deg] rounded-full bg-[#7ed957]/20 blur-3xl" />
      <span className="derivar absolute -left-10 bottom-10 h-60 w-60 rounded-full bg-[#3f73c8]/25 blur-3xl" style={atraso(-7000)} />

      <div className="relative">
        <p className="entrar text-3xl font-bold leading-tight tracking-tight" style={atraso(150)}>
          Organize hoje.
          <br />
          <span className="text-[#95e86d]">Construa o seu amanhã.</span>
        </p>
        <ul className="mt-6 flex flex-col gap-2.5 text-sm text-white/80">
          {[
            "O ano inteiro num painel, com plano e ritmo",
            "Caixas compartilhados com quem você divide a vida",
            "Alertas para as datas que importam",
          ].map((t, i) => (
            <li key={t} className="entrar flex items-center gap-2" style={atraso(300 + i * 90)}>
              <IconeCheque className="shrink-0 text-[#95e86d]" />
              {t}
            </li>
          ))}
        </ul>
      </div>

      <Mascote pose={pose} exibido={420} prioridade className="mascote-vivo relative mx-auto -mb-12 w-full max-w-[26rem] drop-shadow-2xl"
        style={atraso(250)}
      />
    </aside>
  );
}
