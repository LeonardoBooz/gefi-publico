import { useMutation } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { Link } from "react-router-dom";

import { chamar } from "../api/cliente";
import type { UsuarioCreate, UsuarioRead } from "../api/tipos";
import { Alerta } from "../ui/Alerta";
import { Botao } from "../ui/Botao";
import { Campo } from "../ui/Campo";
import { IconeEnvelope } from "../ui/Icones";
import { conviteGuardado, esquecerConvite } from "../convites/conviteGuardado";
import { BotaoGoogle } from "./BotaoGoogle";
import { LayoutPublico } from "./LayoutPublico";
import { mensagemDoErro } from "./useSessao";

const MINIMO_SENHA = 8;

export function Cadastrar() {
  const [dados, setDados] = useState({
    nome: "",
    ultimo_nome: "",
    email: "",
    senha: "",
  });

  const cadastrar = useMutation({
    mutationFn: (corpo: UsuarioCreate) =>
      chamar<UsuarioRead>("/usuarios/", { metodo: "POST", corpo }),
    onSuccess: esquecerConvite,
  });

  function campo(nome: keyof typeof dados) {
    return {
      value: dados[nome],
      onChange: (e: { target: { value: string } }) =>
        setDados((atual) => ({ ...atual, [nome]: e.target.value })),
    };
  }

  function enviar(evento: FormEvent) {
    evento.preventDefault();
    // Veio por um link de convite: conta para quem chamou.
    cadastrar.mutate({ ...dados, convite: conviteGuardado() });
  }

  // O cadastro termina no e-mail, não aqui: o backend exige confirmação
  // antes de liberar o login. Mandar a pessoa para a tela de entrar seria
  // empurrá-la para um 403 que ela não entenderia.
  if (cadastrar.isSuccess) {
    return (
      <LayoutPublico pose="apresentando"
        titulo="Confirme seu e-mail"
        subtitulo="Falta um passo para sua conta ficar pronta."
      >
        <div className="flex flex-col items-center gap-4 text-center">
          <span className="grid size-12 place-items-center rounded-full bg-marca-fraca text-marca">
            <IconeEnvelope className="size-6" />
          </span>
          <p className="text-sm text-conteudo-sutil">
            Enviamos um link de confirmação para{" "}
            <strong className="text-conteudo">{dados.email}</strong>. Abra o
            link para liberar o acesso.
          </p>
          <Link to="/entrar" className="text-sm text-marca underline">
            Voltar para entrar
          </Link>
        </div>
      </LayoutPublico>
    );
  }

  return (
    <LayoutPublico pose="apresentando"
      titulo="Criar conta"
      subtitulo="Comece a organizar suas finanças em poucos minutos."
      rodape={
        <>
          Já tem conta?{" "}
          <Link to="/entrar" className="font-medium text-marca underline">
            Entrar
          </Link>
        </>
      }
    >
      <div className="flex flex-col gap-5">
        <form onSubmit={enviar} className="flex flex-col gap-4">
          {cadastrar.isError && (
            <Alerta tom="erro">{mensagemDoErro(cadastrar.error)}</Alerta>
          )}

          <div className="grid grid-cols-2 gap-3">
            <Campo
              rotulo="Nome"
              name="nome"
              autoComplete="given-name"
              required
              minLength={2}
              {...campo("nome")}
            />
            <Campo
              rotulo="Sobrenome"
              name="ultimo_nome"
              autoComplete="family-name"
              required
              minLength={2}
              {...campo("ultimo_nome")}
            />
          </div>

          <Campo
            rotulo="E-mail"
            type="email"
            name="email"
            autoComplete="email"
            required
            {...campo("email")}
          />

          <Campo
            rotulo="Senha"
            type="password"
            name="senha"
            autoComplete="new-password"
            required
            minLength={MINIMO_SENHA}
            ajuda={`Pelo menos ${MINIMO_SENHA} caracteres.`}
            {...campo("senha")}
          />

          <Botao type="submit" larguraTotal carregando={cadastrar.isPending}>
            Criar conta
          </Botao>
        </form>
        <BotaoGoogle contexto="signup" />
      </div>
    </LayoutPublico>
  );
}
