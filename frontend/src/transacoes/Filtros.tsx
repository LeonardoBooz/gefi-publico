import type { CategoriaRead, ContaRead } from "../api/tipos";
import { useCategorias } from "./SeletorDeCategoria";
import { Botao } from "../ui/Botao";

export type Recorte = {
  contaId: string;
  categoriaId: string;
  /** "" todos · "true" entradas · "false" saídas. */
  credito: string;
  desde: string;
  ate: string;
};

export const RECORTE_VAZIO: Recorte = {
  contaId: "",
  categoriaId: "",
  credito: "",
  desde: "",
  ate: "",
};

/** Vira a query string que a lista e o resumo compartilham. */
export function comoParametros(recorte: Recorte): URLSearchParams {
  const p = new URLSearchParams();
  if (recorte.contaId) p.set("conta_id", recorte.contaId);
  if (recorte.categoriaId) p.set("categoria_id", recorte.categoriaId);
  if (recorte.credito) p.set("credito", recorte.credito);
  if (recorte.desde) p.set("desde", recorte.desde);
  if (recorte.ate) p.set("ate", recorte.ate);
  return p;
}

export function temFiltro(recorte: Recorte): boolean {
  return Object.values(recorte).some(Boolean);
}

/**
 * O recorte da lista de lançamentos.
 *
 * Categoria só aparece com uma conta escolhida, e não é limitação: as
 * categorias pertencem à conta, então "Alimentação" de uma não é a mesma
 * da outra. Oferecer uma lista misturada faria o filtro devolver menos do
 * que a pessoa espera, sem explicar por quê.
 */
export function Filtros({
  contas,
  recorte,
  aoMudar,
}: {
  contas: ContaRead[];
  recorte: Recorte;
  aoMudar: (novo: Recorte) => void;
}) {
  const categorias = useCategorias(recorte.contaId);

  function mexer<C extends keyof Recorte>(campo: C, valor: string) {
    const novo = { ...recorte, [campo]: valor };
    // Trocar de conta invalida a categoria: ela era da conta anterior.
    if (campo === "contaId") novo.categoriaId = "";
    aoMudar(novo);
  }

  return (
    <div className="flex flex-wrap items-end gap-3 rounded-lg border border-borda bg-superficie-sutil p-3">
      <Campo rotulo="Conta">
        <select
          value={recorte.contaId}
          onChange={(e) => mexer("contaId", e.target.value)}
          className={entrada}
        >
          <option value="">Todas</option>
          {contas.map((conta) => (
            <option key={conta.id} value={conta.id}>
              {conta.nome}
            </option>
          ))}
        </select>
      </Campo>

      <Campo rotulo="Tipo">
        <select
          value={recorte.credito}
          onChange={(e) => mexer("credito", e.target.value)}
          className={entrada}
        >
          <option value="">Entradas e saídas</option>
          <option value="true">Só entradas</option>
          <option value="false">Só saídas</option>
        </select>
      </Campo>

      <Campo
        rotulo="Categoria"
        ajuda={!recorte.contaId ? "Escolha uma conta primeiro" : undefined}
      >
        <select
          value={recorte.categoriaId}
          disabled={!recorte.contaId}
          onChange={(e) => mexer("categoriaId", e.target.value)}
          className={`${entrada} disabled:opacity-55`}
        >
          <option value="">Todas</option>
          {(categorias.data ?? []).map((c: CategoriaRead) => (
            <option key={c.id} value={c.id}>
              {c.nome}
            </option>
          ))}
        </select>
      </Campo>

      <Campo rotulo="De">
        <input
          type="date"
          value={recorte.desde}
          onChange={(e) => mexer("desde", e.target.value)}
          className={entrada}
        />
      </Campo>

      <Campo rotulo="Até">
        <input
          type="date"
          value={recorte.ate}
          onChange={(e) => mexer("ate", e.target.value)}
          className={entrada}
        />
      </Campo>

      {temFiltro(recorte) && (
        <Botao
          tamanho="sm"
          variante="discreto"
          onClick={() => aoMudar(RECORTE_VAZIO)}
        >
          Limpar
        </Botao>
      )}
    </div>
  );
}

const entrada =
  "h-9 rounded-md border border-borda-forte bg-superficie px-2 text-sm text-conteudo";

function Campo({
  rotulo,
  ajuda,
  children,
}: {
  rotulo: string;
  ajuda?: string;
  children: React.ReactNode;
}) {
  return (
    <label className="flex flex-col gap-1">
      <span className="text-xs font-medium text-conteudo-sutil">{rotulo}</span>
      {children}
      {ajuda && <span className="text-[0.7rem] text-conteudo-fraco">{ajuda}</span>}
    </label>
  );
}
