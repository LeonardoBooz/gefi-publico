import { useMutation, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";

import { chamar } from "../api/cliente";
import type { ContaRead, TransacaoRead } from "../api/tipos";
import { mensagemDoErro } from "../autenticacao/useSessao";
import { Alerta } from "../ui/Alerta";
import { Botao } from "../ui/Botao";
import { Campo } from "../ui/Campo";
import { Cartao } from "../ui/Cartao";
import { SeletorDeConta } from "../contas/SeletorDeConta";
import { SeletorDeCategoria } from "./SeletorDeCategoria";

/** Data de hoje em `yyyy-mm-dd`, que é o formato do input nativo. */
function hoje(): string {
  const agora = new Date();
  // `toISOString` converte para UTC e pode devolver o dia anterior em
  // fusos negativos — o Brasil inteiro. Daí o ajuste antes de cortar.
  agora.setMinutes(agora.getMinutes() - agora.getTimezoneOffset());
  return agora.toISOString().slice(0, 10);
}

export function FormularioTransacao({
  contas,
  contaSelecionada,
  aoConcluir,
}: {
  contas: ContaRead[];
  contaSelecionada?: string;
  aoConcluir: () => void;
}) {
  // Só herda a conta quando a tela já está filtrada por uma. Sem filtro,
  // começa vazio — cair na primeira conta da lista lança dinheiro no lugar
  // errado, e a ordem da lista não tem relação com o que a pessoa quis.
  const [contaId, setContaId] = useState(contaSelecionada ?? "");
  const [credito, setCredito] = useState(false);
  const [descricao, setDescricao] = useState("");
  const [valor, setValor] = useState("");
  const [dataEfetivacao, setDataEfetivacao] = useState(hoje());
  const [categoriaId, setCategoriaId] = useState("");
  const [retorno, setRetorno] = useState("");

  const clienteQuery = useQueryClient();

  const criar = useMutation({
    mutationFn: () =>
      chamar<TransacaoRead>("/transacoes/", {
        metodo: "POST",
        corpo: {
          descricao,
          conta_id: contaId,
          // A API espera datetime; o input dá só a data. Meio-dia evita
          // que a conversão de fuso jogue o lançamento para o dia vizinho.
          data_efetivacao: new Date(`${dataEfetivacao}T12:00:00`).toISOString(),
          valor,
          credito,
          categoria_id: categoriaId || null,
          data_retorno: retorno
            ? new Date(`${retorno}T12:00:00`).toISOString()
            : null,
        },
      }),
    onSuccess: () => {
      clienteQuery.invalidateQueries({ queryKey: ["transacoes"] });
      clienteQuery.invalidateQueries({ queryKey: ["contas"] });
      aoConcluir();
    },
  });

  function enviar(evento: FormEvent) {
    evento.preventDefault();
    criar.mutate();
  }

  // `posso_lancar` já vem resolvido pelo servidor, com a política do caixa
  // e o papel combinados. Sem isto, o caixa "só a tesouraria" aparecia na
  // lista e o 403 só chegava no envio.
  const permitidas = contas.filter((c) => c.posso_lancar);
  const escolhidaVale = permitidas.some((c) => c.id === contaId);

  function alternarTipo(novo: boolean) {
    setCredito(novo);
    // "Salário" não sobrevive a virar saída: a API recusa, então a tela
    // limpa em vez de guardar uma escolha que vai falhar no envio.
    setCategoriaId("");
  }

  return (
    <Cartao titulo="Novo lançamento">
      <form onSubmit={enviar} className="flex flex-col gap-4">
        {criar.isError && (
          <Alerta tom="erro">{mensagemDoErro(criar.error)}</Alerta>
        )}

        {/* Entrada ou saída é a primeira decisão e muda o sinal do valor,
            então vem antes de tudo e como escolha explícita — não como uma
            caixinha "é crédito?" que se marca sem perceber. */}
        <div
          role="radiogroup"
          aria-label="Tipo de lançamento"
          className="grid grid-cols-2 gap-2"
        >
          {[
            { valor: false, rotulo: "Saída", cor: "text-perigo" },
            { valor: true, rotulo: "Entrada", cor: "text-sucesso" },
          ].map((opcao) => (
            <button
              key={opcao.rotulo}
              type="button"
              role="radio"
              aria-checked={credito === opcao.valor}
              onClick={() => alternarTipo(opcao.valor)}
              className={[
                "h-10 rounded-md border text-sm font-medium transition-colors",
                credito === opcao.valor
                  ? `border-borda-forte bg-superficie-sutil ${opcao.cor}`
                  : "border-borda text-conteudo-sutil hover:border-borda-forte",
              ].join(" ")}
            >
              {opcao.rotulo}
            </button>
          ))}
        </div>

        <SeletorDeConta
          contas={permitidas}
          valor={escolhidaVale ? contaId : ""}
          aoMudar={setContaId}
        />

        {permitidas.length === 0 && (
          <Alerta tom="atencao">
            Nenhuma das suas contas permite que você lance. Num caixa, um
            administrador pode tornar você tesoureiro.
          </Alerta>
        )}

        <Campo
          rotulo="Descrição"
          name="descricao"
          required
          maxLength={50}
          autoFocus
          placeholder={credito ? "Salário, venda…" : "Mercado, aluguel…"}
          value={descricao}
          onChange={(e) => setDescricao(e.target.value)}
        />

        <div className="grid grid-cols-2 gap-3">
          <Campo
            rotulo="Valor"
            name="valor"
            type="number"
            step="0.01"
            min="0.01"
            required
            placeholder="0,00"
            value={valor}
            onChange={(e) => setValor(e.target.value)}
          />
          <Campo
            rotulo="Data"
            type="date"
            required
            value={dataEfetivacao}
            onChange={(e) => setDataEfetivacao(e.target.value)}
          />
        </div>

        <SeletorDeCategoria
          contaId={contaId}
          credito={credito}
          valor={categoriaId}
          aoMudar={setCategoriaId}
        />

        {/* Recolhido: vale para dinheiro emprestado e compra que pode
            voltar, que é minoria dos lançamentos. Aberto por padrão,
            seria um campo a mais para ignorar em toda entrada. */}
        <details className="rounded-lg bg-fundo-sutil p-3">
          <summary className="cursor-pointer text-sm text-conteudo-sutil">
            Este dinheiro deve voltar?
          </summary>
          <div className="mt-3">
            <Campo
              rotulo="Devolução prevista para"
              type="date"
              min={dataEfetivacao}
              ajuda="Para empréstimo ou compra que pode ser devolvida. Não muda o saldo."
              value={retorno}
              onChange={(e) => setRetorno(e.target.value)}
            />
          </div>
        </details>

        <div className="flex gap-2">
          <Botao
            type="submit"
            carregando={criar.isPending}
            disabled={!escolhidaVale}
          >
            Lançar
          </Botao>
          <Botao variante="discreto" onClick={aoConcluir}>
            Cancelar
          </Botao>
        </div>
      </form>
    </Cartao>
  );
}
