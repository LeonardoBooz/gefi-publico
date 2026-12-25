import { useMutation, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";

import { chamar } from "../api/cliente";
import type { CategoriaRead } from "../api/tipos";
import { mensagemDoErro } from "../autenticacao/useSessao";
import {
  chaveCategorias,
  useCategorias,
} from "../transacoes/SeletorDeCategoria";
import { Alerta } from "../ui/Alerta";
import { Botao } from "../ui/Botao";
import { Cartao } from "../ui/Cartao";
import { Confirmar } from "../ui/Confirmar";
import { IconeMais } from "../ui/Icones";
import { ICONES_CATEGORIA, IconeCategoria } from "../categorias/IconesCategoria";

const LADOS = [
  { valor: "debito", rotulo: "Saídas" },
  { valor: "credito", rotulo: "Entradas" },
  { valor: "ambas", rotulo: "Ambas" },
] as const;

/**
 * As categorias desta conta, ao lado das predefinidas do sistema.
 *
 * As predefinidas aparecem mas não se mexem: alterá-las mudaria em
 * silêncio como todas as outras contas do sistema organizam as finanças
 * delas. Quem quer outro nome cria o seu.
 */
export function CategoriasDaConta({ contaId }: { contaId: string }) {
  const [criando, setCriando] = useState(false);
  const categorias = useCategorias(contaId);

  const proprias = categorias.data?.filter((c) => !c.predefinida) ?? [];
  const doSistema = categorias.data?.filter((c) => c.predefinida) ?? [];

  return (
    <Cartao
      titulo="Categorias"
      acao={
        <Botao
          tamanho="sm"
          variante={criando ? "secundario" : "primario"}
          icone={criando ? undefined : <IconeMais />}
          onClick={() => setCriando((v) => !v)}
        >
          {criando ? "Fechar" : "Nova"}
        </Botao>
      }
    >
      {criando && (
        <div className="mb-4 border-b border-borda pb-4">
          <Nova contaId={contaId} aoConcluir={() => setCriando(false)} />
        </div>
      )}

      {categorias.isError && (
        <Alerta tom="erro">{mensagemDoErro(categorias.error)}</Alerta>
      )}

      {proprias.length > 0 && (
        <section className="mb-4">
          <h3 className="mb-2 text-xs font-medium text-conteudo-sutil">
            Desta conta
          </h3>
          <ul className="flex flex-col gap-2">
            {proprias.map((categoria) => (
              <Propria
                key={categoria.id}
                contaId={contaId}
                categoria={categoria}
              />
            ))}
          </ul>
        </section>
      )}

      <section>
        <h3 className="mb-2 text-xs font-medium text-conteudo-sutil">
          Sugeridas pelo sistema
        </h3>
        <div className="flex flex-wrap gap-1.5">
          {doSistema.map((categoria) => (
            <span
              key={categoria.id}
              title={rotuloDoLado(categoria.aplica_a)}
              className="inline-flex items-center gap-1 rounded-full bg-fundo-sutil px-2.5 py-1 text-xs text-conteudo-sutil"
            >
              <IconeCategoria icone={categoria.icone} width="1.15em" height="1.15em" />
              {categoria.nome}
            </span>
          ))}
        </div>
        <p className="mt-2 text-xs text-conteudo-fraco">
          Servem a todas as contas e não podem ser alteradas. Para um nome
          diferente, crie uma categoria desta conta.
        </p>
      </section>
    </Cartao>
  );
}

function rotuloDoLado(aplica_a: string): string {
  return LADOS.find((l) => l.valor === aplica_a)?.rotulo ?? aplica_a;
}

function Propria({
  contaId,
  categoria,
}: {
  contaId: string;
  categoria: CategoriaRead;
}) {
  const [editando, setEditando] = useState(false);
  const [nome, setNome] = useState(categoria.nome);
  const [lado, setLado] = useState(categoria.aplica_a);
  const [icone, setIcone] = useState(categoria.icone);
  const [confirmandoRemocao, setConfirmandoRemocao] = useState(false);
  const clienteQuery = useQueryClient();

  const recarregar = () => {
    clienteQuery.invalidateQueries({ queryKey: chaveCategorias(contaId) });
    // O nome aparece nas linhas de lançamento.
    clienteQuery.invalidateQueries({ queryKey: ["transacoes"] });
  };

  const salvar = useMutation({
    mutationFn: () =>
      chamar<CategoriaRead>(`/categorias/${categoria.id}`, {
        metodo: "PUT",
        corpo: { nome, aplica_a: lado, icone },
      }),
    onSuccess: () => {
      setEditando(false);
      recarregar();
    },
  });

  const remover = useMutation({
    mutationFn: () =>
      chamar<void>(`/categorias/${categoria.id}`, { metodo: "DELETE" }),
    onSuccess: () => {
      setConfirmandoRemocao(false);
      recarregar();
    },
  });

  return (
    <li className="rounded-lg border border-borda p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="flex min-w-0 items-center gap-2 text-sm text-conteudo">
          <IconeCategoria icone={categoria.icone} className="shrink-0 text-marca" />
          {categoria.nome}
          <span className="ml-2 text-xs text-conteudo-fraco">
            {rotuloDoLado(categoria.aplica_a)}
          </span>
        </span>
        <Botao
          tamanho="sm"
          variante="discreto"
          onClick={() => setEditando((v) => !v)}
        >
          {editando ? "Fechar" : "Editar"}
        </Botao>
      </div>

      {editando && (
        <div className="mt-3 flex flex-col gap-3 border-t border-borda pt-3">
          {salvar.isError && (
            <Alerta tom="erro">{mensagemDoErro(salvar.error)}</Alerta>
          )}
          {remover.isError && (
            <Alerta tom="erro">{mensagemDoErro(remover.error)}</Alerta>
          )}

          <input
            value={nome}
            maxLength={40}
            onChange={(e) => setNome(e.target.value)}
            className="h-9 rounded-md border border-borda-forte bg-superficie px-3 text-sm text-conteudo"
          />

          <SeletorDeLado valor={lado} aoMudar={setLado} />
          <SeletorDeIcone valor={icone} aoMudar={setIcone} />

          <div className="flex flex-wrap items-center gap-2">
            <Botao
              tamanho="sm"
              carregando={salvar.isPending}
              disabled={
                nome.trim().length < 2 ||
                (nome === categoria.nome && lado === categoria.aplica_a && icone === categoria.icone)
              }
              onClick={() => salvar.mutate()}
            >
              Salvar
            </Botao>
            <Botao
              tamanho="sm"
              variante="discreto"
              className="ml-auto text-perigo"
              onClick={() => setConfirmandoRemocao(true)}
            >
              Remover
            </Botao>
          </div>
        </div>
      )}

      <Confirmar
        aberto={confirmandoRemocao}
        titulo={`Remover “${categoria.nome}”?`}
        confirmar="Remover"
        destrutivo
        carregando={remover.isPending}
        aoConfirmar={() => remover.mutate()}
        aoCancelar={() => {
          setConfirmandoRemocao(false);
          remover.reset();
        }}
      >
        <p>
          Se houver lançamentos usando esta categoria, a remoção é recusada —
          apagá-la mudaria o relatório de meses já fechados. Reclassifique-os
          antes.
        </p>
      </Confirmar>
    </li>
  );
}

function Nova({
  contaId,
  aoConcluir,
}: {
  contaId: string;
  aoConcluir: () => void;
}) {
  const [nome, setNome] = useState("");
  const [lado, setLado] = useState<string>("debito");
  const [icone, setIcone] = useState("etiqueta");
  const clienteQuery = useQueryClient();

  const criar = useMutation({
    mutationFn: () =>
      chamar<CategoriaRead>(`/contas/${contaId}/categorias`, {
        metodo: "POST",
        corpo: { nome: nome.trim(), aplica_a: lado, icone },
      }),
    onSuccess: () => {
      clienteQuery.invalidateQueries({ queryKey: chaveCategorias(contaId) });
      aoConcluir();
    },
  });

  function enviar(evento: FormEvent) {
    evento.preventDefault();
    criar.mutate();
  }

  return (
    <form onSubmit={enviar} className="flex flex-col gap-3">
      {criar.isError && (
        <Alerta tom="erro">{mensagemDoErro(criar.error)}</Alerta>
      )}

      <input
        value={nome}
        autoFocus
        maxLength={40}
        placeholder="Nome da categoria"
        onChange={(e) => setNome(e.target.value)}
        className="h-10 rounded-md border border-borda-forte bg-superficie px-3 text-sm text-conteudo placeholder:text-conteudo-fraco"
      />

      <SeletorDeLado valor={lado} aoMudar={setLado} />
      <SeletorDeIcone valor={icone} aoMudar={setIcone} />

      <div className="flex gap-2">
        <Botao
          type="submit"
          tamanho="sm"
          carregando={criar.isPending}
          disabled={nome.trim().length < 2}
        >
          Criar
        </Botao>
        <Botao tamanho="sm" variante="discreto" onClick={aoConcluir}>
          Cancelar
        </Botao>
      </div>
    </form>
  );
}

/** A que lado do extrato a categoria serve. */
function SeletorDeLado({
  valor,
  aoMudar,
}: {
  valor: string;
  aoMudar: (v: string) => void;
}) {
  return (
    <div className="flex flex-col gap-1.5">
      <span className="text-xs font-medium text-conteudo">Serve a</span>
      <div role="radiogroup" aria-label="Serve a" className="grid grid-cols-3 gap-2">
        {LADOS.map((opcao) => (
          <button
            key={opcao.valor}
            type="button"
            role="radio"
            aria-checked={valor === opcao.valor}
            onClick={() => aoMudar(opcao.valor)}
            className={[
              "h-9 rounded-md border text-xs font-medium transition-colors",
              valor === opcao.valor
                ? "border-marca bg-marca-fraca text-marca"
                : "border-borda text-conteudo-sutil hover:border-borda-forte",
            ].join(" ")}
          >
            {opcao.rotulo}
          </button>
        ))}
      </div>
    </div>
  );
}

/** Um dos ícones desenhados; anima ao ser escolhido. */
function SeletorDeIcone({ valor, aoMudar }: { valor: string; aoMudar: (v: string) => void }) {
  const [animado, setAnimado] = useState<string | null>(null);
  return (
    <div className="flex flex-col gap-1.5">
      <span className="text-xs font-medium text-conteudo">Ícone</span>
      <div role="radiogroup" aria-label="Ícone" className="grid grid-cols-7 gap-1.5 sm:grid-cols-12">
        {ICONES_CATEGORIA.map((nome) => (
          <button
            key={nome}
            type="button"
            role="radio"
            aria-checked={valor === nome}
            aria-label={nome}
            title={nome}
            onClick={() => {
              aoMudar(nome);
              setAnimado(nome);
            }}
            className={[
              "flex h-9 items-center justify-center rounded-md border transition-colors",
              valor === nome
                ? "border-marca bg-marca-fraca text-marca"
                : "border-borda text-conteudo-sutil hover:border-borda-forte",
            ].join(" ")}
          >
            <IconeCategoria
              icone={nome}
              animar={animado === nome}
              onAnimationEnd={() => setAnimado(null)}
            />
          </button>
        ))}
      </div>
    </div>
  );
}
