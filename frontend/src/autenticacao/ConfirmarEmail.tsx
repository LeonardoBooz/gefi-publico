import { useQuery } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router-dom";

import { chamar } from "../api/cliente";
import type { UsuarioRead } from "../api/tipos";
import { Alerta } from "../ui/Alerta";
import { Botao } from "../ui/Botao";
import { IconeCheque } from "../ui/Icones";
import { LayoutPublico } from "./LayoutPublico";
import { mensagemDoErro } from "./useSessao";

/**
 * Destino do link enviado por e-mail.
 *
 * O token viaja na query string, que é o único jeito de um link de e-mail
 * carregar dado. Duas consequências tratadas aqui:
 *
 * - a aplicação envia `Referrer-Policy: no-referrer`, então o token não
 *   vaza para terceiros quando o usuário navega para fora desta página;
 * - o token é de uso único e a confirmação é idempotente, então recarregar
 *   a página depois de confirmar mostra "link inválido", não um erro real.
 */
export function ConfirmarEmail() {
  const [parametros] = useSearchParams();
  const token = parametros.get("token") ?? "";

  const confirmacao = useQuery({
    queryKey: ["confirmar-email", token],
    queryFn: () =>
      chamar<UsuarioRead>("/auth/email/confirmar", {
        metodo: "POST",
        corpo: { token },
      }),
    enabled: token.length > 0,
    retry: false,
  });

  if (!token) {
    return (
      <LayoutPublico pose="reflexivo" titulo="Link incompleto">
        <Alerta tom="erro">
          O endereço não traz o código de confirmação. Abra o link direto do
          e-mail que você recebeu.
        </Alerta>
      </LayoutPublico>
    );
  }

  if (confirmacao.isPending) {
    return (
      <LayoutPublico titulo="Confirmando…">
        <p className="text-sm text-conteudo-sutil">Só um instante.</p>
      </LayoutPublico>
    );
  }

  if (confirmacao.isError) {
    return (
      <LayoutPublico
        titulo="Não foi possível confirmar"
        rodape={
          <Link to="/entrar" className="font-medium text-marca underline">
            Voltar para entrar
          </Link>
        }
      >
        <div className="flex flex-col gap-4">
          <Alerta tom="erro">{mensagemDoErro(confirmacao.error)}</Alerta>
          <p className="text-sm text-conteudo-sutil">
            Links de confirmação vencem e valem uma vez só. Se o seu expirou,
            tente entrar — enviamos um novo automaticamente.
          </p>
        </div>
      </LayoutPublico>
    );
  }

  return (
    <LayoutPublico pose="afirmativo" titulo="E-mail confirmado">
      <div className="flex flex-col items-center gap-4 text-center">
        <span className="grid size-12 place-items-center rounded-full bg-sucesso-fraco text-sucesso">
          <IconeCheque className="size-6" />
        </span>
        <p className="text-sm text-conteudo-sutil">
          Tudo certo, {confirmacao.data.nome}. Sua conta está liberada.
        </p>
        <Link to="/entrar" className="w-full">
          <Botao larguraTotal>Entrar</Botao>
        </Link>
      </div>
    </LayoutPublico>
  );
}
