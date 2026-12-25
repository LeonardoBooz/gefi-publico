import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";

import { chamar } from "../api/cliente";
import type { SessaoRead, UsuarioRead } from "../api/tipos";
import { mensagemDoErro, useSair } from "../autenticacao/useSessao";
import { dataHora, desde } from "../formato";
import { Alerta } from "../ui/Alerta";
import { Botao } from "../ui/Botao";
import { Campo } from "../ui/Campo";
import { Cartao } from "../ui/Cartao";
import { Confirmar } from "../ui/Confirmar";
import { descreverDispositivo } from "./dispositivo";

const CHAVE_SESSOES = ["sessoes"] as const;

/**
 * Troca de senha.
 *
 * A senha atual é exigida pelo servidor e o campo existe aqui por isso —
 * não é formalidade de formulário. Sem ela, um computador destravado ou um
 * XSS viram tomada permanente da conta: o atacante define a senha nova sem
 * nunca ter sabido a antiga, e a senha sobrevive à revogação da sessão.
 */
export function Senha({ usuario }: { usuario: UsuarioRead }) {
  const [atual, setAtual] = useState("");
  const [nova, setNova] = useState("");
  const [repetida, setRepetida] = useState("");
  const [trocada, setTrocada] = useState(false);
  const clienteQuery = useQueryClient();

  const trocar = useMutation({
    mutationFn: () =>
      chamar<void>("/auth/senha/alterar", {
        metodo: "POST",
        corpo: { senha_atual: atual, nova_senha: nova },
      }),
    onSuccess: () => {
      setAtual("");
      setNova("");
      setRepetida("");
      setTrocada(true);
      // Os outros dispositivos caíram e esta sessão foi rotacionada: a
      // lista na tela ficou desatualizada no mesmo instante.
      clienteQuery.invalidateQueries({ queryKey: CHAVE_SESSOES });
    },
  });

  // Conta que só entra pelo Google não tem senha local para trocar.
  // Definir a primeira por aqui seria escalada de privilégio, e o servidor
  // recusa — dizer isso antes evita o formulário que só falha no envio.
  if (!usuario.tem_senha) {
    return (
      <Cartao titulo="Senha">
        <Alerta tom="info">
          Sua conta entra pelo Google e não tem senha própria. Para criar
          uma, use “Esqueci minha senha” na tela de entrada — o caminho
          passa pelo seu e-mail de propósito.
        </Alerta>
      </Cartao>
    );
  }

  const conferem = nova.length > 0 && nova === repetida;
  const podeEnviar = atual.length > 0 && nova.length >= 8 && conferem;

  function enviar(evento: FormEvent) {
    evento.preventDefault();
    setTrocada(false);
    trocar.mutate();
  }

  return (
    <Cartao titulo="Senha">
      <form onSubmit={enviar} className="flex flex-col gap-4">
        {trocar.isError && (
          <Alerta tom="erro">{mensagemDoErro(trocar.error)}</Alerta>
        )}
        {trocada && (
          <Alerta tom="sucesso" titulo="Senha alterada">
            Os outros dispositivos foram desconectados. Este continua
            aberto.
          </Alerta>
        )}

        <Campo
          rotulo="Senha atual"
          type="password"
          autoComplete="current-password"
          value={atual}
          onChange={(e) => setAtual(e.target.value)}
        />

        <div className="grid gap-4 sm:grid-cols-2">
          <Campo
            rotulo="Nova senha"
            type="password"
            autoComplete="new-password"
            minLength={8}
            ajuda="Pelo menos 8 caracteres."
            value={nova}
            onChange={(e) => setNova(e.target.value)}
          />
          <Campo
            rotulo="Repita a nova senha"
            type="password"
            autoComplete="new-password"
            erro={
              repetida.length > 0 && !conferem ? "As senhas não conferem" : undefined
            }
            value={repetida}
            onChange={(e) => setRepetida(e.target.value)}
          />
        </div>

        <p className="text-xs text-conteudo-fraco">
          Trocar a senha derruba todos os outros dispositivos conectados.
        </p>

        <div>
          <Botao type="submit" carregando={trocar.isPending} disabled={!podeEnviar}>
            Alterar senha
          </Botao>
        </div>
      </form>
    </Cartao>
  );
}

/**
 * Os dispositivos com sessão aberta.
 *
 * Serve para o dono responder "isto fui eu?" e cortar o que não
 * reconhecer — sem precisar trocar a senha para derrubar tudo.
 */
export function Sessoes() {
  const [encerrandoOutras, setEncerrandoOutras] = useState(false);
  const clienteQuery = useQueryClient();
  const sair = useSair();

  const sessoes = useQuery({
    queryKey: CHAVE_SESSOES,
    queryFn: () => chamar<SessaoRead[]>("/auth/sessoes"),
  });

  const recarregar = () =>
    clienteQuery.invalidateQueries({ queryKey: CHAVE_SESSOES });

  const encerrar = useMutation({
    mutationFn: (sessao: SessaoRead) =>
      chamar<void>(`/auth/sessoes/${sessao.id}`, { metodo: "DELETE" }),
    onSuccess: (_resultado, sessao) => {
      // Encerrar a própria sessão equivale a sair: o servidor já apagou os
      // cookies, então insistir na tela daria 401 na próxima chamada.
      if (sessao.atual) sair.mutate();
      else recarregar();
    },
  });

  const outras = useMutation({
    mutationFn: () =>
      chamar<{ encerradas: number }>("/auth/sessoes/encerrar-outras", {
        metodo: "POST",
      }),
    onSuccess: () => {
      setEncerrandoOutras(false);
      recarregar();
    },
  });

  const lista = sessoes.data ?? [];
  const quantasOutras = lista.filter((s) => !s.atual).length;

  return (
    <Cartao
      titulo="Dispositivos conectados"
      acao={
        quantasOutras > 0 && (
          <Botao
            tamanho="sm"
            variante="secundario"
            onClick={() => setEncerrandoOutras(true)}
          >
            Encerrar as outras
          </Botao>
        )
      }
    >
      {sessoes.isPending && (
        <p className="text-sm text-conteudo-sutil">Carregando…</p>
      )}
      {sessoes.isError && (
        <Alerta tom="erro">{mensagemDoErro(sessoes.error)}</Alerta>
      )}
      {encerrar.isError && (
        <div className="mb-3">
          <Alerta tom="erro">{mensagemDoErro(encerrar.error)}</Alerta>
        </div>
      )}

      <ul className="flex flex-col gap-3">
        {lista.map((sessao) => (
          <li
            key={sessao.id}
            className={[
              "flex flex-wrap items-start justify-between gap-3 rounded-lg border p-3",
              sessao.atual ? "border-marca/50 bg-marca-fraca/30" : "border-borda",
            ].join(" ")}
          >
            <div className="min-w-0">
              <p className="text-sm font-medium text-conteudo">
                {descreverDispositivo(sessao.user_agent)}
                {sessao.atual && (
                  <span className="ml-1.5 text-xs font-normal text-marca">
                    (este dispositivo)
                  </span>
                )}
              </p>
              <p className="mt-0.5 text-xs text-conteudo-fraco">
                {sessao.ip ?? "IP desconhecido"} · último acesso{" "}
                {desde(sessao.ultimo_acesso_em)}
              </p>
              <p className="text-xs text-conteudo-fraco">
                Aberta em {dataHora(sessao.criada_em)} · expira{" "}
                {desde(sessao.expira_em)}
              </p>
            </div>

            <Botao
              tamanho="sm"
              variante="discreto"
              className="text-perigo"
              carregando={
                encerrar.isPending && encerrar.variables?.id === sessao.id
              }
              onClick={() => encerrar.mutate(sessao)}
            >
              {sessao.atual ? "Sair daqui" : "Encerrar"}
            </Botao>
          </li>
        ))}
      </ul>

      {/* O dado é indício, não prova, e a tela precisa dizer isso: navegador
          e IP vêm do cliente. Servem para reconhecer, não para acusar. */}
      <p className="mt-3 text-xs text-conteudo-fraco">
        O navegador e o IP são informados por quem se conecta e podem não
        ser exatos. Na dúvida, encerre a sessão e troque a senha.
      </p>

      <Confirmar
        aberto={encerrandoOutras}
        titulo="Encerrar os outros dispositivos?"
        confirmar={`Encerrar ${quantasOutras}`}
        destrutivo
        carregando={outras.isPending}
        aoConfirmar={() => outras.mutate()}
        aoCancelar={() => {
          setEncerrandoOutras(false);
          outras.reset();
        }}
      >
        <p>
          {quantasOutras === 1
            ? "A outra sessão será desconectada."
            : `As outras ${quantasOutras} sessões serão desconectadas.`}{" "}
          Este dispositivo continua aberto.
        </p>
        {outras.isError && (
          <div className="mt-3">
            <Alerta tom="erro">{mensagemDoErro(outras.error)}</Alerta>
          </div>
        )}
      </Confirmar>
    </Cartao>
  );
}
