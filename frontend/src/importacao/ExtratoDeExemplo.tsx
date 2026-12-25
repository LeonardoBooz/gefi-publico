import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type ChangeEvent, type FormEvent, useState } from "react";

import { chamar } from "../api/cliente";
import type { ExtratoModeloRead } from "../api/tipos";
import { mensagemDoErro } from "../autenticacao/useSessao";
import { data } from "../formato";
import { Alerta } from "../ui/Alerta";
import { Botao } from "../ui/Botao";
import { Campo } from "../ui/Campo";
import { Cartao } from "../ui/Cartao";

const MAX_BYTES = 2 * 1024 * 1024;
const CHAVE = ["extratos-modelo"];

/**
 * "Seu banco não está na lista?" A pessoa envia, se quiser, um extrato
 * real para criarmos o leitor. A política vem ANTES do botão, e o aceite é
 * por envio: é um extrato com dados pessoais.
 */
export function ExtratoDeExemplo() {
  const [aberto, setAberto] = useState(false);
  const meus = useQuery({
    queryKey: CHAVE,
    queryFn: () => chamar<ExtratoModeloRead[]>("/extratos-modelo"),
  });

  return (
    <Cartao
      titulo="Seu banco não está na lista?"
      acao={
        <Botao tamanho="sm" variante={aberto ? "secundario" : "primario"} onClick={() => setAberto((v) => !v)}>
          {aberto ? "Fechar" : "Enviar um extrato de exemplo"}
        </Botao>
      }
    >
      <p className="text-sm text-conteudo-sutil">
        Para ler o extrato de um banco novo, precisamos ver como ele vem. Se quiser
        ajudar, envie um arquivo .ofx ou .csv exportado do seu banco.
      </p>
      {aberto && <Formulario aoConcluir={() => setAberto(false)} />}
      {meus.data && meus.data.length > 0 && <MeusEnvios envios={meus.data} />}
    </Cartao>
  );
}

function Politica() {
  return (
    <div className="rounded-md bg-fundo-sutil p-3 text-xs leading-relaxed text-conteudo-sutil">
      <p className="font-medium text-conteudo">Como tratamos o seu arquivo</p>
      <ul className="mt-1.5 list-disc space-y-1 pl-4">
        <li>O envio é voluntário e serve <strong>só para criar o leitor</strong> desse banco.</li>
        <li>
          Fica guardado no nosso servidor por <strong>no máximo 30 dias</strong> e é apagado
          automaticamente. Você pode apagar antes, aqui mesmo.
        </li>
        <li>
          Não é compartilhado com ninguém nem enviado por e-mail. Só quem mantém o Gefi tem
          acesso, e os testes do sistema usam dados inventados, nunca o seu arquivo.
        </li>
        <li>
          Um extrato traz nomes, valores e contrapartes. Se preferir, apague ou troque o que
          achar sensível antes de enviar: o que importa para nós é o formato.
        </li>
        <li>
          Ao enviar, você declara que o extrato é seu ou que tem autorização para compartilhá-lo.
        </li>
      </ul>
    </div>
  );
}

function lerComoBase64(arquivo: File): Promise<string> {
  return new Promise((resolver, rejeitar) => {
    const leitor = new FileReader();
    leitor.onload = () => resolver(String(leitor.result).split(",", 2)[1] ?? "");
    leitor.onerror = () => rejeitar(leitor.error);
    leitor.readAsDataURL(arquivo);
  });
}

function Formulario({ aoConcluir }: { aoConcluir: () => void }) {
  const [banco, setBanco] = useState("");
  const [observacao, setObservacao] = useState("");
  const [arquivo, setArquivo] = useState<{ nome: string; conteudo: string } | null>(null);
  const [aceite, setAceite] = useState(false);
  const [erroLocal, setErroLocal] = useState("");
  const clienteQuery = useQueryClient();

  const enviar = useMutation({
    mutationFn: () =>
      chamar<ExtratoModeloRead>("/extratos-modelo", {
        metodo: "POST",
        corpo: {
          banco,
          observacao,
          nome_arquivo: arquivo?.nome ?? "",
          conteudo: arquivo?.conteudo ?? "",
          consentimento: true,
        },
      }),
    onSuccess: () => {
      clienteQuery.invalidateQueries({ queryKey: CHAVE });
      aoConcluir();
    },
  });

  async function escolher(e: ChangeEvent<HTMLInputElement>) {
    setErroLocal("");
    const escolhido = e.target.files?.[0];
    if (!escolhido) return setArquivo(null);
    if (escolhido.size > MAX_BYTES) {
      setArquivo(null);
      return setErroLocal("O arquivo passa de 2 MB.");
    }
    setArquivo({ nome: escolhido.name, conteudo: await lerComoBase64(escolhido) });
  }

  function submeter(e: FormEvent) {
    e.preventDefault();
    enviar.mutate();
  }

  return (
    <form onSubmit={submeter} className="mt-4 flex flex-col gap-4 border-t border-borda pt-4">
      {enviar.isError && <Alerta tom="erro">{mensagemDoErro(enviar.error)}</Alerta>}
      {erroLocal && <Alerta tom="erro">{erroLocal}</Alerta>}
      <Campo
        rotulo="Banco"
        required
        minLength={2}
        maxLength={60}
        placeholder="Ex.: Banco do Brasil, Nubank, Sicredi"
        value={banco}
        onChange={(e) => setBanco(e.target.value)}
      />
      <label className="flex flex-col gap-1.5">
        <span className="text-sm font-medium text-conteudo">Arquivo (.ofx ou .csv)</span>
        <input
          type="file"
          accept=".ofx,.csv,text/csv,application/x-ofx"
          required
          onChange={escolher}
          className="text-sm text-conteudo-sutil file:mr-3 file:rounded-md file:border file:border-borda-forte file:bg-superficie file:px-3 file:py-1.5 file:text-sm file:text-conteudo"
        />
      </label>
      <Campo
        rotulo="Observação (opcional)"
        maxLength={500}
        placeholder="Onde exportou, que período cobre…"
        value={observacao}
        onChange={(e) => setObservacao(e.target.value)}
      />
      <Politica />
      <label className="flex items-start gap-2.5 text-sm">
        <input
          type="checkbox"
          checked={aceite}
          onChange={(e) => setAceite(e.target.checked)}
          className="mt-0.5 size-4 shrink-0 accent-[var(--gefi-marca)]"
        />
        <span className="text-conteudo">
          Li como o arquivo é tratado e concordo em enviá-lo para criar o leitor do meu banco.
        </span>
      </label>
      <div>
        <Botao type="submit" disabled={!aceite || !arquivo} carregando={enviar.isPending}>
          Enviar extrato
        </Botao>
      </div>
    </form>
  );
}

function MeusEnvios({ envios }: { envios: ExtratoModeloRead[] }) {
  const clienteQuery = useQueryClient();
  const apagar = useMutation({
    mutationFn: (protocolo: string) =>
      chamar<void>(`/extratos-modelo/${protocolo}`, { metodo: "DELETE" }),
    onSuccess: () => clienteQuery.invalidateQueries({ queryKey: CHAVE }),
  });

  return (
    <div className="mt-4 border-t border-borda pt-4">
      <p className="text-sm font-medium text-conteudo">Seus envios</p>
      {apagar.isError && <Alerta tom="erro">{mensagemDoErro(apagar.error)}</Alerta>}
      <ul className="mt-2 flex flex-col gap-2">
        {envios.map((e) => (
          <li key={e.protocolo} className="flex flex-wrap items-center justify-between gap-2 text-sm">
            <span className="min-w-0">
              <span className="text-conteudo">{e.banco}</span>{" "}
              <span className="text-xs text-conteudo-fraco">
                · {e.formato.toUpperCase()} · enviado em {data(e.enviado_em)} · apagado até {data(e.expira_em)}
              </span>
            </span>
            <Botao
              tamanho="sm"
              variante="discreto"
              className="text-perigo"
              carregando={apagar.isPending && apagar.variables === e.protocolo}
              onClick={() => apagar.mutate(e.protocolo)}
            >
              Apagar agora
            </Botao>
          </li>
        ))}
      </ul>
    </div>
  );
}
