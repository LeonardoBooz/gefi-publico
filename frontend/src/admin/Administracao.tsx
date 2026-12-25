import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Navigate } from "react-router-dom";

import { chamar, enderecoDaApi } from "../api/cliente";
import type {
  ExtratoModeloAdmin,
  RelatoAdmin,
  ResumoPlataforma,
  SugestaoAdmin,
} from "../api/tipos";
import { mensagemDoErro, useSessao } from "../autenticacao/useSessao";
import { data, dataHora } from "../formato";
import { Alerta } from "../ui/Alerta";
import { Botao } from "../ui/Botao";
import { Cartao, Vazio } from "../ui/Cartao";

/**
 * Administração da PLATAFORMA (não de um caixa): o que chegou de quem usa
 * o Gefi. Relatos de problema, sugestões e extratos de exemplo vivem em
 * disco no servidor; esta tela poupa entrar nele para lê-los.
 *
 * Quem vê é decidido no servidor (ADMINS_PLATAFORMA). Esconder o item do
 * menu aqui é só conforto: as rotas respondem 404 para os outros.
 */

type Aba = "relatos" | "sugestoes" | "extratos";

export function Administracao() {
  const { usuario, carregando } = useSessao();
  const [aba, setAba] = useState<Aba>("relatos");

  if (carregando) return null;
  if (!usuario?.administra_plataforma) return <Navigate to="/contas" replace />;

  return (
    <div className="mx-auto flex max-w-5xl flex-col gap-6">
      <header>
        <h1 className="text-2xl font-semibold tracking-tight text-conteudo">Administração</h1>
        <p className="mt-1 text-sm text-conteudo-sutil">
          O que chegou de quem usa o Gefi: relatos, sugestões e extratos de exemplo.
        </p>
      </header>

      <Resumo />

      <div role="tablist" className="flex gap-1 border-b border-borda">
        {(
          [
            ["relatos", "Relatos de problema"],
            ["sugestoes", "Sugestões"],
            ["extratos", "Extratos de exemplo"],
          ] as const
        ).map(([valor, rotulo]) => (
          <button
            key={valor}
            role="tab"
            aria-selected={aba === valor}
            onClick={() => setAba(valor)}
            className={[
              "-mb-px border-b-2 px-3 py-2 text-sm transition-colors",
              aba === valor
                ? "border-marca font-medium text-conteudo"
                : "border-transparent text-conteudo-sutil hover:text-conteudo",
            ].join(" ")}
          >
            {rotulo}
          </button>
        ))}
      </div>

      {aba === "relatos" && <Relatos />}
      {aba === "sugestoes" && <Sugestoes />}
      {aba === "extratos" && <Extratos />}
    </div>
  );
}

function Resumo() {
  const resumo = useQuery({
    queryKey: ["admin", "resumo"],
    queryFn: () => chamar<ResumoPlataforma>("/admin/resumo"),
  });
  const r = resumo.data;
  if (!r) return null;

  const numeros = [
    ["Pessoas", r.usuarios, `${r.usuarios_confirmados} confirmadas · ${r.usuarios_novos_7_dias} novas na semana`],
    ["Caixas", r.caixas, "compartilhados"],
    ["Lançamentos", r.lancamentos, "em todas as contas"],
    ["Relatos", r.relatos, "de problema"],
    ["Sugestões", r.sugestoes, "recebidas"],
    ["Extratos", r.extratos_modelo, "de exemplo guardados"],
  ] as const;

  return (
    <div className="grid grid-cols-2 gap-3 md:grid-cols-3">
      {numeros.map(([rotulo, valor, detalhe]) => (
        <Cartao key={rotulo}>
          <p className="text-xs text-conteudo-fraco">{rotulo}</p>
          <p className="numerico mt-1 text-2xl font-semibold text-conteudo">{valor}</p>
          <p className="mt-0.5 text-xs text-conteudo-sutil">{detalhe}</p>
        </Cartao>
      ))}
    </div>
  );
}

function Relatos() {
  const relatos = useQuery({
    queryKey: ["admin", "relatos"],
    queryFn: () => chamar<RelatoAdmin[]>("/admin/relatos"),
  });
  if (relatos.isError) return <Alerta tom="erro">{mensagemDoErro(relatos.error)}</Alerta>;
  if (!relatos.data) return null;
  if (relatos.data.length === 0) {
    return <Cartao><Vazio titulo="Nenhum relato">Ninguém reportou problema ainda.</Vazio></Cartao>;
  }
  return (
    <ul className="flex flex-col gap-3">
      {relatos.data.map((r) => (
        <li key={r.protocolo}>
          <Relato relato={r} />
        </li>
      ))}
    </ul>
  );
}

function Relato({ relato: r }: { relato: RelatoAdmin }) {
  const [tela, setTela] = useState(false);
  return (
    <Cartao>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="font-medium text-conteudo">{r.titulo}</p>
          <p className="text-xs text-conteudo-fraco">
            {dataHora(r.quando)} · {r.usuario_email} · {r.url || "sem URL"}
          </p>
        </div>
        <code className="text-[0.7rem] text-conteudo-fraco">{r.protocolo}</code>
      </div>
      <p className="mt-3 whitespace-pre-wrap text-sm text-conteudo">{r.descricao}</p>
      {r.esperado && (
        <p className="mt-2 whitespace-pre-wrap text-sm text-conteudo-sutil">
          <span className="font-medium">Esperado:</span> {r.esperado}
        </p>
      )}
      {r.navegador && <p className="mt-2 truncate text-xs text-conteudo-fraco">{r.navegador}</p>}
      {r.tem_tela && (
        <div className="mt-3">
          <Botao tamanho="sm" variante="secundario" onClick={() => setTela((v) => !v)}>
            {tela ? "Esconder captura" : "Ver captura de tela"}
          </Botao>
          {tela && (
            <img
              src={enderecoDaApi(`/admin/relatos/${r.protocolo}/tela`)}
              alt={`Captura do relato ${r.titulo}`}
              className="mt-3 max-h-[32rem] rounded-md border border-borda"
            />
          )}
        </div>
      )}
    </Cartao>
  );
}

function Sugestoes() {
  const sugestoes = useQuery({
    queryKey: ["admin", "sugestoes"],
    queryFn: () => chamar<SugestaoAdmin[]>("/admin/sugestoes"),
  });
  if (sugestoes.isError) return <Alerta tom="erro">{mensagemDoErro(sugestoes.error)}</Alerta>;
  if (!sugestoes.data) return null;
  if (sugestoes.data.length === 0) {
    return <Cartao><Vazio titulo="Nenhuma sugestão">Ainda não chegou nenhuma.</Vazio></Cartao>;
  }
  return (
    <ul className="flex flex-col gap-3">
      {sugestoes.data.map((s) => (
        <li key={s.protocolo}>
          <Cartao>
            <div className="flex flex-wrap items-start justify-between gap-2">
              <p className="text-xs text-conteudo-fraco">
                {dataHora(s.quando)} · {s.usuario_email} · {s.url || "sem URL"}
              </p>
              <code className="text-[0.7rem] text-conteudo-fraco">{s.protocolo}</code>
            </div>
            {s.texto && <p className="mt-2 whitespace-pre-wrap text-sm text-conteudo">{s.texto}</p>}
            {s.tem_audio && (
              <audio
                controls
                preload="none"
                src={enderecoDaApi(`/admin/sugestoes/${s.protocolo}/audio`)}
                className="mt-3 w-full"
              />
            )}
          </Cartao>
        </li>
      ))}
    </ul>
  );
}

function Extratos() {
  const clienteQuery = useQueryClient();
  const extratos = useQuery({
    queryKey: ["admin", "extratos"],
    queryFn: () => chamar<ExtratoModeloAdmin[]>("/admin/extratos-modelo"),
  });
  const apagar = useMutation({
    mutationFn: (protocolo: string) =>
      chamar<void>(`/admin/extratos-modelo/${protocolo}`, { metodo: "DELETE" }),
    onSuccess: () => clienteQuery.invalidateQueries({ queryKey: ["admin"] }),
  });

  if (extratos.isError) return <Alerta tom="erro">{mensagemDoErro(extratos.error)}</Alerta>;
  if (!extratos.data) return null;

  return (
    <div className="flex flex-col gap-3">
      <Alerta tom="atencao">
        São extratos reais, com dados pessoais. Use só para escrever o leitor, não copie
        para o repositório (os testes usam extratos inventados) e apague assim que o
        leitor estiver pronto. O que sobrar é apagado sozinho no prazo.
      </Alerta>
      {apagar.isError && <Alerta tom="erro">{mensagemDoErro(apagar.error)}</Alerta>}
      {extratos.data.length === 0 ? (
        <Cartao><Vazio titulo="Nenhum extrato guardado">Nada recebido nos últimos 30 dias.</Vazio></Cartao>
      ) : (
        <ul className="flex flex-col gap-3">
          {extratos.data.map((e) => (
            <li key={e.protocolo}>
              <Cartao>
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="min-w-0">
                    <p className="font-medium text-conteudo">
                      {e.banco} <span className="text-xs font-normal text-conteudo-fraco">· {e.formato.toUpperCase()}</span>
                    </p>
                    <p className="text-xs text-conteudo-fraco">
                      {e.usuario_email} · enviado {dataHora(e.enviado_em)} · apagado até {data(e.expira_em)}
                    </p>
                    {e.observacao && <p className="mt-2 text-sm text-conteudo-sutil">“{e.observacao}”</p>}
                  </div>
                  <div className="flex gap-2">
                    <a
                      href={enderecoDaApi(`/admin/extratos-modelo/${e.protocolo}/arquivo`)}
                      download
                      className="inline-flex h-8 items-center rounded-md border border-borda-forte px-3 text-sm text-conteudo hover:bg-fundo-sutil"
                    >
                      Baixar
                    </a>
                    <Botao
                      tamanho="sm"
                      variante="discreto"
                      className="text-perigo"
                      carregando={apagar.isPending && apagar.variables === e.protocolo}
                      onClick={() => apagar.mutate(e.protocolo)}
                    >
                      Apagar
                    </Botao>
                  </div>
                </div>
              </Cartao>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
