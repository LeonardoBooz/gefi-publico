import { useQuery } from "@tanstack/react-query";

import { chamar } from "../api/cliente";
import { IconeCategoria } from "../categorias/IconesCategoria";
import type { CategoriaRead } from "../api/tipos";

export const chaveCategorias = (contaId: string) =>
  ["categorias", contaId] as const;

export function useCategorias(contaId: string) {
  return useQuery({
    queryKey: chaveCategorias(contaId),
    queryFn: () => chamar<CategoriaRead[]>(`/contas/${contaId}/categorias`),
    enabled: Boolean(contaId),
    // A lista quase não muda e é consultada em cada lançamento.
    staleTime: 5 * 60 * 1000,
  });
}

/**
 * Em que o dinheiro entrou ou saiu.
 *
 * Filtra pelo lado do lançamento: "Salário" não aparece numa saída e
 * "Mercado" não aparece numa entrada. Não é enfeite — a API recusa a
 * combinação errada, e oferecer o que vai falhar é convidar ao erro.
 *
 * Opcional de propósito. Lançamento sem categoria é estado legítimo e
 * comum; obrigar a escolher faria a pessoa marcar qualquer coisa para se
 * livrar do formulário, e categoria errada é pior que categoria ausente —
 * some no relatório em vez de aparecer como "sem categoria".
 */
export function SeletorDeCategoria({
  contaId,
  credito,
  valor,
  aoMudar,
  compacto = false,
}: {
  contaId: string;
  credito: boolean;
  valor: string;
  aoMudar: (id: string) => void;
  compacto?: boolean;
}) {
  const categorias = useCategorias(contaId);

  const lado = credito ? "credito" : "debito";
  const servem =
    categorias.data?.filter(
      (c) => c.aplica_a === lado || c.aplica_a === "ambas",
    ) ?? [];

  const proprias = servem.filter((c) => !c.predefinida);
  const doSistema = servem.filter((c) => c.predefinida);

  return (
    <label className="flex flex-col gap-1.5">
      <span
        className={
          compacto
            ? "text-xs font-medium text-conteudo"
            : "text-sm font-medium text-conteudo"
        }
      >
        Categoria
      </span>
      <select
        value={valor}
        disabled={!contaId || categorias.isPending}
        onChange={(e) => aoMudar(e.target.value)}
        className={[
          compacto ? "h-9" : "h-10",
          "rounded-md border border-borda-forte bg-superficie px-3 text-sm",
          "disabled:opacity-55",
          valor ? "text-conteudo" : "text-conteudo-fraco",
        ].join(" ")}
      >
        <option value="">Sem categoria</option>

        {/* Separadas: as da conta foram escolhidas por alguém de lá e
            acertam mais que a lista genérica, então vêm primeiro e ditas
            como próprias. */}
        {proprias.length > 0 && (
          <optgroup label="Desta conta">
            {proprias.map((c) => (
              <option key={c.id} value={c.id} className="text-conteudo">
                {c.nome}
              </option>
            ))}
          </optgroup>
        )}
        {doSistema.length > 0 && (
          <optgroup label={proprias.length > 0 ? "Sugeridas" : "Categorias"}>
            {doSistema.map((c) => (
              <option key={c.id} value={c.id} className="text-conteudo">
                {c.nome}
              </option>
            ))}
          </optgroup>
        )}
      </select>
    </label>
  );
}

/** Etiqueta da categoria numa linha de lançamento. */
export function SeloCategoria({ nome, icone }: { nome: string; icone?: string | null }) {
  return (
    <span className="inline-flex items-center gap-1 rounded-full bg-fundo-sutil px-2 py-0.5 text-[0.7rem] text-conteudo-sutil">
      {icone && <IconeCategoria icone={icone} width="1.1em" height="1.1em" />}
      {nome}
    </span>
  );
}
