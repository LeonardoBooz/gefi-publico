/**
 * Presença de uma pessoa na interface.
 *
 * Não há upload de foto na API, então a identidade visual sai das
 * iniciais sobre uma cor derivada do id — determinística, para a mesma
 * pessoa ter sempre a mesma cor em toda a aplicação. Isso é o que permite
 * reconhecer alguém de relance numa lista, que é a função do avatar.
 *
 * Quando existir foto, ela entra em `foto` e o resto continua valendo
 * como alternativa para quem não enviou nenhuma.
 */

import { enderecoDaApi } from "../api/cliente";

// Matizes escolhidos para conviver com o azul da marca sem competir com
// ele, e para manter contraste legível nos dois temas.
const MATIZES = [212, 174, 24, 340, 265, 150, 40, 300];

function matizDe(semente: string): number {
  let soma = 0;
  for (let i = 0; i < semente.length; i += 1) {
    soma = (soma * 31 + semente.charCodeAt(i)) % 100000;
  }
  // O `??` é só para o TypeScript: o módulo garante um índice válido.
  return MATIZES[soma % MATIZES.length] ?? MATIZES[0]!;
}

function iniciais(nome: string, sobrenome?: string | null): string {
  const primeira = nome.trim()[0] ?? "?";
  const segunda = sobrenome?.trim()[0] ?? nome.trim().split(/\s+/)[1]?.[0] ?? "";
  return (primeira + segunda).toUpperCase();
}

const TAMANHOS = {
  sm: "size-7 text-[0.65rem]",
  md: "size-9 text-xs",
  lg: "size-11 text-sm",
  xl: "size-20 text-2xl",
} as const;

export function Avatar({
  nome,
  sobrenome,
  semente,
  foto,
  tamanho = "md",
}: {
  nome: string;
  sobrenome?: string | null;
  /** Normalmente o id ou o e-mail: define a cor. */
  semente: string;
  foto?: string | null;
  tamanho?: keyof typeof TAMANHOS;
}) {
  const nomeCompleto = `${nome} ${sobrenome ?? ""}`.trim();

  if (foto) {
    return (
      <img
        // `foto` vem da API como caminho dela (`/usuarios/.../foto`), e a
        // API é servida sob `/api`. Sem o prefixo o navegador pede ao
        // SPA, recebe HTML e a imagem quebra em silêncio.
        src={enderecoDaApi(foto)}
        alt={nomeCompleto}
        className={`${TAMANHOS[tamanho]} shrink-0 rounded-full object-cover`}
      />
    );
  }

  const matiz = matizDe(semente);

  return (
    <span
      // O nome já aparece ao lado em toda tela que usa isto, então o
      // avatar é decorativo para o leitor de tela — repeti-lo só faria
      // ouvir o nome duas vezes.
      aria-hidden="true"
      title={nomeCompleto}
      className={`${TAMANHOS[tamanho]} grid shrink-0 select-none place-items-center rounded-full font-semibold`}
      style={{
        // `color-mix` com o fundo mantém o contraste nos dois temas sem
        // precisar de duas paletas.
        backgroundColor: `color-mix(in oklab, hsl(${matiz} 62% 52%) 18%, var(--gefi-superficie))`,
        color: `hsl(${matiz} 62% 38%)`,
      }}
    >
      {iniciais(nome, sobrenome)}
    </span>
  );
}

/**
 * Várias pessoas ocupando pouco espaço — para dizer "quem está nesta
 * conta" sem gastar uma lista inteira.
 */
export function Avatares({
  pessoas,
  limite = 4,
}: {
  pessoas: { id: string; nome: string; ultimo_nome?: string | null }[];
  limite?: number;
}) {
  const mostrados = pessoas.slice(0, limite);
  const restantes = pessoas.length - mostrados.length;

  return (
    <span className="flex items-center">
      {mostrados.map((pessoa) => (
        <span key={pessoa.id} className="-ml-1.5 first:ml-0">
          <span className="block rounded-full ring-2 ring-[var(--gefi-superficie)]">
            <Avatar
              tamanho="sm"
              nome={pessoa.nome}
              sobrenome={pessoa.ultimo_nome}
              semente={pessoa.id}
            />
          </span>
        </span>
      ))}
      {restantes > 0 && (
        <span className="-ml-1.5 grid size-7 place-items-center rounded-full bg-fundo-sutil text-[0.65rem] font-medium text-conteudo-sutil ring-2 ring-[var(--gefi-superficie)]">
          +{restantes}
        </span>
      )}
    </span>
  );
}
