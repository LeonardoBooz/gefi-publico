/**
 * Ícones das categorias, cada um com a sua animação.
 *
 * Mesma grade e traço dos ícones do app (src/ui/Icones.tsx). As partes que
 * se mexem têm classe própria (`.roda`, `.vapor`, `.gota`...), e as
 * animações estão em estilos.css, debaixo de `.ic-<nome>.animando`.
 * Quem pede a animação liga a classe `animando`; quem prefere menos
 * movimento (prefers-reduced-motion) vê o ícone parado.
 *
 * A lista de chaves é a mesma do servidor (src/transacao/categoria.py:ICONES).
 */

import type { ReactNode, SVGProps } from "react";

const DESENHOS: Record<string, ReactNode> = {
  etiqueta: (
    <g className="corpo">
      <path d="M3 12V4a1 1 0 0 1 1-1h8l9 9-9 9Z" />
      <circle cx="7.5" cy="7.5" r="1.5" />
    </g>
  ),
  talheres: (
    <>
      <g className="garfo">
        <path d="M7 3v6a2 2 0 0 0 2 2M11 3v6a2 2 0 0 1-2 2M9 3v18" />
      </g>
      <g className="faca">
        <path d="M17 21V3c-2 1.5-3 4-3 7 0 2 1 3 3 3" />
      </g>
    </>
  ),
  maca: (
    <>
      <g className="corpo">
        <path d="M12 7c-1.5-1-3.5-1.5-5.5-.5C3.5 8 4 13 6 16.5 7.3 18.8 9 21 11 20c.6-.3 1.4-.3 2 0 2 1 3.7-1.2 5-3.5 2-3.5 2.5-8.5-.5-10-2-1-4-.5-5.5.5Z" />
      </g>
      <path className="folha" d="M12 7c0-2 1-3.5 3-4" />
    </>
  ),
  carrinho: (
    <g className="corpo">
      <path d="M2 3h3l2.4 11.2a1 1 0 0 0 1 .8h9.2a1 1 0 0 0 1-.8L20 7H6" />
      <circle className="roda" cx="9" cy="19" r="1.6" />
      <circle className="roda" cx="17" cy="19" r="1.6" />
    </g>
  ),
  moto: (
    <>
      <g className="corpo">
        <circle className="roda" cx="6" cy="17" r="2.5" />
        <circle className="roda" cx="18" cy="17" r="2.5" />
        <path d="M8.5 17h6l2-5h-4M16.5 12l-1.5-4h-2" />
        <rect x="3" y="8" width="6" height="5" rx="1" />
      </g>
      <path className="vento" d="M1 11h1.5M1 14h1" />
    </>
  ),
  cafe: (
    <>
      <path d="M4 10h12v5a5 5 0 0 1-5 5H9a5 5 0 0 1-5-5Z" />
      <path d="M16 11h1.5a2.5 2.5 0 0 1 0 5H16" />
      <path className="vapor" d="M8 7c0-1 1-1.5 1-2.5S8 3 8 3" />
      <path className="vapor v2" d="M12 7c0-1 1-1.5 1-2.5S12 3 12 3" />
    </>
  ),
  casa: (
    <>
      <path d="M3 10.5 12 4l9 6.5V20a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1Z" />
      <path className="janela" d="M10 21v-5h4v5" />
      <path d="M16.5 7V4h2v4.5" />
      <circle className="fumaca" cx="17.5" cy="2" r="0.8" />
    </>
  ),
  chave: (
    <g className="corpo">
      <circle cx="8" cy="15" r="4" />
      <path d="m11 12 9-9M17 6l2.5 2.5M14.5 8.5 17 11" />
    </g>
  ),
  raio: <path className="corpo" d="M13 2 4 14h7l-1 8 9-12h-7Z" />,
  wifi: (
    <>
      <path className="onda o1" d="M8.5 15.5a5 5 0 0 1 7 0" />
      <path className="onda o2" d="M5.5 12.5a9 9 0 0 1 13 0" />
      <path className="onda o3" d="M2.5 9.5a13 13 0 0 1 19 0" />
      <circle cx="12" cy="19" r="0.9" fill="currentColor" />
    </>
  ),
  onibus: (
    <g className="corpo">
      <rect x="4" y="3" width="16" height="14" rx="2" />
      <path d="M4 11h16M8 3v8M16 3v8" />
      <circle className="roda" cx="8" cy="19.5" r="1.5" />
      <circle className="roda" cx="16" cy="19.5" r="1.5" />
    </g>
  ),
  carro: (
    <>
      <g className="corpo">
        <path d="M3 16v-3l2-5a2 2 0 0 1 1.9-1.3h10.2A2 2 0 0 1 19 8l2 5v3a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1Z" />
        <path d="M3 13h18" />
        <circle className="roda" cx="7.5" cy="17.5" r="1.8" />
        <circle className="roda" cx="16.5" cy="17.5" r="1.8" />
      </g>
      <path className="vento" d="M0.5 10h1.5M0.5 13h1" />
    </>
  ),
  bomba: (
    <>
      <path d="M4 21V5a2 2 0 0 1 2-2h6a2 2 0 0 1 2 2v16M3 21h12M6.5 9h5" />
      <path d="M14 8h2a2 2 0 0 1 2 2v5a1.5 1.5 0 0 0 3 0V8l-2.5-2.5" />
      <path className="gota" d="M19.5 18.5c0 .8-.6 1.5-1.2 1.5s-1.3-.7-1.3-1.5.8-1.8 1.3-2.5c.5.7 1.2 1.7 1.2 2.5Z" />
    </>
  ),
  estacionamento: (
    <g className="corpo">
      <rect x="3" y="3" width="18" height="18" rx="3" />
      <path d="M9.5 17V7h3.5a3 3 0 0 1 0 6H9.5" />
    </g>
  ),
  coracao: (
    <path
      className="corpo"
      d="M12 20s-7.5-4.6-9-9.4C1.9 7 4.2 4 7.3 4c2 0 3.6 1.1 4.7 2.8C13.1 5.1 14.7 4 16.7 4 19.8 4 22.1 7 21 10.6 19.5 15.4 12 20 12 20Z"
    />
  ),
  pilula: (
    // Sem `transform` no SVG: o transform-origin do CSS o deslocaria.
    <g className="corpo">
      <path d="M9.47 19.47 19.47 9.47A3.5 3.5 0 0 0 14.53 4.53L4.53 14.53A3.5 3.5 0 0 0 9.47 19.47Z" />
      <path d="m9.5 9.5 5 5" />
    </g>
  ),
  haltere: (
    <g className="corpo">
      <path d="M6.5 6.5v11M17.5 6.5v11M3.5 9v6M20.5 9v6M6.5 12h11" />
    </g>
  ),
  livro: (
    <>
      <path d="M12 6c-2-1.5-5-2-8-1.5V19c3-.5 6 0 8 1.5 2-1.5 5-2 8-1.5V4.5C17 4 14 4.5 12 6Z" />
      <path d="M12 6v14.5" />
      <path className="pagina" d="M12 6c1.5-1.2 3.8-1.6 6-1.4v13.7c-2.2-.2-4.5.2-6 1.4" />
    </>
  ),
  joystick: (
    <g className="corpo">
      <path d="M7 7h10a5 5 0 0 1 5 5v2.5a3.5 3.5 0 0 1-6.3 2.1L14.5 15h-5l-1.2 1.6A3.5 3.5 0 0 1 2 14.5V12a5 5 0 0 1 5-5Z" />
      <path d="M7 10v4M5 12h4" />
      <circle className="botao b1" cx="16" cy="11" r="0.9" fill="currentColor" />
      <circle className="botao b2" cx="18" cy="13" r="0.9" fill="currentColor" />
    </g>
  ),
  play: (
    <>
      <rect x="2.5" y="4.5" width="19" height="13" rx="2.5" />
      <path d="M8 21h8" />
      <path className="triangulo" d="M10 8.5v5l4.5-2.5Z" fill="currentColor" />
    </>
  ),
  aviao: (
    <path
      className="corpo"
      d="M21 15.5v-2l-8-5V3.5a1.5 1.5 0 0 0-3 0V8.5l-8 5v2l8-2.5V18l-2 1.5V21l3.5-1 3.5 1v-1.5L13 18v-5Z"
    />
  ),
  sacola: (
    <g className="corpo">
      <path d="M5 8h14l-1 12a1 1 0 0 1-1 1H7a1 1 0 0 1-1-1Z" />
      <path d="M9 10V6a3 3 0 0 1 6 0v4" />
    </g>
  ),
  camiseta: (
    <path
      className="corpo"
      d="M9 3c.5 1.5 1.5 2.3 3 2.3S14.5 4.5 15 3l5 2.5-1.8 4.3L16 9v11H8V9l-2.2.8L4 5.5Z"
    />
  ),
  pata: (
    <>
      <path d="M12 12c-3 0-5.5 3-5.5 5.2 0 1.6 1.4 2.8 3 2.8.9 0 1.6-.4 2.5-.4s1.6.4 2.5.4c1.6 0 3-1.2 3-2.8C17.5 15 15 12 12 12Z" />
      <circle className="dedo d1" cx="5" cy="10" r="1.7" />
      <circle className="dedo d2" cx="9" cy="6" r="1.7" />
      <circle className="dedo d3" cx="15" cy="6" r="1.7" />
      <circle className="dedo d4" cx="19" cy="10" r="1.7" />
    </>
  ),
  assinatura: (
    <g className="corpo">
      <path d="M20 11a8 8 0 0 0-14.3-4.9L4 8M4 4v4h4" />
      <path d="M4 13a8 8 0 0 0 14.3 4.9L20 16M20 20v-4h-4" />
    </g>
  ),
  recibo: (
    <g className="corpo">
      <path d="M6 2h12v19l-2-1.2-2 1.2-2-1.2-2 1.2-2-1.2L6 21Z" />
      <path d="M9 7h6M9 11h6M9 15h3" />
    </g>
  ),
  moedas: (
    <>
      <ellipse cx="12" cy="18" rx="7" ry="2.5" />
      <path d="M5 18v-3c0 1.4 3.1 2.5 7 2.5s7-1.1 7-2.5v3" />
      <ellipse cx="12" cy="15" rx="7" ry="2.5" />
      <g className="moeda">
        <ellipse cx="12" cy="5" rx="3.5" ry="3.5" />
        <path d="M12 3.5v3" />
      </g>
    </>
  ),
  maleta: (
    <g className="corpo">
      <rect x="3" y="7" width="18" height="13" rx="2" />
      <path d="M9 7V5a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2M3 13h18M11 13v2h2v-2" />
    </g>
  ),
  grafico: (
    <>
      <path d="M3 3v18h18" />
      <rect className="barra b1" x="7" y="13" width="3" height="5" rx="0.5" />
      <rect className="barra b2" x="12" y="9" width="3" height="9" rx="0.5" />
      <rect className="barra b3" x="17" y="5" width="3" height="13" rx="0.5" />
    </>
  ),
  retorno: (
    <g className="corpo">
      <path d="M9 14 4 9l5-5" />
      <path d="M4 9h10.5a5.5 5.5 0 0 1 0 11H11" />
    </g>
  ),
  presente: (
    <>
      <path d="M4.5 12v8a1 1 0 0 0 1 1h13a1 1 0 0 0 1-1v-8M12 12v9" />
      <g className="tampa">
        <rect x="3" y="8" width="18" height="4" rx="1" />
        <path d="M12 8c-1-3-4.5-4.5-5.5-2.5S9 8 12 8Zm0 0c1-3 4.5-4.5 5.5-2.5S15 8 12 8Z" />
      </g>
    </>
  ),
  setas: (
    <>
      <path className="ida" d="M4 8h15l-3.5-3.5" />
      <path className="volta" d="M20 16H5l3.5 3.5" />
    </>
  ),
  loja: (
    <>
      <path d="M4.5 11v9h15v-9M10 20v-5h4v5" />
      <path className="toldo" d="M3 7.5 4.5 3h15L21 7.5a2.5 2.5 0 0 1-4.5 1.5 2.5 2.5 0 0 1-4.5 0 2.5 2.5 0 0 1-4.5 0A2.5 2.5 0 0 1 3 7.5Z" />
    </>
  ),
  cofrinho: (
    <>
      <path d="M19 11.5c0-3.6-3.4-6.5-7.5-6.5S4 7.9 4 11.5c0 2 1 3.8 2.6 5L7 20h3v-2h3v2h3l.5-3c1-.7 1.8-1.6 2.2-2.6H21v-3.4h-2.1" />
      <path d="M10 5.2V5" />
      <circle cx="15" cy="10" r="0.6" fill="currentColor" />
      <g className="moeda">
        <circle cx="11.5" cy="1.8" r="1.6" />
      </g>
    </>
  ),
  estrela: (
    <path
      className="corpo"
      d="m12 3 2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1-4.4-4.3 6.1-.9Z"
    />
  ),
};

export const ICONES_CATEGORIA = Object.keys(DESENHOS);

type Props = SVGProps<SVGSVGElement> & {
  icone: string;
  /** Liga a animação própria do ícone (uma vez, ou enquanto `continuo`). */
  animar?: boolean;
  continuo?: boolean;
};

export function IconeCategoria({ icone, animar = false, continuo = false, className = "", ...resto }: Props) {
  const nome = icone in DESENHOS ? icone : "etiqueta";
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.75}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      width="1.25em"
      height="1.25em"
      overflow="visible"
      className={["ic", `ic-${nome}`, animar && "animando", continuo && "continuo", className]
        .filter(Boolean)
        .join(" ")}
      {...resto}
    >
      {DESENHOS[nome]}
    </svg>
  );
}
