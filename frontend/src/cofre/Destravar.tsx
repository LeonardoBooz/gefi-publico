import { type KeyboardEvent, useState } from "react";

import { mensagemDoErro } from "../autenticacao/useSessao";
import { Alerta } from "../ui/Alerta";
import { Botao } from "../ui/Botao";
import { Campo } from "../ui/Campo";
import { IconeCadeado } from "../ui/Icones";
import { SegredoErrado } from "./cripto";
import { useCofre } from "./useCofre";

const FRASE_MINIMA = 10;

/**
 * Cria ou destrava o cofre da pessoa, onde quer que um arquivo peça.
 *
 * Fica pequeno de propósito: aparece no meio da lista de anexos ou do
 * formulário de contribuição, e some quando o cofre abre. Por isso não usa
 * <form>: costuma estar dentro de outro formulário, e o envio vazaria para
 * ele. Enter num campo aciona o botão principal.
 */
function aoEnter(acao: () => void) {
  return (e: KeyboardEvent) => {
    if (e.key === "Enter") {
      e.preventDefault();
      e.stopPropagation();
      acao();
    }
  };
}

export function Destravar({ motivo }: { motivo?: string }) {
  const cofre = useCofre();
  const [codigoNovo, setCodigoNovo] = useState("");

  if (codigoNovo) return <GuardarCodigo codigo={codigoNovo} aoConcluir={() => setCodigoNovo("")} />;
  if (cofre.estado === "aberto" || cofre.estado === "carregando") return null;

  return (
    <div className="flex flex-col gap-3 rounded-lg border border-borda bg-superficie-sutil p-3">
      <p className="flex items-start gap-2 text-sm text-conteudo">
        <IconeCadeado width="1.1em" height="1.1em" className="mt-0.5 shrink-0 text-marca" />
        <span>
          {motivo ?? "Fotos e documentos são cifrados no seu aparelho."} Nem a equipe do Gefi consegue
          abri-los: só quem você autoriza.
        </span>
      </p>
      {cofre.estado === "sem-cofre" ? (
        <Criar aoCriar={setCodigoNovo} />
      ) : (
        <Abrir aoRedefinir={setCodigoNovo} />
      )}
    </div>
  );
}

function Criar({ aoCriar }: { aoCriar: (codigo: string) => void }) {
  const { criar } = useCofre();
  const [frase, setFrase] = useState("");
  const [repetida, setRepetida] = useState("");
  const [erro, setErro] = useState("");
  const [criando, setCriando] = useState(false);

  async function enviar() {
    if (frase.length < FRASE_MINIMA) return setErro(`A frase precisa de pelo menos ${FRASE_MINIMA} caracteres.`);
    if (frase !== repetida) return setErro("As duas frases não são iguais.");
    setCriando(true);
    setErro("");
    try {
      aoCriar(await criar(frase));
    } catch (falha) {
      setErro(mensagemDoErro(falha));
    } finally {
      setCriando(false);
    }
  }

  return (
    <div onKeyDown={aoEnter(enviar)} className="flex flex-col gap-3">
      <p className="text-xs text-conteudo-sutil">
        Crie uma frase de segurança. Ela é diferente da senha de entrada e nunca sai do seu aparelho:
        o Gefi não tem como recuperá-la por e-mail.
      </p>
      <Campo
        rotulo="Frase de segurança"
        type="password"
        autoComplete="new-password"
        minLength={FRASE_MINIMA}
        required
        ajuda={`Pelo menos ${FRASE_MINIMA} caracteres. Uma frase curta que só você saiba funciona bem.`}
        value={frase}
        onChange={(e) => setFrase(e.target.value)}
      />
      <Campo
        rotulo="Repita a frase"
        type="password"
        autoComplete="new-password"
        required
        value={repetida}
        onChange={(e) => setRepetida(e.target.value)}
      />
      {erro && <Alerta tom="erro">{erro}</Alerta>}
      <div>
        <Botao tamanho="sm" type="button" carregando={criando} onClick={enviar}>
          Criar meu cofre
        </Botao>
      </div>
    </div>
  );
}

function Abrir({ aoRedefinir }: { aoRedefinir: (codigo: string) => void }) {
  const cofre = useCofre();
  const [modo, setModo] = useState<"frase" | "codigo" | "redefinir">("frase");
  const [frase, setFrase] = useState("");
  const [codigo, setCodigo] = useState("");
  const [erro, setErro] = useState("");
  const [abrindo, setAbrindo] = useState(false);

  async function enviar() {
    if (modo !== "frase" && frase.length < FRASE_MINIMA)
      return setErro(`A frase precisa de pelo menos ${FRASE_MINIMA} caracteres.`);
    if (!frase || (modo === "codigo" && !codigo)) return;
    setAbrindo(true);
    setErro("");
    try {
      if (modo === "frase") await cofre.destravar(frase);
      else if (modo === "codigo") await cofre.recuperar(codigo, frase);
      else aoRedefinir(await cofre.redefinir(frase));
    } catch (falha) {
      setErro(
        falha instanceof SegredoErrado
          ? modo === "frase"
            ? "Frase incorreta."
            : "Código incorreto."
          : mensagemDoErro(falha),
      );
    } finally {
      setAbrindo(false);
    }
  }

  return (
    <div onKeyDown={aoEnter(enviar)} className="flex flex-col gap-3">
      {modo === "codigo" && (
        <Campo
          rotulo="Código de recuperação"
          required
          autoComplete="off"
          placeholder="XXXX-XXXX-XXXX-XXXX-XXXX-XXXX"
          value={codigo}
          onChange={(e) => setCodigo(e.target.value)}
        />
      )}
      {modo === "redefinir" && (
        <Alerta tom="atencao">
          Sem a frase e sem o código, ninguém consegue abrir a sua chave antiga, nem o Gefi. Criar
          chaves novas faz você perder os arquivos que só você podia abrir. Os dos caixas voltam
          quando alguém que tem acesso abrir cada um.
        </Alerta>
      )}
      <Campo
        rotulo={modo === "frase" ? "Frase de segurança" : "Nova frase de segurança"}
        type="password"
        autoComplete={modo === "frase" ? "current-password" : "new-password"}
        minLength={modo === "frase" ? undefined : FRASE_MINIMA}
        required
        value={frase}
        onChange={(e) => setFrase(e.target.value)}
      />
      {erro && <Alerta tom="erro">{erro}</Alerta>}
      <div className="flex flex-wrap items-center gap-2">
        <Botao
          tamanho="sm"
          type="button"
          onClick={enviar}
          carregando={abrindo}
          variante={modo === "redefinir" ? "perigo" : "primario"}
        >
          {modo === "frase" ? "Destravar" : modo === "codigo" ? "Recuperar" : "Criar chaves novas"}
        </Botao>
        {modo === "frase" ? (
          <Botao tamanho="sm" variante="discreto" onClick={() => setModo("codigo")}>
            Esqueci a frase
          </Botao>
        ) : (
          <Botao tamanho="sm" variante="discreto" onClick={() => setModo("frase")}>
            Voltar
          </Botao>
        )}
        {modo === "codigo" && (
          <Botao tamanho="sm" variante="discreto" onClick={() => setModo("redefinir")}>
            Perdi o código também
          </Botao>
        )}
      </div>
    </div>
  );
}

function GuardarCodigo({ codigo, aoConcluir }: { codigo: string; aoConcluir: () => void }) {
  const [guardei, setGuardei] = useState(false);
  return (
    <div className="flex flex-col gap-3 rounded-lg border border-alerta bg-superficie-sutil p-3">
      <p className="text-sm font-medium text-conteudo">Guarde o seu código de recuperação</p>
      <p className="text-xs text-conteudo-sutil">
        Se esquecer a frase, só ele abre o seu cofre. Ele aparece só agora: anote num lugar seguro
        (gerenciador de senhas, papel guardado).
      </p>
      <code className="rounded-md bg-fundo-sutil px-3 py-2 text-center font-mono text-base tracking-wider text-conteudo select-all">
        {codigo}
      </code>
      <label className="flex items-center gap-2 text-sm text-conteudo">
        <input type="checkbox" checked={guardei} onChange={(e) => setGuardei(e.target.checked)} />
        Guardei o código
      </label>
      <div>
        <Botao tamanho="sm" disabled={!guardei} onClick={aoConcluir}>
          Continuar
        </Botao>
      </div>
    </div>
  );
}
