/**
 * Marca do Gefi: o ícone, o nome e o personagem em suas poses.
 *
 * A arte original fica em `resource/` (fora do git) e é grande demais para
 * servir direto. Os arquivos em `public/marca` e `public/mascote` saem dela
 * por `scripts/marca.py`: ícone com cantos transparentes, versões para o app
 * instalado e as poses aparadas, em WebP.
 */

const ICONE = "/marca/gefi-96.png";
const ICONE_2X = "/marca/gefi-192.png";

export function Marca({
  tamanho = "md",
  comNome = true,
}: {
  tamanho?: "sm" | "md";
  comNome?: boolean;
}) {
  const lado = tamanho === "sm" ? "size-9" : "size-10";

  return (
    <span className="flex items-center gap-2.5">
      <img
        src={ICONE}
        srcSet={`${ICONE} 1x, ${ICONE_2X} 2x`}
        // A marca já é anunciada pelo nome ao lado; quando o nome não
        // aparece, o alt é a única pista de que este é o logotipo.
        alt={comNome ? "" : "Gefi"}
        aria-hidden={comNome || undefined}
        width={96}
        height={96}
        className={`${lado} shrink-0 select-none rounded-[22%] object-contain shadow-sm`}
      />
      {comNome && (
        <span className="leading-tight">
          <span className="block text-lg font-bold tracking-tight text-conteudo">
            Gefi
          </span>
          <span className="block text-[0.7rem] font-medium text-conteudo-fraco">
            Gestor Financeiro
          </span>
        </span>
      )}
    </span>
  );
}

/** O Gefi tem uma pose para cada tom de conversa. */
export type Pose = "rosto" | "saudacao" | "apresentando" | "ideia" | "afirmativo" | "reflexivo";

/** Tamanhos gerados por `scripts/marca.py`; o reflexivo não tem 640 (arte pequena). */
const LADOS: Record<Pose, number[]> = {
  rosto: [160, 320, 640],
  saudacao: [160, 320, 640],
  apresentando: [160, 320, 640],
  ideia: [160, 320, 640],
  afirmativo: [160, 320, 640],
  reflexivo: [160, 320],
};

/**
 * O personagem numa pose. Decorativo por padrão (`alt=""`): quase sempre há
 * texto ao lado dizendo o que importa. `exibido` é a largura na tela, em px,
 * para o navegador escolher o arquivo certo.
 */
export function Mascote({
  pose,
  exibido,
  alt = "",
  className = "",
  prioridade = false,
  style,
}: {
  pose: Pose;
  exibido: number;
  alt?: string;
  className?: string;
  prioridade?: boolean;
  style?: React.CSSProperties;
}) {
  const lados = LADOS[pose];
  return (
    <img
      src={`/mascote/${pose}-${lados[0]}.webp`}
      srcSet={lados.map((l) => `/mascote/${pose}-${l}.webp ${l}w`).join(", ")}
      sizes={`${exibido}px`}
      width={exibido}
      height={exibido}
      alt={alt}
      aria-hidden={alt ? undefined : true}
      loading={prioridade ? "eager" : "lazy"}
      decoding="async"
      draggable={false}
      className={`select-none object-contain ${className}`}
      style={style}
    />
  );
}

/**
 * O Gefi falando com o usuário.
 *
 * A regra da marca é que ele aparece quando tem algo útil a dizer, não o
 * tempo todo — por isso o componente exige uma mensagem e não tem estado
 * "ocioso" nem saudação genérica. O humor escolhe a pose: dica é ideia,
 * conquista é afirmativo, dúvida é reflexivo.
 */
export function GefiDiz({
  children,
  titulo,
  humor = "rosto",
}: {
  titulo?: string;
  humor?: Pose;
  children: React.ReactNode;
}) {
  return (
    <div className="flex items-start gap-3 rounded-xl bg-marca-fraca p-3">
      <Mascote pose={humor} exibido={44} className="saltar size-11 shrink-0 -my-1" />
      <div className="min-w-0 text-sm">
        {titulo && <p className="font-semibold text-conteudo">{titulo}</p>}
        <div className="text-conteudo-sutil">{children}</div>
      </div>
    </div>
  );
}
