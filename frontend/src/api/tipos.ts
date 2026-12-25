/**
 * Apelidos para os tipos gerados a partir do OpenAPI da API.
 *
 * `schema.d.ts` é gerado por `npm run tipos:api` e não é versionado.
 * Mudou um schema no Pydantic? Rode de novo e o TypeScript aponta o que
 * quebrou — é exatamente para isso que este arquivo existe.
 */

import type { components } from "./schema";

type S = components["schemas"];

// Sem `TokenRead`: o login responde com o usuário, e a credencial vai no
// cookie `HttpOnly` — ela não passa mais pelo corpo nem pelo TypeScript.
export type LoginRequest = S["LoginRequest"];
export type GoogleLoginRequest = S["GoogleLoginRequest"];
export type RedefinicaoRequest = S["RedefinicaoRequest"];
export type AlteracaoSenhaRequest = S["AlteracaoSenhaRequest"];
export type SessaoRead = S["SessaoRead"];

export type UsuarioCreate = S["UsuarioCreate"];
/** Os PRÓPRIOS dados de quem está logado — o único lugar com e-mail. */
export type UsuarioRead = S["UsuarioRead"];
/** O que se pode saber de OUTRA pessoa. Sem e-mail, de propósito. */
export type UsuarioPublico = S["UsuarioPublico"];
export type UsuarioUpdate = S["UsuarioUpdate"];

export type ContaCreate = S["ContaCreate"];
export type ContaRead = S["ContaRead"];
export type ContaUpdate = S["ContaUpdate"];
// Sem `MembroCreate`: não há endpoint que adicione membro direto. Entrar
// numa conta passa por ConviteCreate + aceite.
export type MembroRead = S["MembroRead"];
export type MembroUpdate = S["MembroUpdate"];
export type ConviteCreate = S["ConviteCreate"];
export type ConviteRead = S["ConviteRead"];

export type CategoriaCreate = S["CategoriaCreate"];
export type CategoriaRead = S["CategoriaRead"];
export type CategoriaUpdate = S["CategoriaUpdate"];

export type TransacaoCreate = S["TransacaoCreate"];
export type TransacaoRead = S["TransacaoRead"];
export type TransacaoUpdate = S["TransacaoUpdate"];
export type ResumoTransacoes = S["ResumoTransacoes"];

export type ImportacaoCreate = S["ImportacaoCreate"];
export type ImportacaoPrevia = S["ImportacaoPrevia"];
export type LinhaPrevia = S["LinhaPrevia"];
export type ArquivoImportadoRead = S["ArquivoImportadoRead"];

export type ProjetoCreate = S["ProjetoCreate"];
export type ProjetoRead = S["ProjetoRead"];
export type AnexoRead = S["AnexoRead"];
export type NotificacaoRead = S["NotificacaoRead"];
export type PainelAnualRead = S["PainelAnualRead"];
export type MesDoPainel = S["MesDoPainel"];
export type CategoriaDoPainel = S["CategoriaDoPainel"];
export type RetrospectivaRead = S["RetrospectivaRead"];
export type ItemDoPlano = S["ItemDoPlano"];
export type PlanoDaContaRead = S["PlanoDaContaRead"];
export type NotificacoesRead = S["NotificacoesRead"];
export type PreferenciasRead = S["PreferenciasRead"];
export type CategorizarRead = S["CategorizarRead"];
export type Pendente = S["Pendente"];
export type Progresso = S["Progresso"];
export type AplicadaRead = S["AplicadaRead"];
export type ConquistaDeCategorizar = S["ConquistaDeCategorizar"];
export type ResumoRead = S["ResumoRead"];
export type ArquivoCifrado = S["ArquivoCifrado"];
export type ChaveDeArquivo = S["ChaveDeArquivo"];
export type ChaveRead = S["ChaveRead"];
export type ConteudoRead = S["ConteudoRead"];
export type Destinatario = S["Destinatario"];
export type PrivadaCifrada = S["PrivadaCifrada"];
export type ApoioRead = S["ApoioRead"];
export type MeuApoio = S["MeuApoio"];
export type ApoioConfig = S["ApoioConfig"];
export type ApoiadorMural = S["ApoiadorMural"];
export type ProjetoConcluir = S["ProjetoConcluir"];

export type DecisaoCreate = S["DecisaoCreate"];
export type DecisaoRead = S["DecisaoRead"];
export type OpcaoRead = S["OpcaoRead"];
export type VotoCreate = S["VotoCreate"];
export type VotoRead = S["VotoRead"];
export type ResultadoRead = S["ResultadoRead"];

export type RegraCreate = S["RegraCreate"];
export type RegraRead = S["RegraRead"];
export type RegraUpdate = S["RegraUpdate"];

export type ContribuicaoRead = S["ContribuicaoRead"];
export type OrigemPossivel = S["OrigemPossivel"];
export type DepositoRead = S["DepositoRead"];
export type MovimentoRead = S["MovimentoRead"];
export type LancamentoLivre = S["LancamentoLivre"];
export type PagamentoRead = S["PagamentoRead"];
export type ReservaRead = S["ReservaRead"];
export type ReservaResultado = S["ReservaResultado"];
export type ExtratoModeloRead = S["ExtratoModeloRead"];
export type ResumoPlataforma = S["ResumoPlataforma"];
export type RelatoAdmin = S["RelatoAdmin"];
export type SugestaoAdmin = S["SugestaoAdmin"];
export type ExtratoModeloAdmin = S["ExtratoModeloAdmin"];

export type InsightRead = S["InsightRead"];
export type AcaoRead = S["AcaoRead"];
export type ConversaResumo = S["ConversaResumo"];
export type ConversaRead = S["ConversaRead"];
export type MensagemRead = S["MensagemRead"];
export type ProvedorRead = S["ProvedorRead"];

export type ExemploRead = S["ExemploRead"];
export type ExemploAberto = S["ExemploAberto"];
export type DiscussaoRead = S["DiscussaoRead"];
export type ComentarioRead = S["ComentarioRead"];
export type ReacaoResumo = S["ReacaoResumo"];
export type IndicacoesRead = S["IndicacoesRead"];
export type FechamentoRead = S["FechamentoRead"];
export type AlertaRead = S["AlertaRead"];
export type ModeloDeAlerta = S["ModeloDeAlerta"];
export type AgendaRead = S["AgendaRead"];
export type PassoDoFechamento = S["PassoDoFechamento"];
export type RankingRead = S["RankingRead"];

// Empresas, contas vinculadas e a API para empresas (docs/entidades.md).
export type EntidadeRead = S["EntidadeRead"];
export type MinhaEntidadeRead = S["MinhaEntidadeRead"];
export type MembroDaEntidade = S["MembroDaEntidade"];
export type VinculoRead = S["VinculoRead"];
export type TrocaRead = S["TrocaRead"];
export type CaixaDaEntidade = S["CaixaDaEntidade"];
export type AcessoResultado = S["AcessoResultado"];
export type ChaveApiRead = S["ChaveApiRead"];
export type ChaveApiCriada = S["ChaveApiCriada"];
