import { useMutation, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useRef, useState } from "react";

import { chamar } from "../api/cliente";
import type { UsuarioRead } from "../api/tipos";
import { CHAVE_SESSAO, mensagemDoErro, useSair, useSessao } from "../autenticacao/useSessao";
import { Alerta } from "../ui/Alerta";
import { Avatar } from "../ui/Avatar";
import { Botao } from "../ui/Botao";
import { Campo } from "../ui/Campo";
import { Cartao } from "../ui/Cartao";
import { Confirmar } from "../ui/Confirmar";
import { IconeCamera, IconeLixeira } from "../ui/Icones";
import { ImagemInvalida, prepararFoto } from "./imagem";
import { Senha, Sessoes } from "./Seguranca";

export function Perfil() {
  const { usuario, carregando } = useSessao();

  if (carregando) {
    return <p className="text-sm text-conteudo-sutil">Carregando perfil…</p>;
  }
  if (!usuario) return null;

  return (
    <div className="mx-auto flex max-w-2xl flex-col gap-6">
      <header>
        <h1 className="text-2xl font-semibold tracking-tight text-conteudo">
          Seu perfil
        </h1>
        <p className="mt-1 text-sm text-conteudo-sutil">
          Como você aparece para as outras pessoas das suas contas.
        </p>
      </header>

      <Foto usuario={usuario} />
      <Identidade usuario={usuario} />
      <Endereco usuario={usuario} />
      <Privacidade usuario={usuario} />
      <Senha usuario={usuario} />
      <Sessoes />
      {/* Por último: é a única ação da página que não tem volta. */}
      <Encerrar usuario={usuario} />
    </div>
  );
}

/** Invalida a sessão em cache para a barra lateral acompanhar na hora. */
function useAtualizarSessao() {
  const clienteQuery = useQueryClient();
  return (usuario: UsuarioRead) => {
    clienteQuery.setQueryData(CHAVE_SESSAO, usuario);
  };
}

/**
 * Aparecer ou não na busca por aproximação de quem quer convidar.
 *
 * Desligado, a pessoa continua convidável por quem já sabe o apelido exato
 * ou o e-mail — some só da lista de sugestões.
 */
function Privacidade({ usuario }: { usuario: UsuarioRead }) {
  const atualizarSessao = useAtualizarSessao();
  const alterar = useMutation({
    mutationFn: (pesquisavel: boolean) =>
      chamar<UsuarioRead>(`/usuarios/${usuario.id}`, {
        metodo: "PUT",
        corpo: { pesquisavel },
      }),
    onSuccess: atualizarSessao,
  });

  return (
    <Cartao titulo="Privacidade">
      <div className="flex flex-col gap-3">
        {alterar.isError && (
          <Alerta tom="erro">{mensagemDoErro(alterar.error)}</Alerta>
        )}
        <label className="flex items-start gap-3 text-sm">
          <input
            type="checkbox"
            checked={usuario.pesquisavel}
            disabled={alterar.isPending}
            onChange={(e) => alterar.mutate(e.target.checked)}
            className="mt-0.5 size-4 accent-[var(--color-marca)]"
          />
          <span>
            <span className="block font-medium text-conteudo">
              Aparecer na busca de pessoas
            </span>
            <span className="block text-conteudo-sutil">
              Quem for convidar alguém vê você nas sugestões ao digitar parte
              do seu nome ou apelido. Desligado, só quem já sabe o seu
              @{usuario.apelido} ou o seu e-mail consegue te convidar. O
              e-mail nunca aparece para ninguém.
            </span>
          </span>
        </label>
      </div>
    </Cartao>
  );
}

function Foto({ usuario }: { usuario: UsuarioRead }) {
  const seletor = useRef<HTMLInputElement>(null);
  const [erroLocal, setErroLocal] = useState<string | null>(null);
  const atualizar = useAtualizarSessao();

  const enviar = useMutation({
    mutationFn: (imagem: string) =>
      chamar<UsuarioRead>(`/usuarios/${usuario.id}/foto`, {
        metodo: "PUT",
        corpo: { imagem },
      }),
    onSuccess: atualizar,
  });

  const remover = useMutation({
    mutationFn: () =>
      chamar<UsuarioRead>(`/usuarios/${usuario.id}/foto`, { metodo: "DELETE" }),
    onSuccess: atualizar,
  });

  async function escolher(arquivo: File | undefined) {
    if (!arquivo) return;
    setErroLocal(null);
    try {
      enviar.mutate(await prepararFoto(arquivo));
    } catch (erro) {
      setErroLocal(
        erro instanceof ImagemInvalida
          ? erro.message
          : "Não consegui preparar essa imagem.",
      );
    }
  }

  return (
    <Cartao titulo="Foto">
      <div className="flex flex-wrap items-center gap-4">
        <Avatar
          tamanho="xl"
          nome={usuario.nome}
          sobrenome={usuario.ultimo_nome}
          semente={usuario.id}
          foto={usuario.foto_url}
        />

        <div className="flex flex-col gap-2">
          <div className="flex flex-wrap gap-2">
            <Botao
              tamanho="sm"
              variante="secundario"
              icone={<IconeCamera />}
              carregando={enviar.isPending}
              onClick={() => seletor.current?.click()}
            >
              {usuario.foto_url ? "Trocar foto" : "Escolher foto"}
            </Botao>
            {usuario.foto_url && (
              <Botao
                tamanho="sm"
                variante="discreto"
                icone={<IconeLixeira />}
                className="text-perigo"
                carregando={remover.isPending}
                onClick={() => remover.mutate()}
              >
                Remover
              </Botao>
            )}
          </div>
          <p className="text-xs text-conteudo-fraco">
            A imagem é recortada no centro e reduzida para 256×256 antes de
            sair do seu navegador.
          </p>
        </div>

        <input
          ref={seletor}
          type="file"
          accept="image/*"
          className="hidden"
          onChange={(e) => {
            void escolher(e.target.files?.[0]);
            // Sem isto, escolher o MESMO arquivo de novo não dispara
            // `change` e o botão fica mudo.
            e.target.value = "";
          }}
        />
      </div>

      {(erroLocal || enviar.isError || remover.isError) && (
        <div className="mt-3">
          <Alerta tom="erro">
            {erroLocal ??
              mensagemDoErro(enviar.error ?? remover.error)}
          </Alerta>
        </div>
      )}
    </Cartao>
  );
}

function Identidade({ usuario }: { usuario: UsuarioRead }) {
  const [nome, setNome] = useState(usuario.nome);
  const [sobrenome, setSobrenome] = useState(usuario.ultimo_nome ?? "");
  const [apelido, setApelido] = useState(usuario.apelido);
  const [salvo, setSalvo] = useState(false);
  const atualizar = useAtualizarSessao();

  const salvar = useMutation({
    mutationFn: () =>
      chamar<UsuarioRead>(`/usuarios/${usuario.id}`, {
        metodo: "PUT",
        corpo: { nome, ultimo_nome: sobrenome, apelido },
      }),
    onSuccess: (novo) => {
      atualizar(novo);
      setSalvo(true);
    },
  });

  function enviar(evento: FormEvent) {
    evento.preventDefault();
    setSalvo(false);
    salvar.mutate();
  }

  const mudou =
    nome !== usuario.nome ||
    sobrenome !== (usuario.ultimo_nome ?? "") ||
    apelido !== usuario.apelido;

  return (
    <Cartao titulo="Seus dados">
      <form onSubmit={enviar} className="flex flex-col gap-4">
        {salvar.isError && (
          <Alerta tom="erro">{mensagemDoErro(salvar.error)}</Alerta>
        )}
        {salvo && !mudou && <Alerta tom="sucesso">Dados atualizados.</Alerta>}

        <div className="grid gap-4 sm:grid-cols-2">
          <Campo
            rotulo="Nome"
            required
            minLength={2}
            maxLength={50}
            value={nome}
            onChange={(e) => setNome(e.target.value)}
          />
          <Campo
            rotulo="Sobrenome"
            required
            minLength={2}
            maxLength={50}
            value={sobrenome}
            onChange={(e) => setSobrenome(e.target.value)}
          />
        </div>

        <Campo
          rotulo="Apelido"
          required
          minLength={3}
          maxLength={20}
          value={apelido}
          onChange={(e) => setApelido(e.target.value.toLowerCase())}
          ajuda="É por ele que outras pessoas encontram você para adicionar a uma conta. Minúsculas, números, ponto e sublinhado."
        />

        <div>
          <Botao type="submit" carregando={salvar.isPending} disabled={!mudou}>
            Salvar
          </Botao>
        </div>
      </form>
    </Cartao>
  );
}

function Endereco({ usuario }: { usuario: UsuarioRead }) {
  const [email, setEmail] = useState(usuario.email);
  const [confirmando, setConfirmando] = useState(false);
  const [migrado, setMigrado] = useState(false);
  const atualizar = useAtualizarSessao();
  const sair = useSair();

  const migrar = useMutation({
    mutationFn: () =>
      chamar<UsuarioRead>(`/usuarios/${usuario.id}`, {
        metodo: "PUT",
        corpo: { email },
      }),
    onSuccess: (novo) => {
      atualizar(novo);
      setConfirmando(false);
      setMigrado(true);
    },
  });

  const mudou = email.trim().toLowerCase() !== usuario.email.toLowerCase();

  if (migrado) {
    return (
      <Cartao titulo="Endereço de e-mail">
        <Alerta tom="atencao" titulo="Confirme o novo endereço">
          Enviamos um link para <strong>{email}</strong>. Até você clicar nele,
          a sua conta fica sem e-mail confirmado — e o login não libera. Se o
          endereço estiver errado, entre de novo pelo antigo e corrija.
        </Alerta>
        <div className="mt-3">
          <Botao variante="secundario" onClick={() => sair.mutate()}>
            Sair e confirmar
          </Botao>
        </div>
      </Cartao>
    );
  }

  return (
    <Cartao titulo="Endereço de e-mail">
      <div className="flex flex-col gap-4">
        {migrar.isError && (
          <Alerta tom="erro">{mensagemDoErro(migrar.error)}</Alerta>
        )}

        <Campo
          rotulo="E-mail"
          type="email"
          required
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          ajuda="Só você vê este endereço. As outras pessoas das suas contas veem o seu apelido."
        />

        <div>
          <Botao
            variante="secundario"
            disabled={!mudou}
            onClick={() => setConfirmando(true)}
          >
            Migrar endereço
          </Botao>
        </div>
      </div>

      <Confirmar
        aberto={confirmando}
        titulo="Migrar o endereço de e-mail?"
        confirmar="Migrar"
        carregando={migrar.isPending}
        aoConfirmar={() => migrar.mutate()}
        aoCancelar={() => setConfirmando(false)}
      >
        <p>
          De <strong className="text-conteudo">{usuario.email}</strong> para{" "}
          <strong className="text-conteudo">{email}</strong>.
        </p>
        {/* O usuário precisa saber disto ANTES, não depois: a conta fica
            fora do ar até a confirmação, e quem digitou o endereço errado
            descobre tarde demais. */}
        <p className="mt-2">
          O endereço novo precisa ser confirmado. Até lá você{" "}
          <strong className="text-conteudo">não consegue entrar</strong>, e o
          link vai para o endereço novo — confira se está certo.
        </p>
      </Confirmar>
    </Cartao>
  );
}

function Encerrar({ usuario }: { usuario: UsuarioRead }) {
  const [confirmando, setConfirmando] = useState(false);
  const [digitado, setDigitado] = useState("");
  const sair = useSair();

  const excluir = useMutation({
    mutationFn: () =>
      chamar<void>(`/usuarios/${usuario.id}`, { metodo: "DELETE" }),
    onSuccess: () => sair.mutate(),
  });

  const confere = digitado.trim().toLowerCase() === usuario.apelido;

  return (
    <Cartao titulo="Excluir a conta">
      <p className="text-sm text-conteudo-sutil">
        Seu nome, sobrenome, e-mail, apelido e foto são apagados, e você deixa
        de conseguir entrar.
      </p>
      <p className="mt-2 text-sm text-conteudo-sutil">
        Os lançamentos que você registrou{" "}
        <strong className="text-conteudo">permanecem</strong> nas contas
        compartilhadas, sem o seu nome. Apagá-los mudaria o saldo das outras
        pessoas por causa de uma decisão sua.
      </p>

      <div className="mt-4">
        <Botao variante="perigo" onClick={() => setConfirmando(true)}>
          Excluir minha conta
        </Botao>
      </div>

      <Confirmar
        aberto={confirmando}
        titulo="Excluir a conta permanentemente?"
        confirmar="Excluir para sempre"
        destrutivo
        carregando={excluir.isPending}
        podeConfirmar={confere}
        aoConfirmar={() => excluir.mutate()}
        aoCancelar={() => {
          setConfirmando(false);
          setDigitado("");
        }}
      >
        <p>Isto não tem volta. Não há como recuperar a conta depois.</p>
        {/* Digitar o próprio apelido é o único atrito que sobra entre um
            clique distraído e uma conta perdida. */}
        <div className="mt-3">
          <Campo
            rotulo={`Digite ${usuario.apelido} para confirmar`}
            value={digitado}
            autoComplete="off"
            onChange={(e) => setDigitado(e.target.value)}
          />
        </div>
        {excluir.isError && (
          <div className="mt-3">
            <Alerta tom="erro">{mensagemDoErro(excluir.error)}</Alerta>
          </div>
        )}
        {!confere && digitado.length > 0 && (
          <p className="mt-2 text-xs text-conteudo-fraco">
            Ainda não confere.
          </p>
        )}
      </Confirmar>
    </Cartao>
  );
}
