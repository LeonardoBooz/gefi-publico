import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Anexos } from "../anexos/Anexos";
import { ConversaRecolhida } from "../comentarios/Conversa";
import { useState } from "react";

import { chamar } from "../api/cliente";
import type {
  ContaRead,
  DecisaoRead,
  MembroRead,
  ResultadoRead,
  VotoRead,
} from "../api/tipos";
import { mensagemDoErro, useSessao } from "../autenticacao/useSessao";
import { data, moeda } from "../formato";
import { Alerta } from "../ui/Alerta";
import { Botao } from "../ui/Botao";
import { Cartao } from "../ui/Cartao";
import { IconeCheque } from "../ui/Icones";

export function CartaoDecisao({
  conta,
  decisao,
}: {
  conta: ContaRead;
  decisao: DecisaoRead;
}) {
  const { usuario } = useSessao();
  const clienteQuery = useQueryClient();

  const [preferencias, setPreferencias] = useState<string[]>([]);
  const [emEdicao, setEmEdicao] = useState(false);
  const [resultado, setResultado] = useState<ResultadoRead | null>(null);

  const aberta = decisao.situacao === "aberta";

  const votos = useQuery({
    queryKey: ["votos", decisao.id],
    queryFn: () => chamar<VotoRead[]>(`/decisoes/${decisao.id}/votos`),
  });

  // `VotoRead.membro_id` é o id do VÍNCULO com a conta, não do usuário.
  // Para saber se fui eu que votei, é preciso traduzir um no outro.
  const membros = useQuery({
    queryKey: ["membros", conta.id],
    queryFn: () => chamar<MembroRead[]>(`/contas/${conta.id}/membros`),
  });

  const meuVinculo = membros.data?.find((m) => m.membro === usuario?.id);
  const meuVoto = votos.data?.find((v) => v.membro_id === meuVinculo?.id);
  const jaVotei = Boolean(meuVoto);

  const recarregar = () => {
    clienteQuery.invalidateQueries({ queryKey: ["decisoes", conta.id] });
    clienteQuery.invalidateQueries({ queryKey: ["votos", decisao.id] });
    clienteQuery.invalidateQueries({ queryKey: ["contas"] });
  };

  const votar = useMutation({
    mutationFn: () =>
      chamar<VotoRead[]>(`/decisoes/${decisao.id}/votos`, {
        metodo: "POST",
        corpo: { preferencias },
      }),
    onSuccess: () => {
      setPreferencias([]);
      setEmEdicao(false);
      recarregar();
    },
  });

  const apurar = useMutation({
    mutationFn: () =>
      chamar<ResultadoRead>(`/decisoes/${decisao.id}/apurar`, {
        metodo: "POST",
        corpo: {},
      }),
    onSuccess: (dados) => {
      setResultado(dados);
      recarregar();
    },
  });

  function alternar(opcaoId: string) {
    setPreferencias((atual) =>
      atual.includes(opcaoId)
        ? atual.filter((id) => id !== opcaoId)
        : [...atual, opcaoId],
    );
  }

  // `posso_votar` vem do servidor: o direito depende do `quem_vota` da
  // regra da decisão, que o cliente não conhece. Antes a tela oferecia as
  // opções a todo mundo e só o envio respondia "você não tem direito a
  // voto" — convite a fazer o que não dá.
  const tenhoVoto = decisao.posso_votar;

  // Quem já votou vê o próprio voto, não uma lista em branco — era isso que
  // dava a impressão de que o voto não tinha sido registrado. Só volta a ser
  // interativa quando a pessoa pede para alterar.
  const votando = aberta && tenhoVoto && (!jaVotei || emEdicao);
  const minhaOrdem = meuVoto?.preferencias ?? [];
  const vencedora = decisao.opcoes?.find(
    (o) => o.id === decisao.opcao_vencedora_id,
  );

  function posicaoDe(opcaoId: string): number {
    return votando
      ? preferencias.indexOf(opcaoId)
      : minhaOrdem.indexOf(opcaoId);
  }

  return (
    <Cartao>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 className="font-medium text-conteudo">{decisao.titulo}</h2>
          <p className="text-xs text-conteudo-fraco">
            {conta.nome} · até {data(decisao.data_limite)}
            {decisao.valor_em_disputa &&
              ` · ${moeda(decisao.valor_em_disputa)} em disputa`}
          </p>
        </div>
        <span
          className={`shrink-0 rounded-full px-2 py-0.5 text-[0.7rem] ${
            aberta
              ? "bg-realce-fraco text-realce"
              : decisao.situacao === "aprovada"
                ? "bg-sucesso-fraco text-sucesso"
                : "bg-fundo-sutil text-conteudo-sutil"
          }`}
        >
          {decisao.situacao}
        </span>
      </div>

      {decisao.descricao && (
        <p className="mt-2 text-sm text-conteudo-sutil">{decisao.descricao}</p>
      )}

      {/* Contexto da votação: a foto do sofá, o anúncio, o orçamento. */}
      <div className="mt-3">
        <Anexos caminho={`/decisoes/${decisao.id}`} editavel={aberta} />
      </div>

      <div className="mt-3">
        <ConversaRecolhida caminho={`/decisoes/${decisao.id}`} />
      </div>

      {jaVotei && tenhoVoto && !emEdicao && aberta && (
        <p className="mt-3 flex items-center gap-1.5 text-sm text-sucesso">
          <IconeCheque className="size-4" />
          {decisao.voto_anonimo
            ? "Seu voto foi registrado."
            : "Seu voto foi registrado — está marcado abaixo."}
        </p>
      )}

      {votando && (
        <p className="mt-3 text-sm text-conteudo-sutil">
          Clique nas opções na ordem em que você prefere. A primeira é a
          preferida; não precisa classificar todas.
        </p>
      )}

      {aberta && !tenhoVoto && (
        <p className="mt-3 text-sm text-conteudo-sutil">
          Você acompanha esta votação, mas não vota nela: pela regra desta
          decisão, só os administradores votam.
        </p>
      )}

      <ul className="mt-3 flex flex-col gap-2">
        {decisao.opcoes?.map((opcao) => {
          const posicao = posicaoDe(opcao.id);
          const marcada = posicao >= 0;
          const venceu = opcao.id === decisao.opcao_vencedora_id;

          return (
            <li key={opcao.id}>
              <button
                type="button"
                disabled={!votando}
                onClick={() => alternar(opcao.id)}
                className={[
                  "flex w-full items-center gap-3 rounded-lg border px-3 py-2.5 text-left text-sm transition-colors",
                  "disabled:cursor-default",
                  marcada
                    ? "border-realce bg-realce-fraco"
                    : venceu
                      ? "border-sucesso bg-sucesso-fraco"
                      : votando
                        ? "border-borda hover:border-borda-forte"
                        : "border-borda",
                ].join(" ")}
              >
                {/* O número mostra a ORDEM, não só a seleção: votar aqui é
                    ordenar preferências, e sem ele a diferença entre 1ª e
                    3ª escolha ficaria invisível. */}
                <span
                  className={[
                    "grid size-6 shrink-0 place-items-center rounded-full border text-xs font-medium",
                    marcada
                      ? "border-realce bg-realce text-white"
                      : "border-borda-forte text-conteudo-fraco",
                  ].join(" ")}
                >
                  {marcada ? posicao + 1 : ""}
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-conteudo">
                    {opcao.titulo}
                  </span>
                  {/* O destino junto do valor: "R$ 3.200" sozinho não diz
                      o que acontece se esta opção vencer. */}
                  {opcao.projeto_nome ? (
                    <span className="block truncate text-xs text-conteudo-fraco">
                      reserva para {opcao.projeto_nome}
                    </span>
                  ) : opcao.cria_projeto ? (
                    <span className="block truncate text-xs text-conteudo-fraco">
                      se vencer, cria o projeto {opcao.titulo}
                    </span>
                  ) : null}
                </span>
                {opcao.valor && (
                  <span className="numerico shrink-0 text-xs text-conteudo-sutil">
                    {moeda(opcao.valor)}
                  </span>
                )}
                {venceu && (
                  <span className="shrink-0 text-xs text-sucesso">
                    escolhida
                  </span>
                )}
              </button>
            </li>
          );
        })}
      </ul>

      {(votar.isError || apurar.isError) && (
        <div className="mt-3">
          <Alerta tom="erro">
            {mensagemDoErro(votar.error ?? apurar.error)}
          </Alerta>
        </div>
      )}

      {resultado && (
        <div className="mt-3">
          <Alerta
            tom={decisao.situacao === "aprovada" ? "sucesso" : "info"}
            titulo={`Apuração por ${resultado.metodo}`}
          >
            {resultado.observacao} · {resultado.votantes} de{" "}
            {resultado.elegiveis} votaram.
          </Alerta>
        </div>
      )}

      <footer className="mt-4 flex flex-wrap items-center gap-2">
        {votando && (
          <>
            <Botao
              tamanho="sm"
              disabled={preferencias.length === 0}
              carregando={votar.isPending}
              onClick={() => votar.mutate()}
            >
              {preferencias.length === 0
                ? "Escolha pelo menos uma"
                : jaVotei
                  ? `Trocar meu voto (${preferencias.length})`
                  : `Confirmar voto (${preferencias.length})`}
            </Botao>
            {jaVotei && (
              <Botao
                tamanho="sm"
                variante="discreto"
                onClick={() => {
                  setEmEdicao(false);
                  setPreferencias([]);
                }}
              >
                Desistir da troca
              </Botao>
            )}
          </>
        )}

        {aberta && tenhoVoto && jaVotei && !emEdicao && (
          <Botao
            tamanho="sm"
            variante="secundario"
            onClick={() => {
              setEmEdicao(true);
              setPreferencias([]);
            }}
          >
            Alterar meu voto
          </Botao>
        )}

        {aberta && (
          <Botao
            tamanho="sm"
            variante="discreto"
            carregando={apurar.isPending}
            onClick={() => apurar.mutate()}
          >
            Apurar
          </Botao>
        )}

        <span className="text-xs text-conteudo-fraco">
          {votos.data?.length ?? 0}{" "}
          {votos.data?.length === 1 ? "voto" : "votos"}
          {decisao.voto_anonimo && " · votação anônima"}
        </span>

        {vencedora && !aberta && (
          <span className="text-xs text-conteudo-sutil">
            Venceu: {vencedora.titulo}
          </span>
        )}
      </footer>
    </Cartao>
  );
}
