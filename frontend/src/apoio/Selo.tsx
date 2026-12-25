/**
 * O selo de quem apoia o Gefi. Só o nível: o valor nunca aparece para os
 * outros, e a pessoa pode esconder o selo quando quiser.
 */
const ESTILOS: Record<string, { nome: string; classe: string; simbolo: string }> = {
  cofrinho: { nome: "Cofrinho", classe: "bg-amber-700/15 text-amber-600 ring-amber-600/30", simbolo: "●" },
  poupador: { nome: "Poupador", classe: "bg-slate-400/15 text-slate-400 ring-slate-400/40", simbolo: "◆" },
  investidor: { nome: "Investidor", classe: "bg-yellow-400/15 text-yellow-500 ring-yellow-500/40", simbolo: "★" },
  patrono: {
    nome: "Patrono",
    classe: "bg-gradient-to-r from-fuchsia-500/20 to-sky-500/20 text-fuchsia-400 ring-fuchsia-400/40",
    simbolo: "✦",
  },
};

export function nomeDoNivel(nivel: string): string {
  return ESTILOS[nivel]?.nome ?? nivel;
}

export function SeloApoio({
  nivel,
  tamanho = "sm",
  comNome = true,
}: {
  nivel: string | null | undefined;
  tamanho?: "sm" | "lg";
  comNome?: boolean;
}) {
  if (!nivel || !ESTILOS[nivel]) return null;
  const { nome, classe, simbolo } = ESTILOS[nivel];
  return (
    <span
      title={`Apoia o Gefi · ${nome}`}
      aria-label={`Apoia o Gefi, nível ${nome}`}
      className={[
        "inline-flex shrink-0 items-center gap-1 rounded-full font-medium ring-1 ring-inset",
        tamanho === "lg" ? "px-3 py-1 text-sm" : "px-1.5 py-px text-[0.65rem] leading-4",
        classe,
      ].join(" ")}
    >
      <span aria-hidden>{simbolo}</span>
      {comNome && nome}
    </span>
  );
}
