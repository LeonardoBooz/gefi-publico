import { type ReactNode, useEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";

import { useQuery } from "@tanstack/react-query";

import { chamar } from "../api/cliente";
import type { ApoiadorMural, ApoioConfig } from "../api/tipos";
import { SeloApoio } from "../apoio/Selo";
import { useSessao } from "../autenticacao/useSessao";
import { EnviarSugestao } from "../suporte/EnviarSugestao";
import { Marca } from "../ui/Marca";

const LINKEDIN = "https://www.linkedin.com/in/leonardo-booz/";

// Opcional, definido no build. Vazio, o link não aparece: melhor não
// oferecer do que oferecer um link quebrado.
const REPOSITORIO_URL = import.meta.env.VITE_REPOSITORIO_URL as string | undefined;

/**
 * Casca das páginas institucionais. Ficam fora do portão de sessão: quem
 * visita a home e quem já usa o Gefi chegam ao mesmo lugar.
 */
function Pagina({ titulo, children }: { titulo: string; children: ReactNode }) {
  const { autenticado } = useSessao();
  return (
    <div className="min-h-dvh bg-fundo text-conteudo">
      <header className="mx-auto flex max-w-3xl items-center justify-between gap-3 px-4 py-5 sm:px-8">
        <Link to="/" aria-label="Página inicial">
          <Marca />
        </Link>
        <nav className="flex items-center gap-1 text-sm">
          <Link to="/sobre" className="rounded-md px-3 py-2 text-conteudo-sutil hover:text-conteudo">
            Sobre nós
          </Link>
          <Link to="/contribua" className="rounded-md px-3 py-2 text-conteudo-sutil hover:text-conteudo">
            Contribua
          </Link>
          <Link
            to={autenticado ? "/painel" : "/entrar"}
            className="ml-1 rounded-md border border-borda-forte bg-superficie px-3 py-2 font-medium hover:bg-superficie-sutil"
          >
            {autenticado ? "Abrir o Gefi" : "Entrar"}
          </Link>
        </nav>
      </header>
      <main className="mx-auto flex max-w-3xl flex-col gap-8 px-4 pt-6 pb-20 sm:px-8">
        <h1 className="text-3xl font-semibold tracking-tight sm:text-4xl">{titulo}</h1>
        {children}
      </main>
      <footer className="border-t border-borda py-6 text-center text-xs text-conteudo-fraco">
        Gefi — Gestor Financeiro
      </footer>
    </div>
  );
}

function Bloco({ titulo, children }: { titulo: string; children: ReactNode }) {
  return (
    <section className="flex flex-col gap-2">
      <h2 className="text-xl font-semibold tracking-tight">{titulo}</h2>
      <div className="flex flex-col gap-3 text-conteudo-sutil">{children}</div>
    </section>
  );
}

export function Sobre() {
  return (
    <Pagina titulo="Sobre nós">
      <p className="text-lg text-conteudo-sutil">
        O Gefi nasceu de uma pergunta simples: por que é tão difícil organizar o
        dinheiro que a gente divide com outras pessoas? A conta da casa, a
        república, a viagem com os amigos, a verba do time — tudo acaba numa
        planilha que só uma pessoa entende ou num grupo de mensagens.
      </p>

      <Bloco titulo="O que o Gefi faz">
        <p>
          Junta num lugar só o seu dinheiro e os caixas que você divide. Cada
          caixa tem saldo, lançamentos, contribuições mensais, projetos para
          juntar dinheiro e decisões votadas por quem participa. Quem cuida do
          dinheiro e quem só acompanha veem a mesma coisa.
        </p>
      </Bloco>

      <Bloco titulo="No que a gente acredita">
        <ul className="flex list-disc flex-col gap-1.5 pl-5">
          <li>
            <strong className="text-conteudo">Transparência entre quem divide.</strong> Todo
            mundo do caixa vê de onde veio e para onde foi cada real.
          </li>
          <li>
            <strong className="text-conteudo">Seus dados são seus.</strong> Um caixa só é visto
            por quem está nele, e você pode apagar a sua conta quando quiser.
          </li>
          <li>
            <strong className="text-conteudo">Decidir junto.</strong> Gastos grandes podem ir
            para votação, com regras que o próprio grupo escolhe.
          </li>
          <li>
            <strong className="text-conteudo">Inteligência que ajuda, sem decidir por você.</strong>{" "}
            O Gefi aponta o que mudou e responde perguntas, mas só lê: não lança, não
            move dinheiro e não vota.
          </li>
        </ul>
      </Bloco>

      <Bloco titulo="Quem faz">
        <p>
          O Gefi é um projeto independente, criado e mantido por{" "}
          <a href={LINKEDIN} target="_blank" rel="noopener noreferrer" className="font-medium text-marca underline">
            Leonardo Booz
          </a>
          . Ele cresce com o que as pessoas que usam contam: cada sugestão é lida.
        </p>
      </Bloco>

      <div className="flex flex-wrap gap-3">
        <Link to="/#exemplos" className="rounded-md bg-marca px-4 py-2.5 text-sm font-medium text-marca-conteudo hover:bg-marca-forte">
          Ver um exemplo
        </Link>
        <Link to="/contribua" className="rounded-md border border-borda-forte bg-superficie px-4 py-2.5 text-sm font-medium hover:bg-superficie-sutil">
          Como contribuir
        </Link>
      </div>
    </Pagina>
  );
}

function Forma({ titulo, children, acao }: { titulo: string; children: ReactNode; acao: ReactNode }) {
  return (
    <div className="flex flex-col gap-3 rounded-xl border border-borda bg-superficie p-5 shadow-cartao">
      <h2 className="font-semibold">{titulo}</h2>
      <p className="flex-1 text-sm text-conteudo-sutil">{children}</p>
      <div>{acao}</div>
    </div>
  );
}

const ACAO =
  "inline-flex h-9 items-center rounded-md border border-borda-forte bg-superficie px-3 text-sm font-medium text-conteudo hover:bg-superficie-sutil";

export function Contribua() {
  const { autenticado } = useSessao();
  const { hash } = useLocation();
  useEffect(() => {
    if (hash) document.getElementById(hash.slice(1))?.scrollIntoView();
  }, [hash]);
  const [sugerindo, setSugerindo] = useState(false);
  const [copiado, setCopiado] = useState(false);
  const apoio = useQuery({
    queryKey: ["apoio", "config"],
    queryFn: () => chamar<ApoioConfig>("/apoios/config"),
  });

  function copiarLink() {
    navigator.clipboard?.writeText(window.location.origin).then(() => setCopiado(true));
  }

  return (
    <Pagina titulo="Contribua para o projeto">
      <p className="text-lg text-conteudo-sutil">
        O Gefi é feito por uma pessoa só, e cada ajuda conta. Não precisa
        saber programar: usar, contar o que achou e indicar já fazem diferença.
        E, se você programa,{" "}
        <a href="#desenvolvedores" className="font-medium text-marca underline">
          tem lugar para você também
        </a>
        .
      </p>

      <div className="grid gap-4 sm:grid-cols-2">
        <Forma
          titulo="Envie uma sugestão"
          acao={
            autenticado ? (
              <button type="button" className={ACAO} onClick={() => setSugerindo(true)}>
                Escrever sugestão
              </button>
            ) : (
              <Link to="/#contato" className={ACAO}>
                Escrever para nós
              </Link>
            )
          }
        >
          Uma ideia, algo confuso, um recurso que faz falta. É daí que sai boa
          parte das novidades.
        </Forma>

        <Forma
          titulo="Reporte um problema"
          acao={
            <Link to={autenticado ? "/contas" : "/#contato"} className={ACAO}>
              {autenticado ? "Ir para o app" : "Contar o problema"}
            </Link>
          }
        >
          Viu algo errado? Dentro do app, o botão “Reportar problema” no canto da
          tela já manda junto o que é preciso para entender o que houve.
        </Forma>

        <Forma
          titulo="Indique para alguém"
          acao={
            <button type="button" className={ACAO} onClick={copiarLink}>
              {copiado ? "Link copiado" : "Copiar o link do Gefi"}
            </button>
          }
        >
          Conhece uma casa, república ou grupo que vive se enrolando com as
          contas? Mande o Gefi para eles.
        </Forma>

        <Forma
          titulo="Teste os exemplos"
          acao={
            <Link to="/#exemplos" className={ACAO}>
              Abrir um exemplo
            </Link>
          }
        >
          Experimente o Gefi como casal, república ou time, sem criar conta, e
          conte o que achou.
        </Forma>

        {apoio.data?.habilitado && (
          <Forma
            titulo="Apoie financeiramente"
            acao={
              <Link to={autenticado ? "/apoiar" : "/entrar"} className={ACAO_PRINCIPAL}>
                {autenticado ? "Apoiar o Gefi" : "Entrar para apoiar"}
              </Link>
            }
          >
            Servidor, domínio e e-mail têm custo. Qualquer valor por Pix ajuda, e quem
            apoia ganha selo, conquistas e um lugar no mural abaixo.
          </Forma>
        )}

      </div>

      {apoio.data?.habilitado && <Mural />}

      <Desenvolvedores />

      {sugerindo && <EnviarSugestao aoFechar={() => setSugerindo(false)} />}
    </Pagina>
  );
}

const STACK = ["Python", "FastAPI", "SQLAlchemy", "PostgreSQL", "React", "TypeScript", "Tailwind", "Docker"];

const FRENTES = [
  { titulo: "Open Finance", texto: "Trazer os lançamentos direto do banco, com consentimento." },
  { titulo: "Análises e IA", texto: "Previsão de gastos do mês, padrões nos lançamentos e o MCP do Gefi." },
  { titulo: "Experiência", texto: "Acessibilidade, celular e a sensação de usar o app no dia a dia." },
  { titulo: "Qualidade", texto: "Testes, desempenho e segurança: revisar é tão útil quanto escrever." },
];

function Desenvolvedores() {
  return (
    <section
      id="desenvolvedores"
      aria-labelledby="titulo-desenvolvedores"
      className="flex scroll-mt-6 flex-col gap-4 rounded-xl border border-marca/40 bg-superficie p-6 shadow-cartao"
    >
      <div className="flex flex-col gap-2">
        <h2 id="titulo-desenvolvedores" className="text-2xl font-semibold tracking-tight">
          Desenvolvedores: venham construir junto
        </h2>
        <p className="text-conteudo-sutil">
          O Gefi é um projeto real, em produção, com testes, deploy automático e
          decisões de arquitetura documentadas no código. É um bom lugar para
          aprender, mostrar trabalho e mexer em algo que as pessoas usam.
        </p>
      </div>

      <ul aria-label="Tecnologias" className="flex flex-wrap gap-1.5">
        {STACK.map((t) => (
          <li key={t} className="rounded-full bg-fundo-sutil px-2.5 py-1 text-xs text-conteudo-sutil">
            {t}
          </li>
        ))}
      </ul>

      <div className="grid gap-3 sm:grid-cols-2">
        {FRENTES.map((f) => (
          <div key={f.titulo} className="rounded-lg border border-borda p-4">
            <h3 className="text-sm font-semibold">{f.titulo}</h3>
            <p className="mt-1 text-sm text-conteudo-sutil">{f.texto}</p>
          </div>
        ))}
      </div>

      <p className="text-sm text-conteudo-sutil">
        Quer participar? Conte quem você é e no que gostaria de ajudar: qualquer
        nível de experiência é bem-vindo.
      </p>
      <div className="flex flex-wrap gap-2">
        <Link to="/#contato" className={ACAO_PRINCIPAL}>
          Quero ajudar
        </Link>
        <a href={LINKEDIN} target="_blank" rel="noopener noreferrer" className={ACAO}>
          Falar no LinkedIn
        </a>
        {REPOSITORIO_URL && (
          <a href={REPOSITORIO_URL} target="_blank" rel="noopener noreferrer" className={ACAO}>
            Ver o repositório
          </a>
        )}
      </div>
    </section>
  );
}

const ACAO_PRINCIPAL =
  "inline-flex h-9 items-center rounded-md bg-marca px-3 text-sm font-medium text-marca-conteudo hover:bg-marca-forte";

function Mural() {
  const mural = useQuery({
    queryKey: ["apoio", "mural"],
    queryFn: () => chamar<ApoiadorMural[]>("/apoios/mural"),
  });
  const pessoas = mural.data ?? [];

  return (
    <section aria-labelledby="titulo-mural" className="flex flex-col gap-3">
      <h2 id="titulo-mural" className="text-xl font-semibold tracking-tight">
        Quem apoia o Gefi
      </h2>
      {pessoas.length === 0 ? (
        <p className="text-sm text-conteudo-sutil">
          Ninguém ainda. O primeiro nome deste mural pode ser o seu.
        </p>
      ) : (
        <ul className="flex flex-wrap gap-2">
          {pessoas.map((p, i) => (
            <li
              key={`${p.nome}-${i}`}
              title={`Apoia desde ${new Date(`${p.desde}T12:00:00`).toLocaleDateString("pt-BR")}`}
              className="flex items-center gap-2 rounded-full border border-borda bg-superficie px-3 py-1.5 text-sm"
            >
              {p.nome}
              <SeloApoio nivel={p.nivel} />
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
