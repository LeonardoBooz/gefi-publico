import { useQuery } from "@tanstack/react-query";
import { useEffect } from "react";
import { Link, useParams } from "react-router-dom";

import { chamar } from "../api/cliente";
import type { UsuarioPublico } from "../api/tipos";
import { LayoutPublico } from "../autenticacao/LayoutPublico";
import { Avatar } from "../ui/Avatar";
import { guardarConvite } from "./conviteGuardado";

/**
 * A página do link de convite (`/convite/<apelido>`): quem chamou, o que é
 * o Gefi e o caminho para criar a conta. Abrir conta como visita; o
 * apelido fica guardado para o cadastro contar para quem convidou.
 */
export function ConviteParaOGefi() {
  const { apelido = "" } = useParams();
  const quem = useQuery({
    queryKey: ["convite-plataforma", apelido],
    queryFn: () => chamar<UsuarioPublico>(`/indicacoes/convite/${encodeURIComponent(apelido)}`),
    retry: false,
  });

  useEffect(() => {
    if (!apelido) return;
    guardarConvite(apelido);
    chamar<void>("/indicacoes/visita", { metodo: "POST", corpo: { apelido } }).catch(() => {});
  }, [apelido]);

  const pessoa = quem.data;
  return (
    <LayoutPublico
      titulo={pessoa ? `${pessoa.nome} te convidou para o Gefi` : "Você foi convidado para o Gefi"}
      subtitulo="Organize o seu dinheiro pensando no ano inteiro, e divida as contas da casa, da viagem ou da república sem planilha."
    >
      <div className="flex flex-col items-center gap-5 text-center">
        {pessoa && (
          <div className="flex items-center gap-3">
            <Avatar nome={pessoa.nome} sobrenome={pessoa.ultimo_nome} semente={pessoa.id} foto={pessoa.foto_url} tamanho="lg" />
            <span className="text-left text-sm">
              <span className="block font-medium text-conteudo">{pessoa.nome} {pessoa.ultimo_nome}</span>
              <span className="text-conteudo-fraco">@{pessoa.apelido}</span>
            </span>
          </div>
        )}
        <ul className="flex flex-col gap-2 text-left text-sm text-conteudo-sutil">
          <li>• O painel do ano: o que já passou e aonde o seu ritmo leva até dezembro.</li>
          <li>• Caixas compartilhados com contribuição, votação e conversa em cada gasto.</li>
          <li>• Importe o extrato do banco e o Gefi organiza por categoria.</li>
        </ul>
        <div className="flex w-full flex-col gap-2">
          <Link
            to="/cadastrar"
            className="rounded-lg bg-marca px-4 py-2.5 text-sm font-medium text-marca-conteudo hover:bg-marca-forte"
          >
            Criar minha conta grátis
          </Link>
          <Link to="/entrar" className="rounded-lg px-4 py-2 text-sm text-conteudo-sutil hover:text-conteudo">
            Já tenho conta
          </Link>
        </div>
      </div>
    </LayoutPublico>
  );
}
