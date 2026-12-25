import { useMutation } from "@tanstack/react-query";
import { type FormEvent, useEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";

import { chamar } from "../api/cliente";
import { mensagemDoErro, useSessao } from "../autenticacao/useSessao";
import { data as formatarData, moeda } from "../formato";
import { useTema } from "../tema";
import { Alerta } from "../ui/Alerta";
import { Botao } from "../ui/Botao";
import { Campo } from "../ui/Campo";
import {
  IconeBalao,
  IconeBanco,
  IconeCheque,
  IconeCofre,
  IconeContas,
  IconeDecisoes,
  IconeEscudo,
  IconeFaisca,
  IconeImportar,
  IconeLua,
  IconeMembros,
  IconePainel,
  IconeProjetos,
  IconeSino,
  IconeSol,
} from "../ui/Icones";
import { GefiDiz, Marca, Mascote } from "../ui/Marca";
import { Exemplos } from "../exemplos/Exemplos";
import { ATUALIZACOES } from "./atualizacoes";
import { Contador, Revelar, atraso } from "../ui/Movimento";

const LINKEDIN = "https://www.linkedin.com/in/leonardo-booz/";

/**
 * Porta de entrada: o que é o Gefi, o que mudou, e como falar com quem faz.
 *
 * As imagens são capturas reais dos exemplos interativos (public/vitrine),
 * nos dois temas.
 *
 * Fica fora do portão de sessão. Quem já está logado vê "Abrir o Gefi" no
 * lugar de "Entrar" — mandar direto para dentro tiraria de quem usa o
 * único caminho para ler as atualizações.
 */
export function Home() {
  const { autenticado } = useSessao();
  const { hash } = useLocation();

  // Vindo de outra página com "/#exemplos", o navegador não rola sozinho:
  // a seção ainda não existia quando a URL mudou.
  useEffect(() => {
    if (hash) document.getElementById(hash.slice(1))?.scrollIntoView();
  }, [hash]);

  return (
    <div className="min-h-dvh bg-fundo text-conteudo">
      <Cabecalho autenticado={autenticado} />

      <main className="mx-auto flex max-w-6xl flex-col gap-24 px-4 pb-20 sm:px-8">
        <Apresentacao autenticado={autenticado} />
        <Exemplos />
        <Destaques />
        <Recursos />
        <Atualizacoes />
        <Contato />
      </main>

      <footer className="border-t border-borda py-6 text-center text-xs text-conteudo-fraco">
        <nav className="mb-2 flex justify-center gap-4">
          <Link to="/sobre" className="underline hover:text-conteudo">Sobre nós</Link>
          <Link to="/contribua" className="underline hover:text-conteudo">Contribua para o projeto</Link>
        </nav>
        Gefi — Gestor Financeiro · feito por{" "}
        <a href={LINKEDIN} target="_blank" rel="noopener noreferrer" className="underline hover:text-conteudo">
          Leonardo Booz
        </a>
      </footer>
    </div>
  );
}

function Cabecalho({ autenticado }: { autenticado: boolean }) {
  const { tema, alternar } = useTema();

  return (
    <header className="mx-auto flex max-w-6xl items-center justify-between gap-3 px-4 py-5 sm:px-8">
      <Marca />
      <nav className="flex items-center gap-1 sm:gap-2">
        <Link to="/sobre" className="hidden rounded-md px-3 py-2 text-sm text-conteudo-sutil hover:text-conteudo sm:block">
          Sobre nós
        </Link>
        <Link to="/contribua" className="hidden rounded-md px-3 py-2 text-sm text-conteudo-sutil hover:text-conteudo md:block">
          Contribua
        </Link>
        <a href="#atualizacoes" className="hidden rounded-md px-3 py-2 text-sm text-conteudo-sutil hover:text-conteudo sm:block">
          Atualizações
        </a>
        <a href="#contato" className="hidden rounded-md px-3 py-2 text-sm text-conteudo-sutil hover:text-conteudo sm:block">
          Contato
        </a>
        <button
          type="button"
          onClick={alternar}
          aria-label={tema === "claro" ? "Usar modo escuro" : "Usar modo claro"}
          className="rounded-md p-2 text-conteudo-sutil hover:bg-fundo-sutil hover:text-conteudo"
        >
          {tema === "claro" ? <IconeLua /> : <IconeSol />}
        </button>
        {autenticado ? (
          <LinkBotao para="/painel">Abrir o Gefi</LinkBotao>
        ) : (
          <LinkBotao para="/entrar" variante="secundario">
            Entrar
          </LinkBotao>
        )}
      </nav>
    </header>
  );
}

function Apresentacao({ autenticado }: { autenticado: boolean }) {
  return (
    <section className="flex flex-col items-center gap-12 pt-8 text-center sm:pt-14">
      <div className="flex max-w-3xl flex-col items-center gap-5">
        <span className="entrar inline-flex items-center gap-2 rounded-full border border-folha/30 bg-folha-fraca px-3 py-1 text-xs font-semibold text-folha">
          <span className="relative flex size-1.5">
            <span className="absolute inset-0 animate-ping rounded-full bg-folha opacity-60 motion-reduce:hidden" />
            <span className="size-1.5 rounded-full bg-folha" />
          </span>
          Pessoal, compartilhado e agora para empresas
        </span>
        <h1 className="entrar text-4xl font-extrabold tracking-tight sm:text-6xl" style={atraso(90)}>
          Organize hoje.
          <br />
          <span className="relative whitespace-nowrap text-marca">
            Construa o seu amanhã.
            {/* O traço verde da folha do Gefi, sob a promessa. */}
            <svg aria-hidden="true" viewBox="0 0 300 12" preserveAspectRatio="none" className="desenhar absolute -bottom-2 left-0 h-3 w-full text-folha-viva" style={atraso(700)}>
              <path pathLength={1} d="M2 9 C 80 2, 200 2, 298 7" fill="none" stroke="currentColor" strokeWidth="5" strokeLinecap="round" />
            </svg>
          </span>
        </h1>
        <p className="entrar max-w-2xl text-lg text-conteudo-sutil" style={atraso(180)}>
          O Gefi junta o seu dinheiro e o que você divide com outras pessoas: a casa, a viagem, a república, a
          equipe. Planeje o ano, guarde para o que importa, decida em grupo e feche o mês sem planilha.
        </p>
        <div className="entrar flex flex-wrap justify-center gap-3" style={atraso(270)}>
          {autenticado ? (
            <LinkBotao para="/painel">Abrir o Gefi</LinkBotao>
          ) : (
            <>
              <LinkBotao para="/cadastrar">Criar conta grátis</LinkBotao>
              <a
                href="#exemplos"
                className="inline-flex h-10 items-center justify-center rounded-md border border-borda-forte bg-superficie px-4 text-sm font-medium text-conteudo transition-[background-color,transform] duration-200 hover:-translate-y-0.5 hover:bg-superficie-sutil active:scale-[0.97]"
              >
                Ver um exemplo funcionando
              </a>
            </>
          )}
        </div>
      </div>

      <div className="entrar relative w-full" style={atraso(380)}>
        {/* Brilho atrás da janela: dá profundidade sem competir com a tela. */}
        <div
          aria-hidden="true"
          className="derivar absolute inset-x-[8%] -top-6 bottom-8 -z-0 rounded-[3rem] bg-[radial-gradient(closest-side,var(--gefi-realce),transparent)] opacity-30 blur-3xl"
        />
        <div aria-hidden="true" className="derivar absolute -top-10 right-[12%] h-40 w-56 rounded-full bg-folha-viva/30 blur-3xl" style={atraso(-6000)} />
        <div className="relative">
          <Janela tela="painel" endereco="gefi.app/painel" prioridade alt="Painel do ano do Gefi: entradas, saídas, saldo e plano por categoria" />
        </div>

        {/* O Gefi apresentando o próprio painel, apoiado na quina da janela. */}
        <Mascote
          pose="apresentando"
          exibido={240}
          prioridade
          alt="O Gefi, mascote do Gestor Financeiro"
          className="mascote-vivo absolute -right-6 -top-36 hidden w-56 drop-shadow-xl lg:block xl:-right-16 xl:w-60"
          style={atraso(900)}
        />

        <div className="saltar absolute -left-3 top-[18%] hidden w-72 -rotate-2 text-left md:block lg:-left-10" style={atraso(1100)}>
          <div className="boiar rounded-xl border border-borda bg-superficie p-3 shadow-xl">
            <GefiDiz humor="ideia" titulo="Faltam 5 dias para o aniversário da mãe">
              R$ 250 previstos e 1 de 3 tarefas feitas. Quer começar a guardar?
            </GefiDiz>
          </div>
        </div>

        <div className="saltar absolute -right-3 bottom-[14%] hidden w-64 rotate-2 text-left md:block lg:-right-10" style={atraso(1300)}>
          <div className="boiar rounded-xl border border-borda bg-superficie p-4 shadow-xl" style={atraso(-2500)}>
            <p className="text-xs font-medium uppercase tracking-wide text-conteudo-fraco">Novembro fechado</p>
            <p className="mt-1 text-2xl font-semibold text-sucesso">
              + <Contador valor={1601.5} formatar={moeda} />
            </p>
            <p className="mt-1 text-xs text-conteudo-sutil">Alimentação R$ 278 abaixo da média dos 3 meses anteriores.</p>
          </div>
        </div>
      </div>
    </section>
  );
}

type Tela = "painel" | "alertas" | "fechamento" | "categorizar";

/**
 * Captura real do Gefi numa moldura de janela.
 *
 * As imagens saem dos exemplos interativos (pessoas fictícias) e existem
 * nos dois temas: a que aparece acompanha o tema escolhido na página. São
 * WebP de ~55 KB, fora do cache do app instalado (só a casca vai para lá).
 */
function Janela({ tela, endereco, alt, prioridade = false }: {
  tela: Tela; endereco: string; alt: string; prioridade?: boolean;
}) {
  const comum = {
    width: 1600,
    height: 868,
    alt,
    loading: prioridade ? ("eager" as const) : ("lazy" as const),
    decoding: "async" as const,
    className: "block h-auto w-full",
  };
  return (
    <figure className="overflow-hidden rounded-xl border border-borda-forte bg-superficie shadow-2xl ring-1 ring-black/5">
      <div aria-hidden="true" className="flex items-center gap-2 border-b border-borda bg-superficie-sutil px-4 py-2.5">
        <span className="size-2.5 rounded-full bg-[#ff5f57]" />
        <span className="size-2.5 rounded-full bg-[#febc2e]" />
        <span className="size-2.5 rounded-full bg-[#28c840]" />
        <span className="mx-auto rounded-md bg-fundo px-3 py-0.5 text-[0.7rem] text-conteudo-fraco">{endereco}</span>
        <span className="w-10" />
      </div>
      <img src={`/vitrine/${tela}-claro.webp`} {...comum} className={`${comum.className} escuro:hidden`} />
      <img src={`/vitrine/${tela}-escuro.webp`} {...comum} alt="" aria-hidden="true" className={`${comum.className} hidden escuro:block`} />
    </figure>
  );
}

const DESTAQUES: { tela: Tela; rotulo: string; titulo: string; texto: string; pontos: string[] }[] = [
  {
    tela: "alertas",
    rotulo: "Alertas",
    titulo: "As datas que importam, com o dinheiro pronto no dia",
    texto:
      "Aniversário de casamento, IPVA, a fatura do cartão. O Gefi avisa com antecedência, sugere quanto guardar por mês e acompanha as tarefas até lá.",
    pontos: [
      "Modelos prontos: aniversário, fatura, viagem, imposto, assinatura",
      "Fatura paga reconhecida sozinha no extrato",
      "Tudo no Google Agenda, que se atualiza sozinho",
    ],
  },
  {
    tela: "fechamento",
    rotulo: "Fechamento do mês",
    titulo: "Feche o mês em minutos, não numa tarde de domingo",
    texto:
      "Uma lista do que falta (lançamentos sem categoria, depósitos sem atualizar, contribuições em aberto) e o mês comparado com a média dos anteriores.",
    pontos: [
      "Pendências com o atalho para resolver cada uma",
      "Para onde foi o dinheiro, categoria por categoria",
      "Uma nota para o você de daqui a um ano",
    ],
  },
  {
    tela: "categorizar",
    rotulo: "Categorizar",
    titulo: "Categorizar virou um joguinho rápido",
    texto:
      "Um lançamento por vez, com a sugestão aprendida do seu histórico. Progresso do mês, sequência e conquistas para quem deixa tudo em dia.",
    pontos: ["Sugestão pelo que você já categorizou", "Conquistas e progresso por mês", "Importe o extrato e categorize em seguida"],
  },
];

function Destaques() {
  return (
    <section aria-label="Destaques" className="flex flex-col gap-20">
      {DESTAQUES.map((d, i) => (
        <article key={d.tela} className="grid items-center gap-8 md:grid-cols-[1fr_1.35fr] md:gap-12">
          <Revelar como={i % 2 ? "direita" : "esquerda"} className={`flex flex-col gap-4 ${i % 2 ? "md:order-2" : ""}`}>
            <span className="inline-flex items-center gap-2 text-sm font-bold uppercase tracking-wide text-folha">
              <span className="h-0.5 w-6 rounded-full bg-folha" />
              {d.rotulo}
            </span>
            <h2 className="text-2xl font-semibold tracking-tight sm:text-3xl">{d.titulo}</h2>
            <p className="text-conteudo-sutil">{d.texto}</p>
            <ul className="flex flex-col gap-2 text-sm">
              {d.pontos.map((p, k) => (
                <Revelar as="li" key={p} atraso={250 + k * 90} className="flex items-start gap-2">
                  <IconeCheque className="mt-0.5 shrink-0 text-sucesso" />
                  {p}
                </Revelar>
              ))}
            </ul>
          </Revelar>
          <Revelar como="escala" atraso={120} className={i % 2 ? "md:order-1" : ""}>
            <div className="transition-transform duration-500 ease-[var(--gefi-curva)] hover:-translate-y-1 hover:rotate-[-0.4deg]">
              <Janela tela={d.tela} endereco={`gefi.app/${d.tela}`} alt={`Tela de ${d.rotulo.toLowerCase()} do Gefi`} />
            </div>
          </Revelar>
        </article>
      ))}
    </section>
  );
}

const RECURSOS = [
  { Icone: IconePainel, titulo: "Painel do ano", texto: "O que passou e aonde o seu ritmo leva até dezembro, com plano por categoria e simulador “e se…”." },
  { Icone: IconeContas, titulo: "Caixas compartilhados", texto: "Todo mundo vê o mesmo saldo. Papéis de administrador, tesoureiro e membro, e contribuição mensal." },
  { Icone: IconeProjetos, titulo: "Projetos", texto: "Dinheiro guardado para um objetivo sai do saldo livre e continua visível até a compra." },
  { Icone: IconeDecisoes, titulo: "Decisões em grupo", texto: "Votação por ordem de preferência. A opção vencedora pode virar projeto sozinha." },
  { Icone: IconeSino, titulo: "Alertas e avisos", texto: "Datas importantes, ritmo do plano e menções no sino, por e-mail e no celular." },
  { Icone: IconeBalao, titulo: "Conversas", texto: "Comentários, reações e @menções em lançamentos, decisões e projetos." },
  { Icone: IconeBanco, titulo: "Depósitos", texto: "CDB, poupança, caixinha: aportes e resgates reconhecidos no extrato, com rendimento." },
  { Icone: IconeImportar, titulo: "Importar extrato", texto: "Ailos e Nubank em OFX ou CSV. O que já foi lançado é reconhecido e não duplica." },
  { Icone: IconeCofre, titulo: "Cofre", texto: "Comprovantes e documentos cifrados de ponta a ponta, anexados ao que importa." },
  { Icone: IconeFaisca, titulo: "Pergunte ao Gefi", texto: "Respostas sobre o seu dinheiro em português, a partir dos seus próprios números." },
  { Icone: IconeEscudo, titulo: "Para empresas", texto: "Domínio verificado, aprovação de contas, acesso a caixas em lote e API com chaves." },
  { Icone: IconeMembros, titulo: "Convide e suba de nível", texto: "Link pessoal de convite, níveis por quem você traz e ranking opcional." },
];

function Recursos() {
  return (
    <section aria-labelledby="titulo-recursos" className="flex flex-col gap-6">
      <Revelar className="flex flex-col gap-2">
        <h2 id="titulo-recursos" className="text-2xl font-bold tracking-tight sm:text-3xl">
          Tudo o que dá para fazer
        </h2>
        <p className="text-conteudo-sutil">Sozinho, em casa, com os amigos ou no trabalho.</p>
      </Revelar>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {RECURSOS.map(({ Icone, titulo, texto }, i) => (
          <Revelar
            key={titulo}
            como="escala"
            // Escalona por coluna e linha: a grade entra em onda diagonal.
            atraso={(i % 3) * 80 + Math.floor(i / 3) * 60}
            className="levantar group rounded-xl border border-borda bg-superficie p-5 shadow-cartao hover:border-marca/40"
          >
            <span className="grid size-10 place-items-center rounded-lg bg-marca-fraca text-marca transition-[transform,background-color,color] duration-300 ease-[var(--gefi-curva-mola)] group-hover:-rotate-6 group-hover:scale-115 group-hover:bg-marca group-hover:text-marca-conteudo">
              <Icone />
            </span>
            <h3 className="mt-3 font-semibold">{titulo}</h3>
            <p className="mt-1.5 text-sm text-conteudo-sutil">{texto}</p>
          </Revelar>
        ))}
      </div>
    </section>
  );
}

function Atualizacoes() {
  return (
    <section id="atualizacoes" aria-labelledby="titulo-atualizacoes" className="flex scroll-mt-6 flex-col gap-6">
      <h2 id="titulo-atualizacoes" className="text-2xl font-semibold tracking-tight">
        Atualizações
      </h2>
      <ol className="flex flex-col gap-4">
        {ATUALIZACOES.map((a, i) => (
          <Revelar
            as="li"
            key={a.data}
            atraso={Math.min(i, 3) * 70}
            className="levantar grid gap-2 rounded-xl border border-borda bg-superficie p-5 shadow-cartao sm:grid-cols-[8rem_1fr]"
          >
            <time dateTime={a.data} className="text-sm text-conteudo-fraco tabular-nums">
              {/* Meio-dia: a data pura seria lida como meia-noite UTC e
                  apareceria como o dia anterior no Brasil. */}
              {formatarData(`${a.data}T12:00:00`)}
            </time>
            <div>
              <h3 className="font-semibold">{a.titulo}</h3>
              <ul className="mt-2 flex flex-col gap-1 text-sm text-conteudo-sutil">
                {a.itens.map((item) => (
                  <li key={item} className="flex gap-2">
                    <span aria-hidden="true" className="text-conteudo-fraco">·</span>
                    {item}
                  </li>
                ))}
              </ul>
            </div>
          </Revelar>
        ))}
      </ol>
    </section>
  );
}

function Contato() {
  const [dados, setDados] = useState({ nome: "", email: "", mensagem: "", site: "" });

  const enviar = useMutation({
    mutationFn: () => chamar<{ enviado: boolean }>("/contato", { metodo: "POST", corpo: dados }),
  });

  function aoEnviar(evento: FormEvent) {
    evento.preventDefault();
    enviar.mutate();
  }

  const campo = (nome: keyof typeof dados) => ({
    value: dados[nome],
    onChange: (e: { target: { value: string } }) =>
      setDados((atual) => ({ ...atual, [nome]: e.target.value })),
  });

  return (
    <section id="contato" aria-labelledby="titulo-contato" className="grid scroll-mt-6 gap-8 md:grid-cols-[1fr_1.2fr]">
      <div className="flex flex-col gap-3">
        <Revelar como="escala">
          <Mascote pose="saudacao" exibido={128} className="flutuar size-32 -ml-2" />
        </Revelar>
        <h2 id="titulo-contato" className="text-2xl font-semibold tracking-tight">
          Entre em contato
        </h2>
        <p className="text-conteudo-sutil">
          Uma ideia, um problema, uma proposta de trabalho? A mensagem chega
          direto para mim, e eu respondo no seu e-mail.
        </p>
        <p className="text-conteudo-sutil">
          Também estou no{" "}
          <a href={LINKEDIN} target="_blank" rel="noopener noreferrer" className="font-medium text-marca underline">
            LinkedIn
          </a>
          .
        </p>
      </div>

      <div className="rounded-xl border border-borda bg-superficie p-6 shadow-cartao">
        {enviar.isSuccess ? (
          <Alerta tom="sucesso" titulo="Mensagem enviada">
            Obrigado por escrever! Respondo no e-mail que você informou.
          </Alerta>
        ) : (
          <form onSubmit={aoEnviar} className="flex flex-col gap-4">
            {enviar.isError && <Alerta tom="erro">{mensagemDoErro(enviar.error)}</Alerta>}

            <div className="grid gap-4 sm:grid-cols-2">
              <Campo rotulo="Nome" name="nome" autoComplete="name" required minLength={2} maxLength={80} {...campo("nome")} />
              <Campo rotulo="E-mail" type="email" name="email" autoComplete="email" required {...campo("email")} />
            </div>

            <label className="flex flex-col gap-1.5">
              <span className="text-sm font-medium text-conteudo">Mensagem</span>
              <textarea
                name="mensagem"
                required
                minLength={10}
                maxLength={2000}
                rows={5}
                {...campo("mensagem")}
                className="rounded-md border border-borda-forte bg-superficie px-3 py-2 text-sm text-conteudo placeholder:text-conteudo-fraco hover:border-conteudo-fraco"
              />
            </label>

            {/* Isca para robô: fora da tela e fora da ordem de tabulação.
                Gente não vê nem preenche; robô que preenche tudo se denuncia. */}
            <div aria-hidden="true" className="absolute -left-[9999px] h-px w-px overflow-hidden">
              <label>
                Site
                <input type="text" name="site" tabIndex={-1} autoComplete="off" {...campo("site")} />
              </label>
            </div>

            <Botao type="submit" carregando={enviar.isPending} className="self-start">
              Enviar mensagem
            </Botao>
          </form>
        )}
      </div>
    </section>
  );
}

/** Link com cara de botão, para navegação (o <Botao> é para ação). */
function LinkBotao({
  para,
  variante = "primario",
  children,
}: {
  para: string;
  variante?: "primario" | "secundario";
  children: React.ReactNode;
}) {
  return (
    <Link
      to={para}
      className={[
        "inline-flex h-10 items-center justify-center rounded-md border px-4 text-sm font-medium",
        "transition-[background-color,transform,box-shadow] duration-200 hover:-translate-y-0.5 active:scale-[0.97]",
        variante === "primario"
          ? "brilho border-transparent bg-marca text-marca-conteudo hover:bg-marca-forte hover:shadow-flutuante"
          : "border-borda-forte bg-superficie text-conteudo hover:bg-superficie-sutil",
      ].join(" ")}
    >
      {children}
    </Link>
  );
}
