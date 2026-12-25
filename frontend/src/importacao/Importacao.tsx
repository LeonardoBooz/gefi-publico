import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type ChangeEvent, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";

import { chamar } from "../api/cliente";
import type {
  ArquivoImportadoRead,
  ImportacaoCreate,
  ImportacaoPrevia,
} from "../api/tipos";
import { mensagemDoErro } from "../autenticacao/useSessao";
import { SeletorDeConta } from "../contas/SeletorDeConta";
import { useContaPessoal, useContas } from "../contas/useContas";
import { data, dataHora, moeda, moedaComSinal } from "../formato";
import { ExtratoDeExemplo } from "./ExtratoDeExemplo";
import { Alerta } from "../ui/Alerta";
import { Botao } from "../ui/Botao";
import { Cartao, Vazio } from "../ui/Cartao";
import { GefiDiz } from "../ui/Marca";

type Banco = ImportacaoCreate["banco"];

/**
 * Bancos de que o sistema sabe ler extrato. A pessoa escolhe, e o
 * servidor não adivinha: o OFX da Ailos nem traz o código do banco.
 */
const BANCOS: { id: Banco; nome: string; logo: string; formatos: string; como: string }[] = [
  {
    id: "ailos",
    nome: "Ailos",
    logo: "/bancos/ailos.png",
    formatos: "OFX ou CSV",
    como: "No internet banking da Ailos: Extrato → escolha o período → exportar em OFX ou CSV.",
  },
  {
    id: "nubank",
    nome: "Nubank",
    logo: "/bancos/nubank.png",
    formatos: "OFX ou CSV",
    como: "No app do Nubank, peça o extrato da conta do período e escolha OFX ou CSV.",
  },
];

/** Mesmo teto do servidor; avisar aqui poupa o envio de um arquivo recusado. */
const MAX_BYTES = 512 * 1024;

type Arquivo = { nome: string; conteudo: string };

function lerComoBase64(arquivo: File): Promise<string> {
  return new Promise((resolver, rejeitar) => {
    const leitor = new FileReader();
    // Base64 dos BYTES, e não o texto: o servidor calcula o hash do
    // arquivo exatamente como veio, e `readAsText` reinterpretaria o
    // CP1252 da Ailos como UTF-8, estragando acentos e o próprio hash.
    leitor.onload = () => resolver(String(leitor.result).split(",", 2)[1] ?? "");
    leitor.onerror = () => rejeitar(leitor.error);
    leitor.readAsDataURL(arquivo);
  });
}

export function Importacao() {
  const contas = useContas();
  const clienteQuery = useQueryClient();
  const entrada = useRef<HTMLInputElement>(null);

  const [contaId, setContaId] = useState("");
  const [banco, setBanco] = useState<Banco>("ailos");
  const [arquivo, setArquivo] = useState<Arquivo | null>(null);
  const [erroLocal, setErroLocal] = useState("");
  const [concluida, setConcluida] = useState<ArquivoImportadoRead | null>(null);

  // Importar é lançar, e passa pela política do caixa. Oferecer um caixa
  // que vai dar 403 no fim é pior do que não oferecer.
  const permitidas = (contas.data ?? [])
    .filter((c) => c.posso_lancar)
    // A pessoal primeiro: é para onde o extrato do banco vai quase sempre.
    .sort((a, b) => Number(b.tipo === "pessoal") - Number(a.tipo === "pessoal"));

  // Diferente dos outros formulários, aqui a conta já vem escolhida: o
  // extrato é de uma conta bancária da pessoa, e o lugar dele é a
  // "Minhas finanças". Levar para uma compartilhada é a exceção.
  const pessoal = useContaPessoal();
  useEffect(() => {
    if (!contaId && pessoal.data) setContaId(pessoal.data.id);
  }, [contaId, pessoal.data]);

  const corpo = (a: Arquivo): ImportacaoCreate => ({
    banco,
    nome_arquivo: a.nome,
    conteudo: a.conteudo,
  });

  const previa = useMutation({
    mutationFn: (a: Arquivo) =>
      chamar<ImportacaoPrevia>(`/contas/${contaId}/importacoes/previa`, {
        metodo: "POST",
        corpo: corpo(a),
      }),
  });

  const importar = useMutation({
    mutationFn: (a: Arquivo) =>
      chamar<ArquivoImportadoRead>(`/contas/${contaId}/importacoes`, {
        metodo: "POST",
        corpo: corpo(a),
      }),
    onSuccess: (resultado) => {
      setConcluida(resultado);
      limpar();
      clienteQuery.invalidateQueries({ queryKey: ["transacoes"] });
      clienteQuery.invalidateQueries({ queryKey: ["transacoes-resumo"] });
      clienteQuery.invalidateQueries({ queryKey: ["contas"] });
      clienteQuery.invalidateQueries({ queryKey: ["importacoes", contaId] });
    },
  });

  function limpar() {
    setArquivo(null);
    previa.reset();
    if (entrada.current) entrada.current.value = "";
  }

  async function escolher(evento: ChangeEvent<HTMLInputElement>) {
    const escolhido = evento.target.files?.[0];
    setErroLocal("");
    setConcluida(null);
    importar.reset();
    if (!escolhido) return limpar();

    if (escolhido.size > MAX_BYTES) {
      setErroLocal(
        "Arquivo grande demais. Exporte um período menor do extrato.",
      );
      return limpar();
    }

    const lido = { nome: escolhido.name, conteudo: await lerComoBase64(escolhido) };
    setArquivo(lido);
    previa.mutate(lido);
  }

  // Trocar conta ou banco invalida a prévia: duplicadas e leitor dependem
  // dos dois.
  function trocarConta(id: string) {
    setContaId(id);
    setConcluida(null);
    limpar();
  }

  const dados = previa.data;
  const podeImportar =
    !!arquivo && !!dados && !dados.arquivo_ja_importado && dados.novas + (dados.conciliadas ?? 0) > 0;

  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-6">
      <header>
        <h1 className="text-2xl font-semibold tracking-tight text-conteudo">
          Importar extrato
        </h1>
        <p className="mt-1 text-sm text-conteudo-sutil">
          Trazer os lançamentos do banco sem digitar um por um. Você confere
          antes de confirmar, e o que já estiver lançado é ignorado.
        </p>
      </header>

      {contas.isError && (
        <Alerta tom="erro">{mensagemDoErro(contas.error)}</Alerta>
      )}

      <Cartao titulo="De onde vem" tutorial="importar-origem">
        <div className="flex flex-col gap-4">
          <SeletorDeConta
            contas={permitidas}
            valor={contaId}
            aoMudar={trocarConta}
            rotulo="Para qual conta"
          />

          {contas.data && permitidas.length === 0 && (
            <Alerta tom="atencao">
              Importar exige poder lançar, e nenhuma das suas contas
              permite. Num caixa, um administrador pode tornar você
              tesoureiro.
            </Alerta>
          )}

          <fieldset className="flex flex-col gap-1.5">
            <legend className="mb-1.5 text-sm font-medium text-conteudo">
              Banco
            </legend>
            <div role="radiogroup" className="grid gap-2 sm:grid-cols-2">
              {BANCOS.map((b) => (
                <button
                  key={b.id}
                  type="button"
                  role="radio"
                  aria-checked={banco === b.id}
                  onClick={() => {
                    setBanco(b.id);
                    limpar();
                  }}
                  className={[
                    "flex items-center gap-3 rounded-lg border p-3 text-left transition-colors",
                    banco === b.id
                      ? "border-marca bg-marca-fraca"
                      : "border-borda hover:border-borda-forte",
                  ].join(" ")}
                >
                  <img
                    src={b.logo}
                    alt=""
                    width={36}
                    height={36}
                    className="size-9 shrink-0 object-contain"
                  />
                  <span className="min-w-0">
                    <span className="block text-sm font-medium text-conteudo">
                      {b.nome}
                    </span>
                    <span className="block text-xs text-conteudo-sutil">
                      {b.formatos}
                    </span>
                  </span>
                </button>
              ))}
            </div>
          </fieldset>

          <label data-tutorial="importar-arquivo" className="flex flex-col gap-1.5">
            <span className="text-sm font-medium text-conteudo">Arquivo</span>
            <input
              ref={entrada}
              type="file"
              accept=".ofx,.csv"
              disabled={!contaId}
              onChange={escolher}
              className={[
                "text-sm text-conteudo-sutil",
                "file:mr-3 file:h-10 file:rounded-md file:border file:border-borda-forte",
                "file:bg-superficie file:px-4 file:text-sm file:font-medium file:text-conteudo",
                "hover:file:bg-superficie-sutil disabled:opacity-55",
              ].join(" ")}
            />
            <span className="text-xs text-conteudo-fraco">
              {contaId
                ? BANCOS.find((b) => b.id === banco)?.como
                : "Escolha a conta primeiro."}
            </span>
          </label>

          {erroLocal && <Alerta tom="erro">{erroLocal}</Alerta>}
          {previa.isError && (
            <Alerta tom="erro">{mensagemDoErro(previa.error)}</Alerta>
          )}
          {previa.isPending && (
            <p className="text-sm text-conteudo-sutil">Lendo o extrato…</p>
          )}
        </div>
      </Cartao>

      {concluida && <Resultado arquivo={concluida} />}

      {dados && arquivo && (
        <Previa
          dados={dados}
          importando={importar.isPending}
          erro={importar.isError ? mensagemDoErro(importar.error) : ""}
          podeImportar={podeImportar}
          aoImportar={() => importar.mutate(arquivo)}
          aoCancelar={limpar}
        />
      )}

      {contaId && <Historico contaId={contaId} />}

      <ExtratoDeExemplo />
    </div>
  );
}

function Previa({
  dados,
  importando,
  erro,
  podeImportar,
  aoImportar,
  aoCancelar,
}: {
  dados: ImportacaoPrevia;
  importando: boolean;
  erro: string;
  podeImportar: boolean;
  aoImportar: () => void;
  aoCancelar: () => void;
}) {
  return (
    <Cartao titulo="Conferir antes de importar">
      <div className="flex flex-col gap-4">
        {dados.arquivo_ja_importado && (
          <Alerta tom="atencao" titulo="Este arquivo já foi importado">
            Você enviou exatamente este arquivo
            {dados.importado_em ? ` em ${data(dados.importado_em)}` : ""}.
            Para trazer lançamentos novos, exporte o extrato de novo no
            banco — o que já estiver aqui é ignorado.
          </Alerta>
        )}

        <div className="grid gap-3 sm:grid-cols-4">
          <Numero rotulo="Novos" valor={String(dados.novas)} />
          <Numero
            rotulo="Já lançados"
            valor={String(dados.duplicadas + (dados.conciliadas ?? 0))}
          />
          <Numero rotulo="Entradas" valor={moeda(dados.entradas)} cor="text-sucesso" />
          <Numero rotulo="Saídas" valor={moeda(dados.saidas)} cor="text-perigo" />
        </div>

        {(dados.conciliadas ?? 0) > 0 && (
          <Alerta tom="info" titulo="Reconhecidos no extrato">
            {dados.conciliadas === 1 ? "Uma linha corresponde" : `${dados.conciliadas} linhas correspondem`}{" "}
            a lançamentos que o Gefi já tinha registrado (a saída de uma contribuição ou um
            aporte). Eles passam a valer como lançamentos do banco, sem duplicar.
          </Alerta>
        )}

        {dados.linhas.length === 0 ? (
          <Vazio titulo="Nenhum lançamento no arquivo">
            O extrato não tem movimentação no período — só o saldo.
          </Vazio>
        ) : (
          <ul className="max-h-96 divide-y divide-borda overflow-y-auto rounded-lg border border-borda">
            {dados.linhas.map((linha, i) => (
              <li
                key={i}
                className={[
                  "flex items-center gap-3 px-3 py-2 text-sm",
                  linha.duplicada || linha.conciliada_com ? "opacity-50" : "",
                ].join(" ")}
              >
                <span className="w-24 shrink-0 text-conteudo-sutil tabular-nums">
                  {data(linha.data)}
                </span>
                <span className="min-w-0 flex-1 truncate text-conteudo" title={linha.descricao}>
                  {linha.descricao}
                </span>
                {linha.deposito && (
                  <span
                    className="shrink-0 rounded bg-marca-fraca px-1.5 py-0.5 text-xs text-marca"
                    title="O texto deste depósito aparece na descrição"
                  >
                    {linha.credito ? "resgate de" : "aporte em"} {linha.deposito}
                  </span>
                )}
                {linha.conciliada_com && (
                  <span
                    className="shrink-0 rounded bg-fundo-sutil px-1.5 py-0.5 text-xs text-conteudo-sutil"
                    title={`Corresponde a: ${linha.conciliada_com}`}
                  >
                    reconhecido
                  </span>
                )}
                {linha.duplicada && (
                  <span className="shrink-0 rounded bg-fundo-sutil px-1.5 py-0.5 text-xs text-conteudo-sutil">
                    já lançado
                  </span>
                )}
                <span
                  className={[
                    "shrink-0 tabular-nums",
                    linha.credito ? "text-sucesso" : "text-conteudo",
                  ].join(" ")}
                >
                  {moedaComSinal(linha.valor, linha.credito)}
                </span>
              </li>
            ))}
          </ul>
        )}

        {erro && <Alerta tom="erro">{erro}</Alerta>}

        <div className="flex flex-wrap justify-end gap-2">
          <Botao variante="secundario" onClick={aoCancelar}>
            Cancelar
          </Botao>
          <Botao onClick={aoImportar} disabled={!podeImportar} carregando={importando}>
            {dados.novas === 0 && (dados.conciliadas ?? 0) > 0
              ? "Reconhecer no extrato"
              : dados.novas === 0
              ? "Nada novo para importar"
              : `Importar ${dados.novas} ${dados.novas === 1 ? "lançamento" : "lançamentos"}`}
          </Botao>
        </div>
      </div>
    </Cartao>
  );
}

function Resultado({ arquivo }: { arquivo: ArquivoImportadoRead }) {
  const n = arquivo.linhas_importadas;
  return (
    <div className="flex flex-col gap-3">
      <Alerta tom="sucesso" titulo="Extrato importado">
        {n} {n === 1 ? "lançamento entrou" : "lançamentos entraram"}
        {arquivo.linhas_ignoradas > 0 &&
          `; ${arquivo.linhas_ignoradas} já estavam lançados e foram ignorados`}
        .
      </Alerta>
      {n > 0 && (
        // O Gefi aparece porque há um próximo passo útil, não para comemorar.
        <GefiDiz humor="ideia">
          Os lançamentos chegam sem categoria. Classificar em{" "}
          <Link to="/transacoes" className="font-medium text-marca underline">
            Transações
          </Link>{" "}
          é o que vai me deixar mostrar para onde o dinheiro está indo.
        </GefiDiz>
      )}
    </div>
  );
}

function Historico({ contaId }: { contaId: string }) {
  const historico = useQuery({
    queryKey: ["importacoes", contaId],
    queryFn: () =>
      chamar<ArquivoImportadoRead[]>(`/contas/${contaId}/importacoes`),
  });

  if (!historico.data?.length) return null;

  return (
    <Cartao titulo="Importados nesta conta">
      <ul className="divide-y divide-borda">
        {historico.data.map((a) => (
          <li key={a.id} className="flex items-center justify-between gap-3 py-2 text-sm">
            <span className="min-w-0">
              <span className="block truncate text-conteudo">
                {a.nome_arquivo || "Extrato"}
              </span>
              <span className="block text-xs text-conteudo-sutil">
                {dataHora(a.importado_em)} · {a.formato.toUpperCase()}
              </span>
            </span>
            <span className="shrink-0 text-xs text-conteudo-sutil tabular-nums">
              {a.linhas_importadas} novos · {a.linhas_ignoradas} ignorados
            </span>
          </li>
        ))}
      </ul>
    </Cartao>
  );
}

function Numero({
  rotulo,
  valor,
  cor = "text-conteudo",
}: {
  rotulo: string;
  valor: string;
  cor?: string;
}) {
  return (
    <div className="rounded-lg border border-borda px-3 py-2">
      <p className="text-xs text-conteudo-sutil">{rotulo}</p>
      <p className={`text-base font-semibold tabular-nums ${cor}`}>{valor}</p>
    </div>
  );
}
