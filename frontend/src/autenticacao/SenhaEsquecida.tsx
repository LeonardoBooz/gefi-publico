import { useMutation } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { Link } from "react-router-dom";

import { chamar } from "../api/cliente";
import { Alerta } from "../ui/Alerta";
import { Botao } from "../ui/Botao";
import { Campo } from "../ui/Campo";
import { IconeEnvelope } from "../ui/Icones";
import { LayoutPublico } from "./LayoutPublico";
import { mensagemDoErro } from "./useSessao";

export function SenhaEsquecida() {
  const [email, setEmail] = useState("");

  const pedir = useMutation({
    mutationFn: (endereco: string) =>
      chamar<{ detail: string }>("/auth/senha/esquecida", {
        metodo: "POST",
        corpo: { email: endereco },
      }),
  });

  function enviar(evento: FormEvent) {
    evento.preventDefault();
    pedir.mutate(email);
  }

  // A API responde 202 exista ou não a conta, de propósito: dizer "e-mail
  // não cadastrado" entregaria quais endereços têm conta aqui. A tela
  // precisa manter esse cuidado — daí a mensagem condicional ("se houver").
  if (pedir.isSuccess) {
    return (
      <LayoutPublico pose="reflexivo"
        titulo="Verifique seu e-mail"
        rodape={
          <Link to="/entrar" className="font-medium text-marca underline">
            Voltar para entrar
          </Link>
        }
      >
        <div className="flex flex-col items-center gap-4 text-center">
          <span className="grid size-12 place-items-center rounded-full bg-marca-fraca text-marca">
            <IconeEnvelope className="size-6" />
          </span>
          <p className="text-sm text-conteudo-sutil">
            Se houver uma conta com senha para{" "}
            <strong className="text-conteudo">{email}</strong>, o link de
            redefinição já está a caminho. Ele vale por uma hora.
          </p>
        </div>
      </LayoutPublico>
    );
  }

  return (
    <LayoutPublico
      titulo="Redefinir senha"
      subtitulo="Enviamos um link para você criar uma senha nova."
      rodape={
        <Link to="/entrar" className="font-medium text-marca underline">
          Voltar para entrar
        </Link>
      }
    >
      <form onSubmit={enviar} className="flex flex-col gap-4">
        {pedir.isError && (
          <Alerta tom="erro">{mensagemDoErro(pedir.error)}</Alerta>
        )}

        <Campo
          rotulo="E-mail"
          type="email"
          name="email"
          autoComplete="email"
          required
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />

        <Botao type="submit" larguraTotal carregando={pedir.isPending}>
          Enviar link
        </Botao>
      </form>
    </LayoutPublico>
  );
}
