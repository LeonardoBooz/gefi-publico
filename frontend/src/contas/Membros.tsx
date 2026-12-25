import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { SeloApoio } from "../apoio/Selo";
import { useEffect, useState } from "react";

import { chamar } from "../api/cliente";
import type { ContaRead, ConviteRead, MembroRead, UsuarioPublico } from "../api/tipos";
import { mensagemDoErro, useSessao } from "../autenticacao/useSessao";
import { Alerta } from "../ui/Alerta";
import { Avatar } from "../ui/Avatar";
import { Botao } from "../ui/Botao";
import { Campo } from "../ui/Campo";
import { Cartao } from "../ui/Cartao";
import { Confirmar } from "../ui/Confirmar";
import { IconeMais } from "../ui/Icones";
import { PAPEIS, type Papel, rotuloDoPapel } from "./papeis";


export function Membros({
  contaId,
  souAdministrador,
}: {
  contaId: string;
  souAdministrador: boolean;
}) {
  const [adicionando, setAdicionando] = useState(false);

  // Uma consulta só. Antes eram duas: esta e a lista de TODOS os usuários
  // do sistema, para cruzar os ids com os nomes. A identidade agora vem
  // embutida no vínculo, e aquela lista deixou de existir.
  const membros = useQuery({
    queryKey: ["membros", contaId],
    queryFn: () => chamar<MembroRead[]>(`/contas/${contaId}/membros`),
  });

  return (
    <Cartao
      titulo="Membros"
      acao={
        souAdministrador && (
          <Botao
            tamanho="sm"
            variante={adicionando ? "secundario" : "primario"}
            icone={adicionando ? undefined : <IconeMais />}
            onClick={() => setAdicionando((v) => !v)}
          >
            {adicionando ? "Fechar" : "Convidar"}
          </Botao>
        )
      }
    >
      {adicionando && (
        <div className="mb-4 border-b border-borda pb-4">
          <Convidar
            contaId={contaId}
            jaMembros={new Set(membros.data?.map((m) => m.membro) ?? [])}
            aoConcluir={() => setAdicionando(false)}
          />
        </div>
      )}

      <ul className="flex flex-col gap-3">
        {membros.data?.map((membro) => (
          <Vinculo
            key={membro.id}
            contaId={contaId}
            membro={membro}
            podeGerir={souAdministrador}
          />
        ))}
      </ul>
    </Cartao>
  );
}

function Vinculo({
  contaId,
  membro,
  podeGerir,
}: {
  contaId: string;
  membro: MembroRead;
  podeGerir: boolean;
}) {
  const { usuario } = useSessao();
  const clienteQuery = useQueryClient();
  const [aberto, setAberto] = useState(false);
  const [confirmandoSaida, setConfirmandoSaida] = useState(false);

  const alterar = useMutation({
    mutationFn: (papel: Papel) =>
      chamar<MembroRead>(`/contas/${contaId}/membros/${membro.id}`, {
        metodo: "PUT",
        corpo: { papel },
      }),
    onSuccess: () => {
      clienteQuery.invalidateQueries({ queryKey: ["membros", contaId] });
    },
  });

  const remover = useMutation({
    mutationFn: () =>
      chamar<void>(`/contas/${contaId}/membros/${membro.id}`, {
        metodo: "DELETE",
      }),
    onSuccess: () => {
      setConfirmandoSaida(false);
      clienteQuery.invalidateQueries({ queryKey: ["membros", contaId] });
      // Se quem saiu fui eu, a conta some da minha lista.
      clienteQuery.invalidateQueries({ queryKey: ["contas"] });
    },
  });

  const pessoa = membro.usuario;
  const souEu = pessoa.id === usuario?.id;
  const nomeExibido = `${pessoa.nome} ${pessoa.ultimo_nome ?? ""}`.trim();
  const pendente = !membro.email_confirmado;

  // Sair é direito de qualquer um; tirar outra pessoa é administração.
  const podeAbrirPainel = podeGerir || souEu;

  return (
    <li className="rounded-lg border border-borda p-3">
      <div className="flex items-start justify-between gap-3">
        <div className="flex min-w-0 items-center gap-2.5">
          <Avatar
            nome={pessoa.nome}
            sobrenome={pessoa.ultimo_nome}
            semente={pessoa.id}
            foto={pessoa.foto_url}
          />
          <div className="min-w-0">
            <p className="flex items-center gap-1.5 truncate text-sm font-medium text-conteudo">
              {nomeExibido}
              <SeloApoio nivel={pessoa.apoio_selo} />
              {souEu && (
                <span className="ml-1.5 text-xs text-conteudo-fraco">(você)</span>
              )}
            </p>
            {/* Apelido e não e-mail: identifica igual aqui dentro, e não é
                endereço de contato de ninguém. */}
            <p className="truncate text-xs text-conteudo-fraco">
              @{pessoa.apelido}
            </p>
          </div>
        </div>

        {podeAbrirPainel && (
          <Botao
            tamanho="sm"
            variante="discreto"
            onClick={() => setAberto((v) => !v)}
          >
            {aberto ? "Fechar" : podeGerir ? "Papéis" : "Opções"}
          </Botao>
        )}
      </div>

      <div className="mt-2 flex flex-wrap gap-1">
        {pendente && (
          <span className="rounded-full bg-alerta-fraco px-2 py-0.5 text-[0.7rem] font-medium text-alerta">
            Aguardando confirmação do e-mail
          </span>
        )}
        <span
          className={[
            "rounded-full px-2 py-0.5 text-[0.7rem]",
            membro.papel === "membro"
              ? "bg-fundo-sutil text-conteudo-sutil"
              : "bg-marca-fraca font-medium text-marca",
          ].join(" ")}
        >
          {rotuloDoPapel(membro.papel)}
        </span>
      </div>

      {pendente && (
        <p className="mt-2 text-xs text-conteudo-fraco">
          Enquanto não confirmar, não consegue entrar nem ver esta conta.
        </p>
      )}

      {alterar.isError && (
        <div className="mt-2">
          <Alerta tom="erro">{mensagemDoErro(alterar.error)}</Alerta>
        </div>
      )}

      {aberto && (
        <div className="mt-3 flex flex-col gap-2 border-t border-borda pt-3">
          {/* Um papel por pessoa: botão de rádio, não caixas que se combinam.
              As quatro marcas antigas davam 16 combinações por pessoa. */}
          {podeGerir &&
            PAPEIS.map(({ valor, rotulo, ajuda }) => (
              <label key={valor} className="flex items-start gap-2.5 text-sm">
                <input
                  type="radio"
                  name={`papel-${membro.id}`}
                  checked={membro.papel === valor}
                  disabled={alterar.isPending}
                  onChange={() => alterar.mutate(valor)}
                  className="mt-0.5 size-4 shrink-0 accent-[var(--gefi-marca)]"
                />
                <span className="min-w-0">
                  <span className="block text-conteudo">{rotulo}</span>
                  <span className="block text-xs text-conteudo-fraco">
                    {ajuda}
                  </span>
                </span>
              </label>
            ))}

          {podeGerir && <InicioDaContribuicao contaId={contaId} membro={membro} />}

          {/* Separado por uma borda: trocar o papel e tirar alguém do
              caixa não são a mesma classe de ação. */}
          <div className={podeGerir ? "mt-1 border-t border-borda pt-3" : ""}>
            <Botao
              tamanho="sm"
              variante="discreto"
              className="text-perigo"
              onClick={() => setConfirmandoSaida(true)}
            >
              {souEu ? "Sair da conta" : "Remover da conta"}
            </Botao>
          </div>
        </div>
      )}

      <Confirmar
        aberto={confirmandoSaida}
        titulo={souEu ? "Sair desta conta?" : `Remover ${nomeExibido}?`}
        confirmar={souEu ? "Sair" : "Remover"}
        destrutivo
        carregando={remover.isPending}
        aoConfirmar={() => remover.mutate()}
        aoCancelar={() => {
          setConfirmandoSaida(false);
          remover.reset();
        }}
      >
        <p>
          {souEu
            ? "Você perde o acesso a esta conta, aos lançamentos e às decisões dela."
            : `${nomeExibido} perde o acesso a esta conta, aos lançamentos e às decisões dela.`}
        </p>
        <p className="mt-2">
          Os lançamentos já registrados <strong>ficam</strong> — o dinheiro se
          moveu de verdade, e o saldo não muda por causa disto.
        </p>
        {remover.isError && (
          <div className="mt-3">
            <Alerta tom="erro">{mensagemDoErro(remover.error)}</Alerta>
          </div>
        )}
      </Confirmar>
    </li>
  );
}

/**
 * Procurar quem convidar, por parte do nome ou do apelido.
 *
 * A busca devolve no máximo 5 pessoas, nunca o e-mail, e não mostra quem
 * desligou "Aparecer na busca" no perfil — a lista de todos os usuários
 * continua sem existir. E-mail só acha pelo endereço completo.
 *
 * Convidar, e não adicionar: a partir do aceite as duas pessoas veem os
 * lançamentos uma da outra, e isso não é decisão de um lado só.
 */
function Convidar({
  contaId,
  jaMembros,
  aoConcluir,
}: {
  contaId: string;
  jaMembros: Set<string>;
  aoConcluir: () => void;
}) {
  const [termo, setTermo] = useState("");
  const [procurado, setProcurado] = useState("");
  const [convidados, setConvidados] = useState<Set<string>>(new Set());
  const [papel, setPapel] = useState<Papel>("membro");
  const conta = useConta(contaId);
  const cobra = conta.data?.contribuicao_valor != null;
  // Sugestão do desenho: começar a dever no mês seguinte.
  const [contribuiDesde, setContribuiDesde] = useState(mesSeguinte);
  const clienteQuery = useQueryClient();

  // Espera a pessoa parar de digitar: cada tecla seria uma requisição, e a
  // busca é limitada por hora.
  useEffect(() => {
    const espera = setTimeout(() => setProcurado(termo.trim()), 350);
    return () => clearTimeout(espera);
  }, [termo]);

  const pronto = procurado.replace(/^@/, "").length >= 3;
  const achados = useQuery({
    queryKey: ["usuario-procura", procurado],
    queryFn: () =>
      chamar<UsuarioPublico[]>(
        `/usuarios/procurar?termo=${encodeURIComponent(procurado)}`,
      ),
    enabled: pronto,
    retry: false,
    staleTime: 60_000,
  });

  const convidar = useMutation({
    mutationFn: (usuarioId: string) =>
      chamar<ConviteRead>(`/contas/${contaId}/convites`, {
        metodo: "POST",
        corpo: {
          convidado: usuarioId,
          papel,
          ...(cobra ? { contribui_desde: `${contribuiDesde}-01` } : {}),
        },
      }),
    onSuccess: (_convite, usuarioId) => {
      clienteQuery.invalidateQueries({ queryKey: ["convites", contaId] });
      setConvidados((atual) => new Set(atual).add(usuarioId));
    },
  });

  const pessoas = pronto ? (achados.data ?? []) : [];

  return (
    <div className="flex flex-col gap-3">
      <input
        value={termo}
        autoFocus
        type="search"
        placeholder="Nome, @apelido ou e-mail completo"
        aria-label="Procurar pessoa para convidar"
        onChange={(e) => setTermo(e.target.value)}
        className="h-10 min-w-0 rounded-md border border-borda-forte bg-superficie px-3 text-sm text-conteudo placeholder:text-conteudo-fraco"
      />

      <p className="text-xs text-conteudo-fraco">
        Digite pelo menos 3 letras. Quem desligou a busca no perfil só aparece
        pelo apelido exato ou pelo e-mail completo.
      </p>

      <label className="flex flex-col gap-1.5">
        <span className="text-sm font-medium text-conteudo">Entra como</span>
        <select
          value={papel}
          onChange={(e) => setPapel(e.target.value as Papel)}
          className="h-10 rounded-md border border-borda-forte bg-superficie px-3 text-sm text-conteudo"
        >
          {PAPEIS.map((p) => (
            <option key={p.valor} value={p.valor}>
              {p.rotulo} — {p.ajuda.toLowerCase()}
            </option>
          ))}
        </select>
      </label>

      {cobra && (
        <Campo
          rotulo="Começa a contribuir em"
          type="month"
          required
          value={contribuiDesde}
          onChange={(e) => setContribuiDesde(e.target.value)}
          ajuda="Os meses antes deste não são cobrados da pessoa."
        />
      )}

      {convidar.isError && (
        <Alerta tom="erro">{mensagemDoErro(convidar.error)}</Alerta>
      )}
      {achados.isError && (
        <Alerta tom="erro">{mensagemDoErro(achados.error)}</Alerta>
      )}

      {pronto && achados.isSuccess && pessoas.length === 0 && (
        <Alerta tom="atencao">
          Ninguém encontrado. Confira a grafia, ou peça o apelido à pessoa.
        </Alerta>
      )}

      {pessoas.length > 0 && (
        <ul className="flex flex-col gap-2" aria-busy={achados.isFetching}>
          {pessoas.map((pessoa) => {
            const jaEsta = jaMembros.has(pessoa.id);
            const convidado = convidados.has(pessoa.id);
            return (
              <li
                key={pessoa.id}
                className="flex items-center justify-between gap-3 rounded-md border border-borda p-3"
              >
                <span className="flex min-w-0 items-center gap-2.5">
                  <Avatar
                    nome={pessoa.nome}
                    sobrenome={pessoa.ultimo_nome}
                    semente={pessoa.id}
                    foto={pessoa.foto_url}
                  />
                  <span className="min-w-0">
                    <span className="block truncate text-sm text-conteudo">
                      {pessoa.nome} {pessoa.ultimo_nome ?? ""}
                    </span>
                    <span className="block truncate text-xs text-conteudo-fraco">
                      @{pessoa.apelido}
                    </span>
                  </span>
                </span>

                {jaEsta ? (
                  <span className="shrink-0 text-xs text-conteudo-fraco">
                    Já é membro
                  </span>
                ) : (
                  <Botao
                    tamanho="sm"
                    variante={convidado ? "secundario" : "primario"}
                    carregando={convidar.isPending && convidar.variables === pessoa.id}
                    disabled={convidado}
                    onClick={() => convidar.mutate(pessoa.id)}
                  >
                    {convidado ? "Convidado" : "Convidar"}
                  </Botao>
                )}
              </li>
            );
          })}
        </ul>
      )}

      {convidados.size > 0 && (
        <>
          <Alerta tom="sucesso" titulo="Convite enviado">
            A pessoa entra na conta quando aceitar. Até lá ela não vê nada
            daqui.
          </Alerta>
          {/* O painel fica aberto de propósito: convidar duas pessoas
              seguidas é comum, e fechar sozinho obrigaria a reabrir. */}
          <div>
            <Botao tamanho="sm" variante="secundario" onClick={aoConcluir}>
              Concluir
            </Botao>
          </div>
        </>
      )}
    </div>
  );
}

/** "AAAA-MM" do mês que vem, para o <input type="month">. */
function mesSeguinte(): string {
  const hoje = new Date();
  const proximo = new Date(hoje.getFullYear(), hoje.getMonth() + 1, 1);
  return `${proximo.getFullYear()}-${String(proximo.getMonth() + 1).padStart(2, "0")}`;
}

function useConta(contaId: string) {
  // Mesma chave da tela do caixa: vem do cache, sem outra requisição.
  return useQuery({
    queryKey: ["conta", contaId],
    queryFn: () => chamar<ContaRead>(`/contas/${contaId}`),
  });
}

/** Ajustar o primeiro mês de contribuição de alguém (administrador). */
function InicioDaContribuicao({ contaId, membro }: { contaId: string; membro: MembroRead }) {
  const conta = useConta(contaId);
  const clienteQuery = useQueryClient();
  const atual = (membro.contribui_desde ?? conta.data?.contribuicao_inicio ?? "").slice(0, 7);
  const [mes, setMes] = useState(atual);

  const salvar = useMutation({
    mutationFn: () =>
      chamar<MembroRead>(`/contas/${contaId}/membros/${membro.id}`, {
        metodo: "PUT",
        corpo: { contribui_desde: `${mes}-01` },
      }),
    onSuccess: () => {
      clienteQuery.invalidateQueries({ queryKey: ["membros", contaId] });
      clienteQuery.invalidateQueries({ queryKey: ["contribuicoes", contaId] });
    },
  });

  if (conta.data?.contribuicao_valor == null) return null;

  return (
    <div className="mt-1 flex flex-col gap-2 border-t border-borda pt-3">
      {salvar.isError && <Alerta tom="erro">{mensagemDoErro(salvar.error)}</Alerta>}
      <div className="flex items-end gap-2">
        <div className="flex-1">
          <Campo
            rotulo="Contribui desde"
            type="month"
            value={mes}
            onChange={(e) => setMes(e.target.value)}
          />
        </div>
        <Botao
          tamanho="sm"
          variante="secundario"
          disabled={!mes || mes === atual}
          carregando={salvar.isPending}
          onClick={() => salvar.mutate()}
        >
          Salvar
        </Botao>
      </div>
      <p className="text-xs text-conteudo-fraco">
        Meses anteriores que ainda não têm pagamento deixam de ser cobrados.
      </p>
    </div>
  );
}
