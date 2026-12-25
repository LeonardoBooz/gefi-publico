import { useState } from "react";
import { NavLink, Outlet } from "react-router-dom";

import { useSessao, useSair } from "../autenticacao/useSessao";
import {
  IconeBanco,
  IconeCarteira,
  IconeCofre,
  IconeEscudo,
  IconeContas,
  IconeDecisoes,
  IconeImportar,
  IconeFaisca,
  IconeMembros,
  IconeSino,
  IconeLua,
  IconeMenu,
  IconePainel,
  IconeProjetos,
  IconeRecolher,
  IconeSair,
  IconeSol,
  IconeSugestao,
  IconeTransacoes,
} from "../ui/Icones";
import { Avatar } from "../ui/Avatar";
import { Marca } from "../ui/Marca";
import { EnviarSugestao } from "../suporte/EnviarSugestao";
import { FaixaExemplo } from "../exemplos/Exemplos";
import { BotaoGefi, ProvedorPainelGefi } from "../inteligencia/PainelGefi";
import { ProvedorTutorial } from "../tutoriais/Guia";
import { ReportarProblema } from "../suporte/ReportarProblema";
import { SeloApoio } from "../apoio/Selo";
import { useTema } from "../tema";
import { Sino } from "../notificacoes/Sino";
import { FaixaContaDaEmpresa } from "../empresa/FaixaContaDaEmpresa";
import { usePaginaAnimada } from "../ui/Movimento";

/**
 * Moldura de quem está dentro: sidebar recolhível + área de conteúdo.
 *
 * O menu lista só o que a API já entrega. Item que leva a tela vazia é
 * pior do que item ausente: promete função que não existe e faz o produto
 * parecer quebrado.
 */
const NAVEGACAO = [
  { para: "/painel", rotulo: "Painel do ano", Icone: IconePainel },
  { para: "/minhas-financas", rotulo: "Minhas finanças", Icone: IconeCarteira },
  { para: "/contas", rotulo: "Compartilhadas", Icone: IconeContas },
  { para: "/transacoes", rotulo: "Transações", Icone: IconeTransacoes },
  { para: "/projetos", rotulo: "Projetos", Icone: IconeProjetos },
  { para: "/depositos", rotulo: "Depósitos", Icone: IconeCofre },
  { para: "/decisoes", rotulo: "Decisões", Icone: IconeDecisoes },
  { para: "/alertas", rotulo: "Alertas", Icone: IconeSino },
  { para: "/importar", rotulo: "Importar", Icone: IconeImportar },
  { para: "/empresa", rotulo: "Empresa", Icone: IconeEscudo },
  { para: "/convidar", rotulo: "Convidar amigos", Icone: IconeMembros },
  { para: "/tutoriais", rotulo: "Tutoriais", Icone: IconeFaisca },
];

const ITEM = "flex items-center gap-3 rounded-md px-3 py-2 text-sm transition-colors";

export function LayoutApp() {
  const pagina = usePaginaAnimada<HTMLDivElement>();
  const [recolhida, setRecolhida] = useState(false);
  const [abertaNoCelular, setAbertaNoCelular] = useState(false);

  return (
    // O painel do Gefi abre de qualquer tela logada, e os cartões de
    // insight podem abri-lo já com uma pergunta.
    <ProvedorPainelGefi>
    <ProvedorTutorial>
    <div className="min-h-dvh bg-fundo">
      <BarraLateral
        recolhida={recolhida}
        abertaNoCelular={abertaNoCelular}
        aoRecolher={() => setRecolhida((v) => !v)}
        aoFechar={() => setAbertaNoCelular(false)}
      />

      {/* Cortina do menu no celular. */}
      {abertaNoCelular && (
        <button
          type="button"
          aria-label="Fechar menu"
          onClick={() => setAbertaNoCelular(false)}
          className="fixed inset-0 z-30 bg-black/40 lg:hidden"
        />
      )}

      {/* A margem substitui a largura que a barra ocupava no fluxo, já que
          ela saiu dele. Acompanha o recolhimento com a mesma transição. */}
      <div
        className={[
          "flex min-w-0 flex-col transition-[margin] duration-200",
          recolhida ? "lg:ml-[4.5rem]" : "lg:ml-64",
        ].join(" ")}
      >
        <FaixaExemplo />
        <FaixaContaDaEmpresa />
        <TopoMovel aoAbrir={() => setAbertaNoCelular(true)} />
        {/* `pb-36` e não `py-6`: os botões flutuantes (Gefi e reporte)
            ficam empilhados no canto inferior direito e cobrem o que
            estiver debaixo deles — um botão no fim da página vira um
            clique que não acontece. A folga tira o conteúdo de baixo. */}
        <main className="flex-1 px-4 pt-6 pb-36 sm:px-6 lg:px-8">
          <div ref={pagina}>
            <Outlet />
          </div>
        </main>
      </div>

      {/* Fora do <main> de propósito: o botão acompanha a aplicação toda,
          não o conteúdo de uma rota. Fica só aqui dentro porque o endpoint
          exige sessão — na tela de login ele prometeria o que não cumpre. */}
      <ReportarProblema />
      <BotaoGefi />
    </div>
    </ProvedorTutorial>
    </ProvedorPainelGefi>
  );
}

function BarraLateral({
  recolhida,
  abertaNoCelular,
  aoRecolher,
  aoFechar,
}: {
  recolhida: boolean;
  abertaNoCelular: boolean;
  aoRecolher: () => void;
  aoFechar: () => void;
}) {
  const { usuario } = useSessao();
  const { tema, alternar } = useTema();
  const sair = useSair();
  const [sugerindo, setSugerindo] = useState(false);

  return (
    <aside
      className={[
        "z-40 flex shrink-0 flex-col border-r border-borda bg-superficie-sutil",
        "transition-[width] duration-200",
        // `fixed` em tela larga também, e não `static`: com `static` a
        // barra acompanhava o scroll da página, e o bloco do usuário lá
        // embaixo só aparecia depois de rolar o conteúdo inteiro. Agora
        // ela ocupa a altura da janela e quem rola é o miolo dela.
        "fixed inset-y-0 left-0 h-dvh",
        abertaNoCelular ? "translate-x-0" : "-translate-x-full lg:translate-x-0",
        recolhida ? "w-[4.5rem]" : "w-64",
      ].join(" ")}
    >
      <div className="flex h-16 items-center justify-between px-3">
        {recolhida ? (
          <div className="mx-auto">
            <Marca tamanho="sm" comNome={false} />
          </div>
        ) : (
          <>
            <Marca tamanho="sm" />
            <Sino />
          </>
        )}
      </div>
      {recolhida && (
        <div className="flex justify-center pb-1">
          <Sino />
        </div>
      )}

      <nav className="flex-1 overflow-y-auto px-3 py-2">
        <ul className="flex flex-col gap-1">
          {NAVEGACAO.map(({ para, rotulo, Icone }) => (
            <li key={para}>
              <NavLink
                to={para}
                data-tutorial={`menu${para.replace("/", "-")}`}
                onClick={aoFechar}
                // `title` só quando recolhida: é a única pista do que o
                // ícone significa nesse estado.
                title={recolhida ? rotulo : undefined}
                className={({ isActive }) =>
                  [
                    "flex items-center gap-3 rounded-md px-3 py-2 text-sm transition-colors",
                    recolhida ? "justify-center" : "",
                    isActive
                      ? "bg-marca-fraca font-medium text-marca"
                      : "text-conteudo-sutil hover:bg-fundo-sutil hover:text-conteudo",
                  ].join(" ")
                }
              >
                <Icone className="shrink-0" />
                {!recolhida && <span className="truncate">{rotulo}</span>}
              </NavLink>
            </li>
          ))}
          {/* Anunciado, e por isso sem link: não leva a uma tela vazia
              (ver o comentário de NAVEGACAO), só diz o que vem aí. */}
          <li>
            <span
              aria-disabled="true"
              title={recolhida ? "Open Finance (em breve)" : "Conectar o banco direto, sem baixar extrato"}
              className={[ITEM, recolhida ? "justify-center" : "", "cursor-default text-conteudo-fraco"].join(" ")}
            >
              <IconeBanco className="shrink-0" />
              {!recolhida && (
                <>
                  <span className="truncate">Open Finance</span>
                  <span className="ml-auto shrink-0 rounded-full bg-fundo-sutil px-1.5 py-0.5 text-[0.65rem] font-medium uppercase tracking-wide text-conteudo-sutil">
                    em breve
                  </span>
                </>
              )}
            </span>
          </li>
          {usuario?.administra_plataforma && (
            <li className="mt-2 border-t border-borda pt-2">
              <NavLink
                to="/admin"
                onClick={aoFechar}
                title={recolhida ? "Administração" : undefined}
                className={({ isActive }) =>
                  [
                    ITEM,
                    recolhida ? "justify-center" : "",
                    isActive
                      ? "bg-marca-fraca font-medium text-marca"
                      : "text-conteudo-sutil hover:bg-fundo-sutil hover:text-conteudo",
                  ].join(" ")
                }
              >
                <IconeEscudo className="shrink-0" />
                {!recolhida && <span className="truncate">Administração</span>}
              </NavLink>
            </li>
          )}
        </ul>
      </nav>

      <div className="shrink-0 border-t border-borda p-3">
        {usuario && (
          <NavLink
            to="/perfil"
            onClick={aoFechar}
            title={recolhida ? "Seu perfil" : undefined}
            className={({ isActive }) =>
              [
                "mb-2 flex items-center gap-2.5 rounded-md py-1.5 transition-colors",
                recolhida ? "justify-center" : "px-2",
                isActive ? "bg-marca-fraca" : "hover:bg-fundo-sutil",
              ].join(" ")
            }
          >
            <Avatar
              nome={usuario.nome}
              sobrenome={usuario.ultimo_nome}
              semente={usuario.id}
              foto={usuario.foto_url}
            />
            {!recolhida && (
              <div className="min-w-0">
                <p className="flex items-center gap-1.5 text-sm font-medium text-conteudo">
                  <span className="truncate">
                    {usuario.nome} {usuario.ultimo_nome ?? ""}
                  </span>
                  <SeloApoio nivel={usuario.apoio_selo} comNome={false} />
                </p>
                {/* O apelido no lugar do e-mail: identifica igual aqui
                    dentro e não é endereço de contato de ninguém. */}
                <p className="truncate text-xs text-conteudo-fraco">
                  @{usuario.apelido}
                </p>
              </div>
            )}
          </NavLink>
        )}

        {!recolhida && (
          <nav className="flex gap-3 px-3 pb-1 text-xs text-conteudo-fraco">
            <NavLink to="/sobre" className="hover:text-conteudo hover:underline">
              Sobre nós
            </NavLink>
            <NavLink to="/contribua" className="hover:text-conteudo hover:underline">
              Contribua
            </NavLink>
            <NavLink to="/apoiar" className="font-medium text-marca hover:underline">
              Apoiar
            </NavLink>
          </nav>
        )}

        <BotaoBarra
          rotulo="Enviar sugestão"
          recolhida={recolhida}
          onClick={() => setSugerindo(true)}
        >
          <IconeSugestao />
        </BotaoBarra>
        {sugerindo && <EnviarSugestao aoFechar={() => setSugerindo(false)} />}

        <div className={recolhida ? "flex flex-col gap-1" : "flex gap-1"}>
          <BotaoBarra
            rotulo={tema === "claro" ? "Modo escuro" : "Modo claro"}
            recolhida={recolhida}
            onClick={alternar}
          >
            {tema === "claro" ? <IconeLua /> : <IconeSol />}
          </BotaoBarra>

          <BotaoBarra
            rotulo="Sair"
            recolhida={recolhida}
            onClick={() => sair.mutate()}
          >
            <IconeSair />
          </BotaoBarra>
        </div>

        <button
          type="button"
          onClick={aoRecolher}
          aria-label={recolhida ? "Expandir menu" : "Recolher menu"}
          className="mt-2 hidden w-full items-center justify-center rounded-md p-2 text-conteudo-fraco hover:bg-fundo-sutil hover:text-conteudo lg:flex"
        >
          <IconeRecolher
            className={`transition-transform duration-200 ${
              recolhida ? "rotate-180" : ""
            }`}
          />
        </button>
      </div>
    </aside>
  );
}

function BotaoBarra({
  rotulo,
  recolhida,
  onClick,
  children,
}: {
  rotulo: string;
  recolhida: boolean;
  onClick: () => void;
  children: React.ReactNode;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      title={recolhida ? rotulo : undefined}
      className={[
        "flex items-center gap-2 rounded-md px-3 py-2 text-sm text-conteudo-sutil",
        "hover:bg-fundo-sutil hover:text-conteudo",
        recolhida ? "justify-center" : "flex-1",
      ].join(" ")}
    >
      {children}
      {!recolhida && <span className="truncate">{rotulo}</span>}
    </button>
  );
}

function TopoMovel({ aoAbrir }: { aoAbrir: () => void }) {
  return (
    <header className="flex h-14 items-center gap-3 border-b border-borda bg-superficie px-4 lg:hidden">
      <button
        type="button"
        onClick={aoAbrir}
        aria-label="Abrir menu"
        className="rounded-md p-2 text-conteudo-sutil hover:bg-fundo-sutil"
      >
        <IconeMenu />
      </button>
      <Marca tamanho="sm" comNome={false} />
      <Sino />
    </header>
  );
}
