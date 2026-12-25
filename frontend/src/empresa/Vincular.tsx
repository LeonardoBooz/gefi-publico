import { useMutation } from "@tanstack/react-query";
import { useEffect, useRef } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { chamar } from "../api/cliente";
import type { VinculoRead } from "../api/tipos";
import { mensagemDoErro } from "../autenticacao/useSessao";
import { Alerta as Aviso } from "../ui/Alerta";
import { Cartao } from "../ui/Cartao";

/**
 * O link que chega no e-mail corporativo. Só vale aberto na conta pessoal
 * que pediu o vínculo: por isso a rota é protegida, e o servidor confere.
 */
export function Vincular() {
  const [parametros] = useSearchParams();
  const token = parametros.get("token") ?? "";
  const confirmar = useMutation({
    mutationFn: () => chamar<VinculoRead>("/entidades/vinculos/confirmar", { metodo: "POST", corpo: { token } }),
  });
  const enviado = useRef(false);
  useEffect(() => {
    // Uma vez só: o link é de uso único, e o modo estrito do React roda o efeito duas vezes.
    if (enviado.current || !token) return;
    enviado.current = true;
    confirmar.mutate();
  }, [token, confirmar]);

  return (
    <div className="mx-auto max-w-xl">
      <Cartao titulo="Vincular a conta da empresa">
        {!token && <Aviso tom="erro">Link incompleto. Abra o link do e-mail de novo.</Aviso>}
        {confirmar.isPending && <p className="text-sm text-conteudo-sutil">Conferindo o link…</p>}
        {confirmar.isError && <Aviso tom="erro">{mensagemDoErro(confirmar.error)}</Aviso>}
        {confirmar.data && (
          <div className="space-y-3">
            <Aviso tom="sucesso" titulo="Contas vinculadas">
              {confirmar.data.email} agora está ligada a esta conta.{" "}
              {confirmar.data.pode_entrar ? "Já dá para trocar para ela." : confirmar.data.motivo}
            </Aviso>
            <Link to="/empresa" className="text-sm font-medium text-marca hover:underline">Ir para Empresa</Link>
          </div>
        )}
      </Cartao>
    </div>
  );
}
