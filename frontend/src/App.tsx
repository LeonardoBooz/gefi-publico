import { Administracao } from "./admin/Administracao";
import { Apoiar } from "./apoio/Apoiar";
import { Categorizar } from "./categorias/Categorizar";
import { Depositos } from "./depositos/Depositos";
import { Conexoes } from "./inteligencia/Conexoes";
import { Navigate, Route, Routes } from "react-router-dom";

import { RotaProtegida } from "./aplicacao/RotaProtegida";
import { Cadastrar } from "./autenticacao/Cadastrar";
import { ConfirmarEmail } from "./autenticacao/ConfirmarEmail";
import { Entrar } from "./autenticacao/Entrar";
import { RedefinirSenha } from "./autenticacao/RedefinirSenha";
import { SenhaEsquecida } from "./autenticacao/SenhaEsquecida";
import { Contas } from "./contas/Contas";
import { Decisoes } from "./decisoes/Decisoes";
import { DetalheConta, MinhasFinancas } from "./contas/DetalheConta";
import { Contribua, Sobre } from "./institucional/Institucional";
import { Home } from "./home/Home";
import { Importacao } from "./importacao/Importacao";
import { LayoutApp } from "./layout/LayoutApp";
import { Perfil } from "./perfil/Perfil";
import { Projetos } from "./projetos/Projetos";
import { Transacoes } from "./transacoes/Transacoes";
import { AvisoAtualizacao } from "./ui/AvisoAtualizacao";
import { Painel } from "./painel/Painel";
import { Planejar } from "./painel/Planejar";
import { Alertas } from "./alertas/Alertas";
import { Empresa } from "./empresa/Empresa";
import { Vincular } from "./empresa/Vincular";
import { Fechamento } from "./painel/Fechamento";
import { Retrospectiva } from "./painel/Retrospectiva";
import { Convidar } from "./convites/Convidar";
import { Tutoriais } from "./tutoriais/Tutoriais";
import { ConviteParaOGefi } from "./convites/ConviteParaOGefi";

export function App() {
  return (
    <>
      <AvisoAtualizacao />
      <Routes>
        {/* Fora da aplicação: sem sidebar, sem sessão exigida. A raiz é a
          porta de entrada pública; o produto começa em /contas. */}
        <Route path="/" element={<Home />} />
        <Route path="/sobre" element={<Sobre />} />
        <Route path="/contribua" element={<Contribua />} />
        <Route path="/entrar" element={<Entrar />} />
        <Route path="/cadastrar" element={<Cadastrar />} />
        <Route path="/senha/esquecida" element={<SenhaEsquecida />} />
        <Route path="/convite/:apelido" element={<ConviteParaOGefi />} />

        {/* Estes dois caminhos NÃO são escolha nossa: são exatamente os que
          `src/notificacao/email.py` monta nos links enviados por e-mail.
          Mudar aqui quebraria todo link já despachado, então quem manda é
          o e-mail. Em produção o nginx entrega tudo que não é /api ao SPA,
          então a rota cai aqui e não na API. */}
        <Route path="/auth/email/confirmar" element={<ConfirmarEmail />} />
        <Route path="/auth/senha/redefinir" element={<RedefinirSenha />} />

        {/* Dentro: tudo atrás do portão de sessão. */}
        <Route
          element={
            <RotaProtegida>
              <LayoutApp />
            </RotaProtegida>
          }
        >
          <Route path="/painel" element={<Painel />} />
          <Route path="/retrospectiva" element={<Retrospectiva />} />
          <Route path="/fechamento" element={<Fechamento />} />
          <Route path="/alertas" element={<Alertas />} />
          <Route path="/empresa" element={<Empresa />} />
          <Route path="/vincular" element={<Vincular />} />
          <Route path="/planejar" element={<Planejar />} />
          <Route path="/minhas-financas" element={<MinhasFinancas />} />
          <Route path="/contas" element={<Contas />} />
          <Route path="/contas/:contaId" element={<DetalheConta />} />
          <Route path="/transacoes" element={<Transacoes />} />
          <Route path="/projetos" element={<Projetos />} />
          <Route path="/depositos" element={<Depositos />} />
          <Route path="/categorizar" element={<Categorizar />} />
          <Route path="/decisoes" element={<Decisoes />} />
          <Route path="/importar" element={<Importacao />} />
          <Route path="/perfil" element={<Perfil />} />
          <Route path="/admin" element={<Administracao />} />
          <Route path="/inteligencia" element={<Conexoes />} />
          <Route path="/apoiar" element={<Apoiar />} />
          <Route path="/convidar" element={<Convidar />} />
          <Route path="/tutoriais" element={<Tutoriais />} />
        </Route>

        {/* Dentro do produto, Contas é o começo: sem conta não há lançamento,
          projeto nem decisão. Caminho desconhecido cai lá (e no login, se
          não houver sessão). */}
        <Route path="*" element={<Navigate to="/painel" replace />} />
      </Routes>
    </>
  );
}
