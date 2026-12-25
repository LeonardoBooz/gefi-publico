import { useMutation } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { chamar } from "../api/cliente";
import type { UsuarioRead } from "../api/tipos";
import { Alerta } from "../ui/Alerta";
import { Botao } from "../ui/Botao";
import { Campo } from "../ui/Campo";
import { IconeCheque } from "../ui/Icones";
import { LayoutPublico } from "./LayoutPublico";
import { mensagemDoErro } from "./useSessao";

const MINIMO_SENHA = 8;

export function RedefinirSenha() {
  const [parametros] = useSearchParams();
  const token = parametros.get("token") ?? "";

  const [senha, setSenha] = useState("");
  const [repetida, setRepetida] = useState("");

  const redefinir = useMutation({
    mutationFn: (nova: string) =>
      chamar<UsuarioRead>("/auth/senha/redefinir", {
        metodo: "POST",
        corpo: { token, nova_senha: nova },
      }),
  });

  const divergem = repetida.length > 0 && senha !== repetida;

  function enviar(evento: FormEvent) {
    evento.preventDefault();
    if (divergem) return;
    redefinir.mutate(senha);
  }

  if (!token) {
    return (
      <LayoutPublico pose="reflexivo" titulo="Link incompleto">
        <Alerta tom="erro">
          O endereço não traz o código de redefinição. Abra o link direto do
          e-mail que você recebeu.
        </Alerta>
      </LayoutPublico>
    );
  }

  // Redefinir derruba TODAS as sessões, inclusive a de quem redefiniu — o
  // cenário que justifica este fluxo é o de conta possivelmente invadida.
  // Por isso a tela manda entrar de novo, e não leva direto para dentro.
  if (redefinir.isSuccess) {
    return (
      <LayoutPublico pose="afirmativo" titulo="Senha alterada">
        <div className="flex flex-col items-center gap-4 text-center">
          <span className="grid size-12 place-items-center rounded-full bg-sucesso-fraco text-sucesso">
            <IconeCheque className="size-6" />
          </span>
          <p className="text-sm text-conteudo-sutil">
            Por segurança, todas as sessões abertas foram encerradas. Entre
            de novo com a senha nova.
          </p>
          <Link to="/entrar" className="w-full">
            <Botao larguraTotal>Entrar</Botao>
          </Link>
        </div>
      </LayoutPublico>
    );
  }

  return (
    <LayoutPublico pose="reflexivo"
      titulo="Criar senha nova"
      subtitulo="Escolha uma senha que você não use em outro lugar."
    >
      <form onSubmit={enviar} className="flex flex-col gap-4">
        {redefinir.isError && (
          <Alerta tom="erro">{mensagemDoErro(redefinir.error)}</Alerta>
        )}

        <Campo
          rotulo="Nova senha"
          type="password"
          name="nova_senha"
          autoComplete="new-password"
          required
          minLength={MINIMO_SENHA}
          ajuda={`Pelo menos ${MINIMO_SENHA} caracteres.`}
          value={senha}
          onChange={(e) => setSenha(e.target.value)}
        />

        <Campo
          rotulo="Repita a senha"
          type="password"
          autoComplete="new-password"
          required
          erro={divergem ? "As senhas não são iguais." : undefined}
          value={repetida}
          onChange={(e) => setRepetida(e.target.value)}
        />

        <Botao
          type="submit"
          larguraTotal
          carregando={redefinir.isPending}
          disabled={divergem}
        >
          Alterar senha
        </Botao>
      </form>
    </LayoutPublico>
  );
}
