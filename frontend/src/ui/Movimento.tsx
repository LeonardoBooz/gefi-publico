/**
 * Peças de movimento que precisam de JavaScript.
 *
 * O resto (entradas, flutuar, diálogos) é CSS puro, em `estilos.css`, na
 * seção "Movimento". Tudo aqui respeita `prefers-reduced-motion`: quem pediu
 * menos movimento no sistema vê o estado final direto.
 */
import {
  useEffect,
  useRef,
  useState,
  type CSSProperties,
  type ElementType,
  type ReactNode,
} from "react";
import { useLocation } from "react-router-dom";

export function menosMovimento(): boolean {
  return typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

/**
 * Entra quando aparece na tela, uma vez só.
 *
 * O estado escondido só existe sob `.js-movimento` (posto no <html> pelo
 * main.tsx): sem JavaScript, ou antes dele carregar, o conteúdo fica visível.
 */
export function Revelar({
  children,
  como = "subir",
  atraso = 0,
  className = "",
  as: Tag = "div",
}: {
  children: ReactNode;
  como?: "subir" | "escala" | "esquerda" | "direita";
  atraso?: number;
  className?: string;
  as?: ElementType;
}) {
  const ref = useRef<HTMLElement>(null);
  const [visivel, setVisivel] = useState(false);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    if (menosMovimento() || !("IntersectionObserver" in window)) {
      setVisivel(true);
      return;
    }
    const obs = new IntersectionObserver(
      ([e]) => {
        if (e?.isIntersecting) {
          setVisivel(true);
          obs.disconnect();
        }
      },
      // Dispara um pouco antes do fim da tela, para a entrada já estar em
      // curso quando o olho chega.
      { rootMargin: "0px 0px -8% 0px", threshold: 0.12 },
    );
    obs.observe(el);
    return () => obs.disconnect();
  }, []);

  return (
    <Tag
      ref={ref}
      data-como={como}
      data-visivel={visivel || undefined}
      style={{ "--atraso": `${atraso}ms` } as CSSProperties}
      className={`revelar ${className}`}
    >
      {children}
    </Tag>
  );
}

/** `style` com o atraso de uma entrada escalonada (classes `.entrar`, `.saltar`). */
export function atraso(ms: number): CSSProperties {
  return { "--atraso": `${ms}ms` } as CSSProperties;
}

/**
 * Número que conta até o valor, e que desliza do valor antigo para o novo
 * quando ele muda (troca de ano, de conta). Curva de saída: rápido no começo,
 * assenta devagar, sem passar do ponto.
 */
export function useContagem(alvo: number, duracao = 900): number {
  const [atual, setAtual] = useState(() => (menosMovimento() ? alvo : 0));
  const de = useRef(atual);

  useEffect(() => {
    if (menosMovimento() || !Number.isFinite(alvo)) {
      setAtual(alvo);
      de.current = alvo;
      return;
    }
    const inicio = performance.now();
    const origem = de.current;
    let quadro = 0;
    const passo = (agora: number) => {
      const t = Math.min(1, (agora - inicio) / duracao);
      const suave = 1 - Math.pow(1 - t, 4);
      const v = origem + (alvo - origem) * suave;
      setAtual(v);
      de.current = v;
      if (t < 1) quadro = requestAnimationFrame(passo);
    };
    quadro = requestAnimationFrame(passo);
    return () => cancelAnimationFrame(quadro);
  }, [alvo, duracao]);

  return atual;
}

/**
 * Valor monetário (ou qualquer número) animado. O texto final, exato, vai
 * para leitores de tela; a contagem é só visual.
 */
export function Contador({ valor, formatar }: { valor: number; formatar: (n: number) => string }) {
  const n = useContagem(valor);
  return (
    <>
      <span aria-hidden="true">{formatar(n)}</span>
      <span className="sr-only">{formatar(valor)}</span>
    </>
  );
}

/**
 * Transição entre páginas sem remontar nada: a cada troca de rota, o
 * conteúdo sobe e ganha nitidez pela Web Animations API. Remontar (com
 * `key`) perderia o estado de abas e formulários a cada mudança de URL.
 * Só a primeira parte do caminho conta: trocar de aba dentro de uma página
 * não deve animar a página inteira.
 */
export function usePaginaAnimada<T extends HTMLElement>() {
  const ref = useRef<T>(null);
  const { pathname } = useLocation();
  const secao = pathname.split("/")[1] ?? "";
  const primeira = useRef(true);

  useEffect(() => {
    if (primeira.current) {
      primeira.current = false;
      return;
    }
    const el = ref.current;
    if (!el || menosMovimento() || !el.animate) return;
    window.scrollTo({ top: 0 });
    el.animate(
      [
        { opacity: 0, transform: "translateY(12px)", filter: "blur(3px)" },
        { opacity: 1, transform: "none", filter: "none" },
      ],
      { duration: 420, easing: "cubic-bezier(0.22, 1, 0.36, 1)" },
    );
  }, [secao]);

  return ref;
}
