/**
 * Formatação de valores para leitura.
 *
 * A API devolve dinheiro como string decimal (`"1500.00"`), e não como
 * número, de propósito: `Numeric(15, 5)` no Postgres não cabe num `number`
 * do JavaScript sem risco de arredondamento. Aqui só convertemos na hora
 * de exibir — nunca para calcular.
 */

const MOEDA = new Intl.NumberFormat("pt-BR", {
  style: "currency",
  currency: "BRL",
});

const DATA = new Intl.DateTimeFormat("pt-BR", {
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
});

const DATA_HORA = new Intl.DateTimeFormat("pt-BR", {
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
});

export function moeda(valor: string | number): string {
  return MOEDA.format(Number(valor));
}

/** Com sinal explícito, para lançamentos: `+ R$ 10,00` / `- R$ 10,00`. */
export function moedaComSinal(valor: string | number, credito: boolean) {
  const absoluto = MOEDA.format(Math.abs(Number(valor)));
  return `${credito ? "+" : "−"} ${absoluto}`;
}

export function data(iso: string): string {
  return DATA.format(new Date(iso));
}

export function dataHora(iso: string): string {
  return DATA_HORA.format(new Date(iso));
}

/** "há 5 minutos", "há 2 dias" — para último acesso e afins. */
export function desde(iso: string): string {
  const segundos = (Date.now() - new Date(iso).getTime()) / 1000;
  const relativo = new Intl.RelativeTimeFormat("pt-BR", { numeric: "auto" });

  const escalas: [Intl.RelativeTimeFormatUnit, number][] = [
    ["second", 60],
    ["minute", 60],
    ["hour", 24],
    ["day", 30],
    ["month", 12],
  ];

  let quantidade = segundos;
  for (const [unidade, limite] of escalas) {
    if (Math.abs(quantidade) < limite) {
      return relativo.format(-Math.round(quantidade), unidade);
    }
    quantidade /= limite;
  }
  return relativo.format(-Math.round(quantidade), "year");
}
