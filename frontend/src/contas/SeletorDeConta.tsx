import type { ContaRead } from "../api/tipos";

/**
 * Escolha de conta num formulário.
 *
 * Nasce VAZIO de propósito. Antes vinha com a primeira conta da lista já
 * marcada, e lançar dinheiro na conta errada é o tipo de engano que só se
 * descobre depois — a ordem da lista não tem relação nenhuma com o que a
 * pessoa quis. Escolher é um ato, e o formulário não escolhe por ela.
 *
 * A exceção é quando a escolha JÁ foi feita: se a tela está filtrada por
 * uma conta, aquilo é a intenção declarada e o formulário a respeita, que
 * é o que permite lançar várias seguidas na mesma conta sem repetir o
 * clique.
 */
export function SeletorDeConta({
  contas,
  valor,
  aoMudar,
  rotulo = "Conta",
  autoFocus = false,
}: {
  contas: ContaRead[];
  valor: string;
  aoMudar: (id: string) => void;
  rotulo?: string;
  autoFocus?: boolean;
}) {
  return (
    <label className="flex flex-col gap-1.5">
      <span className="text-sm font-medium text-conteudo">{rotulo}</span>
      <select
        required
        value={valor}
        autoFocus={autoFocus}
        onChange={(e) => aoMudar(e.target.value)}
        className={[
          "h-10 rounded-md border border-borda-forte bg-superficie px-3 text-sm",
          // Cinza enquanto nada foi escolhido: o placeholder de um <select>
          // não deve se passar por um valor válido.
          valor ? "text-conteudo" : "text-conteudo-fraco",
        ].join(" ")}
      >
        <option value="" disabled>
          Escolha uma conta…
        </option>
        {contas.map((conta) => (
          <option key={conta.id} value={conta.id} className="text-conteudo">
            {conta.nome}
          </option>
        ))}
      </select>
    </label>
  );
}
