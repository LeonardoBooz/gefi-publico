import type { ReactNode } from "react";

import { IconeAlerta, IconeCheque, IconeInfo } from "./Icones";

type Tom = "info" | "sucesso" | "atencao" | "erro";

const TONS: Record<Tom, { classe: string; Icone: typeof IconeInfo }> = {
  info: { classe: "bg-realce-fraco text-conteudo", Icone: IconeInfo },
  sucesso: { classe: "bg-sucesso-fraco text-conteudo", Icone: IconeCheque },
  atencao: { classe: "bg-alerta-fraco text-conteudo", Icone: IconeAlerta },
  erro: { classe: "bg-perigo-fraco text-conteudo", Icone: IconeAlerta },
};

const COR_ICONE: Record<Tom, string> = {
  info: "text-realce",
  sucesso: "text-sucesso",
  atencao: "text-alerta",
  erro: "text-perigo",
};

export function Alerta({
  tom = "info",
  titulo,
  children,
}: {
  tom?: Tom;
  titulo?: string;
  children: ReactNode;
}) {
  const { classe, Icone } = TONS[tom];

  return (
    <div
      // `alert` para erro e atenção faz o leitor de tela anunciar na hora,
      // que é o que se espera de uma falha. Para info e sucesso, `status`
      // é mais educado: aguarda a próxima pausa da leitura.
      role={tom === "erro" || tom === "atencao" ? "alert" : "status"}
      className={`flex gap-2.5 rounded-lg p-3 text-sm ${classe}`}
    >
      <Icone className={`mt-0.5 shrink-0 ${COR_ICONE[tom]}`} />
      <div className="min-w-0">
        {titulo && <p className="font-medium">{titulo}</p>}
        <div className="text-conteudo-sutil">{children}</div>
      </div>
    </div>
  );
}
