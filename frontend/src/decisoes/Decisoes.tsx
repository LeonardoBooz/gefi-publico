import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";

import { chamar } from "../api/cliente";
import type { ContaRead, DecisaoRead, ProjetoRead } from "../api/tipos";
import { mensagemDoErro } from "../autenticacao/useSessao";
import { useContas, useDeTodasAsContas } from "../contas/useContas";
import { moeda } from "../formato";
import { CartaoDecisao } from "./CartaoDecisao";
import { Alerta } from "../ui/Alerta";
import { Botao } from "../ui/Botao";
import { Campo } from "../ui/Campo";
import { Cartao, Vazio } from "../ui/Cartao";
import { SeletorDeConta } from "../contas/SeletorDeConta";
import { IconeMais } from "../ui/Icones";

export function Decisoes() {
  const [criando, setCriando] = useState(false);
  const { itens, carregando, erro } = useDeTodasAsContas<DecisaoRead>(
    "decisoes",
    "decisoes",
  );
  const contas = useContas();
  // Propor é ato de governança: só entra aqui a conta em que a pessoa
  // tem direito a voto. Oferecer as outras levaria a um 403 no envio.
  const ondePosso = contas.data?.filter((c) => c.posso_votar && c.tipo !== "pessoal") ?? [];
  const podeDecidirEmAlguma = ondePosso.length > 0;

  const abertas = itens.filter(({ item }) => item.situacao === "aberta");
  const encerradas = itens.filter(({ item }) => item.situacao !== "aberta");

  return (
    <div className="mx-auto flex max-w-4xl flex-col gap-6">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-conteudo">
            Decisões
          </h1>
          <p className="mt-1 text-sm text-conteudo-sutil">
            O grupo vota por ordem de preferência no que fazer com o dinheiro.
          </p>
        </div>
        <Botao
          onClick={() => setCriando((v) => !v)}
          icone={<IconeMais />}
          variante={criando ? "secundario" : "primario"}
          disabled={!podeDecidirEmAlguma}
        >
          {criando ? "Cancelar" : "Nova decisão"}
        </Botao>
      </header>

      {erro != null && <Alerta tom="erro">{mensagemDoErro(erro)}</Alerta>}

      {criando && podeDecidirEmAlguma && (
        <FormularioDecisao
          contas={ondePosso}
          aoConcluir={() => setCriando(false)}
        />
      )}

      {carregando && (
        <p className="text-sm text-conteudo-sutil">Carregando decisões…</p>
      )}

      {!carregando && itens.length === 0 && (
        <Cartao>
          <Vazio titulo="Nenhuma decisão">
            Proponha uma quando houver mais de um caminho possível para o
            mesmo dinheiro. Cada pessoa ordena as opções, e a apuração diz
            o que o grupo escolheu.
          </Vazio>
        </Cartao>
      )}

      {[...abertas, ...encerradas].map(({ conta, item }) => (
        <CartaoDecisao key={item.id} conta={conta} decisao={item} />
      ))}
    </div>
  );
}

type Opcao = {
  titulo: string;
  /** Vazio = opção avulsa; NOVO = cria um projeto se vencer. */
  projetoId: string;
  valor: string;
  /** Custo estimado do projeto criado (só com NOVO). */
  alvo: string;
};

const NOVO = "__novo__";
const OPCAO_VAZIA: Opcao = { titulo: "", projetoId: "", valor: "", alvo: "" };

function FormularioDecisao({
  contas,
  aoConcluir,
}: {
  contas: ContaRead[];
  aoConcluir: () => void;
}) {
  // Vazio de propósito: ver contas/SeletorDeConta.
  const [contaId, setContaId] = useState("");
  const [titulo, setTitulo] = useState("");
  const [descricao, setDescricao] = useState("");
  const [emDisputa, setEmDisputa] = useState("");
  const [limite, setLimite] = useState(emDias(14));
  const [opcoes, setOpcoes] = useState<Opcao[]>([OPCAO_VAZIA, OPCAO_VAZIA]);
  const clienteQuery = useQueryClient();

  const conta = contas.find((c) => c.id === contaId);

  // Só projetos ABERTOS: a API recusa apontar para um concluído ou
  // cancelado, e oferecer o que vai falhar não ajuda ninguém.
  const projetos = useQuery({
    queryKey: ["projetos", contaId],
    queryFn: () => chamar<ProjetoRead[]>(`/contas/${contaId}/projetos`),
    enabled: Boolean(contaId),
  });
  const abertos = projetos.data?.filter((p) => p.situacao === "aberto") ?? [];

  const criar = useMutation({
    mutationFn: () =>
      chamar<DecisaoRead>(`/contas/${contaId}/decisoes`, {
        metodo: "POST",
        corpo: {
          titulo,
          descricao,
          ...(emDisputa ? { valor_em_disputa: emDisputa } : {}),
          data_limite: new Date(limite).toISOString(),
          opcoes: opcoes
            .filter((o) => o.titulo.trim())
            .map((o) => ({
              titulo: o.titulo.trim(),
              // Os dois juntos ou nenhum: valor sem projeto não reserva
              // nada, e projeto sem valor reservaria zero.
              ...(o.projetoId === NOVO
                ? {
                    cria_projeto: true,
                    ...(o.valor ? { valor: o.valor } : {}),
                    ...(o.alvo ? { projeto_alvo: o.alvo } : {}),
                  }
                : o.projetoId && o.valor
                  ? { projeto_id: o.projetoId, valor: o.valor }
                  : {}),
            })),
        },
      }),
    onSuccess: () => {
      clienteQuery.invalidateQueries({ queryKey: ["decisoes", contaId] });
      aoConcluir();
    },
  });

  function enviar(evento: FormEvent) {
    evento.preventDefault();
    criar.mutate();
  }

  function mexer(indice: number, campo: keyof Opcao, valor: string) {
    setOpcoes((atual) =>
      atual.map((o, i) => (i === indice ? { ...o, [campo]: valor } : o)),
    );
  }

  const validas = opcoes.filter((o) => o.titulo.trim()).length;
  const livre = conta ? Number(conta.livre) : 0;
  // A API recusa a proposta inteira se a MAIOR opção não couber no livre,
  // então é a maior que interessa avisar — e não a soma: as opções
  // disputam o mesmo dinheiro, só uma vence.
  const maior = Math.max(
    0,
    ...opcoes.map((o) => (o.projetoId && o.valor ? Number(o.valor) : 0)),
  );
  const naoCabe = Boolean(conta) && maior > livre;

  return (
    <Cartao titulo="Nova decisão">
      <form onSubmit={enviar} className="flex flex-col gap-4">
        {criar.isError && (
          <Alerta tom="erro">{mensagemDoErro(criar.error)}</Alerta>
        )}

        <SeletorDeConta contas={contas} valor={contaId} aoMudar={setContaId} />

        <Campo
          rotulo="Pergunta"
          required
          minLength={2}
          autoFocus
          placeholder="Para onde vamos em janeiro?"
          value={titulo}
          onChange={(e) => setTitulo(e.target.value)}
        />
        <Campo
          rotulo="Contexto"
          placeholder="opcional"
          value={descricao}
          onChange={(e) => setDescricao(e.target.value)}
        />

        <div className="grid gap-4 sm:grid-cols-2">
          <Campo
            rotulo="Valor em disputa"
            type="number"
            step="0.01"
            min="0.01"
            placeholder="opcional"
            ajuda="Quanto está em jogo, para contexto de quem vota."
            value={emDisputa}
            onChange={(e) => setEmDisputa(e.target.value)}
          />
          <Campo
            rotulo="Votação aberta até"
            type="date"
            required
            value={limite}
            onChange={(e) => setLimite(e.target.value)}
          />
        </div>

        <fieldset className="flex flex-col gap-3">
          <legend className="mb-1 text-sm font-medium text-conteudo">
            Opções
          </legend>

          {opcoes.map((opcao, indice) => (
            <div
              key={indice}
              className="flex flex-col gap-2 rounded-lg border border-borda p-3"
            >
              <input
                value={opcao.titulo}
                required={indice < 2}
                placeholder={`Opção ${indice + 1}`}
                onChange={(e) => mexer(indice, "titulo", e.target.value)}
                className="h-10 rounded-md border border-borda-forte bg-superficie px-3 text-sm text-conteudo placeholder:text-conteudo-fraco"
              />

              {/* É AQUI que a decisão vira dinheiro guardado: opção que
                  aponta um projeto e vence uma votação aprovada é o que
                  move o `reservado` da conta. Sem isto, decidir não
                  reservava nada. */}
              <div
                className={[
                  "grid gap-2",
                  opcao.projetoId === NOVO
                    ? "sm:grid-cols-[1fr_8rem_8rem]"
                    : "sm:grid-cols-[1fr_9rem]",
                ].join(" ")}
              >
                <select
                  value={opcao.projetoId}
                  disabled={!contaId}
                  onChange={(e) => mexer(indice, "projetoId", e.target.value)}
                  className={[
                    "h-9 rounded-md border border-borda bg-superficie px-2 text-sm",
                    "disabled:opacity-55",
                    opcao.projetoId ? "text-conteudo" : "text-conteudo-fraco",
                  ].join(" ")}
                >
                  <option value="">Não reserva dinheiro</option>
                  <option value={NOVO}>Criar projeto com este nome</option>
                  {abertos.map((projeto) => (
                    <option key={projeto.id} value={projeto.id}>
                      Reservar para {projeto.nome}
                    </option>
                  ))}
                </select>

                <input
                  type="number"
                  step="0.01"
                  min="0.01"
                  required={Boolean(opcao.projetoId) && opcao.projetoId !== NOVO}
                  disabled={!opcao.projetoId}
                  placeholder={opcao.projetoId === NOVO ? "Reservar (opcional)" : "Quanto"}
                  aria-label="Quanto reservar"
                  value={opcao.valor}
                  onChange={(e) => mexer(indice, "valor", e.target.value)}
                  className="h-9 rounded-md border border-borda bg-superficie px-2 text-sm text-conteudo placeholder:text-conteudo-fraco disabled:opacity-55"
                />
                {opcao.projetoId === NOVO && (
                  <input
                    type="number"
                    step="0.01"
                    min="0.01"
                    placeholder="Custo (opcional)"
                    aria-label="Custo estimado do projeto"
                    value={opcao.alvo}
                    onChange={(e) => mexer(indice, "alvo", e.target.value)}
                    className="h-9 rounded-md border border-borda bg-superficie px-2 text-sm text-conteudo placeholder:text-conteudo-fraco"
                  />
                )}
              </div>
              {opcao.projetoId === NOVO && (
                <p className="text-xs text-conteudo-fraco">
                  Se esta opção vencer, nasce o projeto “{opcao.titulo.trim() || "…"}” neste caixa
                  {opcao.valor ? " com o valor já reservado" : ""}. Perdendo, nada é criado.
                </p>
              )}
            </div>
          ))}

          <div>
            <Botao
              tamanho="sm"
              variante="discreto"
              icone={<IconeMais />}
              onClick={() => setOpcoes((atual) => [...atual, OPCAO_VAZIA])}
            >
              Mais uma opção
            </Botao>
          </div>

          <p className="text-xs text-conteudo-fraco">
            Pelo menos duas. Vazias são ignoradas.
            {contaId && abertos.length === 0 && (
              <>
                {" "}
                Esta conta não tem projeto em aberto: uma opção pode criar
                um, que nasce se ela vencer.
              </>
            )}
          </p>
        </fieldset>

        {conta && (
          <Alerta tom={naoCabe ? "erro" : "info"}>
            {naoCabe ? (
              <>
                A maior opção ({moeda(maior)}) não cabe no saldo livre de{" "}
                {conta.nome} ({moeda(livre)}).
              </>
            ) : (
              <>
                Saldo livre de {conta.nome}: {moeda(livre)}. As opções
                disputam o mesmo dinheiro — só a vencedora reserva.
              </>
            )}
          </Alerta>
        )}

        <div className="flex gap-2">
          <Botao
            type="submit"
            carregando={criar.isPending}
            disabled={validas < 2 || !contaId || naoCabe}
          >
            Propor decisão
          </Botao>
          <Botao variante="discreto" onClick={aoConcluir}>
            Cancelar
          </Botao>
        </div>
      </form>
    </Cartao>
  );
}

/** Data em `yyyy-mm-dd`, N dias à frente — formato que o input espera. */
function emDias(dias: number): string {
  const alvo = new Date();
  alvo.setDate(alvo.getDate() + dias);
  return alvo.toISOString().slice(0, 10);
}
