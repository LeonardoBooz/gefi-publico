import { Navigate, useLocation } from "react-router-dom";

import { useSessao } from "../autenticacao/useSessao";
import { Alerta } from "../ui/Alerta";

/**
 * Portão do lado do cliente.
 *
 * Importante não confundir com autorização: isto é **conveniência de
 * navegação**, não controle de acesso. Quem decide é o servidor, e ele já
 * decide — cada requisição é validada contra a sessão no banco. Esconder a
 * tela evita que o usuário veja um esqueleto que vai falhar; não protege
 * dado nenhum, e não é para isso que serve.
 */
export function RotaProtegida({ children }: { children: React.ReactNode }) {
  const { autenticado, carregando, falhou } = useSessao();
  const local = useLocation();

  if (carregando) {
    return (
      <div className="grid min-h-dvh place-items-center bg-fundo">
        <p className="text-sm text-conteudo-sutil">Carregando…</p>
      </div>
    );
  }

  // Falha que não é 401 (rede fora, API de pé?) não deve mandar para o
  // login: a sessão pode estar viva, e o usuário perderia o contexto à toa.
  if (falhou) {
    return (
      <div className="grid min-h-dvh place-items-center bg-fundo px-4">
        <div className="w-full max-w-sm">
          <Alerta tom="erro" titulo="Sem resposta do servidor">
            Não foi possível verificar sua sessão. Confira sua conexão e
            recarregue a página.
          </Alerta>
        </div>
      </div>
    );
  }

  if (!autenticado) {
    // `state` guarda para onde a pessoa queria ir, para voltar lá depois
    // do login em vez de largá-la na home.
    return <Navigate to="/entrar" replace state={{ de: local.pathname }} />;
  }

  return <>{children}</>;
}
