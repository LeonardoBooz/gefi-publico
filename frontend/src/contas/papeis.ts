/**
 * Os três papéis de um caixa, como a interface os apresenta.
 *
 * Um lugar só para o nome e a frase de cada um: a tela de membros, o
 * convite e o convite recebido precisam dizer a mesma coisa.
 */
export type Papel = "administrador" | "tesoureiro" | "membro";

export const PAPEIS: { valor: Papel; rotulo: string; ajuda: string }[] = [
  {
    valor: "administrador",
    rotulo: "Administrador",
    ajuda: "Gere o caixa, as pessoas e as regras, e também cuida do dinheiro",
  },
  {
    valor: "tesoureiro",
    rotulo: "Tesoureiro",
    ajuda: "Lança entradas e saídas e cuida dos projetos",
  },
  {
    valor: "membro",
    rotulo: "Membro",
    ajuda: "Acompanha o caixa, propõe e vota nas decisões",
  },
];

export function rotuloDoPapel(papel: string | null | undefined): string {
  return PAPEIS.find((p) => p.valor === papel)?.rotulo ?? "Membro";
}

export function ajudaDoPapel(papel: string | null | undefined): string {
  return PAPEIS.find((p) => p.valor === papel)?.ajuda ?? "";
}
