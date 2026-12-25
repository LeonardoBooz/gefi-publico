import { type FormEvent, useState } from "react";
import { Link } from "react-router-dom";

import { ErroDaApi } from "../api/cliente";
import { Alerta } from "../ui/Alerta";
import { Botao } from "../ui/Botao";
import { Campo } from "../ui/Campo";
import { BotaoGoogle } from "./BotaoGoogle";
import { LayoutPublico } from "./LayoutPublico";
import { mensagemDoErro, useEntrar } from "./useSessao";

export function Entrar() {
  const [email, setEmail] = useState("");
  const [senha, setSenha] = useState("");
  const entrar = useEntrar();

  function enviar(evento: FormEvent) {
    evento.preventDefault();
    entrar.mutate({ email, senha });
  }

  return (
    <LayoutPublico
      titulo="Entrar"
      subtitulo="Acesse suas contas e acompanhe seus lançamentos."
      rodape={
        <>
          Ainda não tem conta?{" "}
          <Link to="/cadastrar" className="font-medium text-marca underline">
            Criar conta
          </Link>
        </>
      }
    >
      <div className="flex flex-col gap-5">
        <form onSubmit={enviar} className="flex flex-col gap-4">
          {entrar.isError && <AvisoDeFalha erro={entrar.error} />}

          <Campo
            rotulo="E-mail"
            type="email"
            name="email"
            autoComplete="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />

          <Campo
            rotulo="Senha"
            type="password"
            name="senha"
            autoComplete="current-password"
            required
            value={senha}
            onChange={(e) => setSenha(e.target.value)}
          />

          <div className="-mt-1 text-right">
            <Link
              to="/senha/esquecida"
              className="text-sm text-conteudo-sutil underline hover:text-conteudo"
            >
              Esqueci minha senha
            </Link>
          </div>

          <Botao type="submit" larguraTotal carregando={entrar.isPending}>
            Entrar
          </Botao>
        </form>
        <BotaoGoogle contexto="signin" />
      </div>
    </LayoutPublico>
  );
}

/**
 * O backend distingue os casos de falha por `codigo`, e cada um pede uma
 * saída diferente do usuário. Tratar tudo como "e-mail ou senha inválidos"
 * deixaria a pessoa presa sem entender o que fazer.
 */
function AvisoDeFalha({ erro }: { erro: unknown }) {
  const codigo = erro instanceof ErroDaApi ? erro.codigo : undefined;
  const espera = erro instanceof ErroDaApi ? erro.esperarSegundos : undefined;

  if (codigo === "email_nao_confirmado") {
    return (
      <Alerta tom="atencao" titulo="Confirme seu e-mail">
        Enviamos um novo link de confirmação. Abra o e-mail para liberar o
        acesso.
      </Alerta>
    );
  }

  if (codigo === "conta_travada") {
    return (
      <Alerta tom="atencao" titulo="Muitas tentativas">
        A conta está travada por {formatarEspera(espera)} e destrava
        sozinha. Não é preciso fazer nada.
      </Alerta>
    );
  }

  if (codigo === "conta_bloqueada") {
    return (
      <Alerta tom="erro" titulo="Conta bloqueada">
        Enviamos um link de redefinição para o seu e-mail. Trocar a senha
        libera o acesso.
      </Alerta>
    );
  }

  if (codigo === "limite_excedido") {
    return (
      <Alerta tom="atencao" titulo="Tentativas demais">
        Aguarde {formatarEspera(espera)} antes de tentar de novo.
      </Alerta>
    );
  }

  return <Alerta tom="erro">{mensagemDoErro(erro)}</Alerta>;
}

function formatarEspera(segundos?: number): string {
  if (!segundos) return "alguns instantes";
  if (segundos < 60) return `${segundos} segundos`;
  return `${Math.ceil(segundos / 60)} minutos`;
}
