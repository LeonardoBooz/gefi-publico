/**
 * Os tutoriais do Gefi: roteiro em texto, falado pelo próprio Gefi.
 *
 * Texto primeiro. Cada passo é uma fala completa que se entende sozinha,
 * lida no balão do tour ou na aba Tutoriais, sem depender de som nem de ver
 * a tela. A narração vem depois: quando existir, entra em `narracao` (o
 * caminho do áudio, em `public/narracao/`) e o tour toca junto do texto,
 * que continua sendo a legenda. Áudio que falha ou não existe não muda nada.
 *
 * `alvo` é o valor de um `data-tutorial` na interface. Se o alvo não
 * estiver na tela (celular com o menu fechado, conta sem dados), o passo
 * aparece centralizado, sem destaque: a fala precisa fazer sentido assim.
 *
 * Esta é a primeira leva, só o essencial. Novos tutoriais entram aqui.
 */
import type { Pose } from "../ui/Marca";

export type Passo = {
  titulo: string;
  fala: string;
  alvo?: string;
  /** Rota onde o passo acontece, se for diferente da anterior. */
  rota?: string;
  pose?: Pose;
  /** Futuro: arquivo da narração deste passo. */
  narracao?: string;
};

export type Tutorial = {
  id: string;
  titulo: string;
  resumo: string;
  tema: "Começo" | "Dia a dia" | "Planejamento" | "Em grupo";
  /** Onde o tour começa. */
  rota: string;
  /** Termos que a busca da aba também aceita. */
  palavras: string[];
  passos: Passo[];
};

export const TUTORIAIS: Tutorial[] = [
  {
    id: "primeiros-passos",
    titulo: "Conhecendo o Gefi",
    resumo: "Um passeio rápido pelo painel, pelo menu e por onde pedir ajuda.",
    tema: "Começo",
    rota: "/painel",
    palavras: ["início", "tour", "menu", "painel", "ajuda", "começar"],
    passos: [
      {
        titulo: "Oi, eu sou o Gefi!",
        fala: "Vou te mostrar o essencial em um minuto. Dá para avançar com as setas do teclado e sair quando quiser com Esc.",
        pose: "saudacao",
      },
      {
        titulo: "O painel do ano",
        alvo: "menu-painel",
        fala: "Esta é a tela inicial. Em vez de olhar só o mês, ela mostra o ano inteiro: o que já passou e aonde o seu ritmo leva até dezembro.",
        pose: "apresentando",
      },
      {
        titulo: "Os números que importam",
        alvo: "painel-indicadores",
        fala: "Aqui ficam quanto entrou, quanto saiu, quanto sobrou e o saldo esperado para o fim do ano. Os valores acompanham as contas escolhidas logo acima.",
        pose: "apresentando",
      },
      {
        titulo: "Quais contas entram na conta",
        alvo: "painel-contas",
        fala: "Você pode ver tudo junto ou só uma conta: a sua pessoal, a da casa, a da viagem. Toque nos nomes para escolher.",
        pose: "ideia",
      },
      {
        titulo: "Suas finanças e as compartilhadas",
        alvo: "menu-contas",
        fala: "Minhas finanças é a sua conta pessoal, que só você vê. Em Compartilhadas ficam os caixas que você divide com outras pessoas.",
        pose: "apresentando",
      },
      {
        titulo: "Avisos no sino",
        alvo: "sino",
        fala: "Menções, alertas de datas e o ritmo do plano chegam aqui. Você escolhe o que também vai por e-mail ou para o celular.",
        pose: "ideia",
      },
      {
        titulo: "Pergunte para mim",
        alvo: "perguntar-gefi",
        fala: "Ficou com dúvida sobre o seu dinheiro? Pergunte em português, tipo \"quanto gastei com mercado este ano?\". Eu respondo com os seus números.",
        pose: "afirmativo",
      },
      {
        titulo: "Pronto!",
        alvo: "menu-tutoriais",
        fala: "Esse é o básico. Os outros tutoriais, e este de novo, ficam na aba Tutoriais, com busca para achar um assunto específico.",
        pose: "afirmativo",
      },
    ],
  },
  {
    id: "lancar-e-categorizar",
    titulo: "Lançar e categorizar",
    resumo: "Registrar um gasto ou uma entrada, filtrar e dar categoria ao que chegou sem.",
    tema: "Dia a dia",
    rota: "/transacoes",
    palavras: ["lançamento", "gasto", "despesa", "receita", "entrada", "categoria", "transação", "filtro"],
    passos: [
      {
        titulo: "Transações",
        fala: "Aqui ficam todos os lançamentos das contas em que você participa, do mais novo para o mais antigo.",
        pose: "apresentando",
      },
      {
        titulo: "Lançar",
        alvo: "transacoes-lancar",
        fala: "Para registrar um gasto ou uma entrada, use Lançar. Escolha a conta, o valor, a data e, se quiser, a categoria. Dá para corrigir depois.",
        pose: "ideia",
      },
      {
        titulo: "Filtrar",
        alvo: "transacoes-filtros",
        fala: "Os filtros recortam por conta, período e categoria. O total do recorte aparece logo abaixo, útil para saber quanto foi com mercado no mês.",
        pose: "apresentando",
      },
      {
        titulo: "Categorizar em sequência",
        alvo: "transacoes-categorizar",
        fala: "Lançamentos importados chegam sem categoria. O modo Categorizar mostra um por vez, com a minha sugestão pelo seu histórico: é só tocar e vem o próximo.",
        pose: "afirmativo",
      },
    ],
  },
  {
    id: "importar-extrato",
    titulo: "Importar o extrato do banco",
    resumo: "Trazer os lançamentos do banco em OFX ou CSV, sem duplicar o que já existe.",
    tema: "Dia a dia",
    rota: "/importar",
    palavras: ["extrato", "banco", "ofx", "csv", "nubank", "ailos", "arquivo", "importação"],
    passos: [
      {
        titulo: "Importar",
        fala: "Em vez de digitar tudo, você pode trazer o extrato do banco. Eu reconheço o que já foi lançado e não duplico nada.",
        pose: "apresentando",
      },
      {
        titulo: "De onde vem",
        alvo: "importar-origem",
        fala: "Escolha para qual conta os lançamentos vão e de qual banco é o arquivo. Hoje eu leio Ailos e Nubank.",
        pose: "ideia",
      },
      {
        titulo: "O arquivo",
        alvo: "importar-arquivo",
        fala: "Baixe o extrato no aplicativo do banco, em OFX ou CSV, e escolha o arquivo aqui. Antes de gravar, eu mostro tudo para você conferir.",
        pose: "apresentando",
      },
      {
        titulo: "Depois de importar",
        fala: "Os lançamentos entram sem categoria. Passe no modo Categorizar, em Transações, para eu conseguir mostrar para onde o dinheiro está indo.",
        pose: "afirmativo",
      },
    ],
  },
  {
    id: "caixa-compartilhado",
    titulo: "Dividir as contas com alguém",
    resumo: "Criar um caixa compartilhado para a casa, a viagem ou a república e convidar as pessoas.",
    tema: "Em grupo",
    rota: "/contas",
    palavras: ["caixa", "compartilhada", "convite", "convidar", "membro", "casa", "república", "viagem", "dividir"],
    passos: [
      {
        titulo: "Caixas compartilhados",
        fala: "Um caixa compartilhado é uma conta que várias pessoas veem igual: o mesmo saldo, os mesmos lançamentos, as mesmas decisões.",
        pose: "apresentando",
      },
      {
        titulo: "Criar um caixa",
        alvo: "contas-nova",
        fala: "Use Nova compartilhada, dê um nome, como \"Casa\" ou \"Viagem para a praia\", e defina se há contribuição mensal.",
        pose: "ideia",
      },
      {
        titulo: "Convidar",
        fala: "Dentro do caixa, na parte de membros, você convida pelo apelido ou pelo e-mail. Cada pessoa tem um papel: administrador, tesoureiro ou membro.",
        pose: "saudacao",
      },
      {
        titulo: "Quem lança e quem paga",
        fala: "Todos contribuem; quem pode lançar o administrador decide. Contribuições aparecem para todo mundo, então ninguém precisa cobrar ninguém.",
        pose: "afirmativo",
      },
    ],
  },
  {
    id: "planejar-e-fechar",
    titulo: "Planejar o ano e fechar o mês",
    resumo: "Definir quanto quer gastar por categoria e fazer o fechamento no fim de cada mês.",
    tema: "Planejamento",
    rota: "/painel",
    palavras: ["plano", "orçamento", "meta", "fechamento", "mês", "previsão", "planejar"],
    passos: [
      {
        titulo: "Planejar",
        alvo: "painel-planejar",
        fala: "No planejamento você diz quanto pretende gastar por categoria no ano. Eu aviso quando o ritmo passar do previsto, antes de virar problema.",
        pose: "ideia",
      },
      {
        titulo: "Os gráficos",
        alvo: "painel-graficos",
        fala: "Barras cheias são meses que já passaram; tracejadas são a previsão pelo seu ritmo. Passe o mouse ou toque num mês para ver os detalhes.",
        pose: "apresentando",
      },
      {
        titulo: "Fechar o mês",
        alvo: "painel-fechar",
        fala: "No fim do mês, o fechamento junta o que falta: lançamentos sem categoria, contribuições em aberto e a comparação com os meses anteriores.",
        pose: "afirmativo",
      },
    ],
  },
];

export function tutorialPorId(id: string): Tutorial | undefined {
  return TUTORIAIS.find((t) => t.id === id);
}

/** Sem acentos e em minúsculas: "lançamento" acha "lancamento" e vice-versa. */
export function normalizar(texto: string): string {
  return texto.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
}

/**
 * Busca da aba: título, resumo, palavras e as falas de cada passo. Todos os
 * termos digitados precisam aparecer (E, não OU), em qualquer ordem.
 */
export function buscar(consulta: string): Tutorial[] {
  const termos = normalizar(consulta).split(/\s+/).filter(Boolean);
  if (termos.length === 0) return TUTORIAIS;
  return TUTORIAIS.filter((t) => {
    const texto = normalizar(
      [t.titulo, t.resumo, t.tema, ...t.palavras, ...t.passos.flatMap((p) => [p.titulo, p.fala])].join(" "),
    );
    return termos.every((termo) => texto.includes(termo));
  });
}
