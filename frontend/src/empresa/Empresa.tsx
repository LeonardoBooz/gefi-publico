import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";

import { chamar } from "../api/cliente";
import type {
  AcessoResultado,
  CaixaDaEntidade,
  ChaveApiCriada,
  ChaveApiRead,
  EntidadeRead,
  MembroDaEntidade,
  MinhaEntidadeRead,
  VinculoRead,
} from "../api/tipos";
import { mensagemDoErro } from "../autenticacao/useSessao";
import { useContas } from "../contas/useContas";
import { Alerta as Aviso } from "../ui/Alerta";
import { Botao } from "../ui/Botao";
import { Campo } from "../ui/Campo";
import { Cartao, Vazio } from "../ui/Cartao";
import { IconeLixeira, IconeMais } from "../ui/Icones";

const MINHA = ["entidades", "minha"];

/**
 * Empresa: a entidade do domínio do e-mail (docs/entidades.md).
 *
 * Na conta pessoal, aparecem as contas corporativas vinculadas e a troca.
 * Na conta corporativa, a administração da empresa: domínio, pessoas,
 * caixas e chaves da API.
 */
export function Empresa() {
  const minha = useQuery({ queryKey: MINHA, queryFn: () => chamar<MinhaEntidadeRead>("/entidades/minha") });
  const dados = minha.data;
  const entidade = dados?.entidade;
  const admin = dados?.papel === "administrador" && dados?.situacao === "ativo";

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <header>
        <h1 className="text-2xl font-semibold text-conteudo">Empresa</h1>
        <p className="mt-1 text-sm text-conteudo-sutil">
          Use o Gefi por conta própria e, se quiser, ligue a conta do trabalho para ver as duas sem sair e entrar de
          novo. A empresa organiza as contas do domínio dela; a sua conta pessoal continua só sua.
        </p>
      </header>

      {minha.isError && <Aviso tom="erro">{mensagemDoErro(minha.error)}</Aviso>}

      {dados && !entidade && <ContasVinculadas />}
      {dados?.pode_criar && <CriarEmpresa dominio={dados.dominio} />}
      {entidade && !entidade.verificada && admin && <VerificarDominio entidade={entidade} />}
      {entidade && entidade.verificada && !admin && (
        <Cartao titulo={entidade.nome}>
          <p className="text-sm text-conteudo-sutil">
            Esta conta faz parte de <strong className="text-conteudo">{entidade.nome}</strong> ({entidade.dominio}).
            Quem administra a empresa decide os caixas a que você tem acesso.
          </p>
        </Cartao>
      )}
      {entidade && entidade.verificada && admin && (
        <>
          <Resumo entidade={entidade} />
          <Pessoas entidadeId={entidade.id} />
          <CaixasDaEmpresa entidadeId={entidade.id} />
          <ChavesDaApi entidadeId={entidade.id} />
        </>
      )}
    </div>
  );
}

// --- conta pessoal: vínculos ----------------------------------------------

function ContasVinculadas() {
  const cliente = useQueryClient();
  const vinculos = useQuery({ queryKey: ["entidades", "vinculos"], queryFn: () => chamar<VinculoRead[]>("/entidades/vinculos") });
  const [email, setEmail] = useState("");
  const [enviadoPara, setEnviadoPara] = useState<string | null>(null);

  const pedir = useMutation({
    mutationFn: (destino: string) => chamar<void>("/entidades/vinculos", { metodo: "POST", corpo: { email: destino } }),
    onSuccess: (_, destino) => {
      setEnviadoPara(destino);
      setEmail("");
    },
  });
  const entrar = useMutation({
    mutationFn: (id: string) => chamar(`/entidades/vinculos/${id}/entrar`, { metodo: "POST" }),
    // Recarrega do zero: tudo o que estava em cache era da outra conta.
    onSuccess: () => window.location.assign("/painel"),
  });
  const desfazer = useMutation({
    mutationFn: (id: string) => chamar<void>(`/entidades/vinculos/${id}`, { metodo: "DELETE" }),
    onSuccess: () => cliente.invalidateQueries({ queryKey: ["entidades", "vinculos"] }),
  });

  function enviar(e: FormEvent) {
    e.preventDefault();
    if (email.trim()) pedir.mutate(email.trim());
  }

  return (
    <Cartao titulo="Conta da empresa">
      <p className="text-sm text-conteudo-sutil">
        Informe o seu e-mail corporativo inteiro. Mandamos um link para ele; abra-o neste navegador, logado nesta
        conta. A troca vai daqui para a conta da empresa, nunca o contrário: quem administra o e-mail da empresa não
        chega à sua conta pessoal.
      </p>

      {(vinculos.data ?? []).length > 0 && (
        <ul className="mt-4 divide-y divide-borda rounded-lg border border-borda">
          {vinculos.data!.map((v) => (
            <li key={v.id} className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
              <div className="min-w-0">
                <p className="truncate text-sm font-medium text-conteudo">{v.email}</p>
                <p className="text-xs text-conteudo-sutil">
                  {v.empresa ? `${v.empresa} · ` : ""}
                  {v.pode_entrar ? "pronta para usar" : v.motivo}
                </p>
              </div>
              <div className="flex gap-2">
                <Botao tamanho="sm" disabled={!v.pode_entrar} carregando={entrar.isPending && entrar.variables === v.id}
                  onClick={() => entrar.mutate(v.id)}>
                  Entrar
                </Botao>
                <Botao tamanho="sm" variante="discreto" aria-label={`Desfazer o vínculo com ${v.email}`}
                  onClick={() => desfazer.mutate(v.id)}>
                  <IconeLixeira />
                </Botao>
              </div>
            </li>
          ))}
        </ul>
      )}

      <form onSubmit={enviar} className="mt-4 flex flex-wrap items-end gap-3">
        <div className="min-w-64 flex-1">
          <Campo rotulo="E-mail corporativo" type="email" value={email} placeholder="voce@empresa.com.br"
            onChange={(e) => setEmail(e.target.value)} />
        </div>
        <Botao type="submit" carregando={pedir.isPending}>Mandar o link</Botao>
      </form>
      {enviadoPara && (
        <div className="mt-3">
          <Aviso tom="sucesso">
            Link enviado para {enviadoPara}. Abra-o neste navegador, com esta conta aberta. Vale por algumas horas.
          </Aviso>
        </div>
      )}
      {(pedir.isError || entrar.isError) && (
        <div className="mt-3">
          <Aviso tom="erro">{mensagemDoErro(pedir.error ?? entrar.error)}</Aviso>
        </div>
      )}
    </Cartao>
  );
}

// --- criar e verificar ------------------------------------------------------

function CriarEmpresa({ dominio }: { dominio: string }) {
  const cliente = useQueryClient();
  const [nome, setNome] = useState("");
  const criar = useMutation({
    mutationFn: () => chamar<EntidadeRead>("/entidades/", { metodo: "POST", corpo: { nome } }),
    onSuccess: () => cliente.invalidateQueries({ queryKey: MINHA }),
  });
  return (
    <Cartao titulo={`Organizar ${dominio} no Gefi`}>
      <p className="text-sm text-conteudo-sutil">
        Crie a empresa do domínio <strong className="text-conteudo">{dominio}</strong> para aprovar quem entra com
        e-mail dele, dar acesso a caixas em lote e integrar outros sistemas pela API. Para valer, você vai provar
        que o domínio é da empresa publicando um registro no DNS.
      </p>
      <form className="mt-4 flex flex-wrap items-end gap-3" onSubmit={(e) => { e.preventDefault(); criar.mutate(); }}>
        <div className="min-w-64 flex-1">
          <Campo rotulo="Nome da empresa" value={nome} onChange={(e) => setNome(e.target.value)} maxLength={80} />
        </div>
        <Botao type="submit" carregando={criar.isPending} disabled={nome.trim().length < 2}>Criar</Botao>
      </form>
      {criar.isError && <div className="mt-3"><Aviso tom="erro">{mensagemDoErro(criar.error)}</Aviso></div>}
    </Cartao>
  );
}

function Copiavel({ rotulo, valor }: { rotulo: string; valor: string }) {
  const [copiado, setCopiado] = useState(false);
  return (
    <div>
      <p className="text-xs font-medium text-conteudo-sutil">{rotulo}</p>
      <div className="mt-1 flex items-center gap-2">
        <code className="min-w-0 flex-1 truncate rounded-md border border-borda bg-fundo-sutil px-3 py-2 text-sm text-conteudo">
          {valor}
        </code>
        <Botao tamanho="sm" variante="secundario" onClick={() => {
          void navigator.clipboard.writeText(valor).then(() => setCopiado(true));
        }}>
          {copiado ? "Copiado" : "Copiar"}
        </Botao>
      </div>
    </div>
  );
}

function VerificarDominio({ entidade }: { entidade: EntidadeRead }) {
  const cliente = useQueryClient();
  const verificar = useMutation({
    mutationFn: () => chamar<EntidadeRead>(`/entidades/${entidade.id}/verificar`, { metodo: "POST" }),
    onSuccess: () => cliente.invalidateQueries({ queryKey: MINHA }),
  });
  return (
    <Cartao titulo={`Provar que ${entidade.dominio} é de ${entidade.nome}`}>
      <ol className="list-decimal space-y-1 pl-5 text-sm text-conteudo-sutil">
        <li>No painel de DNS do domínio, crie um registro do tipo <strong className="text-conteudo">TXT</strong>.</li>
        <li>Use o nome e o valor abaixo. Mudanças de DNS podem levar alguns minutos para aparecer.</li>
        <li>Volte aqui e clique em verificar.</li>
      </ol>
      <div className="mt-4 space-y-3">
        <Copiavel rotulo="Nome (host)" valor={entidade.registro_dns ?? ""} />
        <Copiavel rotulo="Valor" valor={entidade.valor_dns ?? ""} />
      </div>
      <div className="mt-4 flex items-center gap-3">
        <Botao carregando={verificar.isPending} onClick={() => verificar.mutate()}>Verificar agora</Botao>
      </div>
      {verificar.isError && <div className="mt-3"><Aviso tom="atencao">{mensagemDoErro(verificar.error)}</Aviso></div>}
    </Cartao>
  );
}

// --- administração ---------------------------------------------------------

function Resumo({ entidade }: { entidade: EntidadeRead }) {
  return (
    <div className="grid gap-4 sm:grid-cols-3">
      {[
        ["Domínio", entidade.dominio],
        ["Pessoas ativas", String(entidade.membros_ativos)],
        ["Aguardando aprovação", String(entidade.pendentes)],
      ].map(([rotulo, valor]) => (
        <div key={rotulo} className="rounded-xl border border-borda bg-superficie p-4 shadow-cartao">
          <p className="text-xs font-medium uppercase tracking-wide text-conteudo-sutil">{rotulo}</p>
          <p className="mt-1 truncate text-lg font-semibold text-conteudo">{valor}</p>
        </div>
      ))}
    </div>
  );
}

const SITUACAO: Record<string, string> = {
  pendente: "Aguardando aprovação",
  ativo: "Ativa",
  suspenso: "Suspensa",
  recusado: "Recusada",
};

function Pessoas({ entidadeId }: { entidadeId: string }) {
  const cliente = useQueryClient();
  const chave = ["entidades", entidadeId, "membros"];
  const membros = useQuery({ queryKey: chave, queryFn: () => chamar<MembroDaEntidade[]>(`/entidades/${entidadeId}/membros`) });
  const decidir = useMutation({
    mutationFn: ({ id, corpo }: { id: string; corpo: { papel?: string; situacao?: string } }) =>
      chamar(`/entidades/${entidadeId}/membros/${id}`, { metodo: "PUT", corpo }),
    onSuccess: () => {
      void cliente.invalidateQueries({ queryKey: chave });
      void cliente.invalidateQueries({ queryKey: MINHA });
    },
  });

  return (
    <Cartao titulo="Pessoas">
      <p className="mb-3 text-sm text-conteudo-sutil">
        Toda conta com e-mail confirmado do domínio aparece aqui e só entra no Gefi depois de aprovada. Suspender
        encerra as sessões abertas na hora.
      </p>
      {decidir.isError && <div className="mb-3"><Aviso tom="erro">{mensagemDoErro(decidir.error)}</Aviso></div>}
      <ul className="divide-y divide-borda rounded-lg border border-borda">
        {(membros.data ?? []).map((m) => (
          <li key={m.id} className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
            <div className="min-w-0">
              <p className="truncate text-sm font-medium text-conteudo">
                {m.email} {m.eu && <span className="text-xs font-normal text-conteudo-sutil">(você)</span>}
              </p>
              <p className="text-xs text-conteudo-sutil">
                {SITUACAO[m.situacao] ?? m.situacao} · {m.papel === "administrador" ? "Administra a empresa" : "Membro"}
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              {m.situacao === "pendente" && (
                <>
                  <Botao tamanho="sm" onClick={() => decidir.mutate({ id: m.id, corpo: { situacao: "ativo" } })}>Aprovar</Botao>
                  <Botao tamanho="sm" variante="secundario"
                    onClick={() => decidir.mutate({ id: m.id, corpo: { situacao: "recusado" } })}>Recusar</Botao>
                </>
              )}
              {m.situacao === "ativo" && !m.eu && (
                <>
                  <Botao tamanho="sm" variante="secundario" onClick={() => decidir.mutate({
                    id: m.id, corpo: { papel: m.papel === "administrador" ? "membro" : "administrador" } })}>
                    {m.papel === "administrador" ? "Tirar administração" : "Tornar administrador"}
                  </Botao>
                  <Botao tamanho="sm" variante="discreto"
                    onClick={() => decidir.mutate({ id: m.id, corpo: { situacao: "suspenso" } })}>Suspender</Botao>
                </>
              )}
              {(m.situacao === "suspenso" || m.situacao === "recusado") && (
                <Botao tamanho="sm" variante="secundario"
                  onClick={() => decidir.mutate({ id: m.id, corpo: { situacao: "ativo" } })}>Reativar</Botao>
              )}
            </div>
          </li>
        ))}
      </ul>
    </Cartao>
  );
}

function CaixasDaEmpresa({ entidadeId }: { entidadeId: string }) {
  const cliente = useQueryClient();
  const chave = ["entidades", entidadeId, "caixas"];
  const caixas = useQuery({ queryKey: chave, queryFn: () => chamar<CaixaDaEntidade[]>(`/entidades/${entidadeId}/caixas`) });
  const membros = useQuery({
    queryKey: ["entidades", entidadeId, "membros"],
    queryFn: () => chamar<MembroDaEntidade[]>(`/entidades/${entidadeId}/membros`),
  });
  const contas = useContas();
  const daEmpresa = new Set((caixas.data ?? []).map((c) => c.id));
  const entregaveis = (contas.data ?? []).filter(
    (c) => c.tipo === "caixa" && c.meu_papel === "administrador" && !daEmpresa.has(c.id),
  );
  const [escolhido, setEscolhido] = useState("");
  const anexar = useMutation({
    mutationFn: (contaId: string) =>
      chamar(`/entidades/${entidadeId}/caixas`, { metodo: "POST", corpo: { conta_id: contaId } }),
    onSuccess: () => {
      setEscolhido("");
      void cliente.invalidateQueries({ queryKey: chave });
    },
  });
  const ativos = (membros.data ?? []).filter((m) => m.situacao === "ativo");

  return (
    <Cartao titulo="Caixas da empresa">
      <p className="mb-3 text-sm text-conteudo-sutil">
        Entregue à empresa um caixa que você administra e dê ou tire o acesso de várias pessoas de uma vez.
      </p>
      {anexar.isError && <div className="mb-3"><Aviso tom="erro">{mensagemDoErro(anexar.error)}</Aviso></div>}
      {(caixas.data ?? []).length === 0 ? (
        <Vazio titulo="Nenhum caixa da empresa ainda">Crie um caixa compartilhado e entregue-o aqui.</Vazio>
      ) : (
        <div className="space-y-3">
          {caixas.data!.map((c) => (
            <AcessoDoCaixa key={c.id} entidadeId={entidadeId} caixa={c} ativos={ativos} />
          ))}
        </div>
      )}
      {entregaveis.length > 0 && (
        <div className="mt-4 flex flex-wrap items-end gap-3">
          <label className="flex min-w-64 flex-1 flex-col gap-1.5 text-sm font-medium text-conteudo">
            Entregar um caixa à empresa
            <select value={escolhido} onChange={(e) => setEscolhido(e.target.value)}
              className="h-10 rounded-md border border-borda-forte bg-superficie px-3 text-sm text-conteudo">
              <option value="">Escolha…</option>
              {entregaveis.map((c) => <option key={c.id} value={c.id}>{c.nome}</option>)}
            </select>
          </label>
          <Botao icone={<IconeMais />} disabled={!escolhido} carregando={anexar.isPending}
            onClick={() => anexar.mutate(escolhido)}>
            Entregar
          </Botao>
        </div>
      )}
    </Cartao>
  );
}

function AcessoDoCaixa({ entidadeId, caixa, ativos }: {
  entidadeId: string; caixa: CaixaDaEntidade; ativos: MembroDaEntidade[];
}) {
  const cliente = useQueryClient();
  const atuais = new Set(caixa.pessoas.map((p) => p.usuario.id));
  const [aberto, setAberto] = useState(false);
  const [marcados, setMarcados] = useState<Set<string>>(atuais);
  const [resultado, setResultado] = useState<AcessoResultado | null>(null);
  const salvar = useMutation({
    mutationFn: () => {
      const dar = [...marcados].filter((id) => !atuais.has(id));
      const tirar = [...atuais].filter((id) => !marcados.has(id) && ativos.some((a) => a.usuario.id === id));
      return chamar<AcessoResultado>(`/entidades/${entidadeId}/caixas/${caixa.id}/acesso`, {
        metodo: "PUT", corpo: { dar, tirar, papel: "membro" },
      });
    },
    onSuccess: (r) => {
      setResultado(r);
      void cliente.invalidateQueries({ queryKey: ["entidades", entidadeId, "caixas"] });
    },
  });
  const soltar = useMutation({
    mutationFn: () => chamar<void>(`/entidades/${entidadeId}/caixas/${caixa.id}`, { metodo: "DELETE" }),
    onSuccess: () => cliente.invalidateQueries({ queryKey: ["entidades", entidadeId, "caixas"] }),
  });

  return (
    <div className="rounded-lg border border-borda p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="text-sm font-medium text-conteudo">{caixa.nome}</p>
          <p className="text-xs text-conteudo-sutil">
            {caixa.pessoas.length} {caixa.pessoas.length === 1 ? "pessoa" : "pessoas"} com acesso
          </p>
        </div>
        <div className="flex gap-2">
          <Botao tamanho="sm" variante="secundario" onClick={() => { setAberto(!aberto); setMarcados(atuais); setResultado(null); }}>
            {aberto ? "Fechar" : "Gerenciar acesso"}
          </Botao>
          <Botao tamanho="sm" variante="discreto" onClick={() => soltar.mutate()}>Devolver</Botao>
        </div>
      </div>
      {aberto && (
        <div className="mt-3 border-t border-borda pt-3">
          <div className="mb-2 flex gap-3 text-xs">
            <button type="button" className="text-marca hover:underline"
              onClick={() => setMarcados(new Set([...atuais, ...ativos.map((a) => a.usuario.id)]))}>
              Marcar todos
            </button>
            <button type="button" className="text-marca hover:underline" onClick={() => setMarcados(new Set())}>
              Desmarcar todos
            </button>
          </div>
          <ul className="grid gap-1.5 sm:grid-cols-2">
            {ativos.map((a) => (
              <li key={a.id}>
                <label className="flex items-center gap-2 text-sm text-conteudo">
                  <input type="checkbox" className="size-4 accent-marca" checked={marcados.has(a.usuario.id)}
                    onChange={(e) => {
                      const novo = new Set(marcados);
                      if (e.target.checked) novo.add(a.usuario.id); else novo.delete(a.usuario.id);
                      setMarcados(novo);
                    }} />
                  <span className="truncate">{a.email}</span>
                </label>
              </li>
            ))}
          </ul>
          <div className="mt-3 flex items-center gap-3">
            <Botao tamanho="sm" carregando={salvar.isPending} onClick={() => salvar.mutate()}>Salvar acesso</Botao>
            {resultado && (
              <span className="text-xs text-conteudo-sutil">
                {resultado.adicionados} com acesso novo, {resultado.removidos} sem acesso
                {resultado.recusados.length > 0 && `, ${resultado.recusados.length} não deu: ${resultado.recusados.map((r) => r.motivo).join("; ")}`}
              </span>
            )}
          </div>
          {salvar.isError && <div className="mt-2"><Aviso tom="erro">{mensagemDoErro(salvar.error)}</Aviso></div>}
        </div>
      )}
    </div>
  );
}

function ChavesDaApi({ entidadeId }: { entidadeId: string }) {
  const cliente = useQueryClient();
  const chave = ["entidades", entidadeId, "chaves"];
  const chaves = useQuery({ queryKey: chave, queryFn: () => chamar<ChaveApiRead[]>(`/entidades/${entidadeId}/chaves`) });
  const [nome, setNome] = useState("");
  const [envia, setEnvia] = useState(false);
  const [criada, setCriada] = useState<ChaveApiCriada | null>(null);
  const criar = useMutation({
    mutationFn: () => chamar<ChaveApiCriada>(`/entidades/${entidadeId}/chaves`, {
      metodo: "POST", corpo: { nome, escopos: envia ? ["leitura", "lancamentos"] : ["leitura"] },
    }),
    onSuccess: (c) => {
      setCriada(c);
      setNome("");
      void cliente.invalidateQueries({ queryKey: chave });
    },
  });
  const revogar = useMutation({
    mutationFn: (id: string) => chamar<void>(`/entidades/${entidadeId}/chaves/${id}`, { metodo: "DELETE" }),
    onSuccess: () => cliente.invalidateQueries({ queryKey: chave }),
  });
  const base = `${window.location.origin}/api/v1`;

  return (
    <Cartao titulo="API para empresas">
      <p className="text-sm text-conteudo-sutil">
        Integre o ERP, o cartão corporativo ou o BI. Cada chave só enxerga os caixas da empresa, nunca contas
        pessoais. Ela aparece inteira uma única vez: guarde-a num cofre de senhas.
      </p>

      {criada && (
        <div className="mt-4 space-y-2">
          <Aviso tom="sucesso" titulo={`Chave "${criada.nome}" criada`}>Copie agora: ela não aparece de novo.</Aviso>
          <Copiavel rotulo="Chave" valor={criada.chave} />
        </div>
      )}

      <ul className="mt-4 divide-y divide-borda rounded-lg border border-borda">
        {(chaves.data ?? []).length === 0 && <li className="px-4 py-3 text-sm text-conteudo-sutil">Nenhuma chave ainda.</li>}
        {(chaves.data ?? []).map((c) => (
          <li key={c.id} className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
            <div className="min-w-0">
              <p className="text-sm font-medium text-conteudo">
                {c.nome} <code className="text-xs text-conteudo-sutil">{c.prefixo}…</code>
              </p>
              <p className="text-xs text-conteudo-sutil">
                {c.escopos.includes("lancamentos") ? "Lê e envia lançamentos" : "Só leitura"} ·{" "}
                {c.revogada_em ? "revogada" : c.ultimo_uso_em
                  ? `usada em ${new Date(c.ultimo_uso_em).toLocaleString("pt-BR")}` : "nunca usada"}
              </p>
            </div>
            {!c.revogada_em && (
              <Botao tamanho="sm" variante="discreto" onClick={() => revogar.mutate(c.id)}>Revogar</Botao>
            )}
          </li>
        ))}
      </ul>

      <form className="mt-4 flex flex-wrap items-end gap-3" onSubmit={(e) => { e.preventDefault(); criar.mutate(); }}>
        <div className="min-w-56 flex-1">
          <Campo rotulo="Nome da chave" placeholder="ERP, BI, cartão…" value={nome} maxLength={60}
            onChange={(e) => setNome(e.target.value)} />
        </div>
        <label className="flex h-10 items-center gap-2 text-sm text-conteudo">
          <input type="checkbox" className="size-4" checked={envia} onChange={(e) => setEnvia(e.target.checked)} />
          Pode enviar lançamentos
        </label>
        <Botao type="submit" carregando={criar.isPending} disabled={nome.trim().length < 2}>Criar chave</Botao>
      </form>
      {criar.isError && <div className="mt-3"><Aviso tom="erro">{mensagemDoErro(criar.error)}</Aviso></div>}

      <details className="mt-4 text-sm text-conteudo-sutil">
        <summary className="cursor-pointer font-medium text-conteudo">Como usar</summary>
        <pre className="mt-2 overflow-x-auto rounded-md bg-fundo-sutil p-3 text-xs text-conteudo">{`# Caixas da empresa, com saldo
curl -H "Authorization: Bearer gefi_..." ${base}/caixas

# Lançamentos e resumo de um caixa
curl -H "Authorization: Bearer gefi_..." "${base}/caixas/<id>/lancamentos?desde=2026-12-01"
curl -H "Authorization: Bearer gefi_..." "${base}/caixas/<id>/resumo?desde=2026-12-01"

# Enviar um lançamento (reenviar com a mesma Idempotency-Key não duplica)
curl -X POST -H "Authorization: Bearer gefi_..." -H "Idempotency-Key: erp-123" \\
  -H "Content-Type: application/json" ${base}/caixas/<id>/lancamentos \\
  -d '{"descricao": "Passagem SP", "data": "2026-12-10T12:00:00-03:00", "valor": "850.00", "categoria": "Viagem"}'`}</pre>
      </details>
    </Cartao>
  );
}
