/**
 * O tour guiado: destaca um elemento da tela por passo, com a fala do Gefi
 * num balão ao lado.
 *
 * O roteiro vem de `conteudo.ts`. O destaque é um recorte com sombra gigante
 * (`box-shadow: 0 0 0 9999px`) que desliza de um alvo para o outro com
 * transição de posição e tamanho. Sem alvo visível, o balão fica no centro.
 * Teclado: setas avançam e voltam, Esc sai. Se o passo tiver `narracao`, o
 * áudio toca junto e o texto continua lá, como legenda.
 */
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { useLocation, useNavigate } from "react-router-dom";

import { Mascote } from "../ui/Marca";
import { menosMovimento } from "../ui/Movimento";
import { tutorialPorId, type Tutorial } from "./conteudo";

const CHAVE_VISTOS = "gefi.tutoriais.vistos";

export function tutoriaisVistos(): string[] {
  try {
    return JSON.parse(localStorage.getItem(CHAVE_VISTOS) ?? "[]");
  } catch {
    return [];
  }
}

function marcarVisto(id: string) {
  const vistos = new Set(tutoriaisVistos());
  vistos.add(id);
  localStorage.setItem(CHAVE_VISTOS, JSON.stringify([...vistos]));
}

type Contexto = { iniciar: (id: string) => void; ativo: string | null };
const ContextoTutorial = createContext<Contexto>({ iniciar: () => {}, ativo: null });

export function useTutorial() {
  return useContext(ContextoTutorial);
}

export function ProvedorTutorial({ children }: { children: ReactNode }) {
  const [tutorial, setTutorial] = useState<Tutorial | null>(null);
  const iniciar = useCallback((id: string) => setTutorial(tutorialPorId(id) ?? null), []);
  const encerrar = useCallback(() => {
    if (tutorial) marcarVisto(tutorial.id);
    setTutorial(null);
  }, [tutorial]);

  return (
    <ContextoTutorial.Provider value={{ iniciar, ativo: tutorial?.id ?? null }}>
      {children}
      {tutorial && <Guia key={tutorial.id} tutorial={tutorial} aoEncerrar={encerrar} />}
    </ContextoTutorial.Provider>
  );
}

type Caixa = { x: number; y: number; l: number; a: number };
const FOLGA = 8;

/** Primeiro elemento com o alvo que esteja de fato visível (há dois sinos: celular e computador). */
function acharAlvo(alvo: string): HTMLElement | null {
  const todos = document.querySelectorAll<HTMLElement>(`[data-tutorial="${alvo}"]`);
  for (const el of todos) {
    const r = el.getBoundingClientRect();
    if (r.width > 0 && r.height > 0 && r.right > 0 && r.left < window.innerWidth) return el;
  }
  return null;
}

function Guia({ tutorial, aoEncerrar }: { tutorial: Tutorial; aoEncerrar: () => void }) {
  const [i, setI] = useState(0);
  const [caixa, setCaixa] = useState<Caixa | null>(null);
  const navegar = useNavigate();
  const { pathname } = useLocation();
  const balao = useRef<HTMLDivElement>(null);
  const audio = useRef<HTMLAudioElement | null>(null);
  const passo = tutorial.passos[i]!;
  const ultimo = i === tutorial.passos.length - 1;

  // Leva para a rota do passo (ou a do tutorial, no começo).
  const rota = passo.rota ?? (i === 0 ? tutorial.rota : undefined);
  useEffect(() => {
    if (rota && pathname !== rota) navegar(rota);
  }, [rota, pathname, navegar]);

  // Acha o alvo, rola até ele e acompanha rolagem e redimensionamento. A
  // tela pode ainda estar carregando: tenta por até 2 segundos.
  useLayoutEffect(() => {
    setCaixa(null);
    if (!passo.alvo) return;
    let el: HTMLElement | null = null;
    let tentativas = 0;
    let timer = 0;
    const medir = () => {
      if (!el) return;
      const r = el.getBoundingClientRect();
      setCaixa({ x: r.left - FOLGA, y: r.top - FOLGA, l: r.width + FOLGA * 2, a: r.height + FOLGA * 2 });
    };
    const procurar = () => {
      el = acharAlvo(passo.alvo!);
      if (el) {
        el.scrollIntoView({ block: "center", behavior: menosMovimento() ? "auto" : "smooth" });
        medir();
        // A rolagem suave termina depois: mede de novo.
        timer = window.setTimeout(medir, 450);
      } else if (tentativas++ < 20) {
        timer = window.setTimeout(procurar, 100);
      }
    };
    procurar();
    window.addEventListener("resize", medir);
    window.addEventListener("scroll", medir, true);
    return () => {
      window.clearTimeout(timer);
      window.removeEventListener("resize", medir);
      window.removeEventListener("scroll", medir, true);
    };
  }, [passo.alvo, pathname]);

  // Narração, quando existir. Falha de áudio não interrompe o tour.
  useEffect(() => {
    audio.current?.pause();
    audio.current = null;
    if (!passo.narracao) return;
    const a = new Audio(passo.narracao);
    audio.current = a;
    a.play().catch(() => {});
    return () => a.pause();
  }, [passo.narracao]);

  const avancar = useCallback(() => (ultimo ? aoEncerrar() : setI((n) => n + 1)), [ultimo, aoEncerrar]);
  const voltar = useCallback(() => setI((n) => Math.max(0, n - 1)), []);

  useEffect(() => {
    const tecla = (e: KeyboardEvent) => {
      if (e.key === "Escape") aoEncerrar();
      else if (e.key === "ArrowRight") avancar();
      else if (e.key === "ArrowLeft") voltar();
    };
    window.addEventListener("keydown", tecla);
    return () => window.removeEventListener("keydown", tecla);
  }, [avancar, voltar, aoEncerrar]);

  useEffect(() => {
    balao.current?.focus();
  }, [i]);

  // Balão abaixo do alvo se couber, senão acima; no celular, sempre embaixo.
  const largura = Math.min(360, window.innerWidth - 24);
  let estilo: React.CSSProperties;
  if (caixa && window.innerWidth >= 640) {
    const abaixo = caixa.y + caixa.a + 12;
    const cabeAbaixo = abaixo + 220 < window.innerHeight;
    const ladoDireito = caixa.x + caixa.l + 12 + largura < window.innerWidth;
    // Alvos altos e estreitos (itens do menu) ficam melhor com o balão ao lado.
    if (caixa.x < 300 && ladoDireito && caixa.l < 280) {
      estilo = { left: caixa.x + caixa.l + 12, top: Math.min(Math.max(12, caixa.y), window.innerHeight - 240) };
    } else {
      estilo = {
        left: Math.min(Math.max(12, caixa.x + caixa.l / 2 - largura / 2), window.innerWidth - largura - 12),
        top: cabeAbaixo ? abaixo : Math.max(12, caixa.y - 232),
      };
    }
  } else if (caixa) {
    estilo = { left: 12, right: 12, bottom: 12 };
  } else {
    estilo = { left: "50%", top: "50%", transform: "translate(-50%, -50%)" };
  }

  return (
    <div className="fixed inset-0 z-[60]" aria-live="polite">
      {/* Bloqueia cliques na página durante o tour; clicar fora não sai, para
          ninguém perder o tour sem querer. */}
      <div className={["absolute inset-0", caixa ? "" : "aparecer bg-black/55 backdrop-blur-[2px]"].join(" ")} />
      {caixa && (
        <div
          aria-hidden="true"
          className="pointer-events-none absolute rounded-xl outline-2 outline-offset-0 outline-folha-viva transition-all duration-500 ease-[var(--gefi-curva)]"
          style={{
            left: caixa.x,
            top: caixa.y,
            width: caixa.l,
            height: caixa.a,
            boxShadow: "0 0 0 9999px rgb(3 8 20 / 0.72), 0 0 24px 4px rgb(126 217 87 / 0.35)",
          }}
        />
      )}
      <div
        ref={balao}
        key={i}
        tabIndex={-1}
        role="dialog"
        aria-modal="true"
        aria-label={`${tutorial.titulo}: passo ${i + 1} de ${tutorial.passos.length}`}
        style={{ ...estilo, width: caixa && window.innerWidth < 640 ? undefined : largura }}
        className="surgir absolute rounded-2xl border border-borda bg-superficie-alta p-4 text-conteudo shadow-flutuante outline-none"
      >
        <div className="flex gap-3">
          <Mascote pose={passo.pose ?? "rosto"} exibido={56} className="saltar size-14 shrink-0" />
          <div className="min-w-0">
            <p className="text-xs font-medium text-conteudo-fraco">
              {tutorial.titulo} · {i + 1} de {tutorial.passos.length}
            </p>
            <p className="mt-0.5 font-semibold">{passo.titulo}</p>
            <p className="mt-1 text-sm text-conteudo-sutil">{passo.fala}</p>
          </div>
        </div>
        <div className="mt-4 flex items-center justify-between gap-2">
          <div className="flex gap-1" aria-hidden="true">
            {tutorial.passos.map((_, k) => (
              <span
                key={k}
                className={[
                  "h-1.5 rounded-full transition-all duration-300",
                  k === i ? "w-5 bg-marca" : k < i ? "w-1.5 bg-marca/50" : "w-1.5 bg-borda-forte",
                ].join(" ")}
              />
            ))}
          </div>
          <div className="flex gap-2">
            <button type="button" onClick={aoEncerrar} className="rounded-md px-2.5 py-1.5 text-sm text-conteudo-sutil hover:bg-fundo-sutil">
              {ultimo ? "Fechar" : "Pular"}
            </button>
            {i > 0 && (
              <button type="button" onClick={voltar} className="rounded-md border border-borda-forte px-3 py-1.5 text-sm hover:bg-superficie-sutil">
                Voltar
              </button>
            )}
            <button
              type="button"
              onClick={avancar}
              className="rounded-md bg-marca px-3 py-1.5 text-sm font-medium text-marca-conteudo transition-transform hover:bg-marca-forte active:scale-95"
            >
              {ultimo ? "Concluir" : "Próximo"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
