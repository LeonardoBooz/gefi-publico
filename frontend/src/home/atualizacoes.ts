/**
 * O que mudou no Gefi, escrito para quem usa.
 *
 * Curado à mão, e não gerado dos commits: "Deploy aceita host como
 * Variables" é verdade e não diz nada a quem usa o produto. Uma entrada
 * por entrega que alguém de fora perceberia; a mais recente primeiro.
 */
export type Atualizacao = {
  /** yyyy-mm-dd */
  data: string;
  titulo: string;
  itens: string[];
};

export const ATUALIZACOES: Atualizacao[] = [
  {
    data: "2026-12-13",
    titulo: "Alertas, fechamento do mês e o Gefi para empresas",
    itens: [
      "Alertas para as datas que importam: aniversários, faturas, viagens e impostos, com modelos prontos, tarefas e dinheiro guardado em projeto.",
      "Fatura paga reconhecida no extrato e todos os alertas no Google Agenda.",
      "Fechamento do mês guiado: pendências, comparação com os meses anteriores e uma nota para o futuro.",
      "Comentários, reações e @menções em lançamentos, decisões e projetos.",
      "Retrospectiva “Seu ano no Gefi” e convite com níveis por quem você traz.",
      "Empresas: domínio verificado, aprovação de contas, acesso a caixas em lote, conta pessoal e corporativa vinculadas e API com chaves.",
    ],
  },
  {
    data: "2026-12-12",
    titulo: "Painel do ano, plano e notificações",
    itens: [
      "Painel anual como tela inicial: o que passou e aonde o seu ritmo leva até dezembro.",
      "Plano do ano por categoria, com aviso quando o ritmo passa do previsto, e simulador “e se…”.",
      "Notificações no sino, por e-mail e no celular.",
      "Modo Categorizar com sugestão pelo histórico, progresso e conquistas.",
    ],
  },
  {
    data: "2026-12-10",
    titulo: "Caixas, depósitos, cofre e exemplos para experimentar",
    itens: [
      "Conta pessoal para cada pessoa e caixas compartilhados com papéis e contribuição mensal.",
      "Depósitos (CDB, poupança, caixinha) com aportes e resgates reconhecidos no extrato.",
      "Cofre com anexos cifrados de ponta a ponta e importador do Nubank.",
      "Exemplos interativos na página inicial e respostas do Gefi por IA.",
    ],
  },
  {
    data: "2026-12-09",
    titulo: "Importar extrato e entrar com o Google",
    itens: [
      "Importação do extrato da Ailos em OFX ou CSV, com conferência antes de gravar.",
      "O mesmo arquivo, ou o mesmo lançamento vindo de outro arquivo, não entra duas vezes.",
      "Entrar e criar conta com o Google.",
      "As categorias prontas (Alimentação, Moradia, Salário…) aparecem em toda conta nova.",
    ],
  },
  {
    data: "2026-09-24",
    titulo: "Categorias, filtros e projetos",
    itens: [
      "Categorias de lançamento, com as prontas do sistema e as que cada conta cria.",
      "Filtros por conta, período e categoria, com o total do recorte.",
      "Concluir um projeto apontando um lançamento que já existe.",
      "Editor das regras de decisão de cada conta.",
      "Troca de senha e lista de dispositivos conectados no perfil.",
    ],
  },
  {
    data: "2026-09-23",
    titulo: "Primeira versão",
    itens: [
      "Contas compartilhadas, com convite e papéis para cada membro.",
      "Projetos: dinheiro guardado para um objetivo, separado do saldo livre.",
      "Decisões em grupo por votação, com regras que a conta escolhe.",
    ],
  },
];
